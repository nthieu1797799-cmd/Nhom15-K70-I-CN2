"""Bảng STAR từ nhánh dduwc, sử dụng đúng bản chụp CV đang xem."""

from copy import deepcopy

import streamlit as st

from utils.star_grading import GradingError, grade_cv_text


def render_star_review(report: dict, snapshot: dict | None) -> None:
    """Chỉ gọi API khi bấm nút; đánh giá cách viết CV riêng với điểm khớp JD."""
    st.subheader("Đánh giá cách trình bày CV theo STAR")
    st.caption(
        "Situation: bối cảnh; Task: nhiệm vụ; Action: hành động; Result: kết quả. "
        "Điểm STAR độc lập với điểm phù hợp CV–JD. Khi bấm đánh giá, văn bản CV đã che thông tin cá nhân được gửi tới OpenAI."
    )
    valid = bool(
        snapshot and snapshot.get("cv_text") and report.get("input_hash")
        and snapshot.get("input_hash") == report.get("input_hash")
    )
    if st.button("Đánh giá STAR", key="grade_cv_star", disabled=not valid):
        try:
            with st.spinner("Đang đánh giá cách trình bày CV..."):
                assert snapshot is not None
                grade = grade_cv_text(snapshot["cv_text"])
            report["star_review"] = {"input_hash": report["input_hash"], "grade": grade}
            snapshot["result"] = deepcopy(report)
        except GradingError as exc:
            st.warning(str(exc))

    review = report.get("star_review") or {}
    if not valid or review.get("input_hash") != report.get("input_hash"):
        st.info("Bấm Đánh giá STAR để xem góp ý cho CV trong lần phân tích hiện tại.")
        return
    grade = review["grade"]
    st.metric("Điểm trình bày STAR", f"{grade['overall']:g}/10")
    names = {"situation": "Bối cảnh (Situation)", "task": "Nhiệm vụ (Task)", "action": "Hành động (Action)", "result": "Kết quả (Result)"}
    for key, label in names.items():
        comp = grade["analysis"][key]
        with st.container(border=True):
            c_title, c_score = st.columns([4, 1])
            c_title.markdown(f"**{label}**")
            c_score.markdown(f"**{comp['score']}/10**")
            st.caption(f"Bằng chứng trong CV: {comp['evidence'] or 'Chưa tìm thấy bằng chứng rõ ràng'}")
            st.write(f"**Gợi ý cải thiện:** {comp['suggestion']}")
    st.info(grade["summary"], title="Nhận xét tổng quát STAR")
    st.markdown("**Ví dụ viết lại (không bịa số liệu)**")
    st.write(grade["rewritten_example"])
