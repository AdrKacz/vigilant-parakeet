"""Lock-in unit tests for the Voice Live session config (pure dict builders, no network).

These pin the turn-taking and voice settings that were validated end-to-end against the
real service: multilingual French VAD, barge-in only in live mode, and the native/Azure
voice mapping.
"""
from prospector.session import _session_config, parse_voice


def test_turn_detection_is_multilingual_french():
    cfg = _session_config("instructions", "marin", live=True)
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


def test_native_voice_maps_to_openai():
    # A bare native gpt-realtime name uses the model's own expressive audio.
    assert parse_voice("marin") == {"type": "openai", "name": "marin"}
    assert parse_voice("openai:cedar") == {"type": "openai", "name": "cedar"}


def test_azure_voice_maps_to_azure_standard():
    # Anything else is an Azure text-to-speech voice.
    assert parse_voice("fr-FR-Vivienne:DragonHDOmniLatestNeural") == {
        "name": "fr-FR-Vivienne:DragonHDOmniLatestNeural",
        "type": "azure-standard",
        "temperature": 0.8,
    }
    forced = parse_voice("azure:fr-FR-DeniseNeural")
    assert forced["type"] == "azure-standard"
    assert forced["name"] == "fr-FR-DeniseNeural"
