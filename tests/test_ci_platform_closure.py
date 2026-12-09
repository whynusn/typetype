"""ADR-648：PR #55 CI 三平台红的根因收口锁死。

2026-12-08 PR 首推 CI：Linux exit 134（无 offscreen QGuiApplication
abort）、Windows 收集期 3 个 ImportError（fcntl 顶层导入 ×2、RinUI
win32con 无 pywin32 依赖）、macOS 26 failed（Landlock/seccomp
Linux 专属测试未钉平台 + ui_probe 场景原生平台事件投递漂移）。
本文件把五处修复逐项断言，任一回退即报红；生产行为只动依赖声明，
其余为 CI/测试夹具层。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_workflow_sets_offscreen_on_all_platforms() -> None:
    """三平台测试步骤都预置 QT_QPA_PLATFORM=offscreen。"""
    text = (ROOT / ".github/workflows/multi-platform-tests.yml").read_text(
        encoding="utf-8"
    )
    assert text.count("QT_QPA_PLATFORM: 'offscreen'") == 3


def test_conftest_defaults_offscreen_when_headless_linux() -> None:
    """conftest 在收集前为无显示器 Linux setdefault offscreen。"""
    text = (ROOT / "tests/conftest.py").read_text(encoding="utf-8")
    assert 'os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")' in text
    assert 'sys.platform.startswith("linux")' in text
    # 必须在 Qt 相关导入之前：conftest 本身不导入 PySide6
    assert "PySide6" not in text


def test_pywin32_declared_for_windows() -> None:
    """RinUI.core.window 的 win32* 导入有 Windows 限定依赖兜底。"""
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "\"pywin32>=306; platform_system == 'Windows'\"" in pyproject
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    assert 'name = "pywin32"' in lock


def test_no_top_level_posix_only_imports_in_tests() -> None:
    """测试文件不得顶层 import POSIX 专属模块（Windows 收集期即崩）。"""
    pattern = re.compile(
        r"^(?:import|from)\s+(fcntl|resource|termios|pwd|grp|pty|tty)\b",
        re.MULTILINE,
    )
    offenders = [
        path.name
        for path in sorted((ROOT / "tests").rglob("*.py"))
        if pattern.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_sandbox_tests_pin_platform_or_availability() -> None:
    """Linux 专属沙箱测试钉平台/可用性，非 Linux CI 也真走被测分支。"""
    for name in ("test_adr567_src_gaps.py", "test_adr568_src_gaps.py"):
        text = (ROOT / "tests" / name).read_text(encoding="utf-8")
        assert 'monkeypatch.setattr(sys, "platform", "linux")' in text, name
    text = (ROOT / "tests/test_adr571_src_gaps.py").read_text(encoding="utf-8")
    assert 'monkeypatch.setattr(runner, "landlock_available"' in text
    assert 'monkeypatch.setattr(runner, "seccomp_available"' in text
