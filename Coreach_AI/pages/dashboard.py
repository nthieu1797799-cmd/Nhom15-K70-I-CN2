
import streamlit as st

# =================================
# DASHBOARD HEADER
# =================================

st.title("👋 Welcome to Coreach AI")

st.write(
    "Your AI-powered career development assistant."
)

st.divider()

# =================================
# OVERVIEW
# =================================

st.subheader("Overview")

col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric("CV Analyzed", "0", "Total CVs")

with col2:
    st.metric("Mock Interviews", "0", "Total sessions")

with col3:
    st.metric("Average CV Score", "0%", "Match score")

with col4:
    st.metric("Interview Score", "0/100", "Average score")

st.divider()

# =================================
# GET STARTED
# =================================

st.subheader("Get Started")

st.write("Choose a tool to start improving your career.")

col1, col2 = st.columns(2)

with col1:

    with st.container(border=True):
        st.subheader("📄 CV Screening")

        st.write(
            "Upload your CV and Job Description "
            "to evaluate your compatibility with the job."
        )

        st.page_link(
            "pages/cv_screening.py",
            label="Start CV Screening →"
        )

    with st.container(border=True):
        st.subheader("🔍 CV Analysis")

        st.write(
            "Explore your CV evaluation results "
            "and receive improvement suggestions."
        )

        st.page_link(
            "pages/cv_analysis.py",
            label="View CV Analysis →"
        )

with col2:

    with st.container(border=True):
        st.subheader("🎙️ Mock Interview")

        st.write(
            "Practice answering interview questions "
            "with an AI virtual interviewer."
        )

        st.page_link(
            "pages/mock_interview.py",
            label="Start Mock Interview →"
        )

    with st.container(border=True):
        st.subheader("📊 Interview Report")

        st.write(
            "Review your interview performance "
            "and detailed feedback."
        )

        st.page_link(
            "pages/interview_report.py",
            label="View Interview Report →"
        )

st.divider()

# =================================
# RECENT ACTIVITIES
# =================================

st.subheader("Recent Activities")

st.info(
    "No activities yet. Start by analyzing your first CV!"
)
