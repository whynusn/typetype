"""Clipboard reader for Wayland sessions."""

from __future__ import annotations

import os
from typing import Any

from ..ports.clipboard import ClipboardReader
from ..utils.subprocess_output import run_bounded

# wl-paste 输出上限（ADR-669）：与本地文本物化面 32 MiB 同口径
# （ADR-664）。超限不截断（截断的剪贴板文本静默丢内容），按
# wl-paste 失败回退 Qt 剪贴板。
CLIPBOARD_MAX_BYTES = 32 * 1024 * 1024
# uri-list 上限（ADR-849）：路径列表正常体量在 KiB 量级，
# 1 MiB 足够上万个文件；超限按 wl-paste 失败回退 Qt。
CLIPBOARD_URLS_MAX_BYTES = 1024 * 1024


class WaylandClipboardReader(ClipboardReader):
    """Read Wayland clipboard text with a Qt fallback."""

    def __init__(
        self,
        qt_clipboard: Any | None,
        wayland_display: str | None = None,
    ) -> None:
        self._qt_clipboard = qt_clipboard
        self._wayland_display = (
            os.environ.get("WAYLAND_DISPLAY")
            if wayland_display is None
            else wayland_display
        )

    def _wl_paste_text(self) -> str | None:
        """wl-paste 读剪贴板文本；失败/超时/超限/空文本返回 None 走 Qt 回退。"""
        try:
            bounded = run_bounded(
                ["wl-paste", "--no-newline"],
                timeout=2,
                stdout_limit=CLIPBOARD_MAX_BYTES,
                stderr_limit=64 * 1024,
            )
        except OSError:
            return None
        if bounded.timed_out or bounded.stdout_overflow or bounded.returncode != 0:
            return None
        return bounded.stdout.decode("utf-8", errors="replace") or None

    def _wl_paste_urls(self) -> list[str] | None:
        """wl-paste 读 text/uri-list；失败/超时/超限/无条目返回 None 走 Qt 回退。"""
        try:
            bounded = run_bounded(
                ["wl-paste", "--type", "text/uri-list"],
                timeout=2,
                stdout_limit=CLIPBOARD_URLS_MAX_BYTES,
                stderr_limit=64 * 1024,
            )
        except OSError:
            return None
        if bounded.timed_out or bounded.stdout_overflow or bounded.returncode != 0:
            return None
        urls = [
            line.strip()
            for line in bounded.stdout.decode("utf-8", errors="replace").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        return urls or None

    def urls(self) -> list[str]:
        """Return clipboard URLs, preferring wl-paste on Wayland (ADR-849)."""
        if self._wayland_display:
            pasted = self._wl_paste_urls()
            if pasted:
                return pasted

        if self._qt_clipboard is None:
            return []
        try:
            mime = self._qt_clipboard.mimeData()
            if mime is None or not mime.hasUrls():
                return []
            return [url.toString() for url in mime.urls()]
        except Exception:
            return []

    def text(self) -> str:
        """Return clipboard text, preferring wl-paste on Wayland."""
        if self._wayland_display:
            # wl-paste 成功但无文本（剪贴板为空或只有图片等非文本
            # 类型）时 _wl_paste_text 返回 None：Qt 侧可能还持有本
            # 应用刚复制的文本，回退读它，而不是把空串当成剪贴板
            # 全文上报（ADR-647）。
            pasted = self._wl_paste_text()
            if pasted:
                return pasted

        if self._qt_clipboard is None:
            return ""
        return self._qt_clipboard.text()
