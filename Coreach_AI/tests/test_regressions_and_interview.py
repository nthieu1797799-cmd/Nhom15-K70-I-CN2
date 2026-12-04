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

    def test_interview_rule_fallback_provides_five_distinct_questions(self):
        from utils.interview import MAX_QUESTIONS

        seen_questions = [generate_first_question("Backend Developer", "Trung bình", client=False)]
        history = []
        for idx in range(MAX_QUESTIONS - 1):
            ev = evaluate_interview_turn(
                job_position="Backend Developer",
                difficulty="Trung bình",
                current_question=seen_questions[-1],
                user_answer=f"Trong dự án thực tế tôi đã triển khai giải pháp cho bài toán số {idx + 1}.",
                interview_history=history,
                client=False,
            )
            history.append({"question": seen_questions[-1], "answer": "ok"})
            seen_questions.append(ev["next_question"])
        self.assertEqual(len(seen_questions), MAX_QUESTIONS)
        self.assertEqual(len(set(seen_questions)), MAX_QUESTIONS)

    def test_multidomain_cv_line_filtering_no_self_match_and_awards_excluded(self):
        cv = (
            "CẨM TÚ\n"
            "GIA SƯ ONLINE\n"
            "LIÊN HỆ\n"
            "0356594360\n"
            "HỌC VẤN\n"
            "NOW\n"
            "HỌC VIỆN TÀI CHÍNH\n"
            "• Điểm xét tuyển 26,7 khối A01\n"
            "KĨ NĂNG\n"
            "• Thân thiện, hòa đồng\n"
            "• Nắm bắt tâm lý học sinh\n"
            "THÀNH TÍCH NỔI BẬT\n"
            "HỌC TẬP\n"
            "• Giải Ba môn Vật lý tỉnh Hưng Yên năm học 2025\n"
            "GIẢI THƯỞNG KHÁC\n"
            "• Thanh niên tiên tiến cấp tỉnh giai đoạn 2020-2025\n"
            "• Đại biểu Đại hội Liên hiệp Thanh niên nhiệm kì 2020-2025\n"
            "KINH NGHIỆM LÀM VIỆC\n"
            "• Đã có kinh nghiệm dạy gia sư online 4 tháng môn Toán và Vật lý.\n"
            "• Dạy 2 em đạt trên 9đ 2 môn Toán và Vật lý.\n"
            "• Có kinh nghiệm làm trợ giảng tại trung tâm\n"
        )
        profile = parse_cv_structured(cv)
        # Không cộng nhầm mốc 2020-2025 của giải thưởng vào kinh nghiệm đi làm; giữ đúng 4 tháng gia sư.
        self.assertEqual(profile.total_work_months, 4)
        # Bỏ thông tin liên hệ và chữ NOW đứng trơ khỏi bằng chứng chấm điểm.
        self.assertFalse(any(ev.section == "contact" or "0356594360" in ev.quote for ev in profile.evidences))
        self.assertFalse(any(ev.quote.strip() == "NOW" for ev in profile.evidences))
        # Nhận đúng KĨ NĂNG và THÀNH TÍCH NỔI BẬT tách khỏi HỌC VẤN.
        sections = {ev.section for ev in profile.evidences}
        self.assertIn("skills", sections)
        self.assertIn("awards", sections)
        self.assertTrue(any(e["degree_level"] == "bachelor" and e["in_progress"] for e in profile.education))

        jd = (
            "Yêu cầu:\n"
            "- Tối thiểu 3 tháng kinh nghiệm dạy gia sư môn Toán hoặc Vật lý\n"
            "- Đang là sinh viên đại học hoặc đã tốt nghiệp đại học\n"
            "- Có kỹ năng giao tiếp tốt, nắm bắt tâm lý học sinh\n"
            "- Ưu tiên có kinh nghiệm trợ giảng\n"
            "- Có chứng chỉ lái xe ô tô bằng B2\n"
        )
        report = evaluate_cv_jd(cv, jd)
        by_req = {c["requirement"]: c for c in report["criteria"]}
        self.assertEqual(by_req["Tối thiểu 3 tháng kinh nghiệm dạy gia sư môn Toán hoặc Vật lý"]["status"], "matched")
        self.assertEqual(by_req["Đang là sinh viên đại học hoặc đã tốt nghiệp đại học"]["status"], "matched")
        self.assertEqual(by_req["Có kỹ năng giao tiếp tốt, nắm bắt tâm lý học sinh"]["status"], "partial")
        self.assertIn("Nắm bắt tâm lý học sinh", by_req["Có kỹ năng giao tiếp tốt, nắm bắt tâm lý học sinh"]["evidence"])
        self.assertEqual(by_req["Ưu tiên có kinh nghiệm trợ giảng"]["status"], "matched")
        # Vá lỗi P0: yêu cầu tự do không có trong CV tuyệt đối không tự khớp với câu JD.
        self.assertEqual(by_req["Có chứng chỉ lái xe ô tô bằng B2"]["status"], "not_found")
        # Phân biệt sinh viên đang học với yêu cầu đã tốt nghiệp đại học.
        grad_report = evaluate_cv_jd(cv, "Yêu cầu:\n- Đã tốt nghiệp đại học")
        self.assertEqual(grad_report["criteria"][0]["status"], "partial")
        self.assertEqual(grad_report["criteria"][0]["reason_code"], "PARTIAL_EDUCATION_IN_PROGRESS")

    def test_two_column_pdf_extracts_left_column_before_right_column(self):
        import pymupdf
        from utils.parser import extract_pdf_page_text

        doc = pymupdf.open()
        page = doc.new_page(width=595, height=842)
        # Header toàn trang
        page.insert_text((220, 60), "CAM TU - GIA SU ONLINE", fontsize=14)
        # Cột trái (x ~ 40)
        page.insert_text((40, 140), "LIEN HE\n0356594360", fontsize=11)
        page.insert_text((40, 240), "HOC VAN\nHOC VIEN TAI CHINH", fontsize=11)
        page.insert_text((40, 340), "KI NANG\nNam bat tam ly hoc sinh", fontsize=11)
        # Cột phải (x ~ 320)
        page.insert_text((320, 140), "THANH TICH NOI BAT\nGiai Ba Vat ly 2025", fontsize=11)
        page.insert_text((320, 260), "KINH NGHIEM LAM VIEC\nDay gia su 4 thang mon Toan", fontsize=11)
        extracted = extract_pdf_page_text(page)
        doc.close()
        self.assertLess(extracted.index("Nam bat tam ly hoc sinh"), extracted.index("THANH TICH NOI BAT"))
        self.assertLess(extracted.index("HOC VIEN TAI CHINH"), extracted.index("KINH NGHIEM LAM VIEC"))

    def test_p0_certification_not_confused_with_bare_skill(self):
        # CV chỉ ghi kỹ năng AWS -> không đạt yêu cầu có chứng chỉ AWS.
        rep_skill_only = evaluate_cv_jd("KỸ NĂNG\nAWS\nPython", "Yêu cầu: Có chứng chỉ AWS")
        self.assertEqual(rep_skill_only["criteria"][0]["status"], "not_found")
        self.assertEqual(rep_skill_only["criteria"][0]["reason_code"], "NOT_FOUND_CERTIFICATION")
        self.assertEqual(rep_skill_only["scores"]["overall"], 0.0)

        # CV có chứng chỉ AWS thật -> đạt.
        rep_with_cert = evaluate_cv_jd(
            "CHỨNG CHỈ\nAWS Certified Solutions Architect Associate",
            "Yêu cầu: Có chứng chỉ AWS Solutions Architect Associate",
        )
        self.assertEqual(rep_with_cert["criteria"][0]["status"], "matched")
        self.assertEqual(rep_with_cert["criteria"][0]["reason_code"], "MATCHED_CERTIFICATION")

        # CV có chứng chỉ AWS nhưng khác cấp độ yêu cầu -> cần làm rõ (partial).
        rep_wrong_level = evaluate_cv_jd(
            "CHỨNG CHỈ\nAWS Certified Cloud Practitioner",
            "Yêu cầu: Có chứng chỉ AWS Solutions Architect Professional",
        )
        self.assertEqual(rep_wrong_level["criteria"][0]["status"], "partial")

    def test_p0_language_score_thresholds_ielts_and_toeic(self):
        r_low = evaluate_cv_jd("CHỨNG CHỈ\nIELTS 5.0", "Yêu cầu: IELTS 7.0 bắt buộc")
        self.assertEqual(r_low["criteria"][0]["status"], "not_met")
        self.assertEqual(r_low["criteria"][0]["reason_code"], "NOT_MET_SCORE_BELOW_THRESHOLD")

        r_toeic_low = evaluate_cv_jd("CHỨNG CHỈ\nTOEIC 550", "Yêu cầu: TOEIC tối thiểu 750")
        self.assertEqual(r_toeic_low["criteria"][0]["status"], "not_met")

        r_pass = evaluate_cv_jd("CHỨNG CHỈ\nIELTS 7.5", "Yêu cầu: IELTS 7.0")
        self.assertEqual(r_pass["criteria"][0]["status"], "matched")

        r_missing_num = evaluate_cv_jd("CHỨNG CHỈ\nCó chứng chỉ IELTS", "Yêu cầu: IELTS 7.0")
        self.assertEqual(r_missing_num["criteria"][0]["status"], "partial")
        self.assertEqual(r_missing_num["criteria"][0]["reason_code"], "PARTIAL_SCORE_MISSING")

    def test_p0_listed_skill_not_assumed_proficient(self):
        # Liệt kê tự khai -> partial cho yêu cầu "Thành thạo Python".
        r_listed = evaluate_cv_jd("KỸ NĂNG\nPython", "Yêu cầu: Thành thạo Python")
        self.assertEqual(r_listed["criteria"][0]["status"], "partial")
        self.assertEqual(r_listed["criteria"][0]["reason_code"], "PARTIAL_PROFICIENCY_UNVERIFIED")

        # Có bằng chứng công việc/dự án -> matched cho "Thành thạo Python".
        r_work = evaluate_cv_jd(
            "KINH NGHIỆM LÀM VIỆC\nBackend Developer 01/2023 - 12/2024\nPhát triển hệ thống Python",
            "Yêu cầu: Thành thạo Python",
        )
        self.assertEqual(r_work["criteria"][0]["status"], "matched")

    def test_p0_advisor_validator_rejects_claims_contradicting_negated_cv(self):
        cv = "KINH NGHIỆM LÀM VIỆC\nChưa dùng Python nhưng đã triển khai Docker."
        jd = "Python bắt buộc\nDocker bắt buộc"
        report = evaluate_cv_jd(cv, jd)
        neg_ev_id = next(
            eid for eid, ev in report["evidences"].items()
            if ev["document_type"] == "cv" and "Python" in ev["quote"]
        )
        bad_advice = {
            "summary": "Ứng viên thành thạo Python và đáp ứng tốt Docker.",
            "strengths": [{"message": "Thành thạo Python", "evidence_ids": [neg_ev_id]}],
            "gaps": [],
            "action_plan": [],
            "rewrite_examples": [],
            "limitations": [],
        }
        ok, errs = validate_advisor_response(bad_advice, report=report)
        self.assertFalse(ok)
        self.assertTrue(any("mâu thuẫn" in e.casefold() or "trái với bằng chứng" in e.casefold() for e in errs))

    def test_p0_rule_interview_never_scores_technical_by_length_or_repetition(self):
        spam_eval = evaluate_interview_turn(
            job_position="Backend Developer",
            difficulty="Trung bình",
            current_question="Giải thích index trong SQL?",
            user_answer=" ".join(["chưa biết"] * 15),
            interview_history=[],
            client=False,
        )
        self.assertIsNone(spam_eval["rubric"]["technical_accuracy"])
        self.assertEqual(spam_eval["rubric"]["clarity"], 0)
        self.assertEqual(spam_eval["rubric"]["example_quality"], 0)

    def test_p0_vietnamese_compound_word_does_not_false_match_single_syllable(self):
        # "tâm lý" không được khớp nhầm âm tiết "lý" với "Vật lý".
        rep = evaluate_cv_jd("KĨ NĂNG\nNắm bắt tâm lý học sinh", "Yêu cầu:\n- Giảng dạy kiến thức Vật lý")
        self.assertEqual(rep["criteria"][0]["status"], "not_found")

    def test_m2_dropped_lines_and_m4_star_pdf_and_batch_vectors(self):
        import pymupdf
        from utils.pdf_export import export_analysis_pdf

        cv = "LIÊN HỆ\n0356594360\nHỌC VẤN\nNOW\nHỌC VIỆN TÀI CHÍNH\nKỸ NĂNG\nPython"
        prof = parse_cv_structured(cv)
        dropped_texts = [d["line"] for d in prof.dropped_lines]
        self.assertIn("0356594360", dropped_texts)
        self.assertIn("NOW", dropped_texts)

        report = evaluate_cv_jd(cv, "Python bắt buộc\nDocker ưu tiên")
        report["star_review"] = {
            "input_hash": report["input_hash"],
            "grade": {
                "overall": 7.5,
                "analysis": {
                    "situation": {"score": 8, "evidence": "HỌC VIỆN TÀI CHÍNH", "suggestion": "Giữ rõ bối cảnh."},
                    "task": {"score": 7, "evidence": "Python", "suggestion": "Nêu rõ vai trò."},
                    "action": {"score": 8, "evidence": "Python", "suggestion": "Nêu công cụ dùng."},
                    "result": {"score": 7, "evidence": "", "suggestion": "Bổ sung kết quả đo được."},
                },
                "summary": "Trình bày rõ ràng, cần bổ sung kết quả.",
                "rewritten_example": "Sử dụng Python trong dự án [chưa cung cấp].",
            },
        }
        pdf_bytes = export_analysis_pdf(report)
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            pdf_text = "\n".join(p.get_text() for p in doc)
        self.assertIn("STAR", pdf_text)
        self.assertIn("7.5/10", pdf_text)


if __name__ == "__main__":
    unittest.main()
