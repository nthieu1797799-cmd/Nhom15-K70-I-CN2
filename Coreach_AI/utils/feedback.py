"""Góp ý sơ bộ từ kết quả chấm và cấu trúc đầu vào cho API nhận xét CV sau này."""
from copy import deepcopy


def build_feedback_rows(result):
    """Trả các dòng góp ý theo từng tiêu chí; không gọi API, không suy đoán kỹ năng không được ghi trong CV."""
    rows = []
    for criterion in result.get("criteria", []):
        status = criterion["status"]
        if status == "matched":
            group = "Điểm mạnh"
            observation = "CV có bằng chứng phù hợp với yêu cầu này."
            suggestion = "Giữ và làm nổi bật bằng chứng này; bổ sung vai trò, kết quả hoặc số liệu nếu có thực tế."
        elif status == "partial":
            group = "Cần làm rõ"
            observation = "Có nội dung liên quan nhưng chưa đủ bằng chứng đáp ứng yêu cầu."
            suggestion = "Viết rõ bạn đã làm gì, dùng kỹ năng này trong dự án/công việc nào và kết quả đạt được."
        elif status == "missing":
            group = "Chưa thấy bằng chứng"
            observation = "Chưa tìm thấy bằng chứng cho yêu cầu này trong nội dung CV đã phân tích."
            suggestion = "Nếu có kinh nghiệm phù hợp, bổ sung ví dụ thật; nếu chưa có, cân nhắc học hoặc làm dự án để phát triển."
        else:
            continue
        rows.append({
            "Nhóm nhận xét": group,
            "Yêu cầu JD": criterion["requirement"],
            "Bằng chứng trong CV": criterion.get("evidence") or "Chưa tìm thấy",
            "Nhận xét": observation,
            "Gợi ý cải thiện": suggestion,
        })
    return rows


def build_feedback_input(snapshot):
    """Chuẩn bị dữ liệu cho API tương lai từ đúng bản chụp đã chấm; chưa gửi đi hoặc lưu phản hồi API."""
    return {
        "cv_text": snapshot["cv_text"],
        "jd_text": snapshot["jd_text"],
        "job_position": snapshot.get("job_position", ""),
        "company": snapshot.get("company", ""),
        "overall_score": snapshot["result"]["overall_score"],
        "criteria": deepcopy(snapshot["result"]["criteria"]),
    }
