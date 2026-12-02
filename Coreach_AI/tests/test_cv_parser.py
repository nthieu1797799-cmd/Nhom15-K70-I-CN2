"""Run from the repository root: python -m unittest discover -s Coreach_AI/tests."""

from io import BytesIO
from pathlib import Path
import sys
import unittest

import pymupdf
from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils.parser import ParseError, clean_text, parse_document


def sample_docx():
    document = Document()
    document.add_paragraph("Nguyễn Văn An")
    document.add_paragraph("KỸ NĂNG")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Python"
    table.cell(0, 1).text = "SQL"
    document.add_paragraph("KINH NGHIỆM LÀM VIỆC:")
    document.add_paragraph("Built a recruitment app")
    document.add_paragraph("HỌC VẤN")
    document.add_paragraph("Đại học Quốc gia")
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def sample_pdf(blank_page=False, encrypted=False):
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((50, 50), "SKILLS\nPython\nSQL")
        if blank_page:
            document.new_page()
        options = {}
        if encrypted:
            options = dict(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="secret")
        return document.tobytes(**options)


class ParserTests(unittest.TestCase):
    def test_docx_tables_keep_order_and_vietnamese_sections(self):
        result = parse_document("CV.DOCX", sample_docx())
        self.assertEqual(result["sections"]["skills"], "Python\nSQL")
        self.assertEqual(result["sections"]["education"], "Đại học Quốc gia")
        self.assertIn("Nguyễn Văn An", result["sections"]["other"])
        self.assertLess(result["text"].index("SQL"), result["text"].index("Built"))

    def test_nested_table_and_merged_cells(self):
        document = Document()
        row = document.add_table(rows=1, cols=2).rows[0]
        cell = row.cells[0].merge(row.cells[1])
        cell.text = "Python"
        cell.add_table(rows=1, cols=1).cell(0, 0).text = "Docker"
        buffer = BytesIO()
        document.save(buffer)
        text = parse_document("cv.docx", buffer.getvalue())["text"]
        self.assertEqual(text.splitlines(), ["Python", "Docker"])

    def test_pdf_preserves_text_and_warns_on_blank_page(self):
        result = parse_document("cv.pdf", sample_pdf(blank_page=True))
        self.assertIn("Python", result["sections"]["skills"])
        self.assertTrue(any("Page 2" in warning for warning in result["warnings"]))

    def test_encrypted_pdf(self):
        with self.assertRaisesRegex(ParseError, "password"):
            parse_document("cv.pdf", sample_pdf(encrypted=True))

    def test_invalid_empty_and_unsupported_files(self):
        for name, content in [("cv.pdf", b"broken"), ("cv.docx", b"broken"),
                              ("cv.doc", b"text"), ("cv.pdf", b"")]:
            with self.subTest(name=name, content=content):
                with self.assertRaises(ParseError):
                    parse_document(name, content)

    def test_blank_docx_allows_manual_completion(self):
        buffer = BytesIO()
        Document().save(buffer)
        result = parse_document("blank.docx", buffer.getvalue())
        self.assertEqual(result["text"], "")
        self.assertTrue(any("No text" in warning for warning in result["warnings"]))

    def test_cleaning_keeps_accents_and_technical_skills(self):
        self.assertEqual(clean_text("Ky\u0303 năng\r\n\x00 C++\t C#  .NET\u200b"),
                         "Kỹ năng\nC++ C# .NET")


if __name__ == "__main__":
    unittest.main()
