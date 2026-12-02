"""Kiểm thử chấm điểm câu trả lời phỏng vấn theo STAR và tổng hợp báo cáo."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils.star_evaluator import (
    StarDraft,
    StarItem,
    StarParts,
    build_star_rows,
    evaluate_star,
    extract_skill_gaps,
    process_star_draft,
    summarize_interview_star,
)


def make_draft(s_ev, s_sc, t_ev, t_sc, a_ev, a_sc, r_ev, r_sc, off_topic=False):
    return StarDraft(
        evaluation=StarParts(
            situation=StarItem(evidence=s_ev, critique="S", score=s_sc),
            task=StarItem(evidence=t_ev, critique="T", score=t_sc),
            action=StarItem(evidence=a_ev, critique="A", score=a_sc),
            result=StarItem(evidence=r_ev, critique="R", score=r_sc),
        ),
        is_off_topic=off_topic,
        feedback="- Bổ sung số liệu cụ thể\n- Nêu rõ vai trò cá nhân",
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


if __name__ == "__main__":
    unittest.main()
