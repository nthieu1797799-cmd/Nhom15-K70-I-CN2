"""Đọc PDF/DOCX thành chữ, kiểm tra giới hạn file/văn bản và chia mục CV bằng quy tắc."""

from io import BytesIO
from pathlib import Path
import re
import unicodedata
from typing import Any, TypedDict
from zipfile import BadZipFile

import pymupdf
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from utils.policy import (
    ERROR_INPUT_EMPTY,
    ERROR_INPUT_TOO_LARGE,
    ERROR_PARSE_FAILED,
    ERROR_UNSUPPORTED_FILE,
    MAX_CLEANED_CHARS,
    MAX_FILE_BYTES,
)


class ParseError(ValueError):
    """Lỗi đọc/kiểm tra đầu vào có kèm mã lỗi chuẩn để UI xử lý nhất quán."""

    def __init__(self, message: str, *, error_code: str = ERROR_PARSE_FAILED):
        super().__init__(message)
        self.error_code = error_code


class ParsedDocument(TypedDict, total=False):
    """Đầu ra chuẩn của parser tài liệu."""

    file_type: str
    source_mode: str
    raw_text: str
    text: str
    sections: dict[str, str]
    warnings: list[str]
    pages_total: int
    pages_read: list[int]
    pages_ocr: list[int]
    pages_skipped: list[int]
    ocr_used: bool
    extraction_incomplete: bool


SECTION_HEADINGS = {
    "contact": {
        "contact", "contact info", "contact information", "personal info",
        "personal information", "lien he", "thong tin lien he", "thong tin ca nhan",
    },
    "skills": {
        "skills", "technical skills", "key skills", "core competencies",
        "skills and languages", "skills & languages",
        "soft skills", "hard skills", "ky nang", "ki nang",
        "ky nang chuyen mon", "ki nang chuyen mon", "ky nang mem", "ki nang mem",
        "cong nghe su dung",
    },
    "experience": {
        "experience", "work experience", "professional experience",
        "employment history", "work history", "kinh nghiem", "kinh nghiem lam viec",
    },
    "education": {
        "education", "academic background", "hoc van", "trinh do hoc van",
        "education and languages", "education & languages",
        "education and certifications", "education & certifications",
        "hoc van va ngoai ngu", "hoc van & ngoai ngu",
        "hoc van va chung chi", "hoc van & chung chi",
    },
    "projects": {"projects", "personal projects", "academic projects", "du an", "du an ca nhan", "du an tieu bieu"},
    "certifications": {"certifications", "certificates", "licenses", "chung chi", "bang cap chung chi"},
    "awards": {
        "awards", "honors", "achievements", "honors & awards", "honors and awards",
        "giai thuong", "giai thuong khac", "thanh tich", "thanh tich noi bat",
        "khen thuong", "giai thuong va thanh tich",
    },
    "activities": {
        "activities", "extracurricular activities", "volunteer", "volunteering",
        "hoat dong", "hoat dong ngoai khoa", "hoat dong xa hoi", "tinh nguyen",
    },
    "summary": {"summary", "profile", "objective", "career objective", "gioi thieu", "muc tieu nghe nghiep"},
    "other": {"languages", "interests", "references", "ngoai ngu", "so thich"},
}


def clean_text(text: str) -> str:
    """Làm sạch chữ trích xuất, giữ dấu tiếng Việt, ký hiệu kỹ năng (C++, C#, .NET) và ranh giới dòng."""
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(
        char for char in text
        if char in "\n\t" or unicodedata.category(char) not in {"Cc", "Cf"}
    )
    lines = [re.sub(r"[^\S\n]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def validate_file_input(
    filename: str,
    data: bytes,
    allowed_extensions: set[str],
    *,
    max_bytes: int = MAX_FILE_BYTES,
) -> str:
    """Kiểm tra phần mở rộng, file rỗng và giới hạn dung lượng 5 MB (FR-03, BR-IN-01)."""
    extension = Path(filename).suffix.lower()
    if extension not in allowed_extensions:
        exts = ", ".join(sorted(ext.lstrip(".").upper() for ext in allowed_extensions))
        raise ParseError(
            f"Unsupported file type ({extension or 'none'}). Supported: {exts}.",
            error_code=ERROR_UNSUPPORTED_FILE,
        )
    if not data:
        raise ParseError("The uploaded file is empty.", error_code=ERROR_INPUT_EMPTY)
    if len(data) > max_bytes:
        raise ParseError(
            f"File vượt quá giới hạn {max_bytes:,} byte (5 MB). Vui lòng nén hoặc dùng file nhỏ hơn.",
            error_code=ERROR_INPUT_TOO_LARGE,
        )
    return extension


def validate_cleaned_text(text: str, *, label: str = "Tài liệu", max_chars: int = MAX_CLEANED_CHARS) -> str:
    """Kiểm tra văn bản sau làm sạch: không rỗng và không vượt quá giới hạn ký tự (BR-IN-02)."""
    cleaned = clean_text(text)
    if not cleaned:
        raise ParseError(f"Nội dung {label} đang trống sau khi làm sạch.", error_code=ERROR_INPUT_EMPTY)
    if len(cleaned) > max_chars:
        raise ParseError(
            f"Nội dung {label} dài {len(cleaned):,} ký tự, vượt giới hạn {max_chars:,} ký tự. "
            "Hệ thống không tự cắt âm thầm; vui lòng rút gọn nội dung trước khi tiếp tục.",
            error_code=ERROR_INPUT_TOO_LARGE,
        )
    return cleaned


def split_sections(text: str) -> dict[str, str]:
    """Chia chữ CV theo tiêu đề Việt/Anh; phần không nhận ra được giữ trong other."""
    sections: dict[str, list[str]] = {key: [] for key in SECTION_HEADINGS}
    current = "other"
    for line in text.splitlines():
        heading = unicodedata.normalize("NFC", line).casefold().strip(" :：-–—•")
        heading_ascii = unicodedata.normalize("NFD", heading)
        heading_ascii = "".join(char for char in heading_ascii if not unicodedata.combining(char))
        heading_ascii = heading_ascii.replace("đ", "d")
        section = next((key for key, names in SECTION_HEADINGS.items() if heading_ascii in names), None)
        if section is not None:
            current = section
        else:
            sections[current].append(line)
    return {key: "\n".join(lines) for key, lines in sections.items()}


def extract_pdf_page_text(page: Any) -> str:
    """Đọc văn bản từ 1 trang PDF có nhận diện bố cục 2 cột (Header -> Cột trái -> Cột phải -> Footer)."""
    try:
        raw_blocks = page.get_text("blocks")
    except Exception:
        return page.get_text(sort=True)

    text_blocks = [
        (float(b[0]), float(b[1]), float(b[2]), float(b[3]), str(b[4]).strip())
        for b in raw_blocks
        if len(b) >= 5 and str(b[4]).strip()
    ]
    page_width = float(getattr(getattr(page, "rect", None), "width", 0.0) or 0.0)
    if len(text_blocks) < 4 or page_width <= 0:
        return page.get_text(sort=True)

    best_split = None
    best_score = -1
    for ratio in (0.36, 0.40, 0.44, 0.48, 0.52):
        gutter = page_width * ratio
        left_b, right_b, wide_b = [], [], []
        for blk in text_blocks:
            x0, y0, x1, y1, _ = blk
            if (x1 - x0) > page_width * 0.60 or (x0 < gutter - 12 and x1 > gutter + 12):
                wide_b.append(blk)
            elif x1 <= gutter + 14:
                left_b.append(blk)
            elif x0 >= gutter - 14:
                right_b.append(blk)
            else:
                wide_b.append(blk)
        if len(left_b) >= 2 and len(right_b) >= 2:
            left_y0, left_y1 = min(b[1] for b in left_b), max(b[3] for b in left_b)
            right_y0, right_y1 = min(b[1] for b in right_b), max(b[3] for b in right_b)
            vertical_overlap = min(left_y1, right_y1) - max(left_y0, right_y0)
            if vertical_overlap > 40:
                score = len(left_b) + len(right_b) - len(wide_b)
                if score > best_score:
                    best_score = score
                    best_split = (left_b, right_b, wide_b)

    if best_split is None:
        return page.get_text(sort=True)

    left_b, right_b, wide_b = best_split
    min_col_y = min(min(b[1] for b in left_b), min(b[1] for b in right_b))
    headers = sorted((b for b in wide_b if b[3] <= min_col_y + 18), key=lambda b: (b[1], b[0]))
    footers = sorted((b for b in wide_b if b not in headers), key=lambda b: (b[1], b[0]))
    left_sorted = sorted(left_b, key=lambda b: (b[1], b[0]))
    right_sorted = sorted(right_b, key=lambda b: (b[1], b[0]))
    ordered = headers + left_sorted + right_sorted + footers
    return "\n".join(b[4] for b in ordered)


def _read_pdf(data: bytes) -> tuple[str, list[str], dict[str, Any]]:
    """Đọc bytes PDF bằng PyMuPDF; báo rõ trang đọc được và trang trống/scan."""
    warnings: list[str] = []
    pages: list[str] = []
    pages_read: list[int] = []
    pages_skipped: list[int] = []
    pages_total = 0
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            if document.needs_pass:
                raise ParseError("Upload a PDF without password protection.", error_code=ERROR_PARSE_FAILED)
            pages_total = len(document)
            for number, page in enumerate(document, start=1):
                text = extract_pdf_page_text(page)
                pages.append(text)
                if text.strip():
                    pages_read.append(number)
                else:
                    pages_skipped.append(number)
                    warnings.append(
                        f"Page {number} has no selectable text. It may be scanned or blank. "
                        "OCR is not available in offline parser; paste any missing content into the preview."
                    )
    except ParseError:
        raise
    except (RuntimeError, ValueError) as exc:
        raise ParseError("The PDF could not be read. Check that it is a valid PDF.", error_code=ERROR_PARSE_FAILED) from exc
    warnings.append("For multi-column PDFs, check the reading order in the preview before analyzing.")
    meta = {
        "pages_total": pages_total,
        "pages_read": pages_read,
        "pages_ocr": [],
        "pages_skipped": pages_skipped,
        "ocr_used": False,
        "extraction_incomplete": bool(pages_skipped),
    }
    return "\n".join(pages), warnings, meta


def _body_lines(container):
    """Lần lượt yield chữ trong đoạn văn và bảng DOCX, kể cả bảng lồng; tránh đọc lặp các ô đã gộp."""
    for block in container.iter_inner_content():
        if isinstance(block, Paragraph):
            yield block.text
        elif isinstance(block, Table):
            for row in block.rows:
                seen = set()
                for cell in row.cells:
                    if cell._tc not in seen:
                        seen.add(cell._tc)
                        yield from _body_lines(cell)


def _read_docx(data: bytes) -> tuple[str, list[str], dict[str, Any]]:
    """Đọc bytes DOCX bằng python-docx; báo cảnh báo về ảnh, text box, header/footer."""
    try:
        document = Document(BytesIO(data))
        lines = list(_body_lines(document))
        warnings: list[str] = []
        has_images = bool(document.element.xpath(".//w:drawing | .//w:pict"))
        if has_images:
            warnings.append(
                "This DOCX contains images or drawings. Text inside images or text boxes "
                "may be missing; check and complete the preview."
            )
        warnings.append("DOCX headers and footers are not included; add any relevant content to the preview.")
        meta = {
            "pages_total": 1,
            "pages_read": [1],
            "pages_ocr": [],
            "pages_skipped": [],
            "ocr_used": False,
            "extraction_incomplete": False,
        }
        return "\n".join(lines), warnings, meta
    except (BadZipFile, SyntaxError, KeyError, ValueError, OSError) as exc:
        raise ParseError(
            "The DOCX could not be read. Check that it is a valid, unencrypted DOCX.",
            error_code=ERROR_PARSE_FAILED,
        ) from exc


def parse_document(filename: str, data: bytes) -> ParsedDocument:
    """Nhận tên file và bytes PDF/DOCX; trả dict chuẩn hoặc phát sinh ParseError."""
    extension = validate_file_input(filename, data, {".pdf", ".docx"})
    raw_text, warnings, meta = _read_pdf(data) if extension == ".pdf" else _read_docx(data)
    text = clean_text(raw_text)
    if "\ufffd" in text:
        warnings.append("Some characters could not be decoded. Correct them in the preview.")
        meta["extraction_incomplete"] = True
    if not text:
        warnings.append("No text was extracted. Paste the CV content into the preview to continue.")
        meta["extraction_incomplete"] = True
    if len(text) > MAX_CLEANED_CHARS:
        warnings.append(
            f"Văn bản dài {len(text):,} ký tự (vượt giới hạn {MAX_CLEANED_CHARS:,} ký tự). "
            "Vui lòng rút gọn ở ô xem trước trước khi phân tích."
        )
    return {
        "file_type": extension[1:],
        "source_mode": "file",
        "raw_text": raw_text,
        "text": text,
        "sections": split_sections(text),
        "warnings": warnings,
        **meta,
    }
