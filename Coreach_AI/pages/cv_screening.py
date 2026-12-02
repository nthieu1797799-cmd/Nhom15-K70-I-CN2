import streamlit as st
from pathlib import Path

from sentence_transformers import SentenceTransformer

from utils.ai_feedback import generate_comments
from utils.cv_database import analyze_cv, load_reference
from utils.helpers import save_cv_result
from utils.pdf_reader import PasswordProtectedError, extract_text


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

st.title(":material/description: CV Screening")
st.write("Upload your CV. The system compares it with a database of real CVs and gives you a score.")

st.divider()

st.subheader("Upload Your CV")
cv_file = st.file_uploader(
    "Choose your CV (PDF or image)",
    type=["pdf", "png", "jpg", "jpeg"]
)

if st.button("Analyze", use_container_width=True):
    if cv_file is None:
        st.warning("Please upload your CV first.")
    else:
        # 1) Read the CV (text PDF directly, scans and images with OpenAI)
        try:
            with st.spinner("Reading CV..."):
                cv_text = extract_text(cv_file.getvalue(), cv_file.name)
        except PasswordProtectedError:
            st.error("Upload a PDF without password protection.")
            st.stop()
        except Exception as e:
            st.error("The file could not be read.")
            st.caption(str(e))
            st.stop()

        if not cv_text.strip():
            st.warning("No text could be read from this file. Try a clearer image or another file.")
            st.stop()

        # 2) Compare with the database and score
        try:
            model = load_matching_model()
            with st.spinner("Comparing with the CV database..."):
                reference = load_reference(model)
                result = analyze_cv(cv_text, model, reference)
            with st.spinner("Writing comments..."):
                result["comments"] = generate_comments(result, cv_text)
        except Exception as e:
            st.error("Analysis failed. Make sure MySQL is running in XAMPP and the cv_db database exists.")
            st.caption(str(e))
            st.stop()

        save_cv_result(result, result["field"], cv_file.name)

        st.success("Analysis complete.")
        st.metric("Overall score", f"{result['total']}/100")
        st.write(f"Detected field: **{result['field']}**")
        for comment in result["comments"]:
            st.write(f"- {comment}")
        st.page_link("pages/cv_analysis.py", label="View CV Analysis →")
