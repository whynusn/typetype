"""MDict 词典 .mdx 导入（ADR-936）。

盘点：MDict 电子词典（.mdx，中文学习者
手边最常见的词典容器）全路不认——词条与
释义只能在词典软件里逐条复制。改：手写
有界 seek 解析 v1.2/v2.0 未加密词典（词
条索引块 + 释义记录块，zlib/无压缩），
词条与 HTML 释义抽单个纯文本 .txt 进同
一缓存与文本预览队列，顶层拖放/粘贴/命
令行/转发、文本对话框、文件夹内成员都
认；加密/LZO/v3.0/.mdd 不认，压缩包内
成员不递归。测试编码器按 MDict 格式手
写（头/索引/块三段与真实文件同形）。
"""

import struct
import zipfile
import zlib
from html import escape
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_CODECS = {"UTF-8": "utf-8", "UTF-16": "utf-16-le", "GBK": "gbk"}


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return _read(groups[0][1][0]).splitlines()


def _block(data, comp):
    marker = {"none": 0, "lzo": 1, "zlib": 2}[comp]
    payload = zlib.compress(data) if comp == "zlib" else data
    return (
        bytes([marker, 0, 0, 0])
        + struct.pack("<I", zlib.adler32(data) & 0xFFFFFFFF)
        + payload
    )


def _mdx(
    entries,
    *,
    version="2.0",
    encoding="UTF-8",
    encrypted="0",
    title="",
    description="",
    comp="zlib",
    record_comp=None,
    per_block=2,
):
    """按 MDict 格式手写词典字节（测试夹具）。"""
    codec = _CODECS[encoding]
    term = b"\x00\x00" if encoding == "UTF-16" else b"\x00"
    width = 8 if version.startswith("2.") else 4
    fmt = ">Q" if width == 8 else ">I"

    records = b""
    offsets = []
    for _head, definition in entries:
        offsets.append(len(records))
        records += definition.encode(codec) + term

    def chunks(items):
        return [items[i : i + per_block] for i in range(0, len(items), per_block)]

    key_blocks = []
    key_info = b""
    for group in chunks(list(enumerate(entries))):
        raw = b"".join(
            struct.pack(fmt, offsets[index]) + head.encode(codec) + term
            for index, (head, _definition) in group
        )
        packed = _block(raw, comp)
        key_blocks.append(packed)
        size_fmt = ">H" if width == 8 else ">B"
        key_info += struct.pack(fmt, len(group))
        for head in (group[0][1][0], group[-1][1][0]):
            stored = len(head) if encoding == "UTF-16" else len(head.encode(codec))
            key_info += struct.pack(size_fmt, stored) + head.encode(codec) + term
        key_info += struct.pack(fmt, len(packed)) + struct.pack(fmt, len(raw))

    record_blocks = []
    record_info = b""
    bounds = offsets[::per_block] + [len(records)]
    for index in range(len(bounds) - 1):
        raw = records[bounds[index] : bounds[index + 1]]
        block_comp = record_comp[index] if record_comp else comp
        packed = _block(raw, block_comp)
        record_blocks.append(packed)
        record_info += struct.pack(fmt, len(packed)) + struct.pack(fmt, len(raw))

    attrs = (
        f'GeneratedByEngineVersion="{version}" Encoding="{encoding}" '
        f'Encrypted="{encrypted}" Title="{escape(title, quote=True)}" '
        f'Description="{escape(description, quote=True)}"'
    )
    header = f"<Dictionary {attrs} />".encode("utf-16-le")
    out = struct.pack(">I", len(header)) + header
    out += struct.pack("<I", zlib.adler32(header) & 0xFFFFFFFF)
    key_total = sum(len(block) for block in key_blocks)
    if width == 8:
        info_packed = _block(key_info, "zlib")
        preamble = b"".join(
            struct.pack(">Q", value)
            for value in (
                len(key_blocks),
                len(entries),
                len(key_info),
                len(info_packed),
                key_total,
            )
        )
        out += preamble + struct.pack(">I", zlib.adler32(preamble) & 0xFFFFFFFF)
        out += info_packed
    else:
        out += b"".join(
            struct.pack(">I", value)
            for value in (len(key_blocks), len(entries), len(key_info), key_total)
        )
        out += key_info
    out += b"".join(key_blocks)
    out += b"".join(
        struct.pack(fmt, value)
        for value in (
            len(record_blocks),
            len(entries),
            len(record_info),
            sum(len(block) for block in record_blocks),
        )
    )
    out += record_info + b"".join(record_blocks)
    return out


def _write(tmp_path, name, content):
    path = tmp_path / name
    path.write_bytes(content)
    return path


def test_v2_zlib_entries_title_and_skips(tmp_path):
    doc = _write(
        tmp_path,
        "词典.mdx",
        _mdx(
            [
                ("apple", "<div>苹果，水果。</div><script>evil()</script>"),
                ("banana", "`1`香蕉`2`，黄色水果。"),
                ("fruit", "@@@LINK=apple"),
                ("中文", "<p>中文释义，逐字保留。</p>"),
            ],
            title="测试词典",
            description="<p>词典说明甲</p>",
        ),
    )
    assert _lines(doc) == [
        "测试词典",
        "词典说明甲",
        "apple",
        "苹果，水果。",
        "banana",
        "香蕉，黄色水果。",
        "中文",
        "中文释义，逐字保留。",
    ]


def test_v1_stored_and_uppercase_suffix(tmp_path):
    doc = _write(
        tmp_path,
        "OLD.MDX",
        _mdx(
            [("甲", "第一条释义"), ("乙", "第二条释义")],
            version="1.2",
            comp="none",
        ),
    )
    assert _lines(doc) == ["甲", "第一条释义", "乙", "第二条释义"]


def test_utf16_and_gbk_encodings(tmp_path):
    utf16 = _write(
        tmp_path,
        "u.mdx",
        _mdx([("词条", "十六位释义")], encoding="UTF-16"),
    )
    assert _lines(utf16) == ["词条", "十六位释义"]
    gbk = _write(
        tmp_path,
        "g.mdx",
        _mdx([("词条", "国标释义")], encoding="GBK", version="1.2"),
    )
    assert _lines(gbk) == ["词条", "国标释义"]


def test_encrypted_v3_bad_and_mdd_rejected(tmp_path):
    entries = [("甲", "释义")]
    for name, content in (
        ("enc.mdx", _mdx(entries, encrypted="1")),
        ("enc2.mdx", _mdx(entries, encrypted="Yes")),
        ("v3.mdx", _mdx(entries, version="3.0")),
        ("fake.mdx", "普通文本改扩展名".encode()),
        ("link.mdx", _mdx([("甲", "@@@LINK=乙")])),
        ("res.mdd", _mdx(entries)),
    ):
        path = _write(tmp_path, name, content)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_lzo_record_block_salvages_earlier_entries(tmp_path):
    doc = _write(
        tmp_path,
        "lzo.mdx",
        _mdx(
            [
                ("甲", "第一条"),
                ("乙", "第二条"),
                ("丙", "第三条"),
                ("丁", "第四条"),
            ],
            record_comp=["zlib", "lzo"],
        ),
    )
    assert _lines(doc) == ["甲", "第一条", "乙", "第二条"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc = _write(folder, "2.mdx", _mdx([("词", "夹内释义")]))
    _write(folder, "3.mdx", b"bad")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_mdict_inside_archive_not_recursive(tmp_path):
    doc = _write(tmp_path, "a.mdx", _mdx([("词", "包内释义")]))
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(doc, "a.mdx")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_mdict_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.mdx", _mdx([("词", "释义")]))
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert "MDict 词典 .mdx" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.mdx", _mdx([("词", "释义")], encrypted="2"))
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "MDict 词典里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个MDict 词典" in decision.stderr


class _FakeFileDialog:
    exec_value = True
    files_value: list[str] = []
    filters: list[str] = []

    class FileMode:
        ExistingFile = 0
        ExistingFiles = 1

    def setFileMode(self, mode):
        pass

    def setNameFilter(self, name_filter):
        _FakeFileDialog.filters.append(name_filter)

    def setWindowTitle(self, title):
        pass

    def exec(self):
        return _FakeFileDialog.exec_value

    def selectedFiles(self):
        return list(_FakeFileDialog.files_value)


@pytest.fixture(autouse=True)
def _fake_dialog(monkeypatch):
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = []
    _FakeFileDialog.filters = []
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog", _FakeFileDialog)
    yield


def _build_bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._char_stats_adapter = MagicMock()
    bridge._font_adapter = MagicMock()
    return bridge


def test_text_dialog_mdict_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.mdx", _mdx([("词", "释义")]))
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.mdx" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_mdict(tmp_path):
    doc = _write(tmp_path, "a.mdx", _mdx([("词", "释义")]))
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
