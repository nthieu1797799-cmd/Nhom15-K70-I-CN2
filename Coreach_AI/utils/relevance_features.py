"""Trích xuất đặc trưng dùng chung giữa lúc huấn luyện (training) và suy luận (inference) để tránh lệch phân phối."""

from __future__ import annotations

import re
import unicodedata

_WORD_RE = re.compile(r"[a-zA-Z0-9À-ỹ+#.]+")
_VI_DIACRITIC_RE = re.compile(
    r"[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]",
    re.IGNORECASE,
)

_STOPWORDS = {
    "có", "kỹ", "kĩ", "năng", "kinh", "nghiệm", "ưu", "tiên", "bắt", "buộc",
    "yêu", "cầu", "tối", "thiểu", "ít", "nhất", "tháng", "năm", "làm", "việc",
    "với", "trong", "về", "và", "hoặc", "các", "của", "cho", "được", "biết",
    "thành", "thạo", "sử", "dụng", "khả", "tại", "vị", "trí", "tốt", "môn",
    "công", "ty", "ứng", "viên", "đang", "là", "đã", "từng", "một", "những",
    "cần", "nhiều", "cao", "dạy", "chuyên",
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

# Cầu nối miền CNTT / phần mềm song ngữ Việt <-> Anh (chỉ áp dụng cho tiêu chí tổng quát, không vượt qua kỹ năng chuyên biệt).
_IT_FOUNDATION_QUERY_RE = re.compile(
    r"(?:\b(?:kiến\s+thức\s+nền\s+tảng\s+về\s+(?:công\s+nghệ\s+thông\s+tin|cntt|phần\s+mềm)|"
    r"nền\s+tảng\s+(?:về\s+)?(?:công\s+nghệ\s+thông\s+tin|cntt|phần\s+mềm|lập\s+trình)|"
    r"công\s+nghệ\s+thông\s+tin\s+và\s+phần\s+mềm|"
    r"software\s+engineering\s+fundamentals?|computer\s+science\s+fundamentals?)\b)",
    re.IGNORECASE,
)
_IT_FOUNDATION_CV_RE = re.compile(
    r"(?:\b(?:software\s+engineer(?:ing)?|full[\s\-]?stack\s+(?:engineer|developer)|"
    r"backend\s+(?:engineer|developer)|frontend\s+(?:engineer|developer)|"
    r"computer\s+science|information\s+technology|kỹ\s+thuật\s+phần\s+mềm|công\s+nghệ\s+thông\s+tin|"
    r"fastapi|next\.?js|typescript|postgresql|rest\s+apis?|django|spring\s+boot)\b)",
    re.IGNORECASE,
)

_ENTERPRISE_DEPLOY_QUERY_RE = re.compile(
    r"(?:\b(?:triển\s+khai\s+(?:hệ\s+thống\s+)?phần\s+mềm|hệ\s+thống\s+quản\s+lý\s+doanh\s+nghiệp|"
    r"triển\s+khai.*hệ\s+thống\s+quản\s+lý|hỗ\s+trợ\s+kỹ\s+thuật.*(?:phần\s+mềm|hệ\s+thống)|"
    r"vận\s+hành\s+(?:các\s+)?hệ\s+thống\s+phần\s+mềm|enterprise\s+(?:software|systems?)\s+deployment)\b)",
    re.IGNORECASE,
)
_ENTERPRISE_DEPLOY_CV_RE = re.compile(
    r"(?:\b(?:internal\s+(?:operations\s+)?platforms?|on[\s\-]?premise.*enterprises?|enterprises?.*platforms?|"
    r"admin\s+(?:panel|crm)|crm|erp|plm|mes|built\s+and\s+launched|moving\s+spreadsheet\s+workflows?\s+into\s+web|"
    r"triển\s+khai\s+(?:hệ\s+thống|phần\s+mềm)|vận\s+hành\s+hệ\s+thống|hệ\s+thống\s+quản\s+lý\s+doanh\s+nghiệp|"
    r"hỗ\s+trợ\s+kỹ\s+thuật|production\s+deployment)\b)",
    re.IGNORECASE,
)

# Cầu nối kỹ năng mềm có bằng chứng hành vi thực tế trong CV (luôn trả mức partial = Cần làm rõ).
_ANALYTICAL_QUERY_RE = re.compile(
    r"(?:\b(?:tư\s+duy\s+logic|phân\s+tích\s+và\s+giải\s+quyết\s+vấn\s+đề|giải\s+quyết\s+vấn\s+đề|"
    r"analytical\s+thinking|problem[\s\-]+solving)\b)",
    re.IGNORECASE,
)
_ANALYTICAL_CV_RE = re.compile(
    r"(?:\b(?:cutting\s+processing\s+time|workflow|requirements?\s+and\s+uat|idempotent|locking|"
    r"async\s+pipelines?|schema[\s\-]?based\s+extraction|optimiz\w*|troubleshoot\w*|debug\w*|architect\w*|"
    r"phân\s+tích\s+yêu\s+cầu|tối\s+ưu\s+hóa|giải\s+quyết\s+vấn\s+đề)\b)",
    re.IGNORECASE,
)

_TEAMWORK_QUERY_RE = re.compile(
    r"(?:\b(?:giao\s+tiếp|phối\s+hợp\s+và\s+làm\s+việc\s+nhóm|làm\s+việc\s+nhóm|teamwork|collaboration|communication)\b)",
    re.IGNORECASE,
)
_TEAMWORK_CV_RE = re.compile(
    r"(?:\b(?:worked\s+with\s+\w+|collaborat\w*|cross[\s\-]?functional|with\s+bas?\b|teams?\s+actually\s+use|"
    r"production\s+and\s+design\s+departments?|stakeholders?|phối\s+hợp\s+với|làm\s+việc\s+nhóm)\b)",
    re.IGNORECASE,
)

_OWNERSHIP_QUERY_RE = re.compile(
    r"(?:\b(?:chủ\s+động|ham\s+học\s+hỏi|tinh\s+thần\s+trách\s+nhiệm|proactive|ownership|self[\s\-]?motivated)\b)",
    re.IGNORECASE,
)
_OWNERSHIP_CV_RE = re.compile(
    r"(?:\b(?:owns\s+delivery|end[\s\-]+to[\s\-]+end|owned\s+\w+|co[\s\-]?founder|shipped\s+\w+|"
    r"chủ\s+động\s+(?:triển\s+khai|xây\s+dựng|phối\s+hợp)|tinh\s+thần\s+trách\s+nhiệm)\b)",
    re.IGNORECASE,
)


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", str(text or "")).casefold().split())


def is_cross_lingual_vi_en(text_a: str, text_b: str) -> bool:
    """Phát hiện cặp câu chéo ngôn ngữ Việt <-> Anh để không phạt oan độ trùng từ khóa mặt chữ."""
    a_vi = bool(_VI_DIACRITIC_RE.search(text_a or ""))
    b_vi = bool(_VI_DIACRITIC_RE.search(text_b or ""))
    if a_vi == b_vi:
        return False
    other = text_b if a_vi else text_a
    ascii_words = re.findall(r"[A-Za-z]{2,}", other or "")
    return len(ascii_words) >= 2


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


def has_strong_domain_match(query_text: str, evidence_text: str, evidence_section: str = "") -> bool:
    """Xác nhận mức đáp ứng rõ ràng (matched) cho các yêu cầu chuyên môn tổng quát có bằng chứng xác thực."""
    if evidence_section not in {"experience", "projects", "education", "skills", "summary"}:
        return False
    q = _norm(query_text)
    e = _norm(evidence_text)
    if _IT_FOUNDATION_QUERY_RE.search(q) and _IT_FOUNDATION_CV_RE.search(e):
        return True
    if (
        evidence_section in {"experience", "projects", "summary"}
        and _ENTERPRISE_DEPLOY_QUERY_RE.search(q)
        and _ENTERPRISE_DEPLOY_CV_RE.search(e)
    ):
        return True
    return False


def has_domain_bridge(query_text: str, evidence_text: str) -> bool:
    """Kiểm tra cầu nối ngữ nghĩa miền xác thực (giáo dục Việt Nam, CNTT song ngữ Việt-Anh, hành vi công việc)."""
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
    if _IT_FOUNDATION_QUERY_RE.search(q) and _IT_FOUNDATION_CV_RE.search(e):
        return True
    if _ENTERPRISE_DEPLOY_QUERY_RE.search(q) and _ENTERPRISE_DEPLOY_CV_RE.search(e):
        return True
    if _ANALYTICAL_QUERY_RE.search(q) and _ANALYTICAL_CV_RE.search(e):
        return True
    if _TEAMWORK_QUERY_RE.search(q) and _TEAMWORK_CV_RE.search(e):
        return True
    if _OWNERSHIP_QUERY_RE.search(q) and _OWNERSHIP_CV_RE.search(e):
        return True
    return False


def extract_semantic_pair_features(
    query_text: str,
    evidence_text: str,
    evidence_section: str,
    cosine_sim: float,
) -> list[float]:
    """Tạo vector 9 đặc trưng ổn định cho bộ hiệu chỉnh khớp ngữ nghĩa (hỗ trợ cả cặp chéo ngôn ngữ Việt-Anh)."""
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
    core_sec = 1.0 if evidence_section in {"experience", "skills", "projects", "certifications", "education", "awards", "summary"} else 0.0
    bridge = 1.0 if has_domain_bridge(query_text, evidence_text) else 0.0
    cross_lingual = 1.0 if is_cross_lingual_vi_en(query_text, evidence_text) else 0.0

    return [
        float(cosine_sim),
        float(overlap_ratio),
        float(min(len(shared_bg), 3)),
        float(min(min_toks, 10)),
        float(min(min_chars, 80)) / 40.0,
        float(min(len(q_toks), 12)) / 12.0,
        core_sec,
        bridge,
        cross_lingual,
    ]
