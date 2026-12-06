"""So khớp từng dòng yêu cầu JD với bằng chứng trong CV, rồi tính điểm theo trạng thái."""
import json
import re
import unicodedata
from pathlib import Path

from .scoring import calculate_score


ALIAS_FILE = Path(__file__).resolve().parents[1] / "data" / "skill_aliases.json"
RELATED_THRESHOLD = 0.55
SIMPLE_SKILL_PREFIX = r"(?:biết|thành thạo|có kỹ năng|sử dụng|knowledge of|proficiency in)\s+"


def normalize(text):
    """Chuẩn hóa Unicode, chữ hoa/thường và khoảng trắng để so sánh các câu nhất quán."""
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def contains_term(text, term):
    """Kiểm tra một thuật ngữ có xuất hiện độc lập trong câu bằng biểu thức chính quy; trả True hoặc False."""
    return re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text) is not None


def split_lines(text):
    """Tách văn bản thành dòng yêu cầu hoặc bằng chứng; bỏ dấu đầu dòng, dòng trống và dòng trùng."""
    lines = (line.strip(" \t-•*") for line in text.splitlines())
    return list(dict.fromkeys(line for line in lines if line))


def match_cv_jd(cv_text, jd_text, model):
    """Nhận cv_text, jd_text và model; trả overall_score cùng criteria theo từng dòng JD dựa trên từ khóa và độ tương đồng câu."""
    requirements = split_lines(jd_text)
    chunks = split_lines(cv_text)
    if not requirements or not chunks:
        raise ValueError("CV and job description must both contain text.")

    aliases = json.loads(ALIAS_FILE.read_text(encoding="utf-8"))
    cv_lines = [normalize(chunk) for chunk in chunks]
    vectors = model.encode(requirements + chunks, normalize_embeddings=True)
    similarities = vectors[:len(requirements)] @ vectors[len(requirements):].T

    criteria = []
    for requirement, scores in zip(requirements, similarities):
        normalized = normalize(requirement).rstrip(".:;")
        skill_name = re.sub(rf"^{SIMPLE_SKILL_PREFIX}", "", normalized)
        related_terms = []
        simple_terms = []
        for skill, names in aliases.items():
            if any(contains_term(normalized, normalize(name)) for name in names):
                related_terms.extend(normalize(name) for name in names)
            if skill_name in {normalize(name) for name in [skill, *names]}:
                simple_terms.extend(normalize(name) for name in names)

        exact = [i for i, line in enumerate(cv_lines) if line.rstrip(".:;") == normalized]
        skill_hits = [
            i for i, line in enumerate(cv_lines)
            if any(contains_term(line, term) for term in simple_terms)
            and not re.search(r"\b(?:chưa|không|no|not|without)\b", line)
        ]
        related = [
            i for i, line in enumerate(cv_lines)
            if any(contains_term(line, term) for term in related_terms)
        ]

        if exact or skill_hits:
            best = max(exact or skill_hits, key=lambda i: scores[i])
            status = "matched"
        else:
            best = max(related, key=lambda i: scores[i]) if related else int(scores.argmax())
            status = "partial" if related or scores[best] >= RELATED_THRESHOLD else "missing"

        criteria.append({
            "requirement": requirement,
            "status": status,
            "evidence": chunks[best] if status != "missing" else "",
            "similarity": round(float(scores[best]), 3),
        })

    return {"overall_score": calculate_score(criteria), "criteria": criteria}
