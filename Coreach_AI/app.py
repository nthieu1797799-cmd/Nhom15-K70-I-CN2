"""Điểm khởi chạy: cấu hình giao diện tiếng Việt thống nhất và điều hướng không đăng nhập/lịch sử."""

import os
import subprocess
import sys
from pathlib import Path
from dotenv import load_dotenv

# Giữ cấu hình .env của dự án; không ghi đè biến môi trường đã có.
load_dotenv(Path(__file__).resolve().parent / ".env")
os.environ.setdefault(
    "HF_HOME", str(Path(__file__).resolve().parents[1] / ".cache" / "huggingface")
)

import streamlit as st
from streamlit import runtime


if __name__ == "__main__" and not runtime.exists():
    app_path = Path(__file__).resolve()
    os.environ.setdefault(
        "HF_HOME", str(app_path.parents[1] / ".cache" / "huggingface")
    )
    try:
        raise SystemExit(subprocess.call(
            [sys.executable, "-m", "streamlit", "run", str(app_path), *sys.argv[1:]]
        ))
    except KeyboardInterrupt:
        raise SystemExit(130) from None

# =================================
# PAGE CONFIGURATION
# =================================

icon_path = Path(__file__).resolve().parent / "assets" / "code_icon.svg"

st.set_page_config(
    page_title="Coreach AI",
    page_icon=str(icon_path) if icon_path.is_file() else ":material/code:",
    layout="wide",
    initial_sidebar_state="expanded",
)


def load_css():
    """Đọc assets/style.css và nạp CSS tập trung cho toàn ứng dụng."""
    css_path = Path(__file__).resolve().parent / "assets" / "style.css"
    with open(css_path, "r", encoding="utf-8") as f:
        st.html(f"<style>{f.read()}</style>")


load_css()

# Dọn các khóa lịch sử cũ để không khôi phục dữ liệu ngoài phạm vi phiên (FR-33, D-02).
for obsolete_key in ("session_analysis_history", "history_page", "history_detail"):
    st.session_state.pop(obsolete_key, None)

# =================================
# DEFINE PAGES (FR-33: MVP tiếng Việt thống nhất, P1 tách riêng)
# =================================

dashboard = st.Page(
    "app_pages/dashboard.py",
    title="Tổng quan",
    icon=":material/home:",
    default=True,
    help="Trạng thái lần phân tích hiện tại trong phiên và lối vào nhập CV/JD.",
)

cv_screening = st.Page(
    "app_pages/cv_screening.py",
    title="Nhập & Xác nhận CV/JD",
    icon=":material/description:",
    help="Tải hoặc dán CV/JD, kiểm tra bản xem trước và xác nhận điều kiện trước khi chấm.",
)

cv_analysis = st.Page(
    "app_pages/cv_analysis.py",
    title="Kết quả Phân tích CV",
    icon=":material/search:",
    help="Xem điểm theo nhóm 50/35/15, bằng chứng đối chiếu, mẫu tham khảo, tư vấn và xuất PDF.",
)

mock_interview = st.Page(
    "app_pages/mock_interview.py",
    title="Phỏng vấn thử (P1)",
    icon=":material/mic:",
    help="Phân hệ mở rộng giai đoạn P1: hỏi đáp phỏng vấn thử theo vị trí.",
)

interview_report = st.Page(
    "app_pages/interview_report.py",
    title="Báo cáo phỏng vấn (P1)",
    icon=":material/assessment:",
    help="Phân hệ mở rộng giai đoạn P1: tổng hợp kết quả luyện phỏng vấn.",
)

current_page = st.navigation(
    [
        dashboard,
        cv_screening,
        cv_analysis,
        mock_interview,
        interview_report,
    ],
    position="hidden",
)

with st.sidebar:
    if icon_path.is_file():
        icon_svg = icon_path.read_text(encoding="utf-8")
        st.html(f'<div class="brand-lockup">{icon_svg}<span>Coreach AI</span></div>')
    else:
        st.title(":material/code: Coreach AI")
    st.caption("Trợ lý đánh giá & tối ưu CV theo JD")

    st.divider()

    st.subheader("LUỒNG CHÍNH (MVP)")
    st.page_link(dashboard, label="Tổng quan", icon=":material/home:")
    st.page_link(cv_screening, label="Nhập & Xác nhận CV/JD", icon=":material/description:")
    st.page_link(cv_analysis, label="Kết quả Phân tích CV", icon=":material/search:")

    st.divider()

    st.subheader("MỞ RỘNG (P1)")
    st.page_link(mock_interview, label="Phỏng vấn thử", icon=":material/mic:")
    st.page_link(interview_report, label="Báo cáo phỏng vấn", icon=":material/assessment:")

    st.divider()
    st.caption("Dữ liệu chỉ lưu tạm trong phiên hiện tại.")
    st.caption("Coreach AI © 2026")

current_page.run()
