"""拖入/粘贴/命令行 .zip 压缩包展开导入（ADR-865）。

文件夹展开（ADR-858）之后，装满文本的 .zip 仍被
entered 拒绝——压缩包是文本集/字体包最常见的分发
形。本轮分类单点（utils.import_expand）把 .zip 与
文件夹同口径展开：包内可认成员解压到临时缓存目录
进同一分组封顶，拖放/粘贴/命令行/单实例转发全路
继承，下游预览/入库/干跑零改动。
"""

import zipfile
from types import SimpleNamespace
from pathlib import Path
from urllib.parse import unquote

from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _make_zip(path, members):
    with zipfile.ZipFile(path, "w") as bundle:
        for name, data in members.items():
            bundle.writestr(name, data)
    return path


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def test_zip_expands_mixed_kinds_depth_and_natural_order(tmp_path):
    archive = _make_zip(
        tmp_path / "pack.zip",
        {
            "第10章.txt": "十",
            "第2章.txt": "二",
            "a.md": "甲",
            "sub/b.txt": "乙",
            "f.ttf": "font",
            "s.json": "{}",
            "x.png": "png",
            "inner.zip": "nested",
        },
    )
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [
        ("text", ["a.md", "第2章.txt", "第10章.txt", "b.txt"]),
        ("font", ["f.ttf"]),
        ("snapshot", ["s.json"]),
    ]
    # 解压文件真实存在且内容是成员原文。
    text_url = groups[0][1][1]
    assert (
        Path(unquote(text_url.replace("file://", ""))).read_text(encoding="utf-8")
        == "二"
    )


def test_zip_skips_hidden_traversal_symlink_and_deep(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("keep.txt", "留")
        bundle.writestr(".hidden.txt", "藏")
        bundle.writestr("__MACOSX/._keep.txt", "叉")
        bundle.writestr("../escape.txt", "逃")
        bundle.writestr("/abs.txt", "绝")
        bundle.writestr("l1/l2/l3/l4/in.txt", "入")
        bundle.writestr("l1/l2/l3/l4/l5/out.txt", "出")
        link = zipfile.ZipInfo("link.txt")
        link.external_attr = 0o120777 << 16
        bundle.writestr(link, "keep.txt")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["keep.txt", "in.txt"])]


def test_zip_bad_and_empty_archives_rejected(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip")
    assert classify_import_urls([bad.as_uri()]) == []
    empty = _make_zip(tmp_path / "empty.zip", {"x.png": "png"})
    assert classify_import_urls([empty.as_uri()]) == []
    missing = tmp_path / "missing.zip"
    assert classify_import_urls([missing.as_uri()]) == []


def test_zip_merges_with_direct_files_and_caps(tmp_path):
    members = {f"t{i:02d}.txt": "正文" for i in range(25)}
    archive = _make_zip(tmp_path / "many.zip", members)
    direct = tmp_path / "direct.txt"
    direct.write_text("直", encoding="utf-8")
    groups = classify_import_urls([direct.as_uri(), archive.as_uri()])
    assert groups[0][0] == "text"
    assert len(groups[0][1]) == 20  # 文本封顶同文件夹口径
    assert groups[0][1][0] == direct.as_uri()


def test_zip_cache_reused_and_member_name_gbk(tmp_path):
    archive = tmp_path / "gbk.zip"
    # 无 UTF-8 标记的 GBK 文件名（中文 Windows 打包形）：
    # zipfile 写 str 名会自动加标记，手工构造 cp437 形。
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("abcd.txt", "正文")
    raw = archive.read_bytes().replace(b"abcd.txt", "章节.txt".encode("gbk"))
    archive.write_bytes(raw)
    first = classify_import_urls([archive.as_uri()])
    second = classify_import_urls([archive.as_uri()])
    assert first == second
    assert _names(first) == [("text", ["章节.txt"])]


def test_zip_oversized_member_skipped(tmp_path, monkeypatch):
    import src.backend.utils.import_expand as expand

    monkeypatch.setattr(expand, "_MAX_ZIP_MEMBER_BYTES", 4)
    archive = _make_zip(tmp_path / "big.zip", {"small.txt": "ab", "big.txt": "abcdef"})
    assert _names(classify_import_urls([archive.as_uri()])) == [("text", ["small.txt"])]


def test_cli_zip_accepted_and_empty_archive_explained(tmp_path):
    archive = _make_zip(tmp_path / "pack.zip", {"a.txt": "正文"})
    decision = evaluate_cli_args([str(archive)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(archive),)
    empty = _make_zip(tmp_path / "empty.zip", {"x.png": "png"})
    decision = evaluate_cli_args([str(empty)], "0.0.0")
    assert decision.exit_code == 2
    assert "压缩包里没有可导入的文件" in decision.stderr
    usage = usage_text("0.0.0")
    assert ".zip/.tar" in usage


def test_cli_zip_cap_explained(tmp_path):
    archives = [
        str(_make_zip(tmp_path / f"p{i}.zip", {"a.txt": "正文"})) for i in range(21)
    ]
    decision = evaluate_cli_args(archives, "0.0.0")
    assert decision.exit_code == 2
    assert "至多打开 20 个压缩包" in decision.stderr


def test_bridge_groups_zip_members(tmp_path):
    from src.backend.presentation.bridge import Bridge

    captured = []
    fake = SimpleNamespace(
        openImportGroupsRequested=SimpleNamespace(emit=captured.append),
        _validate_import_groups=lambda raw: Bridge._validate_import_groups(fake, raw),
        _open_import_url=lambda arg: Bridge._open_import_url(fake, arg),
    )
    fake._CLIPBOARD_GROUP_CAPS = Bridge._CLIPBOARD_GROUP_CAPS
    archive = _make_zip(tmp_path / "pack.zip", {"a.txt": "正文", "f.ttf": "font"})
    count = Bridge.request_open_import_files(fake, [str(archive)])
    assert count == 2
    assert [group["kind"] for group in captured[0]] == ["text", "font"]


def test_drop_area_comment_mentions_zip():
    source = _read("src/qml/upload/UploadDropArea.qml")
    assert "ADR-865" in source
