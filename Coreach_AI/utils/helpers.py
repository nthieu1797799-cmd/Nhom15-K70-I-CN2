from datetime import datetime

import streamlit as st


def save_cv_result(result: dict, job_position: str, company: str) -> None:
    st.session_state["last_cv_result"] = result
    st.session_state.setdefault("cv_history", []).append({
        "position": job_position or "Unspecified position",
        "company": company or "Unspecified company",
        "score": result["overall_score"],
        "time": datetime.now().strftime("%H:%M %d/%m/%Y"),
    })


def get_last_cv_result() -> dict | None:
    return st.session_state.get("last_cv_result")


def get_cv_history() -> list:
    return st.session_state.get("cv_history", [])


def average_cv_score() -> int:
    history = get_cv_history()
    if not history:
        return 0
    return round(sum(item["score"] for item in history) / len(history))