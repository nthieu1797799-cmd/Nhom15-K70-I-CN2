"""Trang báo cáo phỏng vấn (P1): tổng hợp từ các lượt thật theo rubric 0-4, không hiện 0/100 giả khi trống (SC-07)."""

import streamlit as st

from utils.interview import RUBRIC_LABELS_VI, calculate_final_score, summarize_interview_report

st.title(":material/assessment: Báo cáo phỏng vấn (P1)")
st.write("Tổng hợp kết quả các lượt phỏng vấn đã đánh giá trong phiên hiện tại (không làm thay đổi điểm CV–JD).")

st.divider()

history = st.session_state.get("interview_history", [])
summary = summarize_interview_report(history)

if not summary.get("has_data"):
    st.info(
        "Chưa có lượt phỏng vấn nào được đánh giá trong phiên này. Hãy hoàn thành ít nhất một lượt trả lời ở trang Phỏng vấn thử để xem báo cáo thật.",
        title="Chưa có dữ liệu phỏng vấn",
    )
    st.page_link("app_pages/mock_interview.py", label="Bắt đầu Phỏng vấn thử →", icon=":material/mic:")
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
    exits = st.session_state.get("completed_fullscreen_exit_count", 0) if st.session_state.get("interview_ended") else st.session_state.get("fullscreen_exit_count", 0)
    st.metric("Điểm mô phỏng sau điều chỉnh DVS", f"{calculate_final_score(summary['overall_score'], exits):g}/100")
    st.caption(f"Số lần thoát toàn màn hình: {exits}. Điểm tổng hợp chuyên môn phía trên không bị thay đổi.")

for key, label in RUBRIC_LABELS_VI.items():
    val = scores.get(key)
    st.write(f"- **{label}:** {f'{val:.1f}/100' if val is not None else 'N/A (chưa có câu hỏi hành vi)'}")

st.subheader("Chi tiết từng lượt trong phiên")
for idx, item in enumerate(history, start=1):
    with st.expander(f"Lượt {idx} (`{item.get('turn_id', '')}`) — {item.get('question', '')[:80]}"):
        st.write(f"**Câu hỏi:** {item.get('question', '')}")
        st.write(f"**Dẫn chứng câu trả lời:** {item.get('evidence_quote') or item.get('answer', '')}")
        st.write(f"**Nhận xét:** {item.get('feedback', '')}")

st.divider()
st.subheader("Kế hoạch luyện tập")
for tip in summary.get("practice_plan", []):
    st.write(f"- {tip}")

st.subheader("Giới hạn báo cáo")
for lim in summary.get("limitations", []):
    st.caption(f"- {lim}")

st.page_link("app_pages/mock_interview.py", label="← Quay lại Phỏng vấn thử")
