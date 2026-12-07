"""Trang kết quả phân tích: điểm 50/35/15, bằng chứng chi tiết, mẫu tham khảo, tư vấn và xuất PDF (SC-04, SC-05)."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import altair as alt
import pandas as pd
import streamlit as st

from components.cv_feedback import render_cv_feedback
from utils.contracts import JDRequirement
from utils.industries import classify_industry
from utils.policy import GROUP_LABELS_VI, PRIORITY_LABELS_VI, STATUS_LABELS_VI


def _format_local_timestamp(iso_str: str) -> str:
    """Chuyển dấu thời gian UTC ISO-8601 sang giờ Việt Nam (GMT+7) dễ đọc."""
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        vn_dt = dt.astimezone(timezone(timedelta(hours=7)))
        return vn_dt.strftime("%d/%m/%Y %H:%M:%S (GMT+7)")
    except Exception:
        return iso_str


def _refresh_report_status(report: dict) -> None:
    """Cập nhật trạng thái chung của báo cáo sau khi thử lại truy xuất hoặc advisor."""
    scores = report.get("scores", {})
    if scores.get("overall") is None:
        report["report_status"] = "needs_confirmation"
        return
    ret_st = report.get("retrieval_status", "unavailable")
    adv_st = report.get("advisor_status", "unavailable")
    has_matcher_warn = any(w.get("code") == "MATCHER_UNAVAILABLE" for w in report.get("warnings", []))
    if ret_st in {"unavailable", "error"} or adv_st != "complete" or has_matcher_warn:
        report["report_status"] = "partial"
    else:
        report["report_status"] = "complete"

st.title(":material/search: Kết quả Phân tích CV")
st.write("Báo cáo đánh giá có căn cứ từ bản chụp CV/JD đã xác nhận trong phiên hiện tại.")

st.divider()

result = st.session_state.get("match_result")
snapshot = st.session_state.get("analysis_snapshot")
if result is None:
    st.info(
        "Chưa có kết quả phân tích hợp lệ trong phiên hiện tại (hoặc kết quả cũ đã hết hiệu lực do thay đổi đầu vào).",
        title="Chưa có kết quả",
    )
    st.page_link("app_pages/cv_screening.py", label="Quay lại Nhập & Xác nhận CV/JD →")
    st.stop()

scores = result.get("scores", {})
mandatory = result.get("mandatory", {})
criteria = result.get("criteria", [])
evidences = result.get("evidences", {})

gate_labels = {
    "pass": "Đạt",
    "fail": "Chưa đạt",
    "pending": "Chờ làm rõ",
    "not_applicable": "Không áp dụng",
}
report_status_labels = {
    "complete": "Đầy đủ",
    "partial": "Khả dụng một phần",
    "needs_confirmation": "Cần xác nhận",
}

if scores.get("overall") is None:
    overall_display = f"{scores.get('lower_bound', 0):.1f}–{scores.get('upper_bound', 0):.1f}%"
else:
    overall_display = f"{float(scores['overall']):.1f}%"

m1, m2 = st.columns(2)
m1.metric("Điểm tổng thể", overall_display, border=True, height="stretch")
m2.metric("Độ phủ dữ liệu", f"{float(scores.get('coverage', 0)):.1f}%", border=True, height="stretch")

m3, m4 = st.columns(2)
m3.metric(
    "Điều kiện bắt buộc",
    gate_labels.get(mandatory.get("mandatory_gate", "not_applicable"), "—"),
    border=True,
    height="stretch",
)
m4.metric(
    "Trạng thái báo cáo",
    report_status_labels.get(result.get("report_status", "complete"), "—"),
    border=True,
    height="stretch",
)

for warn in result.get("warnings", []):
    st.warning(f"[{warn.get('code', 'WARNING')}] {warn.get('message', '')}")

if mandatory.get("issues"):
    with st.expander(f"Chi tiết điều kiện bắt buộc chưa đạt/chờ làm rõ ({len(mandatory['issues'])})"):
        for issue in mandatory["issues"]:
            st.write(
                f"- **{issue['requirement']}** (`{issue['requirement_id']}`): "
                f"{STATUS_LABELS_VI.get(issue['status'], issue['status'])}"
            )

tab_eval, tab_advice, tab_samples, tab_export, tab_star = st.tabs([
    "Đánh giá chi tiết",
    "Tư vấn & Viết lại",
    "Mẫu tham khảo",
    "Xuất PDF & Phiên bản",
    "Đánh giá STAR",
])

with tab_star:
    from components.star_review import render_star_review

    render_star_review(result, snapshot)

with tab_eval:
    st.subheader("Điểm thành phần theo nhóm (50 / 35 / 15)")
    groups = scores.get("groups", {})
    group_rows = []
    chart_rows = []
    for g_key in ("skills", "experience", "education"):
        g = groups.get(g_key, {})
        if not g.get("applicable", False):
            group_rows.append({
                "Nhóm": g.get("label", g_key),
                "Trọng số gốc": f"{int(g.get('base_weight', 0) * 100)}%",
                "Trọng số thực tế": "N/A",
                "Điểm": "N/A",
                "Số tiêu chí": 0,
            })
        else:
            score_val = g.get("score")
            score_str = (
                f"{g['lower_bound']:.1f}–{g['upper_bound']:.1f}"
                if score_val is None
                else f"{float(score_val):.1f}"
            )
            group_rows.append({
                "Nhóm": g.get("label", g_key),
                "Trọng số gốc": f"{int(g.get('base_weight', 0) * 100)}%",
                "Trọng số thực tế": f"{g.get('effective_weight', 0) * 100:.1f}%",
                "Điểm": score_str,
                "Số tiêu chí": g.get("count", 0),
            })
            chart_rows.append({
                "Nhóm": g.get("label", g_key),
                "Điểm": float(score_val) if score_val is not None else float(g.get("lower_bound", 0)),
            })

    st.dataframe(
        pd.DataFrame(group_rows),
        hide_index=True,
        width="stretch",
        alt="Bảng điểm thành phần theo nhóm kỹ năng, kinh nghiệm và học vấn",
    )
    if chart_rows:
        chart_df = pd.DataFrame(chart_rows)
        bars = (
            alt.Chart(chart_df)
            .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, size=56, color="#4f46e5")
            .encode(
                x=alt.X("Nhóm:N", sort=None, axis=alt.Axis(labelAngle=0, labelLimit=240, title=None)),
                y=alt.Y("Điểm:Q", scale=alt.Scale(domain=[0, 100]), axis=alt.Axis(title="Điểm (/100)")),
                tooltip=["Nhóm:N", alt.Tooltip("Điểm:Q", format=".1f")],
            )
        )
        labels = bars.mark_text(dy=-8, fontWeight="bold", color="#1f2937").encode(
            text=alt.Text("Điểm:Q", format=".1f")
        )
        st.altair_chart((bars + labels).properties(height=280), width="stretch")

    st.divider()
    st.subheader("Bảng đối chiếu từng yêu cầu JD")
    f_col1, f_col2 = st.columns(2)
    with f_col1:
        group_filter = st.pills(
            "Lọc theo nhóm",
            ["skills", "experience", "education"],
            selection_mode="multi",
            format_func=lambda g: GROUP_LABELS_VI.get(g, g),
            key="filter_group",
        )
    with f_col2:
        status_filter = st.pills(
            "Lọc theo trạng thái",
            ["matched", "partial", "not_met", "not_found", "unknown"],
            selection_mode="multi",
            format_func=lambda s: STATUS_LABELS_VI.get(s, s),
            key="filter_status",
        )

    filtered = [
        row for row in criteria
        if (not group_filter or row.get("group") in group_filter)
        and (not status_filter or row.get("status") in status_filter)
    ]

    criteria_table = [
        {
            "Mã": row.get("requirement_id", ""),
            "Yêu cầu JD": row.get("requirement", ""),
            "Nhóm": GROUP_LABELS_VI.get(row.get("group", ""), row.get("group", "")),
            "Ưu tiên": PRIORITY_LABELS_VI.get(row.get("priority", ""), row.get("priority", "")),
            "Trạng thái": STATUS_LABELS_VI.get(row.get("status", ""), row.get("status", "")),
            "Lý do": row.get("explanation", ""),
            "Bằng chứng CV": row.get("evidence") or "—",
        }
        for row in filtered
    ]
    if criteria_table:
        st.dataframe(
            pd.DataFrame(criteria_table),
            hide_index=True,
            width="stretch",
            column_config={
                "Mã": st.column_config.TextColumn("Mã", width="small"),
                "Yêu cầu JD": st.column_config.TextColumn("Yêu cầu JD", width="medium"),
                "Nhóm": st.column_config.TextColumn("Nhóm", width="small"),
                "Ưu tiên": st.column_config.TextColumn("Ưu tiên", width="small"),
                "Trạng thái": st.column_config.TextColumn("Trạng thái", width="small"),
                "Lý do": st.column_config.TextColumn("Lý do", width="large"),
                "Bằng chứng CV": st.column_config.TextColumn("Bằng chứng CV", width="large"),
            },
            alt="Bảng đối chiếu chi tiết từng yêu cầu JD với bằng chứng CV",
        )
    else:
        st.info("Không có tiêu chí nào khớp bộ lọc đang chọn.")

    st.subheader("Chi tiết bằng chứng & điều kiện con")
    for row in filtered:
        label = f"[{row.get('requirement_id')}] {row.get('requirement')} — {STATUS_LABELS_VI.get(row.get('status', ''), '')}"
        with st.expander(label):
            st.write(f"**Mã lý do:** `{row.get('reason_code', '')}`")
            st.write(f"**Diễn giải:** {row.get('explanation', '')}")
            src_ids = row.get("source_evidence_ids", [])
            if src_ids:
                st.write("**Câu nguồn JD:**")
                for eid in src_ids:
                    ev = evidences.get(eid)
                    if ev:
                        st.caption(f"[{eid}] ({ev.get('section', '')}) {ev.get('quote', '')}")
            ev_ids = row.get("evidence_ids", [])
            if ev_ids:
                st.write("**Bằng chứng CV:**")
                for eid in ev_ids:
                    ev = evidences.get(eid)
                    if ev:
                        st.caption(f"[{eid}] ({ev.get('section', '')}) {ev.get('quote', '')}")
            if row.get("component_checks"):
                st.write("**Các điều kiện con (AND/OR):**")
                for child in row["component_checks"]:
                    st.write(
                        f"- {child.get('label')}: **{STATUS_LABELS_VI.get(child.get('status', ''), child.get('status'))}** "
                        f"(`{child.get('reason_code')}`) — {child.get('explanation')}"
                    )

    keywords = result.get("keywords", {})
    if any(keywords.values()):
        st.divider()
        st.subheader("Tổng hợp từ khóa theo nhóm trạng thái")
        kw_cols = st.columns(4)
        kw_cols[0].markdown(f"**Đã khớp ({len(keywords.get('matched', []))})**")
        kw_cols[0].caption(", ".join(keywords.get("matched", [])) or "—")
        kw_cols[1].markdown(f"**Liên quan / Cần làm rõ ({len(keywords.get('related_needs_clarification', []))})**")
        kw_cols[1].caption(", ".join(keywords.get("related_needs_clarification", [])) or "—")
        kw_cols[2].markdown(f"**Chưa thấy ({len(keywords.get('not_found', []))})**")
        kw_cols[2].caption(", ".join(keywords.get("not_found", [])) or "—")
        kw_cols[3].markdown(f"**Chưa đạt rõ ({len(keywords.get('explicitly_not_met', []))})**")
        kw_cols[3].caption(", ".join(keywords.get("explicitly_not_met", [])) or "—")

with tab_advice:
    render_cv_feedback(result)
    if snapshot:
        adv_col1, _ = st.columns([1, 3])
        with adv_col1:
            if st.button("Chạy lại AI Advisor", key="retry_advisor"):
                try:
                    from utils.feedback import generate_structured_advice

                    with st.spinner("Đang gọi AI Advisor..."):
                        advice_res = generate_structured_advice(
                            report=result,
                            cv_text=snapshot.get("cv_text", ""),
                            jd_text=snapshot.get("jd_text", ""),
                            expected_input_hash=snapshot.get("input_hash"),
                        )
                    current_snap = st.session_state.get("analysis_snapshot")
                    if current_snap and current_snap.get("input_hash") == result.get("input_hash"):
                        result["advice"] = advice_res["advice"]
                        result["advisor_status"] = advice_res["advisor_status"]
                        _refresh_report_status(result)
                        current_snap["result"] = deepcopy(result)
                        st.rerun()
                except Exception as exc:
                    st.warning(f"Chưa chạy lại được AI Advisor: {exc}")

with tab_samples:
    st.subheader("Mẫu tham khảo liên quan (SC-05)")
    samples = result.get("samples", {})
    retrieval_status = result.get("retrieval_status", "unavailable")
    st.caption(
        samples.get(
            "disclaimer",
            "Mẫu tham khảo, chưa xác minh tuyển dụng. Không làm thay đổi điểm trực tiếp CV-JD.",
        )
    )
    if snapshot and snapshot.get("jd_requirements"):
        if st.button("Thử lại truy xuất mẫu", key="retry_retrieval"):
            try:
                from utils.retrieval import clear_index_cache, infer_industry_for_jd, retrieve_samples_for_jd

                clear_index_cache()
                reqs = [JDRequirement.from_dict(r) for r in snapshot["jd_requirements"]]
                pos = snapshot.get("job_position") or result.get("job_position") or ""
                ind_code = infer_industry_for_jd(reqs, job_position=pos)
                with st.spinner("Đang truy xuất lại kho mẫu..."):
                    samples_res = retrieve_samples_for_jd(
                        reqs,
                        job_position=pos,
                        industry_code=ind_code,
                    )
                current_snap = st.session_state.get("analysis_snapshot")
                if current_snap and current_snap.get("input_hash") == result.get("input_hash"):
                    result["samples"] = samples_res["samples"]
                    result["retrieval_status"] = samples_res["retrieval_status"]
                    _refresh_report_status(result)
                    current_snap["result"] = deepcopy(result)
                    st.rerun()
            except Exception as exc:
                st.warning(f"Chưa truy xuất lại được mẫu: {exc}")

    for reason in samples.get("reasons", []):
        st.caption(f"Ghi chú truy xuất: {reason}")

    if retrieval_status in {"unavailable", "error"}:
        st.info(
            "Chưa truy xuất được mẫu tham khảo (chỉ mục mẫu cục bộ chưa khả dụng). "
            "Kết quả chấm trực tiếp CV–JD vẫn giữ nguyên giá trị."
        )
    elif retrieval_status == "empty" or (not samples.get("jd_samples") and not samples.get("cv_samples")):
        st.info("Không tìm thấy mẫu đạt ngưỡng liên quan phù hợp cho JD này (không ép đủ 3 mẫu).")
    else:
        sc_jd, sc_cv = st.columns(2)
        with sc_jd:
            st.markdown(f"**JD mẫu liên quan ({len(samples.get('jd_samples', []))} mẫu)**")
            for item in samples.get("jd_samples", []):
                with st.container(border=True):
                    st.markdown(f"**{item.get('title', 'JD mẫu')}** · `{item.get('sample_id')}`")
                    st.caption(f"Nguồn: {item.get('source', '')} · Ngành: {item.get('industry_code') or 'chưa phân nhóm'}")
                    st.write(f"*Lý do chọn:* {item.get('reason', '')}")
                    st.text(item.get("snippet", ""))
            if not samples.get("jd_samples"):
                st.caption("Không có JD mẫu đạt ngưỡng liên quan.")

        with sc_cv:
            st.markdown(f"**CV mẫu liên quan ({len(samples.get('cv_samples', []))} mẫu)**")
            for item in samples.get("cv_samples", []):
                with st.container(border=True):
                    st.markdown(f"**{item.get('title', 'CV mẫu ẩn danh')}** · `{item.get('sample_id')}`")
                    st.caption(f"Nguồn: {item.get('source', '')} · Ngành: {item.get('industry_code') or 'chưa phân nhóm'}")
                    st.write(f"*Lý do chọn:* {item.get('reason', '')}")
                    st.text(item.get("snippet", ""))
            if not samples.get("cv_samples"):
                st.caption("Không có CV mẫu đạt ngưỡng liên quan.")

with tab_export:
    st.subheader("Xuất báo cáo PDF & Thông tin truy vết")
    st.write(
        "Báo cáo PDF được xuất từ đúng bản chụp đang xem, không gọi lại mô hình và không tạo kho lịch sử bền vững."
    )
    try:
        from utils.pdf_export import export_analysis_pdf

        pdf_bytes = export_analysis_pdf(result, snapshot=snapshot)
        st.download_button(
            "Tải báo cáo PDF",
            data=pdf_bytes,
            file_name=f"coreach_report_{result.get('request_id', 'snapshot')[:8]}.pdf",
            mime="application/pdf",
            type="primary",
            key="download_pdf_report",
        )
    except Exception as exc:
        st.warning(f"Chưa thể xuất PDF lúc này: {exc}")

    st.table(
        {
            "Mã yêu cầu (request_id)": result.get("request_id", ""),
            "Mã băm đầu vào (input_hash)": result.get("input_hash", "")[:16] + "...",
            "Thời điểm phân tích": _format_local_timestamp(result.get("analyzed_at", "")),
            "Phiên bản schema": result.get("schema_version", ""),
            "Phiên bản chính sách": result.get("policy_version", ""),
            "Phiên bản chỉ mục": str(result.get("index_version") or "—"),
        },
        border="horizontal",
        width="content",
    )
    st.page_link("app_pages/cv_screening.py", label="← Quay lại sửa CV/JD hoặc chạy lại")
