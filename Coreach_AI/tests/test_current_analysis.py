"""Kiểm tra kết quả CV hiện tại sau khi bỏ đăng nhập/lịch sử; không gọi MySQL hoặc API thật."""

from copy import deepcopy
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_cv_parser import sample_docx
from utils.matching import evaluate_cv_jd

APP = str(Path(__file__).resolve().parents[1] / "app.py")
RESULT = evaluate_cv_jd("KỸ NĂNG\nPython", "Python bắt buộc\nDocker ưu tiên")


class CurrentAnalysisTests(unittest.TestCase):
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
        self.match = self.enterContext(patch("utils.matching.match_cv_jd", return_value=deepcopy(RESULT)))
        self.enterContext(patch("utils.retrieval.retrieve_samples_for_jd", return_value={
            "retrieval_status": "empty",
            "samples": {"jd_samples": [], "cv_samples": [], "actual_counts": {"jd": 0, "cv": 0}, "source": "none", "reasons": [], "disclaimer": ""},
        }))
        self.enterContext(patch("utils.feedback.generate_structured_advice", return_value={
            "advisor_status": "unavailable",
            "advice": {"summary": "Tóm tắt theo quy tắc", "strengths": [], "gaps": [], "action_plan": [], "rewrite_examples": [], "limitations": [], "source": "rules"},
        }))
        try:
            import mysql.connector  # noqa: F401
        except ImportError:
            pass
        else:
            connect = self.enterContext(patch(
                "mysql.connector.connect", side_effect=AssertionError("Chấm CV không được truy cập MySQL"),
            ))
            self.addCleanup(connect.assert_not_called)

    def analyze(self, app):
        app.switch_page("app_pages/cv_screening.py").run()
        app.file_uploader(key="cv_upload").upload("cv.docx", sample_docx()).run()
        app.text_area(key="cv_preview").set_value("KỸ NĂNG\nPython chỉnh sửa").run()
        app.text_area(key="jd_text").set_value("Python bắt buộc\nDocker ưu tiên").run()
        app.button(key="analyze_cv").click().run()
        self.assertFalse(app.exception)

    def test_history_login_settings_are_absent_and_old_keys_cleared(self):
        app = AppTest.from_file(APP, default_timeout=30)
        app.session_state["session_analysis_history"] = [{"cv_text": "CV cũ"}]
        app.session_state["history_page"] = 2
        app.session_state["history_detail"] = 21
        app.run()
        self.assertFalse(app.exception)
        self.assertIsNone(app.session_state.get("session_analysis_history"))
        self.assertIsNone(app.session_state.get("history_page"))
        self.assertIsNone(app.session_state.get("history_detail"))
        nav_labels = [link.value.casefold() for link in app.page_link]
        self.assertFalse(any("lịch sử" in lbl or "settings" in lbl or "đăng nhập" in lbl for lbl in nav_labels))
        # Dashboard không hiển thị điểm giả 0/100 khi chưa chấm.
        metric_values = [m.value for m in app.metric]
        self.assertNotIn("0/100", metric_values)
        with self.assertRaises(ValueError):
            app.switch_page("app_pages/analysis_history.py")

    def test_current_result_and_feedback_survive_page_navigation_without_history(self):
        app = AppTest.from_file(APP, default_timeout=30).run()
        self.analyze(app)
        snapshot = app.session_state["analysis_snapshot"]
        self.assertEqual(snapshot["cv_text"], "KỸ NĂNG\nPython chỉnh sửa")
        self.assertEqual(snapshot["jd_text"], "Python bắt buộc\nDocker ưu tiên")
        app.switch_page("app_pages/cv_analysis.py").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "66.7%")
        self.assertTrue(any("Điểm mạnh" in str(df.value.to_dict()) for df in app.dataframe))
        app.switch_page("app_pages/dashboard.py").run()
        self.assertEqual(app.metric[0].value, "66.7%")
        self.assertIsNone(app.session_state.get("session_analysis_history"))
        self.match.assert_called_once()

    def test_new_analysis_replaces_old_result_and_snapshot(self):
        app = AppTest.from_file(APP, default_timeout=30).run()
        self.analyze(app)
        app.text_area(key="jd_text").set_value("Docker bắt buộc").run()
        self.assertIsNone(app.session_state.get("match_result"))
        self.assertIsNone(app.session_state.get("analysis_snapshot"))
        self.match.return_value = evaluate_cv_jd("KỸ NĂNG\nPython", "Docker bắt buộc")
        app.button(key="analyze_cv").click().run()
        app.switch_page("app_pages/cv_analysis.py").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "0.0%")
        self.assertEqual(app.session_state["analysis_snapshot"]["jd_text"], "Docker bắt buộc")
        self.assertIsNone(app.session_state.get("session_analysis_history"))
        self.assertEqual(self.match.call_count, 2)

    def test_new_session_has_no_previous_result(self):
        first = AppTest.from_file(APP, default_timeout=30).run()
        self.analyze(first)
        second = AppTest.from_file(APP, default_timeout=30).run()
        self.assertFalse(second.metric)  # Trạng thái rỗng ở Dashboard chưa có metric giả.
        second.switch_page("app_pages/cv_analysis.py").run()
        self.assertFalse(second.exception)
        self.assertTrue(second.info)
        self.assertIsNone(second.session_state.get("analysis_snapshot"))
        self.assertEqual(first.session_state["match_result"]["request_id"], RESULT["request_id"])
        self.assertEqual(first.session_state["match_result"]["scores"], RESULT["scores"])


if __name__ == "__main__":
    unittest.main()
