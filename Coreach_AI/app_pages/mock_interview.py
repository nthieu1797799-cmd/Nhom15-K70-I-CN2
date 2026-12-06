"""Giao diện phỏng vấn thử; xử lý API, âm thanh và chấm điểm STAR nằm ở utils/interview.py."""
import streamlit as st
from utils.interview import (
    MAX_QUESTIONS, start_interview, end_interview, next_question,
    recognize_speech, generate_speech,
)
from utils.star_evaluator import extract_skill_gaps

if "user_answer" not in st.session_state:
    st.session_state.user_answer = ""
if "interview_history" not in st.session_state:
    st.session_state.interview_history = []
if "warning_message" not in st.session_state:
    st.session_state.warning_message = ""
if "current_question" not in st.session_state:
    st.session_state.current_question = ""
if "interview_ended" not in st.session_state:
    st.session_state.interview_ended = False

st.title(":material/mic: Mock Interview")
st.write("Practice your interview skills with an AI interviewer.")

st.divider()

col1, col2 = st.columns(2)

with col1:
    job_position = st.selectbox(
        "Select Job Position",
        ["Python Developer", "Data Analyst", "Frontend Developer", "Other"]
    )

with col2:
    difficulty = st.selectbox(
        "Interview Difficulty",
        ["Beginner", "Intermediate", "Advanced"]
    )

if job_position == "Other":
    custom_pos = st.text_input(
        "Nhập vị trí ứng tuyển",
        value=st.session_state.get("job_position", ""),
        placeholder="VD: Backend Developer Intern",
    )
    if custom_pos.strip():
        job_position = custom_pos.strip()

st.divider()

st.subheader("Interview Room")
skill_gaps = extract_skill_gaps(st.session_state.get("match_result"))
if skill_gaps:
    st.caption("Kỹ năng ưu tiên kiểm tra từ CV: " + " · ".join(skill_gaps[:5]))
done_count = min(len(st.session_state.interview_history), MAX_QUESTIONS)
st.progress(done_count / MAX_QUESTIONS, text=f"Tiến độ: {done_count}/{MAX_QUESTIONS} câu hỏi")

with st.container(border=True):
    st.markdown("### 🤖 AI Interviewer")
    if st.button("🚀 Start Interview", use_container_width=True):
        start_interview(job_position, difficulty)

    if st.session_state.current_question and not st.session_state.interview_ended:
        if st.button("🛑 End Interview", use_container_width=True):
            end_interview()

    if st.session_state.current_question:
        st.info(st.session_state.current_question)
    elif st.session_state.interview_ended:
        st.success("Đã hoàn thành phiên phỏng vấn! Mở trang Interview Report để xem tổng kết điểm STAR.")
    else:
        st.info("Hello! Welcome to your mock interview. Are you ready?")

    audio_file = st.audio_input(
        ":material/mic: Start Recording",
        disabled=st.session_state.interview_ended or not st.session_state.current_question
    )

    if audio_file is not None:
        recognized_text = recognize_speech(audio_file)

        if recognized_text:
            st.session_state.user_answer = recognized_text
            st.success("Nhận dạng giọng nói thành công!")
        else:
            st.warning("Không nhận dạng được giọng nói. Hãy thử lại nhé!")

    st.text_area(
        "Your Answer",
        placeholder="Your answer will appear here...",
        height=150,
        key="user_answer",
        disabled=st.session_state.interview_ended or not st.session_state.current_question
    )
    st.button(
        "➡️ Next Question",
        use_container_width=True,
        on_click=next_question,
        args=(job_position, difficulty),
        disabled=st.session_state.interview_ended or not st.session_state.current_question
    )
    if st.session_state.interview_history:
        latest_turn = st.session_state.interview_history[-1]
        latest_feedback = latest_turn["feedback"]

        st.write("### 🤖 AI Interviewer")
        st.write(latest_feedback)
        if latest_turn.get("star"):
            st.caption(f"Điểm STAR câu vừa trả lời: {latest_turn['star']['total_score']:g}/100")

        audio_response = generate_speech(latest_feedback)
        if audio_response is not None:
            st.audio(audio_response, format="audio/mp3")

    if st.session_state.warning_message:
        st.warning(st.session_state.warning_message)

if st.session_state.interview_history:
    st.page_link("app_pages/interview_report.py", label="View Interview Report →")

st.divider()

st.subheader("📜 Interview History")

for i, item in enumerate(st.session_state.interview_history):
    star = item.get("star")
    label = f"Lượt phỏng vấn {i + 1}" + (f" ({star['total_score']:g}/100)" if star else "")
    with st.expander(label):
        if item.get("skill_gap"):
            st.caption(f"Kỹ năng trọng tâm: {item['skill_gap']}")
        st.write("**Câu hỏi của AI:**")
        st.write(item["question"])

        st.write("**Câu trả lời của bạn:**")
        st.write(item["answer"])

        st.write("**Phản hồi của AI:**")
        st.write(item["feedback"])
