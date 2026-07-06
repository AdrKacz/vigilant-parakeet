"""Plain text-to-speech via the Azure Speech REST endpoint.

Used to synthesize a short WAV so `prospector call --audio file` can be driven
without a microphone (e.g. a simulated prospect line), and by the end-to-end test.
Returns a ready-to-write 24 kHz mono 16-bit WAV (RIFF header included).
"""
from __future__ import annotations

import urllib.request

from .config import Settings

# A plain French voice, distinct from the agent's, for simulated prospect lines.
DEFAULT_PROSPECT_VOICE = "fr-FR-HenriNeural"


def synth(settings: Settings, text: str, voice: str = DEFAULT_PROSPECT_VOICE) -> bytes:
    """Synthesize French `text` to WAV bytes using the resource's Speech endpoint."""
    if not settings.api_key:
        raise SystemExit("Text-to-speech needs AZURE_VOICELIVE_API_KEY set in .env.")
    ssml = (
        "<speak version='1.0' xml:lang='fr-FR'>"
        f"<voice name='{voice}'>{text}</voice></speak>"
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
