
from pathlib import Path

import streamlit as st


COMPONENT_DIR = Path(__file__).parent

HTML = (COMPONENT_DIR / "index.html").read_text(
    encoding="utf-8"
)

JS = (COMPONENT_DIR / "player.js").read_text(
    encoding="utf-8"
)

audio_player_component = st.components.v2.component(
    name="coreach_audio_player",
    html=HTML,
    js=JS,
)


def play_audio(audio_base64, playback_id, audio_type):
    result = audio_player_component(
        data={
            "audio_base64": audio_base64 or "",
            "playback_id": playback_id or "",
            "audio_type": audio_type or "",
        },
        key="coreach_audio_player",
        on_playback_ended_change=lambda: None,
        on_playback_error_change=lambda: None,
    )

    return result
