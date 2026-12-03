"""Kiểm tra phân ngành bảo thủ và migration/backfill không ghi đè dữ liệu cũ."""
from pathlib import Path
import sys
import unittest
import unicodedata
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils.industries import classify_industry
from data.normalize_industries import migrate_schema, scan_mysql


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

    def test_migration_idempotent(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = [(None, None, "idx", 1, "industry_code")]
        columns = {"sample_cvs": {"industry_code"}, "sample_jds": {"industry_code"}}
        migrate_schema(connection, columns)
        self.assertFalse(any("ALTER" in c.args[0] for c in cursor.execute.call_args_list))
        columns["sample_cvs"].clear()
        cursor.fetchall.return_value = []
        migrate_schema(connection, columns)
        self.assertIn("industry_code", columns["sample_cvs"])
        alters = [c.args[0] for c in cursor.execute.call_args_list if "ALTER" in c.args[0]]
        self.assertEqual(sum("ADD COLUMN" in sql for sql in alters), 1)

    def make_db(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.side_effect = [
            [(1, "IT", None), (2, "IT", "design"), (3, "Chưa xác định", None)], [],
            [(4, "Kế toán / Kiểm toán", None)], []]
        cursor.rowcount = 1
        return connection, cursor

    def test_preview_does_not_write_and_apply_preserves_existing_codes(self):
        columns = {"sample_cvs": {"industry_code"}, "sample_jds": {"industry_code"}}
        connection, cursor = self.make_db()
        report = scan_mysql(connection, columns)
        cursor.executemany.assert_not_called()
        connection.commit.assert_not_called()
        self.assertEqual(report["cv"]["groups"], {"it": 1, "design": 1, "pending": 1})
        connection, cursor = self.make_db()
        report = scan_mysql(connection, columns, apply=True)
        self.assertEqual(cursor.executemany.call_args_list[0].args[1], [("it", 1, "IT")])
        self.assertIn("industry_code IS NULL", cursor.executemany.call_args.args[0])
        self.assertEqual(report["cv"]["preserved"], 1)
        self.assertEqual(report["cv"]["updated"], 1)
        self.assertEqual(connection.commit.call_count, 2)

    def test_backfill_failure_rolls_back(self):
        connection, cursor = self.make_db()
        cursor.executemany.side_effect = RuntimeError("lost connection")
        with self.assertRaises(RuntimeError):
            scan_mysql(connection, {"sample_cvs": {"industry_code"}}, apply=True)
        connection.rollback.assert_called_once()
        connection.commit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
