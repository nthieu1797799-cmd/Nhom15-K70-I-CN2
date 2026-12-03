"""Quy tắc ngành dùng chung cho nhập mới và chuẩn hóa dữ liệu cũ; không gọi AI."""
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata


def normalize_label(value):
    """Chuẩn hóa hoa/thường, Unicode và dấu gạch; giữ dấu tiếng Việt để tránh gán nhầm."""
    text = unicodedata.normalize("NFC", str(value or "")).casefold()
    text = re.sub(r"[-–—_]", " ", text)
    return " ".join(text.strip(" []'\"").split())


INDUSTRIES = json.loads((Path(__file__).resolve().parents[1] / "data" / "industries.json")
                       .read_text(encoding="utf-8"))
ALIASES = {}
for code, info in INDUSTRIES.items():
    for alias in [info["name"], *info["aliases"]]:
        key = normalize_label(alias)
        if key in ALIASES and ALIASES[key] != code:
            raise ValueError(f"Nhãn ngành bị trùng giữa hai nhóm: {alias}")
        ALIASES[key] = code


@lru_cache(maxsize=8192)
def classify_industry(label):
    """Trả (mã, lý do). NULL/None là chờ kiểm tra; other chỉ dùng cho nhãn ngoài phạm vi đã biết.

    Chỉ gán khi toàn bộ nhãn ánh xạ rõ vào cùng một nhóm. Không dò chuỗi con
    (ví dụ 'IT' trong 'hospitality'), không suy đoán từ tên hoặc nội dung CV.
    Nhãn ghép nhiều nhóm hoặc còn thành phần chưa biết đều để chờ kiểm tra.
    """
    normalized = normalize_label(label)
    if normalized in ("", "chưa xác định", "unknown", "n/a", "none", "null"):
        return None, "missing_label"
    if normalized in ALIASES:
        return ALIASES[normalized], "matched_alias"
    parts = [normalize_label(part) for part in re.split(r"[,;/|]", str(label)) if part.strip()]
    codes = {ALIASES.get(part) for part in parts}
    if None in codes or not codes:
        return None, "unknown_label"
    if len(codes) != 1:
        return None, "multiple_groups"
    return codes.pop(), "matched_components"
