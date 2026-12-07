"""Giao diện phỏng vấn thử (P1): nhập chữ/âm thanh, bối cảnh CV/JD, theo dõi toàn màn hình DVS và rubric 0-4 (SC-06)."""

from hashlib import sha256
import base64
import json
from uuid import uuid4

import streamlit as st
import streamlit.components.v1 as components

from components.audio_player import play_audio

from utils.interview import (
    MAX_QUESTIONS,
    POSITION_VALIDATION_MODEL,
    RUBRIC_LABELS_VI,
    end_interview,
    generate_speech,
    generate_next_interview_question,
    recognize_speech,
    start_interview,
    submit_interview_answer,
    validate_custom_job_position,
)
from utils.star_evaluator import extract_skill_gaps

st.session_state.setdefault("user_answer", "")
st.session_state.setdefault("interview_history", [])
st.session_state.setdefault("warning_message", "")
st.session_state.setdefault("current_question", "")
st.session_state.setdefault("interview_ended", False)
st.session_state.setdefault("interview_pending", False)

# Trạng thái phát âm thanh và điều khiển phỏng vấn
st.session_state.setdefault("interview_stage", "idle")
st.session_state.setdefault("pending_playback_id", None)
st.session_state.setdefault("last_handled_playback_id", None)
st.session_state.setdefault("playback_counter", 0)

st.session_state.setdefault("interview_context", {})
st.session_state.setdefault("is_fullscreen", False)
st.session_state.setdefault("fullscreen_exit_count", 0)
st.session_state.setdefault("fullscreen_monitor_version", 0)
st.session_state.setdefault("is_monitoring", False)
st.session_state.setdefault("last_audio_hash", None)
st.session_state.setdefault("custom_position_checked_text", None)
st.session_state.setdefault("custom_position_validation", None)

def handle_playback_finished(playback_event):
    """Xử lý khi Audio Player phát xong câu hỏi hoặc feedback."""

    if not playback_event:
        return

    playback_id = playback_event.get("playback_id")
    audio_type = playback_event.get("audio_type")

    if not playback_id:
        return

    if playback_id != st.session_state.pending_playback_id:
        return

    if playback_id == st.session_state.last_handled_playback_id:
        return

    st.session_state.last_handled_playback_id = playback_id
    st.session_state.pending_playback_id = None

    # Nếu câu hỏi đã được đọc xong: mở quyền trả lời.
    if audio_type == "question":
        st.session_state.interview_stage = "answering"

    # Nếu feedback đã được đọc xong: mới tạo câu hỏi tiếp theo.
    elif audio_type == "feedback":
        history = st.session_state.get("interview_history", [])

        if len(history) >= MAX_QUESTIONS:
            end_interview()
            return

        context = st.session_state.get("interview_context") or {}
        
        selected_position = st.session_state.get(
            "interview_position",
            "Python Developer",
        )

        # Nếu người dùng chọn Khác, lấy tên vị trí đã nhập.
        if selected_position in {"Khác", "Other"}:
            selected_position = st.session_state.get(
                "custom_interview_position",
                "",
            ).strip() or "Python Developer"

        next_question = generate_next_interview_question(
            job_position=selected_position,
            difficulty=st.session_state.get(
                "interview_difficulty",
                "Cơ bản",
            ),
            interview_history=history,
            cv_jd_context=context,
        )

        if next_question:
            st.session_state.current_question = next_question
            st.session_state.question_audio = None
            st.session_state.question_audio_text = None
            st.session_state.interview_stage = "playing_question"
        else:
            st.session_state.warning_message = (
                "Không thể tạo câu hỏi tiếp theo. Bạn có thể kết thúc buổi phỏng vấn."
            )
            st.session_state.interview_stage = "answering"

st.title(":material/mic: Phỏng vấn thử")
st.write("Luyện trả lời phỏng vấn theo vị trí và độ khó; câu trả lời được đánh giá theo rubric 0–4 và STAR trong phiên hiện tại.")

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

custom_position_valid = True
if job_position in {"Khác", "Other"}:
    st.session_state.setdefault(
        "custom_interview_position",
        st.session_state.get("job_position", ""),
    )
    custom_pos = st.text_input(
        "Nhập vị trí ứng tuyển",
        placeholder="VD: Backend Developer Intern",
        key="custom_interview_position",
        max_chars=120,
        help=f"Hệ thống tự động kiểm tra tính hợp lệ của vị trí bằng OpenAI ({POSITION_VALIDATION_MODEL}) ngay sau khi bạn nhập.",
    )
    cleaned_custom_pos = custom_pos.strip()
    if not custom_pos:
        custom_position_valid = False
        st.session_state["custom_position_checked_text"] = None
        st.session_state["custom_position_validation"] = None
        st.info("Hãy nhập tên vị trí ứng tuyển rồi nhấn Enter hoặc nhấp ra ngoài để kiểm tra.")
    elif not cleaned_custom_pos:
        custom_position_valid = False
        st.session_state["custom_position_checked_text"] = None
        st.session_state["custom_position_validation"] = None
        st.error("Vị trí ứng tuyển không hợp lệ: không được chỉ chứa khoảng trắng.")
    else:
        if st.session_state.get("custom_position_checked_text") != cleaned_custom_pos:
            with st.spinner(f"Đang kiểm tra vị trí ứng tuyển bằng AI ({POSITION_VALIDATION_MODEL})..."):
                validation = validate_custom_job_position(cleaned_custom_pos)
            st.session_state["custom_position_checked_text"] = cleaned_custom_pos
            st.session_state["custom_position_validation"] = validation
        validation = st.session_state.get("custom_position_validation") or {
            "is_valid": False,
            "reason": "Chưa xác minh được vị trí ứng tuyển.",
        }
        if validation["is_valid"]:
            custom_position_valid = True
            job_position = cleaned_custom_pos
            st.success(f"Vị trí hợp lệ: {cleaned_custom_pos} ({validation['reason']})")
        else:
            custom_position_valid = False
            st.error(f"Vị trí ứng tuyển không hợp lệ: {validation['reason']}")

use_cv_jd_context = st.checkbox(
    "Gắn ngữ cảnh JD & khoảng trống CV từ lần phân tích hiện tại (tùy chọn)",
    value=False,
    disabled=snapshot is None,
    key="interview_use_context",
    help="Khi bật, câu hỏi sẽ tập trung thêm vào các tiêu chí JD chưa đạt/chưa thấy.",
)

st.divider()
st.subheader("Phòng phỏng vấn")

skill_gaps = extract_skill_gaps(st.session_state.get("match_result"))
if skill_gaps:
    st.caption("Kỹ năng ưu tiên kiểm tra từ CV: " + " · ".join(skill_gaps[:5]))

active_interview = bool(st.session_state.current_question) and not st.session_state.interview_ended
require_fullscreen = st.checkbox(
    "Mô phỏng phỏng vấn có theo dõi toàn màn hình (DVS)",
    key="enable_fullscreen_monitor",
    disabled=active_interview,
)
if require_fullscreen:
    from components.fullscreen_monitor import render_fullscreen_monitor

    st.caption(
        "Bật toàn màn hình để bắt đầu và trả lời. Chỉ ghi số lần thoát khi trang phỏng vấn đang mở. "
        "Điểm mô phỏng giữ nguyên khi thoát 0–1 lần; giảm 30%, 50%, 70%, 100% khi thoát 2, 3, 4, từ 5 lần. "
        "Điểm chuyên môn vẫn được hiển thị riêng."
    )
    monitor = render_fullscreen_monitor(
        f"fullscreen_monitor_{st.session_state.fullscreen_monitor_version}",
        st.session_state.is_monitoring,
        exit_count=st.session_state.fullscreen_exit_count,
        is_fullscreen=st.session_state.is_fullscreen,
    )
    if monitor.is_fullscreen is not None:
        st.session_state.is_fullscreen = bool(monitor.is_fullscreen)
    if monitor.exit_count is not None and st.session_state.is_monitoring:
        st.session_state.fullscreen_exit_count = max(st.session_state.fullscreen_exit_count, int(monitor.exit_count))
    if active_interview and not st.session_state.is_fullscreen:
        st.warning("Bạn đã thoát toàn màn hình. Bật lại để tiếp tục trả lời.")

answered = len(st.session_state.interview_history)
st.progress(min(answered / MAX_QUESTIONS, 1.0), text=f"Đã trả lời {answered}/{MAX_QUESTIONS} câu hỏi")

# Chuẩn bị phát âm thanh theo trạng thái phỏng vấn
audio_to_play = None
audio_type = None

if st.session_state.interview_stage == "playing_question":
    current_question = st.session_state.current_question

    if current_question:
        if st.session_state.get("question_audio_text") != current_question:
            question_audio = generate_speech(current_question)

            st.session_state.question_audio = (
                question_audio.getvalue()
                if question_audio is not None
                else None
            )
            st.session_state.question_audio_text = current_question

        audio_to_play = st.session_state.get("question_audio")
        audio_type = "question"

elif st.session_state.interview_stage == "playing_feedback":
    history = st.session_state.get("interview_history", [])

    if history:
        latest = history[-1]

        if st.session_state.get("feedback_audio_turn") != latest.get("turn_id"):
            audio_response = generate_speech(latest.get("feedback", ""))

            st.session_state.feedback_audio = (
                audio_response.getvalue()
                if audio_response is not None
                else None
            )
            st.session_state.feedback_audio_turn = latest.get("turn_id")

        audio_to_play = st.session_state.get("feedback_audio")
        audio_type = "feedback"

# Nếu không tạo được âm thanh, tự động chuyển sang bước tiếp theo
if audio_type and not audio_to_play:
    st.session_state.warning_message = (
        "Không thể tạo âm thanh. Bạn có thể tiếp tục phỏng vấn bằng văn bản."
    )

    if not st.session_state.pending_playback_id:
        st.session_state.playback_counter += 1
        st.session_state.pending_playback_id = (
            f"{audio_type}_{uuid4()}"
        )

    handle_playback_finished({
        "playback_id": st.session_state.pending_playback_id,
        "audio_type": audio_type,
    })

    st.rerun()

# Phát âm thanh và nhận tín hiệu khi phát xong
if audio_to_play and audio_type:
    if not st.session_state.pending_playback_id:
        st.session_state.playback_counter += 1

        st.session_state.pending_playback_id = (
            f"{audio_type}_{uuid4()}"
        )

    playback_id = st.session_state.pending_playback_id

    audio_base64 = base64.b64encode(
        audio_to_play
    ).decode("utf-8")

    player_result = play_audio(
        audio_base64=audio_base64,
        playback_id=playback_id,
        audio_type=audio_type,
    )

    playback_event = player_result.playback_ended

    if playback_event:
        handle_playback_finished(playback_event)
        st.rerun()

    playback_error = player_result.playback_error

    if playback_error:
        st.session_state.warning_message = (
            "Không thể phát âm thanh. Bạn có thể tiếp tục phỏng vấn."
        )

        handle_playback_finished({
            "playback_id": playback_id,
            "audio_type": audio_type,
        })

        st.rerun()

with st.container(border=True):
    btn_col1, btn_col2 = st.columns(2)
    with btn_col1:
        st.button(
            "Bắt đầu phỏng vấn", type="primary", width="stretch", key="start_interview_btn",
            on_click=start_interview, args=(job_position, difficulty),
            kwargs={"use_cv_jd_context": use_cv_jd_context, "snapshot": snapshot, "require_fullscreen": require_fullscreen},
            disabled=(
                active_interview
                or (not custom_position_valid)
                or (require_fullscreen and not st.session_state.is_fullscreen)
            ),
        )
    with btn_col2:
        if st.session_state.current_question and not st.session_state.interview_ended:
            st.button(
                "Kết thúc phỏng vấn",
                width="stretch",
                key="end_interview_btn",
                on_click=end_interview,
            )

    if st.session_state.current_question:
        current_question = st.session_state.current_question

        st.info(current_question, title="Câu hỏi hiện tại")

        

    elif st.session_state.interview_ended:
        st.success("Buổi phỏng vấn đã kết thúc. Bạn có thể xem tổng hợp điểm rubric & STAR tại Báo cáo phỏng vấn.")
        st.page_link("app_pages/interview_report.py", label="Xem Báo cáo phỏng vấn →")
    else:
        st.info("Chọn vị trí, độ khó và bấm 'Bắt đầu phỏng vấn' để nhận câu hỏi đầu tiên.")

    active_turn = (
        bool(st.session_state.current_question)
        and not st.session_state.interview_ended
        and st.session_state.interview_stage == "answering"
        and (
            not st.session_state.get("interview_fullscreen_required")
            or st.session_state.is_fullscreen
        )
    )

    audio_file = st.audio_input(
        "Ghi âm câu trả lời (không bắt buộc)",
        disabled=not active_turn,
        key=f"interview_audio_input_{answered}",
    )
    if audio_file is not None:
        audio_hash = sha256(audio_file.getvalue()).hexdigest()
        if audio_hash != st.session_state.get("last_audio_hash"):
            st.session_state["last_audio_hash"] = audio_hash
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
            f"Mã lượt: `{latest.get('turn_id', '—')}` · Loại câu hỏi: "
            f"{'Hành vi (có STAR)' if latest.get('question_type') == 'behavioral' else 'Chuyên môn (không trừ STAR)'} · "
            f"Nguồn: {latest.get('source', 'rules')}"
        )
        rub = latest.get("rubric") or {}
        r1c1, r1c2 = st.columns(2)
        r1c1.metric(
            "Chuyên môn",
            f"{rub['technical_accuracy']}/4" if rub.get("technical_accuracy") is not None else "Chưa đánh giá (offline)",
            border=True,
        )
        r1c2.metric("Rõ ràng", f"{rub.get('clarity', 0)}/4", border=True)
        r2c1, r2c2 = st.columns(2)
        r2c1.metric("Ví dụ", f"{rub.get('example_quality', 0)}/4", border=True)
        r2c2.metric("STAR", f"{rub['star_method']}/4" if rub.get("star_method") is not None else "N/A", border=True)
        if latest.get("star"):
            st.caption(f"Điểm STAR chi tiết (20–20–35–25): {latest['star']['total_score']:g}/100")
        st.write(latest.get("feedback", ""))
        
if st.session_state.interview_history:
    st.page_link("app_pages/interview_report.py", label="Xem Báo cáo phỏng vấn →")

st.divider()
st.subheader(f"Các lượt đã trả lời trong phiên ({len(st.session_state.interview_history)})")

for i, item in enumerate(st.session_state.interview_history, start=1):
    star = item.get("star")
    star_badge = f" · STAR {star['total_score']:g}/100" if star else ""
    with st.expander(f"Lượt {i} (`{item.get('turn_id', '—')}`{star_badge}) — {item['question'][:70]}"):
        if item.get("skill_gap"):
            st.caption(f"Kỹ năng trọng tâm: {item['skill_gap']}")
        st.write(f"**Câu hỏi:** {item['question']}")
        st.write(f"**Câu trả lời của bạn:** {item['answer']}")
        st.write(f"**Phản hồi:** {item['feedback']}")
        rub = item.get("rubric") or {}
        parts = [
            f"{RUBRIC_LABELS_VI[k]}: {rub[k]}/4"
            for k in ("technical_accuracy", "clarity", "example_quality")
            if rub.get(k) is not None
        ]
        if rub.get("star_method") is not None:
            parts.append(f"STAR: {rub['star_method']}/4")
        if parts:
            st.caption(" · ".join(parts))
