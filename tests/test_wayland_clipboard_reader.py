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


def test_falls_back_to_qt_when_wl_paste_returns_no_text():
    # ADR-647：wl-paste 成功但 stdout 为空（剪贴板只有图片等非文本
    # 类型）时，Qt 侧可能还持有本应用刚复制的文本，不能把空串当全文。
    def runner(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 0, stdout="", stderr="")

    reader = WaylandClipboardReader(
        DummyClipboard("Qt text"), command_runner=runner, wayland_display="wayland-1"
    )

    assert reader.text() == "Qt text"


def test_falls_back_to_qt_when_wl_paste_times_out():
    def runner(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs.get("timeout", 2))

    reader = WaylandClipboardReader(
        DummyClipboard("Qt text"), command_runner=runner, wayland_display="wayland-1"
    )

    assert reader.text() == "Qt text"


def test_returns_empty_when_no_qt_clipboard():
    # QApplication.clipboard() 可为 None（无剪贴板后端）：回空串走
    # 载文失败路径，而不是 AttributeError 崩掉载文入口（ADR-647）。
    def runner(*args, **kwargs):
        raise FileNotFoundError("wl-paste")

    reader = WaylandClipboardReader(
        None, command_runner=runner, wayland_display="wayland-1"
    )
    assert reader.text() == ""

    reader = WaylandClipboardReader(None, wayland_display="")
    assert reader.text() == ""
