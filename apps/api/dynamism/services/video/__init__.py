"""Local, offline video rendering for the Video Overview deliverable."""

from __future__ import annotations


class VideoRenderError(Exception):
    """Raised when the video renderer cannot produce a valid MP4."""
