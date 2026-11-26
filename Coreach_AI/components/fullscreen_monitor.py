
import streamlit as st


HTML = """
<div>
    <h3>Giám sát toàn màn hình</h3>
    <p id="status">Chưa bật toàn màn hình</p>
    <p id="exit-count">Số lần thoát: 0</p>
    <button id="fullscreen-button">Bật toàn màn hình</button>
</div>
"""


JS = """
export default function(component) {
    const { parentElement, setStateValue, data } = component;

    const button = parentElement.querySelector("#fullscreen-button");
    const status = parentElement.querySelector("#status");
    const countDisplay = parentElement.querySelector("#exit-count");
    const isMonitoring = data?.monitoring === true;

    if (!parentElement.monitorState) {
        parentElement.monitorState = {
            exitCount: 0,
            wasFullscreen: document.fullscreenElement !== null,
            monitoring: false
        };
    }

    const monitorState = parentElement.monitorState;
    // Khi bắt đầu giám sát, cập nhật lại trạng thái fullscreen hiện tại
    if (!monitorState.monitoring && isMonitoring) {
        monitorState.wasFullscreen = document.fullscreenElement !== null;
    }

    // Nếu vừa kết thúc giám sát thì reset bộ đếm
    if (monitorState.monitoring && !isMonitoring) {
        monitorState.exitCount = 0;
    }

    monitorState.monitoring = isMonitoring;
    function updateStatus() {
        const isFullscreen = document.fullscreenElement !== null;

        status.textContent =
            "Fullscreen: " + isFullscreen +
            " | Monitoring: " + monitorState.monitoring +
            " | Was fullscreen: " + monitorState.wasFullscreen;

        button.textContent = isFullscreen
            ? "Đang bật toàn màn hình"
            : "Quay lại toàn màn hình";

        countDisplay.textContent =
            "Số lần thoát: " + monitorState.exitCount;

        setStateValue("is_fullscreen", isFullscreen);
        setStateValue("exit_count", monitorState.exitCount);
    }

    async function enterFullscreen() {
        try {
            if (!document.fullscreenElement) {
                await document.documentElement.requestFullscreen();
            }
        } catch (error) {
            status.textContent = "Không thể bật toàn màn hình: " + error.message;
            console.error(error);
        }
    }

    function handleFullscreenChange() {
        const isFullscreen = document.fullscreenElement !== null;

        if (
            monitorState.monitoring &&
            monitorState.wasFullscreen &&
            !isFullscreen
        ) {
            monitorState.exitCount += 1;
        }

        monitorState.wasFullscreen = isFullscreen;

        updateStatus();
    }

    button.addEventListener("click", enterFullscreen);

    document.addEventListener(
        "fullscreenchange",
        handleFullscreenChange
    );

    updateStatus();

    return () => {
        button.removeEventListener("click", enterFullscreen);

        document.removeEventListener(
            "fullscreenchange",
            handleFullscreenChange
        );
    };
}
"""


fullscreen_component = st.components.v2.component(
    name="fullscreen_monitor",
    html=HTML,
    js=JS
)

def render_fullscreen_monitor(component_key, monitoring):
    return fullscreen_component(
        key=component_key,
        data={"monitoring": monitoring},
        height=180,
        on_is_fullscreen_change=lambda: None,
        on_exit_count_change=lambda: None
    )
