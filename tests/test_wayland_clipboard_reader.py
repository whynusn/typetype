import subprocess

from src.backend.integration.wayland_clipboard_reader import WaylandClipboardReader


class DummyClipboard:
    def __init__(self, text: str):
        self._text = text

    def text(self) -> str:
        return self._text


def test_reads_text_with_wl_paste():
    calls = []

    def runner(*args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args[0], 0, stdout="QQ text", stderr="")

    reader = WaylandClipboardReader(
        DummyClipboard("Qt text"), command_runner=runner, wayland_display="wayland-1"
    )

    assert reader.text() == "QQ text"
    assert calls[0][0][0] == ["wl-paste", "--no-newline"]


def test_falls_back_to_qt_when_wl_paste_is_unavailable():
    def runner(*args, **kwargs):
        raise FileNotFoundError("wl-paste")

    reader = WaylandClipboardReader(
        DummyClipboard("Qt text"), command_runner=runner, wayland_display="wayland-1"
    )

    assert reader.text() == "Qt text"


def test_falls_back_to_qt_outside_wayland():
    def runner(*args, **kwargs):
        raise AssertionError("wl-paste should not run outside Wayland")

    reader = WaylandClipboardReader(
        DummyClipboard("X11 text"), command_runner=runner, wayland_display=""
    )

    assert reader.text() == "X11 text"


def test_falls_back_to_qt_when_wl_paste_fails():
    def runner(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])

    reader = WaylandClipboardReader(
        DummyClipboard("Qt text"), command_runner=runner, wayland_display="wayland-1"
    )

    assert reader.text() == "Qt text"
