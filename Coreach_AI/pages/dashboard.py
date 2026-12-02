
import streamlit as st
from utils.helpers import get_cv_history, average_cv_score

# =================================
# DASHBOARD HEADER
# =================================

st.markdown(
    '''<h1 style="display: flex; align-items: center; gap: 0.6rem;">
        <svg xmlns="http://www.w3.org/2000/svg" width="32" height="32"
             fill="currentColor" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M8.5 9a1.5 1.5 0 1 0 0 3 1.5 1.5 0 1 0 0-3m7 0c-.83 0-1.5.67-1.5 1.5s.67 1.5 1.5 1.5 1.5-.67 1.5-1.5S16.33 9 15.5 9M12 18c4 0 5-4 5-4H7s1 4 5 4"></path>
            <path d="M12 2C6.49 2 2 6.49 2 12s4.49 10 10 10 10-4.49 10-10S17.51 2 12 2m0 18c-4.41 0-8-3.59-8-8s3.59-8 8-8 8 3.59 8 8-3.59 8-8 8"></path>
        </svg>
        <span>Welcome to Coreach AI</span>
    </h1>''',
    unsafe_allow_html=True,
)

st.write(
    "Your AI-powered career development assistant."
)

st.divider()

# =================================
# OVERVIEW
# =================================

st.subheader("Overview")

cv_history = get_cv_history()
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric("CV Analyzed", len(cv_history), "Total CVs")

with col2:
    st.metric("Mock Interviews", "0", "Total sessions")

with col3:
    st.metric("Average CV Score", f"{average_cv_score()}%", "Match score")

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
        st.subheader(":material/description: Screening")

        st.write(
            "Upload your CV and a reference CV "
            "to compare their skills and experience."
        )

        st.page_link(
            "pages/cv_screening.py",
            label="Start CV Screening →"
        )

    with st.container(border=True):
        st.subheader(":material/search: Analysis")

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
        st.subheader(":material/mic: Mock Interview")

        st.write(
            "Practice answering interview questions "
            "with an AI virtual interviewer."
        )

        st.page_link(
            "pages/mock_interview.py",
            label="Start Mock Interview →"
        )

    with st.container(border=True):
        st.subheader(":material/assessment: Interview Report")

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

if cv_history:
    for item in reversed(cv_history[-5:]):
        st.write(
            f"**{item['position']}** at {item['company']} · "
            f"{item['score']}% · {item['time']}"
        )
else:
    st.info("No activities yet. Start by analyzing your first CV!")
