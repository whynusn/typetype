""".msg Outlook 邮件抽主题与正文导入（ADR-907）。

盘点：导入线把 .eml/.mbox 邮件与旧版
Office（OLE 复合文件）全认，唯独 Outlook
另存的 .msg 全路不认（ADR-877 记为不认边
界）——老师/同事用 Outlook 转发的课文邮
件只能先在 Outlook 里打开复制。ADR-906
已有手写有界 CFB 读取，.msg 只是同一容
器装 MAPI 属性流。改：分类单点按存储路
径读根下主题/正文属性流（纯文本优先、
HTML/压缩 RTF 顶上）抽单个纯文本 .txt
进同一缓存与文本预览队列，顶层拖放/粘
贴/命令行/转发、文本对话框、文件夹内成
员都认；附件数据从不打开，内嵌邮件递归
抽主题与正文，坏文件/无正文走既有空包
承接面，压缩包内成员不递归。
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

_NOSTREAM = 0xFFFFFFFF
_ENDOFCHAIN = 0xFFFFFFFE


def _cfb_tree(tree: dict) -> bytes:
    """最小 CFB v3 构造器（带存储树，512 扇区）。

    tree 值 bytes 是流、dict 是子存储；兄弟
    用右链串（读取方不验红黑平衡）。
    """
    entries: list[dict] = [
        {
            "name": "Root Entry",
            "type": 5,
            "data": b"",
            "left": _NOSTREAM,
            "right": _NOSTREAM,
            "child": _NOSTREAM,
        }
    ]

    def build(children: dict) -> list[int]:
        ids = []
        for name, value in children.items():
            entry_id = len(entries)
            ids.append(entry_id)
            if isinstance(value, dict):
                entries.append(
                    {
                        "name": name,
                        "type": 1,
                        "data": b"",
                        "left": _NOSTREAM,
                        "right": _NOSTREAM,
                        "child": _NOSTREAM,
                    }
                )
                child_ids = build(value)
                if child_ids:
                    entries[entry_id]["child"] = child_ids[0]
            else:
                entries.append(
                    {
                        "name": name,
                        "type": 2,
                        "data": value,
                        "left": _NOSTREAM,
                        "right": _NOSTREAM,
                        "child": _NOSTREAM,
                    }
                )
        for index, entry_id in enumerate(ids):
            if index + 1 < len(ids):
                entries[entry_id]["right"] = ids[index + 1]
        return ids

    top_ids = build(tree)
    if top_ids:
        entries[0]["child"] = top_ids[0]

    mini_blob = bytearray()
    minifat: list[int] = []
    starts: dict[int, int] = {}
    for entry_id, entry in enumerate(entries):
        if entry["type"] != 2 or len(entry["data"]) >= 4096:
            continue
        data = entry["data"]
        start = len(minifat)
        starts[entry_id] = start
        count = max(1, (len(data) + 63) // 64)
        mini_blob += data.ljust(count * 64, b"\x00")
        for i in range(count):
            minifat.append(start + i + 1 if i < count - 1 else _ENDOFCHAIN)

    sectors: list[bytes] = []
    fat: list[int] = []

    def add_chain(data: bytes) -> int:
        if not data:
            return _ENDOFCHAIN
        start = len(sectors)
        count = (len(data) + 511) // 512
        padded = data.ljust(count * 512, b"\x00")
        for i in range(count):
            sectors.append(padded[i * 512 : (i + 1) * 512])
            fat.append(start + i + 1 if i < count - 1 else _ENDOFCHAIN)
        return start

    entries[0]["start"] = add_chain(bytes(mini_blob))
    entries[0]["size"] = len(mini_blob)
    for entry_id, entry in enumerate(entries):
        if entry["type"] != 2:
            entry.setdefault("start", 0)
            entry.setdefault("size", 0)
            continue
        entry["size"] = len(entry["data"])
        if entry_id in starts:
            entry["start"] = starts[entry_id]
        else:
            entry["start"] = add_chain(entry["data"])
    minifat_start = add_chain(b"".join(struct.pack("<I", item) for item in minifat))

    dir_blob = bytearray()
    for entry in entries:
        raw = bytearray(128)
        encoded = entry["name"].encode("utf-16le") + b"\x00\x00"
        raw[: len(encoded)] = encoded
        struct.pack_into("<H", raw, 64, len(encoded))
        raw[66] = entry["type"]
        struct.pack_into("<III", raw, 68, entry["left"], entry["right"], entry["child"])
        struct.pack_into("<I", raw, 116, entry["start"])
        struct.pack_into("<Q", raw, 120, entry["size"])
        dir_blob += raw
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
    struct.pack_into("<I", header, 68, _ENDOFCHAIN)
    for i in range(109):
        struct.pack_into("<I", header, 76 + 4 * i, fat_start if i == 0 else _NOSTREAM)
    return bytes(header) + b"".join(sectors)


def _properties(codepage: int | None = None) -> bytes:
    """__properties_version1.0：32 字节头 + 定长项。"""
    data = bytearray(32)
    if codepage is not None:
        # PidTagMessageCodepage(0x3FFD) PT_LONG
        data += struct.pack("<IIQ", 0x3FFD0003, 0x06, codepage)
    return bytes(data)


def _unicode(text: str) -> bytes:
    return text.encode("utf-16le") + b"\x00\x00"


def _msg_tree(
    subject: str = "课文邮件",
    body: str = "第一段正文。\r\n第二段 abc。",
    *,
    ansi: bool = False,
    codepage: int | None = None,
    extra_root: dict | None = None,
) -> dict:
    root: dict = {
        "__properties_version1.0": _properties(codepage),
        "__substg1.0_001A001F": _unicode("IPM.Note"),
    }
    if ansi:
        if subject:
            root["__substg1.0_0037001E"] = subject.encode("gbk") + b"\x00"
        if body:
            root["__substg1.0_1000001E"] = body.encode("gbk") + b"\x00"
    else:
        if subject:
            root["__substg1.0_0037001F"] = _unicode(subject)
        if body:
            root["__substg1.0_1000001F"] = _unicode(body)
    if extra_root:
        root.update(extra_root)
    return root


def _write_msg(tmp_path, name="课文.msg", **kwargs) -> Path:
    path = tmp_path / name
    path.write_bytes(_cfb_tree(_msg_tree(**kwargs)))
    return path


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


def test_unicode_subject_body_metadata_and_attachment_excluded(tmp_path):
    msg = _write_msg(
        tmp_path,
        extra_root={
            # 发件人/收件人是元数据，不进正文。
            "__substg1.0_0C1A001F": _unicode("发件人张三"),
            "__substg1.0_0E04001F": _unicode("收件人李四"),
            "__recip_version1.0_#00000000": {
                "__properties_version1.0": bytes(8),
                "__substg1.0_3001001F": _unicode("收件人显示名"),
            },
            # 附件文件名与数据从不打开。
            "__attach_version1.0_#00000000": {
                "__properties_version1.0": bytes(8),
                "__substg1.0_3707001F": _unicode("附件秘密.txt"),
                "__substg1.0_37010102": "附件内容不进".encode(),
            },
        },
    )
    text = _only_text(classify_import_urls([msg.as_uri()]))
    assert text == "课文邮件\n第一段正文。\n第二段 abc。\n"


def test_ansi_gbk_with_message_codepage(tmp_path):
    msg = _write_msg(tmp_path, ansi=True, codepage=936)
    text = _only_text(classify_import_urls([msg.as_uri()]))
    assert text == "课文邮件\n第一段正文。\n第二段 abc。\n"


def test_ansi_without_codepage_falls_back_to_local_text(tmp_path):
    msg = _write_msg(tmp_path, ansi=True)
    text = _only_text(classify_import_urls([msg.as_uri()]))
    assert "第一段正文。" in text


def test_html_only_gbk_meta_and_plain_preferred(tmp_path):
    html = (
        '<html><head><meta charset="gbk"><script>脚本不进</script></head>'
        "<body><p>网页正文第一段</p><p>第二段</p></body></html>"
    ).encode("gbk")
    msg = _write_msg(
        tmp_path,
        body="",
        extra_root={"__substg1.0_10130102": html},
    )
    text = _only_text(classify_import_urls([msg.as_uri()]))
    assert text == "课文邮件\n网页正文第一段\n第二段\n"

    both = _write_msg(
        tmp_path,
        "双正文.msg",
        extra_root={"__substg1.0_10130102": "<p>HTML 版不重复</p>".encode()},
    )
    text = _only_text(classify_import_urls([both.as_uri()]))
    assert "第一段正文。" in text
    assert "HTML 版不重复" not in text


def _lzfu_literal_rtf(rtf: bytes) -> bytes:
    """LZFu 编码：字面字节 + 结束引用标记。"""
    stream = bytearray()
    for offset in range(0, len(rtf), 8):
        chunk = rtf[offset : offset + 8]
        stream.append(0)
        stream += chunk
        if len(chunk) < 8:
            # 补齐控制组：剩余位走引用结束标记。
            write_pos = (207 + offset + len(chunk)) % 4096
            stream[-len(chunk) - 1] = 1 << len(chunk)
            stream += struct.pack(">H", write_pos << 4)
            break
    else:
        write_pos = (207 + len(rtf)) % 4096
        stream.append(1)
        stream += struct.pack(">H", write_pos << 4)
    return (
        struct.pack("<II", len(stream) + 12, len(rtf))
        + b"LZFu"
        + bytes(4)
        + bytes(stream)
    )


def test_compressed_rtf_only_and_uncompressed_mela(tmp_path):
    rtf = rb"{\rtf1\ansi\ansicpg936 \'bf\'ce\'ce\'c4\'d5\'fd\'ce\'c4\par}"
    msg = _write_msg(
        tmp_path,
        body="",
        extra_root={"__substg1.0_10090102": _lzfu_literal_rtf(rtf)},
    )
    text = _only_text(classify_import_urls([msg.as_uri()]))
    assert text == "课文邮件\n课文正文\n"

    mela = struct.pack("<II", len(rtf) + 12, len(rtf)) + b"MELA" + bytes(4) + rtf
    plain = _write_msg(
        tmp_path,
        "未压缩.msg",
        body="",
        extra_root={"__substg1.0_10090102": mela},
    )
    assert "课文正文" in _only_text(classify_import_urls([plain.as_uri()]))


def test_lzfu_back_reference(tmp_path):
    # 字面 "{\rtf1 hello " 后引用字典里的 hello。
    literal = rb"{\rtf1 hello "
    rtf = literal + b"hello}"
    tokens: list[bytes] = [bytes([byte]) for byte in literal]
    tokens.append(struct.pack(">H", ((207 + 7) << 4) | (5 - 2)))
    tokens.append(b"}")
    write_pos = 207 + len(rtf)
    tokens.append(struct.pack(">H", write_pos << 4))
    stream = bytearray()
    for offset in range(0, len(tokens), 8):
        group = tokens[offset : offset + 8]
        control = 0
        payload = bytearray()
        for bit, token in enumerate(group):
            if len(token) == 2:
                control |= 1 << bit
            payload += token
        stream.append(control)
        stream += payload
    compressed = (
        struct.pack("<II", len(stream) + 12, len(rtf))
        + b"LZFu"
        + bytes(4)
        + bytes(stream)
    )
    msg = _write_msg(
        tmp_path,
        body="",
        extra_root={"__substg1.0_10090102": compressed},
    )
    assert "hello hello" in _only_text(classify_import_urls([msg.as_uri()]))


def test_embedded_message_recursive_attachment_data_excluded(tmp_path):
    embedded = _msg_tree(subject="转发主题", body="转发正文。")
    msg = _write_msg(
        tmp_path,
        extra_root={
            "__attach_version1.0_#00000000": {
                "__properties_version1.0": bytes(8),
                "__substg1.0_3707001F": _unicode("内嵌邮件.msg"),
                "__substg1.0_3701000D": embedded,
            },
            "__attach_version1.0_#00000001": {
                "__properties_version1.0": bytes(8),
                "__substg1.0_37010102": "普通附件不进".encode(),
            },
        },
    )
    text = _only_text(classify_import_urls([msg.as_uri()]))
    assert text == ("课文邮件\n第一段正文。\n第二段 abc。\n\n转发主题\n转发正文。\n")


def test_subject_only_and_renamed_doc_and_junk_rejected(tmp_path):
    subject_only = _write_msg(tmp_path, "只有主题.msg", body="")
    assert classify_import_urls([subject_only.as_uri()]) == []

    renamed = tmp_path / "串名.msg"
    renamed.write_bytes(_cfb_tree({"WordDocument": bytes(0x400)}))
    assert classify_import_urls([renamed.as_uri()]) == []

    fake = tmp_path / "fake.msg"
    fake.write_bytes(bytes.fromhex("d0cf11e0a1b11ae1") + bytes(504))
    assert classify_import_urls([fake.as_uri()]) == []

    junk = tmp_path / "junk.msg"
    junk.write_text("junk", encoding="utf-8")
    assert classify_import_urls([junk.as_uri()]) == []


def test_uppercase_suffix(tmp_path):
    msg = _write_msg(tmp_path, "A.MSG")
    assert "第一段正文" in _only_text(classify_import_urls([msg.as_uri()]))


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write_msg(folder, "b.msg")
    (folder / "c.msg").write_text("junk", encoding="utf-8")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_folder_plus_same_msg_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    msg = _write_msg(folder, "课文.msg")
    groups = classify_import_urls([folder.as_uri(), msg.as_uri()])
    assert _names(groups) == [("text", ["课文.txt"])]


def test_msg_inside_archive_not_recursive(tmp_path):
    inner = _write_msg(tmp_path, "inner.msg")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.msg")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_msg_accepted_bad_and_cap(tmp_path):
    msg = _write_msg(tmp_path)
    decision = evaluate_cli_args([str(msg)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(msg),)
    assert "Outlook 邮件 .msg" in usage_text("0.0.0")

    bad = tmp_path / "bad.msg"
    bad.write_text("junk", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Outlook 邮件里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(msg)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Outlook 邮件" in decision.stderr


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


def test_text_dialog_msg_expands_and_filter_lists_it(tmp_path):
    msg = _write_msg(tmp_path)
    _FakeFileDialog.files_value = [str(msg)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.msg" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["课文.txt"]
    assert Bridge._dialog_import_paths([str(msg)], "font") == []


def test_bridge_open_import_url_accepts_msg(tmp_path):
    msg = _write_msg(tmp_path)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(msg)) == msg.resolve().as_uri()
