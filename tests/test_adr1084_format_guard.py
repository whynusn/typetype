"""ADR-1084：ruff format/check 全仓守卫——格式漂移在本地目标测试即红。

背景：每轮新增导入格式都要把对话框过滤器断言串同步进一百多个既有
导入测试文件，串变长后最近几个文件的断言行越过行宽、需要 ruff
format 重排换行；同步脚本只替换串本身、不重排，于是 ADR-1068..1073
（fix(ci) 493f2a13）与 ADR-1078..1082（本轮）两度让 PR #55 的
「代码格式检查」在推送后才红，本地全量却全绿——格式检查不在本地
测试口径内。本文件把 CI 的两条命令（``ruff format --check .`` 与
``ruff check .``，见 .github/workflows/ci.yml）原样搬进测试套件：
全仓检查实测约 0.2 秒，任何一轮的串同步漏重排都会在目标测试阶段
当场红，不再等推送后 CI。ruff 不在环境里时跳过（用户机裸跑测试
不因缺开发工具误红）；CI 的 uv 环境含钉版 ruff，口径与格式 job
一致。探针测试证明守卫真能抓到未格式化文件，不是假成功。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]


def _run_ruff(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "ruff", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )


@pytest.fixture(scope="module")
def ruff_available() -> None:
    try:
        proc = _run_ruff("--version", cwd=_ROOT)
    except (OSError, subprocess.TimeoutExpired):
        pytest.skip("ruff 不可用，跳过格式守卫")
    if proc.returncode != 0:
        pytest.skip("ruff 不可用，跳过格式守卫")


def test_ruff_format_check_whole_repo(ruff_available: None) -> None:
    proc = _run_ruff("format", "--check", ".", cwd=_ROOT)
    assert proc.returncode == 0, (
        "ruff format --check . 未过（与 CI 代码格式检查同口径），"
        f"先跑 ruff format 重排：\n{proc.stdout}\n{proc.stderr}"
    )


def test_ruff_check_whole_repo(ruff_available: None) -> None:
    proc = _run_ruff("check", ".", cwd=_ROOT)
    assert proc.returncode == 0, (
        f"ruff check . 未过（与 CI 代码风格检查同口径）：\n{proc.stdout}\n{proc.stderr}"
    )


def test_format_guard_detects_unformatted_file(
    ruff_available: None, tmp_path: Path
) -> None:
    probe = tmp_path / "probe_unformatted.py"
    probe.write_text("x=1\n", encoding="utf-8")
    proc = _run_ruff("format", "--check", str(probe), cwd=tmp_path)
    assert proc.returncode != 0
    assert "probe_unformatted.py" in proc.stdout
