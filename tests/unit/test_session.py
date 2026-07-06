"""Lock-in unit tests for the Voice Live session config (pure dict builders, no network).

These pin the turn-taking and voice settings that were validated end-to-end against the
real service: multilingual French VAD, barge-in only in live mode, and the DragonHD voice.
"""
from prospector.session import _session_config, _voice_config


def test_turn_detection_is_multilingual_french():
    cfg = _session_config("instructions", "fr-FR-Vivienne:DragonHDOmniLatestNeural", live=True)
    td = cfg["turn_detection"]
    assert td["type"] == "azure_semantic_vad_multilingual"
    assert td["languages"] == ["fr-FR"]
    assert td["silence_duration_ms"] == 300


def test_barge_in_only_in_live_mode():
    live = _session_config("i", "v", live=True)
    scripted = _session_config("i", "v", live=False)
    assert live["turn_detection"]["interrupt_response"] is True
    assert scripted["turn_detection"]["interrupt_response"] is False
    # Mic clean-up is only added for the live microphone path.
    assert "input_audio_noise_reduction" in live
    assert "input_audio_noise_reduction" not in scripted


def test_voice_config_shape():
    v = _voice_config("fr-FR-Vivienne:DragonHDOmniLatestNeural")
    assert v == {
        "name": "fr-FR-Vivienne:DragonHDOmniLatestNeural",
        "type": "azure-standard",
        "temperature": 0.8,
    }
