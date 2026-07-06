"""Run one Voice Live conversation: file mode (deterministic, for e2e tests) or mic mode (live)."""
from __future__ import annotations

import asyncio
import base64
import time
from dataclasses import dataclass, field

from azure.ai.voicelive.aio import connect
from azure.ai.voicelive.models import ServerEventType as E

from . import audio
from .config import Settings

API_VERSION = "2026-04-10"
_APPEND_CHUNK = 32000  # bytes of PCM per input append
_IDLE_TIMEOUT = 5.0  # file mode: stop draining after this many seconds of silence


@dataclass
class CallResult:
    agent_transcript: str = ""
    user_transcript: str = ""
    audio_in: int = 0
    audio_out: int = 0
    text_in: int = 0
    text_out: int = 0
    first_audio_latency_ms: list[float] = field(default_factory=list)
    agent_pcm: bytes = b""


# gpt-realtime's own (native) audio voices — the model generates these directly, which
# is the most natural and lowest-latency option. Anything else is treated as an Azure
# text-to-speech voice (e.g. "fr-FR-Vivienne:DragonHDOmniLatestNeural").
_OPENAI_VOICES = {"alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse", "marin", "cedar"}


def parse_voice(spec: str) -> dict:
    """Map a voice spec string to a Voice Live voice object.

    - A native gpt-realtime voice (e.g. "marin") -> the model's own expressive audio.
    - Anything else -> an Azure text-to-speech voice.
    - Explicit "openai:<name>" / "azure:<name>" prefixes force the backend.
    """
    spec = spec.strip()
    if spec.startswith("openai:"):
        return {"type": "openai", "name": spec.split(":", 1)[1]}
    if spec.startswith("azure:"):
        return {"type": "azure-standard", "name": spec.split(":", 1)[1], "temperature": 0.8}
    if spec in _OPENAI_VOICES:
        return {"type": "openai", "name": spec}
    return {"type": "azure-standard", "name": spec, "temperature": 0.8}


def _session_config(instructions: str, voice: str, *, live: bool) -> dict:
    # Multilingual semantic VAD drives turn-taking in both modes (also required when
    # transcribing prospect audio with azure-speech). The multilingual model is tuned
    # for non-English speech, so it detects French turn ends accurately; the English
    # default mis-fires on French. Live mode allows barge-in and adds mic clean-up;
    # scripted file mode disables interruption for determinism.
    cfg: dict = {
        "instructions": instructions,
        "voice": parse_voice(voice),
        "modalities": ["text", "audio"],
        "input_audio_format": "pcm16",
        "output_audio_format": "pcm16",
        "input_audio_sampling_rate": audio.SAMPLE_RATE,
        "input_audio_transcription": {"model": "azure-speech", "language": "fr-FR"},
        "turn_detection": {
            "type": "azure_semantic_vad_multilingual",
            "languages": ["fr-FR"],
            "silence_duration_ms": 300,
            "create_response": True,
            "interrupt_response": live,
        },
    }
    if live:
        cfg["input_audio_noise_reduction"] = {"type": "azure_deep_noise_suppression"}
        cfg["input_audio_echo_cancellation"] = {"type": "server_echo_cancellation"}
    return cfg


def _as_dict(obj) -> dict | None:
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "as_dict"):
        return obj.as_dict()
    return dict(obj)


def _add_usage(result: CallResult, usage: dict | None) -> None:
    if not usage:
        return
    ind = usage.get("input_token_details") or {}
    outd = usage.get("output_token_details") or {}
    result.audio_in += int(ind.get("audio_tokens") or 0)
    result.text_in += int(ind.get("text_tokens") or 0)
    result.audio_out += int(outd.get("audio_tokens") or 0)
    result.text_out += int(outd.get("text_tokens") or 0)


def _open(settings: Settings, model: str):
    scope = (
        "https://cognitiveservices.azure.com/.default"
        if "cognitiveservices" in settings.endpoint
        else "https://ai.azure.com/.default"
    )
    return connect(
        endpoint=settings.endpoint,
        credential=settings.credential(),
        model=model,
        api_version=API_VERSION,
        credential_scopes=scope,
    )


async def _await_session_updated(conn) -> None:
    while True:
        ev = await conn.recv()
        if ev.type == E.SESSION_UPDATED:
            return
        if ev.type == E.ERROR:
            raise RuntimeError(f"Voice Live error: {_as_dict(ev.error)}")


async def _append_pcm(conn, pcm: bytes) -> None:
    for i in range(0, len(pcm), _APPEND_CHUNK):
        b64 = base64.b64encode(pcm[i : i + _APPEND_CHUNK]).decode("ascii")
        await conn.input_audio_buffer.append(audio=b64)


class _Collector:
    """Handle server events, accumulating audio, transcript, usage and latency.

    Time-to-first-audio is measured from the end of the prospect's turn
    (speech_stopped) when present, else from the moment the response was requested.
    """

    def __init__(self, result: CallResult, speaker: "audio.Speaker | None" = None, verbose: bool = False):
        self.result = result
        self.speaker = speaker
        self.verbose = verbose
        self.ref = time.perf_counter()
        self.first = False
        self.muted = False
        self.parts: list[str] = []

    async def handle(self, ev) -> bool:
        """Process one event. Returns True when a response completes."""
        t = ev.type
        if t == E.INPUT_AUDIO_BUFFER_SPEECH_STARTED:
            # Barge-in: cut playback and mute any in-flight audio from the response
            # being interrupted, so stale deltas can't restart the player over the
            # speaker. Un-muted again when the server opens the next response.
            self.muted = True
            if self.speaker:
                await self.speaker.flush()
        elif t == E.INPUT_AUDIO_BUFFER_SPEECH_STOPPED:
            self.ref = time.perf_counter()
            self.first = False
        elif t == E.RESPONSE_CREATED:
            self.muted = False
        elif t == E.RESPONSE_AUDIO_DELTA:
            if not self.first:
                self.result.first_audio_latency_ms.append((time.perf_counter() - self.ref) * 1000)
                self.first = True
            self.result.agent_pcm += ev.delta
            if self.speaker and not self.muted:
                self.speaker.play(ev.delta)
        elif t == E.RESPONSE_AUDIO_TRANSCRIPT_DELTA:
            self.parts.append(ev.delta)
        elif t == E.CONVERSATION_ITEM_INPUT_AUDIO_TRANSCRIPTION_COMPLETED:
            text = (ev.transcript or "").strip()
            if text:
                self.result.user_transcript = (self.result.user_transcript + " " + text).strip()
                if self.verbose:
                    print(f"\n  prospect> {text}")
        elif t == E.RESPONSE_DONE:
            _add_usage(self.result, _as_dict((_as_dict(ev.response) or {}).get("usage")))
            line = "".join(self.parts).strip()
            self.parts = []
            self.first = False
            if line:
                self.result.agent_transcript = (self.result.agent_transcript + " " + line).strip()
                if self.verbose:
                    print(f"  agent> {line}")
            return True
        elif t == E.ERROR:
            raise RuntimeError(f"Voice Live error: {_as_dict(ev.error)}")
        return False


async def run_preview_line(settings: Settings, model: str, voice: str, text: str) -> bytes:
    """Render one fixed line with `voice` via the real pipeline; return its PCM audio.

    Used by `prospector preview` to A/B voices by ear (native voices only exist through
    Voice Live, not the standalone text-to-speech endpoint).
    """
    instructions = (
        "Tu es un commercial français. Dis EXACTEMENT ceci, mot pour mot, "
        f'sans rien ajouter : "{text}"'
    )
    result = CallResult()
    async with _open(settings, model) as conn:
        await conn.session.update(session=_session_config(instructions, voice, live=False))
        await _await_session_updated(conn)
        col = _Collector(result)
        await conn.response.create()
        while not await col.handle(await conn.recv()):
            pass
    return result.agent_pcm


async def run_file_call(
    settings: Settings, model: str, voice: str, instructions: str, prospect_pcm: bytes | None
) -> CallResult:
    """Agent greets first, then (optionally) replies to one prospect utterance. Fully e2e."""
    result = CallResult()
    async with _open(settings, model) as conn:
        await conn.session.update(session=_session_config(instructions, voice, live=False))
        await _await_session_updated(conn)
        col = _Collector(result)

        await conn.response.create()  # opening greeting
        while not await col.handle(await conn.recv()):
            pass

        if prospect_pcm:
            # Feed the utterance then trailing silence so the VAD detects end-of-speech
            # and creates the reply automatically. Drain until the line goes quiet.
            await _append_pcm(conn, prospect_pcm)
            await _append_pcm(conn, b"\x00" * audio.BYTES_PER_SECOND)
            while True:
                try:
                    ev = await asyncio.wait_for(conn.recv(), timeout=_IDLE_TIMEOUT)
                except asyncio.TimeoutError:
                    break
                await col.handle(ev)
    return result


async def run_mic_call(
    settings: Settings, model: str, voice: str, instructions: str, max_seconds: int,
    mic_factory=audio.MicStream,
) -> CallResult:
    """Live conversation over the local mic and speakers, with barge-in.

    `mic_factory` builds the input stream (default: the real microphone). Tests can
    pass a scripted stream to drive the real service loop deterministically.
    """
    audio.require_ffmpeg()
    result = CallResult()

    async with _open(settings, model) as conn:
        await conn.session.update(session=_session_config(instructions, voice, live=True))
        await _await_session_updated(conn)
        await conn.response.create()  # agent opens the call

        async def pump_mic() -> None:
            async with mic_factory() as mic:
                async for chunk in mic.chunks():
                    await conn.input_audio_buffer.append(audio=base64.b64encode(chunk).decode("ascii"))

        async def pump_events(col: _Collector) -> None:
            while True:
                await col.handle(await conn.recv())

        async with audio.Speaker() as speaker:
            col = _Collector(result, speaker=speaker, verbose=True)
            mic_task = asyncio.create_task(pump_mic())
            ev_task = asyncio.create_task(pump_events(col))
            try:
                await asyncio.wait_for(asyncio.shield(ev_task), timeout=max_seconds)
            except asyncio.TimeoutError:
                pass
            finally:
                for task in (mic_task, ev_task):
                    task.cancel()
                await asyncio.gather(mic_task, ev_task, return_exceptions=True)
    return result
