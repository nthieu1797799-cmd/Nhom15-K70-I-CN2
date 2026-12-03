"""Kiểm tra ánh xạ dataset và ghi theo đợt, không cần máy chủ MySQL."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "import_samples", Path(__file__).resolve().parents[1] / "data" / "import_samples.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class FakeConnection:
    def __init__(self):
        self.keys = set()
        self.rowcount = 0
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self

    def executemany(self, sql, rows):
        self.rowcount = 0
        for row in rows:
            key = row[-2:]
            if key not in self.keys:
                self.keys.add(key)
                self.rowcount += 1

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


class ImportTests(unittest.TestCase):
    def test_cv_mapping_and_missing_content(self):
        values = module.convert_row("cv", {"ID": "7", "Resume_str": " Python ", "Category": "IT"})
        self.assertEqual(values, ("CV mẫu", "", "IT", "Python", "it", "opensporks/resumes", "7"))
        self.assertIsNone(module.convert_row("cv", {"ID": "7", "Resume_str": " "}))

    def test_jd_preserves_requirements_and_unicode(self):
        values = module.convert_row("jd", {"id": 1, "job_title": "Lập trình viên",
            "job_description": "Làm phần mềm", "requirements": "Python", "benefits": "Bảo hiểm"})
        self.assertEqual(values[1], "Lập trình viên")
        self.assertIn("Yêu cầu:\nPython", values[4])
        self.assertIn("Quyền lợi:\nBảo hiểm", values[4])
        self.assertIsNone(values[5])  # Không suy đoán ngành từ chức danh khi nhãn nguồn thiếu.
        self.assertIsNone(module.convert_row("jd", {"id": 2, "job_title": "Chưa có mô tả"}))

    def test_batches_rerun_limit_and_skipped_rows(self):
        rows = [{"ID": str(i), "Resume_str": "CV"} for i in range(3)] + [{"ID": "4"}]
        connection = FakeConnection()
        with patch.object(module, "source_rows", return_value=iter(rows)):
            report = module.import_dataset("cv", None, connection, batch_size=2)
        self.assertEqual(report["inserted"], 3)
        self.assertEqual(report["skipped"], 1)
        self.assertEqual(connection.commits, 2)
        with patch.object(module, "source_rows", return_value=iter(rows)):
            report = module.import_dataset("cv", None, connection, limit=2)
        self.assertEqual(report["inserted"], 0)
        self.assertEqual(report["existing"], 2)
        self.assertEqual(report["scanned"], 2)

    def test_failure_rolls_back_current_batch(self):
        connection = FakeConnection()
        with patch.object(module, "source_rows", return_value=iter([{"ID": "1", "Resume_str": "CV"}])), \
             patch.object(connection, "executemany", side_effect=RuntimeError("interrupted")):
            with self.assertRaises(RuntimeError):
                module.import_dataset("cv", None, connection)
        self.assertEqual(connection.rollbacks, 1)
        self.assertEqual(connection.commits, 0)


if __name__ == "__main__":
    unittest.main()
