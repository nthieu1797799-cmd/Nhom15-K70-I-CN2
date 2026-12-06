"""Các hàm điều phối phỏng vấn: âm thanh, prompt, gọi API và chấm điểm STAR theo phiên."""
import io
import os
import streamlit as st
from openai import OpenAI
import speech_recognition as sr
from gtts import gTTS

from utils.star_evaluator import evaluate_star, extract_skill_gaps

MAX_QUESTIONS = 5
INTERVIEW_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
robot_ear = sr.Recognizer() #Tạo một đối tượng Recognizer để nhận dạng giọng nói
def recognize_speech(audio_file):
    """Gửi âm thanh đã ghi tới dịch vụ nhận dạng Google để lấy chữ tiếng Việt; không nhận dạng được thì trả chuỗi rỗng."""
    if audio_file is None:
        return ""

    audio_bytes = audio_file.getvalue() #chuyển dữ liệu file audio sang dạng bytes
    with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
        audio = robot_ear.record(source)
    try:
        you = robot_ear.recognize_google(  # ty: ignore[missing-attribute]  # SpeechRecognition gắn phương thức lúc chạy.
            audio,
            language="vi-VN"
        )
    except sr.UnknownValueError:
        you = ""
    except sr.RequestError:
        you = ""
    return you

#Tạo và trả về một đối tượng OpenAI.
def get_openai_client():
    """Tạo đối tượng OpenAI từ thư viện SDK; khóa API được thư viện đọc từ cấu hình môi trường."""
    return OpenAI()

#Hàm này có tham số prompt là nội dung mà ta muốn gửi đến AI để nó trả lời.
def generate_ai_response(prompt):
    """Gửi prompt tới OpenAI Responses API và trả văn bản phản hồi; đây là lời gọi dịch vụ bên ngoài."""
    client = get_openai_client()

    response = client.responses.create(
        model=INTERVIEW_MODEL,
        input=prompt,
        max_output_tokens=300
    )
    return response.output_text

def generate_speech(text):
    """Gửi chữ tiếng Việt qua gTTS và trả bộ đệm âm thanh để st.audio phát; lỗi mạng trả None."""
    if not str(text or "").strip():
        return None
    try:
        tts = gTTS(text=text, lang="vi")
        audio_buffer = io.BytesIO()
        tts.write_to_fp(audio_buffer)
        audio_buffer.seek(0)
        return audio_buffer
    except Exception:
        return None

def grade_turn_star(question, answer, skill_gap):
    """Chấm điểm câu trả lời theo khung STAR; nếu lỗi kết nối API thì trả None và giữ nguyên buổi phỏng vấn."""
    try:
        return evaluate_star(question, answer, skill_gap=skill_gap, client=get_openai_client())
    except Exception:
        return None

def generate_interview_prompt(job_position, difficulty, current_question, user_answer, interview_history, skill_gap="", is_last=False):
    """Ghép vị trí, độ khó, câu hỏi, câu trả lời và lịch sử thành prompt; chỉ tạo chuỗi, chưa gọi AI."""
    history_text = ""
    for i, item in enumerate(interview_history):
        history_text += f"""
        Lượt phỏng vấn {i + 1}:
        Câu hỏi: {item["question"]}
        Câu trả lời: {item["answer"]}
        Đánh giá của AI: {item["feedback"]}
        """

    if is_last:
        next_step = "3. Đây là câu cuối cùng, không đặt câu hỏi mới mà ghi chữ KẾT THÚC ở mục CAU_HOI_TIEP_THEO."
    else:
        gap_note = f" (ưu tiên tình huống thực tế về {skill_gap})" if skill_gap else ""
        next_step = f"3. Đưa ra một câu hỏi phỏng vấn tiếp theo phù hợp với vị trí tuyển dụng{gap_note}."

    prompt = f"""
    Bạn là một nhà tuyển dụng đang thực hiện phỏng vấn cho vị trí {job_position}.

    Độ khó của buổi phỏng vấn: {difficulty}.

    Lịch sử phỏng vấn trước đó:
    {history_text}

    Câu hỏi hiện tại:
    {current_question}

    Câu trả lời của ứng viên:
    {user_answer}

    Hãy thực hiện các nhiệm vụ sau:
    1. Đánh giá mức độ phù hợp của câu trả lời với câu hỏi.
    2. Chỉ ra điểm tốt và điểm cần cải thiện.
    {next_step}

    Hãy trả lời bằng tiếng Việt và tuân thủ chính xác định dạng sau:

    PHAN_HOI:
    [Đánh giá câu trả lời, điểm tốt và điểm cần cải thiện]

    CAU_HOI_TIEP_THEO:
    [Một câu hỏi phỏng vấn tiếp theo]
    """
    return prompt

def extract_feedback_and_question(response):
    """Tách phản hồi AI theo nhãn PHAN_HOI và CAU_HOI_TIEP_THEO; trả cặp nhận xét/câu hỏi tiếp theo."""
    parts = response.split("CAU_HOI_TIEP_THEO:", 1)

    feedback = parts[0].replace("PHAN_HOI:", "").strip()

    if len(parts) > 1:
        next_question_text = parts[1].strip()
    else:
        next_question_text = ""

    return feedback, next_question_text

def generate_first_question(job_position, difficulty, skill_gap=""):
    """Tạo prompt cho câu hỏi đầu tiên rồi gọi generate_ai_response; trả câu hỏi do AI sinh."""
    gap_note = f"\n    Ưu tiên đặt câu hỏi tình huống xoay quanh kỹ năng: {skill_gap}." if skill_gap else ""
    prompt = f"""
    Bạn là một nhà tuyển dụng đang thực hiện phỏng vấn
    cho vị trí {job_position}.

    Độ khó của buổi phỏng vấn: {difficulty}.{gap_note}

    Hãy đưa ra câu hỏi phỏng vấn đầu tiên phù hợp
    với vị trí và độ khó đã chọn.

    Chỉ đưa ra một câu hỏi.
    Không đánh giá câu trả lời.
    Hãy trả lời bằng tiếng Việt.
    """

    return generate_ai_response(prompt)

def start_interview(job_position, difficulty):
    """Lưu lại lần phỏng vấn cũ (nếu có), sinh câu hỏi đầu tiên và đặt lại trạng thái buổi mới."""
    gaps = extract_skill_gaps(st.session_state.get("match_result"))
    first_gap = gaps[0] if gaps else ""
    try:
        question = generate_first_question(job_position, difficulty, skill_gap=first_gap)
    except Exception:
        st.session_state.warning_message = "Không thể kết nối AI để tạo câu hỏi. Hãy kiểm tra OPENAI_API_KEY và thử lại."
        return False

    prev_turns = st.session_state.get("interview_history", [])
    if prev_turns:
        st.session_state.setdefault("past_interviews", []).append({
            "job_position": st.session_state.get("interview_job_position", "Ứng viên"),
            "difficulty": st.session_state.get("interview_difficulty", ""),
            "turns": list(prev_turns),
        })

    st.session_state.current_question = question
    st.session_state.interview_job_position = job_position
    st.session_state.interview_difficulty = difficulty
    st.session_state.interview_history = []
    st.session_state.warning_message = ""
    st.session_state.interview_ended = False
    return True

def end_interview():
    """Đánh dấu buổi phỏng vấn kết thúc và xóa câu hỏi/câu trả lời đang nhập; không ghi MySQL."""
    st.session_state.interview_ended = True
    st.session_state.current_question = ""
    st.session_state.user_answer = ""
    st.session_state.warning_message = ""

def next_question(job_position, difficulty):
    """Lấy câu trả lời trong session, gọi AI đánh giá + chấm STAR, thêm vào lịch sử phiên và chuyển câu kế tiếp."""
    user_answer = st.session_state.user_answer
    current_question = st.session_state.current_question

    if user_answer.strip() and current_question:
        st.session_state.warning_message = ""
        gaps = extract_skill_gaps(st.session_state.get("match_result"))
        turn_idx = len(st.session_state.interview_history)
        is_last = (turn_idx + 1) >= MAX_QUESTIONS
        current_gap = gaps[turn_idx % len(gaps)] if gaps else job_position
        next_gap = gaps[(turn_idx + 1) % len(gaps)] if gaps else ""

        prompt = generate_interview_prompt(
            job_position,
            difficulty,
            current_question,
            user_answer,
            st.session_state.interview_history,
            skill_gap=next_gap,
            is_last=is_last,
        )

        try:
            response = generate_ai_response(prompt)
        except Exception:
            st.session_state.warning_message = "Không thể kết nối AI để đánh giá câu trả lời. Câu trả lời của bạn vẫn được giữ nguyên, hãy thử lại."
            return False

        feedback, next_question_text = extract_feedback_and_question(response)
        star_result = grade_turn_star(current_question, user_answer, current_gap)

        st.session_state.interview_history.append({
            "question": current_question,
            "answer": user_answer,
            "feedback": feedback,
            "skill_gap": current_gap,
            "star": star_result,
        })

        st.session_state.user_answer = ""
        if is_last:
            st.session_state.interview_ended = True
            st.session_state.current_question = ""
        else:
            st.session_state.current_question = next_question_text
        return True
    else:
        st.session_state.warning_message = "Bạn hãy trả lời câu hỏi trước nhé!"
        return False

def retry_ungraded_turns():
    """Chấm lại điểm STAR cho các câu trả lời trong phiên chưa có điểm."""
    job_pos = st.session_state.get("interview_job_position", "Ứng viên")
    updated = 0
    for item in st.session_state.get("interview_history", []):
        if item.get("star") is None:
            item["star"] = grade_turn_star(
                item["question"], item["answer"], item.get("skill_gap", job_pos)
            )
            if item["star"] is not None:
                updated += 1
    return updated
