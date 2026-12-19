"""拖入/粘贴/命令行 tar 家族压缩包展开导入（ADR-866）。

ADR-865 只认 .zip，.tar.gz 是开源文本集/字体包在
Linux 侧最常见的分发形，拖入仍被拒绝。本轮分类
单点扩认 tar 家族（stdlib tarfile 透明解 gz/bz2/
xz），与 .zip 同口径展开进同一分组封顶。
"""

import io
import tarfile
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote

from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls

ROOT = Path(__file__).resolve().parents[1]


def _make_tar(path, members, mode="w:gz"):
    with tarfile.open(path, mode) as bundle:
        for name, data in members.items():
            raw = data.encode("utf-8") if isinstance(data, str) else data
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            bundle.addfile(info, io.BytesIO(raw))
    return path


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def test_tar_gz_expands_mixed_kinds_and_dot_slash_prefix(tmp_path):
    archive = _make_tar(
        tmp_path / "pack.tar.gz",
        {
            "a.md": "甲",
            "./第10章.txt": "十",
            "./第2章.txt": "二",
            "sub/b.txt": "乙",
            "f.ttf": "font",
            "s.json": "{}",
            "x.png": "png",
            "inner.tar.gz": "nested",
        },
    )
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [
        ("text", ["a.md", "第2章.txt", "第10章.txt", "b.txt"]),
        ("font", ["f.ttf"]),
        ("snapshot", ["s.json"]),
    ]
    text_url = groups[0][1][1]
    assert (
        Path(unquote(text_url.replace("file://", ""))).read_text(encoding="utf-8")
        == "二"
    )


def test_tar_family_suffixes_all_expand(tmp_path):
    cases = [
        ("a.tar", "w"),
        ("b.tgz", "w:gz"),
        ("c.tar.bz2", "w:bz2"),
        ("d.tbz2", "w:bz2"),
        ("e.tar.xz", "w:xz"),
        ("f.txz", "w:xz"),
    ]
    for name, mode in cases:
        archive = _make_tar(tmp_path / name, {"a.txt": "正文"}, mode)
        assert _names(classify_import_urls([archive.as_uri()])) == [
            ("text", ["a.txt"])
        ], name


def test_tar_skips_links_hidden_traversal_and_deep(tmp_path):
    archive = tmp_path / "pack.tar"
    with tarfile.open(archive, "w") as bundle:
        for name, data in [
            ("keep.txt", "留"),
            (".hidden.txt", "藏"),
            ("../escape.txt", "逃"),
            ("/abs.txt", "绝"),
            ("l1/l2/l3/l4/in.txt", "入"),
            ("l1/l2/l3/l4/l5/out.txt", "出"),
        ]:
            raw = data.encode("utf-8")
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            bundle.addfile(info, io.BytesIO(raw))
        link = tarfile.TarInfo("link.txt")
        link.type = tarfile.SYMTYPE
        link.linkname = "keep.txt"
        bundle.addfile(link)
        hard = tarfile.TarInfo("hard.txt")
        hard.type = tarfile.LNKTYPE
        hard.linkname = "keep.txt"
        bundle.addfile(hard)
        fifo = tarfile.TarInfo("pipe.txt")
        fifo.type = tarfile.FIFOTYPE
        bundle.addfile(fifo)
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["keep.txt", "in.txt"])]


def test_tar_bad_and_empty_archives_rejected(tmp_path):
    bad = tmp_path / "bad.tar.gz"
    bad.write_bytes(b"not a tar")
    assert classify_import_urls([bad.as_uri()]) == []
    empty = _make_tar(tmp_path / "empty.tar", {"x.png": "png"}, "w")
    assert classify_import_urls([empty.as_uri()]) == []
    missing = tmp_path / "missing.tar.gz"
    assert classify_import_urls([missing.as_uri()]) == []


def test_tar_cache_reused_and_duplicate_member_last_wins(tmp_path):
    archive = tmp_path / "dup.tar.gz"
    with tarfile.open(archive, "w:gz") as bundle:
        for data in ("旧", "新"):
            raw = data.encode("utf-8")
            info = tarfile.TarInfo("a.txt")
            info.size = len(raw)
            bundle.addfile(info, io.BytesIO(raw))
    first = classify_import_urls([archive.as_uri()])
    second = classify_import_urls([archive.as_uri()])
    assert first == second
    url = first[0][1][0]
    assert Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8") == "新"


def test_tar_oversized_member_skipped(tmp_path, monkeypatch):
    import src.backend.utils.import_expand as expand

    monkeypatch.setattr(expand, "_MAX_ZIP_MEMBER_BYTES", 4)
    archive = _make_tar(
        tmp_path / "big.tar.gz", {"small.txt": "ab", "big.txt": "abcdef"}
    )
    assert _names(classify_import_urls([archive.as_uri()])) == [("text", ["small.txt"])]


def test_cli_tar_accepted_and_empty_archive_explained(tmp_path):
    archive = _make_tar(tmp_path / "pack.tar.gz", {"a.txt": "正文"})
    decision = evaluate_cli_args([str(archive)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(archive),)
    empty = _make_tar(tmp_path / "empty.tgz", {"x.png": "png"})
    decision = evaluate_cli_args([str(empty)], "0.0.0")
    assert decision.exit_code == 2
    assert "压缩包里没有可导入的文件" in decision.stderr
    assert ".tar.gz" in usage_text("0.0.0")


def test_bridge_groups_tar_members(tmp_path):
    from src.backend.presentation.bridge import Bridge

    captured = []
    fake = SimpleNamespace(
        openImportGroupsRequested=SimpleNamespace(emit=captured.append),
        _validate_import_groups=lambda raw: Bridge._validate_import_groups(fake, raw),
        _open_import_url=lambda arg: Bridge._open_import_url(fake, arg),
    )
    fake._CLIPBOARD_GROUP_CAPS = Bridge._CLIPBOARD_GROUP_CAPS
    archive = _make_tar(
        tmp_path / "pack.tar.xz", {"a.txt": "正文", "f.ttf": "font"}, "w:xz"
    )
    count = Bridge.request_open_import_files(fake, [str(archive)])
    assert count == 2
    assert [group["kind"] for group in captured[0]] == ["text", "font"]


def test_drop_area_comment_mentions_tar():
    source = (ROOT / "src/qml/upload/UploadDropArea.qml").read_text(encoding="utf-8")
    assert "ADR-866" in source
