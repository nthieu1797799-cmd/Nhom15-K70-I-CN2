"""Trang nhập CV/JD, xem trước, chỉnh sửa và xác nhận dữ liệu có cấu trúc (SC-02, SC-03)."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import os
import time
import pandas as pd
import streamlit as st

from utils.content_filter import (
    CV_DROP_REASON_LABELS,
    JD_DOC_TYPE_LABELS,
    JD_DROP_REASON_LABELS,
    apply_smart_filter,
    filter_cv_and_jd_with_llm,
    resolve_filter_model,
)
from utils.contracts import JDRequirement, compute_input_hash
from utils.cv_reader import read_cv, read_jd
from utils.extraction import parse_cv_structured, parse_jd_structured
from utils.industries import classify_industry
from utils.matching import match_cv_jd
from utils.parser import ParseError, clean_text, split_sections
from utils.policy import (
    EMBEDDING_MODEL_NAME,
    MAX_CLEANED_CHARS,
    MAX_FILE_BYTES,
    MAX_METADATA_CHARS,
    POLICY_VERSION,
)


@st.cache_resource
def load_matching_model():
    """Nạp SentenceTransformer dùng chung giữa các lần chạy để tìm ứng viên ngữ nghĩa."""
    import os
    from pathlib import Path
    from sentence_transformers import SentenceTransformer

    os.environ.setdefault(
        "HF_HOME", str(Path(__file__).resolve().parents[2] / ".cache" / "huggingface")
    )
    try:
        return SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
    except Exception:
        return SentenceTransformer(EMBEDDING_MODEL_NAME)


def clear_analysis():
    """Đặt lại kết quả cũ và bản chụp khi bất kỳ đầu vào hoặc cấu trúc nào thay đổi (FR-06, AT-04)."""
    st.session_state.pop("match_result", None)
    st.session_state.pop("analysis_snapshot", None)
    st.session_state.pop("parsed_draft", None)
    st.session_state.pop("confirmed_jd_edits", None)
    st.session_state.pop("smart_filter_result", None)
    st.session_state.pop("smart_filter_hash", None)
    st.session_state.pop("smart_filter_dismissed_hash", None)


def on_cv_mode_change():
    """Xóa lỗi đọc file khi chuyển sang chế độ dán chữ độc lập (FR-01)."""
    clear_analysis()
    if st.session_state.get("cv_input_mode") == "Dán chữ":
        st.session_state["cv_parse_error"] = None


def on_jd_mode_change():
    """Xóa lỗi đọc file JD khi chuyển sang chế độ dán chữ (FR-02)."""
    clear_analysis()
    if st.session_state.get("jd_input_mode") == "Dán chữ":
        st.session_state["jd_parse_error"] = None


st.session_state.setdefault("cv_source", None)
st.session_state.setdefault("cv_parsed", None)
st.session_state.setdefault("cv_parse_error", None)
st.session_state.setdefault("cv_preview", "")
st.session_state.setdefault("jd_source", None)
st.session_state.setdefault("jd_parsed_file", None)
st.session_state.setdefault("jd_parse_error", None)
st.session_state.setdefault("jd_text", "")
st.session_state.setdefault("cv_input_mode", "Tải file")
st.session_state.setdefault("jd_input_mode", "Dán chữ")
st.session_state.setdefault("auto_smart_filter_enabled", True)

st.title(":material/description: Nhập & Xác nhận CV/JD")
st.write("Bước 1: Nhập và kiểm tra văn bản CV/JD. Bước 2: Xác nhận cấu trúc điều kiện trước khi chấm điểm.")

st.info(
    "Ảnh CV, ảnh/poster JD hoặc trang PDF scan (tối đa 4 trang) có thể được gửi tới dịch vụ OCR ngoài để đọc chữ. "
    "Khi chạy lọc thông minh bằng AI (gpt-6-luna), thông tin định danh cá nhân (PII) trên văn bản CV được tự động che trước khi gửi. "
    "Dữ liệu chỉ giữ tạm trong phiên và không lưu vào thư viện mẫu.",
    title="Thông báo xử lý dữ liệu & riêng tư",
)

st.divider()

col1, col2 = st.columns(2)

with col1:
    st.subheader("1. Hồ sơ ứng viên (CV)")
    cv_mode = st.segmented_control(
        "Nguồn nhập CV",
        ["Tải file", "Dán chữ"],
        key="cv_input_mode",
        on_change=on_cv_mode_change,
    ) or "Tải file"

    if cv_mode == "Tải file":
        cv_file = st.file_uploader(
            f"Tải file CV (PDF, DOCX hoặc ảnh; tối đa {MAX_FILE_BYTES // 1_000_000} MB)",
            type=["pdf", "png", "jpg", "jpeg", "webp", "docx"],
            key="cv_upload",
            on_change=clear_analysis,
        )
        source = (cv_file.name, sha256(cv_file.getvalue()).hexdigest()) if cv_file is not None else None
        if source != st.session_state["cv_source"]:
            clear_analysis()
            st.session_state["cv_source"] = source
            st.session_state["cv_parsed"] = None
            st.session_state["cv_parse_error"] = None
            st.session_state["cv_preview"] = ""
            if cv_file is not None:
                try:
                    with st.spinner("Đang đọc CV..."):
                        parsed = read_cv(cv_file.name, cv_file.getvalue())
                    st.session_state["cv_parsed"] = parsed
                    st.session_state["cv_preview"] = parsed["text"]
                except ParseError as exc:
                    st.session_state["cv_parse_error"] = str(exc)

        if st.session_state["cv_parse_error"]:
            st.error(st.session_state["cv_parse_error"])

        parsed_cv_doc = st.session_state.get("cv_parsed")
        if parsed_cv_doc is not None:
            pages_total = parsed_cv_doc.get("pages_total", 1)
            pages_read = parsed_cv_doc.get("pages_read", [])
            pages_ocr = parsed_cv_doc.get("pages_ocr", [])
            pages_skipped = parsed_cv_doc.get("pages_skipped", [])
            st.caption(
                f"Trạng thái đọc: {pages_total} trang · Đọc trực tiếp: {len(pages_read)} · "
                f"OCR: {len(pages_ocr)} · Bỏ qua: {len(pages_skipped)}"
            )
            for warning in parsed_cv_doc.get("warnings", []):
                st.warning(warning)
    else:
        st.caption("Chế độ đang dùng: Dán chữ trực tiếp (không cần tải file).")

    cv_text = st.text_area(
        "Nội dung CV xem trước (có thể chỉnh sửa trước khi chấm)",
        key="cv_preview",
        height=280,
        placeholder="Dán nội dung CV hoặc tải file để xem và sửa chữ trích xuất...",
        help="Hệ thống chỉ phân tích dựa trên nội dung đã chỉnh sửa tại ô này.",
        on_change=clear_analysis,
    )
    st.caption(f"{len(cv_text):,} / {MAX_CLEANED_CHARS:,} ký tự")
    if len(clean_text(cv_text)) > MAX_CLEANED_CHARS:
        st.error(
            f"CV vượt quá giới hạn {MAX_CLEANED_CHARS:,} ký tự sau làm sạch. "
            "Hệ thống không tự cắt âm thầm; vui lòng rút gọn nội dung."
        )

with col2:
    st.subheader("2. Mô tả công việc (JD)")
    jd_mode = st.segmented_control(
        "Nguồn nhập JD",
        ["Dán chữ", "Tải file"],
        key="jd_input_mode",
        on_change=on_jd_mode_change,
    ) or "Dán chữ"

    if jd_mode == "Tải file":
        jd_file = st.file_uploader(
            f"Tải file JD (PDF, DOCX hoặc ảnh/poster; tối đa {MAX_FILE_BYTES // 1_000_000} MB)",
            type=["pdf", "png", "jpg", "jpeg", "webp", "docx"],
            key="jd_upload",
            on_change=clear_analysis,
        )
        jd_source = (jd_file.name, sha256(jd_file.getvalue()).hexdigest()) if jd_file is not None else None
        if jd_source != st.session_state["jd_source"]:
            clear_analysis()
            st.session_state["jd_source"] = jd_source
            st.session_state["jd_parsed_file"] = None
            st.session_state["jd_parse_error"] = None
            st.session_state["jd_text"] = ""
            if jd_file is not None:
                try:
                    with st.spinner("Đang đọc JD..."):
                        parsed_jd = read_jd(jd_file.name, jd_file.getvalue())
                    st.session_state["jd_parsed_file"] = parsed_jd
                    st.session_state["jd_text"] = parsed_jd["text"]
                except ParseError as exc:
                    st.session_state["jd_parse_error"] = str(exc)

        if st.session_state["jd_parse_error"]:
            st.error(st.session_state["jd_parse_error"])

        parsed_jd_doc = st.session_state.get("jd_parsed_file")
        if parsed_jd_doc is not None:
            jd_pages_total = parsed_jd_doc.get("pages_total", 1)
            jd_pages_read = parsed_jd_doc.get("pages_read", [])
            jd_pages_ocr = parsed_jd_doc.get("pages_ocr", [])
            jd_pages_skipped = parsed_jd_doc.get("pages_skipped", [])
            st.caption(
                f"Trạng thái đọc: {jd_pages_total} trang · Đọc trực tiếp: {len(jd_pages_read)} · "
                f"OCR: {len(jd_pages_ocr)} · Bỏ qua: {len(jd_pages_skipped)}"
            )
            for warning in parsed_jd_doc.get("warnings", []):
                st.warning(warning)
    else:
        st.caption("Chế độ đang dùng: Dán chữ trực tiếp.")

    jd_text = st.text_area(
        "Nội dung JD xem trước (có thể chỉnh sửa)",
        height=280,
        placeholder="Nhập hoặc dán mô tả công việc (yêu cầu kỹ năng, kinh nghiệm, học vấn)...",
        key="jd_text",
        on_change=clear_analysis,
    )
    st.caption(f"{len(jd_text):,} / {MAX_CLEANED_CHARS:,} ký tự")
    if len(clean_text(jd_text)) > MAX_CLEANED_CHARS:
        st.error(
            f"JD vượt quá giới hạn {MAX_CLEANED_CHARS:,} ký tự sau làm sạch. "
            "Hệ thống không tự cắt âm thầm; vui lòng rút gọn nội dung."
        )

st.divider()

st.subheader("Thông tin vị trí ứng tuyển (tùy chọn)")
meta_col1, meta_col2 = st.columns(2)
with meta_col1:
    job_position = st.text_input(
        "Vị trí ứng tuyển",
        placeholder="Ví dụ: Python Backend Developer",
        key="job_position",
        on_change=clear_analysis,
        max_chars=MAX_METADATA_CHARS,
    )
with meta_col2:
    company = st.text_input(
        "Tên công ty",
        placeholder="Nhập tên công ty (không bắt buộc)...",
        key="company",
        on_change=clear_analysis,
        max_chars=MAX_METADATA_CHARS,
    )
st.caption("Thông tin vị trí và công ty chỉ phục vụ hiển thị báo cáo, không thay thế điều kiện đánh giá trong JD.")

# Chuẩn bị bản nháp cấu trúc tự động khi cả CV và JD đều hợp lệ (SC-03).
cleaned_cv = clean_text(cv_text)
cleaned_jd = clean_text(jd_text)
cv_over_limit = len(cleaned_cv) > MAX_CLEANED_CHARS
jd_over_limit = len(cleaned_jd) > MAX_CLEANED_CHARS
inputs_valid = bool(cleaned_cv and cleaned_jd and not cv_over_limit and not jd_over_limit)

if cv_mode == "Tải file" and st.session_state.get("cv_parse_error"):
    inputs_valid = False
if jd_mode == "Tải file" and st.session_state.get("jd_parse_error"):
    inputs_valid = False

draft_hash = (
    compute_input_hash(
        cv_text=cleaned_cv,
        jd_text=cleaned_jd,
        cv_mode=cv_mode,
        jd_mode=jd_mode,
        job_position=job_position,
        company=company,
    )
    if inputs_valid
    else None
)

if inputs_valid:
    existing_draft = st.session_state.get("parsed_draft")
    if existing_draft is None or existing_draft.get("draft_hash") != draft_hash:
        cv_meta = st.session_state.get("cv_parsed") if cv_mode == "Tải file" else None
        cv_incomplete = bool(cv_meta.get("extraction_incomplete", False)) if cv_meta else False
        cv_warnings = list(cv_meta.get("warnings", [])) if cv_meta else []
        cv_profile = parse_cv_structured(
            cleaned_cv,
            extraction_incomplete=cv_incomplete,
            extraction_warnings=cv_warnings,
        )
        jd_structured = parse_jd_structured(cleaned_jd)
        st.session_state["parsed_draft"] = {
            "draft_hash": draft_hash,
            "cv_profile": cv_profile,
            "jd_structured": jd_structured,
            "base_cv_profile": deepcopy(cv_profile),
            "base_jd_structured": deepcopy(jd_structured),
        }

draft = st.session_state.get("parsed_draft") if inputs_valid else None

st.divider()
st.subheader("Bước 2: Lọc thông minh & Xác nhận dữ liệu có cấu trúc")

edited_reqs_df: pd.DataFrame | None = None
confirm_blocked_reason: str | None = None

if not inputs_valid or draft is None:
    st.info("Nhập đầy đủ CV và JD hợp lệ ở trên để hệ thống bóc tách và cho phép bạn xác nhận điều kiện.")
else:
    active_filter_model = resolve_filter_model()
    active_smart_filter = (
        st.session_state.get("smart_filter_result")
        if st.session_state.get("smart_filter_hash") == draft_hash
        else None
    )

    auto_ai_on = st.checkbox(
        f"Tự động lọc thông minh bằng AI ({active_filter_model}) khi tải ảnh/poster CV hoặc JD",
        key="auto_smart_filter_enabled",
        help="Khi bật, hệ thống tự động gọi AI tách tiêu chí cần thiết và lọc bỏ nhiễu ngay sau khi OCR ảnh.",
    )
    cv_ocr_used = bool((st.session_state.get("cv_parsed") or {}).get("ocr_used")) if cv_mode == "Tải file" else False
    jd_ocr_used = bool((st.session_state.get("jd_parsed_file") or {}).get("ocr_used")) if jd_mode == "Tải file" else False
    should_auto_run = (
        auto_ai_on
        and (cv_ocr_used or jd_ocr_used)
        and active_smart_filter is None
        and st.session_state.get("smart_filter_dismissed_hash") != draft_hash
        and bool(os.getenv("OPENAI_API_KEY", "").strip())
    )

    flt_col1, flt_col2 = st.columns([2.2, 1.0])
    with flt_col1:
        manual_trigger = st.button(
            f"Lọc thông minh Cần thiết / Không cần thiết bằng AI ({active_filter_model})",
            key="run_smart_filter",
            width="stretch",
            help="Tách rõ tiêu chí cần đối chiếu và lọc bỏ khẩu hiệu marketing, chính sách học viên, PII hoặc thành tích phong trào không liên quan.",
        )

    if should_auto_run or manual_trigger:
        with st.spinner(f"Đang lọc CV & JD bằng {active_filter_model}..."):
            smart_res = filter_cv_and_jd_with_llm(cleaned_cv, cleaned_jd, model=active_filter_model)
        st.session_state["smart_filter_result"] = smart_res
        st.session_state["smart_filter_hash"] = draft_hash
        st.session_state.pop("smart_filter_dismissed_hash", None)
        base_cv = deepcopy(draft.get("base_cv_profile") or draft["cv_profile"])
        base_jd = deepcopy(draft.get("base_jd_structured") or draft["jd_structured"])
        filtered_cv, filtered_jd = apply_smart_filter(
            cleaned_cv,
            cleaned_jd,
            cv_profile=base_cv,
            jd_structured=base_jd,
            filter_result=smart_res,
        )
        st.session_state["parsed_draft"]["cv_profile"] = filtered_cv
        st.session_state["parsed_draft"]["jd_structured"] = filtered_jd
        st.session_state.pop("confirmed_jd_edits", None)
        draft = st.session_state["parsed_draft"]
        active_smart_filter = smart_res

    with flt_col2:
        if active_smart_filter is not None and st.button(
            "Khôi phục lọc quy tắc + ML",
            key="reset_smart_filter",
            width="stretch",
        ):
            st.session_state["parsed_draft"]["cv_profile"] = deepcopy(
                draft.get("base_cv_profile") or draft["cv_profile"]
            )
            st.session_state["parsed_draft"]["jd_structured"] = deepcopy(
                draft.get("base_jd_structured") or draft["jd_structured"]
            )
            st.session_state.pop("smart_filter_result", None)
            st.session_state.pop("smart_filter_hash", None)
            st.session_state["smart_filter_dismissed_hash"] = draft_hash
            st.session_state.pop("confirmed_jd_edits", None)
            draft = st.session_state["parsed_draft"]
            active_smart_filter = None

    if active_smart_filter is not None:
        if active_smart_filter.get("error"):
            st.warning(active_smart_filter["error"])
        else:
            doc_label = JD_DOC_TYPE_LABELS.get(active_smart_filter.get("jd_doc_type", ""), "JD")
            role_note = f" · Vai trò nhận diện: **{active_smart_filter['inferred_role']}**" if active_smart_filter.get("inferred_role") else ""
            st.success(
                f"Đã lọc thông minh bằng **{active_smart_filter.get('model', active_filter_model)}** · "
                f"Phân loại JD: **{doc_label}**{role_note}"
            )
        if active_smart_filter.get("jd_warning"):
            st.warning(active_smart_filter["jd_warning"])

        with st.expander("Bảng tổng hợp Cần thiết / Không cần thiết sau lọc thông minh", expanded=True):
            sf_tab_jd, sf_tab_cv = st.tabs([
                f"JD: Giữ ({len(active_smart_filter.get('jd_kept_criteria', []))}) / Loại ({len(active_smart_filter.get('jd_filtered_out', []))})",
                f"CV: Giữ ({len(active_smart_filter.get('cv_kept_items', []))}) / Loại ({len(active_smart_filter.get('cv_filtered_out', []))})",
            ])
            with sf_tab_jd:
                jd_kept_rows = [
                    {
                        "Tiêu chí giữ lại": item["requirement_text"],
                        "Nhóm": item["category"],
                        "Ưu tiên": item["priority"],
                        "Logic": item["logic"].upper(),
                        "Trích dẫn gốc": item["source_quote"],
                        "Lý do giữ": item["reason"],
                    }
                    for item in active_smart_filter.get("jd_kept_criteria", [])
                ]
                if jd_kept_rows:
                    st.markdown("**Thông tin JD CẦN THIẾT cho so sánh**")
                    st.dataframe(pd.DataFrame(jd_kept_rows), hide_index=True)
                jd_drop_rows = [
                    {
                        "Nội dung đã loại": item["source_quote"],
                        "Nhóm nhiễu": JD_DROP_REASON_LABELS.get(item["reason_code"], item["reason_code"]),
                        "Lý do loại": item["reason"],
                    }
                    for item in active_smart_filter.get("jd_filtered_out", [])
                ]
                if jd_drop_rows:
                    st.markdown("**Thông tin JD KHÔNG CẦN THIẾT đã lọc bỏ**")
                    st.dataframe(pd.DataFrame(jd_drop_rows), hide_index=True)
            with sf_tab_cv:
                cv_kept_rows = [
                    {
                        "Mức độ": "Cốt lõi" if item["importance"] == "core" else "Hỗ trợ",
                        "Mục": item["section"],
                        "Bằng chứng CV": item["source_quote"],
                        "Quy đổi thực tế": item.get("normalized_note") or "—",
                        "Lý do giữ": item["reason"],
                    }
                    for item in active_smart_filter.get("cv_kept_items", [])
                ]
                if cv_kept_rows:
                    st.markdown("**Thông tin CV CẦN THIẾT cho so sánh**")
                    st.dataframe(pd.DataFrame(cv_kept_rows), hide_index=True)
                cv_drop_rows = [
                    {
                        "Nội dung đã loại": item["source_quote"],
                        "Nhóm nhiễu": CV_DROP_REASON_LABELS.get(item["reason_code"], item["reason_code"]),
                        "Lý do loại": item["reason"],
                    }
                    for item in active_smart_filter.get("cv_filtered_out", [])
                ]
                if cv_drop_rows:
                    st.markdown("**Thông tin CV KHÔNG CẦN THIẾT đã lọc bỏ**")
                    st.dataframe(pd.DataFrame(cv_drop_rows), hide_index=True)

    cv_profile = draft["cv_profile"]
    jd_structured = draft["jd_structured"]
    jd_reqs: list[JDRequirement] = jd_structured["requirements"]
    excluded_items: list[JDRequirement] = jd_structured["excluded_items"]
    conflicts = jd_structured["conflicts"]

    if cv_profile.extraction_incomplete:
        st.warning(
            "CV có dấu hiệu trích xuất chưa đầy đủ (trang ảnh bỏ qua hoặc lỗi đọc). "
            "Các tiêu chí thiếu bằng chứng có thể được giữ trạng thái 'Chưa đủ dữ liệu'."
        )

    if conflicts:
        for cf in conflicts:
            st.error(
                f"Phát hiện mâu thuẫn điều kiện trong JD: {cf['note']} "
                "Vui lòng bỏ chọn một dòng hoặc sửa lại nội dung JD trước khi chấm."
            )

    sc_col1, sc_col2 = st.columns([1, 1.4])
    with sc_col1:
        st.markdown("**Cấu trúc CV đã bóc tách**")
        if cv_profile.work_duration_uncertain:
            dur_text = f"{cv_profile.total_work_months_min}–{cv_profile.total_work_months_max} tháng (bất định theo năm)"
        else:
            dur_text = f"{cv_profile.total_work_months} tháng"
        st.caption(f"Tổng kinh nghiệm hợp nhất: {dur_text} · Học vấn: {len(cv_profile.education)} mục")

        skill_rows = []
        seen_skill_rows: set[tuple[str, str, str, str]] = set()
        for s in cv_profile.skills:
            row_key = (
                s.skill_id,
                {"affirmed": "Đã dùng", "negated": "Phủ định", "desired": "Muốn học"}.get(s.polarity, s.polarity),
                s.context,
                str(s.duration_months) if s.duration_months is not None else "—",
            )
            if row_key in seen_skill_rows:
                continue
            seen_skill_rows.add(row_key)
            skill_rows.append({
                "Kỹ năng": row_key[0],
                "Cực tính": row_key[1],
                "Ngữ cảnh": row_key[2],
                "Tháng": row_key[3],
            })
        if skill_rows:
            st.dataframe(
                pd.DataFrame(skill_rows),
                hide_index=True,
                alt="Bảng kỹ năng và ngữ cảnh bóc tách từ CV",
            )
        else:
            st.info("Chưa nhận diện kỹ năng từ điển nào trong CV; hệ thống vẫn đối chiếu câu chữ trực tiếp.")

        with st.expander(
            f"Xem dòng CV đã dùng ({len(cv_profile.evidences)}) & đã loại ({len(cv_profile.dropped_lines)})"
        ):
            if cv_profile.employment:
                st.markdown("**Mốc kinh nghiệm đã nhận diện**")
                for emp in cv_profile.employment:
                    dur_lbl = f"{emp.min_months} tháng" if emp.min_months is not None else "chưa rõ thời lượng"
                    st.write(f"- **{emp.role[:80]}** ({emp.start_month or '?'} → {emp.end_month or '?'}, {dur_lbl})")
            if cv_profile.evidences:
                st.markdown("**Các dòng CV đưa vào đối chiếu**")
                ev_rows = [
                    {"Mã": ev.evidence_id, "Mục": ev.section, "Nội dung": ev.quote}
                    for ev in cv_profile.evidences[:30]
                ]
                st.dataframe(
                    pd.DataFrame(ev_rows),
                    hide_index=True,
                    alt="Bảng các dòng CV đã giữ và phân mục để đối chiếu",
                )
            if cv_profile.dropped_lines:
                st.markdown("**Các dòng CV đã tự động loại khỏi chấm điểm**")
                drop_rows = [
                    {"Dòng đã loại": item["line"], "Lý do": item["reason"]}
                    for item in cv_profile.dropped_lines
                ]
                st.dataframe(
                    pd.DataFrame(drop_rows),
                    hide_index=True,
                    alt="Bảng các dòng CV đã loại khỏi bộ chấm như thông tin liên hệ hoặc tiêu đề phụ",
                )

    with sc_col2:
        st.markdown("**Danh sách điều kiện JD sẽ chấm (có thể chỉnh sửa)**")
        if not jd_reqs:
            confirm_blocked_reason = (
                "JD chưa có điều kiện đánh giá hợp lệ (ví dụ chỉ chứa lương, quyền lợi hoặc giới thiệu công ty). "
                "Vui lòng bổ sung yêu cầu vào JD."
            )
            st.error(confirm_blocked_reason)
        else:
            ev_lookup = {ev.evidence_id: ev.quote for ev in jd_structured["evidences"]}
            saved_edits = (st.session_state.get("confirmed_jd_edits") or {}).get(draft_hash, {})
            req_rows = []
            for r in jd_reqs:
                saved = saved_edits.get(r.requirement_id, {})
                req_rows.append({
                    "ID": r.requirement_id,
                    "Chấm": saved.get("include_in_scoring", r.include_in_scoring),
                    "Nhóm": saved.get("category", r.category),
                    "Mức ưu tiên": saved.get("priority", r.priority),
                    "Điều kiện": r.raw_text,
                    "Ngưỡng (tháng)": int(saved.get("expected_value", r.expected_value))
                    if r.operator == "min_months" and saved.get("expected_value", r.expected_value)
                    else 0,
                    "Mâu thuẫn": r.conflict,
                    "Câu nguồn": " | ".join(ev_lookup.get(eid, "") for eid in r.source_evidence_ids),
                    "Ghi chú": saved.get("user_note", r.user_note),
                })
            edited_reqs_df = st.data_editor(
                pd.DataFrame(req_rows),
                key="jd_req_editor",
                hide_index=True,
                disabled=["ID", "Điều kiện", "Mâu thuẫn", "Câu nguồn"],
                column_config={
                    "Chấm": st.column_config.CheckboxColumn("Chấm"),
                    "Nhóm": st.column_config.SelectboxColumn("Nhóm", options=["skills", "experience", "education"]),
                    "Mức ưu tiên": st.column_config.SelectboxColumn("Mức ưu tiên", options=["required", "preferred", "unspecified"]),
                    "Ngưỡng (tháng)": st.column_config.NumberColumn("Ngưỡng (tháng)", min_value=0, max_value=600, step=1),
                },
                alt="Bảng xác nhận các điều kiện JD sẽ đưa vào bộ chấm",
            )

        if excluded_items:
            with st.expander(f"Các câu JD đã loại khỏi chấm điểm ({len(excluded_items)} câu)"):
                for ex in excluded_items:
                    label = JD_DROP_REASON_LABELS.get(ex.classification, ex.classification)
                    note_suffix = f" — {ex.user_note}" if ex.user_note else ""
                    st.caption(f"- [{label}] {ex.raw_text}{note_suffix}")

if st.button(
    "Xác nhận và phân tích",
    type="primary",
    width="stretch",
    key="analyze_cv",
):
    st.session_state.pop("match_result", None)
    st.session_state.pop("analysis_snapshot", None)

    if not cleaned_cv or not cleaned_jd:
        st.warning("Vui lòng nhập cả nội dung CV và mô tả công việc (JD) trước khi phân tích.")
    elif cv_over_limit or jd_over_limit:
        st.error(f"Nội dung vượt quá giới hạn {MAX_CLEANED_CHARS:,} ký tự. Hãy rút gọn trước khi phân tích.")
    elif draft is None:
        st.warning("Vui lòng kiểm tra lỗi đọc file trước khi phân tích.")
    elif confirm_blocked_reason:
        st.error(confirm_blocked_reason)
    else:
        cv_profile = deepcopy(draft["cv_profile"])
        jd_structured = deepcopy(draft["jd_structured"])
        reqs: list[JDRequirement] = jd_structured["requirements"]

        # Áp dụng chỉnh sửa của người dùng từ bảng xác nhận và lưu lại vào session (FR-10, SC-03).
        if edited_reqs_df is not None and not edited_reqs_df.empty:
            edits_by_id = {row["ID"]: row for _, row in edited_reqs_df.iterrows()}
            persisted_edits: dict[str, dict] = {}
            for r in reqs:
                if r.requirement_id in edits_by_id:
                    ed = edits_by_id[r.requirement_id]
                    r.include_in_scoring = bool(ed["Chấm"])
                    r.category = str(ed["Nhóm"])
                    r.priority = str(ed["Mức ưu tiên"])
                    r.user_note = str(ed["Ghi chú"] or "")
                    if r.operator == "min_months" and int(ed["Ngưỡng (tháng)"]) > 0:
                        r.expected_value = int(ed["Ngưỡng (tháng)"])
                    persisted_edits[r.requirement_id] = {
                        "include_in_scoring": r.include_in_scoring,
                        "category": r.category,
                        "priority": r.priority,
                        "user_note": r.user_note,
                        "expected_value": r.expected_value,
                    }
            if draft_hash:
                st.session_state["confirmed_jd_edits"] = {draft_hash: persisted_edits}
                st.session_state["parsed_draft"]["jd_structured"]["requirements"] = deepcopy(reqs)

            # Kiểm tra lại mâu thuẫn trên các dòng còn bật chấm.
            active_durations: dict[str, set[int]] = {}
            active_degrees: set[str] = set()
            for r in reqs:
                if r.include_in_scoring and r.operator == "min_months" and r.expected_value:
                    target = r.role_id or r.skill_id or "_general_"
                    active_durations.setdefault(target, set()).add(int(r.expected_value))
                elif r.include_in_scoring and r.operator == "degree_min" and r.expected_value:
                    active_degrees.add(str(r.expected_value))
            for r in reqs:
                if r.include_in_scoring and r.operator == "min_months":
                    target = r.role_id or r.skill_id or "_general_"
                    vals = sorted(active_durations.get(target, set()))
                    r.conflict = len(vals) > 1
                    r.conflict_note = (
                        f"Ngưỡng kinh nghiệm mâu thuẫn cho '{target}': {', '.join(f'{v} tháng' for v in vals)}"
                        if r.conflict
                        else ""
                    )
                elif r.include_in_scoring and r.operator == "degree_min":
                    vals = sorted(active_degrees)
                    r.conflict = len(vals) > 1
                    r.conflict_note = (
                        f"Ngưỡng học vấn mâu thuẫn: {', '.join(vals)}"
                        if r.conflict
                        else ""
                    )
                else:
                    r.conflict = False
                    r.conflict_note = ""

        if cv_mode == "Tải file" and st.session_state.get("cv_parsed") is not None:
            st.session_state["cv_parsed"]["text"] = cleaned_cv
            st.session_state["cv_parsed"]["sections"] = split_sections(cleaned_cv)
            cv_filename = st.session_state["cv_source"][0] if st.session_state.get("cv_source") else "cv"
            cv_file_type = st.session_state["cv_parsed"]["file_type"]
        else:
            cv_filename = "pasted_cv.txt"
            cv_file_type = "text"

        try:
            t_match_start = time.perf_counter()
            with st.spinner("Đang đối chiếu bằng chứng và chấm điểm..."):
                model = None
                model_load_error = None
                try:
                    model = load_matching_model()
                except Exception as exc:
                    model = None
                    model_load_error = str(exc)
                report = match_cv_jd(
                    cleaned_cv,
                    cleaned_jd,
                    model=model,
                    cv_profile=cv_profile,
                    jd_requirements=reqs,
                    jd_evidences=jd_structured["evidences"],
                    extraction_incomplete=cv_profile.extraction_incomplete,
                    job_position=job_position,
                    company=company,
                    cv_mode="file" if cv_mode == "Tải file" else "paste",
                    jd_mode="file" if jd_mode == "Tải file" else "paste",
                )
            matching_ms = round((time.perf_counter() - t_match_start) * 1000, 1)
        except ValueError as exc:
            st.error(str(exc))
        except (OSError, RuntimeError) as exc:
            st.error(f"Không thể hoàn tất phân tích: {exc}")
        else:
            if model_load_error is not None:
                report.setdefault("warnings", []).append({
                    "code": "MATCHER_UNAVAILABLE",
                    "message": "Không nạp được mô hình ngữ nghĩa; các yêu cầu tự do chỉ được đối chiếu theo từ khóa và quy tắc.",
                })
                if report.get("report_status") == "complete":
                    report["report_status"] = "partial"

            # Lưu ngay điểm trực tiếp vào phiên trước khi chờ các dịch vụ phụ (Retrieval -> AI Advisor).
            st.session_state["match_result"] = report
            smart_filter_meta = (
                st.session_state.get("smart_filter_result")
                if st.session_state.get("smart_filter_hash") == draft_hash
                else None
            )
            effective_job_pos = job_position.strip() or str((smart_filter_meta or {}).get("inferred_role") or "").strip()
            if effective_job_pos and not report.get("job_position"):
                report["job_position"] = effective_job_pos

            from utils.retrieval import infer_industry_for_jd, retrieve_samples_for_jd

            inferred_industry = infer_industry_for_jd(
                reqs,
                job_position=job_position,
                fallback_role=effective_job_pos,
            )

            retrieval_ms = 0.0
            advisor_ms = 0.0
            with st.spinner("Đang truy xuất mẫu tham khảo và tạo tư vấn AI..."):
                t0_ret = time.perf_counter()
                try:
                    samples_res = retrieve_samples_for_jd(
                        reqs,
                        job_position=effective_job_pos,
                        industry_code=inferred_industry,
                        model=model,
                    )
                    retrieval_ms = round((time.perf_counter() - t0_ret) * 1000, 1)
                    report["samples"] = samples_res["samples"]
                    report["retrieval_status"] = samples_res["retrieval_status"]
                    if samples_res["retrieval_status"] in {"unavailable", "error"} and report["report_status"] == "complete":
                        report["report_status"] = "partial"
                except Exception:
                    retrieval_ms = round((time.perf_counter() - t0_ret) * 1000, 1)
                    report["retrieval_status"] = "unavailable"
                    if report["report_status"] == "complete":
                        report["report_status"] = "partial"

                t0_adv = time.perf_counter()
                try:
                    from utils.feedback import generate_structured_advice

                    advice_res = generate_structured_advice(
                        report=deepcopy(report),
                        cv_text=cleaned_cv,
                        jd_text=cleaned_jd,
                        expected_input_hash=report.get("input_hash"),
                    )
                    advisor_ms = round((time.perf_counter() - t0_adv) * 1000, 1)
                    report["advice"] = advice_res["advice"]
                    report["advisor_status"] = advice_res["advisor_status"]
                    if advice_res["advisor_status"] != "complete" and report["report_status"] == "complete":
                        report["report_status"] = "partial"
                except Exception:
                    advisor_ms = round((time.perf_counter() - t0_adv) * 1000, 1)
                    report["advisor_status"] = "unavailable"
                    if report["report_status"] == "complete":
                        report["report_status"] = "partial"

            report["timings_ms"] = {
                "matching_ms": matching_ms,
                "retrieval_ms": retrieval_ms,
                "advisor_ms": advisor_ms,
            }
            st.session_state["match_result"] = report
            st.session_state["analysis_snapshot"] = {
                "request_id": report["request_id"],
                "input_hash": report["input_hash"],
                "policy_version": POLICY_VERSION,
                "cv_text": cleaned_cv,
                "jd_text": cleaned_jd,
                "cv_filename": cv_filename,
                "cv_file_type": cv_file_type,
                "job_position": job_position,
                "company": company,
                "jd_requirements": [r.to_dict() for r in reqs],
                "result": deepcopy(report),
            }
            st.success("Phân tích hoàn tất dựa trên bản chụp đã xác nhận.")
            st.page_link("app_pages/cv_analysis.py", label="Xem Kết quả Phân tích CV →")
