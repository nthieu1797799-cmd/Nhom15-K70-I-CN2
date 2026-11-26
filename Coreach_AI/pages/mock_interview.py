
import streamlit as st
from pathlib import Path
import os
from openai import OpenAI, APIError, APIConnectionError, RateLimitError
import speech_recognition as sr #Xử lí nhận dạng giọng nói
import io #Xử lí dữ liệu âm thanh
from components.fullscreen_monitor import render_fullscreen_monitor #Xử lí toàn màn hình
import re

MAX_QUESTIONS = 5

robot_ear = sr.Recognizer() #Tạo một đối tượng Recognizer để nhận dạng giọng nói
def recognize_speech(audio_file):
    if audio_file is None:
        return ""

    try:
        audio_bytes = audio_file.getvalue()

        with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
            audio = robot_ear.record(source)

        you = robot_ear.recognize_google(
            audio,
            language="vi-VN"
        )

        return you

    except sr.UnknownValueError:
        return ""

    except sr.RequestError:
        st.warning("Không thể kết nối đến dịch vụ nhận dạng giọng nói.")
        return ""

    except (ValueError, OSError):
        st.warning("File âm thanh không hợp lệ hoặc không thể đọc được.")
        return ""

#Tạo và trả về một đối tượng OpenAI.
def get_openai_client():
    return OpenAI()

#Hàm này có tham số prompt là nội dung mà ta muốn gửi đến AI để nó trả lời.
def generate_ai_response(prompt, max_output_tokens=300):
    try:
        client = get_openai_client()

        response = client.responses.create(
            model="gpt-6-luna",
            input=prompt,
            max_output_tokens=max_output_tokens
        )

        return response.output_text

    except RateLimitError:
        st.error("API đã vượt giới hạn sử dụng hoặc hết hạn mức. Vui lòng kiểm tra tài khoản OpenAI.")
        return None

    except APIConnectionError:
        st.error("Không thể kết nối đến OpenAI. Vui lòng kiểm tra Internet.")
        return None

    except APIError:
        st.error("Đã xảy ra lỗi khi xử lý yêu cầu từ OpenAI.")
        return None

def prepare_text_for_speech(text):
    # Xử lí các cặp ngoặc rỗng
    text = text.replace("()", "mở đóng ngoặc tròn")
    text = text.replace("[]", "mở đóng ngoặc vuông")
    text = text.replace("{}", "mở đóng ngoặc nhọn")

    result = []
    bracket_depth = 0

    bracket_names = {
        "(": ("mở ngoặc tròn", 1),
        ")": ("đóng ngoặc tròn", -1),
        "[": ("mở ngoặc vuông", 1),
        "]": ("đóng ngoặc vuông", -1),
        "{": ("mở ngoặc nhọn", 1),
        "}": ("đóng ngoặc nhọn", -1)
    }

    for char in text:
        if char in bracket_names:
            spoken_text, depth_change = bracket_names[char]
            result.append(spoken_text)
            bracket_depth += depth_change

        elif char == "," and bracket_depth > 0:
            result.append("phẩy")

        else:
            result.append(char)

    return " ".join("".join(result).split())

# def generate_speech(text):
#     tts = gTTS(text=text, lang="vi")

#     audio_buffer = io.BytesIO()
#     tts.write_to_fp(audio_buffer)
#     audio_buffer.seek(0)

#     return audio_buffer


def generate_speech(text):
    try:
        client = get_openai_client()

        robot_brain = prepare_text_for_speech(text)

        audio_response = client.audio.speech.create(
            model="tts-1",
            voice="nova",
            input=robot_brain
        )

        audio_buffer = io.BytesIO(audio_response.content)
        audio_buffer.seek(0)

        return audio_buffer

    except RateLimitError:
        st.warning("API đã vượt giới hạn sử dụng. Không thể tạo giọng nói lúc này.")
        return None

    except APIConnectionError:
        st.warning("Không thể kết nối đến OpenAI để tạo giọng nói.")
        return None

    except APIError:
        st.warning("Đã xảy ra lỗi khi tạo giọng nói.")
        return None

def retry_feedback_audio():
    latest_feedback = st.session_state.interview_history[-1]["feedback"]

    audio_response = generate_speech(latest_feedback)

    if audio_response is not None:
        st.session_state.feedback_audio = audio_response.getvalue()
        st.session_state.feedback_audio_text = latest_feedback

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

def generate_final_evaluation(job_position, difficulty, interview_history, fullscreen_exit_count):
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

    Thông tin giám sát fullscreen:
    - Số lần ứng viên thoát chế độ toàn màn hình: {fullscreen_exit_count}.

    Hãy ghi nhận thông tin giám sát này trong phần nhận xét
    nếu cần thiết.
    Không tự ý trừ điểm vì hành vi thoát fullscreen.
    Điểm đánh giá năng lực phải chỉ dựa trên chất lượng
    câu trả lời phỏng vấn.

    Dưới đây là toàn bộ lịch sử phỏng vấn:
    {history_text}

    Hãy đánh giá dựa trên toàn bộ số câu trả lời thực tế
    trong lịch sử phỏng vấn được cung cấp.
    Không yêu cầu ứng viên phải trả lời đủ 5 câu.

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

def calculate_final_score(original_score, fullscreen_exit_count):
    if fullscreen_exit_count <= 1:
        deduction_rate = 0
    elif fullscreen_exit_count == 2:
        deduction_rate = 0.3
    elif fullscreen_exit_count == 3:
        deduction_rate = 0.5
    elif fullscreen_exit_count == 4:
        deduction_rate = 0.7
    else:
        deduction_rate = 1

    final_score = original_score * (1 - deduction_rate)

    return round(final_score, 2)

def extract_original_score(final_evaluation):
    match = re.search(
        r"ĐIEM_SO:\s*(\d+(?:[.,]\d+)?)",
        final_evaluation
    )

    if match:
        score = float(match.group(1).replace(",", "."))

        if 0 <= score <= 10:
            return score

    return None

def retry_final_evaluation(job_position, difficulty):
    if st.session_state.is_monitoring:
        st.session_state.completed_fullscreen_exit_count = (
            st.session_state.fullscreen_exit_count
        )

    st.session_state.is_monitoring = False

    final_evaluation = generate_final_evaluation(
        job_position,
        difficulty,
        st.session_state.interview_history,
        st.session_state.completed_fullscreen_exit_count
    )

    if final_evaluation is None:
        return

    original_score = extract_original_score(final_evaluation)

    if original_score is None:
        st.session_state.final_evaluation = final_evaluation
        st.session_state.original_score = None
        st.session_state.final_score = None
    else:
        final_score = calculate_final_score(
            original_score,
            st.session_state.completed_fullscreen_exit_count
        )

        st.session_state.original_score = original_score
        st.session_state.final_score = final_score

        st.session_state.final_evaluation = re.sub(
            r"(ĐIEM_SO:\s*)\d+(?:[.,]\d+)?(?:\s*/\s*10)?",
            rf"\g<1>{final_score}/10",
            final_evaluation,
            count=1
        )

    st.session_state.interview_ended = True
    st.session_state.current_question = ""

def start_interview(job_position, difficulty):
    question = generate_first_question(job_position, difficulty)

    if question is None:
        return

    st.session_state.current_question = question
    st.session_state.interview_history = []
    st.session_state.fullscreen_exit_count = 0
    st.session_state.completed_fullscreen_exit_count = 0
    st.session_state.is_monitoring = True
    st.session_state.feedback_audio = None
    st.session_state.feedback_audio_text = ""
    st.session_state.warning_message = ""
    st.session_state.interview_ended = False
    st.session_state.final_evaluation = ""
    st.session_state.original_score = None
    st.session_state.final_score = None

def end_interview(job_position, difficulty):
    st.session_state.completed_fullscreen_exit_count = (
        st.session_state.fullscreen_exit_count
    )

    st.session_state.interview_ended = True
    st.session_state.is_monitoring = False
    st.session_state.current_question = ""
    st.session_state.user_answer = ""
    st.session_state.warning_message = ""

    if st.session_state.interview_history:
        retry_final_evaluation(job_position, difficulty)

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
        if response is None:
            return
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
            retry_final_evaluation(job_position, difficulty)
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
if "feedback_audio" not in st.session_state:
    st.session_state.feedback_audio = None
if "feedback_audio_text" not in st.session_state:
    st.session_state.feedback_audio_text = ""
if "is_fullscreen" not in st.session_state:
    st.session_state.is_fullscreen = False
if "fullscreen_exit_count" not in st.session_state:
    st.session_state.fullscreen_exit_count = 0
if "original_score" not in st.session_state:
    st.session_state.original_score = None
if "final_score" not in st.session_state:
    st.session_state.final_score = None
if "fullscreen_monitor_version" not in st.session_state:
    st.session_state.fullscreen_monitor_version = 0
if "is_monitoring" not in st.session_state:
    st.session_state.is_monitoring = False
if "completed_fullscreen_exit_count" not in st.session_state:
    st.session_state.completed_fullscreen_exit_count = 0
    
st.title("🎙️ Mock Interview")
st.write("Practice your interview skills with an AI interviewer.")

st.subheader("🔒 Fullscreen Monitoring")

fullscreen_result = render_fullscreen_monitor(
    f"fullscreen_monitor_{st.session_state.fullscreen_monitor_version}",
    st.session_state.is_monitoring
)

if fullscreen_result.is_fullscreen is not None:
    st.session_state.is_fullscreen = fullscreen_result.is_fullscreen

if fullscreen_result.exit_count is not None:
    st.session_state.fullscreen_exit_count = fullscreen_result.exit_count

st.write(
    "Số lần thoát toàn màn hình:",
    st.session_state.completed_fullscreen_exit_count
)

if st.session_state.is_monitoring and not st.session_state.is_fullscreen:
    st.warning(
        "⚠️ Bạn đã thoát chế độ toàn màn hình! "
        "Vui lòng quay lại toàn màn hình để tiếp tục phỏng vấn."
    )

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
    if st.button(
        "🚀 Start Interview",
        use_container_width=True,
        disabled=(
            not st.session_state.is_fullscreen
            or st.session_state.is_monitoring
        )
    ):
        start_interview(job_position, difficulty)

    if st.session_state.current_question and not st.session_state.interview_ended:
        if st.button("🛑 End Interview", use_container_width=True):
            end_interview(job_position, difficulty)
            st.rerun()
            
    if st.session_state.interview_ended:
        st.success("Buổi phỏng vấn đã kết thúc! Cảm ơn bạn đã tham gia.")
    elif st.session_state.current_question:
        st.info(st.session_state.current_question)
    else:
        st.info("Hello! Welcome to your mock interview. Are you ready?")
    audio_file = st.audio_input(
        "🎙️ Start Recording",
        disabled=(
            st.session_state.interview_ended
            or not st.session_state.current_question
            or not st.session_state.is_fullscreen
        )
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
        disabled=(
            st.session_state.interview_ended
            or not st.session_state.current_question
            or not st.session_state.is_fullscreen
        )
    )
    st.button(
        "➡️ Next Question",
        use_container_width=True,
        on_click=next_question,
        args=(job_position, difficulty),
        disabled=(
            st.session_state.interview_ended
            or not st.session_state.current_question
            or not st.session_state.is_fullscreen
        )
    )
    if st.session_state.interview_history:
        latest_feedback = st.session_state.interview_history[-1]["feedback"]

        st.write("### 🤖 AI Interviewer")
        st.write(latest_feedback)

        if latest_feedback != st.session_state.feedback_audio_text:
            audio_response = generate_speech(latest_feedback)

            if audio_response is not None:
                st.session_state.feedback_audio = audio_response.getvalue()
                st.session_state.feedback_audio_text = latest_feedback
            else:
                st.session_state.feedback_audio = None

        if st.session_state.feedback_audio is not None:
            st.audio(st.session_state.feedback_audio, format="audio/mp3")
        else:
            if st.button("🔄 Retry Audio"):
                retry_feedback_audio()
                st.rerun()
    
    if st.session_state.warning_message:
        st.warning(st.session_state.warning_message)


st.divider()

if st.session_state.interview_ended and st.session_state.interview_history:
    st.divider()

    if st.session_state.final_evaluation:
        st.subheader("🏆 Final Interview Evaluation")

        if st.session_state.original_score is not None:
            col1, col2 = st.columns(2)

            with col1:
                st.metric(
                    "Điểm gốc từ AI",
                    f"{st.session_state.original_score}/10"
                )

            with col2:
                st.metric(
                    "Điểm cuối cùng",
                    f"{st.session_state.final_score}/10"
                )

            st.write(
                "Số lần thoát fullscreen:",
                st.session_state.fullscreen_exit_count
            )

        st.markdown(st.session_state.final_evaluation)

    else:
        st.warning("Không thể tạo đánh giá cuối buổi phỏng vấn.")

        if st.button("🔄 Retry Final Evaluation"):
            retry_final_evaluation(job_position, difficulty)

st.subheader("📜 Interview History")

for i, item in enumerate(st.session_state.interview_history):
    with st.expander(f"Lượt phỏng vấn {i + 1}"):
        st.write("**Câu hỏi của AI:**")
        st.write(item["question"])

        st.write("**Câu trả lời của bạn:**")
        st.write(item["answer"])

        st.write("**Phản hồi của AI:**")
        st.write(item["feedback"])
