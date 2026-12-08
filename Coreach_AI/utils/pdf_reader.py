import base64
import os

import pymupdf
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "gpt-5.6")

OCR_PROMPT = (
    "Transcribe all the text in these CV images exactly as written. "
    "Keep the original language (including Vietnamese diacritics) and the reading order. "
    "Do not summarize, translate or add comments. Output only the text."
)


class PasswordProtectedError(Exception):
    pass


def _detect_kind(data: bytes):
    """Detect the real file type from its first bytes, ignoring the extension.
    Returns ("pdf", None) or ("image", mime_type)."""
    if b"%PDF-" in data[:1024]:
        return "pdf", None
    if data.startswith(b"\xff\xd8\xff"):
        return "image", "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image", "image/webp"
    raise ValueError("Unsupported file type. Please upload a PDF, PNG or JPG file.")


def _client() -> OpenAI:
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY not found. Add it to your .env file.")
    return OpenAI()


def _transcribe(images: list) -> str:
    """images: list of (mime_type, bytes). One request for all pages."""
    content = [{"type": "input_text", "text": OCR_PROMPT}]
    for mime, data in images:
        b64 = base64.b64encode(data).decode("utf-8")
        content.append({
            "type": "input_image",
            "image_url": f"data:{mime};base64,{b64}",
        })
    response = _client().responses.create(
        model=MODEL,
        input=[{"role": "user", "content": content}],
    )
    return response.output_text.strip()


def extract_text(file_bytes: bytes, filename: str = "", max_image_pages: int = 4) -> str:
    """Read text from a PDF or an image. The type is detected from the content.
    PDF pages with real text are read directly; pages without text (scans)
    and image files are sent to the OpenAI model."""
    kind, mime = _detect_kind(file_bytes)

    if kind == "image":
        return _transcribe([(mime, file_bytes)])

    texts, scanned = [], []
    with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
        if doc.needs_pass:
            raise PasswordProtectedError()
        for page in doc:
            text = page.get_text(sort=True)
            if len(text.strip()) >= 30:
                texts.append(text)
            elif len(scanned) < max_image_pages:
                pix = page.get_pixmap(dpi=150)
                scanned.append(("image/png", pix.tobytes("png")))

    if scanned:
        texts.append(_transcribe(scanned))
    return "\n".join(texts)
