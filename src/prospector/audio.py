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
    """Play PCM through ffplay. Restart the process to flush on barge-in."""

    def __init__(self):
        self._proc: asyncio.subprocess.Process | None = None

    async def _start(self) -> None:
        self._proc = await asyncio.create_subprocess_exec(
            "ffplay", "-loglevel", "error", "-autoexit", "-nodisp",
            "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ch_layout", "mono", "-i", "pipe:0",
            stdin=asyncio.subprocess.PIPE,
        )

    async def __aenter__(self) -> "Speaker":
        await self._start()
        return self

    async def play(self, pcm: bytes) -> None:
        if not self._proc or self._proc.returncode is not None:
            await self._start()
        assert self._proc and self._proc.stdin
        try:
            self._proc.stdin.write(pcm)
            await self._proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            # Player exited (e.g. after a silent gap); restart and retry once.
            await self._start()
            assert self._proc and self._proc.stdin
            self._proc.stdin.write(pcm)
            await self._proc.stdin.drain()

    async def flush(self) -> None:
        """Stop current playback immediately (used for barge-in)."""
        if self._proc and self._proc.returncode is None:
            self._proc.kill()
            await self._proc.wait()
        self._proc = None

    async def __aexit__(self, *exc) -> None:
        await self.flush()
