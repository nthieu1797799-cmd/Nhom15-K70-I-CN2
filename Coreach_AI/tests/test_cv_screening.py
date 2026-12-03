"""Kiểm thử giao diện nhập CV/JD, chỉnh sửa xem trước, xác nhận cấu trúc và vô hiệu hóa kết quả cũ."""

from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_cv_parser import sample_docx, sample_pdf
from utils.matching import evaluate_cv_jd


APP = str(Path(__file__).resolve().parents[1] / "app.py")


class ScreeningTests(unittest.TestCase):
    def screening(self):
        app = AppTest.from_file(APP, default_timeout=30).run()
        app.switch_page("app_pages/cv_screening.py").run()
        self.assertFalse(app.exception)
        return app

    def test_preview_edits_are_used_for_matching_and_result_is_invalidated(self):
        result = evaluate_cv_jd("SKILLS\nPython\nEdited evidence", "Python bắt buộc")
        fake_model = SimpleNamespace(SentenceTransformer=lambda name, **kw: object())
        with patch.dict(sys.modules, {"sentence_transformers": fake_model}), \
                patch("utils.pdf_reader.extract_text", return_value="New PDF CV Python evidence"), \
                patch("utils.matching.match_cv_jd", return_value=result) as match, \
                patch("utils.retrieval.retrieve_samples_for_jd", return_value={
                    "retrieval_status": "empty",
                    "samples": {"jd_samples": [], "cv_samples": [], "actual_counts": {"jd": 0, "cv": 0}, "source": "none", "reasons": [], "disclaimer": ""},
                }), \
                patch("utils.feedback.generate_structured_advice", return_value={
                    "advisor_status": "unavailable",
                    "advice": {"summary": "OK", "strengths": [], "gaps": [], "action_plan": [], "rewrite_examples": [], "limitations": [], "source": "rules"},
                }):
            app = self.screening()
            app.file_uploader(key="cv_upload").upload("cv.docx", sample_docx()).run()
            self.assertFalse(app.exception)
            self.assertIn("Nguyễn Văn An", app.text_area(key="cv_preview").value)
            app.text_area(key="cv_preview").set_value("SKILLS\nPython\nEdited evidence").run()
            app.text_area(key="jd_text").set_value("Python bắt buộc").run()
            app.button(key="analyze_cv").click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.success)
            self.assertEqual(match.call_args.args[:2], ("SKILLS\nPython\nEdited evidence", "Python bắt buộc"))
            self.assertEqual(app.session_state["cv_parsed"]["sections"]["skills"], "Python\nEdited evidence")
            app.text_area(key="jd_text").set_value("Docker bắt buộc").run()
            self.assertIsNone(app.session_state.get("match_result"))
            app.file_uploader(key="cv_upload").upload("new.pdf", sample_pdf()).run()
            self.assertFalse(app.exception)
            self.assertNotIn("Edited evidence", app.text_area(key="cv_preview").value)

    def test_paste_mode_works_without_file_upload_and_blocks_benefits_only_jd(self):
        app = self.screening()
        app.segmented_control(key="cv_input_mode").set_value("Dán chữ").run()
        app.text_area(key="cv_preview").set_value("KỸ NĂNG\nPython").run()
        app.text_area(key="jd_text").set_value("Quyền lợi: Lương tháng 13, bảo hiểm, được đào tạo AWS.").run()
        self.assertTrue(app.error)  # NO_REQUIREMENTS warning/error shown before analysis
        app.button(key="analyze_cv").click().run()
        self.assertIsNone(app.session_state.get("match_result"))

    def test_missing_and_corrupt_uploads_do_not_crash(self):
        app = self.screening()
        app.button(key="analyze_cv").click().run()
        self.assertTrue(app.warning)
        app.file_uploader(key="cv_upload").upload("broken.docx", b"broken").run()
        self.assertFalse(app.exception)
        self.assertTrue(app.error)
        self.assertIsNone(app.session_state["cv_parsed"])


if __name__ == "__main__":
    unittest.main()
