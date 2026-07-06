"""Audio I/O over ffmpeg/ffplay. Standard format: 24 kHz, mono, signed 16-bit LE PCM.

We use ffmpeg subprocesses instead of a native binding (e.g. PortAudio) so the tool
runs with only ffmpeg installed. The same PCM format is used everywhere, so file mode
and live mic mode share one code path on the Azure side.
"""
from __future__ import annotations

import asyncio
import os
import shutil

SAMPLE_RATE = 24000
CHANNELS = 1
SAMPLE_WIDTH = 2  # bytes (s16le)
BYTES_PER_SECOND = SAMPLE_RATE * CHANNELS * SAMPLE_WIDTH

# Voice samples for cloning are captured at a higher rate than the call pipeline:
# clone providers want a clean, full-bandwidth reference clip and downsample it themselves.
RECORD_SAMPLE_RATE = 48000

# macOS avfoundation input spec "[video]:[audio]". ":default" = no video, default mic.
# Override with PROSPECTOR_AUDIO_INPUT (list devices: ffmpeg -f avfoundation -list_devices true -i "").
_AUDIO_INPUT = os.environ.get("PROSPECTOR_AUDIO_INPUT", ":default")


def require_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffplay"):
        if shutil.which(tool) is None:
            raise SystemExit(f"'{tool}' not found on PATH. Install ffmpeg (brew install ffmpeg).")


async def read_wav_as_pcm(path: str) -> bytes:
    """Decode any audio file to raw 24 kHz mono s16le PCM."""
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-nostdin", "-loglevel", "error", "-i", path,
        "-ac", str(CHANNELS), "-ar", str(SAMPLE_RATE), "-f", "s16le", "pipe:1",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    pcm, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg decode failed: {err.decode(errors='ignore')}")
    return pcm


async def write_pcm_as_wav(path: str, pcm: bytes) -> None:
    """Encode raw 24 kHz mono s16le PCM to a .wav file."""
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-nostdin", "-loglevel", "error", "-y",
        "-f", "s16le", "-ac", str(CHANNELS), "-ar", str(SAMPLE_RATE), "-i", "pipe:0", path,
        stdin=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate(pcm)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg encode failed: {err.decode(errors='ignore')}")


async def record_wav(path: str, seconds: int, sample_rate: int = RECORD_SAMPLE_RATE) -> None:
    """Record the default microphone to a mono WAV, for cloning a voice.

    Captures up to `seconds` at `sample_rate`. Ctrl-C stops early: ffmpeg shares the
    terminal's process group, so it receives the interrupt too and finalizes the file.
    """
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-nostdin", "-loglevel", "error", "-y",
        "-f", "avfoundation", "-i", _AUDIO_INPUT,
        "-ac", str(CHANNELS), "-ar", str(sample_rate), "-t", str(seconds), path,
        stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate()
    if proc.returncode not in (0, 255):  # 255 = interrupted (Ctrl-C); file still written
        raise RuntimeError(f"ffmpeg record failed: {err.decode(errors='ignore')}")


async def play_pcm(pcm: bytes) -> None:
    """Play PCM through ffplay and block until playback finishes (for A/B previews)."""
    proc = await asyncio.create_subprocess_exec(
        "ffplay", "-loglevel", "error", "-autoexit", "-nodisp",
        "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ch_layout", "mono", "-i", "pipe:0",
        stdin=asyncio.subprocess.PIPE,
    )
    await proc.communicate(pcm)


class MicStream:
    """Capture the default microphone as a stream of PCM chunks."""

    def __init__(self, chunk_ms: int = 40):
        self._chunk = int(BYTES_PER_SECOND * chunk_ms / 1000)
        self._proc: asyncio.subprocess.Process | None = None

    async def __aenter__(self) -> "MicStream":
        self._proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-nostdin", "-loglevel", "error",
            "-f", "avfoundation", "-i", _AUDIO_INPUT,
            "-ac", str(CHANNELS), "-ar", str(SAMPLE_RATE), "-f", "s16le", "pipe:1",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        return self

    async def chunks(self):
        assert self._proc and self._proc.stdout
        while True:
            data = await self._proc.stdout.read(self._chunk)
            if not data:
                break
            yield data

    async def __aexit__(self, *exc) -> None:
        if self._proc and self._proc.returncode is None:
            self._proc.kill()
            await self._proc.wait()


class Speaker:
    """Play PCM through ffplay from a background task.

    `play()` only enqueues audio and returns immediately, so the caller's event
    loop is never blocked waiting for ffplay to drain. A dedicated writer task
    feeds ffplay at its own pace. This keeps barge-in responsive: the model can
    burst a whole reply's audio without stalling the coroutine that must react to
    the prospect starting to speak. `flush()` drops queued audio and kills ffplay,
    stopping playback near-instantly.
    """

    def __init__(self):
        self._proc: asyncio.subprocess.Process | None = None
        self._queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._writer: asyncio.Task | None = None

    async def _start(self) -> None:
        self._proc = await asyncio.create_subprocess_exec(
            "ffplay", "-loglevel", "error", "-autoexit", "-nodisp",
            "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ch_layout", "mono", "-i", "pipe:0",
            stdin=asyncio.subprocess.PIPE,
        )
        self._writer = asyncio.create_task(self._pump())

    async def _pump(self) -> None:
        assert self._proc and self._proc.stdin
        while True:
            pcm = await self._queue.get()
            try:
                self._proc.stdin.write(pcm)
                await self._proc.stdin.drain()
            except (BrokenPipeError, ConnectionResetError):
                return  # player was flushed/exited; a fresh writer starts on restart

    async def __aenter__(self) -> "Speaker":
        await self._start()
        return self

    def play(self, pcm: bytes) -> None:
        """Enqueue audio for playback (non-blocking)."""
        self._queue.put_nowait(pcm)

    async def _stop_proc(self) -> None:
        if self._writer:
            self._writer.cancel()
            try:
                await self._writer
            except asyncio.CancelledError:
                pass
            self._writer = None
        if self._proc and self._proc.returncode is None:
            self._proc.kill()
            await self._proc.wait()
        self._proc = None

    async def flush(self) -> None:
        """Stop playback immediately and drop pending audio (used for barge-in)."""
        while not self._queue.empty():
            self._queue.get_nowait()
        await self._stop_proc()
        await self._start()  # ready for the next response

    async def __aexit__(self, *exc) -> None:
        await self._stop_proc()
