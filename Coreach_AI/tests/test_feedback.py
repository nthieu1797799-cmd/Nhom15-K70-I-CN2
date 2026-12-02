"""Kiểm thử nhận xét có căn cứ và đầu vào dành cho API tương lai."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils.feedback import build_feedback_input, build_feedback_rows


class FeedbackTests(unittest.TestCase):
    def test_mixed_criteria_keep_evidence_without_inventing_experience(self):
        result = {"overall_score": 50, "criteria": [
            {"requirement": "Python", "status": "matched", "evidence": "Dự án Python"},
            {"requirement": "Docker", "status": "partial", "evidence": "Học Docker"},
            {"requirement": "AWS", "status": "missing", "evidence": ""},
        ]}
        before = deepcopy(result)
        rows = build_feedback_rows(result)
        self.assertEqual([row["Nhóm nhận xét"] for row in rows], [
            "Điểm mạnh", "Cần làm rõ", "Chưa thấy bằng chứng"
        ])
        self.assertEqual(rows[0]["Bằng chứng trong CV"], "Dự án Python")
        self.assertEqual(rows[2]["Bằng chứng trong CV"], "Chưa tìm thấy")
        self.assertIn("Nếu có", rows[2]["Gợi ý cải thiện"])
        self.assertEqual(result, before)

    def test_empty_results_do_not_generate_generic_findings(self):
        self.assertEqual(build_feedback_rows({"overall_score": 0, "criteria": []}), [])

    def test_api_input_uses_snapshot_and_does_not_include_account_identifiers(self):
        snapshot = {"cv_text": "CV đã sửa", "jd_text": "JD đã chấm", "job_position": "Developer",
                    "user_id": 3, "request_id": "private", "result": {"overall_score": 100,
                    "criteria": [{"requirement": "Python", "status": "matched", "evidence": "Python"}]}}
        payload = build_feedback_input(snapshot)
        self.assertEqual(payload["cv_text"], "CV đã sửa")
        self.assertEqual(payload["jd_text"], "JD đã chấm")
        self.assertNotIn("user_id", payload)
        self.assertNotIn("request_id", payload)
        payload["criteria"][0]["evidence"] = "Thay đổi"
        self.assertEqual(snapshot["result"]["criteria"][0]["evidence"], "Python")


if __name__ == "__main__":
    unittest.main()
