"""Trích xuất đặc trưng dùng chung giữa lúc huấn luyện (training) và suy luận (inference) để tránh lệch phân phối."""

from __future__ import annotations

import re
import unicodedata

_WORD_RE = re.compile(r"[a-zA-Z0-9À-ỹ+#.]+")

_STOPWORDS = {
    "có", "kỹ", "kĩ", "năng", "kinh", "nghiệm", "ưu", "tiên", "bắt", "buộc",
    "yêu", "cầu", "tối", "thiểu", "ít", "nhất", "tháng", "năm", "làm", "việc",
    "với", "trong", "về", "và", "hoặc", "các", "của", "cho", "được", "biết",
    "thành", "thạo", "sử", "dụng", "khả", "tại", "vị", "trí", "tốt", "môn",
    "công", "ty", "ứng", "viên", "đang", "là", "đã", "từng", "một", "những",
    "cần", "nhiều", "cao", "dạy", "hệ", "thống", "phần", "mềm", "chuyên",
    "dành", "đối", "tượng", "sắp", "xếp", "theo", "mỗi", "từ", "đến",
    "must", "have", "required", "preferred", "minimum", "least", "experience",
    "skills", "skill", "years", "year", "months", "month", "good", "strong",
    "with", "and", "or", "in", "for", "the", "of", "to", "a", "an",
}

_AMBIGUOUS_SINGLE = {
    "lý", "chính", "học", "sinh", "viên", "nhân", "sự", "nghiệp", "trình", "độ",
    "hành", "quản", "tài", "công", "tâm", "vật", "pháp", "kinh", "doanh", "trung",
    "tiếp", "giao", "phân", "tích", "thiết", "kế", "phát", "triển", "giờ", "lịch",
}

_GRADE_QUERY_RE = re.compile(
    r"(?:\b(?:học\s+sinh\s+(?:từ\s+)?(?:lớp\s*)?\d{1,2}\s*(?:[-–—~]|đến|tới|to)\s*(?:lớp\s*)?\d{1,2}|"
    r"(?:từ\s+)?lớp\s*\d{1,2}\s*(?:[-–—~]|đến|tới|to)\s*(?:lớp\s*)?\d{1,2}|"
    r"học\s+sinh\s+phổ\s+thông|tiểu\s+học|trung\s+học|thcs|thpt|cấp\s*[123]|k-?12|grades?\s*\d{1,2}\s*[-–to]+\s*\d{1,2})\b)",
    re.IGNORECASE,
)
_GRADE_CV_RE = re.compile(
    r"(?:\b(?:thpt|thcs|tiểu\s+học|trung\s+học|cấp\s*[123]|lớp\s*(?:[1-9]|1[0-2])\b|trường\s+thpt|trường\s+thcs)\b)",
    re.IGNORECASE,
)
_FLEX_QUERY_RE = re.compile(r"\b(?:lịch\s+(?:dạy|học)\s+linh\s+(?:hoạt|động)|linh\s+hoạt|linh\s+động)\b", re.IGNORECASE)
_FLEX_CV_RE = re.compile(r"\b(?:linh\s+hoạt|linh\s+động|chủ\s+động\s+thời\s+gian)\b", re.IGNORECASE)
_TUTOR_QUERY_RE = re.compile(r"\b(?:gia\s+sư|trợ\s+giảng|giảng\s+dạy|dạy\s+kèm)\b", re.IGNORECASE)
_TUTOR_CV_RE = re.compile(r"\b(?:gia\s+sư|trợ\s+giảng|dạy\s+gia\s+sư|dạy\s+kèm|dạy\s+\d+\s+em)\b", re.IGNORECASE)
_A01_QUERY_RE = re.compile(r"\b(?:toán|vật\s+lý|vật\s+lí|tiếng\s+anh)\b", re.IGNORECASE)
_A01_CV_RE = re.compile(r"\bkhối\s*a01\b", re.IGNORECASE)
_A00_QUERY_RE = re.compile(r"\b(?:toán|vật\s+lý|vật\s+lí|hóa\s+học)\b", re.IGNORECASE)
_A00_CV_RE = re.compile(r"\bkhối\s*a00\b", re.IGNORECASE)


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", str(text or "")).casefold().split())


def content_tokens(text: str) -> list[str]:
    tokens: list[str] = []
    for raw in _WORD_RE.findall(_norm(text)):
        tok = raw.strip(".")
        if len(tok) < 2 or tok.isdigit() or tok in _STOPWORDS:
            continue
        tokens.append(tok)
    return list(dict.fromkeys(tokens))


def bigrams(text: str) -> set[str]:
    words = [raw.strip(".") for raw in _WORD_RE.findall(_norm(text)) if len(raw.strip(".")) >= 2]
    return {f"{words[i]} {words[i + 1]}" for i in range(len(words) - 1)}


def has_domain_bridge(query_text: str, evidence_text: str) -> bool:
    """Kiểm tra cầu nối ngữ nghĩa miền Việt Nam xác thực (vd lớp 1-12 <-> THCS/THPT, khối A01 <-> Toán/Lý/Anh)."""
    q = _norm(query_text)
    e = _norm(evidence_text)
    if _GRADE_QUERY_RE.search(q) and _GRADE_CV_RE.search(e):
        return True
    if _FLEX_QUERY_RE.search(q) and _FLEX_CV_RE.search(e):
        return True
    if _TUTOR_QUERY_RE.search(q) and _TUTOR_CV_RE.search(e):
        # Đảm bảo không bắc cầu nhầm nếu câu hỏi nêu một môn học cụ thể (vd Hóa học) nhưng CV chỉ nêu Lịch sử.
        if re.search(r"\b(?:hóa\s+học|tiếng\s+anh|lịch\s+sử|địa\s+lý|sinh\s+học)\b", q):
            return False
        return True
    if _A01_QUERY_RE.search(q) and _A01_CV_RE.search(e):
        return True
    if _A00_QUERY_RE.search(q) and _A00_CV_RE.search(e):
        return True
    return False


def extract_semantic_pair_features(
    query_text: str,
    evidence_text: str,
    evidence_section: str,
    cosine_sim: float,
) -> list[float]:
    """Tạo vector 8 đặc trưng ổn định cho bộ hiệu chỉnh khớp ngữ nghĩa."""
    q_toks = content_tokens(query_text)
    e_toks = content_tokens(evidence_text)
    q_set = set(q_toks)
    e_set = set(e_toks)

    shared_bg = bigrams(query_text) & bigrams(evidence_text)
    bg_words = {w for bg in shared_bg for w in bg.split()}
    matched_toks = {
        tok for tok in (q_set & e_set)
        if not (tok in _AMBIGUOUS_SINGLE and tok not in bg_words)
    }

    overlap_ratio = len(matched_toks) / max(1, len(q_set))
    min_toks = min(len(q_toks), len(e_toks))
    min_chars = min(len(query_text.strip()), len(evidence_text.strip()))
    core_sec = 1.0 if evidence_section in {"experience", "skills", "projects", "certifications", "education", "awards"} else 0.0
    bridge = 1.0 if has_domain_bridge(query_text, evidence_text) else 0.0

    return [
        float(cosine_sim),
        float(overlap_ratio),
        float(min(len(shared_bg), 3)),
        float(min(min_toks, 10)),
        float(min(min_chars, 80)) / 40.0,
        float(min(len(q_toks), 12)) / 12.0,
        core_sec,
        bridge,
    ]
