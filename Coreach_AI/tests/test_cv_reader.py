"""Kiểm tra ưu tiên bộ OCR của Huy, không gọi dịch vụ bên ngoài trong test."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils.cv_reader import read_cv
from utils.parser import ParseError
from utils.pdf_reader import PasswordProtectedError
from test_cv_parser import sample_docx


class CVReaderTests(unittest.TestCase):
    def test_pdf_and_images_use_huy_reader(self):
        for filename in ("cv.pdf", "cv.png", "cv.jpg", "cv.webp"):
            with self.subTest(filename=filename), patch("utils.pdf_reader.extract_text", return_value="KỸ NĂNG\nPython") as reader:
                result = read_cv(filename, b"sample")
                reader.assert_called_once_with(b"sample", filename)
                self.assertEqual(result["sections"]["skills"], "Python")

    def test_docx_remains_supported_without_ocr(self):
        with patch("utils.pdf_reader.extract_text") as reader:
            result = read_cv("cv.docx", sample_docx())
            self.assertIn("Nguyễn Văn An", result["text"])
            reader.assert_not_called()

    def test_ocr_errors_leave_readable_input_error(self):
        for error in (PasswordProtectedError(), RuntimeError("OCR unavailable")):
            with patch("utils.pdf_reader.extract_text", side_effect=error), self.assertRaises(ParseError):
                read_cv("cv.pdf", b"sample")


if __name__ == "__main__":
    unittest.main()
