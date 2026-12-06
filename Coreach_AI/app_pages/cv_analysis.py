"""Trang xem kết quả phân tích đang có trong phiên và trạng thái lưu lịch sử."""

import streamlit as st
from utils.history import render_save_status
# Thành phần nội bộ: bảng điểm mạnh, điểm cần làm rõ và gợi ý cải thiện.
from components.cv_feedback import render_cv_feedback



st.title(":material/search: CV Analysis")
st.write("Review your CV evaluation and improvement suggestions.")

st.divider()

result = st.session_state.get("match_result")
if result is None:
    st.info("Analyze a CV on the CV Screening page to see its results.")
    st.page_link("app_pages/cv_screening.py", label="Go to CV Screening →")
    st.stop()

st.metric("Overall Match", f"{result['overall_score']:g}%")
render_save_status()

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

render_cv_feedback(result)
