"""Bóc tách có cấu trúc CV và JD kèm bằng chứng truy ngược nguồn (E-02: FR-07 đến FR-14)."""

from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata
from typing import Any

from utils.contracts import (
    CVProfile,
    Employment,
    Evidence,
    JDRequirement,
    SkillFact,
    current_snapshot_month,
)
from utils.parser import SECTION_HEADINGS, clean_text
from utils.privacy import HEADER_NAME_RE, NON_NAME_WORDS, redact_pii
from utils.relevance_model import predict_cv_line_is_noise, predict_jd_line_is_noise

TAXONOMY_FILE = Path(__file__).resolve().parents[1] / "data" / "skill_taxonomy.json"

PRIORITY_ORDER = {"required": 3, "preferred": 2, "unspecified": 1}

JD_SECTION_HEADINGS = {
    "requirements": {
        "yeu cau", "yeu cau cong viec", "yeu cau ung vien", "tieu chi tuyen dung",
        "requirements", "job requirements", "qualifications", "skills required",
        "what we are looking for", "must have", "kinh nghiem & ky nang",
    },
    "responsibilities": {
        "mo ta cong viec", "nhiem vu", "trach nhiem", "cong viec chinh",
        "job description", "responsibilities", "what you will do", "duties",
    },
    "benefits": {
        "quyen loi", "phuc loi", "che do dai ngo", "luong thuong",
        "benefits", "perks", "what we offer", "compensation",
    },
    "company_intro": {
        "gioi thieu cong ty", "ve chung toi", "ve cong ty", "thong tin cong ty",
        "about us", "about the company", "company overview", "who we are",
    },
}

BENEFIT_PATTERNS = re.compile(
    r"(?:\b(?:mức lương|lương thưởng|thu nhập|thưởng tháng|bảo hiểm|bhxh|bhyt|văn phòng đẹp|"
    r"nghỉ phép|du lịch công ty|team building|khám sức khỏe|ăn trưa|gửi xe|phụ cấp|"
    r"salary|compensation|bonus|insurance|paid leave|company trip|nice office|"
    r"được đào tạo|hỗ trợ đào tạo|sẽ được đào tạo|sẽ được training|training provided|"
    r"will be trained|cung cấp khóa học)\b)",
    re.IGNORECASE,
)

COMPANY_INTRO_PATTERNS = re.compile(
    r"(?:\b(?:chúng tôi là|công ty chúng tôi|tự hào là|thành lập năm|"
    r"we are a leading|our company|founded in)\b)",
    re.IGNORECASE,
)

NON_REQUIREMENT_PATTERNS = re.compile(
    r"(?:\b(?:không\s+yêu\s+cầu\s+(?:bằng\s+cấp|kinh\s+nghiệm|ngoại\s+ngữ|giới\s+tính)|"
    r"chưa\s+yêu\s+cầu\s+kinh\s+nghiệm|no\s+(?:degree|experience)\s+required)\b)",
    re.IGNORECASE,
)

MARKETING_SLOGAN_PATTERNS = re.compile(
    r"(?:\b(?:học\s+mọi\s+lúc|tiến\s+bộ\s+mỗi\s+ngày|không\s+lo\s+bỏ\s+lỡ\s+bài|bỏ\s+lỡ\s+bài|"
    r"đăng\s+ký\s+ngay(?:\s+hôm\s+nay)?|liên\s+hệ\s+ngay|inbox\s+ngay|chủ\s+động\s+theo\s+bạn|"
    r"học\s+linh\s+hoạt(?:\s*[–\-]\s*hiệu\s+quả)?|ưu\s+đãi\s+học\s+phí|học\s+thử\s+miễn\s+phí)\b|"
    r"^\s*(?:tuyển\s+sinh|hiệu\s+quả|không\s+lo|học\s+mọi\s+lúc|tiến\s+bộ\s+mỗi\s+ngày)\s*[!.]*\s*$)",
    re.IGNORECASE,
)

CUSTOMER_POLICY_PATTERNS = re.compile(
    r"(?:\b(?:đổi\s+hoặc\s+hủy\s+lịch|đặt,\s*đổi\s+và\s+hủy\s+lịch|hủy\s+lịch\s+miễn\s+phí|"
    r"báo\s+trước\s+ít\s+nhất|bộ\s+phận\s+riêng\s+hỗ\s+trợ|thời\s+hạn\s+sử\s+dụng|"
    r"hoàn\s+tất\s+thanh\s+toán|học\s+viên\s+tự\s+chọn\s+lịch|mỗi\s+tuần\s+theo\s+nhu\s+cầu|"
    r"mỗi\s+buổi\s+học\s+từ|khóa\s+học\s+có\s+thời\s+hạn|trong\s+khung\s+giờ\s+\d{1,2}:\d{2}|"
    r"học\s+từ\s+thứ\s+2\s+đến\s+chủ\s+nhật)\b|"
    r"^\s*\d+\s*[-–]\s*\d+\s*phút\s*$)",
    re.IGNORECASE,
)

MOVEMENT_AWARD_PATTERNS = re.compile(
    r"(?:\b(?:học\s+sinh\s+3\s+tốt|thanh\s+niên\s+tiên\s+tiến|làm\s+theo\s+lời\s+bác|"
    r"liên\s+hiệp\s+thanh\s+niên|đại\s+biểu\s+tham\s+gia\s+đại\s+hội|"
    r"giấy\s+khen\s+hoàn\s+thành\s+xuất\s+sắc\s+nhiệm\s+vụ|chủ\s+tịch\s+huyện|đoàn\s+viên\s+ưu\s+tú)\b)",
    re.IGNORECASE,
)

_VN_EXAM_BLOCK_SKILLS: list[tuple[re.Pattern[str], list[str]]] = [
    (re.compile(r"\bkhối\s*a01\b", re.IGNORECASE), ["Toán học", "Vật lý", "Tiếng Anh"]),
    (re.compile(r"\bkhối\s*a00\b", re.IGNORECASE), ["Toán học", "Vật lý", "Hóa học"]),
    (re.compile(r"\bkhối\s*d01\b", re.IGNORECASE), ["Toán học", "Tiếng Anh"]),
    (re.compile(r"\bkhối\s*b00\b", re.IGNORECASE), ["Toán học", "Hóa học"]),
]

_POSTER_SUBJECT_TOKEN_MAP = {
    "toan": "Toán học",
    "mon toan": "Toán học",
    "toan hoc": "Toán học",
    "ly": "Vật lý",
    "li": "Vật lý",
    "vat ly": "Vật lý",
    "vat li": "Vật lý",
    "hoa": "Hóa học",
    "hoa hoc": "Hóa học",
    "anh": "Tiếng Anh",
    "tieng anh": "Tiếng Anh",
    "van": "Ngữ văn",
    "sinh": "Sinh học",
}

_EXTRA_NON_PERSON_NAME_TOKENS = {
    "gia", "su", "sư", "online", "offline", "lien", "liên", "he", "hệ",
    "hoc", "học", "van", "vấn", "ki", "kĩ", "ky", "kỹ", "nang", "năng",
    "kinh", "nghiem", "nghiệm", "thanh", "thành", "tich", "tích", "noi", "nổi",
    "bat", "bật", "giai", "giải", "thuong", "thưởng", "now", "present",
    "tuyen", "tuyển", "sinh", "dung", "dụng", "mo", "mô", "ta", "tả",
    "cong", "công", "viec", "việc", "yeu", "yêu", "cau", "cầu", "tro", "trợ",
    "giang", "giảng", "vien", "viên", "chuyen", "chuyên", "thuc", "thực",
    "tap", "tập", "sinh", "dai", "đại", "cao", "dang", "đẳng",
    "toan", "toán", "ly", "lý", "hoa", "hóa", "anh", "van", "văn",
}

_HANGING_END_WORDS = {
    "tu", "từ", "cho", "cua", "của", "voi", "với", "trong", "ho", "hỗ", "tro", "trợ",
    "mien", "miễn", "phi", "phí", "khong", "không", "lo", "va", "và", "hoac", "hoặc",
    "hoc", "học", "sinh", "thang", "tháng", "buoi", "buổi", "nhat", "nhật",
}

CERTIFICATION_CUE_PATTERNS = re.compile(
    r"(?:\b(?:chứng\s+chỉ|chứng\s+nhận|certified|certification|certificate|license|licence)\b)",
    re.IGNORECASE,
)

PROFICIENCY_REQUIRED_PATTERNS = re.compile(
    r"(?:\b(?:thành\s+thạo|nắm\s+vững|vững|chuyên\s+sâu|sử\s+dụng\s+thành\s+thạo|"
    r"proficient|proficiency|strong\s+(?:knowledge|skills?|experience)?|expert|advanced|fluent|mastery)\b)",
    re.IGNORECASE,
)

SCORE_METRIC_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ielts", re.compile(r"\bielts\b(?:\s*(?:từ|tối\s+thiểu|>=|≥|>|trên|tương\s+đương|score|band|:)?\s*(\d+(?:[.,]\d+)?))?", re.IGNORECASE)),
    ("toeic", re.compile(r"\btoeic\b(?:\s*(?:từ|tối\s+thiểu|>=|≥|>|trên|tương\s+đương|score|:)?\s*(\d{3,4}))?", re.IGNORECASE)),
    ("toefl", re.compile(r"\btoefl(?:\s*ibt)?\b(?:\s*(?:từ|tối\s+thiểu|>=|≥|>|trên|score|:)?\s*(\d{2,3}))?", re.IGNORECASE)),
    ("hsk", re.compile(r"\bhsk\s*([1-6])\b", re.IGNORECASE)),
    ("gpa", re.compile(r"\bgpa\b(?:\s*(?:từ|tối\s+thiểu|>=|≥|>|trên|:)?\s*(\d+(?:[.,]\d+)?))?", re.IGNORECASE)),
]

REQUIREMENT_CUES = re.compile(
    r"(?:\b(?:yêu cầu|bắt buộc|tối thiểu|ít nhất|thành thạo|có kinh nghiệm|kinh nghiệm|"
    r"tốt nghiệp|bằng cấp|chứng chỉ|ưu tiên|biết sử dụng|sử dụng thành thạo|"
    r"required|requirement|must|minimum|at least|proficient|experience|bachelor|degree|preferred)\b)",
    re.IGNORECASE,
)

REQUIRED_PATTERNS = re.compile(
    r"(?:\b(?:bắt buộc|tối thiểu|ít nhất|yêu cầu bắt buộc|must have|must|required|mandatory|minimum|at least)\b)",
    re.IGNORECASE,
)

PREFERRED_PATTERNS = re.compile(
    r"(?:\b(?:ưu tiên|lợi thế|điểm cộng|khuyến khích|nice to have|preferred|plus|advantage|bonus)\b)",
    re.IGNORECASE,
)

DESIRE_PATTERNS = re.compile(
    r"(?:\b(?:muốn học|mong muốn học|mong muốn tìm hiểu|đang tìm hiểu|dự định học|quan tâm học|"
    r"want to learn|would like to learn|eager to learn|looking to learn|interested in learning|hope to learn)\b)",
    re.IGNORECASE,
)

NEGATION_PATTERNS = re.compile(
    r"(?:\b(?:chưa dùng|chưa sử dụng|chưa từng dùng|chưa từng sử dụng|chưa có kinh nghiệm|"
    r"chưa có|chưa biết|chưa làm|không dùng|không sử dụng|không có kinh nghiệm|không biết|"
    r"chưa|không|never used|haven't used|have not used|no experience|don't know|do not know|without|not used)\b)",
    re.IGNORECASE,
)

ACADEMIC_CONTEXT_PATTERNS = re.compile(
    r"(?:\b(?:dự án học tập|đồ án|môn học|bài tập lớn|nghiên cứu khoa học|sinh viên|đại học|"
    r"course project|academic project|university project|school project|capstone|bootcamp|tự học)\b)",
    re.IGNORECASE,
)

AWARD_OR_ACTIVITY_PATTERNS = re.compile(
    r"(?:\b(?:giải\s+(?:nhất|nhì|ba|khuyến\s+khích)|học\s+sinh|thanh\s+niên\s+tiên\s+tiến|"
    r"đại\s+biểu|đại\s+hội|liên\s+hiệp\s+thanh\s+niên|đoàn\s+thanh\s+niên|giấy\s+khen|bằng\s+khen|"
    r"nhiệm\s+k[ìỳ]|á\s+khoa|thủ\s+khoa|danh\s+hiệu|cuộc\s+thi|award|honor|scholarship)\b)",
    re.IGNORECASE,
)

PURE_CONTACT_LINE_PATTERN = re.compile(
    r"^(?:(?:sđt|điện\s*thoại|phone|tel|hotline|email|mail|địa\s*chỉ|address|zalo|facebook|linkedin|github)\s*[:：\-]?\s*)?"
    r"(?:(?:\+?\d[\d\s().\-]{7,}\d)|(?:[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})|(?:https?://\S+)|(?:www\.\S+))$",
    re.IGNORECASE,
)

EXPERIENCE_INTRO_PATTERNS = re.compile(
    r"(?:\b(?:có\s+kinh\s+nghiệm\s+(?:làm|dạy|tham\s+gia)|từng\s+làm|worked\s+as|experience\s+as)\b)",
    re.IGNORECASE,
)

IN_PROGRESS_EDUCATION_PATTERNS = re.compile(
    r"(?:\b(?:sinh\s+viên|đang\s+học|điểm\s+xét\s+tuyển|hiện\s+tại|now|present|undergraduate|student|expected)\b)",
    re.IGNORECASE,
)

GRADUATED_EDUCATION_PATTERNS = re.compile(
    r"(?:\b(?:đã\s+tốt\s+nghiệp|tốt\s+nghiệp|graduated|cử\s+nhân|kỹ\s+sư|thạc\s+sĩ|tiến\s+sĩ|"
    r"bachelor|master|phd|advanced\s+diploma|higher\s+diploma|diploma|associate\s+degree)\b)",
    re.IGNORECASE,
)

AWARD_SUBHEADINGS = {
    "hoc tap", "thanh tich hoc tap", "giai thuong khac", "hoat dong khac", "khen thuong khac",
}

DURATION_PATTERN = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*\+?\s*(năm|nam|years?|yrs?|tháng|thang|months?)\b",
    re.IGNORECASE,
)

MONTH_MAP = {
    "jan": 1, "january": 1, "thang 1": 1, "t1": 1,
    "feb": 2, "february": 2, "thang 2": 2, "t2": 2,
    "mar": 3, "march": 3, "thang 3": 3, "t3": 3,
    "apr": 4, "april": 4, "thang 4": 4, "t4": 4,
    "may": 5, "thang 5": 5, "t5": 5,
    "jun": 6, "june": 6, "thang 6": 6, "t6": 6,
    "jul": 7, "july": 7, "thang 7": 7, "t7": 7,
    "aug": 8, "august": 8, "thang 8": 8, "t8": 8,
    "sep": 9, "sept": 9, "september": 9, "thang 9": 9, "t9": 9,
    "oct": 10, "october": 10, "thang 10": 10, "t10": 10,
    "nov": 11, "november": 11, "thang 11": 11, "t11": 11,
    "dec": 12, "december": 12, "thang 12": 12, "t12": 12,
}

PRESENT_TOKENS = {"hiện tại", "hien tai", "nay", "present", "current", "now", "đến nay", "den nay"}


def _ascii_fold(text: str) -> str:
    folded = unicodedata.normalize("NFD", unicodedata.normalize("NFC", text).casefold())
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return folded.replace("đ", "d")


def normalize_text(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


@lru_cache(maxsize=1)
def load_taxonomy() -> dict[str, Any]:
    """Nạp từ điển kỹ năng, quan hệ kỹ năng, vai trò và học vấn dùng chung."""
    return json.loads(TAXONOMY_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _compiled_matchers() -> dict[str, Any]:
    taxonomy = load_taxonomy()
    skill_patterns: list[tuple[str, str, re.Pattern[str]]] = []
    for canonical, info in taxonomy.get("skills", {}).items():
        for alias in info.get("aliases", []):
            flags = re.IGNORECASE
            if alias.casefold() == "học máy":
                pattern = re.compile(
                    rf"(?<![A-Za-z0-9_À-ỹ.])(?<!khoa\s){re.escape(alias)}(?!\s+tính)(?![A-Za-z0-9_À-ỹ])",
                    flags,
                )
            else:
                pattern = re.compile(
                    rf"(?<![A-Za-z0-9_À-ỹ.]){re.escape(alias)}(?![A-Za-z0-9_À-ỹ])",
                    flags,
                )
            skill_patterns.append((alias, canonical, pattern))
        for alias in info.get("case_sensitive_aliases", []):
            pattern = re.compile(
                rf"(?<![A-Za-z0-9_À-ỹ.]){re.escape(alias)}(?![A-Za-z0-9_À-ỹ])",
            )
            skill_patterns.append((alias, canonical, pattern))
    skill_patterns.sort(key=lambda item: len(item[0]), reverse=True)

    role_patterns: list[tuple[str, str, re.Pattern[str]]] = []
    for canonical, aliases in taxonomy.get("roles", {}).items():
        for alias in aliases:
            pattern = re.compile(
                rf"(?<![A-Za-z0-9_À-ỹ]){re.escape(alias)}(?![A-Za-z0-9_À-ỹ])",
                re.IGNORECASE,
            )
            role_patterns.append((alias, canonical, pattern))
    role_patterns.sort(key=lambda item: len(item[0]), reverse=True)

    edu_patterns: list[tuple[str, str, int, re.Pattern[str]]] = []
    for level_id, info in taxonomy.get("education_levels", {}).items():
        for alias in info.get("aliases", []):
            pattern = re.compile(
                rf"(?<![A-Za-z0-9_À-ỹ]){re.escape(alias)}(?![A-Za-z0-9_À-ỹ])",
                re.IGNORECASE,
            )
            edu_patterns.append((alias, level_id, int(info["rank"]), pattern))
    edu_patterns.sort(key=lambda item: len(item[0]), reverse=True)

    related_to: dict[str, list[str]] = {}
    for canonical, info in taxonomy.get("skills", {}).items():
        for parent in info.get("related_to", []):
            related_to.setdefault(parent, []).append(canonical)

    return {
        "skills": skill_patterns,
        "roles": role_patterns,
        "education": edu_patterns,
        "related_children": related_to,
    }


def _overlaps(span: tuple[int, int], occupied: list[tuple[int, int]]) -> bool:
    return any(not (span[1] <= s or span[0] >= e) for s, e in occupied)


def extract_skills(text: str) -> list[str]:
    """Tìm danh sách kỹ năng chuẩn theo thứ tự xuất hiện, tránh trùng khớp chuỗi con."""
    matchers = _compiled_matchers()["skills"]
    hits: list[tuple[int, str]] = []
    occupied: list[tuple[int, int]] = []
    for _, canonical, pattern in matchers:
        for match in pattern.finditer(text):
            span = match.span()
            if not _overlaps(span, occupied):
                occupied.append(span)
                hits.append((span[0], canonical))
    hits.sort(key=lambda item: item[0])
    return list(dict.fromkeys(skill for _, skill in hits))


def extract_roles(text: str) -> list[str]:
    """Tìm vai trò/chức danh chuẩn theo từ điển."""
    matchers = _compiled_matchers()["roles"]
    hits: list[tuple[int, str]] = []
    occupied: list[tuple[int, int]] = []
    for _, canonical, pattern in matchers:
        for match in pattern.finditer(text):
            span = match.span()
            if not _overlaps(span, occupied):
                occupied.append(span)
                hits.append((span[0], canonical))
    hits.sort(key=lambda item: item[0])
    return list(dict.fromkeys(role for _, role in hits))


def extract_education_level(text: str, *, prefer_lowest: bool = False) -> tuple[str | None, int]:
    """Trả (mã trình độ học vấn, cấp bậc số) nếu câu nêu bằng cấp; JD dùng mức tối thiểu (vd Cao đẳng/Đại học -> college)."""
    hits: list[tuple[str, int]] = []
    for _, level_id, rank, pattern in _compiled_matchers()["education"]:
        if pattern.search(text):
            hits.append((level_id, rank))
    if not hits:
        return None, 0
    return min(hits, key=lambda item: item[1]) if prefer_lowest else max(hits, key=lambda item: item[1])


def get_related_skills(target_skill: str) -> list[str]:
    """Trả các kỹ năng có quan hệ liên quan được quản lý (BR-CV-05, vd SQL -> PostgreSQL/MySQL)."""
    return list(_compiled_matchers()["related_children"].get(target_skill, []))


def _extract_duration_months(text: str) -> int | None:
    match = DURATION_PATTERN.search(text)
    if not match:
        return None
    raw_num = float(match.group(1).replace(",", "."))
    unit = _ascii_fold(match.group(2))
    if unit.startswith(("nam", "year", "yr")):
        return int(round(raw_num * 12))
    return int(round(raw_num))


def extract_score_metrics(text: str) -> list[tuple[str, float | None]]:
    """Trích các kỳ thi/chỉ số có điểm ngưỡng như IELTS 7.0, TOEIC 750, TOEFL 90, HSK 5, GPA 3.2."""
    results: list[tuple[str, float | None]] = []
    for metric, pattern in SCORE_METRIC_PATTERNS:
        for match in pattern.finditer(text):
            raw_val = match.group(1) if match.lastindex else None
            if raw_val:
                try:
                    val = float(raw_val.replace(",", "."))
                except ValueError:
                    val = None
            else:
                val = None
            results.append((metric, val))
    return results


def _line_spans(text: str) -> list[tuple[str, int, int]]:
    """Tách văn bản theo dòng và gắn offset chính xác (start, end) trên văn bản gốc."""
    spans: list[tuple[str, int, int]] = []
    cursor = 0
    for raw_line in text.splitlines(keepends=True):
        stripped = raw_line.rstrip("\r\n")
        start = cursor
        end = cursor + len(stripped)
        cursor += len(raw_line)
        if stripped.strip():
            # Cắt khoảng trắng đầu/cuối nhưng giữ offset chính xác của phần chữ.
            lead = len(stripped) - len(stripped.lstrip())
            trail = len(stripped) - len(stripped.rstrip())
            spans.append((stripped.strip(), start + lead, end - trail))
    return spans


def _split_clause_spans(line_text: str, line_start: int) -> list[tuple[str, int, int]]:
    """Tách các mệnh đề độc lập theo dấu chấm phẩy hoặc dấu chấm câu, giữ nguyên offset."""
    # Không cắt tại dấu chấm của Node.js, Next.js, Vue.js, .NET hoặc số thập phân.
    splits = [0]
    for match in re.finditer(r";|(?<![A-Za-z0-9])\.(?=\s|$)|(?<=[A-Za-z0-9À-ỹ])\.(?=\s+[A-ZÀ-Ỹa-z])", line_text):
        pos = match.start()
        prefix = line_text[max(0, pos - 6):pos].casefold()
        suffix = line_text[pos:pos + 4].casefold()
        if suffix.startswith(".js") or prefix.endswith("node") or prefix.endswith("next") or prefix.endswith("vue") or suffix.startswith(".net"):
            continue
        splits.append(match.end())
    splits.append(len(line_text))

    results: list[tuple[str, int, int]] = []
    for i in range(len(splits) - 1):
        raw_chunk = line_text[splits[i]:splits[i + 1]]
        cleaned = raw_chunk.strip(" \t-•*;.")
        if not cleaned:
            continue
        idx = raw_chunk.find(cleaned)
        abs_start = line_start + splits[i] + idx
        results.append((cleaned, abs_start, abs_start + len(cleaned)))
    return results


def _detect_jd_section(line: str) -> str | None:
    folded = _ascii_fold(line).strip(" :：-–—•")
    for sec, names in JD_SECTION_HEADINGS.items():
        if folded in names:
            return sec
    return None


def _detect_priority(clause: str) -> str:
    # Ưu tiên cụm từ "ưu tiên / nice to have" trước để tránh bị "tối thiểu" lấn át (vd: "Ưu tiên tối thiểu 1 năm Docker").
    if PREFERRED_PATTERNS.search(clause):
        return "preferred"
    if REQUIRED_PATTERNS.search(clause):
        return "required"
    return "unspecified"


def _classify_jd_clause(clause: str, current_section: str) -> str:
    if NON_REQUIREMENT_PATTERNS.search(clause):
        return "non_requirement"
    if CUSTOMER_POLICY_PATTERNS.search(clause):
        return "customer_policy"
    if MARKETING_SLOGAN_PATTERNS.search(clause):
        return "marketing_slogan"
    if BENEFIT_PATTERNS.search(clause):
        return "benefit"
    if COMPANY_INTRO_PATTERNS.search(clause):
        return "company_intro"
    if current_section == "benefits":
        return "benefit"
    if current_section == "company_intro":
        return "company_intro"
    if current_section == "responsibilities" and not REQUIREMENT_CUES.search(clause):
        return "responsibility"

    # Nếu câu không mang tín hiệu yêu cầu cứng (kỹ năng/vai trò/bằng cấp/ngưỡng), dùng mô hình ML lọc nhiễu đã huấn luyện.
    has_hard_req_signal = bool(
        extract_skills(clause)
        or extract_roles(clause)
        or extract_education_level(clause)[0]
        or extract_score_metrics(clause)
        or _extract_duration_months(clause) is not None
        or REQUIREMENT_CUES.search(clause)
        or CERTIFICATION_CUE_PATTERNS.search(clause)
        or re.search(r"\b(?:học\s+sinh\s+(?:lớp\s*)?1\s*[-–]\s*12|lớp\s+1\s*[-–]\s*12|tiểu\s+học|thcs|thpt)\b", clause, re.IGNORECASE)
    )
    if not has_hard_req_signal and current_section != "requirements":
        is_noise, _ = predict_jd_line_is_noise(clause)
        if is_noise:
            return "marketing_slogan"
    return "requirement"


def _canonical_key_for_leaf(req: JDRequirement) -> str:
    if req.operator == "min_months":
        target = req.role_id or req.skill_id or "_general_"
        return f"experience:min_months:{target}:{req.expected_value}"
    if req.operator == "min_score":
        return f"education:min_score:{req.unit or 'score'}:{req.expected_value}"
    if req.operator == "has_cert":
        target = req.skill_id or normalize_text(req.raw_text)
        return f"education:has_cert:{target}"
    if req.operator == "degree_min":
        return f"education:degree_min:{req.expected_value}"
    if req.skill_id:
        return f"skills:has:{req.skill_id}"
    if req.role_id:
        return f"experience:role:{req.role_id}"
    return f"raw:{normalize_text(req.raw_text)}"


def _split_and_or_clause(
    clause: str,
    base_id: str,
    priority: str,
    evidence_id: str,
    classification: str,
) -> JDRequirement:
    """Tách nhóm AND/OR nếu một mệnh đề chứa nhiều nhánh điều kiện (BR-JD-02)."""
    months = _extract_duration_months(clause)
    edu_level, _ = extract_education_level(clause, prefer_lowest=True)
    skills = extract_skills(clause)
    roles = extract_roles(clause)
    score_metrics = extract_score_metrics(clause)
    is_cert = bool(CERTIFICATION_CUE_PATTERNS.search(clause))
    proficiency = "proficient" if PROFICIENCY_REQUIRED_PATTERNS.search(clause) else None

    # Phát hiện nhóm OR trước (ví dụ "AWS hoặc Azure", "IELTS 6.5 hoặc TOEIC 750").
    or_parts = [p.strip(" ,;.") for p in re.split(r"\s+(?:hoặc|or)\s+", clause, flags=re.IGNORECASE) if p.strip()]
    if len(or_parts) >= 2:
        or_children: list[JDRequirement] = []
        for idx, part in enumerate(or_parts, start=1):
            p_scores = extract_score_metrics(part)
            p_skills = extract_skills(part)
            p_roles = extract_roles(part)
            p_edu, _ = extract_education_level(part, prefer_lowest=True)
            p_cert = bool(CERTIFICATION_CUE_PATTERNS.search(part)) or (is_cert and bool(p_skills))
            p_prof = "proficient" if (PROFICIENCY_REQUIRED_PATTERNS.search(part) or proficiency) else None
            if p_scores and p_scores[0][1] is not None:
                m_name, m_val = p_scores[0]
                child = JDRequirement(
                    requirement_id=f"{base_id}_c{idx}",
                    category="education",
                    priority=priority,
                    operator="min_score",
                    raw_text=part,
                    expected_value=m_val,
                    unit=m_name,
                    source_evidence_ids=[evidence_id],
                    classification=classification,
                )
                child.canonical_key = _canonical_key_for_leaf(child)
                or_children.append(child)
            elif p_cert:
                child = JDRequirement(
                    requirement_id=f"{base_id}_c{idx}",
                    category="education",
                    priority=priority,
                    operator="has_cert",
                    raw_text=part,
                    skill_id=p_skills[0] if p_skills else None,
                    expected_value=p_skills[0] if p_skills else part,
                    source_evidence_ids=[evidence_id],
                    classification=classification,
                )
                child.canonical_key = _canonical_key_for_leaf(child)
                or_children.append(child)
            elif p_skills:
                for s_idx, sk in enumerate(p_skills, start=1):
                    child = JDRequirement(
                        requirement_id=f"{base_id}_c{idx}_{s_idx}",
                        category="experience" if months else "skills",
                        priority=priority,
                        operator="min_months" if months else "has",
                        raw_text=part,
                        skill_id=sk,
                        expected_value=months if months else sk,
                        unit="months" if months else None,
                        proficiency_required=None if months else p_prof,
                        source_evidence_ids=[evidence_id],
                        classification=classification,
                    )
                    child.canonical_key = _canonical_key_for_leaf(child)
                    or_children.append(child)
            elif p_roles or p_edu:
                child = JDRequirement(
                    requirement_id=f"{base_id}_c{idx}",
                    category="education" if p_edu else "experience",
                    priority=priority,
                    operator="degree_min" if p_edu else ("min_months" if months else "has"),
                    raw_text=part,
                    role_id=p_roles[0] if p_roles else None,
                    expected_value=p_edu or (months if months else (p_roles[0] if p_roles else part)),
                    unit="months" if months else None,
                    source_evidence_ids=[evidence_id],
                    classification=classification,
                )
                child.canonical_key = _canonical_key_for_leaf(child)
                or_children.append(child)
        if len(or_children) >= 2:
            group_cat = "education" if all(c.category == "education" for c in or_children) else (
                "experience" if any(c.category == "experience" for c in or_children) else "skills"
            )
            parent = JDRequirement(
                requirement_id=base_id,
                category=group_cat,
                priority=priority,
                operator="or",
                logic_group="or",
                raw_text=clause,
                children=or_children,
                source_evidence_ids=[evidence_id],
                classification=classification,
            )
            parent.canonical_key = "or:" + "|".join(sorted(c.canonical_key for c in or_children))
            return parent

    # Yêu cầu điểm ngoại ngữ / GPA có ngưỡng số (IELTS 7.0, TOEIC 750, GPA 3.2...).
    scored_metrics = [(m, v) for m, v in score_metrics if v is not None]
    if scored_metrics:
        m_name, m_val = scored_metrics[0]
        req = JDRequirement(
            requirement_id=base_id,
            category="education",
            priority=priority,
            operator="min_score",
            raw_text=clause,
            expected_value=m_val,
            unit=m_name,
            source_evidence_ids=[evidence_id],
            classification=classification,
        )
        req.canonical_key = _canonical_key_for_leaf(req)
        return req

    # Yêu cầu chứng chỉ riêng biệt (không nhầm với liệt kê kỹ năng, vd "có chứng chỉ AWS").
    if is_cert and months is None:
        req = JDRequirement(
            requirement_id=base_id,
            category="education",
            priority=priority,
            operator="has_cert",
            raw_text=clause,
            skill_id=skills[0] if skills else None,
            expected_value=skills[0] if skills else clause,
            source_evidence_ids=[evidence_id],
            classification=classification,
        )
        req.canonical_key = _canonical_key_for_leaf(req)
        return req

    # Nếu có từ 2 kỹ năng trở lên trong cùng một mệnh đề (ví dụ "thành thạo Python và SQL"), gom thành nhóm AND.
    if len(skills) >= 2 and months is None and edu_level is None:
        and_children: list[JDRequirement] = []
        for idx, sk in enumerate(skills, start=1):
            child = JDRequirement(
                requirement_id=f"{base_id}_c{idx}",
                category="skills",
                priority=priority,
                operator="has",
                raw_text=sk,
                skill_id=sk,
                expected_value=sk,
                proficiency_required=proficiency,
                source_evidence_ids=[evidence_id],
                classification=classification,
            )
            child.canonical_key = _canonical_key_for_leaf(child)
            and_children.append(child)
        parent = JDRequirement(
            requirement_id=base_id,
            category="skills",
            priority=priority,
            operator="and",
            logic_group="and",
            raw_text=clause,
            children=and_children,
            source_evidence_ids=[evidence_id],
            classification=classification,
        )
        parent.canonical_key = "and:" + "+".join(sorted(c.canonical_key for c in and_children))
        return parent

    # Nếu có thời gian kèm cả kỹ năng/vai trò (ví dụ "3 năm Python và SQL").
    if months is not None and len(skills) >= 2:
        and_children = []
        for idx, sk in enumerate(skills, start=1):
            child = JDRequirement(
                requirement_id=f"{base_id}_c{idx}",
                category="experience",
                priority=priority,
                operator="min_months",
                raw_text=f"{sk} ({months} tháng)",
                skill_id=sk,
                expected_value=months,
                unit="months",
                source_evidence_ids=[evidence_id],
                classification=classification,
            )
            child.canonical_key = _canonical_key_for_leaf(child)
            and_children.append(child)
        parent = JDRequirement(
            requirement_id=base_id,
            category="experience",
            priority=priority,
            operator="and",
            logic_group="and",
            raw_text=clause,
            children=and_children,
            source_evidence_ids=[evidence_id],
            classification=classification,
        )
        parent.canonical_key = "and:" + "+".join(sorted(c.canonical_key for c in and_children))
        return parent

    # Trường hợp một điều kiện đơn.
    if months is not None:
        role_id = roles[0] if roles else None
        skill_id = skills[0] if (skills and not role_id) else (skills[0] if skills else None)
        req = JDRequirement(
            requirement_id=base_id,
            category="experience",
            priority=priority,
            operator="min_months",
            raw_text=clause,
            skill_id=skill_id,
            role_id=role_id,
            expected_value=months,
            unit="months",
            source_evidence_ids=[evidence_id],
            classification=classification,
        )
        req.canonical_key = _canonical_key_for_leaf(req)
        return req

    if edu_level is not None:
        req = JDRequirement(
            requirement_id=base_id,
            category="education",
            priority=priority,
            operator="degree_min",
            raw_text=clause,
            expected_value=edu_level,
            source_evidence_ids=[evidence_id],
            classification=classification,
        )
        req.canonical_key = _canonical_key_for_leaf(req)
        return req

    if skills:
        req = JDRequirement(
            requirement_id=base_id,
            category="skills",
            priority=priority,
            operator="has",
            raw_text=clause,
            skill_id=skills[0],
            expected_value=skills[0],
            proficiency_required=proficiency,
            source_evidence_ids=[evidence_id],
            classification=classification,
        )
        req.canonical_key = _canonical_key_for_leaf(req)
        return req

    if roles:
        req = JDRequirement(
            requirement_id=base_id,
            category="experience",
            priority=priority,
            operator="has",
            raw_text=clause,
            role_id=roles[0],
            expected_value=roles[0],
            source_evidence_ids=[evidence_id],
            classification=classification,
        )
        req.canonical_key = _canonical_key_for_leaf(req)
        return req

    req = JDRequirement(
        requirement_id=base_id,
        category="skills",
        priority=priority,
        operator="has",
        raw_text=clause,
        expected_value=clause,
        source_evidence_ids=[evidence_id],
        classification=classification,
    )
    req.canonical_key = _canonical_key_for_leaf(req)
    return req


def _is_cv_personal_name_line(line: str) -> bool:
    """Nhận diện dòng họ tên ứng viên ở đầu CV (cả Title Case lẫn IN HOA như 'CẨM TÚ') để không lẫn vào bằng chứng."""
    stripped = line.strip(" \t-•*:")
    if not stripped or "[" in stripped or any(ch.isdigit() for ch in stripped):
        return False
    tokens = stripped.split()
    if not (2 <= len(tokens) <= 4):
        return False
    if extract_skills(stripped) or extract_roles(stripped):
        return False
    lowered = {tok.casefold() for tok in tokens}
    folded = {_ascii_fold(tok) for tok in tokens}
    if (lowered & NON_NAME_WORDS) or (lowered & _EXTRA_NON_PERSON_NAME_TOKENS) or (folded & _EXTRA_NON_PERSON_NAME_TOKENS):
        return False
    if HEADER_NAME_RE.match(stripped):
        return True
    if all(tok.isalpha() and tok == tok.upper() for tok in tokens):
        return True
    return False


def _extract_subject_badge_list(text: str) -> list[str]:
    """Nhận diện dòng liệt kê môn học viết tắt từ poster (vd 'Môn học: Toán, Lý, Hóa, Anh' hoặc 'Toán | Lý | Hóa | Anh')."""
    cleaned_line = re.sub(r"^(?:môn\s*học|các\s*môn|subjects?)\s*[:：\-]\s*", "", text.strip(), flags=re.IGNORECASE)
    parts = [p.strip(" •*-.") for p in re.split(r"[,|/;·]+", cleaned_line) if p.strip(" •*-.")]
    if len(parts) < 2:
        return []
    mapped: list[str] = []
    for part in parts:
        canonical = _POSTER_SUBJECT_TOKEN_MAP.get(_ascii_fold(part))
        if canonical is None:
            return []
        if canonical not in mapped:
            mapped.append(canonical)
    return mapped if len(mapped) >= 2 else []


def _should_merge_wrapped_jd_lines(prev_text: str, next_text: str) -> bool:
    """Phát hiện hai dòng liên tiếp thực chất là một câu bị ngắt dòng do khung chữ hẹp trên poster/PDF."""
    prev_s = prev_text.strip()
    next_s = next_text.strip()
    if not prev_s or not next_s:
        return False
    if _detect_jd_section(prev_s) is not None or _detect_jd_section(next_s) is not None:
        return False
    if prev_s[-1] in ".!?":
        return False
    if prev_s.endswith(","):
        return True
    if re.match(r"^(?:[-•*]\s*)?(?:hiệu quả|không lo|bỏ lỡ bài)\b", next_s, re.IGNORECASE):
        if re.search(r"\b(?:học\s+linh\s+hoạt|hiệu\s+quả|không\s+lo)\b", prev_s, re.IGNORECASE):
            return True
    if re.fullmatch(r"1\s*kèm\s*1", next_s, re.IGNORECASE) and re.search(r"gia\s*sư", prev_s, re.IGNORECASE):
        return True
    if re.fullmatch(r"\d+\s*[-–]\s*\d+(?:\s*phút)?", next_s, re.IGNORECASE):
        if re.search(r"\b(?:học\s+sinh|lớp|buổi\s+học|từ)\s*$", prev_s, re.IGNORECASE):
            return True
    # Dòng tiếp theo bắt đầu bằng chữ thường (trừ trường hợp gạch đầu dòng mới).
    if next_s[0].islower() and not next_s.startswith(("-", "•", "*")):
        return True
    last_word = _ascii_fold(prev_s.split()[-1].strip(".,:;!?–—-"))
    if last_word in _HANGING_END_WORDS and not next_s.startswith(("-", "•", "*")):
        if len(next_s.split()) <= 6:
            return True
    return False


def _coalesce_jd_line_spans(cleaned: str) -> list[tuple[str, int, int, list[str] | None]]:
    """Gộp các dòng poster bị xuống dòng giữa câu và gom nhóm icon môn học đứng liền nhau, giữ nguyên offset."""
    raw_lines = _line_spans(cleaned)
    results: list[tuple[str, int, int, list[str] | None]] = []
    idx = 0
    while idx < len(raw_lines):
        text_i, start_i, end_i = raw_lines[idx]
        # 1) Gom chuỗi các icon môn học đứng mỗi chữ 1 dòng (Toán / Lý / Hóa / Anh).
        first_subj = _POSTER_SUBJECT_TOKEN_MAP.get(_ascii_fold(text_i.strip(" •*-.")))
        if first_subj is not None and len(text_i.split()) <= 2:
            subjects = [first_subj]
            end_group = end_i
            j = idx + 1
            while j < len(raw_lines):
                cand_t, _, cand_e = raw_lines[j]
                cand_subj = _POSTER_SUBJECT_TOKEN_MAP.get(_ascii_fold(cand_t.strip(" •*-.")))
                if cand_subj is not None and len(cand_t.split()) <= 2:
                    if cand_subj not in subjects:
                        subjects.append(cand_subj)
                    end_group = cand_e
                    j += 1
                else:
                    break
            if len(subjects) >= 2:
                label = "Môn giảng dạy: " + " hoặc ".join(subjects)
                results.append((label, start_i, end_group, subjects))
                idx = j
                continue

        # 2) Gộp câu bị ngắt dòng trên poster/PDF.
        merged_text = text_i
        merged_end = end_i
        j = idx + 1
        while j < len(raw_lines) and _should_merge_wrapped_jd_lines(merged_text, raw_lines[j][0]):
            merged_text = f"{merged_text} {raw_lines[j][0]}".strip()
            merged_end = raw_lines[j][2]
            j += 1

        # 3) Kiểm tra xem bản thân dòng đã là danh sách môn học viết tắt 1 dòng ('Môn học: Toán, Lý, Hóa, Anh').
        inline_subjects = _extract_subject_badge_list(merged_text)
        if inline_subjects:
            label = "Môn giảng dạy: " + " hoặc ".join(inline_subjects)
            results.append((label, start_i, merged_end, inline_subjects))
        else:
            results.append((merged_text, start_i, merged_end, None))
        idx = j

    return results


def parse_jd_structured(jd_text: str) -> dict[str, Any]:
    """Bóc tách JD thành danh sách điều kiện độc lập có nguồn trích, phân loại và phát hiện mâu thuẫn (FR-07..10)."""
    cleaned = clean_text(jd_text)
    evidences: list[Evidence] = []
    raw_items: list[JDRequirement] = []
    excluded_items: list[JDRequirement] = []

    current_section = "other"
    ev_idx = 0
    req_idx = 0

    for line_text, line_start, line_end, grouped_subjects in _coalesce_jd_line_spans(cleaned):
        detected_section = _detect_jd_section(line_text)
        if detected_section is not None:
            current_section = detected_section
            continue

        if grouped_subjects:
            ev_idx += 1
            ev_id = f"jd_ev_{ev_idx}"
            evidences.append(
                Evidence(
                    evidence_id=ev_id,
                    document_type="jd",
                    section=current_section,
                    quote=cleaned[line_start:line_end],
                    text_start=line_start,
                    text_end=line_end,
                )
            )
            req_idx += 1
            base_id = f"req_{req_idx}"
            children = []
            for s_idx, subj in enumerate(grouped_subjects, start=1):
                sk_list = extract_skills(subj)
                child = JDRequirement(
                    requirement_id=f"{base_id}_c{s_idx}",
                    category="skills",
                    priority="unspecified",
                    operator="has",
                    raw_text=subj,
                    skill_id=sk_list[0] if sk_list else None,
                    expected_value=sk_list[0] if sk_list else subj,
                    source_evidence_ids=[ev_id],
                    classification="requirement",
                )
                child.canonical_key = _canonical_key_for_leaf(child)
                children.append(child)
            parent = JDRequirement(
                requirement_id=base_id,
                category="skills",
                priority="unspecified",
                operator="or",
                logic_group="or",
                raw_text=line_text,
                children=children,
                source_evidence_ids=[ev_id],
                classification="requirement",
            )
            parent.canonical_key = "or:" + "|".join(sorted(c.canonical_key for c in children))
            raw_items.append(parent)
            continue

        is_merged_span = ("\n" in cleaned[line_start:line_end])
        clauses = [(line_text, line_start, line_end)] if is_merged_span else _split_clause_spans(line_text, line_start)
        for clause, c_start, c_end in clauses:
            ev_idx += 1
            ev_id = f"jd_ev_{ev_idx}"
            evidences.append(
                Evidence(
                    evidence_id=ev_id,
                    document_type="jd",
                    section=current_section,
                    quote=cleaned[c_start:c_end],
                    text_start=c_start,
                    text_end=c_end,
                )
            )
            classification = _classify_jd_clause(clause, current_section)
            req_idx += 1
            base_id = f"req_{req_idx}"
            if classification != "requirement":
                excluded_items.append(
                    JDRequirement(
                        requirement_id=base_id,
                        category="skills",
                        priority="unspecified",
                        operator="has",
                        raw_text=clause,
                        source_evidence_ids=[ev_id],
                        classification=classification,
                        include_in_scoring=False,
                        canonical_key=f"excluded:{normalize_text(clause)}",
                    )
                )
                continue

            priority = _detect_priority(clause)
            item = _split_and_or_clause(clause, base_id, priority, ev_id, classification)
            raw_items.append(item)

    # Gộp điều kiện trùng lặp để không bị lệch điểm khi đổi xuống dòng hoặc lặp câu (FR-18, BR-JD-04).
    merged_by_key: dict[str, JDRequirement] = {}
    for item in raw_items:
        existing = merged_by_key.get(item.canonical_key)
        if existing is None:
            merged_by_key[item.canonical_key] = item
        else:
            for ev_id in item.source_evidence_ids:
                if ev_id not in existing.source_evidence_ids:
                    existing.source_evidence_ids.append(ev_id)
            if PRIORITY_ORDER[item.priority] > PRIORITY_ORDER[existing.priority]:
                existing.priority = item.priority

    deduped = list(merged_by_key.values())

    # Phát hiện mâu thuẫn ngưỡng cho cùng một thực thể/vai trò (BR-JD-04).
    duration_groups: dict[str, list[JDRequirement]] = {}
    for item in deduped:
        if item.operator == "min_months":
            target = item.role_id or item.skill_id or "_general_"
            duration_groups.setdefault(target, []).append(item)

    conflicts: list[dict[str, Any]] = []
    for target, items in duration_groups.items():
        distinct_values = sorted({int(it.expected_value) for it in items if it.expected_value is not None})
        if len(distinct_values) > 1:
            note = f"Mâu thuẫn ngưỡng thời gian cho '{target}': {', '.join(str(v) + ' tháng' for v in distinct_values)}."
            for it in items:
                it.conflict = True
                it.conflict_note = note
            conflicts.append({"target": target, "values": distinct_values, "note": note})

    # Phát hiện mâu thuẫn bậc học vấn (ví dụ một dòng ghi Cao đẳng, dòng khác ghi Đại học).
    degree_items = [item for item in deduped if item.operator == "degree_min" and item.expected_value]
    distinct_degrees = sorted({str(it.expected_value) for it in degree_items})
    if len(distinct_degrees) > 1:
        note = f"Mâu thuẫn ngưỡng học vấn trong JD: {', '.join(distinct_degrees)}."
        for it in degree_items:
            it.conflict = True
            it.conflict_note = note
        conflicts.append({"target": "education", "values": distinct_degrees, "note": note})

    return {
        "cleaned_text": cleaned,
        "requirements": deduped,
        "excluded_items": excluded_items,
        "evidences": evidences,
        "conflicts": conflicts,
        "has_valid_requirements": len(deduped) > 0,
    }


def _ym_to_int(year: int, month: int) -> int:
    return year * 12 + (month - 1)


def _int_to_ym(value: int) -> str:
    year, month_zero = divmod(value, 12)
    return f"{year:04d}-{month_zero + 1:02d}"


def _parse_date_token(token: str, snapshot_ym: int, *, is_end: bool) -> tuple[int | None, int | None, str, bool]:
    """Chuyển chuỗi mốc thời gian sang (min_ym_inclusive, max_ym_exclusive, precision, is_current)."""
    folded = _ascii_fold(token).strip(" .,")
    if folded in PRESENT_TOKENS:
        # 'Hiện tại' đóng ở tháng chạy snapshot: [start, snapshot + 1).
        return snapshot_ym, snapshot_ym + 1, "month", True

    # MM/YYYY hoặc MM-YYYY
    m_my = re.fullmatch(r"(\d{1,2})\s*[/\-]\s*(\d{4})", folded)
    if m_my:
        month, year = int(m_my.group(1)), int(m_my.group(2))
        if 1 <= month <= 12:
            ym = _ym_to_int(year, month)
            return ym, ym + 1, "month", False

    # YYYY/MM hoặc YYYY-MM
    m_ym = re.fullmatch(r"(\d{4})\s*[/\-]\s*(\d{1,2})", folded)
    if m_ym:
        year, month = int(m_ym.group(1)), int(m_ym.group(2))
        if 1 <= month <= 12:
            ym = _ym_to_int(year, month)
            return ym, ym + 1, "month", False

    # Tên tháng + năm (Jan 2022, Tháng 1/2022)
    m_named = re.fullmatch(r"([a-z]+\s*\d*)\s*[/\-,\s]\s*(\d{4})", folded)
    if m_named:
        month_key = m_named.group(1).strip()
        year = int(m_named.group(2))
        if month_key in MONTH_MAP:
            ym = _ym_to_int(year, MONTH_MAP[month_key])
            return ym, ym + 1, "month", False

    # Chỉ có năm YYYY -> dùng khoảng bất định [YYYY-01, YYYY-12] (BR-CV-03).
    m_year = re.fullmatch(r"(\d{4})", folded)
    if m_year:
        year = int(m_year.group(1))
        if not is_end:
            return _ym_to_int(year, 1), _ym_to_int(year, 12), "year", False
        return _ym_to_int(year, 1) + 1, _ym_to_int(year, 12) + 1, "year", False

    return None, None, "unknown", False


NAMED_MONTH_PATTERN = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?|"
    r"Tháng\s*\d{1,2}|Thang\s*\d{1,2}|T\d{1,2})"
    r"\s*[/\-,\s]\s*(?:19|20)\d{2}"
)

DATE_RANGE_REGEX = re.compile(
    rf"((?:\d{{1,2}}\s*[/\-]\s*\d{{4}})|(?:\d{{4}}\s*[/\-]\s*\d{{1,2}})|(?:{NAMED_MONTH_PATTERN})|\b(?:19|20)\d{{2}}\b)"
    r"\s*(?:-|–|—|to|đến|tới)\s*"
    rf"((?:\d{{1,2}}\s*[/\-]\s*\d{{4}})|(?:\d{{4}}\s*[/\-]\s*\d{{1,2}})|(?:{NAMED_MONTH_PATTERN})|\b(?:19|20)\d{{2}}\b|hiện tại|hien tai|nay|present|current|now|đến nay|den nay)",
    re.IGNORECASE,
)


def _merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Hợp nhất các khoảng [start, end) chồng nhau để không cộng trùng tháng (BR-CV-02)."""
    valid = sorted((s, e) for s, e in intervals if e > s)
    if not valid:
        return []
    merged = [valid[0]]
    for start, end in valid[1:]:
        prev_s, prev_e = merged[-1]
        if start <= prev_e:
            merged[-1] = (prev_s, max(prev_e, end))
        else:
            merged.append((start, end))
    return merged


def _intervals_total_months(intervals: list[tuple[int, int]]) -> int:
    return sum(end - start for start, end in _merge_intervals(intervals))


def _detect_cv_section(line: str) -> str | None:
    folded = _ascii_fold(line).strip(" :：-–—•")
    for sec, names in SECTION_HEADINGS.items():
        if folded in names:
            return sec
    return None


def _split_cv_clauses(line: str) -> list[str]:
    """Tách mệnh đề theo ranh giới tương phản và phủ định để không gán nhầm cực tính (BR-CV-06)."""
    parts = re.split(
        r"(?:\s*;\s*|\s+\b(?:nhưng|tuy nhiên|song|but|however|although|yet)\b\s+|"
        r",\s*(?=[^,]*\b(?:chưa|không|đã|muốn|mong|never|not|no|without|want\s+to)\b)|"
        r"\s+\b(?:và|and)\b\s+(?=(?:chưa|không|muốn|mong|never|not|no|without|want\s+to)\b))",
        line,
        flags=re.IGNORECASE,
    )
    return [part.strip(" ,.") for part in parts if part.strip(" ,.")]


def _classify_cv_clause_polarity(clause: str) -> str:
    if DESIRE_PATTERNS.search(clause):
        return "desired"
    if NEGATION_PATTERNS.search(clause):
        return "negated"
    return "affirmed"


def _classify_cv_clause_context(clause: str, section: str, polarity: str) -> str:
    if polarity == "desired":
        return "desire"
    if ACADEMIC_CONTEXT_PATTERNS.search(clause):
        return "education"
    if section == "experience":
        return "work"
    if section == "projects":
        return "project"
    if section == "education":
        return "education"
    if section == "certifications":
        return "certification"
    if section == "skills":
        return "listed_skill"
    return "other"


def parse_cv_structured(
    cv_text: str,
    *,
    snapshot_month: str | None = None,
    extraction_incomplete: bool = False,
    extraction_warnings: list[str] | None = None,
) -> CVProfile:
    """Bóc tách CV thành hồ sơ có cấu trúc, khoảng thời gian hợp nhất và bằng chứng truy ngược nguồn (FR-11..14)."""
    cleaned = clean_text(cv_text)
    snap_month = snapshot_month or current_snapshot_month()
    snap_y, snap_m = (int(part) for part in snap_month.split("-"))
    snap_ym_int = _ym_to_int(snap_y, snap_m)

    evidences: list[Evidence] = []
    skill_facts: list[SkillFact] = []
    employments: list[Employment] = []
    emp_exact_intervals: dict[str, tuple[int, int]] = {}
    emp_min_intervals: dict[str, tuple[int, int]] = {}
    emp_max_intervals: dict[str, tuple[int, int]] = {}

    projects: list[dict[str, Any]] = []
    education_entries: list[dict[str, Any]] = []
    certifications: list[dict[str, Any]] = []
    dropped_lines: list[dict[str, str]] = []

    current_section = "other"
    active_emp: Employment | None = None
    pending_in_progress = False
    ev_idx = 0
    emp_idx = 0

    for line_idx, (line_text, line_start, line_end) in enumerate(_line_spans(cleaned)):
        detected_section = _detect_cv_section(line_text)
        if detected_section is not None:
            current_section = detected_section
            active_emp = None
            pending_in_progress = False
            continue

        folded_line = _ascii_fold(line_text).strip(" :：-–—•*")
        # Cổng lọc dòng rác / liên hệ / tên cá nhân / tiểu mục / từ trạng thái thời gian đứng đơn lẻ (Layer 2).
        if current_section == "contact":
            dropped_lines.append({"line": line_text, "section": "contact", "reason": "Thông tin liên hệ / PII"})
            continue
        if current_section == "other" and line_idx < 2 and _is_cv_personal_name_line(line_text):
            dropped_lines.append({"line": line_text, "section": "contact", "reason": "Tên ứng viên ở tiêu đề (PII)"})
            continue
        if current_section == "awards" and folded_line in AWARD_SUBHEADINGS:
            dropped_lines.append({"line": line_text, "section": "awards", "reason": "Tiểu mục thành tích"})
            continue
        if current_section in {"awards", "activities"} and MOVEMENT_AWARD_PATTERNS.search(line_text) and not extract_skills(line_text):
            dropped_lines.append({
                "line": line_text,
                "section": current_section,
                "reason": "Thành tích Đoàn / Hội / phong trào (không dùng chấm chuyên môn)",
            })
            continue
        if folded_line in PRESENT_TOKENS:
            pending_in_progress = True
            dropped_lines.append({"line": line_text, "section": current_section, "reason": "Trạng thái thời gian (gộp vào dòng kế tiếp)"})
            continue
        if current_section == "other" and PURE_CONTACT_LINE_PATTERN.fullmatch(line_text.strip(" •*-")):
            dropped_lines.append({"line": line_text, "section": "contact", "reason": "Dòng SĐT / Email / URL thuần"})
            continue
        if (
            current_section in {"awards", "activities", "skills", "other"}
            and not extract_skills(line_text)
            and not extract_roles(line_text)
            and not extract_education_level(line_text)[0]
            and not extract_score_metrics(line_text)
            and _extract_duration_months(line_text) is None
            and DATE_RANGE_REGEX.search(line_text) is None
        ):
            ml_cut = 0.80 if current_section == "skills" else 0.75
            is_cv_noise, noise_prob = predict_cv_line_is_noise(line_text, threshold=ml_cut)
            if is_cv_noise:
                dropped_lines.append({
                    "line": line_text,
                    "section": current_section,
                    "reason": f"Đã lọc bỏ bởi mô hình ML (xác suất nhiễu {noise_prob:.0%})",
                })
                continue

        ev_idx += 1
        ev_id = f"cv_ev_{ev_idx}"
        evidences.append(
            Evidence(
                evidence_id=ev_id,
                document_type="cv",
                section=current_section,
                quote=cleaned[line_start:line_end],
                text_start=line_start,
                text_end=line_end,
            )
        )

        # Kiểm tra khoảng thời gian hoặc thời lượng nêu rõ trong mục kinh nghiệm (chặn awards/activities).
        date_match = DATE_RANGE_REGEX.search(line_text)
        if current_section == "other" and date_match is not None and AWARD_OR_ACTIVITY_PATTERNS.search(line_text):
            date_match = None
        explicit_months = _extract_duration_months(line_text)
        line_roles = extract_roles(line_text)

        line_skills = extract_skills(line_text)
        is_exp_duration_line = (
            explicit_months is not None
            and not ACADEMIC_CONTEXT_PATTERNS.search(line_text)
            and not NEGATION_PATTERNS.search(line_text)
            and (
                current_section == "experience"
                or bool(line_roles)
                or (
                    bool(line_skills)
                    and current_section == "other"
                    and any(
                        kw in folded_line
                        for kw in ("kinh nghiem", "lam viec", "lam ", "experience", "worked", "using")
                    )
                )
            )
        )

        if current_section in {"experience", "other"} and (date_match is not None or is_exp_duration_line):
            emp_idx += 1
            emp_id = f"emp_{emp_idx}"
            if date_match is not None:
                s_min, s_max, s_prec, _ = _parse_date_token(date_match.group(1), snap_ym_int, is_end=False)
                e_min, e_max, e_prec, is_curr = _parse_date_token(date_match.group(2), snap_ym_int, is_end=True)
                if s_min is not None and e_max is not None:
                    precision = "month" if (s_prec == "month" and (e_prec == "month" or is_curr)) else "year"
                    if precision == "month":
                        exact_m = max(1, e_max - s_min)
                        min_m = exact_m
                        max_m = exact_m
                        emp_exact_intervals[emp_id] = (s_min, e_max)
                        emp_min_intervals[emp_id] = (s_min, e_max)
                        emp_max_intervals[emp_id] = (s_min, e_max)
                    else:
                        # Năm-đến-năm giữ biên tối thiểu và tối đa thay vì giả độ chính xác tháng (BR-CV-03).
                        lo_end = e_min if e_min is not None else e_max
                        hi_start = s_max if s_max is not None else s_min
                        min_m = max(1, lo_end - hi_start)
                        max_m = max(min_m, e_max - s_min)
                        emp_min_intervals[emp_id] = (hi_start, hi_start + min_m)
                        emp_max_intervals[emp_id] = (s_min, e_max)
                    active_emp = Employment(
                        employment_id=emp_id,
                        role=line_roles[0] if line_roles else line_text,
                        start_month=_int_to_ym(s_min),
                        end_month=_int_to_ym(e_max - 1),
                        end_exclusive_month=_int_to_ym(e_max),
                        date_precision=precision,
                        min_months=min_m,
                        max_months=max_m,
                        is_current=is_curr,
                        responsibilities=line_text,
                        evidence_ids=[ev_id],
                    )
                else:
                    active_emp = Employment(
                        employment_id=emp_id,
                        role=line_roles[0] if line_roles else line_text,
                        date_precision="unknown",
                        responsibilities=line_text,
                        evidence_ids=[ev_id],
                    )
            else:
                # Thời lượng nêu trực tiếp như "Làm Backend 12 tháng" hoặc "dạy gia sư online 4 tháng".
                active_emp = Employment(
                    employment_id=emp_id,
                    role=line_roles[0] if line_roles else line_text,
                    date_precision="explicit_duration",
                    min_months=explicit_months,
                    max_months=explicit_months,
                    responsibilities=line_text,
                    evidence_ids=[ev_id],
                )
            employments.append(active_emp)
        elif current_section == "experience" and EXPERIENCE_INTRO_PATTERNS.search(line_text) and not NEGATION_PATTERNS.search(line_text):
            emp_idx += 1
            emp_id = f"emp_{emp_idx}"
            active_emp = Employment(
                employment_id=emp_id,
                role=line_roles[0] if line_roles else line_text,
                date_precision="unknown",
                responsibilities=line_text,
                evidence_ids=[ev_id],
            )
            employments.append(active_emp)
        elif active_emp is not None and current_section == "experience":
            active_emp.responsibilities = f"{active_emp.responsibilities}\n{line_text}".strip()
            active_emp.evidence_ids.append(ev_id)
            if line_roles and active_emp.role == active_emp.evidence_ids[0]:
                active_emp.role = line_roles[0]

        if current_section == "projects":
            projects.append({
                "title": line_text,
                "skills": extract_skills(line_text),
                "evidence_ids": [ev_id],
            })
        elif current_section == "education":
            level_id, rank = extract_education_level(line_text)
            is_in_prog = bool(
                pending_in_progress
                or (IN_PROGRESS_EDUCATION_PATTERNS.search(line_text) and not GRADUATED_EDUCATION_PATTERNS.search(line_text))
            )
            if level_id:
                pending_in_progress = False
            education_entries.append({
                "text": line_text,
                "degree_level": level_id,
                "degree_rank": rank,
                "in_progress": is_in_prog,
                "evidence_ids": [ev_id],
            })
        elif current_section == "certifications":
            certifications.append({
                "text": line_text,
                "evidence_ids": [ev_id],
            })
        elif current_section == "other":
            level_id, rank = extract_education_level(line_text)
            if level_id and any(k in folded_line for k in ("bang", "tot nghiep", "dai hoc", "cao dang", "hoc vien", "cu nhan", "ky su", "thac si", "bachelor", "master", "degree", "diploma", "college")):
                is_in_prog = bool(
                    pending_in_progress
                    or (IN_PROGRESS_EDUCATION_PATTERNS.search(line_text) and not GRADUATED_EDUCATION_PATTERNS.search(line_text))
                )
                pending_in_progress = False
                education_entries.append({
                    "text": line_text,
                    "degree_level": level_id,
                    "degree_rank": rank,
                    "in_progress": is_in_prog,
                    "evidence_ids": [ev_id],
                })

        # Tách mệnh đề để gán cực tính phủ định/mong muốn và ngữ cảnh chính xác (FR-14, BR-CV-06).
        for clause in _split_cv_clauses(line_text):
            polarity = _classify_cv_clause_polarity(clause)
            context = _classify_cv_clause_context(clause, current_section, polarity)
            if context == "other" and active_emp is not None and ev_id in active_emp.evidence_ids:
                context = "work"
            clause_skills = extract_skills(clause)
            for sk in clause_skills:
                rel_emps: list[str] = []
                if active_emp is not None and polarity == "affirmed" and context == "work":
                    rel_emps.append(active_emp.employment_id)
                    if sk not in active_emp.skills:
                        active_emp.skills.append(sk)
                skill_facts.append(
                    SkillFact(
                        skill_id=sk,
                        name=sk,
                        context=context,
                        polarity=polarity,
                        evidence_ids=[ev_id],
                        related_employment_ids=rel_emps,
                    )
                )
            # Nhận diện khối thi đại học Việt Nam (vd khối A01 -> ngữ cảnh học thuật Toán/Lý/Anh, không coi là kinh nghiệm đi làm).
            if polarity == "affirmed":
                for block_pat, block_skills in _VN_EXAM_BLOCK_SKILLS:
                    if block_pat.search(clause):
                        for b_sk in block_skills:
                            if b_sk not in clause_skills:
                                skill_facts.append(
                                    SkillFact(
                                        skill_id=b_sk,
                                        name=b_sk,
                                        context="education",
                                        polarity="affirmed",
                                        evidence_ids=[ev_id],
                                        related_employment_ids=[],
                                    )
                                )

    # Tính tổng thời gian làm việc theo tháng đã hợp nhất khoảng trùng (BR-CV-02).
    exact_merged = _intervals_total_months(list(emp_exact_intervals.values()))
    explicit_only_months = sum(
        emp.min_months or 0
        for emp in employments
        if emp.employment_id not in emp_min_intervals and emp.min_months is not None
    )
    min_merged = _intervals_total_months(list(emp_min_intervals.values())) + explicit_only_months
    max_merged = _intervals_total_months(list(emp_max_intervals.values())) + explicit_only_months
    if exact_merged > 0 and min_merged == max_merged:
        total_months = exact_merged + explicit_only_months
    else:
        total_months = min_merged

    work_uncertain = (min_merged != max_merged) or any(emp.date_precision == "year" for emp in employments)

    # Gắn thời lượng theo từng kỹ năng chỉ từ các công việc có liên kết kỹ năng đó, không cộng trùng cùng 1 mốc (BR-CV-04).
    emp_lookup = {emp.employment_id: emp for emp in employments}
    skill_intervals: dict[str, list[tuple[int, int]]] = {}
    skill_explicit: dict[str, int] = {}
    seen_skill_explicit_emps: dict[str, set[str]] = {}
    skill_uncertain_flags: dict[str, bool] = {}
    for fact in skill_facts:
        if fact.polarity != "affirmed":
            continue
        for emp_id in fact.related_employment_ids:
            if emp_id in emp_min_intervals:
                skill_intervals.setdefault(fact.skill_id, []).append(emp_min_intervals[emp_id])
                if emp_lookup[emp_id].date_precision == "year":
                    skill_uncertain_flags[fact.skill_id] = True
            elif emp_id in emp_lookup and emp_lookup[emp_id].min_months is not None:
                seen_emps = seen_skill_explicit_emps.setdefault(fact.skill_id, set())
                if emp_id not in seen_emps:
                    seen_emps.add(emp_id)
                    skill_explicit[fact.skill_id] = skill_explicit.get(fact.skill_id, 0) + (emp_lookup[emp_id].min_months or 0)

    for fact in skill_facts:
        if fact.polarity == "affirmed" and fact.related_employment_ids:
            iv_months = _intervals_total_months(skill_intervals.get(fact.skill_id, []))
            fact.duration_months = iv_months + skill_explicit.get(fact.skill_id, 0)
            fact.duration_uncertain = skill_uncertain_flags.get(fact.skill_id, False)

    all_roles = [emp.role for emp in employments if emp.role] or extract_roles(cleaned)
    role_title = all_roles[0] if all_roles else None

    return CVProfile(
        role_title=role_title,
        seniority=None,
        skills=skill_facts,
        employment=employments,
        projects=projects,
        education=education_entries,
        certifications=certifications,
        evidences=evidences,
        dropped_lines=dropped_lines,
        warnings=list(extraction_warnings or []),
        extraction_incomplete=extraction_incomplete,
        total_work_months=total_months,
        total_work_months_min=min_merged,
        total_work_months_max=max_merged,
        work_duration_uncertain=work_uncertain,
        snapshot_month=snap_month,
    )
