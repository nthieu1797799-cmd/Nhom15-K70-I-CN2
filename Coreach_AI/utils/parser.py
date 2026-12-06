"""Đọc PDF/DOCX thành chữ và chia mục CV bằng quy tắc; không gọi mô hình AI."""

from io import BytesIO
from pathlib import Path
import re
import unicodedata
from typing import TypedDict
from zipfile import BadZipFile

# Thư viện cài thêm PyMuPDF: đọc nội dung chữ của PDF.
import pymupdf
# Thư viện cài thêm python-docx: Document/Table/Paragraph dùng để đọc DOCX.
from docx import Document
# Thư viện cài thêm python-docx: Document/Table/Paragraph dùng để đọc DOCX.
from docx.table import Table
# Thư viện cài thêm python-docx: Document/Table/Paragraph dùng để đọc DOCX.
from docx.text.paragraph import Paragraph


class ParseError(ValueError):
    """Lớp lỗi tự viết cho file hỏng, định dạng không hỗ trợ hoặc không đọc được."""


class ParsedDocument(TypedDict):
    """Khai báo kiểu dict đầu ra của parser; đây là lớp mô tả kiểu, không phải hàm hay bảng SQL."""
    file_type: str
    raw_text: str
    text: str
    sections: dict[str, str]
    warnings: list[str]


SECTION_HEADINGS = {
    "skills": {"skills", "technical skills", "key skills", "ky nang", "ky nang chuyen mon"},
    "experience": {
        "experience", "work experience", "professional experience",
        "employment history", "kinh nghiem", "kinh nghiem lam viec",
    },
    "education": {"education", "academic background", "hoc van", "trinh do hoc van"},
    "projects": {"projects", "personal projects", "du an", "du an ca nhan"},
    "certifications": {"certifications", "certificates", "chung chi"},
    "summary": {"summary", "profile", "objective", "gioi thieu", "muc tieu nghe nghiep"},
    "other": {"languages", "interests", "awards", "references", "ngoai ngu", "so thich", "giai thuong"},
}


def clean_text(text: str) -> str:
    """Làm sạch chữ trích xuất, giữ dấu tiếng Việt, ký hiệu kỹ năng và ranh giới dòng để so khớp."""
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(
        char for char in text
        if char in "\n\t" or unicodedata.category(char) not in {"Cc", "Cf"}
    )
    lines = [re.sub(r"[^\S\n]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def split_sections(text: str) -> dict[str, str]:
    """Chia chữ CV theo tiêu đề Việt/Anh như kỹ năng, kinh nghiệm, học vấn; phần không nhận ra được giữ trong other."""
    sections: dict[str, list[str]] = {key: [] for key in SECTION_HEADINGS}
    current = "other"
    for line in text.splitlines():
        heading = unicodedata.normalize("NFD", line.casefold().strip(" :：-–—•"))
        heading = "".join(char for char in heading if not unicodedata.combining(char))
        heading = heading.replace("đ", "d")
        section = next((key for key, names in SECTION_HEADINGS.items() if heading in names), None)
        if section is not None:
            current = section
        else:
            sections[current].append(line)
    return {key: "\n".join(lines) for key, lines in sections.items()}


def _read_pdf(data: bytes) -> tuple[str, list[str]]:
    """Đọc bytes PDF bằng PyMuPDF; trả chữ và cảnh báo; từ chối PDF khóa mật khẩu, chưa nhận dạng ảnh bằng OCR."""
    warnings = []
    pages = []
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            if document.needs_pass:
                raise ParseError("Upload a PDF without password protection.")
            for number, page in enumerate(document, start=1):
                text = page.get_text(sort=True)
                pages.append(text)
                if not text.strip():
                    warnings.append(
                        f"Page {number} has no selectable text. It may be scanned or blank. "
                        "OCR is not available yet; paste any missing content into the preview."
                    )
    except ParseError:
        raise
    except (RuntimeError, ValueError) as exc:
        raise ParseError("The PDF could not be read. Check that it is a valid PDF.") from exc
    warnings.append("For multi-column PDFs, check the reading order in the preview before analyzing.")
    return "\n".join(pages), warnings


def _body_lines(container):
    """Lần lượt yield chữ trong đoạn văn và bảng DOCX, kể cả bảng lồng; tránh đọc lặp các ô đã gộp."""
    for block in container.iter_inner_content():
        if isinstance(block, Paragraph):
            yield block.text
        elif isinstance(block, Table):
            for row in block.rows:
                seen = set()
                for cell in row.cells:
                    # Một ô gộp có thể xuất hiện nhiều lần trong hàng; chỉ lấy chữ một lần.
                    if cell._tc not in seen:
                        seen.add(cell._tc)
                        yield from _body_lines(cell)


def _read_docx(data: bytes) -> tuple[str, list[str]]:
    """Đọc bytes DOCX bằng python-docx; trả chữ và cảnh báo về ảnh, text box, header/footer có thể chưa được lấy."""
    try:
        document = Document(BytesIO(data))
        lines = list(_body_lines(document))
        warnings = []
        if document.element.xpath(".//w:drawing | .//w:pict"):
            warnings.append(
                "This DOCX contains images or drawings. Text inside images or text boxes "
                "may be missing; check and complete the preview."
            )
        warnings.append("DOCX headers and footers are not included; add any relevant content to the preview.")
        return "\n".join(lines), warnings
    except (BadZipFile, SyntaxError, KeyError, ValueError, OSError) as exc:
        raise ParseError("The DOCX could not be read. Check that it is a valid, unencrypted DOCX.") from exc


def parse_document(filename: str, data: bytes) -> ParsedDocument:
    """Nhận tên file và bytes PDF/DOCX; trả dict file_type/raw_text/text/sections/warnings hoặc phát sinh ParseError."""
    extension = Path(filename).suffix.lower()
    if extension not in {".pdf", ".docx"}:
        raise ParseError("Unsupported file type. Upload a PDF or DOCX file.")
    if not data:
        raise ParseError("The uploaded file is empty.")
    raw_text, warnings = _read_pdf(data) if extension == ".pdf" else _read_docx(data)
    text = clean_text(raw_text)
    if "\ufffd" in text:
        warnings.append("Some characters could not be decoded. Correct them in the preview.")
    if not text:
        warnings.append("No text was extracted. Paste the CV content into the preview to continue.")
    return {
        "file_type": extension[1:],
        "raw_text": raw_text,
        "text": text,
        "sections": split_sections(text),
        "warnings": warnings,
    }
