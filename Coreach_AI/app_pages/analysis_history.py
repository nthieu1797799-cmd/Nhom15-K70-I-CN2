"""Trang lịch sử: đọc danh sách và chi tiết các lần kiểm tra của tài khoản hiện tại."""
from datetime import timezone, timedelta

import streamlit as st

from utils.auth import current_user_id
from utils.database import DatabaseError, get_analysis, history_summary, list_history
from components.cv_feedback import render_cv_feedback


st.title("Lịch sử phân tích CV")
user_id = current_user_id()
if user_id is None:
    st.info("Đăng nhập ở thanh bên để xem lịch sử cá nhân.")
    st.stop()

try:
    summary = history_summary(user_id)
    total = int(summary["total"])
    if not total:
        st.info("Bạn chưa có lịch sử phân tích.")
        st.stop()
    page_count = (total + 19) // 20
    page = st.number_input("Trang", min_value=1, max_value=page_count, step=1, key="history_page")
    rows = list_history(user_id, limit=20, offset=(int(page) - 1) * 20)
    st.caption(f"{total} lần phân tích · Thời gian hiển thị theo giờ Việt Nam (UTC+7).")
    vn_tz = timezone(timedelta(hours=7))
    for row in rows:
        row["created_at"] = row["created_at"].replace(tzinfo=timezone.utc).astimezone(vn_tz).strftime("%d/%m/%Y %H:%M")
    st.dataframe(rows, hide_index=True)
    options = {row["id"]: row for row in rows}
    selected = st.selectbox(
        "Xem chi tiết lần phân tích", list(options), index=None, key="history_detail",
        format_func=lambda value: f"#{value} · {options[value]['cv_filename']} · {options[value]['created_at']}",
    )
    if selected in options:
        record = get_analysis(user_id, selected)
        if record is None:
            st.warning("Không tìm thấy bản ghi thuộc tài khoản của bạn.")
        else:
            st.metric("Mức độ phù hợp", f"{record['overall_score']:g}%")
            st.write(f"Vị trí: {record['job_position']} · Công ty: {record['company']}")
            st.subheader("CV đã sử dụng")
            st.text(record["cv_text"])
            st.subheader("JD đã sử dụng")
            st.text(record["jd_text"])
            st.subheader("Đánh giá chi tiết")
            st.dataframe(record["criteria"], hide_index=True)
            # Dựa vào bản chấm cũ; không chạy model/API khi mở lại lịch sử.
            render_cv_feedback(record)
except DatabaseError as exc:
    st.error(str(exc))
