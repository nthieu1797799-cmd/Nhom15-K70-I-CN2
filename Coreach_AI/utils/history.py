"""Điều phối lưu kết quả: tạo bản chụp, tự lưu khi đăng nhập và cho thử lưu lại."""
from copy import deepcopy
from uuid import uuid4

import streamlit as st

from utils.auth import current_user_id
from utils.database import DatabaseError, save_analysis


def record_analysis(cv_text, jd_text, filename, file_type, job_position, company, result):
    """Tạo bản chụp độc lập của CV/JD/kết quả trong session; tạo mã yêu cầu mới và tự gọi persist_analysis nếu có tài khoản."""
    st.session_state["analysis_snapshot"] = {
        "request_id": str(uuid4()), "cv_text": cv_text, "jd_text": jd_text,
        "cv_filename": filename, "cv_file_type": file_type,
        "job_position": job_position, "company": company, "result": deepcopy(result),
    }
    st.session_state["analysis_owner"] = current_user_id()
    st.session_state["analysis_saved_id"] = None
    st.session_state["analysis_save_error"] = None
    if current_user_id() is not None:
        persist_analysis()


def persist_analysis():
    """Ghi bản chụp chưa lưu của đúng chủ sở hữu; giữ lỗi trong session để thử lại mà không chạy model lần nữa."""
    user_id = current_user_id()
    if user_id is None or user_id != st.session_state.get("analysis_owner"):
        return
    if st.session_state.get("analysis_saved_id") is not None:
        return
    try:
        st.session_state["analysis_saved_id"] = save_analysis(
            user_id, st.session_state["analysis_snapshot"]
        )
        st.session_state["analysis_save_error"] = None
    except DatabaseError as exc:
        st.session_state["analysis_save_error"] = str(exc)


def render_save_status():
    """Hiển thị đã lưu, chỉ lưu tạm hoặc lỗi lưu; nút thử lại gọi persist_analysis cho cùng bản chụp."""
    if st.session_state.get("analysis_save_error"):
        st.warning("Phân tích thành công nhưng chưa lưu lịch sử. " + st.session_state["analysis_save_error"])
        if st.button("Thử lưu lại", key="retry_history_save"):
            persist_analysis()
            st.rerun()
    elif st.session_state.get("analysis_saved_id") is not None:
        st.caption(f"Đã lưu lịch sử #{st.session_state['analysis_saved_id']}.")
    elif st.session_state.get("analysis_snapshot"):
        st.caption("Kết quả của khách chỉ giữ trong phiên này. Đăng nhập trước lần phân tích tiếp theo để lưu lịch sử.")
