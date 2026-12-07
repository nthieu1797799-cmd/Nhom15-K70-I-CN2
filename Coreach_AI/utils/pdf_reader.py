"""Đọc PDF/ảnh với theo dõi số trang đọc, trang OCR, trang bỏ qua và giới hạn timeout."""

import base64
import os
from pathlib import Path

from typing import Any

import pymupdf
from dotenv import load_dotenv
from openai import OpenAI

from utils.parser import extract_pdf_page_text
from utils.policy import MAX_OCR_IMAGE_PAGES, OCR_TIMEOUT_SECONDS

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

MODEL = os.getenv("OPENAI_OCR_MODEL") or os.getenv("OPENAI_MODEL", "gpt-6-luna")

OCR_PROMPT = (
    "Transcribe all the text in these CV images accurately. "
    "Keep the original language (including Vietnamese diacritics). "
    "If the CV uses a multi-column layout, read the top header first, then read the ENTIRE left column "
    "from top to bottom, then read the ENTIRE right column from top to bottom (never merge text from "
    "different columns onto the same line). "
    "Ignore decorative background watermarks, shapes, or icons. "
    "Do not summarize, translate or add comments. Output only the text."
)

JD_OCR_PROMPT = (
    "Transcribe all readable text in these job description or recruitment poster images accurately. "
    "Keep the original language (including Vietnamese diacritics). "
    "Include text inside circular badges, icons, tables, banners, and sticky notes. "
    "IMPORTANT: Merge wrapped lines that belong to the same sentence, bullet point, heading, or sticky note "
    "onto ONE complete line (for example: 'Dành cho học sinh 1 - 12', 'Mỗi buổi học từ 50 - 60 phút', "
    "'Có bộ phận riêng hỗ trợ đặt, đổi và hủy lịch học.', 'Học linh hoạt - Hiệu quả - Không lo bỏ lỡ bài!'). "
    "If multiple short subject/skill badges appear side by side (like Toán, Lý, Hóa, Anh), write them on ONE line "
    "separated by commas (for example: 'Môn học: Toán, Lý, Hóa, Anh'). "
    "Ignore purely decorative illustrations without text. "
    "Do not summarize, translate or add comments. Output only the cleaned transcribed text."
)


class PasswordProtectedError(Exception):
    """PDF có khóa mật khẩu, không đọc được nội dung."""


def _detect_kind(data: bytes):
    """Nhận diện định dạng thật qua magic bytes thay vì chỉ tin phần mở rộng file."""
    if b"%PDF-" in data[:1024]:
        return "pdf", None
    if data.startswith(b"\xff\xd8\xff"):
        return "image", "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image", "image/webp"
    raise ValueError("Định dạng file không được hỗ trợ. Vui lòng tải PDF, PNG, JPG hoặc WEBP.")


def _client(timeout_seconds: int = OCR_TIMEOUT_SECONDS) -> OpenAI:
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY not found. Add it to your .env file.")
    return OpenAI(timeout=timeout_seconds)


def _transcribe(
    images: list,
    timeout_seconds: int = OCR_TIMEOUT_SECONDS,
    *,
    doc_role: str = "cv",
) -> str:
    """Chuyển danh sách (mime_type, bytes) sang chữ bằng OpenAI Responses API."""
    prompt = JD_OCR_PROMPT if doc_role == "jd" else OCR_PROMPT
    content: list[dict[str, Any]] = [{"type": "input_text", "text": prompt}]
    for mime, data in images:
        b64 = base64.b64encode(data).decode("utf-8")
        content.append({
            "type": "input_image",
            "image_url": f"data:{mime};base64,{b64}",
        })
    payload: Any = [{"role": "user", "content": content}]
    target_model = (os.getenv("OPENAI_OCR_MODEL") or "").strip() or (os.getenv("OPENAI_MODEL") or "").strip() or MODEL
    response = _client(timeout_seconds=timeout_seconds).responses.create(
        model=target_model,
        input=payload,
    )
    return response.output_text.strip()


def extract_text_with_metadata(
    file_bytes: bytes,
    filename: str = "",
    max_image_pages: int = MAX_OCR_IMAGE_PAGES,
    timeout_seconds: int = OCR_TIMEOUT_SECONDS,
    *,
    doc_role: str = "cv",
) -> dict:
    """Đọc chữ từ PDF hoặc ảnh; báo rõ trang đọc trực tiếp, trang OCR và các trang bị bỏ qua (FR-05, BR-IN-03)."""
    kind, mime = _detect_kind(file_bytes)

    if kind == "image":
        if doc_role == "cv":
            text = _transcribe([(mime, file_bytes)], timeout_seconds=timeout_seconds)
        else:
            text = _transcribe([(mime, file_bytes)], timeout_seconds=timeout_seconds, doc_role=doc_role)
        warnings = [
            "Ảnh đã được gửi tới dịch vụ OCR ngoài để đọc chữ. Kiểm tra lại nội dung và PII trước khi phân tích."
        ]
        if not text.strip():
            warnings.append("Chưa trích xuất được chữ từ ảnh. Vui lòng bổ sung nội dung vào ô xem trước.")
        return {
            "text": text,
            "pages_total": 1,
            "pages_read": [],
            "pages_ocr": [1],
            "pages_skipped": [],
            "ocr_used": True,
            "extraction_incomplete": not bool(text.strip()),
            "warnings": warnings,
        }

    texts: list[str] = []
    scanned: list[tuple[str, bytes]] = []
    pages_read: list[int] = []
    pages_ocr: list[int] = []
    pages_skipped: list[int] = []
    warnings: list[str] = []
    has_embedded_images = False

    with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
        if doc.needs_pass:
            raise PasswordProtectedError()
        pages_total = len(doc)
        for index, page in enumerate(doc, start=1):
            text = extract_pdf_page_text(page)
            if page.get_images():
                has_embedded_images = True
            if len(text.strip()) >= 30:
                texts.append(text)
                pages_read.append(index)
            elif len(scanned) < max_image_pages:
                pix = page.get_pixmap(dpi=150)
                scanned.append(("image/png", pix.tobytes("png")))
                pages_ocr.append(index)
            else:
                pages_skipped.append(index)

    ocr_used = False
    if scanned:
        ocr_used = True
        if doc_role == "cv":
            texts.append(_transcribe(scanned, timeout_seconds=timeout_seconds))
        else:
            texts.append(_transcribe(scanned, timeout_seconds=timeout_seconds, doc_role=doc_role))
        warnings.append(
            f"Đã dùng OCR ngoài cho các trang scan/ảnh: {', '.join(str(p) for p in pages_ocr)}. "
            "Kiểm tra lại độ chính xác trước khi xác nhận."
        )

    extraction_incomplete = bool(pages_skipped)
    if pages_skipped:
        skipped_list = ", ".join(str(p) for p in pages_skipped)
        warnings.append(
            f"Tài liệu vượt giới hạn {max_image_pages} trang scan/ảnh; các trang chưa được OCR: {skipped_list}. "
            "Vui lòng bổ sung nội dung các trang này vào ô xem trước trước khi chấm."
        )

    if has_embedded_images and not ocr_used:
        warnings.append("PDF có chứa hình ảnh nhúng; kiểm tra xem có thông tin nằm trong ảnh chưa được trích xuất.")
    if pages_total > 0:
        warnings.append("Nếu tài liệu có bố cục nhiều cột, kiểm tra lại thứ tự đọc ở bản xem trước.")

    full_text = "\n".join(texts)
    if not full_text.strip():
        extraction_incomplete = True
        warnings.append("Chưa trích xuất được chữ từ PDF. Vui lòng dán nội dung vào ô xem trước.")

    return {
        "text": full_text,
        "pages_total": pages_total,
        "pages_read": pages_read,
        "pages_ocr": pages_ocr,
        "pages_skipped": pages_skipped,
        "ocr_used": ocr_used,
        "extraction_incomplete": extraction_incomplete,
        "warnings": warnings,
    }


def extract_text(file_bytes: bytes, filename: str = "", max_image_pages: int = MAX_OCR_IMAGE_PAGES) -> str:
    """Giữ chữ trích xuất cho API tương thích với bộ kiểm thử hiện có."""
    return extract_text_with_metadata(file_bytes, filename=filename, max_image_pages=max_image_pages)["text"]


_ORIGINAL_EXTRACT_TEXT = extract_text
