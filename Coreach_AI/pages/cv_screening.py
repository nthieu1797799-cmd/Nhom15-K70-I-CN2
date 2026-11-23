
import streamlit as st
from pathlib import Path

import pymupdf
from sentence_transformers import SentenceTransformer

from utils.database import save_analysis
from utils.matching import match_cv_jd


@st.cache_resource
def load_matching_model():
    return SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

# Load CSS
css_path = Path(__file__).resolve().parents[1] / "assets" / "style.css"

with open(css_path, "r", encoding="utf-8") as f:
    st.markdown(
        f"<style>{f.read()}</style>",
        unsafe_allow_html=True
    )

st.title("📄 CV Screening")
st.write("Evaluate your CV against a Job Description.")

st.divider()

col1, col2 = st.columns(2)

with col1:
    st.subheader("Upload Your CV")
    cv_file = st.file_uploader(
        "Choose your CV (PDF)",
        type=["pdf"]
    )

with col2:
    st.subheader("Job Description")
    jd_text = st.text_area(
        "Paste the Job Description here",
        height=250,
        placeholder="Enter the job description..."
    )

st.divider()

st.subheader("Analysis Settings")

job_position = st.text_input(
    "Job Position",
    placeholder="e.g. Python Developer"
)

company = st.text_input(
    "Company Name",
    placeholder="Enter company name..."
)

st.caption("For best results, enter one job requirement per line.")

if st.button("🚀 Analyze CV", use_container_width=True):
    st.session_state.pop("match_result", None)
    if cv_file is None or not jd_text.strip():
        st.warning("Upload a CV and enter the job description.")
    else:
        try:
            with pymupdf.open(stream=cv_file.getvalue(), filetype="pdf") as document:
                if document.needs_pass:
                    st.error("Upload a PDF without password protection.")
                    st.stop()
                cv_text = "\n".join(page.get_text(sort=True) for page in document)
        except (RuntimeError, ValueError):
            st.error("The PDF could not be read.")
            st.stop()

        if not cv_text.strip():
            st.warning("The PDF contains no selectable text.")
        else:
            try:
                with st.spinner("Analyzing CV..."):
                    st.session_state["match_result"] = match_cv_jd(
                        cv_text, jd_text, load_matching_model()
                    )
            except (OSError, RuntimeError, ValueError):
                st.error("Analysis failed. Check the input and model availability.")
            else:
                st.success("Analysis complete.")
                try:
                    saved = save_analysis(
                        cv_text, jd_text, job_position, company,
                        st.session_state["match_result"],
                    )
                except ImportError:
                    st.warning("Install mysql-connector-python to save results.")
                except RuntimeError as error:
                    st.warning(f"Result could not be saved ({error}).")
                else:
                    if saved:
                        st.success("Result saved to MySQL.")
                    else:
                        st.info("Set COREACH_DB_USER and COREACH_DB_PASSWORD to save results.")
                st.page_link("pages/cv_analysis.py", label="View CV Analysis →")
