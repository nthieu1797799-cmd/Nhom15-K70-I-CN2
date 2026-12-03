"""Che thông tin định danh cá nhân (PII) trước khi gửi AI tư vấn hoặc lập chỉ mục mẫu (BR-PR-01)."""

from __future__ import annotations

import re
from typing import Any

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
URL_RE = re.compile(r"(?:https?://|www\.|(?:linkedin|github|facebook|gitlab)\.com/)\S+", re.IGNORECASE)
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?84|0)(?:[\s.\-]?\d){8,10}(?!\d)|"
    r"(?<!\d)\+\d{1,3}[\s.\-]?\(?\d{2,4}\)?[\s.\-]?\d{3,4}[\s.\-]?\d{3,4}(?!\d)"
)
ID_DOC_RE = re.compile(
    r"(?i)\b(?:cccd|cmnd|passport|hộ chiếu|mã định danh|citizen id|ssn)\s*[:#\-]?\s*[A-Z0-9\-]{6,15}\b|"
    r"(?<!\d)\b\d{9,12}\b(?!\d)"
)
LABELED_NAME_RE = re.compile(
    r"(?im)^((?:họ\s*(?:và\s*)?tên|họ\s*tên|full\s*name|candidate\s*name|ứng\s*viên|candidate)\s*[:：\-]\s*)(.+)$"
)
LABELED_ADDRESS_RE = re.compile(
    r"(?im)^((?:địa\s*chỉ|chỗ\s*ở|address|nơi\s*sinh)\s*[:：\-]\s*)(.+)$"
)
LABELED_DOB_RE = re.compile(
    r"(?im)^((?:ngày\s*sinh|năm\s*sinh|dob|date\s*of\s*birth|birth\s*date)\s*[:：\-]\s*)(.+)$"
)
HEADER_NAME_RE = re.compile(
    r"^[A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĂĐĨŨƠƯẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲỴÝỶỸ]"
    r"[a-zàáâãèéêìíòóôõùúăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵýỷỹ]+"
    r"(?:\s+[A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĂĐĨŨƠƯẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲỴÝỶỸ]"
    r"[a-zàáâãèéêìíòóôõùúăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵýỷỹ]+){1,4}$"
)
NON_NAME_WORDS = {
    "curriculum", "vitae", "resume", "hồ", "sơ", "kỹ", "năng", "kinh", "nghiệm",
    "học", "vấn", "dự", "án", "mục", "tiêu", "giới", "thiệu", "chứng", "chỉ",
    "work", "experience", "technical", "skills", "education", "projects", "summary",
    "software", "engineer", "developer", "backend", "frontend", "fullstack", "data",
    "analyst", "scientist", "devops", "manager", "designer", "tester", "intern",
    "senior", "junior", "fresher", "lập", "trình", "viên", "nhân", "chuyên",
    "kế", "toán", "python", "java", "react", "docker", "quản", "lý",
}


def _looks_like_person_name(line: str) -> bool:
    if not line or "[" in line or not HEADER_NAME_RE.match(line):
        return False
    tokens = {tok.casefold() for tok in line.split()}
    return not bool(tokens & NON_NAME_WORDS)


def anonymize_text(text: str, *, redact_top_name: bool = False) -> tuple[str, dict[str, int]]:
    """Che email, SĐT, liên kết, mã định danh, địa chỉ, ngày sinh và (tùy chọn) tên ứng viên ở đầu CV."""
    if not text:
        return "", {}
    counts: dict[str, int] = {}

    def _sub(pattern: re.Pattern[str], repl: Any, key: str, source: str) -> str:
        updated, n = pattern.subn(repl, source)
        if n:
            counts[key] = counts.get(key, 0) + n
        return updated

    cleaned = text
    cleaned = _sub(EMAIL_RE, "[EMAIL]", "email", cleaned)
    cleaned = _sub(URL_RE, "[URL]", "url", cleaned)
    cleaned = _sub(PHONE_RE, "[PHONE]", "phone", cleaned)
    cleaned = _sub(ID_DOC_RE, "[ID]", "id_number", cleaned)
    cleaned = _sub(LABELED_NAME_RE, r"\1[REDACTED]", "labeled_name", cleaned)
    cleaned = _sub(LABELED_ADDRESS_RE, r"\1[REDACTED]", "address", cleaned)
    cleaned = _sub(LABELED_DOB_RE, r"\1[REDACTED]", "dob", cleaned)

    if redact_top_name:
        lines = cleaned.splitlines()
        for idx in range(min(3, len(lines))):
            stripped = lines[idx].strip()
            if _looks_like_person_name(stripped):
                lines[idx] = "[CANDIDATE_NAME]"
                counts["top_name"] = counts.get("top_name", 0) + 1
                break
        cleaned = "\n".join(lines)

    return cleaned, counts


def redact_pii(text: str, *, redact_top_name: bool = False) -> str:
    """Che PII trong văn bản đầu vào; hỗ trợ che tên dòng đầu cho CV."""
    masked, _ = anonymize_text(text, redact_top_name=redact_top_name)
    return masked
