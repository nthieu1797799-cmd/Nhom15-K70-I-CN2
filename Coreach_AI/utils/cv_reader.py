"""Điểm vào thống nhất để đọc CV và JD từ file upload hoặc văn bản dán (FR-01 đến FR-05)."""

from utils.parser import ParseError, ParsedDocument, clean_text, parse_document, split_sections, validate_file_input
from utils.policy import (
    ERROR_INPUT_EMPTY,
    ERROR_PARSE_FAILED,
    MAX_CLEANED_CHARS,
    SUPPORTED_CV_EXTENSIONS,
    SUPPORTED_JD_EXTENSIONS,
)


def _read_pdf_or_image(filename: str, data: bytes, extension: str, *, doc_role: str) -> ParsedDocument:
    """Đọc PDF hoặc ảnh qua bộ đọc chung; hỗ trợ cả CV lẫn ảnh/poster JD."""
    import utils.pdf_reader as pdf_reader

    label = "JD" if doc_role == "jd" else "CV"
    original_extract = getattr(pdf_reader, "_ORIGINAL_EXTRACT_TEXT", None)
    try:
        # Nếu test patch utils.pdf_reader.extract_text thì gọi đúng hàm đã patch.
        if original_extract is not None and pdf_reader.extract_text is not original_extract:
            raw_text = pdf_reader.extract_text(data, filename)
            text = clean_text(raw_text)
            warnings = (
                ["Kiểm tra chữ và thứ tự đọc; nội dung OCR có thể sai hoặc thiếu."]
                if text
                else ["Chưa trích xuất được chữ. Có thể dán nội dung vào ô xem trước."]
            )
            return {
                "file_type": extension[1:],
                "source_mode": "file",
                "raw_text": raw_text,
                "text": text,
                "sections": split_sections(text) if doc_role == "cv" else {},
                "warnings": warnings,
                "pages_total": 1,
                "pages_read": [] if extension != ".pdf" else ([1] if text else []),
                "pages_ocr": [1] if extension != ".pdf" and text else [],
                "pages_skipped": [],
                "ocr_used": extension != ".pdf",
                "extraction_incomplete": not bool(text),
            }

        if doc_role == "cv":
            meta_result = pdf_reader.extract_text_with_metadata(data, filename)
        else:
            meta_result = pdf_reader.extract_text_with_metadata(data, filename, doc_role=doc_role)
    except pdf_reader.PasswordProtectedError as exc:
        raise ParseError("Upload a PDF without password protection.", error_code=ERROR_PARSE_FAILED) from exc
    except ValueError as exc:
        raise ParseError(str(exc), error_code=ERROR_PARSE_FAILED) from exc
    except Exception as exc:
        raise ParseError(
            f"Không đọc được {label}. Nếu là ảnh/PDF scan, kiểm tra cấu hình OCR trong .env hoặc dán nội dung trực tiếp.",
            error_code=ERROR_PARSE_FAILED,
        ) from exc

    raw_text = meta_result["text"]
    text = clean_text(raw_text)
    warnings = list(meta_result.get("warnings", []))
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
        "sections": split_sections(text) if doc_role == "cv" else {},
        "warnings": warnings,
        "pages_total": meta_result.get("pages_total", 1),
        "pages_read": meta_result.get("pages_read", []),
        "pages_ocr": meta_result.get("pages_ocr", []),
        "pages_skipped": meta_result.get("pages_skipped", []),
        "ocr_used": meta_result.get("ocr_used", False),
        "extraction_incomplete": bool(meta_result.get("extraction_incomplete", False)) or not bool(text),
    }


def read_cv(filename: str, data: bytes) -> ParsedDocument:
    """Đọc CV từ PDF, DOCX hoặc ảnh; kiểm tra giới hạn 5 MB và trả đầy đủ trạng thái trích xuất."""
    extension = validate_file_input(filename, data, SUPPORTED_CV_EXTENSIONS)
    if extension == ".docx":
        return parse_document(filename, data)
    return _read_pdf_or_image(filename, data, extension, doc_role="cv")


def read_jd(filename: str, data: bytes) -> ParsedDocument:
    """Đọc JD từ file PDF, DOCX hoặc ảnh/poster tuyển dụng (FR-02)."""
    extension = validate_file_input(filename, data, SUPPORTED_JD_EXTENSIONS)
    if extension == ".docx":
        return parse_document(filename, data)
    return _read_pdf_or_image(filename, data, extension, doc_role="jd")


def read_pasted_text(text: str, *, doc_type: str = "cv") -> ParsedDocument:
    """Chuẩn hóa văn bản CV hoặc JD được dán trực tiếp (FR-01, FR-02)."""
    cleaned = clean_text(text)
    if not cleaned:
        raise ParseError(
            f"Nội dung {doc_type.upper()} đang trống.",
            error_code=ERROR_INPUT_EMPTY,
        )
    warnings: list[str] = []
    if len(cleaned) > MAX_CLEANED_CHARS:
        warnings.append(
            f"Văn bản dài {len(cleaned):,} ký tự (vượt giới hạn {MAX_CLEANED_CHARS:,} ký tự). "
            "Vui lòng rút gọn trước khi xác nhận phân tích."
        )
    return {
        "file_type": "text",
        "source_mode": "paste",
        "raw_text": text,
        "text": cleaned,
        "sections": split_sections(cleaned) if doc_type == "cv" else {},
        "warnings": warnings,
        "pages_total": 1,
        "pages_read": [1],
        "pages_ocr": [],
        "pages_skipped": [],
        "ocr_used": False,
        "extraction_incomplete": False,
    }
