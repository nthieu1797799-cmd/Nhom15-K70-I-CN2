
import streamlit as st
from pathlib import Path

# Load CSS
css_path = Path(__file__).resolve().parents[1] / "assets" / "style.css"

with open(css_path, "r", encoding="utf-8") as f:
    st.markdown(
        f"<style>{f.read()}</style>",
        unsafe_allow_html=True
    )

st.title("🎙️ Mock Interview")
st.write("Practice your interview skills with an AI interviewer.")

st.divider()

col1, col2 = st.columns(2)

with col1:
    job_position = st.selectbox(
        "Select Job Position",
        ["Python Developer", "Data Analyst", "Frontend Developer", "Other"]
    )

with col2:
    difficulty = st.selectbox(
        "Interview Difficulty",
        ["Beginner", "Intermediate", "Advanced"]
    )

st.divider()

st.subheader("Interview Room")

with st.container(border=True):
    st.markdown("### 🤖 AI Interviewer")
    st.info("Hello! Welcome to your mock interview. Are you ready?")

    st.text_area(
        "Your Answer",
        placeholder="Your answer will appear here...",
        height=150
    )

    col1, col2 = st.columns(2)

    with col1:
        st.button("🎙️ Start Recording", use_container_width=True)

    with col2:
        st.button("➡️ Next Question", use_container_width=True)

st.caption("Voice recording and AI interview features are coming soon.")
