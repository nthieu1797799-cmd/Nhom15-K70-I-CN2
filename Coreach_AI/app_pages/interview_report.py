"""Trang báo cáo phỏng vấn (P1): tổng hợp rubric 0-4, khung STAR (20-20-35-25) và xuất Markdown (SC-07)."""

from uuid import uuid4

import pandas as pd
import streamlit as st

from utils.interview import (
    RUBRIC_LABELS_VI,
    calculate_final_score,
    grade_turn_star,
    retry_ungraded_turns,
    summarize_interview_report,
)
from utils.star_evaluator import (
    MAX_SCORES,
    build_star_chart_data,
    build_star_rows,
    export_report_json,
    export_report_markdown,
    get_score_band,
    summarize_interview_star,
)

st.title(":material/assessment: Báo cáo phỏng vấn ")
st.write("Tổng hợp kết quả các lượt phỏng vấn đã đánh giá trong phiên hiện tại (không làm thay đổi điểm CV–JD).")

st.divider()

history = st.session_state.get("interview_history", [])
summary = summarize_interview_report(history)
star_summary = summarize_interview_star(history)

if not summary.get("has_data"):
    st.info(
        "Chưa có lượt phỏng vấn nào được đánh giá trong phiên này. Hãy hoàn thành ít nhất một lượt trả lời ở trang Phỏng vấn thử để xem báo cáo thật.",
        title="Chưa có dữ liệu phỏng vấn",
    )
    st.page_link("app_pages/mock_interview.py", label="Bắt đầu Phỏng vấn thử →", icon=":material/mic:")

    st.divider()
    with st.expander("Chấm nhanh một câu trả lời theo STAR (20–20–35–25)", expanded=False):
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
                    star_04 = min(4, max(0, int(round(star_res["total_score"] / 25.0))))
                    st.session_state.setdefault("interview_history", []).append({
                        "turn_id": str(uuid4())[:8],
                        "question": q_text.strip(),
                        "question_type": "behavioral",
                        "answer": q_ans.strip(),
                        "evidence_quote": q_ans.strip()[:220],
                        "rubric": {
                            "technical_accuracy": None,
                            "clarity": star_04,
                            "example_quality": star_04,
                            "star_method": star_04,
                        },
                        "feedback": star_res["feedback"],
                        "source": "llm",
                        "skill_gap": q_skill.strip(),
                        "star": star_res,
                    })
                    st.rerun()
    st.stop()

scores = summary["criteria_scores"]
c1, c2 = st.columns(2)
c1.metric("Số lượt đã chấm", str(summary["turn_count"]), border=True, height="stretch")
c2.metric("Điểm tổng hợp", f"{summary['overall_score']:.1f}/100", border=True, height="stretch")

c3, c4 = st.columns(2)
c3.metric(
    "Chuyên môn",
    f"{scores['technical_accuracy']:.1f}/100" if scores["technical_accuracy"] is not None else "N/A",
    border=True,
    height="stretch",
)
c4.metric(
    "STAR (câu hành vi)",
    f"{scores['star_method']:.1f}/100" if scores["star_method"] is not None else "N/A",
    border=True,
    height="stretch",
)

st.divider()
st.subheader("Chi tiết theo tiêu chí rubric")
if st.session_state.get("interview_fullscreen_required"):
    exits = (
        st.session_state.get("completed_fullscreen_exit_count", 0)
        if st.session_state.get("interview_ended")
        else st.session_state.get("fullscreen_exit_count", 0)
    )
    st.metric("Điểm mô phỏng sau điều chỉnh DVS", f"{calculate_final_score(summary['overall_score'], exits):g}/100")
    st.caption(f"Số lần thoát toàn màn hình: {exits}. Điểm tổng hợp chuyên môn phía trên không bị thay đổi.")

for key, label in RUBRIC_LABELS_VI.items():
    val = scores.get(key)
    st.write(f"- **{label}:** {f'{val:.1f}/100' if val is not None else 'N/A (chưa có câu hỏi hành vi)'}")

st.divider()
st.subheader("Phân tích chi tiết theo khung STAR (20–20–35–25)")

if any(item.get("star") is None for item in history):
    st.caption("Một số lượt chưa có điểm STAR chi tiết (câu kỹ thuật hoặc chưa gọi API STAR).")
    if st.button("Chấm bổ sung điểm STAR", key="retry_star"):
        if retry_ungraded_turns() > 0:
            st.rerun()
        else:
            st.warning("Chưa gọi được API chấm STAR. Kiểm tra khóa OPENAI_API_KEY trong .env.")

if star_summary["evaluated_turns"] > 0:
    sc1, sc2, sc3 = st.columns(3)
    band_label = get_score_band(star_summary["overall_score"])
    sc1.metric("Điểm tổng kết STAR", f"{star_summary['overall_score']:g}/100", band_label, border=True, height="stretch")
    sc2.metric("Giao tiếp & Trình bày", f"{star_summary['communication_score']:g}/100", border=True, height="stretch")
    sc3.metric("Phương pháp STAR", f"{star_summary['star_score']:g}/100", border=True, height="stretch")

    avg = star_summary["averages"]
    s_col, t_col, a_col, r_col = st.columns(4)
    s_col.metric("Situation", f"{avg['situation']:g}/{MAX_SCORES['situation']}")
    t_col.metric("Task", f"{avg['task']:g}/{MAX_SCORES['task']}")
    a_col.metric("Action", f"{avg['action']:g}/{MAX_SCORES['action']}")
    r_col.metric("Result", f"{avg['result']:g}/{MAX_SCORES['result']}")

    st.caption("Tỷ lệ hoàn thành trung bình theo từng thành phần STAR (%)")
    st.bar_chart(build_star_chart_data(avg))

    job_pos = st.session_state.get("interview_job_position", "Ứng viên")
    dl_col1, dl_col2 = st.columns(2)
    with dl_col1:
        st.download_button(
            "Tải báo cáo phỏng vấn (.md)",
            data=export_report_markdown(history, star_summary, job_pos),
            file_name="bao_cao_phong_van.md",
            mime="text/markdown",
            key="download_interview_md",
            width="stretch",
        )
    with dl_col2:
        st.download_button(
            "Tải báo cáo dữ liệu (.json)",
            data=export_report_json(history, star_summary, job_pos),
            file_name="bao_cao_phong_van.json",
            mime="application/json",
            key="download_interview_json",
            width="stretch",
        )

st.divider()
st.subheader("Chi tiết từng lượt trong phiên")
for idx, item in enumerate(history, start=1):
    star = item.get("star")
    star_label = f" · STAR {star['total_score']:g}/100" if star else ""
    with st.expander(f"Lượt {idx} (`{item.get('turn_id', '—')}`{star_label}) — {item.get('question', '')[:80]}"):
        if item.get("skill_gap"):
            st.caption(f"Kỹ năng trọng tâm: {item['skill_gap']}")
        st.write(f"**Câu hỏi:** {item.get('question', '')}")
        st.write(f"**Dẫn chứng câu trả lời:** {item.get('evidence_quote') or item.get('answer', '')}")
        st.write(f"**Nhận xét:** {item.get('feedback', '')}")
        if star:
            if star.get("is_off_topic"):
                st.warning("Câu trả lời bị đánh giá lạc đề (giới hạn tối đa 20/100).")
            st.dataframe(
                pd.DataFrame(build_star_rows(star)),
                hide_index=True,
                alt=f"Bảng phân tích STAR cho lượt phỏng vấn {idx}",
            )
            if star.get("sample_answer"):
                st.markdown("**Gợi ý diễn đạt lại theo STAR:**")
                st.info(star["sample_answer"])

st.divider()
st.subheader("Kế hoạch luyện tập")
combined_plan = list(dict.fromkeys(summary.get("practice_plan", []) + star_summary.get("suggestions", [])))
for tip in combined_plan:
    st.write(f"- {tip}")

st.subheader("Giới hạn báo cáo")
for lim in summary.get("limitations", []):
    st.caption(f"- {lim}")

with st.expander("Chấm nhanh một câu trả lời theo STAR (20–20–35–25)", expanded=False):
    q_skill = st.text_input("Kỹ năng cần kiểm tra", value=st.session_state.get("job_position", "Python"), key="q_skill_main")
    q_text = st.text_input("Câu hỏi phỏng vấn", placeholder="VD: Kể về một lần bạn xử lý lỗi hiệu năng...", key="q_text_main")
    q_ans = st.text_area("Câu trả lời của bạn", height=120, key="q_ans_main")
    if st.button("Chấm điểm STAR", key="run_quick_star_main"):
        if not q_text.strip() or not q_ans.strip():
            st.warning("Hãy nhập đủ câu hỏi và câu trả lời.")
        else:
            star_res = grade_turn_star(q_text, q_ans, q_skill)
            if star_res is None:
                st.error("Không gọi được API chấm điểm. Hãy kiểm tra khóa OPENAI_API_KEY.")
            else:
                star_04 = min(4, max(0, int(round(star_res["total_score"] / 25.0))))
                st.session_state.setdefault("interview_history", []).append({
                    "turn_id": str(uuid4())[:8],
                    "question": q_text.strip(),
                    "question_type": "behavioral",
                    "answer": q_ans.strip(),
                    "evidence_quote": q_ans.strip()[:220],
                    "rubric": {
                        "technical_accuracy": None,
                        "clarity": star_04,
                        "example_quality": star_04,
                        "star_method": star_04,
                    },
                    "feedback": star_res["feedback"],
                    "source": "llm",
                    "skill_gap": q_skill.strip(),
                    "star": star_res,
                })
                st.rerun()

st.page_link("app_pages/mock_interview.py", label="← Quay lại Phỏng vấn thử")
