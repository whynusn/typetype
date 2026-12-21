""".doc/.xls/.ppt 旧版 Office 抽正文导入（ADR-906）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
新版办公文档与变体/网页/RTF/PDF/字幕/歌词/表
格/邮件/fb2/网页存档/笔记本/大纲/gettext/文
献库/日历名片/标记文本/剧本/MIDI/OFD/MOBI/
XLIFF·TMX/RSS·Atom·RDF 订阅源/.enex 笔记导
出/XPS 版式文档/Anki 卡组全认，唯独 Word/
Excel/PowerPoint 97–2003 的 .doc/.xls/.ppt
全路不认（ADR-901 记为不认边界）——中文存量
文档里最常见的一类。改：分类单点手写有界
CFB 读取后按后缀对账抽流正文为单个纯文本
.txt 进同一缓存与文本预览队列，顶层拖放/粘
贴/命令行/转发、文本对话框、文件夹内成员都
认；坏文件/加密/无正文走既有空包承接面，压
缩包内成员不递归，宏流从不打开。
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


def _cfb(streams: dict[str, bytes]) -> bytes:
    """最小 CFB v3 构造器（512 扇区/64 迷你扇区）。"""
    mini = {k: v for k, v in streams.items() if len(v) < 4096}
    regular = {k: v for k, v in streams.items() if len(v) >= 4096}
    mini_blob = bytearray()
    minifat: list[int] = []
    mini_start: dict[str, int] = {}
    for name, data in mini.items():
        start = len(minifat)
        mini_start[name] = start
        count = max(1, (len(data) + 63) // 64)
        mini_blob += data.ljust(count * 64, b"\x00")
        for i in range(count):
            minifat.append(start + i + 1 if i < count - 1 else 0xFFFFFFFE)
    sectors: list[bytes] = []
    fat: list[int] = []

    def add_chain(data: bytes) -> int:
        if not data:
            return 0xFFFFFFFE
        start = len(sectors)
        count = (len(data) + 511) // 512
        padded = data.ljust(count * 512, b"\x00")
        for i in range(count):
            sectors.append(padded[i * 512 : (i + 1) * 512])
            fat.append(start + i + 1 if i < count - 1 else 0xFFFFFFFE)
        return start

    root_start = add_chain(bytes(mini_blob))
    regular_start = {name: add_chain(data) for name, data in regular.items()}
    minifat_start = add_chain(b"".join(struct.pack("<I", item) for item in minifat))
    entries = [("Root Entry", 5, root_start, len(mini_blob))]
    for name, data in streams.items():
        if name in mini:
            entries.append((name, 2, mini_start[name], len(data)))
        else:
            entries.append((name, 2, regular_start[name], len(data)))
    dir_blob = bytearray()
    for name, entry_type, start, size in entries:
        entry = bytearray(128)
        encoded = name.encode("utf-16le") + b"\x00\x00"
        entry[: len(encoded)] = encoded
        struct.pack_into("<H", entry, 64, len(encoded))
        entry[66] = entry_type
        struct.pack_into("<III", entry, 68, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF)
        struct.pack_into("<I", entry, 116, start)
        struct.pack_into("<Q", entry, 120, size)
        dir_blob += entry
    dir_start = add_chain(bytes(dir_blob))
    fat_start = len(sectors)
    sectors.append(b"")
    fat.append(0xFFFFFFFD)
    assert len(fat) <= 128
    fat_blob = b"".join(struct.pack("<I", item) for item in fat)
    sectors[fat_start] = fat_blob.ljust(512, b"\xff")[:512]
    header = bytearray(512)
    header[:8] = bytes.fromhex("d0cf11e0a1b11ae1")
    struct.pack_into("<HHHHH", header, 24, 0x003E, 0x0003, 0xFFFE, 9, 6)
    struct.pack_into("<I", header, 44, 1)
    struct.pack_into("<I", header, 48, dir_start)
    struct.pack_into("<I", header, 56, 4096)
    struct.pack_into("<I", header, 60, minifat_start)
    struct.pack_into("<I", header, 64, 1 if minifat else 0)
    struct.pack_into("<I", header, 68, 0xFFFFFFFE)
    for i in range(109):
        struct.pack_into("<I", header, 76 + 4 * i, fat_start if i == 0 else 0xFFFFFFFF)
    return bytes(header) + b"".join(sectors)


def _doc_bytes(
    pieces: list[tuple[str, bool]],
    *,
    header_text: str = "",
    flags_extra: int = 0,
    table_name: str = "1Table",
) -> bytes:
    """pieces: [(文字, 是否压缩片)]，压缩片按 GBK 编。"""
    word = bytearray(0x400)
    cps = [0]
    pcds = []
    all_pieces = list(pieces)
    if header_text:
        all_pieces.append((header_text, False))
    main_chars = 0
    for index, (text, compressed) in enumerate(all_pieces):
        if compressed:
            raw = text.encode("gbk")
            offset = len(word)
            word += raw
            if len(word) % 2:
                word += b"\x00"
            fc = (offset * 2) | 0x40000000
            count = len(raw)
        else:
            raw = text.encode("utf-16le")
            offset = len(word)
            word += raw
            fc = offset
            count = len(text)
        if index < len(pieces):
            main_chars += count
        cps.append(cps[-1] + count)
        pcds.append(struct.pack("<HIH", 0, fc, 0))
    plc = b"".join(struct.pack("<I", cp) for cp in cps) + b"".join(pcds)
    clx = b"\x01\x02\x00\x00\x00" + b"\x02" + struct.pack("<I", len(plc)) + plc
    struct.pack_into("<H", word, 0, 0xA5EC)
    struct.pack_into("<H", word, 2, 0x00C1)
    struct.pack_into("<H", word, 6, 0x0804)
    flags = flags_extra | (0x0200 if table_name == "1Table" else 0)
    struct.pack_into("<H", word, 0x0A, flags)
    struct.pack_into("<i", word, 0x4C, main_chars)
    if header_text:
        struct.pack_into("<i", word, 0x54, len(header_text))
    struct.pack_into("<H", word, 0x98, 93)
    struct.pack_into("<II", word, 0x1A2, 0, len(clx))
    return _cfb({"WordDocument": bytes(word), table_name: clx})


def _write_doc(tmp_path, name="课文.doc", **kwargs) -> Path:
    pieces = kwargs.pop(
        "pieces",
        [("第一段文字。\r", False), ("第二段 abc。\r", True)],
    )
    doc = tmp_path / name
    doc.write_bytes(_doc_bytes(pieces, **kwargs))
    return doc


def _record(record_id: int, payload: bytes) -> bytes:
    return struct.pack("<HH", record_id, len(payload)) + payload


def _sst_records() -> list[bytes]:
    def plain(text: str) -> bytes:
        return struct.pack("<HB", len(text), 0x01) + text.encode("utf-16le")

    rich = (
        struct.pack("<HBH", 3, 0x09, 1)
        + "富文本".encode("utf-16le")
        + b"\x00\x00\x00\x00"
    )
    ext = struct.pack("<HBI", 3, 0x05, 4) + "扩展串".encode("utf-16le") + b"EXT!"
    split_utf16 = "跨段字符串abc"
    split_head = struct.pack("<HB", len(split_utf16), 0x01)
    split_raw = split_utf16.encode("utf-16le")
    gbk_text = "中文压缩串"
    gbk_raw = gbk_text.encode("gbk")
    gbk_head = struct.pack("<HB", len(gbk_raw), 0x00)
    segment1 = (
        struct.pack("<II", 6, 6)
        + plain("苹果")
        + rich
        + ext
        + split_head
        + split_raw[:5]  # 切在 UTF-16 半字上
    )
    segment2 = (
        b"\x01"  # grbit：剩余仍 UTF-16
        + split_raw[5:]
        + gbk_head
        + gbk_raw[:4]
    )
    segment3 = b"\x00" + gbk_raw[4:] + plain("apple")  # grbit：剩余 8 位
    return [
        _record(0x00FC, segment1),
        _record(0x003C, segment2),
        _record(0x003C, segment3),
    ]


def _xls_bytes(*, encrypted: bool = False) -> bytes:
    def bof(kind: int) -> bytes:
        return _record(0x0809, struct.pack("<HHHHII", 0x0600, kind, 0, 0, 0, 0))

    def labelsst(row: int, column: int, index: int) -> bytes:
        return _record(0x00FD, struct.pack("<HHHI", row, column, 0, index))

    sheet1 = b"".join(
        [
            bof(0x0010),
            labelsst(0, 0, 0),  # 苹果
            labelsst(0, 1, 5),  # apple
            labelsst(1, 0, 1),  # 富文本
            labelsst(1, 2, 2),  # 扩展串（中间空列保对齐）
            labelsst(2, 0, 3),  # 跨段字符串abc
            labelsst(3, 0, 4),  # 中文压缩串
            _record(0x0203, struct.pack("<HHHd", 4, 0, 0, 42.0)),
            _record(0x0203, struct.pack("<HHHd", 4, 1, 0, 3.5)),
            # RK 整数 7（fInt）与 RK 12.34（fX100 整数形 1234）
            _record(0x027E, struct.pack("<HHHI", 5, 0, 0, (7 << 2) | 0x02)),
            _record(0x027E, struct.pack("<HHHI", 5, 1, 0, (1234 << 2) | 0x03)),
            _record(
                0x00BD,
                struct.pack("<HH", 6, 0)
                + struct.pack("<HI", 0, (1 << 2) | 0x02)
                + struct.pack("<HI", 0, (2 << 2) | 0x02)
                + struct.pack("<H", 1),
            ),
            _record(0x0205, struct.pack("<HHHBB", 7, 0, 0, 1, 0)),
            _record(0x0205, struct.pack("<HHHBB", 7, 1, 0, 0x2A, 1)),
            _record(
                0x0204,
                struct.pack("<HHHHB", 8, 0, 0, 4, 0) + "标签".encode("gbk"),
            ),
            _record(
                0x0006,
                struct.pack("<HHHd", 9, 0, 0, 100.0) + bytes(6),
            ),
            _record(
                0x0006,
                struct.pack("<HHH", 9, 1, 0)
                + bytes([0, 0, 0, 0, 0, 0, 0xFF, 0xFF])
                + bytes(6),
            ),
            _record(
                0x0207,
                struct.pack("<HB", 4, 0x01) + "公式结果".encode("utf-16le"),
            ),
            _record(0x000A, b""),
        ]
    )
    hidden_sheet = b"".join([bof(0x0010), labelsst(0, 0, 0), _record(0x000A, b"")])
    sheet2 = b"".join(
        [
            bof(0x0010),
            labelsst(0, 0, 5),
            _record(0x0203, struct.pack("<HHHd", 0, 1, 0, 9.0)),
            _record(0x000A, b""),
        ]
    )
    sheets = [("词表", 0, sheet1), ("隐藏表", 1, hidden_sheet), ("第二表", 0, sheet2)]

    def boundsheet(offset: int, state: int, name: str) -> bytes:
        return _record(
            0x0085,
            struct.pack("<IBBBB", offset, state, 0, len(name), 0x01)
            + name.encode("utf-16le"),
        )

    def globals(offsets: list[int]) -> bytes:
        parts = [bof(0x0005), _record(0x0042, struct.pack("<H", 936))]
        if encrypted:
            parts.append(_record(0x002F, b"\x01\x00"))
        parts.extend(
            boundsheet(offset, state, name)
            for offset, (name, state, _data) in zip(offsets, sheets, strict=True)
        )
        parts.extend(_sst_records())
        parts.append(_record(0x000A, b""))
        return b"".join(parts)

    head = globals([0, 0, 0])
    offsets = []
    cursor = len(head)
    for _name, _state, data in sheets:
        offsets.append(cursor)
        cursor += len(data)
    workbook = globals(offsets) + b"".join(data for _n, _s, data in sheets)
    return _cfb({"Workbook": workbook})


def _write_xls(tmp_path, name="词表.xls", **kwargs) -> Path:
    doc = tmp_path / name
    doc.write_bytes(_xls_bytes(**kwargs))
    return doc


def _ppt_record(record_type: int, body: bytes, *, container=False) -> bytes:
    version = 0x000F if container else 0x0000
    return struct.pack("<HHI", version, record_type, len(body)) + body


def _ppt_bytes(*, with_slides: bool = True) -> bytes:
    def text_atom(text: str) -> bytes:
        return _ppt_record(0x0FA0, text.encode("utf-16le"))

    outline = _ppt_record(0x0FF0, text_atom("大纲副本不进"), container=True)
    document = _ppt_record(0x03E8, outline, container=True)
    if not with_slides:
        return _cfb({"PowerPoint Document": document + text_atom("散落文字")})
    slide1 = _ppt_record(
        0x03EE,
        _ppt_record(
            0x03EF,
            text_atom("标题\r正文第一行\x0b第二行")
            + _ppt_record(0x0FA8, "字节文字".encode("gbk"))
            + _ppt_record(0x0FBA, "不应进".encode("utf-16le")),
            container=True,
        ),
        container=True,
    )
    notes = _ppt_record(0x03F0, text_atom("备注不进"), container=True)
    slide2 = _ppt_record(0x03EE, text_atom("第二页\r要点"), container=True)
    stream = document + slide1 + notes + slide2
    # 撑过 4096 走常规扇区链（迷你流已由 .doc/.xls 覆盖）。
    stream += _ppt_record(0x0FA0, ("填充" * 3000).encode("utf-16le"))
    return _cfb({"PowerPoint Document": stream})


def _write_ppt(tmp_path, name="课件.ppt", **kwargs) -> Path:
    doc = tmp_path / name
    doc.write_bytes(_ppt_bytes(**kwargs))
    return doc


def _only_text(groups) -> str:
    assert len(groups) == 1 and groups[0][0] == "text"
    assert len(groups[0][1]) == 1
    path = file_url_to_path(groups[0][1][0])
    return Path(path).read_text(encoding="utf-8")


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url) or url).name for url in urls])
        for kind, urls in groups
    ]


def test_doc_pieces_field_and_table(tmp_path):
    doc = _write_doc(
        tmp_path,
        pieces=[
            ("第一段文字。\r", False),
            ('\x13 HYPERLINK "http://example.com" \x14链接文字\x15正文\r', False),
            ("苹果\x07apple\x07\x07香蕉\x07banana\x07\x07", False),
            ("压缩片 abc。\r", True),
        ],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "第一段文字。\n链接文字正文\n苹果\tapple\n香蕉\tbanana\n压缩片 abc。\n"
    )


def test_doc_header_story_excluded_and_0table(tmp_path):
    doc = _write_doc(
        tmp_path,
        pieces=[("正文只有这一行\r", False)],
        header_text="页眉不进\r",
        table_name="0Table",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "正文只有这一行\n"


def test_doc_encrypted_and_fake_and_mismatch_rejected(tmp_path):
    encrypted = _write_doc(tmp_path, "加密.doc", flags_extra=0x0100)
    assert classify_import_urls([encrypted.as_uri()]) == []
    fake = tmp_path / "假.doc"
    fake.write_bytes(bytes.fromhex("d0cf11e0a1b11ae1") + bytes(504))
    assert classify_import_urls([fake.as_uri()]) == []
    junk = tmp_path / "junk.doc"
    junk.write_text("junk", encoding="utf-8")
    assert classify_import_urls([junk.as_uri()]) == []
    # 后缀与流名对账：.xls 内容改名 .doc 不冒充。
    mismatch = tmp_path / "串名.doc"
    mismatch.write_bytes(_xls_bytes())
    assert classify_import_urls([mismatch.as_uri()]) == []


def test_xls_sheets_cells_and_hidden(tmp_path):
    doc = _write_xls(tmp_path)
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "词表\n"
        "苹果\tapple\n"
        "富文本\t\t扩展串\n"
        "跨段字符串abc\n"
        "中文压缩串\n"
        "42\t3.5\n"
        "7\t12.34\n"
        "1\t2\n"
        "TRUE\n"
        "标签\n"
        "100\t公式结果\n"
        "第二表\n"
        "apple\t9\n"
    )


def test_xls_encrypted_rejected(tmp_path):
    doc = _write_xls(tmp_path, "加密.xls", encrypted=True)
    assert classify_import_urls([doc.as_uri()]) == []


def test_ppt_slides_only_notes_outline_excluded(tmp_path):
    doc = _write_ppt(tmp_path)
    text = _only_text(classify_import_urls([doc.as_uri()]))
    assert text.startswith("标题\n正文第一行\n第二行\n字节文字\n第二页\n要点\n")
    assert "大纲副本不进" not in text
    assert "备注不进" not in text
    assert "不应进" not in text


def test_ppt_without_slide_container_falls_back(tmp_path):
    doc = _write_ppt(tmp_path, with_slides=False)
    text = _only_text(classify_import_urls([doc.as_uri()]))
    assert "散落文字" in text


def test_uppercase_and_variant_suffixes(tmp_path):
    upper = _write_doc(tmp_path, "A.DOC")
    assert "第一段文字" in _only_text(classify_import_urls([upper.as_uri()]))
    template = _write_xls(tmp_path, "模板.xlt")
    assert "苹果" in _only_text(classify_import_urls([template.as_uri()]))
    show = _write_ppt(tmp_path, "放映.pps")
    assert "标题" in _only_text(classify_import_urls([show.as_uri()]))


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write_doc(folder, "b.doc")
    (folder / "c.xls").write_text("junk", encoding="utf-8")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_folder_plus_same_doc_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write_doc(folder, "课文.doc")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["课文.txt"])]


def test_legacy_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path, "inner.doc")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.doc")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_legacy_accepted_bad_and_cap(tmp_path):
    for writer in (_write_doc, _write_xls, _write_ppt):
        doc = writer(tmp_path)
        decision = evaluate_cli_args([str(doc)], "0.0.0")
        assert decision.exit_code is None
        assert decision.open_files == (str(doc),)
    assert ".doc/.dot/.xls/.xlt/.ppt/.pps" in usage_text("0.0.0")

    bad = tmp_path / "bad.doc"
    bad.write_text("junk", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "旧版办公文档里没有可导入的文本" in decision.stderr

    doc = _write_doc(tmp_path)
    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个旧版办公文档" in decision.stderr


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


def test_text_dialog_legacy_expands_and_filter_lists_it(tmp_path):
    doc = _write_doc(tmp_path)
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for pattern in ("*.doc", "*.xls", "*.ppt"):
        assert pattern in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["课文.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_legacy(tmp_path):
    for writer in (_write_doc, _write_xls, _write_ppt):
        doc = writer(tmp_path)
        bridge = _build_bridge()
        assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
