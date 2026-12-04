"""Thành phần DVS ghi nhận sự kiện thoát toàn màn hình trong phiên phỏng vấn."""

import streamlit as st

HTML = """
<div>
    <p id="status" role="status" aria-live="polite">Chưa bật toàn màn hình</p>
    <p id="exit-count">Số lần thoát: 0</p>
    <button id="fullscreen-button" type="button">Bật toàn màn hình</button>
</div>
"""

JS = """
export default function(component) {
    const { parentElement, setStateValue, data } = component;
    const button = parentElement.querySelector('#fullscreen-button');
    const status = parentElement.querySelector('#status');
    const countDisplay = parentElement.querySelector('#exit-count');
    const state = parentElement.monitorState ??= {
        exitCount: data?.exitCount ?? 0,
        wasFullscreen: document.fullscreenElement !== null,
        monitoring: false,
        sentFullscreen: undefined,
        sentCount: undefined,
    };
    state.exitCount = Math.max(state.exitCount, data?.exitCount ?? 0);
    if (!state.monitoring && data?.monitoring) {
        state.wasFullscreen = document.fullscreenElement !== null;
    }
    state.monitoring = data?.monitoring === true;

    function updateStatus() {
        const full = document.fullscreenElement !== null;
        status.textContent = full ? 'Đang bật toàn màn hình' : 'Chưa bật toàn màn hình';
        button.textContent = full ? 'Đang bật toàn màn hình' : 'Bật toàn màn hình';
        button.disabled = full || !document.fullscreenEnabled;
        if (!document.fullscreenEnabled) status.textContent = 'Trình duyệt chưa cho phép toàn màn hình. Bạn vẫn có thể dùng chế độ luyện tập.';
        countDisplay.textContent = 'Số lần thoát: ' + state.exitCount;
        if (state.sentFullscreen !== full) {
            state.sentFullscreen = full;
            setStateValue('is_fullscreen', full);
        }
        if (state.sentCount !== state.exitCount) {
            state.sentCount = state.exitCount;
            setStateValue('exit_count', state.exitCount);
        }
    }
    async function enterFullscreen() {
        try { await document.documentElement.requestFullscreen(); }
        catch { status.textContent = 'Không bật được toàn màn hình. Hãy thử lại bằng nút này.'; }
    }
    function onFullscreenChange() {
        const full = document.fullscreenElement !== null;
        if (state.monitoring && state.wasFullscreen && !full) state.exitCount++;
        state.wasFullscreen = full;
        updateStatus();
    }
    function onVisibilityChange() {
        if (state.monitoring && document.hidden) {
            state.exitCount++;
            updateStatus();
        }
    }
    button.addEventListener('click', enterFullscreen);
    document.addEventListener('fullscreenchange', onFullscreenChange);
    document.addEventListener('visibilitychange', onVisibilityChange);
    updateStatus();
    return () => {
        button.removeEventListener('click', enterFullscreen);
        document.removeEventListener('fullscreenchange', onFullscreenChange);
        document.removeEventListener('visibilitychange', onVisibilityChange);
    };
}
"""

fullscreen_component = st.components.v2.component("fullscreen_monitor", html=HTML, js=JS)


def render_fullscreen_monitor(
    component_key: str,
    monitoring: bool,
    *,
    exit_count: int = 0,
    is_fullscreen: bool = False,
):
    """Gửi bộ đếm của phiên sang trình duyệt; không ghi hình hay lưu dữ liệu ra ngoài."""
    return fullscreen_component(
        key=component_key,
        data={"monitoring": monitoring, "exitCount": exit_count},
        height=150,
        default={"is_fullscreen": is_fullscreen, "exit_count": exit_count},
        on_is_fullscreen_change=lambda: None,
        on_exit_count_change=lambda: None,
    )
