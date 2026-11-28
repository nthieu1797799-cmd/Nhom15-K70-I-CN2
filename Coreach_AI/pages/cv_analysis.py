
import streamlit as st
from pathlib import Path

# Load CSS
css_path = Path(__file__).resolve().parents[1] / "assets" / "style.css"

with open(css_path, "r", encoding="utf-8") as f:
    st.markdown(
        f"<style>{f.read()}</style>",
        unsafe_allow_html=True
    )

st.title(":material/search: Analysis")
st.write("Review your CV evaluation and improvement suggestions.")

st.divider()

result = st.session_state.get("match_result")
if result is None:
    st.info("Analyze a CV on the CV Screening page to see its results.")
    st.page_link("pages/cv_screening.py", label="Go to CV Screening →")
    st.stop()

st.metric("Overall Match", f"{result['overall_score']:g}%")

status_labels = {
    "matched": "Matched",
    "partial": "Insufficient evidence",
    "missing": "Not found",
}
st.subheader("Reference CV Criteria")
st.table([
    {
        "Template CV criterion": row["criterion"],
        "Status": status_labels[row["status"]],
        "Your CV evidence": row["evidence"] or "—",
    }
    for row in result["criteria"]
])
