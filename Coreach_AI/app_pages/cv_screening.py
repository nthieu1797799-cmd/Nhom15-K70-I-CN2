"""Trang nhập CV/JD của người dùng: upload, xem trước, phân tích và lưu kết quả."""

import streamlit as st
from hashlib import sha256

from utils.matching import match_cv_jd
from utils.parser import ParseError, clean_text, split_sections
from utils.cv_reader import read_cv
from utils.history import record_analysis, render_save_status


@st.cache_resource
def load_matching_model():
    """Khởi tạo SentenceTransformer để mã hóa câu; decorator st.cache_resource giữ model dùng lại giữa các lần chạy trang."""
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")


def clear_analysis():
    """Xóa kết quả và trạng thái lưu cũ trong session khi đầu vào thay đổi; không xóa lịch sử đã lưu trong MySQL."""
    st.session_state.pop("match_result", None)
    for key in ("analysis_snapshot", "analysis_owner", "analysis_saved_id", "analysis_save_error"):
        st.session_state.pop(key, None)


st.session_state.setdefault("cv_source", None)
st.session_state.setdefault("cv_parsed", None)
st.session_state.setdefault("cv_parse_error", None)
st.session_state.setdefault("cv_preview", "")



st.title(":material/description: CV Screening")
st.write("Evaluate your CV against a Job Description.")

st.divider()

col1, col2 = st.columns(2)

with col1:
    st.subheader("Upload Your CV")
    cv_file = st.file_uploader(
        "Choose your CV (PDF, image or DOCX)", type=["pdf", "png", "jpg", "jpeg", "webp", "docx"],
        key="cv_upload", on_change=clear_analysis,
    )

with col2:
    st.subheader("Job Description")
    jd_text = st.text_area(
        "Paste the Job Description here",
        height=250,
        placeholder="Enter the job description...",
        key="jd_text",
        on_change=clear_analysis,
    )

# So mã băm để chỉ đọc lại file khi nội dung thay đổi, kể cả khi tên file không đổi.
source = (cv_file.name, sha256(cv_file.getvalue()).hexdigest()) if cv_file is not None else None
if source != st.session_state["cv_source"]:
    clear_analysis()
    st.session_state["cv_source"] = source
    st.session_state["cv_parsed"] = None
    st.session_state["cv_parse_error"] = None
    st.session_state["cv_preview"] = ""
    if cv_file is not None:
        try:
            with st.spinner("Reading CV..."):
                parsed = read_cv(cv_file.name, cv_file.getvalue())
            st.session_state["cv_parsed"] = parsed
            st.session_state["cv_preview"] = parsed["text"]
        except ParseError as exc:
            st.session_state["cv_parse_error"] = str(exc)

if st.session_state["cv_parse_error"]:
    st.error(st.session_state["cv_parse_error"])

cv_text = ""
if st.session_state["cv_parsed"] is not None:
    st.subheader("Review CV content")
    for warning in st.session_state["cv_parsed"]["warnings"]:
        st.warning(warning)
    cv_text = st.text_area(
        "Extracted CV text",
        key="cv_preview",
        height=300,
        help="Correct missing text or reading order here. Analysis uses this edited content.",
        on_change=clear_analysis,
    )
    st.caption(f"{len(cv_text):,} characters · Check this content before analyzing.")

st.divider()

st.subheader("Analysis Settings")

job_position = st.text_input(
    "Job Position",
    placeholder="e.g. Python Developer", key="job_position", on_change=clear_analysis,
    max_chars=255,
)

company = st.text_input(
    "Company Name",
    placeholder="Enter company name...", key="company", on_change=clear_analysis,
    max_chars=255,
)

st.caption("For best results, enter one job requirement per line.")

if st.button("Analyze", width="stretch", key="analyze_cv"):
    clear_analysis()
    if cv_file is None or not jd_text.strip():
        st.warning("Upload a CV and enter the job description.")
    elif st.session_state["cv_parsed"] is None:
        st.warning("Upload a readable PDF or DOCX before analyzing.")
    else:
        cv_text = clean_text(cv_text)
        if not cv_text:
            st.warning("The CV preview is empty. Paste its content before analyzing.")
        else:
            st.session_state["cv_parsed"]["text"] = cv_text
            st.session_state["cv_parsed"]["sections"] = split_sections(cv_text)
            try:
                with st.spinner("Analyzing CV..."):
                    st.session_state["match_result"] = match_cv_jd(
                        cv_text, jd_text, load_matching_model()
                    )
            except (OSError, RuntimeError, ValueError):
                st.error("Analysis failed. Check the input and model availability.")
            else:
                # Chỉ lưu sau khi matching thành công; lưu đúng chữ đã sửa trong ô xem trước.
                record_analysis(
                    cv_text, jd_text, cv_file.name, st.session_state["cv_parsed"]["file_type"],
                    job_position, company, st.session_state["match_result"],
                )
                st.success("Analysis complete.")
                st.page_link("app_pages/cv_analysis.py", label="View CV Analysis →")

if st.session_state.get("match_result") is not None:
    render_save_status()
