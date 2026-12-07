"""Thành phần hiển thị góp ý cải thiện CV và ví dụ viết lại có căn cứ."""

import pandas as pd
import streamlit as st

from utils.feedback import build_feedback_rows


def render_cv_feedback(result):
    """Hiển thị tóm tắt tư vấn (LLM nếu khả dụng, hoặc quy tắc) cùng bảng góp ý chi tiết."""
    st.subheader("Tư vấn & Gợi ý cải thiện CV")
    advice = result.get("advice") or {}
    advisor_status = result.get("advisor_status", "unavailable")

    if advisor_status == "complete" and advice.get("source") == "llm":
        st.success("Đang hiển thị gợi ý từ AI Advisor đã qua kiểm chứng nguồn và quy tắc.", title="AI Advisor")
    else:
        st.caption(
            "Hiển thị gợi ý theo quy tắc từ bằng chứng CV–JD đã xác nhận (AI Advisor chưa khả dụng hoặc đã chuyển fallback). "
            "Chưa tìm thấy bằng chứng không đồng nghĩa không có kỹ năng."
        )

    if advice.get("summary"):
        st.info(advice["summary"], title="Tóm tắt đánh giá")

    strengths = advice.get("strengths") or []
    gaps = advice.get("gaps") or []
    action_plan = advice.get("action_plan") or []
    rewrites = advice.get("rewrite_examples") or []

    if strengths:
        st.markdown("**Điểm mạnh có căn cứ**")
        for item in strengths:
            st.write(f"- {item.get('message', item)} `(evidence: {', '.join(item.get('evidence_ids', [])) or '—'})`")

    if gaps or action_plan:
        st.markdown("**Kế hoạch cải thiện ưu tiên**")
        for item in action_plan or gaps:
            req_id = item.get("requirement_id", "—")
            st.write(f"- **[{req_id}]** {item.get('action') or item.get('message', item)}")

    if rewrites:
        st.markdown("**Ví dụ viết lại câu (không bịa thành tích)**")
        for rw in rewrites:
            with st.container(border=True):
                st.write(f"**Câu gốc (`{rw.get('evidence_id', '')}`):** {rw.get('original', '')}")
                st.write(f"**Gợi ý viết lại:** {rw.get('suggestion', '')}")
                if rw.get("question_for_user"):
                    st.caption(f"Câu hỏi bổ sung số liệu thực tế: {rw['question_for_user']}")

    rows = build_feedback_rows(result)
    if rows:
        st.dataframe(
            pd.DataFrame(rows),
            hide_index=True,
            width="stretch",
            key="cv_feedback_table",
            column_config={
                "Nhóm nhận xét": st.column_config.TextColumn("Nhóm nhận xét", width="small"),
                "Yêu cầu JD": st.column_config.TextColumn("Yêu cầu JD", width="medium"),
                "Bằng chứng trong CV": st.column_config.TextColumn("Bằng chứng trong CV", width="medium"),
                "Nhận xét": st.column_config.TextColumn("Nhận xét", width="large"),
                "Gợi ý cải thiện": st.column_config.TextColumn("Gợi ý cải thiện", width="large"),
            },
            alt="Bảng góp ý cải thiện theo từng yêu cầu JD",
        )
    elif not advice.get("summary"):
        st.info("Chưa có đánh giá từng yêu cầu để tạo góp ý. Hãy phân tích CV với JD có yêu cầu cụ thể.")
