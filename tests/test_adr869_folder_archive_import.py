"""ADR-869：文件夹内压缩包展开导入。

ADR-865/866 让顶层 .zip/tar 家族展开、ADR-868 让
文件夹内单文件压缩展开，但文件夹里的压缩包仍被
静默跳过——下载的文本集压缩包放进练习文件夹再拖
整个文件夹，包内文本无声消失。文件夹不是压缩
容器，夹内压缩包应同顶层口径展开：成员占压缩包
在夹内排序中的位置，坏包不拖垮同夹其他文件，
压缩包内嵌套压缩仍不递归。
"""

import io
import tarfile
import zipfile
from pathlib import Path
from urllib.parse import unquote

import pytest

from src.backend.utils import import_expand
from src.backend.utils.cli_args import evaluate_cli_args
from src.backend.utils.import_expand import classify_import_urls


def _make_zip(path, members):
    with zipfile.ZipFile(path, "w") as bundle:
        for name, data in members.items():
            bundle.writestr(name, data)
    return path


def _make_tar(path, members):
    with tarfile.open(path, "w:gz") as bundle:
        for name, text in members.items():
            data = text.encode("utf-8")
            info = tarfile.TarInfo(name)
            info.size = len(data)
            bundle.addfile(info, io.BytesIO(data))
    return path


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_bytes()


def test_folder_zip_and_tar_expand_at_archive_position(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _make_zip(
        folder / "b.zip",
        {"第10章.txt": "十", "第2章.txt": "二", "sub/b1.txt": "乙"},
    )
    _make_tar(folder / "c.tar.gz", {"c1.txt": "丙"})
    (folder / "d.txt").write_text("丁", encoding="utf-8")

    groups = classify_import_urls([folder.as_uri()])

    # 成员占压缩包的位置（b.zip 在 a 与 c 之间），包内
    # 深度+自然序（第2章在第10章前、浅层在 sub 前）。
    assert _names(groups) == [
        ("text", ["a.txt", "第2章.txt", "第10章.txt", "b1.txt", "c1.txt", "d.txt"])
    ]
    assert _read(groups[0][1][1]) == "二".encode()
    assert _read(groups[0][1][4]) == "丙".encode()


def test_folder_archive_mixed_kinds_grouped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    _make_zip(
        folder / "all.zip",
        {"a.txt": "甲", "f.ttf": "font", "s.json": "{}", "x.png": "png"},
    )
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt"]),
        ("font", ["f.ttf"]),
        ("snapshot", ["s.json"]),
    ]


def test_subfolder_archive_expands_hidden_and_symlink_skipped(tmp_path):
    folder = tmp_path / "pack"
    sub = folder / "sub"
    sub.mkdir(parents=True)
    _make_zip(sub / "deep.zip", {"deep.txt": "深"})
    _make_zip(folder / ".hidden.zip", {"hidden.txt": "隐"})
    outside = _make_zip(tmp_path / "outside.zip", {"linked.txt": "链"})
    try:
        (folder / "linked.zip").symlink_to(outside)
    except OSError:
        pytest.skip("平台不支持符号链接")
    (folder / "a.txt").write_text("甲", encoding="utf-8")

    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "deep.txt"])
    ]


def test_corrupt_and_empty_folder_archive_do_not_block_others(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "bad.zip").write_bytes(b"not a zip at all")
    _make_zip(folder / "empty.zip", {"x.png": "png"})
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [("text", ["a.txt"])]

    only_bad = tmp_path / "only-bad"
    only_bad.mkdir()
    (only_bad / "bad.tar.gz").write_bytes(b"not tar either")
    assert classify_import_urls([only_bad.as_uri()]) == []
    decision = evaluate_cli_args([str(only_bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "没有可导入的文件" in decision.stderr


def test_nested_archive_inside_folder_archive_not_recursive(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    inner = _make_zip(tmp_path / "inner.zip", {"inner.txt": "内"})
    with zipfile.ZipFile(folder / "outer.zip", "w") as bundle:
        bundle.write(inner, "inner.zip")
        bundle.writestr("outer.txt", "外")
    assert _names(classify_import_urls([folder.as_uri()])) == [("text", ["outer.txt"])]


def test_folder_and_same_archive_dragged_together_deduped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    archive = _make_zip(folder / "b.zip", {"b1.txt": "乙", "b2.txt": "丙"})
    (folder / "a.txt").write_text("甲", encoding="utf-8")

    groups = classify_import_urls([folder.as_uri(), archive.as_uri()])

    assert _names(groups) == [("text", ["a.txt", "b1.txt", "b2.txt"])]


def test_folder_archive_members_share_kind_cap(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    _make_zip(
        folder / "many.zip",
        {f"第{i}章.txt": str(i) for i in range(1, 26)},
    )
    groups = classify_import_urls([folder.as_uri()])
    assert len(groups[0][1]) == 20
    assert _names(groups)[0][1][-1] == "第20章.txt"


def test_folder_archive_scan_shares_entry_budget(tmp_path, monkeypatch):
    folder = tmp_path / "pack"
    folder.mkdir()
    _make_zip(
        folder / "b.zip",
        {"b1.txt": "一", "b2.txt": "二", "b3.txt": "三"},
    )
    # 预算 3：文件夹里 b.zip 本身占 1，包内成员扫描
    # 只剩 2——与顶层压缩包共用同一预算口径。
    monkeypatch.setattr(import_expand, "_MAX_SCAN_ENTRIES", 3)
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["b1.txt", "b2.txt"])
    ]


def test_cli_folder_with_only_archive_accepted(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    _make_zip(folder / "b.zip", {"b1.txt": "乙"})
    decision = evaluate_cli_args([str(folder)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(folder),)
