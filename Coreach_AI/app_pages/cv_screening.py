"""Trang nhập CV/JD, xem trước, chỉnh sửa và xác nhận dữ liệu có cấu trúc (SC-02, SC-03)."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import time
import pandas as pd
import streamlit as st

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

st.title(":material/description: Nhập & Xác nhận CV/JD")
st.write("Bước 1: Nhập và kiểm tra văn bản CV/JD. Bước 2: Xác nhận cấu trúc điều kiện trước khi chấm điểm.")

st.info(
    "Ảnh CV hoặc trang PDF scan (tối đa 4 trang) có thể được gửi tới dịch vụ OCR ngoài trước khi che PII. "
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
            f"Tải file JD (PDF hoặc DOCX; tối đa {MAX_FILE_BYTES // 1_000_000} MB)",
            type=["pdf", "docx"],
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
        }

draft = st.session_state.get("parsed_draft") if inputs_valid else None

st.divider()
st.subheader(" 2: Xác nhận dữ liệu có cấu trúc ")

edited_reqs_df: pd.DataFrame | None = None
confirm_blocked_reason: str | None = None

if not inputs_valid or draft is None:
    st.info("Nhập đầy đủ CV và JD hợp lệ ở trên để hệ thống bóc tách và cho phép bạn xác nhận điều kiện.")
else:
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

        skill_rows = [
            {
                "Kỹ năng": s.skill_id,
                "Cực tính": {"affirmed": "Đã dùng", "negated": "Phủ định", "desired": "Muốn học"}.get(s.polarity, s.polarity),
                "Ngữ cảnh": s.context,
                "Tháng": s.duration_months if s.duration_months is not None else "—",
            }
            for s in cv_profile.skills
        ]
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
                    st.caption(f"- [{ex.classification}] {ex.raw_text}")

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

            # Lưu ngay điểm trực tiếp vào phiên trước khi chờ các dịch vụ phụ (Retrieval & AI Advisor).
            st.session_state["match_result"] = report
            inferred_industry = classify_industry(job_position)[0] if job_position.strip() else None

            def _run_retrieval():
                t0 = time.perf_counter()
                from utils.retrieval import retrieve_samples_for_jd

                res = retrieve_samples_for_jd(
                    reqs,
                    job_position=job_position,
                    industry_code=inferred_industry,
                    model=model,
                )
                return res, round((time.perf_counter() - t0) * 1000, 1)

            def _run_advisor(report_copy: dict):
                t0 = time.perf_counter()
                from utils.feedback import generate_structured_advice

                res = generate_structured_advice(
                    report=report_copy,
                    cv_text=cleaned_cv,
                    jd_text=cleaned_jd,
                    expected_input_hash=report_copy.get("input_hash"),
                )
                return res, round((time.perf_counter() - t0) * 1000, 1)

            retrieval_ms = 0.0
            advisor_ms = 0.0
            with st.spinner("Đang truy xuất mẫu tham khảo và tạo tư vấn..."):
                with ThreadPoolExecutor(max_workers=2) as pool:
                    fut_ret = pool.submit(_run_retrieval)
                    fut_adv = pool.submit(_run_advisor, deepcopy(report))

                    try:
                        samples_res, retrieval_ms = fut_ret.result()
                        report["samples"] = samples_res["samples"]
                        report["retrieval_status"] = samples_res["retrieval_status"]
                        if samples_res["retrieval_status"] in {"unavailable", "error"} and report["report_status"] == "complete":
                            report["report_status"] = "partial"
                    except Exception:
                        report["retrieval_status"] = "unavailable"
                        if report["report_status"] == "complete":
                            report["report_status"] = "partial"

                    try:
                        advice_res, advisor_ms = fut_adv.result()
                        report["advice"] = advice_res["advice"]
                        report["advisor_status"] = advice_res["advisor_status"]
                        if advice_res["advisor_status"] != "complete" and report["report_status"] == "complete":
                            report["report_status"] = "partial"
                    except Exception:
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
