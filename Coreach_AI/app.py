
import streamlit as st
from pathlib import Path

# =================================
# PAGE CONFIGURATION
# =================================

st.set_page_config(
    page_title="Coreach AI",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded"
)

# =================================
# LOAD CSS
# =================================

def load_css():
    css_path = Path(__file__).resolve().parent / "assets" / "style.css"

    with open(css_path, "r", encoding="utf-8") as f:
        st.markdown(
            f"<style>{f.read()}</style>",
            unsafe_allow_html=True
        )

load_css()

# =================================
# DEFINE PAGES
# =================================

dashboard = st.Page(
    "pages/dashboard.py",
    title="Dashboard",
    icon=":material/home:",
    default=True
)

cv_screening = st.Page(
    "pages/cv_screening.py",
    title="CV Screening",
    icon=":material/description:"
)

cv_analysis = st.Page(
    "pages/cv_analysis.py",
    title="CV Analysis",
    icon=":material/search:"
)

mock_interview = st.Page(
    "pages/mock_interview.py",
    title="Mock Interview",
    icon="🎙️"
)

interview_report = st.Page(
    "pages/interview_report.py",
    title="Interview Report",
    icon=":material/assessment:"
)

# =================================
# NAVIGATION
# =================================

current_page = st.navigation(
    [
        dashboard,
        cv_screening,
        cv_analysis,
        mock_interview,
        interview_report
    ],
    position="hidden"
)

# =================================
# SHARED SIDEBAR
# =================================

with st.sidebar:

    st.title("🧠 Coreach AI")
    st.caption("AI Career Assistant")

    st.divider()

    st.subheader("WORKSPACE")

    st.page_link(dashboard, label="Dashboard", icon=":material/home:")
    st.page_link(cv_screening, label="CV Screening", icon=":material/description:")
    st.page_link(cv_analysis, label="CV Analysis", icon=":material/search:")
    st.page_link(mock_interview, label="Mock Interview", icon="🎙️")
    st.page_link(interview_report, label="Interview Report", icon=":material/assessment:")

    st.divider()

    st.subheader("SETTINGS")

    st.button(
        "Settings",
        icon=":material/settings:",
        use_container_width=True
    )

    st.divider()

    st.caption("Coreach AI © 2026")

# =================================
# RUN CURRENT PAGE
# =================================

current_page.run()
