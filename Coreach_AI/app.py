"""Điểm khởi chạy: cấu hình giao diện, điều hướng trang và hiển thị tài khoản chung."""

import os
import subprocess
import sys
from pathlib import Path
from dotenv import load_dotenv

# Giữ cấu hình .env của nhánh Huy; không ghi đè biến môi trường đã có.
load_dotenv(Path(__file__).resolve().parent / ".env")

import streamlit as st
from streamlit import runtime
from utils.auth import render_account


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
    initial_sidebar_state="expanded"
)

# =================================
# LOAD CSS 
# =================================

def load_css():
    """Đọc assets/style.css và đưa CSS vào trang Streamlit; hàm tự viết, không trả dữ liệu."""
    css_path = Path(__file__).resolve().parent / "assets" / "style.css"

    with open(css_path, "r", encoding="utf-8") as f:
        st.markdown(
            f"<style>{f.read()}</style>",
            unsafe_allow_html=True
        )

load_css()

# =================================
# DEFINE PAGES
# =================================

dashboard = st.Page(
    "app_pages/dashboard.py",
    title="Dashboard",
    icon=":material/home:",
    default=True
)

cv_screening = st.Page(
    "app_pages/cv_screening.py",
    title="CV Screening",
    icon=":material/description:"
)

cv_analysis = st.Page(
    "app_pages/cv_analysis.py",
    title="CV Analysis",
    icon=":material/search:"
)

mock_interview = st.Page(
    "app_pages/mock_interview.py",
    title="Mock Interview",
    icon=":material/mic:"
)

interview_report = st.Page(
    "app_pages/interview_report.py",
    title="Interview Report",
    icon=":material/assessment:"
)

analysis_history = st.Page(
    "app_pages/analysis_history.py", title="Lịch sử phân tích", icon=":material/history:"
)

# =================================
# NAVIGATION
# =================================

current_page = st.navigation(
    [
        dashboard,
        cv_screening,
        cv_analysis,
        mock_interview,
        interview_report,
        analysis_history,
    ],
    position="hidden"
)

# =================================
# SHARED SIDEBAR
# =================================

with st.sidebar:

    if icon_path.is_file():
        icon_svg = icon_path.read_text(encoding="utf-8")
        st.markdown(f'<div class="brand-lockup">{icon_svg}<span>Coreach AI</span></div>', unsafe_allow_html=True)
    else:
        st.title(":material/code: Coreach AI")
    st.caption("AI Career Assistant")

    st.divider()

    st.subheader("WORKSPACE")

    st.page_link(dashboard, label="Dashboard", icon=":material/home:")
    st.page_link(cv_screening, label="CV Screening", icon=":material/description:")
    st.page_link(cv_analysis, label="CV Analysis", icon=":material/search:")
    st.page_link(mock_interview, label="Mock Interview", icon=":material/mic:")
    st.page_link(interview_report, label="Interview Report", icon=":material/assessment:")
    st.page_link(analysis_history, label="Lịch sử phân tích", icon=":material/history:")

    st.divider()

    # Giữ khu vực SETTINGS và nút Settings theo giao diện nhánh Gia Huy.
    st.subheader("SETTINGS")
    st.button("Settings", icon=":material/settings:", width="stretch", key="workspace_settings")

    st.divider()

    st.subheader("Tài khoản")
    render_account()

    st.divider()

    st.caption("Coreach AI © 2026")

# =================================
# RUN CURRENT PAGE
# =================================

current_page.run()
