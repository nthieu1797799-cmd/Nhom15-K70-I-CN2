
import streamlit as st
from pathlib import Path

# Load CSS
css_path = Path(__file__).resolve().parents[1] / "assets" / "style.css"

with open(css_path, "r", encoding="utf-8") as f:
    st.markdown(
        f"<style>{f.read()}</style>",
        unsafe_allow_html=True
    )

st.title(":material/description: CV Screening")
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

st.button("🚀 Analyze CV", use_container_width=True)

st.caption("Analysis functionality is coming soon.")
