"""Kiểm tra chức năng DVS/dduwc sau merge; không gọi API thật."""

from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils.interview import calculate_final_score
from utils.matching import evaluate_cv_jd
from utils.star_grading import CVGrade, GradingError, grade_cv_text

APP = str(Path(__file__).resolve().parents[1] / "app.py")
CV = "KINH NGHIỆM\nTôi dùng Python xây API cho dự án nhóm."
JD = "Python bắt buộc"


def grade_payload():
    return {
        "analysis": {key: {"score": 6, "evidence": "Tôi dùng Python xây API cho dự án nhóm.", "suggestion": "Bổ sung thông tin thực tế."}
                     for key in ("situation", "task", "action", "result")},
        "summary": "Cần bổ sung kết quả dự án.",
        "rewritten_example": "Tôi dùng Python xây API cho dự án nhóm. Kết quả: [chưa cung cấp].",
    }


class BranchIntegrationTests(unittest.TestCase):
    def test_star_uses_text_and_rejects_unsupported_evidence(self):
        client = MagicMock()
        client.chat.completions.parse.return_value.choices = [
            SimpleNamespace(message=SimpleNamespace(refusal=None, parsed=CVGrade(**grade_payload())))
        ]
        grade = grade_cv_text(CV + "\nEmail: an@example.com", client=client)
        self.assertEqual(grade["overall"], 6)
        sent = client.chat.completions.parse.call_args.kwargs["messages"][-1]["content"]
        self.assertIn("Python", sent)
        self.assertNotIn("an@example.com", sent)
        bad = grade_payload()
        bad["analysis"]["result"]["evidence"] = "Tăng doanh thu 200%"
        client.chat.completions.parse.return_value.choices[0].message.parsed = CVGrade(**bad)
        with self.assertRaises(GradingError):
            grade_cv_text(CV, client=client)

        quoted = grade_payload()
        quoted["analysis"]["action"]["evidence"] = '"Tôi dùng Python... dự án nhóm."'
        client.chat.completions.parse.return_value.choices[0].message.parsed = CVGrade(**quoted)
        with patch.dict("os.environ", {"OPENAI_STAR_MODEL": "", "OPENAI_MODEL": ""}):
            grade_quoted = grade_cv_text(CV, client=client)
        self.assertEqual(grade_quoted["overall"], 6)
        self.assertEqual(client.chat.completions.parse.call_args.kwargs["model"], "gpt-5.6")

    def test_star_missing_configuration_does_not_create_client(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}), patch("utils.star_grading.OpenAI") as client:
            with self.assertRaises(GradingError):
                grade_cv_text(CV)
            client.assert_not_called()

    def test_star_ui_is_opt_in_and_preserves_match_score(self):
        report = evaluate_cv_jd(CV, JD)
        original = deepcopy(report)
        app = AppTest.from_file(APP, default_timeout=30).run()
        app.session_state["match_result"] = report
        app.session_state["analysis_snapshot"] = {
            "cv_text": CV, "jd_text": JD, "input_hash": report["input_hash"], "result": deepcopy(report),
        }
        with patch("components.star_review.grade_cv_text", return_value={**grade_payload(), "overall": 6}) as grade:
            app.switch_page("app_pages/cv_analysis.py").run()
            self.assertFalse(app.exception)
            grade.assert_not_called()
            app.button(key="grade_cv_star").click().run()
            self.assertFalse(app.exception)
            grade.assert_called_once_with(CV)
        self.assertEqual(app.session_state["match_result"]["scores"], original["scores"])
        self.assertEqual(app.session_state["match_result"]["star_review"]["grade"]["overall"], 6)
        app.session_state["analysis_snapshot"]["input_hash"] = "stale"
        app.run()
        self.assertTrue(app.button(key="grade_cv_star").disabled)
        self.assertFalse(any(m.label == "Điểm trình bày STAR" for m in app.metric))

    def test_five_turn_limit_and_audio_is_not_repeated_on_rerun(self):
        app = AppTest.from_file(APP, default_timeout=30).run()
        app.switch_page("app_pages/mock_interview.py").run()
        evaluation = {"question_type": "technical", "rubric": {"technical_accuracy": 3, "clarity": 3, "example_quality": 3, "star_method": None},
                      "feedback": "Có dẫn chứng.", "evidence_quote": "Python", "next_question": "Python là gì?", "source": "rules"}
        with patch("utils.interview.generate_first_question", return_value="Python là gì?"), \
                patch("utils.interview.evaluate_interview_turn", return_value=evaluation) as evaluate, \
                patch("utils.interview.generate_speech", return_value=None) as speech:
            app.button(key="start_interview_btn").click().run()
            for i in range(5):
                app.text_area(key="user_answer").set_value(f"Tôi đã dùng Python cho dự án {i}.").run()
                app.button(key="submit_interview_btn").click().run()
                self.assertFalse(app.exception)
            self.assertEqual(evaluate.call_count, 5)
            self.assertTrue(app.session_state["interview_ended"])
            self.assertEqual(len(app.session_state["interview_history"]), 5)
            self.assertTrue(app.button(key="submit_interview_btn").disabled)
            calls = speech.call_count
            app.run()
            self.assertEqual(speech.call_count, calls)

    def test_fullscreen_is_optional_and_blocks_submission_when_required(self):
        app = AppTest.from_file(APP, default_timeout=30).run()
        app.switch_page("app_pages/mock_interview.py").run()
        self.assertFalse(app.button(key="start_interview_btn").disabled)
        with patch("components.fullscreen_monitor.render_fullscreen_monitor", return_value=SimpleNamespace(is_fullscreen=False, exit_count=0)):
            app.checkbox(key="enable_fullscreen_monitor").check().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.button(key="start_interview_btn").disabled)
        with patch("components.fullscreen_monitor.render_fullscreen_monitor", return_value=SimpleNamespace(is_fullscreen=True, exit_count=0)), \
                patch("utils.interview.generate_first_question", return_value="Python là gì?"):
            app.run()
            app.button(key="start_interview_btn").click().run()
            self.assertTrue(app.session_state["is_monitoring"])
        with patch("components.fullscreen_monitor.render_fullscreen_monitor", return_value=SimpleNamespace(is_fullscreen=False, exit_count=2)):
            app.run()
            self.assertTrue(app.button(key="submit_interview_btn").disabled)
            app.button(key="end_interview_btn").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["completed_fullscreen_exit_count"], 2)
            self.assertTrue(app.session_state["interview_ended"])
            self.assertFalse(app.session_state["is_monitoring"])
            self.assertFalse(app.checkbox(key="enable_fullscreen_monitor").disabled)

    def test_dvs_penalty_boundaries(self):
        self.assertEqual([calculate_final_score(80, count) for count in range(7)], [80, 80, 56, 40, 24, 0, 0])


if __name__ == "__main__":
    unittest.main()
