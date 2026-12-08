"""ADR-638 错误文案统一治理目标测试。

断言状态不断言文案细节（R5）：只锁「英文/路径/密钥不直显、
中文用户向文案保留、已知类型映射人话」三条口径，文案本身
只断言非空与关键标记。
"""

import json
from pathlib import Path

from src.backend.application.exception_handler import GlobalExceptionHandler
from src.backend.infrastructure.network_errors import NetworkError
from src.backend.ports.wenlai_provider import WenlaiAuthRequiredError
from src.backend.presentation.adapters.font_adapter import FontAdapter

handle = GlobalExceptionHandler.handle
sanitize = GlobalExceptionHandler.sanitize_message
SRC = Path(__file__).resolve().parent.parent / "src"


class _CustomNetworkError(NetworkError):
    pass


def test_subclass_mapping_no_raw_detail() -> None:
    cases = [
        FileNotFoundError(2, "No such file", "/home/u/secret.txt"),
        PermissionError(13, "Permission denied", "/etc/passwd"),
        IsADirectoryError(21, "Is a directory", "/home/u"),
        NotADirectoryError(20, "Not a directory", "/home/u/x/y"),
        json.JSONDecodeError("Expecting value", "{bad", 0),
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"),
        TimeoutError("timed out after 30s"),
        ConnectionError("Connection refused 127.0.0.1:9"),
        KeyError("api_key"),
        _CustomNetworkError("boom https://x.example/?token=abc"),
        OSError(28, "No space left on device", "/home/u/big"),
    ]
    for exc in cases:
        msg = handle(exc)
        assert msg and any("\u4e00" <= ch <= "\u9fff" for ch in msg), exc
        for leak in ("/home/u", "secret", "127.0.0.1", "token=abc", "Errno"):
            assert leak not in msg, (exc, msg)


def test_english_and_empty_fall_back_chinese_preserved() -> None:
    assert handle(ValueError("segment_size must be greater than 0")) == sanitize("")
    assert handle(ValueError("")) == sanitize("")
    assert handle(ValueError("磁盘满了")) == "磁盘满了"
    assert handle(ValueError("boom"), fallback="请检查后重试") == "请检查后重试"
    assert sanitize("server exploded") == sanitize("")
    assert sanitize("当前剪贴板无文本内容") == "当前剪贴板无文本内容"


def test_sanitize_redacts_url_secret_home_and_truncates() -> None:
    msg = sanitize(
        "登录失败 https://user:pw@example.com/api?token=abc123 "
        "token=xyz Bearer abcdefghij /home/alice/docs/a.txt [Errno 2] 重试"
    )
    assert "example.com" in msg
    for leak in ("pw@", "token=abc123", "token=xyz", "abcdefghij", "alice", "Errno"):
        assert leak not in msg, msg
    long_msg = sanitize("失败原因：" + "很" * 400)
    assert len(long_msg) <= 160 and long_msg.endswith("…")
    assert sanitize("多行\n  文案\t折叠") == "多行 文案 折叠"
    assert "链接" in sanitize("打开 https://[::1 失败")
    assert "链接" in sanitize("打开 https:///path 失败")


def test_wenlai_auth_marker_survives() -> None:
    # 晴发文认证失效判定靠文案标记（wenlai_adapter），治理不得吞掉。
    assert "请先在设置页登录晴发文" in handle(
        WenlaiAuthRequiredError("请先在设置页登录晴发文")
    )


class _FailingFontGateway:
    def list_fonts(self):
        raise RuntimeError("scan failed at /home/u/fonts")

    def add_font(self, path):
        raise ValueError("字体文件损坏")

    def remove_font(self, name):
        raise PermissionError(13, "Permission denied", "/home/u/fonts/x.ttf")


def test_font_adapter_routes_through_handler() -> None:
    adapter = FontAdapter(_FailingFontGateway())  # type: ignore[arg-type]
    loads: list[str] = []
    added: list[tuple[bool, str]] = []
    removed: list[tuple[bool, str]] = []
    adapter.fontsLoadFailed.connect(loads.append)
    adapter.fontAdded.connect(lambda ok, msg: added.append((ok, msg)))
    adapter.fontRemoved.connect(lambda ok, msg: removed.append((ok, msg)))
    adapter.loadFonts()
    adapter.addFont("/tmp/x.ttf")
    adapter.removeFont("x")
    assert loads and "/home/u" not in loads[0] and "scan failed" not in loads[0]
    assert added == [(False, "字体文件损坏")]
    assert removed and "/home/u" not in removed[0][1]


def test_no_raw_exception_emit_left_in_presentation() -> None:
    """绕过路径锚点：presentation 层不得再直发异常原文。"""
    offenders = []
    for path in (SRC / "backend" / "presentation").rglob("*.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if "log_" in line:  # 日志保留原文供诊断，不在治理口径内
                continue
            for needle in ("emit(str(e))", "{e}", "{exc}"):
                if needle in line:
                    offenders.append(f"{path.name}:{needle}:{line.strip()}")
    assert offenders == []
