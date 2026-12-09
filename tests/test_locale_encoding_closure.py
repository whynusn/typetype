"""ADR-649：非 UTF-8 locale 编码面收口锁死。

ASCII locale（LC_ALL=C、关 locale 强制与 UTF-8 模式）全量实跑暴露
88 条失败，其中真问题（Windows cp1252 同样中招）三类：CLI 脚本中文
print 在非 UTF-8 stdout 崩溃、seccomp 探测源码含中文经 argv 传递
抛 UnicodeEncodeError 且未捕获、subprocess text / read_text /
write_text 不写 encoding 时随 locale 漂移。本文件把修复逐项断言，
并全仓扫描同类面，新写即报红。

模拟产物不算真问题、不在此锁：中文文件名在 ASCII 文件系统编码下
无法编码（Windows 文件系统编码恒 UTF-8）、Qt 的 C locale 警告噪声
（Windows 无此警告）。
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN_ROOTS = ("src", "scripts", "tests", "docs/examples")


def _calls_without_encoding() -> list[str]:
    offenders: list[str] = []
    for root_name in SCAN_ROOTS:
        for path in sorted((ROOT / root_name).rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not (
                    isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                ):
                    continue
                kwargs = {kw.arg for kw in node.keywords}
                if node.func.attr in ("read_text", "write_text"):
                    # read_text(encoding) 位置 0 / write_text(data, encoding) 位置 1
                    positional = 0 if node.func.attr == "read_text" else 1
                    if "encoding" not in kwargs and len(node.args) <= positional:
                        offenders.append(f"{path.name}:{node.lineno}")
                elif node.func.attr in ("run", "Popen", "check_output") and (
                    isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "subprocess"
                ):
                    text_kw = next(
                        (kw.value for kw in node.keywords if kw.arg == "text"),
                        None,
                    )
                    if (
                        isinstance(text_kw, ast.Constant)
                        and text_kw.value is True
                        and "encoding" not in kwargs
                    ):
                        offenders.append(f"{path.name}:{node.lineno}")
    return offenders


def test_no_locale_dependent_text_io() -> None:
    """read/write_text 与 subprocess text=True 必须显式 encoding。"""
    assert _calls_without_encoding() == []


def test_cli_scripts_reconfigure_stdio_utf8() -> None:
    """每个 CLI 脚本 main 首行切 UTF-8 stdio，中文 print 不随 locale 崩。"""
    scripts = sorted((ROOT / "scripts").glob("*.py")) + [
        ROOT / "docs/examples/ott-sdk-mini-client/main.py"
    ]
    assert scripts
    for path in scripts:
        text = path.read_text(encoding="utf-8")
        assert "def _ensure_utf8_stdio()" in text, path.name
        assert 'reconfigure(encoding="utf-8", errors="replace")' in text, path.name
        main_body = text.split("def main", 1)[1]
        first_lines = [line.strip() for line in main_body.splitlines()[1:4]]
        assert "_ensure_utf8_stdio()" in first_lines, path.name


def test_seccomp_probe_source_is_ascii() -> None:
    """探测命令经 argv 传递，必须纯 ASCII（非 UTF-8 fs 编码也能编码）。

    ADR-652 后探测本体是 runner 内函数、不再经 argv 传源码；argv 只剩
    脚本路径与 --seccomp-probe / --typetype-worker 标志，标志须纯 ASCII。
    """
    from src.backend.integration.ott_script_runner import _seccomp_probe_command
    from src.backend.integration.worker_command import WORKER_FLAG_PREFIX

    assert WORKER_FLAG_PREFIX.isascii()
    assert "--seccomp-probe".isascii()
    assert all(part.isascii() for part in _seccomp_probe_command()[1:])


def test_seccomp_probe_failure_is_not_fatal() -> None:
    """探测子进程启动的编码错误与 OSError 同级降级为不可用。"""
    text = (ROOT / "src/backend/integration/ott_script_runner.py").read_text(
        encoding="utf-8"
    )
    assert "except (subprocess.TimeoutExpired, OSError, UnicodeError):" in text
