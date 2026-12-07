"""Xuất báo cáo PDF tiếng Việt ngay trong bộ nhớ từ đúng snapshot kết quả (E-07: FR-35, AT-18)."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import unicodedata
from typing import Any

import pymupdf

from utils.policy import GROUP_LABELS_VI, PRIORITY_LABELS_VI, STATUS_LABELS_VI


def _fmt_vn_time(iso_str: str) -> str:
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.astimezone(timezone(timedelta(hours=7))).strftime("%d/%m/%Y %H:%M:%S (GMT+7)")
    except Exception:
        return iso_str

FONT_CANDIDATES = [
    Path("C:/Windows/Fonts/arial.ttf"),
    Path("C:/Windows/Fonts/segoeui.ttf"),
    Path("C:/Windows/Fonts/tahoma.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
]


def _find_unicode_font() -> str | None:
    for path in FONT_CANDIDATES:
        if path.is_file():
            return str(path)
    return None


def _ascii_safe(text: str) -> str:
    folded = unicodedata.normalize("NFD", text)
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return folded.replace("đ", "d").replace("Đ", "D")


def export_analysis_pdf(
    report: dict[str, Any],
    *,
    snapshot: dict[str, Any] | None = None,
) -> bytes:
    """Sinh file PDF hoàn chỉnh trong RAM từ AnalysisReport; không lưu file tạm chứa PII (BR-PR-03)."""
    if not report or not report.get("criteria"):
        raise ValueError("Chưa có kết quả phân tích hợp lệ để xuất PDF.")

    scores = report.get("scores", {})
    mandatory = report.get("mandatory", {})
    advice = report.get("advice", {})
    samples = report.get("samples", {})

    lines: list[str] = []
    lines.append("COREACH AI - BÁO CÁO ĐÁNH GIÁ ĐỘ PHÙ HỢP CV")
    lines.append(f"Thời điểm phân tích: {_fmt_vn_time(report.get('analyzed_at', ''))}")
    lines.append(f"Mã yêu cầu: {report.get('request_id', '')}")
    lines.append(f"Mã đầu vào (hash): {report.get('input_hash', '')[:16]}")
    lines.append(
        f"Phiên bản: schema={report.get('schema_version', '')} | "
        f"policy={report.get('policy_version', '')} | index={report.get('index_version', '—')}"
    )
    pos = report.get("job_position") or (snapshot or {}).get("job_position") or "Chưa ghi"
    comp = report.get("company") or (snapshot or {}).get("company") or "Chưa ghi"
    lines.append(f"Vị trí ứng tuyển: {pos} | Công ty: {comp}")
    lines.append("")

    if scores.get("overall") is None:
        overall_str = f"{scores.get('lower_bound', 0):.1f} - {scores.get('upper_bound', 0):.1f}/100 (chưa chốt)"
    else:
        overall_str = f"{float(scores['overall']):.1f}/100"

    lines.append("1. TÓM TẮT ĐIỂM SỐ")
    lines.append(f"- Điểm tổng thể: {overall_str}")
    lines.append(f"- Độ phủ dữ liệu (Coverage): {float(scores.get('coverage', 0)):.1f}%")
    gate_vi = {
        "pass": "Đạt",
        "fail": "Chưa đạt",
        "pending": "Chờ làm rõ",
        "not_applicable": "Không áp dụng",
    }.get(mandatory.get("mandatory_gate", "not_applicable"), mandatory.get("mandatory_gate", "not_applicable"))
    lines.append(f"- Điều kiện bắt buộc: {gate_vi}")
    lines.append(
        f"- Trạng thái báo cáo: {report.get('report_status', '')} | "
        f"Retrieval: {report.get('retrieval_status', '')} | Advisor: {report.get('advisor_status', '')}"
    )
    for g_key in ("skills", "experience", "education"):
        g = scores.get("groups", {}).get(g_key, {})
        if not g.get("applicable", False):
            lines.append(f"  + {g.get('label', g_key)}: N/A")
        else:
            sc = g.get("score")
            sc_str = f"{g.get('lower_bound', 0):.1f}-{g.get('upper_bound', 0):.1f}" if sc is None else f"{float(sc):.1f}"
            lines.append(
                f"  + {g.get('label', g_key)}: {sc_str}/100 "
                f"(trọng số áp dụng {g.get('effective_weight', 0) * 100:.1f}%)"
            )
    lines.append("")

    if report.get("warnings"):
        lines.append("2. CẢNH BÁO DỮ LIỆU & DỊCH VỤ")
        for w in report["warnings"]:
            lines.append(f"- [{w.get('code', 'WARN')}] {w.get('message', '')}")
        lines.append("")

    lines.append("3. CHI TIẾT TỪNG YÊU CẦU & BẰNG CHỨNG")
    for c in report.get("criteria", []):
        st_vi = STATUS_LABELS_VI.get(c.get("status", ""), c.get("status", ""))
        prio_vi = PRIORITY_LABELS_VI.get(c.get("priority", ""), c.get("priority", ""))
        grp_vi = GROUP_LABELS_VI.get(c.get("group", ""), c.get("group", ""))
        lines.append(
            f"- [{c.get('requirement_id')}] ({prio_vi}, {grp_vi}) "
            f"{c.get('requirement')} => {st_vi}"
        )
        lines.append(f"  Lý do ({c.get('reason_code', '')}): {c.get('explanation', '')}")
        if c.get("evidence"):
            lines.append(f"  Bằng chứng CV: {c['evidence']}")

    lines.append("")
    lines.append(f"4. TƯ VẤN CẢI THIỆN (nguồn: {advice.get('source', 'rules')})")
    if advice.get("summary"):
        lines.append(f"- Tóm tắt: {advice['summary']}")
    for act in advice.get("action_plan", []):
        lines.append(f"- [{act.get('requirement_id', '')}] {act.get('action', '')}")
    for rw in advice.get("rewrite_examples", []):
        lines.append(f"- Câu gốc [{rw.get('evidence_id', '')}]: {rw.get('original', '')}")
        lines.append(f"  Gợi ý: {rw.get('suggestion', '')}")
        if rw.get("question_for_user"):
            lines.append(f"  Hỏi thêm: {rw['question_for_user']}")

    lines.append("")
    lines.append("5. MẪU THAM KHẢO")
    lines.append(f"Ghi chú: {samples.get('disclaimer', 'Mẫu tham khảo, chưa xác minh tuyển dụng.')}")
    for s in samples.get("jd_samples", []) + samples.get("cv_samples", []):
        lines.append(
            f"- [{s.get('sample_id')}] ({s.get('source', '')}) {s.get('title', '')}: {s.get('reason', '')}"
        )
    if not samples.get("jd_samples") and not samples.get("cv_samples"):
        lines.append("- Không có mẫu tham khảo được đính kèm.")

    lines.append("")
    star_review = report.get("star_review") or {}
    sec_num = 6
    if star_review.get("grade") and star_review.get("input_hash") == report.get("input_hash"):
        grade = star_review["grade"]
        lines.append(f"{sec_num}. ĐÁNH GIÁ TRÌNH BÀY CV THEO STAR (ĐỘC LẬP VỚI ĐIỂM CV-JD)")
        lines.append(f"- Điểm trình bày STAR: {grade.get('overall', 0):g}/10")
        star_names = {"situation": "Bối cảnh", "task": "Nhiệm vụ", "action": "Hành động", "result": "Kết quả"}
        analysis = grade.get("analysis") or {}
        for key, label in star_names.items():
            comp = analysis.get(key) or {}
            lines.append(f"  + {label}: {comp.get('score', 0)}/10 — Gợi ý: {comp.get('suggestion', '')}")
            if comp.get("evidence"):
                lines.append(f"    Bằng chứng CV: {comp['evidence']}")
        if grade.get("summary"):
            lines.append(f"- Tóm tắt STAR: {grade['summary']}")
        if grade.get("rewritten_example"):
            lines.append(f"- Ví dụ viết lại STAR: {grade['rewritten_example']}")
        lines.append("")
        sec_num += 1

    lines.append(f"{sec_num}. GIỚI HẠN HỆ THỐNG")
    for lim in report.get("limitations", []):
        lines.append(f"- {lim}")

    font_path = _find_unicode_font()
    use_unicode_font = font_path is not None

    doc = pymupdf.open()
    margin = 42
    page_w, page_h = 595, 842  # A4
    line_height = 14
    font_size = 9.5
    max_chars_per_line = 88

    # Gói dòng gọn để hiển thị sạch trên nhiều trang A4.
    wrapped_lines: list[str] = []
    for raw in lines:
        text_line = raw if use_unicode_font else _ascii_safe(raw)
        if not text_line:
            wrapped_lines.append("")
            continue
        words = text_line.split(" ")
        buf = ""
        for w in words:
            cand = f"{buf} {w}".strip()
            if len(cand) <= max_chars_per_line:
                buf = cand
            else:
                if buf:
                    wrapped_lines.append(buf)
                buf = w
        if buf:
            wrapped_lines.append(buf)

    page = doc.new_page(width=page_w, height=page_h)
    font_name = "vnfont" if use_unicode_font else "helv"
    if use_unicode_font:
        page.insert_font(fontname=font_name, fontfile=font_path)

    y = margin
    for line in wrapped_lines:
        if y > page_h - margin:
            page = doc.new_page(width=page_w, height=page_h)
            if use_unicode_font:
                page.insert_font(fontname=font_name, fontfile=font_path)
            y = margin
        if line:
            page.insert_text(
                (margin, y),
                line,
                fontname=font_name,
                fontsize=font_size,
            )
        y += line_height

    if use_unicode_font:
        doc.subset_fonts()
    pdf_bytes = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return pdf_bytes
