"""ADR-668 收口：OTA 归档资源上限与临时目录清理。

ADR-654 收了路径/类型/碰撞，ADR-663 收了下载包 1 GiB，
但解压后总量、成员数、路径深度/段长仍无界：64 MiB 全零
zip 只有 65,344 字节（约 1000:1，1 GiB 下载包理论解出
约 1 TB）；50,000 成员 zip 仅 5.1 MB，且碰撞校验 O(n²)
（16,000 成员实测 27.2s）；500 层深路径、1004 字符单段
通过校验，解压中途才被文件系统拒绝。下载临时目录与失败
时的半解压 stage 从不清理，每次更新/失败永久漏一份。
"""

import ast
import io
import struct
import tarfile
import time
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.backend.presentation.adapters import update_adapter as ua
from src.backend.presentation.adapters.update_adapter import UpdateAdapter


def _adapter() -> UpdateAdapter:
    config = MagicMock()
    config.update.mirrors = []
    return UpdateAdapter(update_checker=MagicMock(), runtime_config=config)


def _zip_with(path: Path, entries: list[tuple[str, bytes]]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(name, data)
    return path


def _tar_with(path: Path, entries: list[tuple[str, bytes]]) -> Path:
    with tarfile.open(path, "w:gz") as tf:
        for name, data in entries:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return path


# --- 总量 / 单成员 / 成员数上限 ----------------------------------------------


def test_zip_total_over_limit_rejected_before_extract(tmp_path, monkeypatch):
    monkeypatch.setattr(ua, "_ARCHIVE_MAX_TOTAL_BYTES", 10)
    archive = _zip_with(
        tmp_path / "a.zip", [("a.bin", b"12345678"), ("b.bin", b"12345678")]
    )
    stage = tmp_path / "stage"
    with pytest.raises(RuntimeError, match="解压总量超限"):
        _adapter()._extract_archive(archive, stage)
    assert list(stage.iterdir()) == []


def test_zip_member_over_limit_rejected_before_extract(tmp_path, monkeypatch):
    monkeypatch.setattr(ua, "_ARCHIVE_MAX_MEMBER_BYTES", 4)
    archive = _zip_with(tmp_path / "a.zip", [("a.bin", b"12345")])
    stage = tmp_path / "stage"
    with pytest.raises(RuntimeError, match="成员大小超限"):
        _adapter()._extract_archive(archive, stage)
    assert list(stage.iterdir()) == []


def test_zip_member_count_over_limit_rejected_via_eocd(tmp_path, monkeypatch):
    monkeypatch.setattr(ua, "_ARCHIVE_MAX_MEMBERS", 2)
    archive = _zip_with(
        tmp_path / "a.zip", [("a.txt", b"x"), ("b.txt", b"x"), ("c.txt", b"x")]
    )
    stage = tmp_path / "stage"
    with pytest.raises(RuntimeError, match="成员数超限"):
        _adapter()._extract_archive(archive, stage)
    assert list(stage.iterdir()) == []


def test_zip_eocd_lying_entry_count_rejected(tmp_path):
    """EOCD 条目数饱和（ZIP64 标记）/虚报超限：开中央目录前拒。"""
    archive = _zip_with(tmp_path / "a.zip", [("a.txt", b"x")])
    data = bytearray(archive.read_bytes())
    pos = data.rfind(b"PK\x05\x06")
    struct.pack_into("<H", data, pos + 10, 0xFFFF)
    archive.write_bytes(bytes(data))
    with pytest.raises(RuntimeError, match="成员数超限"):
        _adapter()._extract_archive(archive, tmp_path / "stage")


def test_zip_with_comment_still_extracts(tmp_path):
    archive = tmp_path / "a.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("a.txt", b"hello")
        zf.comment = b"release comment"
    stage = tmp_path / "stage"
    _adapter()._extract_archive(archive, stage)
    assert (stage / "a.txt").read_bytes() == b"hello"


def test_non_zip_still_raises_bad_zip(tmp_path):
    archive = tmp_path / "a.zip"
    archive.write_bytes(b"not a zip at all")
    with pytest.raises(zipfile.BadZipFile):
        _adapter()._extract_archive(archive, tmp_path / "stage")


def test_tar_total_over_limit_rejected_before_extract(tmp_path, monkeypatch):
    monkeypatch.setattr(ua, "_ARCHIVE_MAX_TOTAL_BYTES", 10)
    archive = _tar_with(
        tmp_path / "a.tar.gz", [("a.bin", b"12345678"), ("b.bin", b"12345678")]
    )
    stage = tmp_path / "stage"
    with pytest.raises(RuntimeError, match="解压总量超限"):
        _adapter()._extract_archive(archive, stage)
    assert list(stage.iterdir()) == []


def test_tar_member_count_over_limit_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(ua, "_ARCHIVE_MAX_MEMBERS", 2)
    archive = _tar_with(
        tmp_path / "a.tar.gz", [("a.txt", b"x"), ("b.txt", b"x"), ("c.txt", b"x")]
    )
    stage = tmp_path / "stage"
    with pytest.raises(RuntimeError, match="成员数超限"):
        _adapter()._extract_archive(archive, stage)
    assert list(stage.iterdir()) == []


def test_tar_member_over_limit_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(ua, "_ARCHIVE_MAX_MEMBER_BYTES", 4)
    archive = _tar_with(tmp_path / "a.tar.gz", [("a.bin", b"12345")])
    stage = tmp_path / "stage"
    with pytest.raises(RuntimeError, match="成员大小超限"):
        _adapter()._extract_archive(archive, stage)
    assert list(stage.iterdir()) == []


def test_archive_limit_constants_sane():
    assert ua._ARCHIVE_MAX_MEMBERS == 32768
    assert ua._ARCHIVE_MAX_MEMBER_BYTES == 2 * 1024**3
    assert ua._ARCHIVE_MAX_TOTAL_BYTES == 4 * 1024**3
    assert ua._ARCHIVE_MAX_TOTAL_BYTES >= ua._ARCHIVE_MAX_MEMBER_BYTES
    assert ua._ARCHIVE_MAX_DEPTH == 64
    assert ua._ARCHIVE_MAX_SEGMENT_BYTES == 255


# --- 路径深度 / 段长 / 总长 ---------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "/".join(["d"] * 65 + ["f.txt"]),
        "x" * 256 + ".txt",
        "/".join(["d" * 100] * 11 + ["f.txt"]),
        "字" * 86 + ".txt",  # UTF-8 262 字节，字符数未超但字节超
    ],
)
def test_validate_archive_member_resource_limits(tmp_path, name):
    stage = (tmp_path / "stage").resolve()
    with pytest.raises(RuntimeError, match="路径超限"):
        UpdateAdapter._validate_archive_member(name, stage)


def test_validate_archive_member_at_limits_ok(tmp_path):
    stage = (tmp_path / "stage").resolve()
    deep = "/".join(["d"] * 63 + ["f.txt"])
    assert len(UpdateAdapter._validate_archive_member(deep, stage)) == 64
    assert UpdateAdapter._validate_archive_member("x" * 251 + ".txt", stage)


# --- 碰撞校验线性化 -----------------------------------------------------------


def test_collision_check_linear_at_scale():
    plan = [((f"f{i}.txt",), False, 1) for i in range(20000)]
    start = time.monotonic()
    UpdateAdapter._reject_archive_collisions(plan)
    # 旧 O(n²) 实现 16,000 成员实测 27.2s；线性实现应远低于此。
    assert time.monotonic() - start < 5


@pytest.mark.parametrize(
    "plan",
    [
        [(("a", "b", "c"), False, 1), (("a",), False, 1)],
        [(("a",), False, 1), (("a", "b"), False, 1)],
        [(("A", "b"), False, 1), (("a",), False, 1)],
        [(("a", "b"), True, 0), (("a", "b"), False, 1)],
    ],
)
def test_collision_semantics_preserved(plan):
    with pytest.raises(RuntimeError, match="碰撞"):
        UpdateAdapter._reject_archive_collisions(plan)


def test_collision_dir_ancestor_of_files_ok():
    plan = [
        (("a",), True, 0),
        (("a", "b.txt"), False, 1),
        (("a", "c.txt"), False, 1),
    ]
    UpdateAdapter._reject_archive_collisions(plan)


# --- 临时目录清理 -------------------------------------------------------------


def _install_harness(adapter, tmp_path, extract_side_effect=None):
    seen = {}
    adapter._asset_sha256 = lambda version, name: "aa" * 32
    adapter._build_candidates = lambda version, name: ["https://a.example/x"]

    def fake_download(urls, sha256, dest):
        seen["download_dir"] = dest.parent
        dest.write_bytes(b"archive")
        return dest

    adapter._download_with_fallback = fake_download

    def fake_extract(archive_path, stage_dir):
        seen["stage_dir"] = stage_dir
        (stage_dir / "main").write_bytes(b"bin")
        if extract_side_effect:
            raise extract_side_effect

    adapter._extract_archive = fake_extract
    adapter._install_dir = lambda: tmp_path / "install"
    adapter._run_updater = lambda install_dir, stage_dir: seen.update(
        updater_stage=stage_dir
    )
    return seen


def test_download_dir_removed_after_successful_extract(tmp_path):
    adapter = _adapter()
    seen = _install_harness(adapter, tmp_path)
    adapter._do_download_and_install("2.0.0")
    assert not seen["download_dir"].exists()
    # stage 交给 updater 搬走，不在此删。
    assert seen["stage_dir"].exists()
    assert seen["updater_stage"] == seen["stage_dir"]


def test_failure_removes_download_and_stage(tmp_path):
    adapter = _adapter()
    seen = _install_harness(adapter, tmp_path, extract_side_effect=RuntimeError("boom"))
    with pytest.raises(RuntimeError, match="boom"):
        adapter._do_download_and_install("2.0.0")
    assert not seen["download_dir"].exists()
    assert not seen["stage_dir"].exists()


# --- AST 盘点：解压面单点 -----------------------------------------------------


def test_archive_extract_surface_single_point():
    src_root = Path(__file__).resolve().parents[1] / "src"
    extract_sites = []
    getmembers_sites = []
    for path in src_root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in ("extract", "extractall"):
                    extract_sites.append(path.name)
                if node.func.attr == "getmembers":
                    getmembers_sites.append(path.name)
    # 全仓只有 update_adapter 解压归档；getmembers（先全量
    # 解压枚举）不得回潮，tar 必须流式 next() 逐个校验。
    assert set(extract_sites) == {"update_adapter.py"}
    assert getmembers_sites == []
