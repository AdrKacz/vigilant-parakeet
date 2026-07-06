"""End-to-end test against the REAL Azure Voice Live service (nothing mocked).

Per this repo's testing philosophy (see AGENTS.md), this is the primary proof the tool
works. It is skipped automatically when Azure credentials are absent so the unit tests
can still run anywhere. A run costs a few cents.
"""
from __future__ import annotations

import asyncio
import os
import urllib.request

import pytest

from prospector import audio
from prospector.config import Settings
from prospector.context import build_instructions
from prospector.session import run_file_call

pytestmark = pytest.mark.e2e

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "..", "examples")


def _have_credentials() -> bool:
    return bool(os.environ.get("AZURE_VOICELIVE_ENDPOINT") and os.environ.get("AZURE_VOICELIVE_API_KEY"))


def _synth_prospect(settings: Settings, text: str) -> bytes:
    """Synthesize a French prospect utterance via Azure TTS (a different voice)."""
    ssml = (
        "<speak version='1.0' xml:lang='fr-FR'>"
        f"<voice name='fr-FR-HenriNeural'>{text}</voice></speak>"
    )
    req = urllib.request.Request(
        f"https://{settings.region}.tts.speech.microsoft.com/cognitiveservices/v1",
        data=ssml.encode("utf-8"),
        headers={
            "Ocp-Apim-Subscription-Key": settings.api_key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


@pytest.mark.skipif(not _have_credentials(), reason="Azure Voice Live credentials not set")
def test_file_call_books_in_french(tmp_path):
    settings = Settings.load()
    wav = tmp_path / "prospect.wav"
    wav.write_bytes(_synth_prospect(settings, "Oui bonjour, c'est à quel sujet exactement ?"))

    instructions = build_instructions(
        os.path.join(EXAMPLES, "product.md"),
        os.path.join(EXAMPLES, "prospect.md"),
        os.path.join(EXAMPLES, "requirements.md"),
    )
    prospect_pcm = asyncio.run(audio.read_wav_as_pcm(str(wav)))
    result = asyncio.run(
        run_file_call(settings, settings.model, settings.voice, instructions, prospect_pcm)
    )

    # Agent spoke: at least a couple of seconds of PCM audio.
    assert len(result.agent_pcm) > 2 * audio.BYTES_PER_SECOND
    # Agent produced a French transcript.
    assert result.agent_transcript
    # STT understood the prospect.
    assert "sujet" in result.user_transcript.lower()
    # Real usage was billed and measured.
    assert result.audio_out > 0
    assert result.first_audio_latency_ms
