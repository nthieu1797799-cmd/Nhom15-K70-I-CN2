"""Xây dựng chỉ mục mẫu ẩn danh có kiểm soát chất lượng cho kho tìm kiếm (E-04: FR-21 đến FR-24)."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
import unicodedata
from typing import Any

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from utils.contracts import utc_now_iso
from utils.extraction import (
    extract_roles,
    extract_skills,
    parse_cv_structured,
    parse_jd_structured,
    redact_pii,
)
from utils.industries import classify_industry
from utils.parser import clean_text
from utils.policy import EMBEDDING_MODEL_NAME, INDEX_VERSION, SCHEMA_VERSION

DEFAULT_INDEX_DIR = APP_ROOT / "data" / "index" / f"v{INDEX_VERSION}"
SOURCES = {"cv": "opensporks/resumes", "jd": "tinixai/vietnamese-job-descriptions"}


def _clean_field(value: Any) -> str:
    """Đổi giá trị thiếu thành chuỗi rỗng, bỏ khoảng trắng đầu/cuối."""
    return "" if value is None else str(value).strip()


def convert_row(kind: str, row: dict[str, Any]):
    """Ánh xạ dòng nguồn raw sang tuple chuẩn; bỏ dòng thiếu mã hoặc nội dung."""
    record_id = _clean_field(row.get("ID" if kind == "cv" else "id"))
    if not record_id:
        return None
    if len(record_id) > 100:
        raise ValueError("Mã nguồn dài quá 100 ký tự; dừng để tránh trùng mã do cắt chữ.")
    if kind == "cv":
        content = _clean_field(row.get("Resume_str"))
        if not content:
            return None
        category = _clean_field(row.get("Category"))[:255]
        return ("CV mẫu", "", category, content, classify_industry(category)[0], SOURCES[kind], record_id)
    if not any(_clean_field(row.get(k)) for k in ("job_description", "requirements")):
        return None
    sections = [
        ("Mô tả công việc", "job_description"), ("Yêu cầu", "requirements"),
        ("Quyền lợi", "benefits"), ("Địa điểm", "location"),
        ("Mức lương", "salary"), ("Hình thức", "job_type"),
        ("Kinh nghiệm", "experience_level"), ("Học vấn", "education_level"),
        ("Cấp bậc", "job_position"),
    ]
    content = "\n\n".join(
        f"{label}:\n{_clean_field(row.get(key))}"
        for label, key in sections
        if _clean_field(row.get(key))
    )
    raw_ind = _clean_field(row.get("job_industry"))[:255]
    return (
        _clean_field(row.get("company_name"))[:255],
        _clean_field(row.get("job_title"))[:255],
        raw_ind,
        "",
        content,
        classify_industry(raw_ind)[0],
        SOURCES[kind],
        record_id,
    )


def source_rows(kind: str, path: Path):
    """Đọc từng dòng CSV hoặc từng khối Parquet, không nạp toàn bộ JD vào RAM."""
    if kind == "cv":
        csv.field_size_limit(2**30)
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            if not {"ID", "Resume_str", "Category"}.issubset(reader.fieldnames or []):
                raise ValueError("CSV thiếu cột ID, Resume_str hoặc Category.")
            yield from reader
    else:
        import pyarrow.parquet as pq

        with pq.ParquetFile(path) as file:
            required = {"id", "job_title", "company_name", "job_description", "requirements"}
            if not required.issubset(file.schema_arrow.names):
                raise ValueError("Parquet thiếu các cột JD bắt buộc.")
            for batch in file.iter_batches(batch_size=512):
                yield from batch.to_pylist()

TOKEN_PATTERN = re.compile(r"c\+\+|c#|\.net|[a-z0-9_à-ỹ]+(?:[./-][a-z0-9_à-ỹ]+)*", re.IGNORECASE)
STOPWORDS = {
    "và", "hoặc", "các", "của", "cho", "với", "trong", "là", "có", "từ", "đến",
    "được", "tại", "theo", "về", "như", "khi", "này", "đó", "những", "một",
    "yêu", "cầu", "kỹ", "năng", "kinh", "nghiệm", "bắt", "buộc", "ưu", "tiên",
    "tối", "thiểu", "thành", "thạo", "làm", "việc", "công", "hệ", "thống",
    "and", "or", "the", "for", "with", "in", "on", "of", "to", "a", "an", "is", "are",
    "skills", "skill", "experience", "required", "preferred", "requirements", "must", "have",
}


def tokenize(text: str) -> list[str]:
    """Tách từ khóa phục vụ BM25, giữ dấu tiếng Việt và ký hiệu C++, C#, .NET."""
    normalized = unicodedata.normalize("NFC", text).casefold()
    tokens = TOKEN_PATTERN.findall(normalized)
    return [t for t in tokens if len(t) >= 2 and t not in STOPWORDS]


def _make_sample_id(kind: str, source: str, source_record_id: str) -> str:
    return f"{kind}:{source}:{source_record_id}"


TARGET_INDUSTRIES = (
    "it", "sales", "marketing", "finance", "hr_admin",
    "education", "healthcare", "engineering", "construction", "design",
)


def _chunk_full_text(
    text: str,
    *,
    max_chars: int = 1200,
    overlap: int = 150,
    max_chunks: int = 4,
) -> list[str]:
    """Chia đoạn toàn văn CV/JD có chồng lấp để không bỏ sót nội dung ở phần sau tài liệu."""
    cleaned = clean_text(text)
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]
    chunks: list[str] = []
    start = 0
    step = max(200, max_chars - overlap)
    while start < len(cleaned) and len(chunks) < max_chunks:
        end = min(len(cleaned), start + max_chars)
        if end < len(cleaned):
            # Cắt gọn tại ranh giới xuống dòng hoặc khoảng trắng gần nhất.
            nl = cleaned.rfind("\n", start + step // 2, end)
            sp = cleaned.rfind(" ", start + step // 2, end)
            cut = nl if nl != -1 else sp
            if cut > start:
                end = cut
        segment = cleaned[start:end].strip()
        if segment:
            chunks.append(segment)
        if end >= len(cleaned):
            break
        start = max(start + 1, end - overlap)
    return chunks


def _prepare_raw_records(
    *,
    cv_path: Path,
    jd_path: Path,
    limit_cv: int = 300,
    limit_jd: int = 500,
) -> list[dict[str, Any]]:
    """Lấy mẫu phân tầng đều qua 10 nhóm ngành từ file nguồn raw, tránh lệch ngành như v1.0.0."""
    records: list[dict[str, Any]] = []
    if cv_path.is_file():
        per_ind: Counter[str] = Counter()
        cv_quota = max(1, limit_cv // len(TARGET_INDUSTRIES)) if limit_cv else 10**9
        cv_buckets: dict[str, list[dict[str, Any]]] = {ind: [] for ind in TARGET_INDUSTRIES}
        cv_other: list[dict[str, Any]] = []
        for row in source_rows("cv", cv_path):
            values = convert_row("cv", row)
            if values is None:
                continue
            _, _, category, cv_text, industry_code, source, source_record_id = values
            rec = {
                "kind": "cv",
                "title": f"CV mẫu ({category or 'Chung'})",
                "raw_label": category,
                "industry_code": industry_code,
                "text": cv_text,
                "source": source,
                "source_record_id": str(source_record_id),
            }
            if industry_code in cv_buckets:
                if len(cv_buckets[industry_code]) < cv_quota:
                    cv_buckets[industry_code].append(rec)
                    per_ind[industry_code] += 1
            elif len(cv_other) < max(10, cv_quota // 2):
                cv_other.append(rec)
            if limit_cv and all(len(v) >= cv_quota for v in cv_buckets.values()):
                break
        cv_selected = [rec for ind in TARGET_INDUSTRIES for rec in cv_buckets[ind]]
        if limit_cv and len(cv_selected) < limit_cv:
            cv_selected.extend(cv_other[: max(0, limit_cv - len(cv_selected))])
        records.extend(cv_selected[:limit_cv] if limit_cv else cv_selected)

    if jd_path.is_file():
        jd_quota = max(1, limit_jd // len(TARGET_INDUSTRIES)) if limit_jd else 10**9
        jd_buckets: dict[str, list[dict[str, Any]]] = {ind: [] for ind in TARGET_INDUSTRIES}
        jd_other: list[dict[str, Any]] = []
        scanned_jds = 0
        max_scan = 80_000
        for row in source_rows("jd", jd_path):
            scanned_jds += 1
            values = convert_row("jd", row)
            if values is None:
                continue
            _, job_title, raw_ind, _, jd_text, industry_code, source, source_record_id = values
            rec = {
                "kind": "jd",
                "title": job_title or "JD mẫu",
                "raw_label": raw_ind,
                "industry_code": industry_code,
                "text": jd_text,
                "source": source,
                "source_record_id": str(source_record_id),
            }
            if industry_code in jd_buckets:
                if len(jd_buckets[industry_code]) < jd_quota:
                    jd_buckets[industry_code].append(rec)
            elif len(jd_other) < max(10, jd_quota // 2):
                jd_other.append(rec)
            if limit_jd and all(len(v) >= jd_quota for v in jd_buckets.values()):
                break
            if scanned_jds >= max_scan:
                break
        jd_selected = [rec for ind in TARGET_INDUSTRIES for rec in jd_buckets[ind]]
        if limit_jd and len(jd_selected) < limit_jd:
            jd_selected.extend(jd_other[: max(0, limit_jd - len(jd_selected))])
        records.extend(jd_selected[:limit_jd] if limit_jd else jd_selected)

    return records


def build_index_from_records(
    records: list[dict[str, Any]],
    output_dir: Path = DEFAULT_INDEX_DIR,
    *,
    with_embeddings: bool = False,
    model: Any = None,
) -> dict[str, Any]:
    """Chạy đầy đủ pipeline: làm sạch -> chống trùng -> bóc tách schema -> ẩn danh -> tạo chunk & BM25/vector."""
    seen_ids: set[str] = set()
    seen_hashes: set[str] = set()
    documents: dict[str, dict[str, Any]] = {}
    chunks: list[dict[str, Any]] = []
    stats = {
        "total_input": len(records),
        "duplicates_skipped": 0,
        "quality_failed": 0,
        "published_docs": 0,
        "published_jds": 0,
        "published_cvs": 0,
        "published_chunks": 0,
    }
    quality_errors: list[dict[str, str]] = []

    for rec in records:
        kind = rec["kind"]
        source = rec["source"]
        rec_id = str(rec["source_record_id"])
        sample_id = _make_sample_id(kind, source, rec_id)
        if sample_id in seen_ids:
            stats["duplicates_skipped"] += 1
            continue

        cleaned = clean_text(rec.get("text", ""))
        if len(cleaned) < 60:
            stats["quality_failed"] += 1
            quality_errors.append({"sample_id": sample_id, "reason": "content_too_short"})
            continue

        content_hash = sha256(cleaned.encode("utf-8")).hexdigest()
        if content_hash in seen_hashes:
            stats["duplicates_skipped"] += 1
            continue

        # Bóc tách theo cùng schema với dữ liệu người dùng và kiểm tra chất lượng (FR-22).
        redacted_full = redact_pii(cleaned, redact_top_name=(kind == "cv"))
        if kind == "jd":
            parsed_jd = parse_jd_structured(redacted_full)
            reqs = parsed_jd["requirements"]
            if not reqs:
                stats["quality_failed"] += 1
                quality_errors.append({"sample_id": sample_id, "reason": "no_evaluable_requirements"})
                continue
            skills = sorted({
                c.skill_id
                for r in reqs
                for c in (r.children or [r])
                if c.skill_id
            })
            roles = sorted({
                c.role_id
                for r in reqs
                for c in (r.children or [r])
                if c.role_id
            } | set(extract_roles(rec.get("title", ""))))
            req_texts = [r.raw_text for r in reqs]
            chunk_candidates = [
                ("summary", f"{redact_pii(rec.get('title', 'JD mẫu'))} | {' '.join(skills)} {' '.join(roles)}".strip()),
            ]
            for c_idx, part in enumerate(_chunk_full_text("\n".join(req_texts), max_chars=1200, max_chunks=3), start=1):
                chunk_candidates.append((f"requirements_{c_idx}", part))
        else:
            cv_profile = parse_cv_structured(redacted_full)
            affirmed_skills = sorted({s.skill_id for s in cv_profile.skills if s.polarity == "affirmed"})
            roles = sorted(
                {emp.role for emp in cv_profile.employment if emp.role}
                | set(extract_roles(redacted_full))
            )
            if not affirmed_skills and not cv_profile.employment and len(redacted_full) < 120:
                stats["quality_failed"] += 1
                quality_errors.append({"sample_id": sample_id, "reason": "insufficient_cv_structure"})
                continue
            skills = affirmed_skills
            summary_lines = [line for line in redacted_full.splitlines()[:10] if line.strip()]
            chunk_candidates = [
                ("skills_summary", f"{' '.join(roles)} | {' '.join(skills)} | {' '.join(summary_lines[:4])}".strip()),
            ]
            for c_idx, part in enumerate(_chunk_full_text(redacted_full, max_chars=1200, max_chunks=3), start=1):
                chunk_candidates.append((f"body_{c_idx}", part))

        seen_ids.add(sample_id)
        seen_hashes.add(content_hash)

        snippet_lines = [line for line in redacted_full.splitlines() if line.strip()][:5]
        snippet = "\n".join(snippet_lines)[:450]

        documents[sample_id] = {
            "sample_id": sample_id,
            "kind": kind,
            "source": source,
            "source_record_id": rec_id,
            "content_hash": content_hash,
            "title": redact_pii(rec.get("title") or ("JD mẫu" if kind == "jd" else "CV mẫu ẩn danh"))[:140],
            "industry_code": rec.get("industry_code"),
            "raw_label": rec.get("raw_label", ""),
            "quality_status": "passed",
            "usage_status": "allowed",
            "schema_version": SCHEMA_VERSION,
            "skills": skills,
            "roles": roles,
            "snippet": snippet,
        }

        for idx, (sec_name, sec_text) in enumerate(chunk_candidates, start=1):
            sec_clean = clean_text(sec_text)
            if not sec_clean:
                continue
            tokens = tokenize(sec_clean)
            if not tokens:
                continue
            chunks.append({
                "chunk_id": f"{sample_id}#c{idx}",
                "sample_id": sample_id,
                "kind": kind,
                "section": sec_name,
                "search_text": sec_clean[:1500],
                "tokens": tokens,
            })

        stats["published_docs"] += 1
        if kind == "jd":
            stats["published_jds"] += 1
        else:
            stats["published_cvs"] += 1

    stats["published_chunks"] = len(chunks)

    # Tính thống kê BM25 (IDF và độ dài trung bình từng loại tài liệu).
    bm25_meta: dict[str, dict[str, Any]] = {}
    for kind in ("jd", "cv"):
        kind_chunks = [c for c in chunks if c["kind"] == kind]
        n_docs = len(kind_chunks)
        df: Counter[str] = Counter()
        total_len = 0
        for ch in kind_chunks:
            toks = ch["tokens"]
            total_len += len(toks)
            for tok in set(toks):
                df[tok] += 1
        avgdl = (total_len / n_docs) if n_docs else 1.0
        idf = {
            tok: math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))
            for tok, freq in df.items()
        }
        bm25_meta[kind] = {"n_docs": n_docs, "avgdl": avgdl, "idf": idf}

    output_dir.mkdir(parents=True, exist_ok=True)
    embedding_ver: str | None = None

    if with_embeddings and chunks:
        import os
        import numpy as np

        os.environ.setdefault("HF_HOME", str(APP_ROOT.parent / ".cache" / "huggingface"))
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        if model is None:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
        texts = [c["search_text"] for c in chunks]
        vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        np.save(output_dir / "embeddings.npy", np.asarray(vectors, dtype="float32"))
        embedding_ver = EMBEDDING_MODEL_NAME

    index_payload = {
        "index_version": INDEX_VERSION,
        "schema_version": SCHEMA_VERSION,
        "embedding_version": embedding_ver,
        "created_at": utc_now_iso(),
        "stats": stats,
        "quality_errors": quality_errors[:200],
        "bm25": bm25_meta,
        "documents": documents,
        "chunks": chunks,
    }
    (output_dir / "index.json").write_text(
        json.dumps(index_payload, ensure_ascii=False),
        encoding="utf-8",
    )
    (output_dir.parent / "active_version.txt").write_text(f"v{INDEX_VERSION}", encoding="utf-8")
    return index_payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit-cv", type=int, default=250)
    parser.add_argument("--limit-jd", type=int, default=350)
    parser.add_argument("--with-embeddings", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_INDEX_DIR)
    args = parser.parse_args()

    records = _prepare_raw_records(
        cv_path=APP_ROOT / "data" / "raw" / "Resume.csv",
        jd_path=APP_ROOT / "data" / "raw" / "tinix_jds.parquet",
        limit_cv=args.limit_cv,
        limit_jd=args.limit_jd,
    )

    payload = build_index_from_records(
        records,
        output_dir=args.output_dir,
        with_embeddings=args.with_embeddings,
    )
    print(json.dumps(payload["stats"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
