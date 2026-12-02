"""Bảng góp ý chung cho trang kết quả hiện tại và trang xem lịch sử."""
import streamlit as st
# Hàm nội bộ: chuyển kết quả chấm thành các dòng góp ý có căn cứ.
from utils.feedback import build_feedback_rows


def render_cv_feedback(result):
    """Hiển thị bảng nhận xét ngay dưới bảng kết quả; hiện là gợi ý theo quy tắc, chưa phải phản hồi từ API."""
    st.subheader("Góp ý cải thiện CV")
    st.caption("Gợi ý sơ bộ từ kết quả đối chiếu CV–JD. Chưa tìm thấy bằng chứng không đồng nghĩa với không có kỹ năng.")
    rows = build_feedback_rows(result)
    if rows:
        st.dataframe(rows, hide_index=True, key="cv_feedback_table")
    else:
        st.info("Chưa có đánh giá từng yêu cầu để tạo góp ý. Hãy phân tích CV với JD có yêu cầu cụ thể.")
