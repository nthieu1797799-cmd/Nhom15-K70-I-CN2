"""Chấm điểm câu trả lời phỏng vấn theo khung STAR và tổng hợp kết quả cho trang báo cáo."""
import json
import os
import re

from pydantic import BaseModel, Field


MAX_SCORES = {"situation": 20, "task": 20, "action": 35, "result": 25}
LABELS = {"situation": "Situation", "task": "Task", "action": "Action", "result": "Result"}
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

SYSTEM_PROMPT = """Bạn là người chấm phỏng vấn kỹ thuật, đánh giá câu trả lời tiếng Việt của ứng viên theo khung STAR (tổng 100 điểm):
- Situation (tối đa 20đ): Nêu bối cảnh dự án, quy mô và vấn đề thực tế gặp phải.
- Task (tối đa 20đ): Nêu rõ mục tiêu cần đạt và vai trò cá nhân của ứng viên.
- Action (tối đa 35đ): Các bước ứng viên trực tiếp thực hiện (ngôi thứ nhất: tôi/em/mình) để giải quyết vấn đề và kỹ năng đang hỏi. Nếu chỉ nói lý thuyết hoặc dùng "nhóm em" chung chung thì cho tối đa 14đ.
- Result (tối đa 25đ): Kết quả đạt được, ưu tiên có số liệu cụ thể hoặc tác động rõ ràng.

Quy tắc bắt buộc:
1. Ở mỗi phần, trích dẫn nguyên văn câu chữ từ câu trả lời vào `evidence` trước khi chấm điểm. Nếu không có bằng chứng thì để `evidence` là chuỗi rỗng và chấm không quá 5 điểm.
2. Nếu câu trả lời lạc đề, không liên quan câu hỏi hoặc kỹ năng đang kiểm tra thì đặt `is_off_topic = true` và tổng điểm không quá 20.
3. Viết 2-3 gợi ý ngắn gọn, thực tế vào `feedback` để ứng viên cải thiện câu trả lời.
4. Viết một câu trả lời mẫu ngắn gọn (4-5 câu theo đúng thứ tự S-T-A-R) vào `sample_answer` dựa trên ý của ứng viên; chỗ nào thiếu số liệu thật thì để ngoặc vuông như `[số liệu cụ thể]`, không tự bịa kinh nghiệm.

Ví dụ chuẩn tham khảo:
- Ví dụ 1 (đạt 92đ - S:18, T:18, A:33, R:23): Ứng viên nêu dự án thương mại điện tử 500.000 đơn trên PostgreSQL chậm >4s (S), vai trò Backend phụ trách kéo API dưới 500ms (T), trực tiếp chạy EXPLAIN ANALYZE, tạo composite index và sửa N+1 query (A), kiểm thử k6 giảm p95 từ 4.2s xuống 210ms và giảm 55% CPU (R).
- Ví dụ 2 (lan man đạt 35đ - S:10, T:7, A:13, R:5): Ứng viên chỉ nói chung chung web bán vé của nhóm bị lag (S), nhóm muốn web ổn định hơn (T), bên em tìm hiểu RabbitMQ và nếu dự án lớn sẽ dùng Kafka (A - ngôi thứ ba, nói giả định), bỏ lửng không nêu kết quả (R: evidence="", score=5)."""


class StarItem(BaseModel):
    evidence: str = Field(default="", description="Trích dẫn nguyên văn từ câu trả lời, để rỗng nếu không có")
    critique: str = Field(description="Nhận xét ngắn gọn cho thành phần này")
    score: float = Field(description="Điểm của thành phần theo thang quy định")


class StarParts(BaseModel):
    situation: StarItem
    task: StarItem
    action: StarItem
    result: StarItem


class StarDraft(BaseModel):
    evaluation: StarParts
    is_off_topic: bool = False
    feedback: str = Field(description="2-3 gạch đầu dòng gợi ý cách sửa câu trả lời")
    sample_answer: str = Field(default="", description="Câu trả lời mẫu viết lại theo khung STAR")


def _clean(text):
    """Chuẩn hóa chữ thường và khoảng trắng để kiểm tra câu trích dẫn có nằm trong câu trả lời không."""
    text = text.strip().strip("\"'“”‘’")
    return re.sub(r"\s+", " ", text).casefold()


def _quote_in_answer(quote, answer):
    """Kiểm tra đoạn trích dẫn có thực sự dựa trên câu trả lời của ứng viên hay không."""
    norm_quote = _clean(quote)
    norm_answer = _clean(answer)
    if not norm_quote or norm_quote in {"null", "none", "n/a", "không có"}:
        return False
    if norm_quote in norm_answer:
        return True
    answer_words = set(re.findall(r"\w+", norm_answer))
    quote_words = re.findall(r"\w+", norm_quote)
    if not quote_words:
        return False
    return sum(word in answer_words for word in quote_words) / len(quote_words) >= 0.85


def process_star_draft(draft, answer):
    """Kiểm tra lại điểm số, bằng chứng trích dẫn và giới hạn lạc đề trước khi trả kết quả."""
    parts = {}
    missing = []

    for key, max_pts in MAX_SCORES.items():
        raw_item = getattr(draft.evaluation, key)
        evidence = raw_item.evidence.strip()
        critique = raw_item.critique.strip() or "Chưa có nhận xét."
        score = float(raw_item.score)

        if not _quote_in_answer(evidence, answer):
            evidence = ""
            score = min(score, 5.0)
            missing.append(LABELS[key])

        score = round(max(0.0, min(float(max_pts), score)), 1)
        parts[key] = {
            "score": score,
            "max_score": max_pts,
            "evidence": evidence,
            "critique": critique,
        }

    raw_total = round(sum(float(item["score"]) for item in parts.values()), 1)
    if draft.is_off_topic and raw_total > 20.0:
        scale = 20.0 / raw_total
        for item in parts.values():
            item["score"] = round(float(item["score"]) * scale, 1)
        diff = round(sum(float(item["score"]) for item in parts.values()) - 20.0, 1)
        if diff > 0:
            biggest = max(parts.values(), key=lambda item: float(item["score"]))
            biggest["score"] = round(max(0.0, float(biggest["score"]) - diff), 1)

    total_score = round(sum(float(item["score"]) for item in parts.values()), 1)
    return {
        "evaluation": parts,
        "total_score": total_score,
        "is_off_topic": bool(draft.is_off_topic),
        "missing_components": missing,
        "feedback": draft.feedback.strip(),
        "sample_answer": draft.sample_answer.strip(),
    }


def evaluate_star(question, answer, skill_gap="", client=None):
    """Gọi OpenAI chấm điểm câu trả lời theo khung STAR và trả dict kết quả đã kiểm tra ràng buộc."""
    if not str(question).strip() or not str(answer).strip():
        raise ValueError("Câu hỏi và câu trả lời không được để trống.")

    skill_text = skill_gap.strip() or "Kỹ năng chuyên môn phù hợp vị trí"
    user_prompt = (
        f"Kỹ năng trọng tâm: {skill_text}\n"
        f"Câu hỏi phỏng vấn: {question.strip()}\n"
        f"Câu trả lời ứng viên: {answer.strip()}"
    )

    if client is None:
        from openai import OpenAI

        api_client = OpenAI()
    else:
        api_client = client
    completion = api_client.chat.completions.parse(
        model=MODEL,
        temperature=0.1,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        response_format=StarDraft,
    )
    parsed = completion.choices[0].message.parsed
    if parsed is None:
        raise RuntimeError("Model không trả về dữ liệu chấm STAR hợp lệ.")
    return process_star_draft(parsed, answer)


def extract_skill_gaps(match_result):
    """Lấy các yêu cầu JD đang ở mức missing/not_met/not_found hoặc partial từ kết quả chấm CV để ưu tiên hỏi phỏng vấn."""
    if not match_result:
        return []
    criteria = match_result.get("criteria", [])
    gaps = [row["requirement"] for row in criteria if row.get("status") in {"missing", "not_met", "not_found"}]
    gaps += [row["requirement"] for row in criteria if row.get("status") == "partial"]
    return list(dict.fromkeys(item.strip() for item in gaps if item.strip()))


def build_star_rows(star_result):
    """Đổi kết quả chấm STAR của một câu thành danh sách dòng để vẽ bảng trên giao diện."""
    ev = star_result["evaluation"]
    return [
        {
            "Thành phần": LABELS[key],
            "Điểm": f"{ev[key]['score']:g}/{ev[key]['max_score']}",
            "Bằng chứng trong câu trả lời": ev[key]["evidence"] or "Chưa nêu rõ",
            "Nhận xét": ev[key]["critique"],
        }
        for key in ("situation", "task", "action", "result")
    ]


def summarize_interview_star(history):
    """Tính điểm trung bình, điểm trình bày và gợi ý cải thiện từ danh sách lượt phỏng vấn."""
    graded = [item["star"] for item in (history or []) if item.get("star")]
    if not graded:
        return {
            "evaluated_turns": 0,
            "overall_score": 0.0,
            "communication_score": 0.0,
            "star_score": 0.0,
            "averages": {k: 0.0 for k in MAX_SCORES},
            "suggestions": [],
        }

    count = len(graded)
    star_score = round(sum(item["total_score"] for item in graded) / count, 1)

    comm_list = []
    missing_counts = {label: 0 for label in LABELS.values()}
    suggestions = []

    for item in graded:
        for label in item["missing_components"]:
            missing_counts[label] = missing_counts.get(label, 0) + 1
        completeness = ((4 - len(item["missing_components"])) / 4) * 70
        comm_list.append(20.0 if item["is_off_topic"] else round(completeness + 30, 1))
        for line in item.get("feedback", "").splitlines():
            clean_line = line.strip(" -•*\t")
            if clean_line and clean_line not in suggestions:
                suggestions.append(clean_line)

    communication_score = round(sum(comm_list) / count, 1)
    overall_score = round(0.75 * star_score + 0.25 * communication_score, 1)
    averages = {
        key: round(sum(item["evaluation"][key]["score"] for item in graded) / count, 1)
        for key in MAX_SCORES
    }

    plan = [
        f"Cần bổ sung rõ phần {label} (thiếu ở {num}/{count} câu trả lời)."
        for label, num in missing_counts.items() if num > 0
    ]
    plan.extend(suggestions[:4])

    return {
        "evaluated_turns": count,
        "overall_score": overall_score,
        "communication_score": communication_score,
        "star_score": star_score,
        "averages": averages,
        "suggestions": plan,
    }


def get_score_band(score):
    """Phân loại mức điểm tổng kết phỏng vấn sang nhãn tiếng Việt dễ đọc."""
    value = float(score)
    if value >= 85:
        return "Xuất sắc"
    if value >= 70:
        return "Khá tốt"
    if value >= 50:
        return "Trung bình"
    return "Cần cải thiện"


def build_star_chart_data(averages):
    """Chuyển điểm trung bình S-T-A-R sang tỷ lệ phần trăm hoàn thành để vẽ biểu đồ cột."""
    averages = averages or {}
    return {
        LABELS[key]: round((float(averages.get(key, 0.0)) / MAX_SCORES[key]) * 100, 1)
        for key in ("situation", "task", "action", "result")
    }


def export_report_markdown(history, summary, job_position="Ứng viên"):
    """Tạo nội dung báo cáo phỏng vấn định dạng Markdown chi tiết để người dùng tải về máy."""
    lines = [
        f"# Báo cáo phỏng vấn - {job_position}",
        "",
        f"- **Điểm tổng kết:** {summary['overall_score']:g}/100 ({get_score_band(summary['overall_score'])})",
        f"- **Điểm giao tiếp & trình bày:** {summary['communication_score']:g}/100",
        f"- **Điểm phương pháp STAR:** {summary['star_score']:g}/100",
        "",
        "## Chi tiết từng câu trả lời",
    ]
    for idx, item in enumerate(history or [], start=1):
        star = item.get("star")
        score_str = f"{star['total_score']:g}/100" if star else "Chưa chấm"
        lines.extend([
            f"### Câu {idx} ({score_str})",
            f"- **Câu hỏi:** {item['question']}",
            f"- **Câu trả lời:** {item['answer']}",
            f"- **Nhận xét:** {item['feedback']}",
        ])
        if item.get("skill_gap"):
            lines.append(f"- **Kỹ năng trọng tâm:** {item['skill_gap']}")
        if star:
            if star.get("is_off_topic"):
                lines.append("- **Cảnh báo:** Câu trả lời bị đánh giá lạc đề (giới hạn tối đa 20/100).")
            ev = star["evaluation"]
            lines.extend([
                "",
                "| Thành phần | Điểm | Bằng chứng | Nhận xét |",
                "|---|---|---|---|",
            ])
            for key in ("situation", "task", "action", "result"):
                evidence = (ev[key]["evidence"] or "Chưa nêu rõ").replace("|", "\\|")
                critique = ev[key]["critique"].replace("|", "\\|")
                lines.append(
                    f"| {LABELS[key]} | {ev[key]['score']:g}/{ev[key]['max_score']} | {evidence} | {critique} |"
                )
            if star.get("sample_answer"):
                lines.extend(["", f"**Gợi ý diễn đạt lại theo STAR:** {star['sample_answer']}"])
        lines.append("")
    if summary.get("suggestions"):
        lines.append("## Kế hoạch cải thiện")
        lines.extend(f"- {tip}" for tip in summary["suggestions"])
    return "\n".join(lines)


def export_report_json(history, summary, job_position="Ứng viên"):
    """Xuất toàn bộ báo cáo phỏng vấn sang chuỗi JSON chuẩn UTF-8 để lưu trữ hoặc tích hợp."""
    payload = {
        "job_position": job_position,
        "score_band": get_score_band(summary["overall_score"]),
        "summary": summary,
        "turns": history or [],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def summarize_all_interviews(past_interviews, current_history, current_position="Ứng viên"):
    """Tính tổng số lần phỏng vấn và điểm trung bình từ các lượt phỏng vấn đã thực hiện trong phiên."""
    records = []
    for session in past_interviews or []:
        if session.get("turns"):
            sub = summarize_interview_star(session["turns"])
            records.append({
                "Vị trí": session.get("job_position", "Ứng viên"),
                "Số câu": len(session["turns"]),
                "Điểm STAR": sub["overall_score"],
                "evaluated": sub["evaluated_turns"] > 0,
            })
    if current_history:
        sub = summarize_interview_star(current_history)
        records.append({
            "Vị trí": current_position or "Ứng viên",
            "Số câu": len(current_history),
            "Điểm STAR": sub["overall_score"],
            "evaluated": sub["evaluated_turns"] > 0,
        })
    scored = [float(row["Điểm STAR"]) for row in records if row["evaluated"]]
    avg_score = round(sum(scored) / len(scored), 1) if scored else None
    display_rows = [{k: v for k, v in row.items() if k != "evaluated"} for row in records]
    return len(records), avg_score, display_rows


