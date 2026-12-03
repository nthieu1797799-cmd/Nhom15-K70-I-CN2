"""Kiểm tra phân ngành bảo thủ theo từ điển industries.json."""
from pathlib import Path
import sys
import unittest
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils.industries import classify_industry


class IndustryTests(unittest.TestCase):
    def test_english_vietnamese_and_unicode_share_code(self):
        for label in ("INFORMATION-TECHNOLOGY", " it Phần mềm ", "Công nghệ Thông tin",
                      unicodedata.normalize("NFD", "Công nghệ thông tin")):
            self.assertEqual(classify_industry(label)[0], "it")

    def test_multi_labels_require_agreement(self):
        self.assertEqual(classify_industry("Kế toán / Kiểm toán / Ngân hàng")[0], "finance")
        self.assertEqual(classify_industry("IT Phần mềm, Backend Developer")[0], "it")
        self.assertEqual(classify_industry("Giáo dục - Đào tạo / Chăm sóc khách hàng"),
                         (None, "multiple_groups"))
        self.assertIsNone(classify_industry("IT Phần mềm / Nhãn mới chưa biết")[0])
        self.assertIsNone(classify_industry("Marketing/PR/Quảng cáo, Công nghệ Thông tin")[0])

    def test_other_distinct_from_unknown_and_no_substring_guess(self):
        self.assertEqual(classify_industry("AGRICULTURE")[0], "other")
        for label in ("Chưa xác định", None, "", "CONSULTANT", "BPO", "hospitality"):
            self.assertIsNone(classify_industry(label)[0])


if __name__ == "__main__":
    unittest.main()
