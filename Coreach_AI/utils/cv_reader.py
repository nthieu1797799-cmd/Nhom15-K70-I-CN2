"""Ghép bộ đọc PDF/ảnh OCR của Huy với bộ đọc DOCX và phần xem trước CV."""
from pathlib import Path

from utils.parser import ParseError, clean_text, parse_document, split_sections


def read_cv(filename, data):
    """Ưu tiên extract_text của Huy cho PDF/ảnh; DOCX dùng parser nội bộ, trả cấu trúc chung cho giao diện."""
    extension = Path(filename).suffix.lower()
    if extension == ".docx":
        return parse_document(filename, data)
    if extension not in {".pdf", ".png", ".jpg", ".jpeg", ".webp"}:
        raise ParseError("Upload a PDF, DOCX, PNG, JPG or WEBP file.")
    # Import muộn: chỉ tải bộ OCR khi người dùng upload PDF/ảnh.
    from utils.pdf_reader import PasswordProtectedError, extract_text
    try:
        raw_text = extract_text(data, filename)
    except PasswordProtectedError as exc:
        raise ParseError("Upload a PDF without password protection.") from exc
    except Exception as exc:
        raise ParseError("Không đọc được CV. Nếu là ảnh/PDF scan, kiểm tra cấu hình OCR trong .env.") from exc
    text = clean_text(raw_text)
    return {
        "file_type": extension[1:], "raw_text": raw_text, "text": text,
        "sections": split_sections(text),
        "warnings": ["Kiểm tra chữ và thứ tự đọc; nội dung OCR có thể sai hoặc thiếu."]
        if text else ["Chưa trích xuất được chữ. Có thể dán nội dung vào ô xem trước."],
    }
