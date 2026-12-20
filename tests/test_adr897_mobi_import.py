""".mobi/.azw/.azw3/.prc 电子书抽正文导入（ADR-897）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook/网页存档/笔记本/大纲/翻译文件/文
献库/日历名片/标记文本/剧本/MIDI/OFD 全认，
唯独 MOBI 家族全路不认（ADR-878 明确记为不
认）；Kindle 与国产阅读器的存量电子书多是
.mobi/.azw，改扩展名当 txt 会把 PalmDB 记录
表与 PalmDOC 压缩流一起打。改：分类单点按
PalmDB 记录表 + PalmDOC/MOBI 头/EXTH 抽书
名/作者+正文为单个纯文本 .txt 进同一缓存与
文本预览队列，顶层拖放/粘贴/命令行/转发、文
本对话框、文件夹内成员都认；加密/无正文走既
有空包承接面，压缩包内成员不递归。
"""

import struct
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


def _palmdoc_compress(data: bytes) -> bytes:
    """测试用 PalmDOC 压缩：直抄串 + 空格压缩。"""
    out = bytearray()
    index = 0
    while index < len(data):
        if (
            data[index] == 0x20
            and index + 1 < len(data)
            and 0x40 <= data[index + 1] <= 0x7F
        ):
            out.append(data[index + 1] | 0x80)
            index += 2
            continue
        if 0x09 <= data[index] <= 0x7F:
            out.append(data[index])
            index += 1
            continue
        run = data[index : index + 8]
        out.append(len(run))
        out += run
        index += len(run)
    return bytes(out)


def _write_mobi(
    tmp_path,
    name="book.mobi",
    body="<html><body><p>正文第一段</p></body></html>",
    *,
    title="",
    authors=(),
    exth_title="",
    encoding=65001,
    compression=2,
    encryption=0,
    signature=b"BOOKMOBI",
    extra_flags=0,
    trailing=b"",
    records=None,
    text_length=None,
    extra_records=(),
):
    codec = {65001: "utf-8", 1252: "cp1252"}.get(encoding, "gbk")
    raw = body.encode(codec) if isinstance(body, str) else body
    if records is None:
        chunk = _palmdoc_compress(raw) if compression == 2 else raw
        records = [chunk + trailing]
    declared = len(raw) if text_length is None else text_length
    palmdoc = (
        struct.pack(">HHIHHH", compression, 0, declared, len(records), 4096, encryption)
        + b"\x00\x00"
    )
    fullname = title.encode(codec)
    exth_records = b""
    for author in authors:
        payload = author.encode(codec)
        exth_records += struct.pack(">II", 100, len(payload) + 8) + payload
    if exth_title:
        payload = exth_title.encode(codec)
        exth_records += struct.pack(">II", 503, len(payload) + 8) + payload
    publisher = b"Publisher-Should-Not-Appear"
    exth_records += struct.pack(">II", 101, len(publisher) + 8) + publisher
    exth = (
        b"EXTH"
        + struct.pack(">II", len(exth_records) + 12, 2 + len(authors))
        + exth_records
    )
    header_len = 0xE8
    mobi = bytearray(header_len)
    mobi[0:4] = b"MOBI"
    struct.pack_into(">I", mobi, 4, header_len)
    struct.pack_into(">I", mobi, 8, 2)
    struct.pack_into(">I", mobi, 12, encoding)
    fullname_offset = 16 + header_len + len(exth)
    struct.pack_into(">I", mobi, 0x44, fullname_offset)
    struct.pack_into(">I", mobi, 0x48, len(fullname))
    struct.pack_into(">I", mobi, 0x70, 0x40)
    struct.pack_into(">H", mobi, 0xE2, extra_flags)
    record0 = palmdoc + bytes(mobi) + exth + fullname
    if signature == b"TEXtREAd":
        record0 = palmdoc
    all_records = [record0, *records, *extra_records]
    header = bytearray(78)
    db_name = (title or "book").encode(codec, errors="replace")[:31]
    header[0 : len(db_name)] = db_name
    header[60:68] = signature
    struct.pack_into(">H", header, 76, len(all_records))
    offset = 78 + 8 * len(all_records) + 2
    entries = b""
    for record in all_records:
        entries += struct.pack(">I", offset) + b"\x00\x00\x00\x00"
        offset += len(record)
    doc = tmp_path / name
    doc.write_bytes(bytes(header) + entries + b"\x00\x00" + b"".join(all_records))
    return doc


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def _only_text(groups):
    assert len(groups) == 1
    kind, urls = groups[0]
    assert kind == "text"
    assert len(urls) == 1
    return _read(urls[0])


def test_title_author_and_body(tmp_path):
    doc = _write_mobi(
        tmp_path,
        body=(
            "<html><head><title>页眉题</title><style>p{}</style></head>"
            "<body><h1>第一章</h1><p>正文第一段</p>"
            "<script>脚本不进</script>"
            '<p style="display:none">隐藏不进</p>'
            "<mbp:pagebreak/><p>第二页正文</p></body></html>"
        ),
        title="语文课文",
        authors=("张三",),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "语文课文\n张三\n\n第一章\n正文第一段\n第二页正文\n"
    )


def test_palmdoc_backreference_and_space_compression(tmp_path):
    # 手工压缩流：直抄 "abc abc" 的回指形 + 空格压缩形。
    # "abc" 后回指距离 3 长度 4 得 "abcabca"，
    # 再 0xE1 是空格 + 'a'。
    pair = (3 << 3) | (4 - 3)
    compressed = b"abc" + bytes([0x80 | (pair >> 8), pair & 0xFF]) + b"\xe1"
    body = b"<p>abcabca a</p>"
    doc = _write_mobi(
        tmp_path,
        body=body,
        records=[_palmdoc_compress(b"<p>") + compressed + _palmdoc_compress(b"</p>")],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "abcabca a\n"


def test_uncompressed_and_cp1252(tmp_path):
    doc = _write_mobi(
        tmp_path,
        "cafe.azw",
        body="<p>caf\xe9 \x93quoted\x94</p>".encode("latin-1"),
        compression=1,
        encoding=1252,
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "caf\xe9 \u201cquoted\u201d\n"
    )


def test_exth_title_overrides_and_authors_join(tmp_path):
    doc = _write_mobi(
        tmp_path,
        title="截断的旧书名",
        exth_title="完整的书名",
        authors=("张三", "李四", "张三"),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "完整的书名\n张三、李四\n\n正文第一段\n"
    )


def test_gbk_body_without_declared_encoding(tmp_path):
    doc = _write_mobi(
        tmp_path,
        body="<p>中文正文</p>",
        title="中文书",
        encoding=0,
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == ("中文书\n\n中文正文\n")


def test_palmdoc_plain_text_prc(tmp_path):
    doc = _write_mobi(
        tmp_path,
        "notes.prc",
        body="第一行\n第二行\n\n第四行\n".encode("gbk"),
        signature=b"TEXtREAd",
        encoding=0,
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "第一行\n第二行\n第四行\n"
    )


def test_encrypted_and_huff_rejected(tmp_path):
    encrypted = _write_mobi(tmp_path, "drm.mobi", encryption=2)
    huff = _write_mobi(tmp_path, "huff.mobi", compression=17480)
    for doc in (encrypted, huff):
        assert classify_import_urls([doc.as_uri()]) == []


def test_fake_empty_missing_and_uppercase(tmp_path):
    fake = tmp_path / "fake.mobi"
    fake.write_bytes(b"not a palmdb at all")
    plain = tmp_path / "plain.azw"
    with zipfile.ZipFile(plain, "w") as bundle:
        bundle.writestr("a.txt", "甲")
    empty = tmp_path / "empty.prc"
    empty.write_bytes(b"")
    for doc in (fake, plain, empty):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.mobi").as_uri()]) == []
    upper = _write_mobi(tmp_path, "UPPER.AZW3")
    assert _only_text(classify_import_urls([upper.as_uri()])) == "正文第一段\n"


def test_title_only_and_image_only_return_empty(tmp_path):
    title_only = _write_mobi(
        tmp_path, "t.mobi", body="<html><body></body></html>", title="只有书名"
    )
    image_only = _write_mobi(
        tmp_path, "i.mobi", body='<html><body><img recindex="1"/></body></html>'
    )
    for doc in (title_only, image_only):
        assert classify_import_urls([doc.as_uri()]) == []


def test_trailing_entries_stripped(tmp_path):
    # 尾部附加条目一条（4 字节 + 变长整数 0x85）
    # 加多字节重叠 2 字节，extraDataFlags=0b11。
    trailing = b"\x00\x01" + b"ABCD" + b"\x85"
    doc = _write_mobi(tmp_path, extra_flags=0b11, trailing=trailing)
    assert _only_text(classify_import_urls([doc.as_uri()])) == "正文第一段\n"


def test_broken_record_salvages_other_records(tmp_path):
    first = _palmdoc_compress("<p>完好段</p>".encode())
    # 回指距离 100 越过已输出：本条停、已解前缀保留。
    pair = (100 << 3) | 0
    broken = b"x" + bytes([0x80 | (pair >> 8), pair & 0xFF])
    body = "<p>完好段</p><p>坏段</p>".encode()
    doc = _write_mobi(tmp_path, body=body, records=[first, broken])
    assert _only_text(classify_import_urls([doc.as_uri()])) == "完好段\nx\n"


def test_declared_text_length_truncates(tmp_path):
    body = "<p>甲乙丙丁</p>".encode()
    doc = _write_mobi(tmp_path, body=body, text_length=len("<p>甲乙".encode()))
    assert _only_text(classify_import_urls([doc.as_uri()])) == "甲乙\n"


def test_repeated_lines_kept_title_deduped(tmp_path):
    doc = _write_mobi(
        tmp_path,
        body="<p>页眉</p><p>正文</p><p>页眉</p><p>正文</p>",
        title="页眉",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "页眉\n正文\n页眉\n正文\n"
    )


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write_mobi(folder, "b.mobi")
    (folder / "c.mobi").write_bytes(b"junk")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_folder_plus_same_mobi_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write_mobi(folder, "book.mobi")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["book.txt"])]


def test_mobi_inside_archive_not_recursive(tmp_path):
    inner = _write_mobi(tmp_path, "inner.mobi")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.mobi")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_mobi_accepted_bad_and_cap(tmp_path):
    doc = _write_mobi(tmp_path, "a.mobi")
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".mobi" in usage_text("0.0.0")

    bad = tmp_path / "bad.mobi"
    bad.write_bytes(b"junk")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "电子书里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个MOBI 电子书" in decision.stderr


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


def test_text_dialog_mobi_expands_and_filter_lists_it(tmp_path):
    doc = _write_mobi(tmp_path, "a.mobi")
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.mobi" in _FakeFileDialog.filters[0]
    assert "*.azw3" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    # 字体对话框选 MOBI 不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_mobi(tmp_path):
    doc = _write_mobi(tmp_path, "a.azw")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
