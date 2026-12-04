"""Trang tổng quan: trạng thái lần phân tích CV và phiên phỏng vấn hiện tại trong session (SC-01)."""

import pandas as pd
import streamlit as st

from utils.star_evaluator import summarize_all_interviews

result = st.session_state.get("match_result")
snapshot = st.session_state.get("analysis_snapshot")
interview_sessions, avg_interview_score, interview_rows = summarize_all_interviews(
    st.session_state.get("past_interviews", []),
    st.session_state.get("interview_history", []),
    st.session_state.get("interview_job_position", "Ứng viên"),
)

st.title(":material/home: Tổng quan")
st.write("Hệ thống đánh giá độ phù hợp CV theo mô tả công việc dựa trên bằng chứng thực tế.")

st.divider()

st.subheader("Trạng thái phiên hiện tại")

if result is None:
    st.info(
        "Chưa có kết quả phân tích CV nào trong phiên này. Tải lên hoặc dán CV cùng JD để bắt đầu.",
        title="Sẵn sàng phân tích",
    )
    st.page_link(
        "app_pages/cv_screening.py",
        label="Bắt đầu nhập CV & JD →",
        icon=":material/description:",
    )
else:
    scores = result.get("scores", {})
    mandatory = result.get("mandatory", {})
    gate_labels = {
        "pass": "Đạt điều kiện bắt buộc",
        "fail": "Chưa đạt điều kiện bắt buộc",
        "pending": "Cần làm rõ điều kiện bắt buộc",
        "not_applicable": "Không có điều kiện bắt buộc",
    }
    if scores.get("overall") is None:
        score_text = f"{scores.get('lower_bound', 0):.1f}–{scores.get('upper_bound', 0):.1f}%"
    else:
        score_text = f"{float(scores['overall']):.1f}%"

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Điểm CV hiện tại", score_text, border=True, height="stretch")
    with col2:
        st.metric("Độ phủ dữ liệu", f"{float(scores.get('coverage', 0)):.1f}%", border=True, height="stretch")
    with col3:
        gate = mandatory.get("mandatory_gate", "not_applicable")
        st.metric("Điều kiện bắt buộc", gate_labels.get(gate, gate), border=True, height="stretch")

    if snapshot:
        pos = snapshot.get("job_position") or "Chưa ghi vị trí"
        comp = snapshot.get("company") or "Chưa ghi công ty"
        st.caption(f"Bản chụp đang xem: {pos} · {comp} · Mã yêu cầu: {result.get('request_id', '')[:8]}")

if interview_sessions > 0:
    st.subheader("Phiên phỏng vấn trong lần truy cập này")
    ic1, ic2 = st.columns(2)
    ic1.metric("Số phiên phỏng vấn", str(interview_sessions), border=True, height="stretch")
    ic2.metric(
        "Điểm STAR trung bình",
        f"{avg_interview_score:g}/100" if avg_interview_score is not None else "Chưa chấm STAR",
        border=True,
        height="stretch",
    )
    if interview_rows:
        st.dataframe(
            pd.DataFrame(interview_rows),
            hide_index=True,
            alt="Danh sách các phiên phỏng vấn đã thực hiện trong phiên hiện tại",
        )

st.divider()

st.subheader("Bắt đầu nhanh")
st.write("Chọn bước làm việc trong phiên hiện tại (ứng dụng không lưu lịch sử bền vững sau khi đóng tab).")

col_left, col_right = st.columns(2)
with col_left:
    with st.container(border=True):
        st.subheader(":material/description: Nhập & Xác nhận CV/JD")
        st.write(
            "Tải file hoặc dán chữ CV và JD, chỉnh sửa bản xem trước và rà soát từng tiêu chí trước khi chấm."
        )
        st.page_link("app_pages/cv_screening.py", label="Mở trang Nhập & Xác nhận →")

    with st.container(border=True):
        st.subheader(":material/search: Kết quả Phân tích CV")
        st.write(
            "Xem điểm thành phần 50/35/15, bằng chứng trích xuất, mẫu tham khảo và tải báo cáo PDF."
        )
        st.page_link("app_pages/cv_analysis.py", label="Mở Kết quả Phân tích →")

with col_right:
    with st.container(border=True):
        st.subheader(":material/mic: Phỏng vấn thử ")
        st.write(
            "Luyện trả lời phỏng vấn theo vị trí, độ khó và bối cảnh CV–JD trong phiên hiện tại."
        )
        st.page_link("app_pages/mock_interview.py", label="Mở Phỏng vấn thử →")

    with st.container(border=True):
        st.subheader(":material/assessment: Báo cáo phỏng vấn ")
        st.write(
            "Xem tổng hợp điểm rubric 0–4, phân tích STAR (20–20–35–25) và tải báo cáo Markdown."
        )
        st.page_link("app_pages/interview_report.py", label="Mở Báo cáo phỏng vấn →")
