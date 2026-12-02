"""Tầng tài khoản: lấy danh tính OIDC đã xác thực từ Streamlit và ánh xạ sang users."""
import streamlit as st

from utils.database import DatabaseError, get_or_create_user


def render_account():
    """Vẽ khu vực đăng nhập/đăng xuất, ánh xạ tài khoản vào MySQL và xóa dữ liệu phiên khi đổi danh tính."""
    claims = st.user.to_dict()
    identity = (claims.get("iss"), claims.get("sub")) if claims.get("is_logged_in") else None
    if st.session_state.get("account_identity") != identity:
        # Xóa dữ liệu riêng của phiên khi đổi tài khoản; không xóa dữ liệu trong MySQL.
        st.session_state.clear()
        st.session_state["account_identity"] = identity
        st.rerun()
    st.session_state.setdefault("current_user", None)
    st.session_state.setdefault("account_error", None)
    if identity:
        if not all(identity):
            st.session_state["account_error"] = "Nhà cung cấp đăng nhập thiếu iss/sub."
        elif st.session_state["current_user"] is None:
            try:
                st.session_state["current_user"] = get_or_create_user(
                    *identity, claims.get("name", "Người dùng")
                )
                st.session_state["account_error"] = None
            except DatabaseError as exc:
                st.session_state["account_error"] = str(exc)
        st.caption(f"Tài khoản: {claims.get('name', 'Người dùng')}")
        if st.button("Đăng xuất", key="logout_account"):
            st.session_state.clear()
            st.logout()
    else:
        st.caption("Đăng nhập để tự lưu và xem lịch sử cá nhân.")
        try:
            configured = bool(st.secrets.get("auth", {}).get("client_id"))
        except FileNotFoundError:
            configured = False
        if configured:
            if st.button("Đăng nhập", key="login_account"):
                st.login()
        else:
            st.caption("Nhóm cần cấu hình đăng nhập theo README để bật lịch sử cá nhân.")
    if st.session_state["account_error"]:
        st.warning(st.session_state["account_error"])


def current_user_id():
    """Trả ID nội bộ của tài khoản đang đăng nhập; trả None khi là khách hoặc chưa ánh xạ được vào MySQL."""
    user = st.session_state.get("current_user")
    return user["id"] if user else None
