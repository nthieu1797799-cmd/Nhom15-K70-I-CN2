
export default function (component) {
    const {
        parentElement,
        data,
        setTriggerValue
    } = component;

    const player = parentElement.querySelector("#coreach-audio");

    if (!player) {
        return;
    }

    // Nhận dữ liệu âm thanh từ Python
    const audioBase64 = data?.audio_base64;
    const playbackId = data?.playback_id;
    const audioType = data?.audio_type;

    // Chỉ phát khi có âm thanh mới
    // Tránh phát lại khi Streamlit rerun
    if (
        audioBase64 &&
        playbackId &&
        player.dataset.playbackId !== playbackId
    ) {
        player.dataset.playbackId = playbackId;
        player.dataset.audioType = audioType || "";

        player.src = `data:audio/mp3;base64,${audioBase64}`;

        player.play().catch((error) => {
            console.error("Không thể phát âm thanh:", error);

            setTriggerValue("playback_error", {
                playback_id: playbackId,
                message: error.message
            });
        });
    }

    // Khi âm thanh phát xong
    player.onended = () => {
        setTriggerValue("playback_ended", {
            playback_id: player.dataset.playbackId,
            audio_type: player.dataset.audioType
        });
    };
}
