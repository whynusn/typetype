"""Clipboard reader for Wayland sessions."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from typing import Any

from ..ports.clipboard import ClipboardReader


class WaylandClipboardReader(ClipboardReader):
    """Read Wayland clipboard text with a Qt fallback."""

    def __init__(
        self,
        qt_clipboard: Any,
        command_runner: Callable[
            ..., subprocess.CompletedProcess[str]
        ] = subprocess.run,
        wayland_display: str | None = None,
    ) -> None:
        self._qt_clipboard = qt_clipboard
        self._command_runner = command_runner
        self._wayland_display = (
            os.environ.get("WAYLAND_DISPLAY")
            if wayland_display is None
            else wayland_display
        )

    def text(self) -> str:
        """Return clipboard text, preferring wl-paste on Wayland."""
        if self._wayland_display:
            try:
                result = self._command_runner(
                    ["wl-paste", "--no-newline"],
                    check=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=2,
                )
                return result.stdout
            except (OSError, subprocess.SubprocessError):
                pass

        return self._qt_clipboard.text()
