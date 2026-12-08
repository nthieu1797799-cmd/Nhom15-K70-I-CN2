import json
import os
import re
from dotenv import load_dotenv

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")

# Prompt chỉ yêu cầu nhận xét STAR, không chấm điểm
SYSTEM_PROMPT = """
Bạn là một chuyên gia tuyển dụng (HR Tech) của hệ thống Coreach_AI.
Nhiệm vụ của bạn là đọc nội dung CV của ứng viên và đưa ra NHẬN XÉT CHI TIẾT theo quy trình STAR cho phần Kinh nghiệm làm việc.

Quy trình STAR gồm 4 tiêu chí:
- **S (Situation - Bối cảnh)**: Ứng viên có mô tả bối cảnh, quy mô dự án, khó khăn ban đầu không?
- **T (Task - Nhiệm vụ)**: Ứng viên có xác định rõ vai trò, nhiệm vụ cụ thể của bản thân không?
- **A (Action - Hành động)**: Ứng viên có trình bày các hành động, giải pháp kỹ thuật cụ thể đã làm không? (Không chỉ liệt kê lý thuyết).
- **R (Result - Kết quả)**: Ứng viên có đưa ra con số, KPI, kết quả định lượng hoặc bài học kinh nghiệm không?

Dưới đây là nội dung CV:
---
{cv_text}
---

Hãy đưa ra nhận xét cho từng tiêu chí. Với mỗi tiêu chí, nêu rõ:
- **Trạng thái**: "Tốt" (đã có thông tin rõ ràng), "Chưa tốt" (có nhưng sơ sài), hoặc "Thiếu" (không tìm thấy thông tin).
- **Nhận xét**: Giải thích lý do tại sao lại đánh giá như vậy (dựa trên nội dung CV).
- **Gợi ý cải thiện**: Ứng viên nên viết thêm gì để đạt điểm tối đa ở tiêu chí này.

YÊU CẦU ĐẦU RA: Trả về ĐÚNG định dạng JSON sau (không giải thích thêm ngoài JSON):
{{
  "star_feedback": {{
    "situation": {{"status": "Tốt/Chưa tốt/Thiếu", "comment": "...", "suggestion": "..."}},
    "task": {{"status": "Tốt/Chưa tốt/Thiếu", "comment": "...", "suggestion": "..."}},
    "action": {{"status": "Tốt/Chưa tốt/Thiếu", "comment": "...", "suggestion": "..."}},
    "result": {{"status": "Tốt/Chưa tốt/Thiếu", "comment": "...", "suggestion": "..."}}
  }}
}}
"""

def _parse_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except:
        return {}

def generate_comments(cv_text: str) -> dict:
    """
    Chỉ nhận xét CV theo STAR, không chấm điểm.
    Trả về dictionary chứa thông tin nhận xét STAR.
    """
    try:
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("no key")
        from openai import OpenAI

        # Gửi toàn bộ CV (giới hạn 4000 ký tự để tránh quá tải)
        prompt = SYSTEM_PROMPT.format(cv_text=cv_text[:4000])

        response = OpenAI().responses.create(
            model=MODEL,
            instructions=prompt,
            input="Hãy đọc CV và trả về JSON nhận xét STAR.",
        )
        
        parsed_data = _parse_json(response.output_text)
        
        if not parsed_data or "star_feedback" not in parsed_data:
            return {"star_feedback": None, "error": "AI không trả về đúng định dạng."}

        return {
            "star_feedback": parsed_data.get("star_feedback"),
            "error": None
        }
        
    except Exception as e:
        print(f"Lỗi AI: {e}")
        return {
            "star_feedback": None,
            "error": str(e)
        }
