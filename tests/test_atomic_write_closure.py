"""ADR-656 收口：持久化原子写单点。

此前各 store / 缓存 / 配置 / 导出各自手写「固定名临时文件 +
replace」或直写目标：固定 ``.tmp``/``.part`` 名让并发保存互踩
（内容交错进目标、先 replace 的移走对方临时文件）；除
runtime_config 外都不 fsync，掉电后目标可能零长；进度/加密/
导出/上传直写，写一半崩溃截断原有完好文件；runtime_config
两处先 ``open("w")`` 截断再加锁。统一收敛到
``utils.atomic_write``，本文件锁死其语义与全仓写面盘点。
"""

import ast
import os
import stat
import sys
import threading
from pathlib import Path

import pytest

from src.backend.utils import atomic_write
from src.backend.utils.atomic_write import (
    atomic_copy_file,
    atomic_write_bytes,
    atomic_write_text,
    commit_staged,
    discard_staged,
    make_staged_path,
    stage_bytes,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
posix_only = pytest.mark.skipif(sys.platform == "win32", reason="POSIX 权限位")


def _residue(directory: Path) -> list[Path]:
    return [p for p in directory.iterdir() if p.name.endswith(".tmp")]


def test_write_text_round_trip_lf_and_no_residue(tmp_path):
    target = tmp_path / "data.json"
    atomic_write_text(target, "第一行\n第二行\n")
    assert target.read_bytes() == "第一行\n第二行\n".encode()
    atomic_write_text(target, "覆盖")
    assert target.read_text(encoding="utf-8") == "覆盖"
    assert _residue(tmp_path) == []


def test_write_bytes_round_trip(tmp_path):
    target = tmp_path / "blob.bin"
    atomic_write_bytes(target, b"\x00\x01\xff")
    assert target.read_bytes() == b"\x00\x01\xff"
    assert _residue(tmp_path) == []


@posix_only
def test_new_file_mode_0644_and_existing_mode_preserved(tmp_path):
    target = tmp_path / "a.txt"
    atomic_write_text(target, "x")
    assert stat.S_IMODE(target.stat().st_mode) == 0o644
    target.chmod(0o640)
    atomic_write_text(target, "y")
    assert stat.S_IMODE(target.stat().st_mode) == 0o640


@posix_only
def test_explicit_mode_0600(tmp_path):
    target = tmp_path / "secret.bin"
    atomic_write_bytes(target, b"s", mode=0o600)
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    atomic_write_bytes(target, b"s2", mode=0o600)
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_missing_parent_raises_without_creating_dirs(tmp_path):
    target = tmp_path / "nope" / "a.txt"
    with pytest.raises(OSError):
        atomic_write_text(target, "x")
    assert not (tmp_path / "nope").exists()


def test_replace_failure_preserves_original_and_cleans(tmp_path, monkeypatch):
    target = tmp_path / "a.txt"
    target.write_text("原内容", encoding="utf-8")

    def boom(*args):
        raise OSError("replace boom")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="replace boom"):
        atomic_write_text(target, "新内容")
    assert target.read_text(encoding="utf-8") == "原内容"
    assert _residue(tmp_path) == []


def test_stage_fsync_failure_preserves_original_and_cleans(tmp_path, monkeypatch):
    target = tmp_path / "a.txt"
    target.write_text("原内容", encoding="utf-8")

    def boom(fd):
        raise OSError("fsync boom")

    monkeypatch.setattr(os, "fsync", boom)
    with pytest.raises(OSError, match="fsync boom"):
        atomic_write_text(target, "新内容")
    assert target.read_text(encoding="utf-8") == "原内容"
    assert _residue(tmp_path) == []


def test_commit_fsync_failure_cleans_staged(tmp_path, monkeypatch):
    target = tmp_path / "a.txt"
    target.write_text("原内容", encoding="utf-8")
    staged = make_staged_path(target)
    staged.write_bytes(b"streamed")

    def boom(fd):
        raise OSError("commit fsync boom")

    monkeypatch.setattr(os, "fsync", boom)
    with pytest.raises(OSError, match="commit fsync boom"):
        commit_staged(staged, target)
    assert target.read_text(encoding="utf-8") == "原内容"
    assert _residue(tmp_path) == []


def test_dir_fsync_open_failure_is_swallowed(tmp_path, monkeypatch):
    target = tmp_path / "a.txt"
    staged = stage_bytes(target, b"data")
    real_open = os.open

    def boom(path, flags, *args):
        raise OSError("no dir fsync")

    monkeypatch.setattr(os, "open", boom)
    commit_staged(staged, target)
    monkeypatch.setattr(os, "open", real_open)
    assert target.read_bytes() == b"data"


def test_dir_fsync_failure_is_swallowed(tmp_path, monkeypatch):
    target = tmp_path / "a.txt"
    staged = stage_bytes(target, b"data")
    real_fsync = os.fsync
    calls = {"n": 0}

    def flaky(fd):
        calls["n"] += 1
        if calls["n"] == 2:  # 第 1 次是 commit 的文件 fsync，第 2 次目录
            raise OSError("dir fsync boom")
        return real_fsync(fd)

    monkeypatch.setattr(os, "fsync", flaky)
    commit_staged(staged, target)
    assert target.read_bytes() == b"data"


def test_chmod_failure_is_swallowed(tmp_path, monkeypatch):
    target = tmp_path / "a.txt"

    def boom(path, mode):
        raise OSError("chmod boom")

    monkeypatch.setattr(os, "chmod", boom)
    atomic_write_text(target, "x")
    assert target.read_text(encoding="utf-8") == "x"


def test_discard_staged_missing_and_unlink_failure(tmp_path, monkeypatch):
    discard_staged(tmp_path / "missing.tmp")  # 不抛错

    def boom(path):
        raise OSError("unlink boom")

    monkeypatch.setattr(os, "unlink", boom)
    discard_staged(tmp_path / "whatever.tmp")  # 不抛错


def test_staged_names_unique_and_long_target_name(tmp_path):
    target = tmp_path / "a.txt"
    first, second = make_staged_path(target), make_staged_path(target)
    assert first != second
    discard_staged(first)
    discard_staged(second)

    long_target = tmp_path / ("长" * 80 + ".json")
    atomic_write_text(long_target, "ok")
    assert long_target.read_text(encoding="utf-8") == "ok"
    assert _residue(tmp_path) == []


def test_concurrent_writers_never_interleave(tmp_path):
    target = tmp_path / "shared.json"
    payloads = [f"payload-{i}-" + "x" * 5000 for i in range(8)]
    errors: list[BaseException] = []

    def write(payload: str) -> None:
        try:
            for _ in range(10):
                atomic_write_text(target, payload)
        except BaseException as exc:  # noqa: BLE001 - 收集后统一断言
            errors.append(exc)

    threads = [threading.Thread(target=write, args=(p,)) for p in payloads]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert target.read_text(encoding="utf-8") in payloads
    assert _residue(tmp_path) == []


def test_atomic_copy_file_and_missing_source_preserves_dest(tmp_path):
    source = tmp_path / "src.txt"
    dest = tmp_path / "dest.txt"
    source.write_text("源内容", encoding="utf-8")
    dest.write_text("旧内容", encoding="utf-8")
    atomic_copy_file(source, dest)
    assert dest.read_text(encoding="utf-8") == "源内容"
    assert _residue(tmp_path) == []

    with pytest.raises(OSError):
        atomic_copy_file(tmp_path / "missing.txt", dest)
    assert dest.read_text(encoding="utf-8") == "源内容"
    assert _residue(tmp_path) == []


def test_write_surface_inventory():
    """src + scripts 内直写目标文件的调用点必须逐个登记（ADR-656/658）。

    登记的四处都是写「全新私有临时文件」而非已有目标：沙箱脚本
    写进 mkdtemp(0700)、OTA 下载写 staged 临时文件、updater 脚本
    拷进新建 mkdtemp、atomic_write 自身写 staged。新增直写点
    （write_text/write_bytes/copy*/open w/a）会让本测试失败，
    应改走 utils.atomic_write。
    """
    allowed = {
        # stage_bytes 写 staged + atomic_copy_file 写 staged
        # （ADR-747 源改 open_regular_file + copyfileobj，
        # 不再 shutil.copyfile 直拷源）
        ("src/backend/utils/atomic_write.py", "open"): 2,
        # ADR-678：commit_staged 跨目录重 staged
        ("src/backend/utils/atomic_write.py", "copyfile"): 1,
        ("src/backend/integration/ott_script_client.py", "write_text"): 1,
        ("src/backend/integration/update_checker.py", "open"): 2,
        ("src/backend/presentation/adapters/update_adapter.py", "copy2"): 1,
        # ADR-865/866：压缩包成员解压写进自有 staging 缓存目录
        ("src/backend/utils/import_expand.py", "open"): 1,
    }
    found: dict[tuple[str, str], int] = {}
    scan = sorted((REPO_ROOT / "src").rglob("*.py")) + sorted(
        (REPO_ROOT / "scripts").glob("*.py")
    )
    for path in scan:
        rel = path.relative_to(REPO_ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr in {
                "write_text",
                "write_bytes",
            }:
                key = (rel, func.attr)
                found[key] = found.get(key, 0) + 1
            elif (
                isinstance(func, ast.Attribute)
                and func.attr in {"copy", "copy2", "copyfile", "move"}
                and isinstance(func.value, ast.Name)
                and func.value.id == "shutil"
            ):
                key = (rel, func.attr)
                found[key] = found.get(key, 0) + 1
            elif (isinstance(func, ast.Attribute) and func.attr == "open") or (
                isinstance(func, ast.Name) and func.id == "open"
            ):
                # Path.open(mode) 模式是首参，builtin open(path, mode) 是次参；
                # 任一位置常量字符串命中写模式即登记（"a+" 锁句柄不在内）
                modes = {
                    arg.value
                    for arg in node.args
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                }
                modes |= {
                    keyword.value.value
                    for keyword in node.keywords
                    if keyword.arg == "mode"
                    and isinstance(keyword.value, ast.Constant)
                    and isinstance(keyword.value.value, str)
                }
                if modes & {"w", "wb", "a", "ab", "w+", "wb+"}:
                    key = (rel, "open")
                    found[key] = found.get(key, 0) + 1
    assert found == allowed


def test_module_exports():
    for name in (
        "atomic_write_text",
        "atomic_write_bytes",
        "atomic_copy_file",
        "make_staged_path",
        "stage_bytes",
        "commit_staged",
        "discard_staged",
    ):
        assert callable(getattr(atomic_write, name))
