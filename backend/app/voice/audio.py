"""Audio conversion with a bundled ffmpeg (imageio-ffmpeg), so nobody has to install ffmpeg."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

_EXT = {"audio/ogg": ".ogg", "audio/opus": ".ogg", "audio/webm": ".webm", "audio/wav": ".wav", "audio/x-wav": ".wav",
        "audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/mp4": ".m4a", "audio/aac": ".aac", "audio/amr": ".amr"}


def ffmpeg_exe() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def ext_for(mime: str) -> str:
    return _EXT.get((mime or "").split(";")[0].strip().lower(), ".bin")


def _run(args: list[str], timeout: int = 60) -> None:
    flags = 0x08000000 if subprocess.os.name == "nt" else 0  # CREATE_NO_WINDOW
    subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", *args], check=True, timeout=timeout,
                   creationflags=flags, capture_output=True)


def to_wav16k(data: bytes, mime: str) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / f"in{ext_for(mime)}"
        dst = Path(d) / "out.wav"
        src.write_bytes(data)
        _run(["-i", str(src), "-ac", "1", "-ar", "16000", str(dst)])
        return dst.read_bytes()


def to_ogg_opus(src_path: Path) -> Path:
    """WhatsApp voice notes must be OGG/Opus."""
    dst = src_path.with_suffix(".ogg")
    if not dst.exists():
        _run(["-i", str(src_path), "-ac", "1", "-c:a", "libopus", "-b:a", "24k", str(dst)])
    return dst
