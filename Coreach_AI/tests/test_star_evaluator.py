"""Kiểm thử chấm điểm câu trả lời phỏng vấn theo STAR và tổng hợp báo cáo."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils.star_evaluator import (
    StarDraft,
    StarItem,
    StarParts,
    build_star_chart_data,
    build_star_rows,
    evaluate_star,
    export_report_json,
    export_report_markdown,
    extract_skill_gaps,
    get_score_band,
    process_star_draft,
    summarize_all_interviews,
    summarize_interview_star,
)


def make_draft(s_ev, s_sc, t_ev, t_sc, a_ev, a_sc, r_ev, r_sc, off_topic=False, sample=""):
    return StarDraft(
        evaluation=StarParts(
            situation=StarItem(evidence=s_ev, critique="S", score=s_sc),
            task=StarItem(evidence=t_ev, critique="T", score=t_sc),
            action=StarItem(evidence=a_ev, critique="A", score=a_sc),
            result=StarItem(evidence=r_ev, critique="R", score=r_sc),
        ),
        is_off_topic=off_topic,
        feedback="- Bổ sung số liệu cụ thể\n- Nêu rõ vai trò cá nhân",
        sample_answer=sample,
    )


class StarEvaluatorTests(unittest.TestCase):
    def test_valid_quotes_and_score_clamping(self):
        answer = "Dự án web bị chậm 5s. Em cần giảm còn dưới 1s. Em trực tiếp thêm index SQL. Tốc độ giảm còn 200ms."
        draft = make_draft(
            "Dự án web bị chậm 5s", 18,
            "Em cần giảm còn dưới 1s", 18,
            "Em trực tiếp thêm index SQL", 40,
            "Tốc độ giảm còn 200ms", 23,
        )
        fake_client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(
                parse=lambda **kw: SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=draft))])
            ))
        )
        result = evaluate_star("Kể lần tối ưu SQL?", answer, "SQL", client=fake_client)
        self.assertEqual(result["evaluation"]["action"]["score"], 35.0)
        self.assertEqual(result["total_score"], 94.0)
        self.assertEqual(result["missing_components"], [])

    def test_missing_or_ungrounded_quote_caps_component_score(self):
        answer = "Dự án web chậm. Em tối ưu bằng Redis cache."
        draft = make_draft(
            "Dự án web chậm", 14,
            "Câu bịa không có trong bài", 16,
            "Em tối ưu bằng Redis cache", 25,
            "", 12,
        )
        result = process_star_draft(draft, answer)
        self.assertEqual(result["evaluation"]["task"]["score"], 5.0)
        self.assertEqual(result["evaluation"]["result"]["score"], 5.0)
        self.assertEqual(result["missing_components"], ["Task", "Result"])

    def test_off_topic_limits_total_score_to_twenty(self):
        answer = "Em từng tổ chức giải bóng đá cho khoa và gọi được tài trợ."
        draft = make_draft(
            "tổ chức giải bóng đá cho khoa", 12,
            "", 4,
            "gọi được tài trợ", 15,
            "", 5,
            off_topic=True,
        )
        result = process_star_draft(draft, answer)
        self.assertTrue(result["is_off_topic"])
        self.assertLessEqual(result["total_score"], 20.0)

    def test_skill_gaps_and_report_summary(self):
        match_result = {"criteria": [
            {"requirement": "Python", "status": "matched"},
            {"requirement": "Docker", "status": "partial"},
            {"requirement": "SQL", "status": "missing"},
        ]}
        self.assertEqual(extract_skill_gaps(match_result), ["SQL", "Docker"])

        star = process_star_draft(
            make_draft("Bối cảnh A", 15, "Nhiệm vụ B", 15, "Em làm C", 25, "", 4),
            "Bối cảnh A. Nhiệm vụ B. Em làm C.",
        )
        rows = build_star_rows(star)
        self.assertEqual(rows[3]["Điểm"], "4/25")

        summary = summarize_interview_star([{"question": "Q", "answer": "A", "feedback": "F", "star": star}])
        self.assertEqual(summary["evaluated_turns"], 1)
        self.assertEqual(summary["star_score"], 59.0)
        self.assertTrue(any("Result" in item for item in summary["suggestions"]))

    def test_sample_answer_markdown_export_and_multi_session_stats(self):
        star = process_star_draft(
            make_draft("Bối cảnh A", 16, "Nhiệm vụ B", 16, "Em làm C", 30, "Giảm 50%", 22, sample="Mẫu STAR chuẩn."),
            "Bối cảnh A. Nhiệm vụ B. Em làm C. Giảm 50%.",
        )
        self.assertEqual(star["sample_answer"], "Mẫu STAR chuẩn.")

        history = [{"question": "Q1", "answer": "A1", "feedback": "Tốt", "star": star}]
        summary = summarize_interview_star(history)
        md = export_report_markdown(history, summary, "Python Developer")
        self.assertIn("# Báo cáo phỏng vấn - Python Developer", md)
        self.assertIn("84/100", md)

        past = [{"job_position": "Data Analyst", "turns": history}]
        count, avg_score, rows = summarize_all_interviews(past, history, "Python Developer")
        self.assertEqual(count, 2)
        self.assertIsNotNone(avg_score)
        self.assertEqual(len(rows), 2)

    def test_interview_auto_ends_at_max_questions_and_archives_session(self):
        import importlib
        from unittest.mock import patch

        class State(dict):
            __getattr__ = dict.__getitem__
            __setattr__ = dict.__setitem__

        fake_st = SimpleNamespace(session_state=State())
        fake_mods = {
            "streamlit": fake_st,
            "speech_recognition": SimpleNamespace(Recognizer=lambda: None, AudioFile=object, UnknownValueError=Exception, RequestError=Exception),
            "openai": SimpleNamespace(OpenAI=lambda: None),
            "gtts": SimpleNamespace(gTTS=lambda **kw: None),
        }
        with patch.dict(sys.modules, fake_mods):
            interview = importlib.import_module("utils.interview")
            with patch.object(interview, "st", fake_st), \
                    patch.object(interview, "generate_first_question", return_value="Câu hỏi thử?"), \
                    patch.object(interview, "generate_ai_response", return_value="PHAN_HOI:\nỔn\nCAU_HOI_TIEP_THEO:\nTiếp?"), \
                    patch.object(interview, "evaluate_interview_turn", return_value={
                        "question_type": "technical",
                        "rubric": {"technical_accuracy": 3, "clarity": 3, "example_quality": 3, "star_method": None},
                        "feedback": "Ổn",
                        "evidence_quote": "Câu trả lời thử",
                        "next_question": "Tiếp?",
                        "source": "rules",
                    }), \
                    patch.object(interview, "grade_turn_star", return_value=None):
                interview.start_interview("Backend", "Beginner")
                for _ in range(interview.MAX_QUESTIONS):
                    fake_st.session_state.user_answer = "Câu trả lời thử"
                    interview.next_question("Backend", "Beginner")
                self.assertTrue(fake_st.session_state.interview_ended)
                self.assertEqual(fake_st.session_state.current_question, "")
                interview.start_interview("Data Analyst", "Intermediate")
                self.assertEqual(len(fake_st.session_state.past_interviews), 1)

    def test_score_band_chart_data_and_detailed_exports(self):
        self.assertEqual(get_score_band(90), "Xuất sắc")
        self.assertEqual(get_score_band(75), "Khá tốt")
        self.assertEqual(get_score_band(55), "Trung bình")
        self.assertEqual(get_score_band(30), "Cần cải thiện")

        chart = build_star_chart_data({"situation": 16, "task": 10, "action": 35, "result": 12.5})
        self.assertEqual(chart, {"Situation": 80.0, "Task": 50.0, "Action": 100.0, "Result": 50.0})

        star = process_star_draft(
            make_draft("Bối cảnh A", 16, "Nhiệm vụ B", 16, "Em làm C", 30, "Giảm 50%", 22, sample="Mẫu STAR chuẩn."),
            "Bối cảnh A. Nhiệm vụ B. Em làm C. Giảm 50%.",
        )
        history = [{"question": "Q1", "answer": "A1", "feedback": "Tốt", "skill_gap": "SQL", "star": star}]
        summary = summarize_interview_star(history)

        md = export_report_markdown(history, summary, "Backend Developer")
        self.assertIn("| Thành phần | Điểm | Bằng chứng | Nhận xét |", md)
        self.assertIn("Kỹ năng trọng tâm", md)
        self.assertIn("Mẫu STAR chuẩn.", md)

        raw_json = export_report_json(history, summary, "Backend Developer")
        parsed = json.loads(raw_json)
        self.assertEqual(parsed["job_position"], "Backend Developer")
        self.assertEqual(parsed["score_band"], "Xuất sắc")
        self.assertEqual(len(parsed["turns"]), 1)

    def test_interview_handles_api_and_tts_errors_gracefully(self):
        import importlib
        from unittest.mock import patch

        class State(dict):
            __getattr__ = dict.__getitem__
            __setattr__ = dict.__setitem__

        fake_st = SimpleNamespace(session_state=State(
            user_answer="Câu trả lời đang viết dở",
            current_question="Câu hỏi 1?",
            interview_history=[],
            warning_message="",
            interview_ended=False,
        ))
        fake_mods = {
            "streamlit": fake_st,
            "speech_recognition": SimpleNamespace(Recognizer=lambda: None, AudioFile=object, UnknownValueError=Exception, RequestError=Exception),
            "openai": SimpleNamespace(OpenAI=lambda **kw: None),
        }
        with patch.dict(sys.modules, fake_mods):
            interview = importlib.import_module("utils.interview")
            with patch.object(interview, "st", fake_st), \
                    patch.object(interview, "get_openai_client", side_effect=RuntimeError("TTS down")):
                self.assertIsNone(interview.generate_speech("Xin chào"))
                self.assertIsNone(interview.generate_speech("   "))

            with patch.object(interview, "st", fake_st), \
                    patch.object(interview, "generate_first_question", side_effect=RuntimeError("API down")), \
                    patch.object(interview, "evaluate_interview_turn", side_effect=RuntimeError("API down")):
                self.assertFalse(interview.start_interview("Backend", "Beginner"))
                self.assertIn("Không thể kết nối AI", fake_st.session_state.warning_message)

                self.assertFalse(interview.next_question("Backend", "Beginner"))
                self.assertEqual(fake_st.session_state.user_answer, "Câu trả lời đang viết dở")
                self.assertEqual(len(fake_st.session_state.interview_history), 0)


if __name__ == "__main__":
    unittest.main()
