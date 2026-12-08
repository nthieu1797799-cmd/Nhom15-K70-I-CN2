import streamlit as st
from pathlib import Path

from utils.helpers import get_last_cv_result

# Load CSS
css_path = Path(__file__).resolve().parents[1] / "assets" / "style.css"

with open(css_path, "r", encoding="utf-8") as f:
    st.markdown(
        f"<style>{f.read()}</style>",
        unsafe_allow_html=True
    )

st.title(":material/search: CV Analysis")
st.write("Review how your CV was scored and what to improve.")

st.divider()

result = get_last_cv_result()

if not result or "breakdown" not in result:
    st.info("No analysis yet. Upload a CV in CV Screening first.")
    st.page_link("pages/cv_screening.py", label="Go to CV Screening →")
    st.stop()

st.subheader("Score")
st.metric("Overall score", f"{result['total']}/100")

labels = {
    "structure": "CV structure",
    "field_focus": "Clear field focus",
    "keywords": "Field keywords",
}
cols = st.columns(len(labels))
for col, (key, label) in zip(cols, labels.items()):
    value = result["breakdown"][key]
    maximum = result["breakdown_max"][key]
    col.metric(label, f"{value}/{maximum}")
    col.progress(value / maximum if maximum else 0)

st.divider()

st.subheader("Detected field")
st.write(f"**{result['field']}** (confidence {round(result['field_confidence'] * 100)}%)")
if result["other_fields"]:
    others = ", ".join(f"{name} ({round(share * 100)}%)" for name, share in result["other_fields"])
    st.caption(f"Other close fields: {others}")

st.divider()

st.subheader("CV structure")
names = {
    "email": "Email", "phone": "Phone number", "summary": "Summary / objective",
    "experience": "Experience", "education": "Education", "skills": "Skills",
}
for key, name in names.items():
    st.write(("✅ " if result["structure"].get(key) else "⚠️ ") + name)

st.divider()

st.subheader("Keywords of this field")
col1, col2 = st.columns(2)
with col1:
    st.markdown("#### ✅ Found in your CV")
    if result["matched_keywords"]:
        st.write(", ".join(result["matched_keywords"]))
    else:
        st.info("None found.")
with col2:
    st.markdown("#### ⚠️ Often in similar CVs")
    if result["missing_keywords"]:
        st.write(", ".join(result["missing_keywords"]))
    else:
        st.success("Nothing missing.")

st.divider()

st.subheader("Comments")
for comment in result.get("comments", []):
    st.write(f"- {comment}")

#10:48pm 12/02/2026
st.divider()
st.subheader("Nhận xét theo tiêu chuẩn STAR")

if result.get("star_feedback"):
    star = result["star_feedback"]
    
    # Hiển thị 2 cột
    col1, col2 = st.columns(2)
    
    with col1:
        with st.container(border=True):
            st.markdown("### S - Situation (Bối cảnh)")
            st.write(f"**Đánh giá:** {star['situation']['status']}")
            st.write(f"**Nhận xét:** {star['situation']['comment']}")
            st.info(f"**Gợi ý:** {star['situation']['suggestion']}")
            
        with st.container(border=True):
            st.markdown("### A - Action (Hành động)")
            st.write(f"**Đánh giá:** {star['action']['status']}")
            st.write(f"**Nhận xét:** {star['action']['comment']}")
            st.info(f"**Gợi ý:** {star['action']['suggestion']}")

    with col2:
        with st.container(border=True):
            st.markdown("### T - Task (Nhiệm vụ)")
            st.write(f"**Đánh giá:** {star['task']['status']}")
            st.write(f"**Nhận xét:** {star['task']['comment']}")
            st.info(f"**Gợi ý:** {star['task']['suggestion']}")
            
        with st.container(border=True):
            st.markdown("### R - Result (Kết quả)")
            st.write(f"**Đánh giá:** {star['result']['status']}")
            st.write(f"**Nhận xét:** {star['result']['comment']}")
            st.info(f"**Gợi ý:** {star['result']['suggestion']}")
else:
    st.warning("Chưa có dữ liệu phân tích STAR.")
