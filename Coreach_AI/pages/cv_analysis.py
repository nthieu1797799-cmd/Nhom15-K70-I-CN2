
import streamlit as st
from pathlib import Path

# Load CSS
css_path = Path(__file__).resolve().parents[1] / "assets" / "style.css"

with open(css_path, "r", encoding="utf-8") as f:
    st.markdown(
        f"<style>{f.read()}</style>",
        unsafe_allow_html=True
    )

st.title("🔍 CV Analysis")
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
st.subheader("Job Requirements")
st.table([
    {
        "Requirement": row["requirement"],
        "Status": status_labels[row["status"]],
        "CV Evidence": row["evidence"] or "—",
    }
    for row in result["criteria"]
])


# STAR
st.divider()
st.subheader("STAR Review")
star_result = st.session_state.get("star_result")
if star_result is None:
    st.info("The STAR review is unavailable. Run CV Screening to try again.")
else:
    st.metric("STAR Score", f"{star_result['overall']:g}/10")
    analysis = star_result["analysis"]
    st.table([
        {
            "Component": component.title(),
            "Score": f"{analysis[component]['score']}/10",
            "Evidence": analysis[component]["evidence"],
            "Suggestion": analysis[component]["suggestion"],
        }
        for component in ("situation", "task", "action", "result")
    ])
    st.markdown("**Rewritten example**")
    st.write(star_result["rewritten_example"])
    st.markdown("**Summary**")
    st.write(star_result["summary"])
