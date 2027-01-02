"""ADR-894：CI 收口（三）守卫。

PR #55 head 5acd9f94 三平台残余失败（Linux 1 / macOS 2 /
Windows 11）逐类修复后锁死两处产品改动：/dev/null 字面量
豁免（Windows os.devnull='nul' 对不上 realpath）与原子写
replace 的 sharing-violation 有界重试；其余为测试口径修复，
由各自原测试在 CI 复核。
"""

from __future__ import annotations

import os
import stat
from types import SimpleNamespace

import pytest

from src.backend.utils import atomic_write
from src.backend.utils.inherited_state import sanitize_special_env_files


def test_devnull_literal_exempt_even_when_os_devnull_differs(monkeypatch) -> None:
    """FONTCONFIG_FILE=/dev/null 在 Windows 口径下也不得被剔。"""
    monkeypatch.setattr(os, "devnull", "nul")
    env = {"FONTCONFIG_FILE": "/dev/null", "OPENSSL_CONF": "/dev/zero"}
    modes = {
        "/dev/null": stat.S_IFCHR | 0o666,
        "/dev/zero": stat.S_IFCHR | 0o666,
    }

    def fake_stat(path: str):
        return SimpleNamespace(st_mode=modes[path])

    removed = sanitize_special_env_files(environ=env, stat_fn=fake_stat)
    assert removed == ("OPENSSL_CONF",)
    assert env == {"FONTCONFIG_FILE": "/dev/null"}


def test_replace_retries_transient_permission_error(tmp_path, monkeypatch) -> None:
    """replace 先抛两次 PermissionError 后成功：保存不丢。"""
    target = tmp_path / "shared.json"
    target.write_text("old", encoding="utf-8")
    real_replace = os.replace
    attempts = {"n": 0}

    def flaky(src, dst):
        attempts["n"] += 1
        if attempts["n"] <= 2:
            raise PermissionError(13, "Access is denied")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", flaky)
    monkeypatch.setattr(atomic_write.time, "sleep", lambda _s: None)
    atomic_write.atomic_write_text(target, "new")
    assert attempts["n"] == 3
    assert target.read_text(encoding="utf-8") == "new"


def test_replace_permission_error_exhausts_and_raises(tmp_path, monkeypatch) -> None:
    """真权限错误重试耗尽后原样抛错，目标保持原内容。"""
    target = tmp_path / "shared.json"
    target.write_text("old", encoding="utf-8")
    attempts = {"n": 0}

    def denied(src, dst):
        attempts["n"] += 1
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(os, "replace", denied)
    monkeypatch.setattr(atomic_write.time, "sleep", lambda _s: None)
    with pytest.raises(PermissionError):
        atomic_write.atomic_write_text(target, "new")
    assert attempts["n"] == 60
    assert target.read_text(encoding="utf-8") == "old"
    # 临时文件已清理，不残留
    assert [p.name for p in tmp_path.iterdir()] == ["shared.json"]
