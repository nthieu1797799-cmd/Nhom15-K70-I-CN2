"""Trang báo cáo kết quả phỏng vấn theo khung STAR và gợi ý cải thiện."""
import streamlit as st

from utils.interview import retry_ungraded_turns
from utils.star_evaluator import MAX_SCORES, build_star_rows, summarize_interview_star

history = st.session_state.get("interview_history", [])
summary = summarize_interview_star(history)

st.title(":material/assessment: Interview Report")
st.write("Review your mock interview performance.")

st.divider()

col1, col2, col3 = st.columns(3)
col1.metric("Overall Score", f"{summary['overall_score']:g}/100")
col2.metric("Communication", f"{summary['communication_score']:g}/100")
col3.metric("STAR Method", f"{summary['star_score']:g}/100")

st.divider()

st.subheader("Performance Evaluation")

if any(item.get("star") is None for item in history):
    st.warning("Một số câu trả lời chưa chấm được điểm STAR do lỗi kết nối API.")
    if st.button("Chấm lại điểm STAR", key="retry_star"):
        if retry_ungraded_turns() > 0:
            st.rerun()

if summary["evaluated_turns"] > 0:
    avg = summary["averages"]
    s_col, t_col, a_col, r_col = st.columns(4)
    s_col.metric("Situation", f"{avg['situation']:g}/{MAX_SCORES['situation']}")
    t_col.metric("Task", f"{avg['task']:g}/{MAX_SCORES['task']}")
    a_col.metric("Action", f"{avg['action']:g}/{MAX_SCORES['action']}")
    r_col.metric("Result", f"{avg['result']:g}/{MAX_SCORES['result']}")

    for idx, item in enumerate(history):
        star = item.get("star")
        score_text = f"{star['total_score']:g}/100" if star else "Chưa chấm"
        with st.expander(f"Câu {idx + 1} · Điểm STAR: {score_text}", expanded=(idx == 0)):
            st.write("**Câu hỏi:**", item["question"])
            st.write("**Câu trả lời:**", item["answer"])
            if star:
                if star["is_off_topic"]:
                    st.warning("Câu trả lời bị đánh giá lạc đề (giới hạn tối đa 20/100).")
                st.dataframe(build_star_rows(star), hide_index=True)
                if star.get("sample_answer"):
                    st.markdown("**Gợi ý cách diễn đạt lại theo STAR:**")
                    st.info(star["sample_answer"])
elif not history:
    st.info("Chưa có dữ liệu phỏng vấn trong phiên. Hãy thực hiện phỏng vấn thử trước.")
    st.page_link("app_pages/mock_interview.py", label="Go to Mock Interview →")

st.subheader("AI Feedback")

if history:
    for idx, item in enumerate(history):
        st.markdown(f"**Lượt {idx + 1}:** {item['feedback']}")
else:
    st.write("Detailed feedback and recommendations will be displayed here.")

st.divider()

st.subheader("Improvement Plan")

if summary["suggestions"]:
    for line in summary["suggestions"]:
        st.markdown(f"- {line}")
else:
    st.info("Your personalized improvement plan will appear here.")
