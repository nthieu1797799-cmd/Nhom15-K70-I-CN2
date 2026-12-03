"""Giao diện phỏng vấn thử (P1): hỗ trợ nhập chữ/âm thanh, bối cảnh CV/JD tùy chọn và rubric 0-4 (SC-06)."""

import streamlit as st

from utils.interview import (
    RUBRIC_LABELS_VI,
    end_interview,
    generate_speech,
    recognize_speech,
    start_interview,
    submit_interview_answer,
)

st.session_state.setdefault("user_answer", "")
st.session_state.setdefault("interview_history", [])
st.session_state.setdefault("warning_message", "")
st.session_state.setdefault("current_question", "")
st.session_state.setdefault("interview_ended", False)
st.session_state.setdefault("interview_pending", False)
st.session_state.setdefault("interview_context", {})

st.title(":material/mic: Phỏng vấn thử (P1)")
st.write("Luyện trả lời phỏng vấn theo vị trí và độ khó; câu trả lời được đánh giá theo rubric 0–4 trong phiên hiện tại.")

snapshot = st.session_state.get("analysis_snapshot")
st.info(
    "Nhập chữ luôn sẵn sàng ngay cả khi microphone/STT/TTS không khả dụng. "
    "Nếu dùng ghi âm hoặc phát giọng nói, âm thanh được gửi qua dịch vụ STT/TTS ngoài và không lưu vào kho mẫu.",
    title="Lưu ý âm thanh & riêng tư",
)

st.divider()

col1, col2 = st.columns(2)
with col1:
    default_pos = (snapshot or {}).get("job_position") or "Python Developer"
    pos_options = ["Python Developer", "Backend Developer", "Data Analyst", "Frontend Developer", "Khác"]
    if default_pos not in pos_options:
        pos_options.insert(0, default_pos)
    job_position = st.selectbox("Vị trí phỏng vấn", pos_options, key="interview_position")

with col2:
    difficulty = st.selectbox("Độ khó", ["Cơ bản", "Trung bình", "Nâng cao"], key="interview_difficulty")

use_cv_jd_context = st.checkbox(
    "Gắn ngữ cảnh JD & khoảng trống CV từ lần phân tích hiện tại (tùy chọn)",
    value=False,
    disabled=snapshot is None,
    key="interview_use_context",
    help="Khi bật, câu hỏi sẽ tập trung thêm vào các tiêu chí JD chưa đạt/chưa thấy.",
)

st.divider()
st.subheader("Phòng phỏng vấn")

with st.container(border=True):
    btn_col1, btn_col2 = st.columns(2)
    with btn_col1:
        if st.button("Bắt đầu phỏng vấn", type="primary", width="stretch", key="start_interview_btn"):
            start_interview(
                job_position,
                difficulty,
                use_cv_jd_context=use_cv_jd_context,
                snapshot=snapshot,
            )
    with btn_col2:
        if st.session_state.current_question and not st.session_state.interview_ended:
            if st.button("Kết thúc phỏng vấn", width="stretch", key="end_interview_btn"):
                end_interview()

    if st.session_state.current_question:
        st.info(st.session_state.current_question, title="Câu hỏi hiện tại")
    elif st.session_state.interview_ended:
        st.success("Buổi phỏng vấn đã kết thúc. Bạn có thể xem tổng hợp tại Báo cáo phỏng vấn.")
        st.page_link("app_pages/interview_report.py", label="Xem Báo cáo phỏng vấn →")
    else:
        st.info("Chọn vị trí, độ khó và bấm 'Bắt đầu phỏng vấn' để nhận câu hỏi đầu tiên.")

    active_turn = bool(st.session_state.current_question) and not st.session_state.interview_ended

    audio_file = st.audio_input(
        "Ghi âm câu trả lời (không bắt buộc)",
        disabled=not active_turn,
        key="interview_audio_input",
    )
    if audio_file is not None:
        recognized_text = recognize_speech(audio_file)
        if recognized_text:
            st.session_state.user_answer = recognized_text
            st.success("Đã chuyển giọng nói thành văn bản. Bạn có thể chỉnh sửa trước khi gửi.")
        else:
            st.warning("Chưa nhận dạng được giọng nói từ file âm thanh; bạn hãy gõ hoặc sửa trực tiếp ở ô bên dưới.")

    st.text_area(
        "Câu trả lời của bạn (nhập chữ luôn khả dụng)",
        placeholder="Nhập câu trả lời của bạn tại đây...",
        height=160,
        key="user_answer",
        disabled=not active_turn,
    )

    st.button(
        "Gửi câu trả lời & Câu tiếp theo",
        type="primary",
        width="stretch",
        on_click=submit_interview_answer,
        args=(job_position, difficulty),
        disabled=(not active_turn) or st.session_state.interview_pending,
        key="submit_interview_btn",
    )

    if st.session_state.warning_message:
        st.warning(st.session_state.warning_message)

    if st.session_state.interview_history:
        latest = st.session_state.interview_history[-1]
        st.markdown("### Đánh giá lượt gần nhất")
        st.caption(
            f"Mã lượt: `{latest['turn_id']}` · Loại câu hỏi: "
            f"{'Hành vi (có STAR)' if latest['question_type'] == 'behavioral' else 'Chuyên môn (không trừ STAR)'} · "
            f"Nguồn: {latest['source']}"
        )
        rub = latest["rubric"]
        r1c1, r1c2 = st.columns(2)
        r1c1.metric("Chuyên môn", f"{rub['technical_accuracy']}/4", border=True)
        r1c2.metric("Rõ ràng", f"{rub['clarity']}/4", border=True)
        r2c1, r2c2 = st.columns(2)
        r2c1.metric("Ví dụ", f"{rub['example_quality']}/4", border=True)
        r2c2.metric("STAR", f"{rub['star_method']}/4" if rub["star_method"] is not None else "N/A", border=True)
        st.write(latest["feedback"])

        audio_response = generate_speech(latest["feedback"])
        if audio_response is not None:
            st.audio(audio_response, format="audio/mp3")

st.divider()
st.subheader(f"Các lượt đã trả lời trong phiên ({len(st.session_state.interview_history)})")

for i, item in enumerate(st.session_state.interview_history, start=1):
    with st.expander(f"Lượt {i} (`{item['turn_id']}`) — {item['question'][:70]}"):
        st.write(f"**Câu hỏi:** {item['question']}")
        st.write(f"**Câu trả lời của bạn:** {item['answer']}")
        st.write(f"**Phản hồi:** {item['feedback']}")
        rub = item["rubric"]
        parts = [f"{RUBRIC_LABELS_VI[k]}: {rub[k]}/4" for k in ("technical_accuracy", "clarity", "example_quality") if rub.get(k) is not None]
        if rub.get("star_method") is not None:
            parts.append(f"STAR: {rub['star_method']}/4")
        st.caption(" · ".join(parts))
