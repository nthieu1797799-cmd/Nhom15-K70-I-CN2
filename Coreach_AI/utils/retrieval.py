"""Truy xuất mẫu tham khảo độc lập (BM25 + vector + RRF + giảm trùng), tối đa 3 mẫu mỗi loại (E-04: FR-25..28)."""

from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
from typing import Any

from data.build_sample_index import DEFAULT_INDEX_DIR, tokenize
from utils.contracts import JDRequirement
from utils.industries import classify_industry
from utils.policy import (
    INDEX_VERSION,
    MAX_SAMPLES_PER_KIND,
    MIN_SAMPLE_SCORE,
    RETRIEVAL_FUSION_TOP_K,
    RETRIEVAL_TOP_K_PER_BRANCH,
    RRF_K,
)

INDEX_ROOT = Path(__file__).resolve().parents[1] / "data" / "index"

_GENERIC_REASON_TOKENS = {
    "online", "offline", "remote", "hybrid", "part", "full", "time", "linh", "hoạt",
    "hoat", "dạy", "day", "gia", "anh", "môn", "lớp", "học", "sinh", "thể", "khả",
    "năng", "hình", "thức", "kèm", "nhất", "nhiều", "sắp", "xếp", "lịch", "đối",
    "tượng", "cấp", "đến", "từ", "trong", "một", "các", "với", "trên",
}


def _trim_snippet_word_boundary(snippet: str) -> str:
    """Cắt gọn đoạn trích ở ranh giới từ hoàn chỉnh, tránh kết thúc cụt giữa chữ (vd 'học viên v' hoặc 'Innovati')."""
    text = " ".join(str(snippet or "").split())
    if len(text) < 280:
        return text
    if text.endswith((".", "!", "?", "…", "...")):
        return text
    last_space = text.rfind(" ")
    if last_space > len(text) - 25 and last_space > 50:
        return text[:last_space].rstrip(" ,;:-") + "..."
    return text + "..."


def infer_industry_for_jd(
    jd_requirements: list[JDRequirement],
    *,
    job_position: str = "",
    fallback_role: str = "",
) -> str | None:
    """Suy luận mã ngành từ vị trí ứng tuyển hoặc vai trò/tiêu chí JD khi người dùng bỏ trống ô vị trí."""
    for candidate in (job_position, fallback_role):
        if candidate and candidate.strip():
            code, _ = classify_industry(candidate)
            if code and code != "other":
                return code
    for req in jd_requirements:
        if not req.include_in_scoring:
            continue
        nodes = req.children if req.children else [req]
        for node in nodes:
            if node.role_id:
                code, _ = classify_industry(node.role_id)
                if code and code != "other":
                    return code
    combined = " ".join(r.raw_text.casefold() for r in jd_requirements if r.include_in_scoring)
    if any(kw in combined for kw in ("gia sư", "trợ giảng", "giáo viên", "giảng viên", "dạy học sinh", "giảng dạy")):
        return "education"
    return None


def resolve_active_index_dir(index_dir: Path | None = None) -> Path:
    """Xác định thư mục phiên bản chỉ mục đang kích hoạt (hỗ trợ rollback phiên bản)."""
    if index_dir is not None:
        return index_dir
    active_file = INDEX_ROOT / "active_version.txt"
    if active_file.is_file():
        ver = active_file.read_text(encoding="utf-8").strip()
        candidate = INDEX_ROOT / ver
        if candidate.is_dir():
            return candidate
    return DEFAULT_INDEX_DIR


@lru_cache(maxsize=4)
def _load_index_cached(index_path_str: str) -> tuple[dict[str, Any], Any]:
    index_dir = Path(index_path_str)
    index_file = index_dir / "index.json"
    if not index_file.is_file():
        raise FileNotFoundError(f"Chưa có chỉ mục tại {index_file}")
    payload = json.loads(index_file.read_text(encoding="utf-8"))
    embeddings = None
    emb_file = index_dir / "embeddings.npy"
    if emb_file.is_file():
        import numpy as np

        embeddings = np.load(emb_file)
    return payload, embeddings


def clear_index_cache() -> None:
    """Xóa cache chỉ mục khi xây lại chỉ mục mới."""
    _load_index_cached.cache_clear()


def build_retrieval_query(
    jd_requirements: list[JDRequirement],
    *,
    job_position: str = "",
) -> dict[str, Any]:
    """Xây query có cấu trúc từ JD đã xác nhận; loại bỏ quyền lợi, giới thiệu công ty và PII (FR-25)."""
    skills: list[str] = []
    roles: list[str] = []
    terms: list[str] = []
    if job_position.strip():
        terms.append(job_position.strip())

    for req in jd_requirements:
        if not req.include_in_scoring:
            continue
        nodes = req.children if req.children else [req]
        for node in nodes:
            if node.skill_id and node.skill_id not in skills:
                skills.append(node.skill_id)
            if node.role_id and node.role_id not in roles:
                roles.append(node.role_id)
            terms.append(node.raw_text)

    query_text = " ".join(dict.fromkeys([job_position.strip(), *skills, *roles, *terms])).strip()
    query_tokens = tokenize(query_text)
    return {
        "query_text": query_text,
        "tokens": query_tokens,
        "skills": skills,
        "roles": roles,
    }


def _bm25_scores(
    query_tokens: list[str],
    chunks: list[dict[str, Any]],
    bm25_info: dict[str, Any],
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> dict[int, float]:
    if not query_tokens or not chunks:
        return {}
    idf = bm25_info.get("idf", {})
    avgdl = float(bm25_info.get("avgdl", 1.0)) or 1.0
    q_counts = Counter(query_tokens)

    scores: dict[int, float] = {}
    for idx, ch in enumerate(chunks):
        toks = ch.get("tokens", [])
        if not toks:
            continue
        tf = Counter(toks)
        dl = len(toks)
        s = 0.0
        for tok in q_counts:
            if tok not in tf or tok not in idf:
                continue
            freq = tf[tok]
            num = freq * (k1 + 1.0)
            den = freq + k1 * (1.0 - b + b * dl / avgdl)
            s += float(idf[tok]) * (num / den)
        if s > 0.0:
            scores[idx] = s
    return scores


def _search_one_kind(
    *,
    kind: str,
    query: dict[str, Any],
    payload: dict[str, Any],
    embeddings: Any = None,
    model: Any = None,
    industry_code: str | None = None,
    top_k: int = MAX_SAMPLES_PER_KIND,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Truy xuất độc lập một loại tài liệu (jd hoặc cv) bằng BM25 + vector + RRF + giảm trùng (FR-26, FR-27)."""
    docs = payload.get("documents", {})
    all_chunks = payload.get("chunks", [])
    bm25_info = payload.get("bm25", {}).get(kind, {})
    reasons: list[str] = []

    eligible_indices = [
        i for i, ch in enumerate(all_chunks)
        if ch.get("kind") == kind
        and docs.get(ch["sample_id"], {}).get("quality_status") == "passed"
        and docs.get(ch["sample_id"], {}).get("usage_status") == "allowed"
    ]
    if not eligible_indices:
        return [], [f"Chưa có tài liệu {kind.upper()} hợp lệ trong chỉ mục."]

    # Thu hẹp theo ngành nếu có yêu cầu, nhưng tự động mở rộng nếu quá ít kết quả (mục 12 BA).
    filtered_indices = eligible_indices
    used_industry_filter = False
    if industry_code:
        ind_indices = [
            i for i in eligible_indices
            if docs.get(all_chunks[i]["sample_id"], {}).get("industry_code") == industry_code
        ]
        if ind_indices:
            filtered_indices = ind_indices
            used_industry_filter = True
        else:
            reasons.append(f"Không có mẫu {kind.upper()} khớp ngành '{industry_code}'; đã mở rộng sang toàn bộ kho.")

    def _run_search(candidate_indices: list[int]) -> list[dict[str, Any]]:
        sub_chunks = [all_chunks[i] for i in candidate_indices]
        bm25_map = _bm25_scores(query["tokens"], sub_chunks, bm25_info)
        bm25_ranked = sorted(bm25_map.items(), key=lambda x: x[1], reverse=True)[:RETRIEVAL_TOP_K_PER_BRANCH]

        dense_ranked: list[tuple[int, float]] = []
        if embeddings is not None and model is not None and query["query_text"]:
            import numpy as np

            q_vec = model.encode([query["query_text"]], normalize_embeddings=True)[0]
            sub_vecs = embeddings[candidate_indices]
            sims = sub_vecs @ q_vec
            top_local = np.argsort(-sims)[:RETRIEVAL_TOP_K_PER_BRANCH]
            for local_i in top_local:
                sim_val = float(sims[int(local_i)])
                if sim_val >= 0.30:
                    dense_ranked.append((int(local_i), sim_val))

        # Gộp thứ hạng bằng RRF (T1).
        rrf_scores: dict[int, float] = {}
        bm25_hits: dict[int, float] = {i: s for i, s in bm25_ranked}
        dense_hits: dict[int, float] = {i: s for i, s in dense_ranked}

        for rank, (local_i, _) in enumerate(bm25_ranked, start=1):
            rrf_scores[local_i] = rrf_scores.get(local_i, 0.0) + 1.0 / (RRF_K + rank)
        for rank, (local_i, _) in enumerate(dense_ranked, start=1):
            rrf_scores[local_i] = rrf_scores.get(local_i, 0.0) + 1.0 / (RRF_K + rank)

        fused = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)[:RETRIEVAL_FUSION_TOP_K]

        # Giảm trùng theo sample_id và nội dung, kiểm tra ngưỡng liên quan thực sự (AT-14).
        query_skill_set = set(query["skills"])
        query_role_set = set(query["roles"])
        query_token_set = set(query["tokens"])

        selected: list[dict[str, Any]] = []
        seen_samples: set[str] = set()
        seen_hashes: set[str] = set()

        for local_i, rrf_val in fused:
            if rrf_val < MIN_SAMPLE_SCORE:
                continue
            chunk = sub_chunks[local_i]
            doc = docs[chunk["sample_id"]]
            if doc["sample_id"] in seen_samples or doc["content_hash"] in seen_hashes:
                continue

            overlap_skills = sorted(query_skill_set & set(doc.get("skills", [])))
            overlap_roles = sorted(query_role_set & set(doc.get("roles", [])))
            raw_overlap_tokens = sorted(query_token_set & set(chunk.get("tokens", [])))
            overlap_tokens = [t for t in raw_overlap_tokens if t not in _GENERIC_REASON_TOKENS]
            dense_sim = dense_hits.get(local_i, 0.0)

            # Không ép đủ 3 mẫu nếu không có trùng khớp thực chất về kỹ năng, vai trò hoặc từ khóa/ngữ nghĩa.
            if not overlap_skills and not overlap_roles and len(overlap_tokens) < 2 and dense_sim < 0.45:
                continue

            seen_samples.add(doc["sample_id"])
            seen_hashes.add(doc["content_hash"])

            why_parts: list[str] = []
            if overlap_skills:
                why_parts.append(f"Trùng kỹ năng: {', '.join(overlap_skills)}")
            if overlap_roles:
                why_parts.append(f"Vai trò liên quan: {', '.join(overlap_roles)}")
            if not why_parts and overlap_tokens:
                why_parts.append(f"Khớp thuật ngữ: {', '.join(overlap_tokens[:4])}")
            if dense_sim >= 0.45:
                why_parts.append(f"tương đồng ngữ nghĩa ({dense_sim:.2f})")

            selected.append({
                "sample_id": doc["sample_id"],
                "kind": kind,
                "source": doc["source"],
                "title": doc["title"],
                "industry_code": doc.get("industry_code"),
                "reason": "; ".join(why_parts) or "Khớp ngữ cảnh yêu cầu JD",
                "snippet": _trim_snippet_word_boundary(doc["snippet"]),
                "disclaimer": "Mẫu tham khảo, chưa xác minh tuyển dụng",
                "bm25_score": round(bm25_hits.get(local_i, 0.0), 3),
                "dense_score": round(dense_sim, 3),
                "rrf_score": round(rrf_val, 5),
            })
            if len(selected) >= top_k:
                break
        return selected

    results = _run_search(filtered_indices)
    if used_industry_filter and not results and len(eligible_indices) > len(filtered_indices):
        reasons.append(f"Nhóm ngành '{industry_code}' không có mẫu đạt ngưỡng; đã mở rộng tìm toàn kho.")
        results = _run_search(eligible_indices)
    return results, reasons


def retrieve_samples_for_jd(
    jd_requirements: list[JDRequirement],
    *,
    job_position: str = "",
    industry_code: str | None = None,
    model: Any = None,
    index_dir: Path | None = None,
    top_k: int = MAX_SAMPLES_PER_KIND,
) -> dict[str, Any]:
    """Truy xuất tối đa 0-3 JD mẫu và 0-3 CV mẫu độc lập; lỗi chỉ mục trả unavailable và giữ nguyên điểm chấm."""
    query = build_retrieval_query(jd_requirements, job_position=job_position)
    if not query["tokens"]:
        return {
            "retrieval_status": "empty",
            "samples": {
                "jd_samples": [],
                "cv_samples": [],
                "actual_counts": {"jd": 0, "cv": 0},
                "source": "none",
                "reasons": ["Truy vấn JD không đủ thuật ngữ tìm kiếm."],
                "disclaimer": "Mẫu tham khảo, chưa xác minh tuyển dụng. Không làm thay đổi điểm CV-JD.",
            },
        }

    resolved_dir = resolve_active_index_dir(index_dir)
    try:
        payload, embeddings = _load_index_cached(str(resolved_dir))
    except FileNotFoundError:
        return {
            "retrieval_status": "unavailable",
            "samples": {
                "jd_samples": [],
                "cv_samples": [],
                "actual_counts": {"jd": 0, "cv": 0},
                "source": "none",
                "reasons": ["Chưa xây dựng chỉ mục mẫu tham khảo."],
                "disclaimer": "Mẫu tham khảo, chưa xác minh tuyển dụng. Không làm thay đổi điểm CV-JD.",
            },
        }
    except Exception as exc:
        return {
            "retrieval_status": "error",
            "samples": {
                "jd_samples": [],
                "cv_samples": [],
                "actual_counts": {"jd": 0, "cv": 0},
                "source": "none",
                "reasons": [f"Lỗi đọc chỉ mục mẫu: {exc}"],
                "disclaimer": "Mẫu tham khảo, chưa xác minh tuyển dụng. Không làm thay đổi điểm CV-JD.",
            },
        }

    if payload.get("index_version") != INDEX_VERSION:
        return {
            "retrieval_status": "unavailable",
            "samples": {
                "jd_samples": [],
                "cv_samples": [],
                "actual_counts": {"jd": 0, "cv": 0},
                "source": "none",
                "reasons": ["Phiên bản chỉ mục không khớp policy hiện tại."],
                "disclaimer": "Mẫu tham khảo, chưa xác minh tuyển dụng. Không làm thay đổi điểm CV-JD.",
            },
        }

    # Chỉ dùng vector nếu số vector khớp số chunk và có model hợp lệ.
    usable_embeddings = (
        embeddings
        if embeddings is not None and len(embeddings) == len(payload.get("chunks", []))
        else None
    )

    resolved_industry = industry_code or infer_industry_for_jd(jd_requirements, job_position=job_position)

    jd_samples, jd_reasons = _search_one_kind(
        kind="jd",
        query=query,
        payload=payload,
        embeddings=usable_embeddings,
        model=model,
        industry_code=resolved_industry,
        top_k=top_k,
    )
    cv_samples, cv_reasons = _search_one_kind(
        kind="cv",
        query=query,
        payload=payload,
        embeddings=usable_embeddings,
        model=model,
        industry_code=resolved_industry,
        top_k=top_k,
    )

    all_reasons = jd_reasons + cv_reasons
    status = "complete" if (jd_samples or cv_samples) else "empty"
    return {
        "retrieval_status": status,
        "samples": {
            "jd_samples": jd_samples,
            "cv_samples": cv_samples,
            "actual_counts": {"jd": len(jd_samples), "cv": len(cv_samples)},
            "source": f"local_index:v{payload.get('index_version')}",
            "reasons": all_reasons,
            "disclaimer": "Mẫu tham khảo, chưa xác minh tuyển dụng. Không làm thay đổi điểm CV-JD.",
        },
    }
