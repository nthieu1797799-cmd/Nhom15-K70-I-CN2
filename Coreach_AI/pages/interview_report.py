
import streamlit as st
from pathlib import Path

# Load CSS
css_path = Path(__file__).resolve().parents[1] / "assets" / "style.css"

with open(css_path, "r", encoding="utf-8") as f:
    st.markdown(
        f"<style>{f.read()}</style>",
        unsafe_allow_html=True
    )

st.title(":material/assessment: Interview Report")
st.write("Review your mock interview performance.")

st.divider()

col1, col2, col3 = st.columns(3)

col1.metric("Overall Score", "0/100")
col2.metric("Communication", "0/100")
col3.metric("STAR Method", "0/100")

st.divider()

st.subheader("Performance Evaluation")

st.info("Your interview performance analysis will appear here.")

st.subheader("AI Feedback")

st.write("Detailed feedback and recommendations will be displayed here.")

st.divider()

st.subheader("Improvement Plan")

st.info("Your personalized improvement plan will appear here.")
