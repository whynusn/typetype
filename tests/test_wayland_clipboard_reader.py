from src.backend.integration import wayland_clipboard_reader as wl_mod
from src.backend.integration.wayland_clipboard_reader import WaylandClipboardReader
from src.backend.utils.subprocess_output import BoundedResult


class DummyClipboard:
    def __init__(self, text: str):
        self._text = text

    def text(self) -> str:
        return self._text


def _patch_run(monkeypatch, result=None, error=None):
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        if error is not None:
            raise error
        return result

    monkeypatch.setattr(wl_mod, "run_bounded", fake_run)
    return calls


def test_reads_text_with_wl_paste(monkeypatch):
    calls = _patch_run(monkeypatch, BoundedResult(0, "QQ text".encode(), b""))
    reader = WaylandClipboardReader(
        DummyClipboard("Qt text"), wayland_display="wayland-1"
    )
    assert reader.text() == "QQ text"
    assert calls[0][0] == ["wl-paste", "--no-newline"]
    assert calls[0][1]["stdout_limit"] == wl_mod.CLIPBOARD_MAX_BYTES


def test_falls_back_to_qt_when_wl_paste_is_unavailable(monkeypatch):
    _patch_run(monkeypatch, error=FileNotFoundError("wl-paste"))
    reader = WaylandClipboardReader(
        DummyClipboard("Qt text"), wayland_display="wayland-1"
    )
    assert reader.text() == "Qt text"


def test_falls_back_to_qt_outside_wayland(monkeypatch):
    def _must_not_run(*args, **kwargs):
        raise AssertionError("wl-paste should not run outside Wayland")

    monkeypatch.setattr(wl_mod, "run_bounded", _must_not_run)
    reader = WaylandClipboardReader(DummyClipboard("X11 text"), wayland_display="")
    assert reader.text() == "X11 text"


def test_falls_back_to_qt_when_wl_paste_fails(monkeypatch):
    _patch_run(monkeypatch, BoundedResult(1, b"", b"err"))
    reader = WaylandClipboardReader(
        DummyClipboard("Qt text"), wayland_display="wayland-1"
    )
    assert reader.text() == "Qt text"


def test_falls_back_to_qt_when_wl_paste_returns_no_text(monkeypatch):
    # ADR-647：wl-paste 成功但 stdout 为空（剪贴板只有图片等非文本
    # 类型）时，Qt 侧可能还持有本应用刚复制的文本，不能把空串当全文。
    _patch_run(monkeypatch, BoundedResult(0, b"", b""))
    reader = WaylandClipboardReader(
        DummyClipboard("Qt text"), wayland_display="wayland-1"
    )
    assert reader.text() == "Qt text"


def test_falls_back_to_qt_when_wl_paste_times_out(monkeypatch):
    _patch_run(monkeypatch, BoundedResult(-9, b"", b"", timed_out=True))
    reader = WaylandClipboardReader(
        DummyClipboard("Qt text"), wayland_display="wayland-1"
    )
    assert reader.text() == "Qt text"


def test_falls_back_to_qt_when_clipboard_over_limit(monkeypatch):
    # ADR-669：剪贴板超 32 MiB 不截断，回退 Qt。
    _patch_run(
        monkeypatch,
        BoundedResult(-9, b"x" * 8, b"", stdout_overflow=True),
    )
    reader = WaylandClipboardReader(
        DummyClipboard("Qt text"), wayland_display="wayland-1"
    )
    assert reader.text() == "Qt text"


def test_returns_empty_when_no_qt_clipboard(monkeypatch):
    # QApplication.clipboard() 可为 None（无剪贴板后端）：回空串走
    # 载文失败路径，而不是 AttributeError 崩掉载文入口（ADR-647）。
    _patch_run(monkeypatch, error=FileNotFoundError("wl-paste"))
    reader = WaylandClipboardReader(None, wayland_display="wayland-1")
    assert reader.text() == ""
    reader = WaylandClipboardReader(None, wayland_display="")
    assert reader.text() == ""
