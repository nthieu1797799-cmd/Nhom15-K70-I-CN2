"""Kiểm thử lọc thông minh CV/JD (gpt-6-luna + kiểm chứng trích dẫn + fallback offline + đọc ảnh JD)."""

import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils.content_filter import (
    FILTER_MODEL,
    apply_smart_filter,
    filter_cv_and_jd_with_llm,
    prepare_safe_cv_for_llm,
)
from utils.cv_reader import read_jd
from utils.extraction import parse_cv_structured, parse_jd_structured
from utils.matching import match_cv_jd

APP = str(Path(__file__).resolve().parents[1] / "app.py")

SAMPLE_TUTOR_CV = (
    "CẨM TÚ\n"
    "GIA SƯ ONLINE\n"
    "LIÊN HỆ\n"
    "0356594360\n"
    "HỌC VẤN\n"
    "NOW\n"
    "HỌC VIỆN TÀI CHÍNH\n"
    "• Điểm xét tuyển 26,7 khối A01\n"
    "• LỚP PHÓ HỌC TẬP LỚP NIÊN CHẾ\n"
    "KĨ NĂNG\n"
    "• Thân thiện, hòa đồng\n"
    "• Trách nhiệm\n"
    "• Đúng giờ\n"
    "• Linh hoạt trong mọi hoàn cảnh\n"
    "• Nắm bắt tâm lý học sinh\n"
    "THÀNH TÍCH NỔI BẬT\n"
    "HỌC TẬP\n"
    "• Giải Ba môn Vật lý tỉnh Hưng Yên năm học 2025\n"
    "• Giải Nhì môn Lịch sử tỉnh Hưng Yên năm học 2022\n"
    "GIẢI THƯỞNG KHÁC\n"
    "• Học sinh 3 tốt cấp tỉnh Hưng Yên 2025\n"
    "• Thanh niên tiên tiến làm theo lời Bác cấp tỉnh Hưng Yên giai đoạn 2020-2025\n"
    "• Đại biểu tham gia Đại hội Liên hiệp Thanh niên cấp huyện nhiệm kì 2020-2025\n"
    "KINH NGHIỆM LÀM VIỆC\n"
    "• Đã có kinh nghiệm dạy gia sư online 4 tháng môn Toán và Vật lý.\n"
    "• Dạy 2 em đạt trên 9đ 2 môn Toán và Vật lý trong kì thi giữa kì tại trường THPT Phan Đình Phùng và THCS Chu Văn An\n"
    "• Có kinh nghiệm làm trợ giảng tại trung tâm\n"
)

SAMPLE_POSTER_JD = (
    "Tuyển Sinh Gia Sư Online 1 KÈM 1\n"
    "Học mọi lúc - Tiến bộ mỗi ngày!\n"
    "Toán | Lý | Hóa | Anh\n"
    "Dành cho học sinh 1 - 12\n"
    "Mỗi buổi học từ 50 - 60 phút\n"
    "Lịch học linh động – Chủ động theo bạn!\n"
    "Học từ Thứ 2 đến Chủ nhật, trong khung giờ 8:00 – 22:30.\n"
    "Học viên tự chọn lịch và số buổi học mỗi tuần theo nhu cầu.\n"
    "Được đổi hoặc hủy lịch miễn phí khi báo trước ít nhất 1 tiếng.\n"
    "Có bộ phận riêng hỗ trợ đặt, đổi và hủy lịch học.\n"
    "Khóa học có thời hạn sử dụng 9 tháng kể từ ngày hoàn tất thanh toán.\n"
    "Học linh hoạt – Hiệu quả – Không lo bỏ lỡ bài!\n"
    "Đăng ký ngay hôm nay!\n"
)


class ContentFilterTests(unittest.TestCase):
    def test_read_jd_supports_poster_images_with_jd_ocr_role(self):
        fake_jpeg = b"\xff\xd8\xff\xe0" + b"fake-poster-bytes"
        with patch("utils.pdf_reader._transcribe", return_value="Tuyển Sinh Gia Sư Online\nToán Lý Hóa Anh") as transcribe:
            doc = read_jd("poster.jpg", fake_jpeg)
        self.assertEqual(doc["file_type"], "jpg")
        self.assertTrue(doc["ocr_used"])
        self.assertIn("Toán Lý Hóa Anh", doc["text"])
        self.assertEqual(transcribe.call_args.kwargs.get("doc_role"), "jd")

    def test_prepare_safe_cv_masks_allcaps_name_and_phone_before_llm(self):
        safe_cv, pii = prepare_safe_cv_for_llm(SAMPLE_TUTOR_CV)
        self.assertNotIn("CẨM TÚ", safe_cv)
        self.assertNotIn("0356594360", safe_cv)
        self.assertIn("[CANDIDATE_NAME]", safe_cv)
        self.assertIn("[PHONE]", safe_cv)
        self.assertGreaterEqual(len(pii), 2)

    def test_offline_rules_filter_marketing_poster_noise_and_movement_awards(self):
        jd_parsed = parse_jd_structured(SAMPLE_POSTER_JD)
        excluded_texts = " ".join(ex.raw_text for ex in jd_parsed["excluded_items"])
        self.assertIn("Đăng ký ngay hôm nay", excluded_texts)
        self.assertIn("hoàn tất thanh toán", excluded_texts)
        self.assertIn("đổi hoặc hủy lịch miễn phí", excluded_texts)

        cv_profile = parse_cv_structured(SAMPLE_TUTOR_CV)
        dropped_texts = " ".join(d["line"] for d in cv_profile.dropped_lines)
        self.assertIn("0356594360", dropped_texts)
        self.assertIn("Học sinh 3 tốt", dropped_texts)
        self.assertIn("Thanh niên tiên tiến", dropped_texts)
        # Bằng chứng học thuật chuyên môn vẫn được giữ và không cộng trùng số tháng kỹ năng trong cùng 1 mốc việc.
        kept_quotes = " ".join(ev.quote for ev in cv_profile.evidences)
        self.assertIn("Giải Ba môn Vật lý", kept_quotes)
        self.assertEqual(cv_profile.total_work_months, 4)
        work_skill_durations = {
            (f.skill_id, f.duration_months)
            for f in cv_profile.skills
            if f.context == "work" and f.polarity == "affirmed"
        }
        self.assertEqual(work_skill_durations, {("Toán học", 4), ("Vật lý", 4)})

    def test_llm_smart_filter_uses_gpt6_luna_rejects_hallucinations_and_matches_tutor_cv(self):
        fake_response_payload = {
            "jd_doc_type": "promotional_poster",
            "jd_warning": "Ảnh JD là poster tuyển sinh, đã lọc bỏ chính sách học viên và giữ lại tiêu chí gia sư.",
            "inferred_role": "Gia sư Online 1 kèm 1",
            "jd_kept_criteria": [
                {
                    "requirement_text": "Giảng dạy Gia sư Online 1 kèm 1",
                    "category": "experience",
                    "priority": "required",
                    "logic": "single",
                    "options": [],
                    "source_quote": "Tuyển Sinh Gia Sư Online 1 KÈM 1",
                    "reason": "Xác định vai trò và hình thức dạy trực tuyến 1 kèm 1.",
                },
                {
                    "requirement_text": "Giảng dạy môn Toán, Vật lý, Hóa học hoặc Tiếng Anh",
                    "category": "skills",
                    "priority": "required",
                    "logic": "or",
                    "options": ["Môn Toán", "Vật lý", "Hóa học", "Tiếng Anh"],
                    "source_quote": "Toán | Lý | Hóa | Anh",
                    "reason": "Môn học giảng dạy (ứng viên cần đáp ứng ít nhất một môn).",
                },
                {
                    # Câu bịa hoàn toàn không tồn tại trong JD -> validator phải loại bỏ.
                    "requirement_text": "Bắt buộc có chứng chỉ IELTS 8.0",
                    "category": "education",
                    "priority": "required",
                    "logic": "single",
                    "options": [],
                    "source_quote": "Yêu cầu IELTS 8.0 toàn diện",
                    "reason": "Bịa đặt để test validator.",
                },
            ],
            "jd_filtered_out": [
                {
                    "source_quote": "Đăng ký ngay hôm nay!",
                    "reason_code": "cta",
                    "reason": "Nút kêu gọi hành động marketing.",
                },
                {
                    "source_quote": "Khóa học có thời hạn sử dụng 9 tháng kể từ ngày hoàn tất thanh toán.",
                    "reason_code": "customer_policy",
                    "reason": "Chính sách thời hạn gói học của học viên.",
                },
            ],
            "cv_kept_items": [
                {
                    "section": "experience",
                    "importance": "core",
                    "source_quote": "• Đã có kinh nghiệm dạy gia sư online 4 tháng môn Toán và Vật lý.",
                    "normalized_note": "Tăng 90% hiệu suất giảng dạy trong 5 năm",  # KPI bịa -> phải bị xóa note.
                    "reason": "Kinh nghiệm gia sư online trực tiếp đúng môn.",
                },
                {
                    "section": "education",
                    "importance": "core",
                    "source_quote": "• Điểm xét tuyển 26,7 khối A01",
                    "normalized_note": "Khối A01 gồm Toán, Vật lý, Tiếng Anh",
                    "reason": "Nền tảng học thuật tốt cho các môn tự nhiên và Tiếng Anh.",
                },
            ],
            "cv_filtered_out": [
                {
                    "source_quote": "• Giải Nhì môn Lịch sử tỉnh Hưng Yên năm học 2022",
                    "reason_code": "off_domain_award",
                    "reason": "Môn Lịch sử không thuộc nhóm môn Toán/Lý/Hóa/Anh của JD.",
                },
                {
                    "source_quote": "• Thân thiện, hòa đồng",
                    "reason_code": "generic_soft_skill",
                    "reason": "Kỹ năng mềm chung chung khó đo lường.",
                },
            ],
        }

        fake_client = MagicMock()
        fake_client.responses.create.return_value = SimpleNamespace(
            output_text=json.dumps(fake_response_payload, ensure_ascii=False)
        )

        res = filter_cv_and_jd_with_llm(SAMPLE_TUTOR_CV, SAMPLE_POSTER_JD, client=fake_client, model=FILTER_MODEL)
        self.assertEqual(res["source"], "llm")
        self.assertEqual(res["model"], "gpt-6-luna")
        self.assertEqual(res["jd_doc_type"], "promotional_poster")
        self.assertEqual(fake_client.responses.create.call_args.kwargs["model"], "gpt-6-luna")

        # Kiểm tra PII đã bị che trong payload gửi lên OpenAI.
        sent_user_payload = fake_client.responses.create.call_args.kwargs["input"][1]["content"]
        self.assertNotIn("0356594360", sent_user_payload)
        self.assertNotIn("CẨM TÚ", sent_user_payload)

        # Kiểm tra câu bịa IELTS 8.0 đã bị validator chặn.
        self.assertEqual(len(res["jd_kept_criteria"]), 2)
        self.assertFalse(any("IELTS" in c["requirement_text"] for c in res["jd_kept_criteria"]))

        # Kiểm tra normalized_note bịa 90% bị xóa, còn ghi chú hợp lệ khối A01 được giữ.
        notes = {item["source_quote"]: item["normalized_note"] for item in res["cv_kept_items"]}
        self.assertEqual(notes["• Đã có kinh nghiệm dạy gia sư online 4 tháng môn Toán và Vật lý."], "")
        self.assertIn("Toán, Vật lý, Tiếng Anh", notes["• Điểm xét tuyển 26,7 khối A01"])

        # Áp dụng vào CVProfile + jd_structured rồi chạy match_cv_jd thực tế.
        base_cv = parse_cv_structured(SAMPLE_TUTOR_CV)
        base_jd = parse_jd_structured(SAMPLE_POSTER_JD)
        filtered_cv, filtered_jd = apply_smart_filter(
            SAMPLE_TUTOR_CV,
            SAMPLE_POSTER_JD,
            cv_profile=base_cv,
            jd_structured=base_jd,
            filter_result=res,
        )
        self.assertFalse(any("Lịch sử" in ev.quote for ev in filtered_cv.evidences))
        self.assertFalse(any("Thân thiện, hòa đồng" in ev.quote for ev in filtered_cv.evidences))
        self.assertEqual(filtered_cv.total_work_months, 4)

        report = match_cv_jd(
            SAMPLE_TUTOR_CV,
            SAMPLE_POSTER_JD,
            cv_profile=filtered_cv,
            jd_requirements=filtered_jd["requirements"],
            jd_evidences=filtered_jd["evidences"],
        )
        by_req = {c["requirement"]: c for c in report["criteria"]}
        self.assertEqual(by_req["Giảng dạy Gia sư Online 1 kèm 1"]["status"], "matched")
        self.assertEqual(by_req["Giảng dạy môn Toán, Vật lý, Hóa học hoặc Tiếng Anh"]["status"], "matched")
        self.assertEqual(report["scores"]["overall"], 100.0)

    def test_llm_smart_filter_falls_back_gracefully_on_api_error(self):
        fake_client = MagicMock()
        fake_client.responses.create.side_effect = RuntimeError("timeout")
        res = filter_cv_and_jd_with_llm(SAMPLE_TUTOR_CV, SAMPLE_POSTER_JD, client=fake_client)
        self.assertEqual(res["source"], "rules")
        self.assertIn("quy tắc", (res["error"] or "").casefold())
        self.assertTrue(res["jd_filtered_out"])

    def test_trained_ml_models_eliminate_name_and_poster_false_positives(self):
        from utils.relevance_model import (
            evaluate_semantic_pair_calibrated,
            load_relevance_models,
            predict_cv_line_is_noise,
            predict_jd_line_is_noise,
        )

        self.assertIsNotNone(load_relevance_models())
        # Các dòng nhiễu từ ảnh poster / Excel phải bị bộ lọc ML đánh nhiễu.
        for noise_jd in (
            "Giảm ngay 30% học phí cho 50 học viên đầu tiên",
            "Cam kết hoàn tiền 100% nếu học viên không hài lòng",
            "Học mọi lúc - Tiến bộ mỗi ngày!",
            "Đăng ký ngay hôm nay!",
        ):
            is_noise, prob = predict_jd_line_is_noise(noise_jd)
            self.assertTrue(is_noise, f"Expected noise for JD line: {noise_jd} (prob={prob})")

        # Tên cá nhân và giải phong trào trong CV phải bị loại ngay từ parse_cv_structured.
        cv_profile = parse_cv_structured(SAMPLE_TUTOR_CV)
        self.assertFalse(any("CẨM TÚ" in ev.quote for ev in cv_profile.evidences))
        self.assertTrue(any("CẨM TÚ" in d["line"] for d in cv_profile.dropped_lines))
        is_cv_noise, _ = predict_cv_line_is_noise("Thanh niên tiên tiến làm theo lời Bác cấp tỉnh Hưng Yên")
        self.assertTrue(is_cv_noise)

        # Bộ hiệu chỉnh ngữ nghĩa phải chặn tuyệt đối các ca cosine ảo như 'Lý' <-> 'CẨM TÚ' (0.91).
        for bad_q, bad_ev, sim in (
            ("Lý", "CẨM TÚ", 0.91),
            ("Hóa", "CẨM TÚ", 0.87),
            ("Anh", "CẨM TÚ", 0.83),
            ("1 - 12", "Điểm xét tuyển 26,7 khối A01", 0.70),
            ("Hiệu quả", "CẨM TÚ", 0.63),
        ):
            accepted, _ = evaluate_semantic_pair_calibrated(bad_q, bad_ev, "other", sim)
            self.assertFalse(accepted, f"Expected reject for ({bad_q}, {bad_ev}, sim={sim})")

        # Cầu nối miền xác thực (cả '1 - 12' lẫn 'lớp 1 đến lớp 12' <-> THCS/THPT) phải được chấp nhận.
        for grade_q in ("Dành cho học sinh 1 - 12", "Có thể dạy học sinh lớp 1 đến lớp 12"):
            ok_bridge, _ = evaluate_semantic_pair_calibrated(
                grade_q,
                "Dạy 2 em đạt trên 9đ 2 môn Toán và Vật lý tại trường THPT Phan Đình Phùng và THCS Chu Văn An",
                "experience",
                0.52,
            )
            self.assertTrue(ok_bridge, f"Expected domain bridge for {grade_q}")

        # Suy luận ngành giáo dục tự động từ vai trò Gia sư để truy xuất mẫu không kéo nhầm CV Designer.
        from utils.retrieval import infer_industry_for_jd

        jd_edu = parse_jd_structured("Gia sư Online 1 kèm 1\nMôn học: Toán, Lý, Hóa, Anh")
        self.assertEqual(infer_industry_for_jd(jd_edu["requirements"]), "education")

        # Khối A01 trong CV cho ngữ cảnh học thuật Tiếng Anh (partial, không coi là kinh nghiệm đi làm).
        rep_a01 = match_cv_jd(SAMPLE_TUTOR_CV, "Ưu tiên: Tiếng Anh")
        self.assertEqual(rep_a01["criteria"][0]["status"], "partial")
        self.assertEqual(rep_a01["criteria"][0]["reason_code"], "PARTIAL_ACADEMIC_OR_CERT_CONTEXT")

    def test_ui_smart_filter_button_applies_and_resets_cleanly(self):
        fake_llm_res = {
            "source": "llm",
            "model": "gpt-6-luna",
            "jd_doc_type": "promotional_poster",
            "jd_warning": "JD dạng poster tuyển sinh.",
            "inferred_role": "Gia sư Online 1 kèm 1",
            "jd_kept_criteria": [
                {
                    "requirement_text": "Giảng dạy môn Toán hoặc Vật lý",
                    "category": "skills",
                    "priority": "required",
                    "logic": "or",
                    "options": ["Môn Toán", "Vật lý"],
                    "source_quote": "Toán | Lý | Hóa | Anh",
                    "reason": "Môn dạy chính.",
                }
            ],
            "jd_filtered_out": [
                {
                    "source_quote": "Đăng ký ngay hôm nay!",
                    "reason_code": "cta",
                    "reason": "CTA marketing.",
                }
            ],
            "cv_kept_items": [
                {
                    "section": "experience",
                    "importance": "core",
                    "source_quote": "• Đã có kinh nghiệm dạy gia sư online 4 tháng môn Toán và Vật lý.",
                    "normalized_note": "",
                    "reason": "Kinh nghiệm trực tiếp.",
                }
            ],
            "cv_filtered_out": [
                {
                    "source_quote": "• Giải Nhì môn Lịch sử tỉnh Hưng Yên năm học 2022",
                    "reason_code": "off_domain_award",
                    "reason": "Lệch môn.",
                }
            ],
            "error": None,
        }
        with patch("utils.content_filter.filter_cv_and_jd_with_llm", return_value=fake_llm_res) as mock_filter:
            app = AppTest.from_file(APP, default_timeout=30).run()
            app.switch_page("app_pages/cv_screening.py").run()
            app.segmented_control(key="cv_input_mode").set_value("Dán chữ").run()
            app.text_area(key="cv_preview").set_value(SAMPLE_TUTOR_CV).run()
            app.text_area(key="jd_text").set_value(SAMPLE_POSTER_JD).run()
            self.assertFalse(app.exception)
            app.button(key="run_smart_filter").click().run()
            self.assertFalse(app.exception)
            mock_filter.assert_called_once()
            self.assertEqual(len(app.session_state["parsed_draft"]["jd_structured"]["requirements"]), 1)
            app.button(key="reset_smart_filter").click().run()
            self.assertFalse(app.exception)
            self.assertIsNone(app.session_state.get("smart_filter_result"))

    def test_cross_lingual_vi_jd_en_cv_education_and_smart_filter(self):
        """Bảo vệ toàn bộ 4 bản vá: Khoa học máy tính != Machine Learning, Advanced Diploma = Cao đẳng,
        không xé câu học vấn/kỹ năng mềm thành AND/OR 2 từ, và khớp chéo ngôn ngữ Việt-Anh."""
        from utils.extraction import extract_skills, parse_cv_structured, parse_jd_structured
        from utils.matching import evaluate_cv_jd

        self.assertEqual(extract_skills("Tốt nghiệp Cao đẳng/Đại học chuyên ngành CNTT, Khoa học máy tính, Hệ thống thông tin"), [])
        self.assertIn("Machine Learning", extract_skills("Kinh nghiệm triển khai mô hình Học máy với Python"))

        jd_text = (
            "3. YÊU CẦU ỨNG VIÊN\n"
            "- Tốt nghiệp Cao đẳng/Đại học chuyên ngành CNTT, Khoa học máy tính, Hệ thống thông tin hoặc các ngành liên quan.\n"
            "- Có kiến thức nền tảng về công nghệ thông tin và phần mềm.\n"
            "- Có tư duy logic, khả năng phân tích và giải quyết vấn đề.\n"
            "- Có kỹ năng giao tiếp, phối hợp và làm việc nhóm tốt.\n"
            "- Chủ động, ham học hỏi, có tinh thần trách nhiệm.\n"
            "- Có khả năng đọc hiểu tài liệu tiếng Anh là một lợi thế.\n"
            "- Ưu tiên ứng viên có kinh nghiệm triển khai phần mềm, hỗ trợ kỹ thuật hoặc làm việc với các hệ thống quản lý doanh nghiệp."
        )
        cv_text = (
            "PROFILE\n"
            "Full-stack Engineer with about two years of experience building internal operations platforms, on-premise AI agent products and an escrow-based marketplace with Next.js, React, FastAPI and PostgreSQL. Turns spreadsheet-driven work into web tools teams actually use, and owns delivery end to end.\n"
            "EXPERIENCE\n"
            "Full-stack Engineer | Hung Thinh BTJ Co., Ltd. | Oct 2026 - Present\n"
            "Internal platform for a gold & diamond jewelry manufacturer | Next.js, TypeScript, PostgreSQL, Supabase\n"
            "• Moving spreadsheet workflows into web forms with approvals and dashboards for 30-80 staff, cutting processing time by about 50-70%.\n"
            "Full-stack Engineer | FUHON Services Trading Co., Ltd. | Sep 2024 - Aug 2026\n"
            "On-premise agentic AI platform for enterprises | SvelteKit, FastAPI, n8n, RAGFlow, Ollama\n"
            "Co-founder and Full-stack Engineer | CardVerseHub | Feb 2026 - Present\n"
            "• Built and launched the consumer app and admin panel, growing Phase 1 to 500+ registered users; worked with BAs on requirements and UAT.\n"
            "Full-stack Engineer | Tâm Nguồn Book (freelance) | May 2026 - Aug 2026\n"
            "• Built the admin CRM for products and orders, with shipment tracking.\n"
            "TECHNICAL SKILLS\n"
            "Languages: TypeScript, JavaScript, Python, SQL\n"
            "EDUCATION AND LANGUAGES\n"
            "FPT Aptech, Advanced Diploma in Software Engineering, GPA 90/100 (2023 - 2025)\n"
            "Vietnamese (native) · English (TOEIC 650)"
        )

        # Ngay cả khi LLM trả options tách nhỏ cho học vấn & kỹ năng mềm + gắn required cho kỹ năng mềm,
        # hậu xử lý apply_smart_filter phải bảo vệ đúng degree_min, giữ câu nguyên vẹn và hạ soft skill về preferred.
        simulated_llm = {
            "source": "llm",
            "model": "gpt-6-luna",
            "jd_doc_type": "standard_jd",
            "jd_warning": "",
            "inferred_role": "Nhân viên IT / Kỹ thuật phần mềm",
            "jd_kept_criteria": [
                {
                    "requirement_text": "Tốt nghiệp Cao đẳng/Đại học chuyên ngành CNTT, Khoa học máy tính, Hệ thống thông tin hoặc các ngành liên quan.",
                    "category": "education",
                    "priority": "required",
                    "logic": "or",
                    "options": ["CNTT", "Khoa học máy tính", "Hệ thống thông tin"],
                    "source_quote": "Tốt nghiệp Cao đẳng/Đại học chuyên ngành CNTT, Khoa học máy tính, Hệ thống thông tin hoặc các ngành liên quan.",
                    "reason": "Học vấn yêu cầu.",
                },
                {
                    "requirement_text": "Có kiến thức nền tảng về công nghệ thông tin và phần mềm.",
                    "category": "skills",
                    "priority": "required",
                    "logic": "and",
                    "options": ["công nghệ thông tin", "phần mềm"],
                    "source_quote": "Có kiến thức nền tảng về công nghệ thông tin và phần mềm.",
                    "reason": "Kiến thức nền tảng.",
                },
                {
                    "requirement_text": "Có tư duy logic, khả năng phân tích và giải quyết vấn đề.",
                    "category": "skills",
                    "priority": "required",
                    "logic": "and",
                    "options": ["tư duy logic", "phân tích", "giải quyết vấn đề"],
                    "source_quote": "Có tư duy logic, khả năng phân tích và giải quyết vấn đề.",
                    "reason": "Kỹ năng giải quyết vấn đề.",
                },
                {
                    "requirement_text": "Có kỹ năng giao tiếp, phối hợp và làm việc nhóm tốt.",
                    "category": "skills",
                    "priority": "required",
                    "logic": "and",
                    "options": ["giao tiếp", "phối hợp", "làm việc nhóm"],
                    "source_quote": "Có kỹ năng giao tiếp, phối hợp và làm việc nhóm tốt.",
                    "reason": "Kỹ năng làm việc nhóm.",
                },
                {
                    "requirement_text": "Chủ động, ham học hỏi, có tinh thần trách nhiệm.",
                    "category": "skills",
                    "priority": "required",
                    "logic": "and",
                    "options": ["chủ động", "ham học hỏi", "tinh thần trách nhiệm"],
                    "source_quote": "Chủ động, ham học hỏi, có tinh thần trách nhiệm.",
                    "reason": "Thái độ làm việc.",
                },
                {
                    "requirement_text": "Có khả năng đọc hiểu tài liệu tiếng Anh.",
                    "category": "skills",
                    "priority": "preferred",
                    "logic": "single",
                    "options": [],
                    "source_quote": "Có khả năng đọc hiểu tài liệu tiếng Anh là một lợi thế.",
                    "reason": "Ngoại ngữ ưu tiên.",
                },
                {
                    "requirement_text": "Có kinh nghiệm triển khai phần mềm, hỗ trợ kỹ thuật hoặc làm việc với các hệ thống quản lý doanh nghiệp.",
                    "category": "experience",
                    "priority": "preferred",
                    "logic": "or",
                    "options": ["triển khai phần mềm", "hỗ trợ kỹ thuật", "hệ thống quản lý doanh nghiệp"],
                    "source_quote": "Ưu tiên ứng viên có kinh nghiệm triển khai phần mềm, hỗ trợ kỹ thuật hoặc làm việc với các hệ thống quản lý doanh nghiệp.",
                    "reason": "Kinh nghiệm ưu tiên.",
                },
            ],
            "jd_filtered_out": [],
            "cv_kept_items": [],
            "cv_filtered_out": [],
            "error": None,
        }
        cv_prof = parse_cv_structured(cv_text)
        jd_struct = parse_jd_structured(jd_text)
        f_cv, f_jd = apply_smart_filter(cv_text, jd_text, cv_profile=cv_prof, jd_structured=jd_struct, filter_result=simulated_llm)

        # Học vấn phải là degree_min='college', kỹ năng mềm được hạ về preferred.
        self.assertEqual(f_jd["requirements"][0].operator, "degree_min")
        self.assertEqual(f_jd["requirements"][0].expected_value, "college")
        self.assertEqual(f_jd["requirements"][2].priority, "preferred")
        self.assertEqual(f_jd["requirements"][3].priority, "preferred")
        self.assertEqual(f_jd["requirements"][4].priority, "preferred")

        report = evaluate_cv_jd(
            cv_text,
            jd_text,
            cv_profile=f_cv,
            jd_requirements=f_jd["requirements"],
            jd_evidences=f_jd["evidences"],
        )
        self.assertEqual(report["mandatory"]["mandatory_gate"], "pass")
        self.assertGreaterEqual(report["scores"]["overall"], 80.0)
        by_id = {c["requirement_id"]: c for c in report["criteria"]}
        self.assertEqual(by_id["req_1"]["status"], "matched")
        self.assertEqual(by_id["req_2"]["status"], "matched")
        self.assertEqual(by_id["req_6"]["status"], "matched")
        self.assertEqual(by_id["req_7"]["status"], "matched")
        self.assertEqual(by_id["req_3"]["status"], "partial")
        self.assertEqual(by_id["req_4"]["status"], "partial")
        self.assertEqual(by_id["req_5"]["status"], "partial")


if __name__ == "__main__":
    unittest.main()
