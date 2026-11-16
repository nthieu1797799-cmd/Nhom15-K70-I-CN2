
import streamlit as st
from pathlib import Path

# Load CSS
css_path = Path(__file__).resolve().parents[1] / "assets" / "style.css"

with open(css_path, "r", encoding="utf-8") as f:
    st.markdown(
        f"<style>{f.read()}</style>",
        unsafe_allow_html=True
    )

st.title(":material/search: CV Analysis")
st.write("Review your CV evaluation and improvement suggestions.")

st.divider()

st.subheader("CV Match Score")

col1, col2, col3 = st.columns(3)

col1.metric("Overall Match", "0%")
col2.metric("Skills Match", "0%")
col3.metric("Experience Match", "0%")

st.divider()

st.subheader("Skills Evaluation")

col1, col2 = st.columns(2)

with col1:
    st.markdown("#### ✅ Matched Skills")
    st.info("No data available yet.")

with col2:
    st.markdown("#### ⚠️ Missing Skills")
    st.warning("No data available yet.")

st.divider()

st.subheader("CV Improvement Suggestions")

st.info("Your CV improvement suggestions will appear here.")
