"""Kiểm thử hồi quy cho các lỗi logic đã vá, PII/Advisor và phân hệ phỏng vấn P1."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils.extraction import parse_cv_structured, parse_jd_structured, redact_pii
from utils.feedback import build_advisor_payload, generate_structured_advice, validate_advisor_response
from utils.interview import (
    build_cv_jd_context,
    classify_question_type,
    evaluate_interview_turn,
    generate_first_question,
    summarize_interview_report,
)
from utils.matching import evaluate_cv_jd


class RegressionAndInterviewTests(unittest.TestCase):
    def test_preferred_with_minimum_phrase_stays_preferred(self):
        parsed = parse_jd_structured("Ưu tiên tối thiểu 1 năm Docker\nBắt buộc Python")
        by_raw = {r.raw_text: r for r in parsed["requirements"]}
        self.assertEqual(by_raw["Ưu tiên tối thiểu 1 năm Docker"].priority, "preferred")
        self.assertEqual(by_raw["Bắt buộc Python"].priority, "required")

    def test_cv_negation_clause_with_and_or_comma_does_not_taint_affirmed_skill(self):
        for cv in (
            "KINH NGHIỆM LÀM VIỆC\nĐã dùng Docker và chưa biết AWS",
            "KINH NGHIỆM LÀM VIỆC\nDùng Docker, không dùng AWS",
        ):
            with self.subTest(cv=cv):
                report = evaluate_cv_jd(cv, "Docker bắt buộc\nAWS bắt buộc")
                by_req = {c["requirement"]: c for c in report["criteria"]}
                self.assertEqual(by_req["Docker bắt buộc"]["status"], "matched")
                self.assertEqual(by_req["AWS bắt buộc"]["status"], "not_met")

    def test_related_skill_duration_returns_partial_not_missing(self):
        cv = "KINH NGHIỆM LÀM VIỆC\nBackend Developer 01/2022 - 12/2024\nPhát triển hệ thống bằng PostgreSQL"
        jd = "Tối thiểu 2 năm SQL bắt buộc"
        report = evaluate_cv_jd(cv, jd)
        self.assertEqual(report["criteria"][0]["status"], "partial")
        self.assertEqual(report["criteria"][0]["reason_code"], "PARTIAL_RELATED_SKILL_DURATION")

    def test_conflicting_education_thresholds_detected(self):
        jd = "Bắt buộc bằng đại học\nYêu cầu bằng cao đẳng"
        parsed = parse_jd_structured(jd)
        self.assertTrue(parsed["conflicts"])
        with self.assertRaises(ValueError) as ctx:
            evaluate_cv_jd("HỌC VẤN\nBằng đại học", jd)
        self.assertIn("CONFLICTING_REQUIREMENTS", str(ctx.exception))

    def test_pii_redaction_masks_url_and_cv_top_name_without_masking_job_titles(self):
        cv = "Nguyễn Văn An\nEmail: an@example.com\nSĐT: 0912345678\nhttps://github.com/nguyenvana\nKỸ NĂNG\nPython"
        masked_cv = redact_pii(cv, redact_top_name=True)
        self.assertNotIn("Nguyễn Văn An", masked_cv)
        self.assertNotIn("an@example.com", masked_cv)
        self.assertNotIn("0912345678", masked_cv)
        self.assertNotIn("github.com", masked_cv)

        jd_title = "Java Software Engineer\nYêu cầu Python và SQL"
        masked_jd = redact_pii(jd_title, redact_top_name=True)
        self.assertIn("Java Software Engineer", masked_jd)

    def test_advisor_rejects_unverified_skills_and_stale_hash(self):
        cv = "KINH NGHIỆM LÀM VIỆC\nPhát triển API bằng Python cho hệ thống đơn hàng"
        jd = "Python bắt buộc\nKubernetes bắt buộc"
        report = evaluate_cv_jd(cv, jd)
        ev_id = next(k for k, v in report["evidences"].items() if v["document_type"] == "cv")

        bad_candidate = {
            "summary": "Tóm tắt",
            "strengths": [],
            "gaps": [{"requirement_id": report["criteria"][1]["requirement_id"], "sample_ids": ["fake:999"], "message": "Thiếu"}],
            "action_plan": [],
            "rewrite_examples": [{
                "evidence_id": ev_id,
                "original": "Phát triển API bằng Python cho hệ thống đơn hàng",
                "suggestion": "Phát triển API bằng Python và triển khai Kubernetes",
                "question_for_user": "",
            }],
            "limitations": [],
        }
        ok, errs = validate_advisor_response(bad_candidate, report=report)
        self.assertFalse(ok)
        self.assertTrue(any("sample_id" in e for e in errs))
        self.assertTrue(any("Kubernetes" in e for e in errs))

        stale = generate_structured_advice(
            report=report,
            cv_text=cv,
            jd_text=jd,
            client=False,
            expected_input_hash="outdated_hash",
        )
        self.assertEqual(stale["advisor_status"], "stale")

        payload = build_advisor_payload(report=report, cv_text=cv, jd_text=jd)
        self.assertIn(ev_id, [e["evidence_id"] for e in payload["cv_evidences"]])

    def test_interview_rubric_star_separation_and_empty_report(self):
        self.assertFalse(summarize_interview_report([])["has_data"])
        self.assertEqual(classify_question_type("Giải thích GIL trong Python là gì?"), "technical")
        self.assertEqual(classify_question_type("Hãy kể về một tình huống xử lý mâu thuẫn trong nhóm"), "behavioral")

        first_q = generate_first_question("Backend Developer", "Trung bình", client=False)
        self.assertTrue(first_q)

        tech_eval = evaluate_interview_turn(
            job_position="Backend Developer",
            difficulty="Trung bình",
            current_question="Giải thích cách hoạt động của index trong SQL?",
            user_answer="Trong dự án thực tế tôi dùng B-tree index cho cột truy vấn nhiều để giảm thời gian tìm kiếm.",
            interview_history=[],
            client=False,
        )
        self.assertEqual(tech_eval["question_type"], "technical")
        self.assertIsNone(tech_eval["rubric"]["star_method"])

        beh_eval = evaluate_interview_turn(
            job_position="Backend Developer",
            difficulty="Trung bình",
            current_question="Hãy kể về một tình huống bạn xử lý lỗi gấp trước deadline?",
            user_answer="Trong tình huống hệ thống lỗi, nhiệm vụ của tôi là tìm nguyên nhân, tôi đã đọc log và sửa bug nên kết quả kịp tiến độ.",
            interview_history=[],
            client=False,
        )
        self.assertEqual(beh_eval["question_type"], "behavioral")
        self.assertIsNotNone(beh_eval["rubric"]["star_method"])

        summary = summarize_interview_report([
            {"turn_id": "t1", "question": "SQL?", "answer": "...", "rubric": tech_eval["rubric"], "feedback": "OK"},
        ])
        self.assertTrue(summary["has_data"])
        self.assertEqual(summary["turn_count"], 1)
        self.assertIsNone(summary["criteria_scores"]["star_method"])
        self.assertGreater(summary["overall_score"], 0)

        ctx = build_cv_jd_context({"job_position": "Backend", "jd_text": "an@example.com\nPython", "result": {"criteria": [{"requirement": "Docker", "status": "not_found"}]}})
        self.assertNotIn("an@example.com", ctx["jd_excerpt"])
        self.assertEqual(ctx["cv_gaps"], ["Docker"])


if __name__ == "__main__":
    unittest.main()
