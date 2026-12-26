"""ADR-654 收口：OTA 更新归档面与打包判定单点。

三处缺陷：更新侧打包判定只认 sys.frozen（Nuitka 只注入
__compiled__，发布包里 OTA 永远走开发形态：macOS 不认 .app、
updater 脚本按 __file__ 上溯）；zipfile.extract 不恢复 Unix
权限位（macOS ditto zip 的 .app 主程序丢 +x，updater 重启
判定恒假）；归档成员校验只挡 ../ 与绝对路径（重复/大小写
碰撞静默覆盖、Windows 保留名/ADS 冒号/段尾点空格落地改名、
tar 无 filter 时 setuid 原样保留且口径随 Python 版本漂移）。
"""

import io
import os
import stat
import sys
import tarfile
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.backend.presentation.adapters import update_adapter as ua
from src.backend.presentation.adapters.update_adapter import UpdateAdapter
from src.backend.utils import packaging


def _adapter() -> UpdateAdapter:
    checker = MagicMock()
    config = MagicMock()
    config.update.mirrors = []
    return UpdateAdapter(update_checker=checker, runtime_config=config)


def _zip_with(path: Path, entries: list[tuple[str, bytes, int]]) -> Path:
    """entries: (name, data, unix mode 含类型位；0 表示不带 Unix 模式)。"""
    with zipfile.ZipFile(path, "w") as zf:
        for name, data, mode in entries:
            info = zipfile.ZipInfo(name)
            if mode:
                info.create_system = 3
                info.external_attr = mode << 16
            zf.writestr(info, data)
    return path


def _tar_with(path: Path, entries: list[tuple[str, bytes, int]]) -> Path:
    with tarfile.open(path, "w:gz") as tf:
        for name, data, mode in entries:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = mode
            tf.addfile(info, io.BytesIO(data))
    return path


posix_only = pytest.mark.skipif(os.name != "posix", reason="POSIX 权限位")


# --- 打包判定单点 -----------------------------------------------------------


def test_is_compiled_frozen_and_dev(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert packaging.is_compiled() is True
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert packaging.is_compiled() is False


def test_install_dir_compiled_darwin_returns_app_bundle(monkeypatch):
    adapter = _adapter()
    monkeypatch.setattr(ua, "is_compiled", lambda: True)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(
        sys, "executable", "/Applications/Typetype.app/Contents/MacOS/main"
    )

    assert adapter._install_dir() == Path("/Applications/Typetype.app").resolve()


def test_updater_script_path_compiled_uses_executable_dir(tmp_path, monkeypatch):
    adapter = _adapter()
    script = tmp_path / "resources" / "updater" / "updater.sh"
    script.parent.mkdir(parents=True)
    script.write_text("#!/bin/bash\n", encoding="utf-8")
    # ADR-655 起 updater 定位走 packaging.resource_path 单点
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(packaging, "is_compiled", lambda: True)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "main"))

    assert adapter._updater_script_path() == script


# --- zip 权限位恢复 ---------------------------------------------------------


@posix_only
def test_zip_restores_executable_bit(tmp_path):
    archive = _zip_with(
        tmp_path / "mac.zip",
        [
            ("main.app/Contents/MacOS/main", b"bin", stat.S_IFREG | 0o755),
            ("main.app/Contents/Info.plist", b"xml", stat.S_IFREG | 0o644),
        ],
    )
    stage = tmp_path / "stage"

    _adapter()._extract_archive(archive, stage)

    main_bin = stage / "main.app" / "Contents" / "MacOS" / "main"
    assert stat.S_IMODE(main_bin.stat().st_mode) == 0o755
    plist = stage / "main.app" / "Contents" / "Info.plist"
    assert stat.S_IMODE(plist.stat().st_mode) == 0o644


@posix_only
def test_zip_strips_setuid_and_group_other_write(tmp_path):
    archive = _zip_with(
        tmp_path / "suid.zip",
        [("main", b"bin", stat.S_IFREG | 0o4777)],
    )
    stage = tmp_path / "stage"

    _adapter()._extract_archive(archive, stage)

    assert stat.S_IMODE((stage / "main").stat().st_mode) == 0o755


@posix_only
def test_zip_dir_mode_applied_after_children(tmp_path):
    archive = _zip_with(
        tmp_path / "dir.zip",
        [
            ("app/", b"", stat.S_IFDIR | 0o555),
            ("app/main", b"bin", stat.S_IFREG | 0o755),
        ],
    )
    stage = tmp_path / "stage"

    _adapter()._extract_archive(archive, stage)

    assert (stage / "app" / "main").read_bytes() == b"bin"
    # 属主补 w（0o700 下限）保证 updater 能搬运/清理 stage。
    assert stat.S_IMODE((stage / "app").stat().st_mode) == 0o755


def test_zip_fifo_member_rejected_before_extract(tmp_path):
    archive = _zip_with(
        tmp_path / "fifo.zip",
        [("ok.txt", b"x", stat.S_IFREG | 0o644), ("pipe", b"", stat.S_IFIFO | 0o644)],
    )
    stage = tmp_path / "stage"

    with pytest.raises(RuntimeError, match="特殊文件"):
        _adapter()._extract_archive(archive, stage)
    assert list(stage.iterdir()) == []


# --- 碰撞与成员名校验 -------------------------------------------------------


@pytest.mark.parametrize(
    "names",
    [
        ["dup.txt", "dup.txt"],
        ["Dup.txt", "dup.TXT"],
        ["app", "app/main"],
        ["app/main", "app"],
    ],
)
def test_zip_colliding_members_rejected_before_extract(tmp_path, names):
    archive = _zip_with(
        tmp_path / "collide.zip",
        [(name, b"x", stat.S_IFREG | 0o644) for name in names],
    )
    stage = tmp_path / "stage"

    with pytest.raises(RuntimeError, match="碰撞"):
        _adapter()._extract_archive(archive, stage)
    assert list(stage.iterdir()) == []


@pytest.mark.parametrize(
    "name",
    [
        "CON.txt",
        "aux",
        "dir/COM1.log",
        "a/b:c",
        "trail./x.txt",
        "trail /x.txt",
        "a\\b.txt",
        "bad<name>.txt",
    ],
)
def test_validate_archive_member_windows_hostile_names_rejected(tmp_path, name):
    stage = (tmp_path / "stage").resolve()

    with pytest.raises(RuntimeError):
        UpdateAdapter._validate_archive_member(name, stage)


def test_validate_archive_member_dot_prefix_normalized(tmp_path):
    stage = (tmp_path / "stage").resolve()

    assert UpdateAdapter._validate_archive_member("./app/main", stage) == (
        "app",
        "main",
    )
    assert UpdateAdapter._validate_archive_member("./", stage) == ()


# --- tar filter -------------------------------------------------------------


@posix_only
def test_tar_data_filter_strips_setuid_and_world_write(tmp_path):
    archive = _tar_with(
        tmp_path / "linux.tar.gz",
        [("./main", b"bin", 0o4755), ("./data.txt", b"x", 0o666)],
    )
    stage = tmp_path / "stage"

    _adapter()._extract_archive(archive, stage)

    assert stat.S_IMODE((stage / "main").stat().st_mode) == 0o755
    assert stat.S_IMODE((stage / "data.txt").stat().st_mode) == 0o644


def test_tar_duplicate_members_rejected_before_extract(tmp_path):
    archive = _tar_with(
        tmp_path / "dup.tar.gz",
        [("a.txt", b"first", 0o644), ("A.txt", b"second", 0o644)],
    )
    stage = tmp_path / "stage"

    with pytest.raises(RuntimeError, match="碰撞"):
        _adapter()._extract_archive(archive, stage)
    assert list(stage.iterdir()) == []
