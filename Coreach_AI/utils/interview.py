"""Các hàm điều phối phỏng vấn: âm thanh, prompt và gọi API; trạng thái hiện lưu trong phiên."""
import io
import streamlit as st
from openai import OpenAI
import speech_recognition as sr
from gtts import gTTS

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
    client = get_openai_client() #Tạo đối tượng có tên là client trong class OpenAI, dùng để gọi API của OpenAI.

    response = client.responses.create(
        model="gpt-6-luna", #Dùng model gpt-6-luna cho đỡ tốn tiền:))))
        input=prompt, #Truyền vào prompt mình gửi
        max_output_tokens=300 #Số token tối đa mà AI trả về, còn token là gì thì hỏi ChatGPT nhé:)))
    )
    return response.output_text #Trả về văn bản mà AI trả lời, lưu ý nếu viết return response thì nó sẽ trả về cả đối tượng response chứ không chỉ mỗi phần văn bản mà AI trả lời.

def generate_speech(text):
    """Gửi chữ tiếng Việt qua gTTS và trả bộ đệm âm thanh để st.audio phát."""
    tts = gTTS(text=text, lang="vi")

    audio_buffer = io.BytesIO()
    tts.write_to_fp(audio_buffer)
    audio_buffer.seek(0)

    return audio_buffer

def generate_interview_prompt(job_position, difficulty, current_question, user_answer, interview_history):
    """Ghép vị trí, độ khó, câu hỏi, câu trả lời và lịch sử thành prompt; chỉ tạo chuỗi, chưa gọi AI."""
    history_text = ""
    for i, item in enumerate(interview_history):
        history_text += f"""
        Lượt phỏng vấn {i + 1}:
        Câu hỏi: {item["question"]}
        Câu trả lời: {item["answer"]}
        Đánh giá của AI: {item["feedback"]}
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
    3. Đưa ra một câu hỏi phỏng vấn tiếp theo phù hợp với vị trí tuyển dụng.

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
        next_question = parts[1].strip()
    else:
        next_question = ""

    return feedback, next_question

def generate_first_question(job_position, difficulty):
    """Tạo prompt cho câu hỏi đầu tiên rồi gọi generate_ai_response; trả câu hỏi do AI sinh."""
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

def start_interview(job_position, difficulty):
    """Sinh câu hỏi đầu tiên và đặt lại trạng thái buổi phỏng vấn trong session."""
    question = generate_first_question(job_position, difficulty)

    st.session_state.current_question = question
    st.session_state.interview_history = []
    st.session_state.warning_message = ""
    st.session_state.interview_ended = False

def end_interview():
    """Đánh dấu buổi phỏng vấn kết thúc và xóa câu hỏi/câu trả lời đang nhập; không ghi MySQL."""
    st.session_state.interview_ended = True
    st.session_state.current_question = ""
    st.session_state.user_answer = ""
    st.session_state.warning_message = ""

def next_question(job_position, difficulty):
    """Lấy câu trả lời trong session, gọi AI đánh giá, thêm lượt vào lịch sử phiên và chuyển câu hỏi kế tiếp."""
    user_answer = st.session_state.user_answer
    current_question = st.session_state.current_question

    if user_answer.strip() and current_question:
        st.session_state.warning_message = ""

        prompt = generate_interview_prompt(
            job_position,
            difficulty,
            current_question,
            user_answer,
            st.session_state.interview_history
        )

        response = generate_ai_response(prompt)

        feedback, next_question_text = extract_feedback_and_question(response)

        st.session_state.interview_history.append({
            "question": current_question,
            "answer": user_answer,
            "feedback": feedback
        })

        st.session_state.user_answer = ""
        st.session_state.current_question = next_question_text
    else:
        st.session_state.warning_message = "Bạn hãy trả lời câu hỏi trước nhé!"
