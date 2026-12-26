"""ADR-669 子进程输出有界读取收口测试。

此前 stdout 上限在 communicate() 全量读入后才查、stderr 无上限，
探针 256 MiB/0.69s 灌入父进程。本文件锁定：边读边计、stdout
超限 kill、stderr 只留尾部且不改成功语义、超时 kill、AST 盘点
capture_output/communicate 不回潮。
"""

from __future__ import annotations

import ast
import sys
import time
from pathlib import Path

import pytest

from src.backend.integration.ott_dsl import _run_regex
from src.backend.utils.subprocess_output import run_bounded

_SRC = Path(__file__).resolve().parent.parent / "src"


def _py(code: str, **kwargs):
    kwargs.setdefault("timeout", 10)
    kwargs.setdefault("stdout_limit", 1024 * 1024)
    kwargs.setdefault("stderr_limit", 64 * 1024)
    return run_bounded([sys.executable, "-c", code], **kwargs)


def test_stdout_flood_killed_at_limit() -> None:
    code = (
        "import sys\nb=b'x'*65536\nfor _ in range(4096): sys.stdout.buffer.write(b)\n"
    )
    start = time.monotonic()
    result = _py(code)
    elapsed = time.monotonic() - start
    assert result.stdout_overflow is True
    assert len(result.stdout) == 1024 * 1024
    assert result.returncode != 0  # 被 kill，不是等它写完 256 MiB
    assert elapsed < 5


def test_stdout_exact_limit_ok_and_one_over_rejected() -> None:
    code = "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"
    ok = _py(code, stdout_limit=5, input_bytes=b"12345")
    assert ok.stdout == b"12345" and ok.stdout_overflow is False
    assert ok.returncode == 0
    over = _py(code, stdout_limit=5, input_bytes=b"123456")
    assert over.stdout == b"12345" and over.stdout_overflow is True


def test_stderr_flood_keeps_tail_and_success() -> None:
    code = (
        "import sys\n"
        "sys.stderr.buffer.write(b'y'*300000 + b'\\nLASTLINE\\n')\n"
        "sys.stdout.buffer.write(b'[1]\\n')"
    )
    result = _py(code, stderr_limit=4096)
    assert result.returncode == 0
    assert result.stdout == b"[1]\n"
    assert result.stderr_overflow is True
    assert len(result.stderr) == 4096
    assert result.stderr.endswith(b"LASTLINE\n")


def test_stderr_within_limit_not_overflow() -> None:
    result = _py("import sys; sys.stderr.buffer.write(b'warn\\n')")
    assert result.stderr == b"warn\n"
    assert result.stderr_overflow is False


def test_timeout_kills_and_reports() -> None:
    start = time.monotonic()
    result = _py("import time; time.sleep(30)", timeout=0.5)
    assert result.timed_out is True
    assert result.returncode != 0
    assert time.monotonic() - start < 5


def test_large_stdin_echo_roundtrip() -> None:
    payload = b"z" * (512 * 1024)
    code = "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"
    result = _py(code, input_bytes=payload)
    assert result.stdout == payload
    assert result.returncode == 0


def test_child_closing_stdin_early_is_not_error() -> None:
    result = _py(
        "import sys; sys.stdout.buffer.write(b'hi\\n')",
        input_bytes=b"x" * (1024 * 1024),
    )
    assert result.stdout == b"hi\n"
    assert result.returncode == 0


def test_spawn_failure_raises_oserror() -> None:
    with pytest.raises(OSError):
        run_bounded(
            ["/nonexistent/typetype-adr669-probe"],
            timeout=2,
            stdout_limit=1024,
            stderr_limit=1024,
        )


def test_nonzero_returncode_preserved() -> None:
    result = _py("import sys; sys.stderr.buffer.write(b'boom\\n'); sys.exit(3)")
    assert result.returncode == 3
    assert result.stderr == b"boom\n"


def test_regex_worker_still_works_through_bounded_channel() -> None:
    result = _run_regex({"op": "search", "pattern": "b+", "text": "abb"})
    assert result is not None and result.get("ok") is True


def test_no_unbounded_subprocess_reads_in_src() -> None:
    """AST 盘点：capture_output/communicate 全仓清零；裸 Popen/run
    只许出现在有界单点、runner 自探针与 updater DEVNULL 三处。"""
    allowed_popen = {
        "backend/utils/subprocess_output.py",
        "backend/integration/ott_script_runner.py",
        "backend/presentation/adapters/update_adapter.py",
    }
    offenders: list[str] = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "communicate":
                offenders.append(f"{rel}: communicate()")
            if any(kw.arg == "capture_output" for kw in node.keywords):
                offenders.append(f"{rel}: capture_output")
            if (
                isinstance(func, ast.Attribute)
                and func.attr in {"Popen", "run", "call", "check_output"}
                and isinstance(func.value, ast.Name)
                and func.value.id == "subprocess"
                and rel not in allowed_popen
            ):
                offenders.append(f"{rel}: subprocess.{func.attr}")
    assert offenders == []
