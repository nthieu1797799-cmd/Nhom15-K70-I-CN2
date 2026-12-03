"""Kiểm thử giao diện Streamlit đầu-cuối cho CV Analysis retry/PDF và Phỏng vấn thử/Báo cáo P1."""

from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils.matching import evaluate_cv_jd

APP = str(Path(__file__).resolve().parents[1] / "app.py")


class UiEndToEndTests(unittest.TestCase):
    def setUp(self):
        previous_model_module = sys.modules.get("sentence_transformers")
        fake_model = ModuleType("sentence_transformers")
        setattr(fake_model, "SentenceTransformer", lambda name, **kw: object())
        sys.modules["sentence_transformers"] = fake_model

        def restore_model_module():
            if previous_model_module is None:
                sys.modules.pop("sentence_transformers", None)
            else:
                sys.modules["sentence_transformers"] = previous_model_module

        self.addCleanup(restore_model_module)

    def test_cv_analysis_retry_advisor_and_retrieval(self):
        report = evaluate_cv_jd(
            "KINH NGHIỆM LÀM VIỆC\nLàm Backend 12 tháng bằng Python và SQL",
            "Tối thiểu 3 năm Backend bắt buộc\nPython bắt buộc\nSQL bắt buộc",
        )
        app = AppTest.from_file(APP, default_timeout=30).run()
        app.session_state["match_result"] = report
        app.session_state["analysis_snapshot"] = {
            "request_id": report["request_id"],
            "input_hash": report["input_hash"],
            "cv_text": "KINH NGHIỆM LÀM VIỆC\nLàm Backend 12 tháng bằng Python và SQL",
            "jd_text": "Tối thiểu 3 năm Backend bắt buộc\nPython bắt buộc\nSQL bắt buộc",
            "job_position": "Backend Developer",
            "company": "Coreach",
            "jd_requirements": [
                {
                    "requirement_id": "req_1",
                    "category": "skills",
                    "priority": "required",
                    "operator": "has",
                    "raw_text": "Python bắt buộc",
                    "skill_id": "Python",
                    "include_in_scoring": True,
                }
            ],
            "result": report,
        }

        app.switch_page("app_pages/cv_analysis.py").run()
        self.assertFalse(app.exception)

        fake_advice = {
            "advisor_status": "complete",
            "advice": {
                "summary": "Tư vấn AI đã hoàn tất",
                "strengths": [],
                "gaps": [],
                "action_plan": [],
                "rewrite_examples": [],
                "limitations": [],
                "source": "llm",
            },
        }
        fake_samples = {
            "retrieval_status": "complete",
            "samples": {
                "jd_samples": [{"sample_id": "jd:1", "source": "s", "title": "Backend Python", "reason": "Trùng Python", "snippet": "Python"}],
                "cv_samples": [],
                "actual_counts": {"jd": 1, "cv": 0},
                "source": "local_index",
                "reasons": [],
                "disclaimer": "Mẫu tham khảo",
            },
        }
        with patch("utils.feedback.generate_structured_advice", return_value=fake_advice), \
                patch("utils.retrieval.retrieve_samples_for_jd", return_value=fake_samples):
            app.button(key="retry_advisor").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["match_result"]["advisor_status"], "complete")

            app.button(key="retry_retrieval").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["match_result"]["retrieval_status"], "complete")
            self.assertEqual(app.session_state["match_result"]["report_status"], "complete")

    def test_mock_interview_and_report_show_empty_then_real_scores(self):
        app = AppTest.from_file(APP, default_timeout=30).run()
        app.switch_page("app_pages/interview_report.py").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.metric)
        self.assertTrue(app.info)

        app.switch_page("app_pages/mock_interview.py").run()
        self.assertFalse(app.exception)
        with patch("utils.interview.generate_first_question", return_value="Giải thích index trong SQL?"), \
                patch("utils.interview.evaluate_interview_turn", return_value={
                    "question_type": "technical",
                    "rubric": {"technical_accuracy": 3, "clarity": 4, "example_quality": 3, "star_method": None},
                    "feedback": "Trả lời tốt.",
                    "evidence_quote": "Dùng B-tree index",
                    "next_question": "Câu hỏi tiếp theo?",
                    "source": "rules",
                }), \
                patch("utils.interview.generate_speech", return_value=None):
            app.button(key="start_interview_btn").click().run()
            self.assertFalse(app.exception)
            app.text_area(key="user_answer").set_value("Dùng B-tree index để tối ưu truy vấn.").run()
            app.button(key="submit_interview_btn").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.session_state["interview_history"]), 1)

        app.switch_page("app_pages/interview_report.py").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "1")
        self.assertEqual(app.metric[1].value, "83.3/100")
        self.assertEqual(app.metric[3].value, "N/A")


if __name__ == "__main__":
    unittest.main()
