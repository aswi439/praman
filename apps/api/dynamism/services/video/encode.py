"""MP4 encoding for the Video Overview deliverable.

Pipes raw RGB24 frames into one ``ffmpeg`` process together with the narration WAV
and returns the resulting MP4 bytes. Only short-lived temp files are used.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Iterable

from . import VideoRenderError

FRAME_SIZE_FACTOR = 3


def encode_mp4(
    frames: Iterable[bytes],
    wav: bytes,
    *,
    width: int = 1280,
    height: int = 720,
    fps: int = 24,
) -> bytes:
    binary = shutil.which("ffmpeg")
    if not binary:
        raise VideoRenderError("ffmpeg is not installed, so video cannot be encoded.")
    if not wav:
        raise VideoRenderError("There is no narration audio to encode.")
    frame_bytes = width * height * 3
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        wav_path = tmp / "narration.wav"
        out_path = tmp / "output.mp4"
        wav_path.write_bytes(wav)
        command = [
            binary,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{width}x{height}",
            "-r",
            str(fps),
            "-i",
            "pipe:0",
            "-i",
            str(wav_path),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            "-shortest",
            str(out_path),
        ]
        try:
            proc = subprocess.Popen(  # noqa: S603 - fixed local binary and arguments
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
        except OSError as exc:
            raise VideoRenderError(f"Could not start ffmpeg: {exc}") from exc
        assert proc.stdin is not None
        try:
            for frame in frames:
                if len(frame) != frame_bytes:
                    raise VideoRenderError(
                        f"Video frame has {len(frame)} bytes, expected {frame_bytes}."
                    )
                proc.stdin.write(frame)
        except BrokenPipeError as exc:
            stderr = proc.stderr.read() if proc.stderr else b""
            proc.wait()
            detail = stderr.decode("utf-8", errors="replace").strip()[:300]
            raise VideoRenderError(f"ffmpeg stopped early: {detail or exc}") from exc
        finally:
            try:
                proc.stdin.close()
            except Exception:  # noqa: BLE001
                pass
        stderr = proc.stderr.read() if proc.stderr else b""
        returncode = proc.wait()
        if returncode != 0:
            detail = stderr.decode("utf-8", errors="replace").strip()[:300]
            raise VideoRenderError(f"MP4 encoding failed: {detail or 'ffmpeg returned an error.'}")
        if not out_path.is_file() or out_path.stat().st_size == 0:
            detail = stderr.decode("utf-8", errors="replace").strip()[:300]
            raise VideoRenderError(f"MP4 encoding produced no output: {detail}")
        return out_path.read_bytes()
