from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils import database
from test_cv_parser import sample_docx

APP = str(Path(__file__).resolve().parents[1] / "app.py")
RESULT = {"overall_score": 75.0, "criteria": [
    {"requirement": "Python", "status": "matched", "evidence": "Python", "similarity": 1.0}
]}


class DatabaseTests(unittest.TestCase):
    def test_all_private_reads_bind_the_owner(self):
        db = MagicMock()
        db.fetchone.return_value = None
        @contextmanager
        def connection(**kwargs):
            yield db
        with patch.object(database, "cursor", connection):
            database.list_history(8)
            sql, params = db.execute.call_args.args
            self.assertIn("WHERE user_id = %s", sql)
            self.assertEqual(params[0], 8)
            self.assertIsNone(database.get_analysis(9, 123))
            sql, params = db.execute.call_args.args
            self.assertIn("WHERE user_id = %s AND id = %s", sql)
            self.assertEqual(params, (9, 123))
            database.history_summary(10)
            self.assertEqual(db.execute.call_args.args[1], (10,))

    def test_anonymous_reads_never_open_connection(self):
        with patch.object(database, "cursor") as connect:
            for user_id in (None, 0, -1, True, "1"):
                with self.assertRaises(ValueError):
                    database.get_analysis(user_id, 1)
            connect.assert_not_called()

    def test_commit_and_rollback_close_connections(self):
        db = MagicMock()
        connection = MagicMock()
        connection.cursor.return_value = db
        with patch.object(database, "database_config", return_value={}), \
                patch.object(database.mysql.connector, "connect", return_value=connection):
            with database.cursor(write=True):
                pass
            connection.commit.assert_called_once()
            connection.close.assert_called_once()
            connection.reset_mock()
            with patch.object(database.logger, "exception"), self.assertRaises(database.DatabaseError):
                with database.cursor(write=True):
                    raise database.mysql.connector.Error("test disconnect")
            connection.rollback.assert_called_once()
            connection.close.assert_called_once()

    def test_identity_uses_issuer_and_subject_not_name(self):
        db = MagicMock()
        db.fetchone.return_value = {"id": 7, "display_name": "An"}
        @contextmanager
        def connection(**kwargs):
            yield db
        with patch.object(database, "cursor", connection):
            database.get_or_create_user("issuer-a", "subject", "An")
            key_a = db.execute.call_args_list[0].args[1][0]
            db.reset_mock()
            database.get_or_create_user("issuer-b", "subject", "An")
            key_b = db.execute.call_args_list[0].args[1][0]
            self.assertNotEqual(key_a, key_b)


class HistoryAppTests(unittest.TestCase):
    def setUp(self):
        previous_model_module = sys.modules.get("sentence_transformers")
        sys.modules["sentence_transformers"] = SimpleNamespace(SentenceTransformer=lambda name: object())
        def restore_model_module():
            if previous_model_module is None:
                sys.modules.pop("sentence_transformers", None)
            else:
                sys.modules["sentence_transformers"] = previous_model_module
        self.addCleanup(restore_model_module)
        self.match = self.enterContext(patch("utils.matching.match_cv_jd", return_value=deepcopy(RESULT)))
        self.save = self.enterContext(patch("utils.history.save_analysis", return_value=42))
        self.enterContext(patch("utils.auth.get_or_create_user", return_value={"id": 7, "display_name": "An"}))
        self.enterContext(patch("utils.database.history_summary", return_value={"total": 0, "average_score": 0}))
        self.enterContext(patch("utils.database.list_history", return_value=[]))

    def app(self, signed_in=True):
        app = AppTest.from_file(APP, default_timeout=30)
        app.user = {"is_logged_in": signed_in, "iss": "issuer", "sub": "an", "name": "An"}
        app.run()
        self.assertFalse(app.exception)
        return app

    def analyze(self, app):
        app.switch_page("app_pages/cv_screening.py").run()
        app.file_uploader(key="cv_upload").upload("cv.docx", sample_docx()).run()
        app.text_area(key="cv_preview").set_value("KỸ NĂNG\nPython chỉnh sửa").run()
        app.text_area(key="jd_text").set_value("Python").run()
        app.text_input(key="job_position").set_value("Developer").run()
        app.button(key="analyze_cv").click().run()
        self.assertFalse(app.exception)

    def test_signed_in_analysis_saves_edited_snapshot_once(self):
        app = self.app()
        self.analyze(app)
        self.save.assert_called_once()
        owner, snapshot = self.save.call_args.args
        self.assertEqual(owner, 7)
        self.assertEqual(snapshot["cv_text"], "KỸ NĂNG\nPython chỉnh sửa")
        self.assertEqual(snapshot["jd_text"], "Python")
        self.assertEqual(snapshot["job_position"], "Developer")
        self.assertEqual(snapshot["cv_file_type"], "docx")
        app.run()
        app.switch_page("app_pages/cv_analysis.py").run()
        self.assertFalse(app.exception)
        self.save.assert_called_once()

    def test_failed_save_can_retry_without_rescoring_or_changing_request(self):
        self.save.side_effect = [database.DatabaseError("offline"), 42]
        app = self.app()
        self.analyze(app)
        request_id = self.save.call_args.args[1]["request_id"]
        self.assertTrue(app.warning)
        self.assertEqual(app.session_state["match_result"], RESULT)
        app.switch_page("app_pages/cv_analysis.py").run()
        app.button(key="retry_history_save").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(self.save.call_count, 2)
        self.assertEqual(self.save.call_args.args[1]["request_id"], request_id)
        self.match.assert_called_once()
        self.assertEqual(app.session_state["analysis_saved_id"], 42)

    def test_anonymous_analysis_does_not_write(self):
        app = self.app(signed_in=False)
        self.analyze(app)
        self.save.assert_not_called()
        app.switch_page("app_pages/analysis_history.py").run()
        self.assertFalse(app.exception)
        self.assertTrue(app.info)

    def test_switching_account_clears_private_state(self):
        app = self.app()
        self.analyze(app)
        app.user = {"is_logged_in": True, "iss": "issuer", "sub": "other", "name": "Other"}
        with patch("utils.auth.get_or_create_user", return_value={"id": 8, "display_name": "Other"}):
            app.run()
        self.assertFalse(app.exception)
        self.assertIsNone(app.session_state.get("match_result"))
        self.assertIsNone(app.session_state.get("analysis_snapshot"))

    def test_history_detail_is_loaded_for_current_owner_without_running_ai(self):
        app = self.app()
        row = {"id": 42, "cv_filename": "cv.docx", "job_position": "Developer", "company": "Demo",
               "overall_score": 75, "created_at": datetime(2026, 1, 1, 0, 0)}
        record = dict(row, cv_text="CV gốc", jd_text="JD gốc", criteria=RESULT["criteria"])
        with patch("utils.database.history_summary", return_value={"total": 1}), \
                patch("utils.database.list_history", side_effect=lambda *a, **k: [dict(row)]), \
                patch("utils.database.get_analysis", return_value=record) as fetch:
            app.switch_page("app_pages/analysis_history.py").run()
            app.selectbox(key="history_detail").select(42).run()
            self.assertFalse(app.exception)
            fetch.assert_called_with(7, 42)
            self.assertTrue(any(item.value == "CV gốc" for item in app.text))
            self.assertIn("07:00", str(app.dataframe[0].value))
        self.match.assert_not_called()

    def test_screening_uses_user_inputs_without_loading_samples(self):
        with patch("utils.database.search_samples") as search:
            app = self.app()
            app.switch_page("app_pages/cv_screening.py").run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.file_uploader), 1)
            self.assertFalse(app.radio)
            self.assertFalse(app.checkbox)
            search.assert_not_called()

    def test_feedback_table_appears_below_scoring_table(self):
        app = self.app()
        self.analyze(app)
        app.switch_page("app_pages/cv_analysis.py").run()
        self.assertFalse(app.exception)
        self.assertTrue(app.table)
        feedback = app.dataframe[0].value
        self.assertEqual(feedback.iloc[0]["Nhóm nhận xét"], "Điểm mạnh")
        self.assertEqual(feedback.iloc[0]["Yêu cầu JD"], "Python")
        headings = [heading.value for heading in app.subheader]
        self.assertLess(headings.index("Job Requirements"), headings.index("Góp ý cải thiện CV"))


if __name__ == "__main__":
    unittest.main()
