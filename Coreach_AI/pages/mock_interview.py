
import streamlit as st
from pathlib import Path
import os
from openai import OpenAI
import speech_recognition as sr #Xử lí nhận dạng giọng nói
import io #Xử lí dữ liệu âm thanh
from gtts import gTTS

MAX_QUESTIONS = 5

robot_ear = sr.Recognizer() #Tạo một đối tượng Recognizer để nhận dạng giọng nói
def recognize_speech(audio_file):
    if audio_file is None:
        return ""

    audio_bytes = audio_file.getvalue() #chuyển dữ liệu file audio sang dạng bytes
    with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
        audio = robot_ear.record(source)
    try:
        you = robot_ear.recognize_google(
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
    return OpenAI()

#Hàm này có tham số prompt là nội dung mà ta muốn gửi đến AI để nó trả lời.
def generate_ai_response(prompt, max_output_tokens=300):
    client = get_openai_client()

    response = client.responses.create(
        model="gpt-6-luna",
        input=prompt,
        max_output_tokens=max_output_tokens
    )
    return response.output_text

def generate_speech(text):
    tts = gTTS(text=text, lang="vi")

    audio_buffer = io.BytesIO()
    tts.write_to_fp(audio_buffer)
    audio_buffer.seek(0)

    return audio_buffer

def generate_interview_prompt(job_position, difficulty, current_question, user_answer, interview_history, is_last_question):
    history_text = ""
    for i, item in enumerate(interview_history):
        history_text += f"""
        Lượt phỏng vấn {i + 1}:
        Câu hỏi: {item["question"]}
        Câu trả lời: {item["answer"]}
        Đánh giá của AI: {item["feedback"]}
        """

    if is_last_question:
        next_question_instruction = "Đây là câu hỏi cuối cùng. Không tạo câu hỏi tiếp theo."
        output_format = """
        PHAN_HOI:
        [Đánh giá câu trả lời, điểm tốt và điểm cần cải thiện]
        """
    else:
        next_question_instruction = "Đưa ra một câu hỏi phỏng vấn tiếp theo phù hợp với vị trí tuyển dụng."
        output_format = """
        PHAN_HOI:
        [Đánh giá câu trả lời, điểm tốt và điểm cần cải thiện]

        CAU_HOI_TIEP_THEO:
        [Một câu hỏi phỏng vấn tiếp theo]
        """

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
    3. {next_question_instruction}

    Hãy trả lời bằng tiếng Việt và tuân thủ chính xác định dạng sau:

    {output_format}
    """
    return prompt

def extract_feedback_and_question(response):
    parts = response.split("CAU_HOI_TIEP_THEO:", 1)

    feedback = parts[0].replace("PHAN_HOI:", "").strip()

    if len(parts) > 1:
        next_question = parts[1].strip()
    else:
        next_question = ""

    return feedback, next_question

def generate_first_question(job_position, difficulty):
    prompt = f"""
    Bạn là một nhà tuyển dụng đang thực hiện phỏng vấn
    cho vị trí {job_position}.

    Độ khó của buổi phỏng vấn: {difficulty}.

    Hãy đưa ra câu hỏi phỏng vấn đầu tiên phù hợp
    với vị trí và độ khó đã chọn.

    Chỉ đưa ra một câu hỏi.
    Không đánh giá câu trả lời.
    Hãy trả lời bằng tiếng Việt.
    """

    return generate_ai_response(prompt)

def generate_final_evaluation(job_position, difficulty, interview_history):
    history_text = ""

    for i, item in enumerate(interview_history):
        history_text += f"""
        Lượt phỏng vấn {i + 1}:
        Câu hỏi: {item["question"]}
        Câu trả lời: {item["answer"]}
        Đánh giá của AI: {item["feedback"]}
        """

    prompt = f"""
    Bạn là một nhà tuyển dụng chuyên nghiệp.

    Hãy tổng kết và đánh giá toàn bộ buổi phỏng vấn
    của ứng viên cho vị trí {job_position}.

    Độ khó của buổi phỏng vấn: {difficulty}.

    Dưới đây là toàn bộ lịch sử phỏng vấn:
    {history_text}

    Hãy đánh giá dựa trên cả 5 câu trả lời và các phản hồi
    trước đó của AI.

    Hãy đưa ra kết quả theo định dạng sau:

    ĐIEM_SO:
    [Chấm điểm ứng viên trên thang điểm 10]

    DANH_GIA_TONG_QUAN:
    [Nhận xét tổng quan về năng lực và mức độ phù hợp
    của ứng viên với vị trí tuyển dụng]

    DIEM_MANH:
    [Những điểm mạnh nổi bật của ứng viên]

    DIEM_CAN_CAI_THIEN:
    [Những kiến thức và kỹ năng ứng viên cần cải thiện]

    LOI_KHUYEN:
    [Những lời khuyên cụ thể giúp ứng viên chuẩn bị
    tốt hơn cho các buổi phỏng vấn thực tế]

    Hãy trả lời bằng tiếng Việt.
    Đánh giá khách quan, dựa trên câu trả lời thực tế.
    Không tự suy đoán những năng lực mà ứng viên chưa thể hiện.
    """

    return generate_ai_response(prompt, max_output_tokens=600)

def start_interview(job_position, difficulty):
    question = generate_first_question(job_position, difficulty)

    st.session_state.current_question = question
    st.session_state.interview_history = []
    st.session_state.warning_message = ""
    st.session_state.interview_ended = False
    st.session_state.final_evaluation = ""

def end_interview():
    st.session_state.interview_ended = True
    st.session_state.current_question = ""
    st.session_state.user_answer = ""
    st.session_state.warning_message = ""

def next_question(job_position, difficulty):
    user_answer = st.session_state.user_answer
    current_question = st.session_state.current_question

    if user_answer.strip() and current_question:
        st.session_state.warning_message = ""

        is_last_question = len(st.session_state.interview_history) + 1 >= MAX_QUESTIONS

        prompt = generate_interview_prompt(
            job_position,
            difficulty,
            current_question,
            user_answer,
            st.session_state.interview_history,
            is_last_question
        )

        response = generate_ai_response(prompt)

        feedback, next_question_text = extract_feedback_and_question(response)

        if is_last_question:
            next_question_text = ""

        st.session_state.interview_history.append({
            "question": current_question,
            "answer": user_answer,
            "feedback": feedback
        })

        st.session_state.user_answer = ""

        if is_last_question:
            st.session_state.final_evaluation = generate_final_evaluation(
                job_position,
                difficulty,
                st.session_state.interview_history
            )

            st.session_state.interview_ended = True
            st.session_state.current_question = ""
        else:
            st.session_state.current_question = next_question_text
    else:
        st.session_state.warning_message = "Bạn hãy trả lời câu hỏi trước nhé!"

# Load CSS
css_path = Path(__file__).resolve().parents[1] / "assets" / "style.css"

with open(css_path, "r", encoding="utf-8") as f:
    st.markdown(
        f"<style>{f.read()}</style>",
        unsafe_allow_html=True
    )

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
if "final_evaluation" not in st.session_state:
    st.session_state.final_evaluation = ""
    
st.title("🎙️ Mock Interview")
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

st.divider()

st.subheader("Interview Room")

progress = len(st.session_state.interview_history) / MAX_QUESTIONS #thanh tiến trình

st.write("### 📊 Interview Progress")

st.progress(
    progress,
    text=f"{len(st.session_state.interview_history)}/{MAX_QUESTIONS} câu hỏi đã hoàn thành"
)

with st.container(border=True):
    st.markdown("### 🤖 AI Interviewer")
    if st.button("🚀 Start Interview", use_container_width=True):
        start_interview(job_position, difficulty)

    if st.session_state.current_question and not st.session_state.interview_ended:
        if st.button("🛑 End Interview", use_container_width=True):
            end_interview()
            
    if st.session_state.interview_ended:
        st.success("Buổi phỏng vấn đã kết thúc! Cảm ơn bạn đã tham gia.")
    elif st.session_state.current_question:
        st.info(st.session_state.current_question)
    else:
        st.info("Hello! Welcome to your mock interview. Are you ready?")
    audio_file = st.audio_input(
        "🎙️ Start Recording",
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
        latest_feedback = st.session_state.interview_history[-1]["feedback"]

        st.write("### 🤖 AI Interviewer")
        st.write(latest_feedback)

        audio_response = generate_speech(latest_feedback)
        st.audio(audio_response, format="audio/mp3")
    
    if st.session_state.warning_message:
        st.warning(st.session_state.warning_message)


st.divider()

if st.session_state.interview_ended and len(st.session_state.interview_history) == MAX_QUESTIONS:
    st.divider()

    st.subheader("🏆 Final Interview Evaluation")

    st.markdown(st.session_state.final_evaluation)

st.subheader("📜 Interview History")

for i, item in enumerate(st.session_state.interview_history):
    with st.expander(f"Lượt phỏng vấn {i + 1}"):
        st.write("**Câu hỏi của AI:**")
        st.write(item["question"])

        st.write("**Câu trả lời của bạn:**")
        st.write(item["answer"])

        st.write("**Phản hồi của AI:**")
        st.write(item["feedback"])
