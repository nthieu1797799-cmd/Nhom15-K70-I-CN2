"""Trang báo cáo kết quả phỏng vấn theo khung STAR và gợi ý cải thiện."""
import streamlit as st

from utils.interview import grade_turn_star, retry_ungraded_turns
from utils.star_evaluator import (
    MAX_SCORES, build_star_chart_data, build_star_rows,
    export_report_json, export_report_markdown, get_score_band, summarize_interview_star,
)

history = st.session_state.get("interview_history", [])
summary = summarize_interview_star(history)

st.title(":material/assessment: Interview Report")
st.write("Review your mock interview performance.")

st.divider()

col1, col2, col3 = st.columns(3)
band_label = get_score_band(summary["overall_score"]) if summary["evaluated_turns"] > 0 else None
col1.metric("Overall Score", f"{summary['overall_score']:g}/100", band_label)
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

    st.caption("Tỷ lệ hoàn thành trung bình theo từng thành phần STAR (%)")
    st.bar_chart(build_star_chart_data(avg))

    for idx, item in enumerate(history):
        star = item.get("star")
        score_text = f"{star['total_score']:g}/100" if star else "Chưa chấm"
        with st.expander(f"Câu {idx + 1} · Điểm STAR: {score_text}", expanded=(idx == 0)):
            if item.get("skill_gap"):
                st.caption(f"Kỹ năng trọng tâm: {item['skill_gap']}")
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

if summary["evaluated_turns"] > 0:
    job_pos = st.session_state.get("interview_job_position", "Ứng viên")
    dl_col1, dl_col2 = st.columns(2)
    with dl_col1:
        st.download_button(
            "Tải báo cáo phỏng vấn (.md)",
            data=export_report_markdown(history, summary, job_pos),
            file_name="bao_cao_phong_van.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with dl_col2:
        st.download_button(
            "Tải báo cáo dữ liệu (.json)",
            data=export_report_json(history, summary, job_pos),
            file_name="bao_cao_phong_van.json",
            mime="application/json",
            use_container_width=True,
        )

st.divider()

with st.expander("Chấm nhanh một câu trả lời theo STAR", expanded=(not history)):
    q_skill = st.text_input("Kỹ năng cần kiểm tra", value=st.session_state.get("job_position", "Python"), key="q_skill")
    q_text = st.text_input("Câu hỏi phỏng vấn", placeholder="VD: Kể về một lần bạn xử lý lỗi hiệu năng...", key="q_text")
    q_ans = st.text_area("Câu trả lời của bạn", height=120, key="q_ans")
    if st.button("Chấm điểm STAR", key="run_quick_star"):
        if not q_text.strip() or not q_ans.strip():
            st.warning("Hãy nhập đủ câu hỏi và câu trả lời.")
        else:
            star_res = grade_turn_star(q_text, q_ans, q_skill)
            if star_res is None:
                st.error("Không gọi được API chấm điểm. Hãy kiểm tra khóa OPENAI_API_KEY.")
            else:
                st.session_state.setdefault("interview_history", []).append({
                    "question": q_text.strip(),
                    "answer": q_ans.strip(),
                    "feedback": star_res["feedback"],
                    "skill_gap": q_skill.strip(),
                    "star": star_res,
                })
                st.rerun()
