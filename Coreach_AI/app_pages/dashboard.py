"""Trang tổng quan: thống kê và hoạt động phân tích gần nhất của người đang đăng nhập."""

import streamlit as st
from utils.auth import current_user_id
from utils.database import DatabaseError, history_summary, list_history
from utils.star_evaluator import summarize_all_interviews

user_id = current_user_id()
summary = None
recent = []
if user_id is not None:
    try:
        summary = history_summary(user_id)
        recent = list_history(user_id, limit=5)
    except DatabaseError as exc:
        st.warning(str(exc))

interview_sessions, avg_interview_score, interview_rows = summarize_all_interviews(
    st.session_state.get("past_interviews", []),
    st.session_state.get("interview_history", []),
    st.session_state.get("interview_job_position", "Ứng viên"),
)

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

col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric("CV Analyzed", str(summary["total"]) if summary else "—", "Total CVs")

with col2:
    st.metric("Mock Interviews", str(interview_sessions), "Total sessions")

with col3:
    st.metric("Average CV Score", f"{float(summary['average_score']):.2f}%" if summary else "—", "Match score")

with col4:
    st.metric(
        "Interview Score",
        f"{avg_interview_score:g}/100" if avg_interview_score is not None else "0/100",
        "Average score",
    )

st.divider()

# =================================
# GET STARTED
# =================================

st.subheader("Get Started")

st.write("Choose a tool to start improving your career.")

col1, col2 = st.columns(2)

with col1:

    with st.container(border=True):
        st.subheader(":material/description: CV Screening")

        st.write(
            "Upload your CV and Job Description "
            "to evaluate your compatibility with the job."
        )

        st.page_link(
            "app_pages/cv_screening.py",
            label="Start CV Screening →"
        )

    with st.container(border=True):
        st.subheader(":material/search: CV Analysis")

        st.write(
            "Explore your CV evaluation results "
            "and receive improvement suggestions."
        )

        st.page_link(
            "app_pages/cv_analysis.py",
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
            "app_pages/mock_interview.py",
            label="Start Mock Interview →"
        )

    with st.container(border=True):
        st.subheader(":material/assessment: Interview Report")

        st.write(
            "Review your interview performance "
            "and detailed feedback."
        )

        st.page_link(
            "app_pages/interview_report.py",
            label="View Interview Report →"
        )

st.divider()

# =================================
# RECENT ACTIVITIES
# =================================

st.subheader("Recent Activities")

if recent:
    st.dataframe(
        [{"ID": row["id"], "CV": row["cv_filename"], "Vị trí": row["job_position"],
          "Điểm": float(row["overall_score"])} for row in recent],
        hide_index=True,
    )
    st.page_link("app_pages/analysis_history.py", label="Xem toàn bộ lịch sử →")
elif user_id is None:
    st.info("Đăng nhập để xem thống kê và lịch sử phân tích cá nhân.")
elif summary is not None:
    st.info("Bạn chưa có lịch sử phân tích. Hãy bắt đầu bằng CV đầu tiên!")

if interview_rows:
    st.subheader("Phiên phỏng vấn trong lần truy cập này")
    st.dataframe(interview_rows, hide_index=True)
