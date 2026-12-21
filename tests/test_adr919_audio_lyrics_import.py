"""音频内嵌歌词导入（ADR-919）。

盘点：歌词认 .lrc、MIDI、乐谱与播放列表，唯
音频文件本身全路不认——内嵌在 ID3/Vorbis/
MP4/ASF/APEv2 标签里的歌词只能在播放器里逐
行复制。改：只 seek 读标签区抽歌词（章节/简
介兜底、歌名歌手作首行）为单个纯文本 .txt 进
同一缓存与文本预览队列，顶层拖放/粘贴/命令
行/转发、文本对话框、文件夹内成员都认；无歌
词走既有空包承接面，压缩包内成员不递归，音
频数据/封面图从不读入。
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


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def _write(tmp_path, name, content):
    path = tmp_path / name
    path.write_bytes(content)
    return path


def _syncsafe(number):
    return bytes(
        [
            (number >> 21) & 0x7F,
            (number >> 14) & 0x7F,
            (number >> 7) & 0x7F,
            number & 0x7F,
        ]
    )


def _frame(frame_id, payload, version=3):
    if version == 4:
        return frame_id + _syncsafe(len(payload)) + b"\x00\x00" + payload
    return frame_id + struct.pack(">I", len(payload)) + b"\x00\x00" + payload


def _text_frame(frame_id, text, version=3):
    return _frame(frame_id, b"\x03" + text.encode(), version)


def _id3(frames, version=3):
    body = b"".join(frames)
    return b"ID3" + bytes([version, 0, 0]) + _syncsafe(len(body)) + body


def _mp3_with_uslt():
    uslt = _frame(
        b"USLT",
        b"\x03eng\x00" + "[00:02.00]第二行\n[00:01.00]第一行\n[Chorus]".encode(),
    )
    return (
        _id3([_text_frame(b"TIT2", "青花瓷"), _text_frame(b"TPE1", "周杰伦"), uslt])
        + b"\xff\xfb"
        + b"\x00" * 64
    )


def _vorbis(entries):
    out = struct.pack("<I", 4) + b"vend" + struct.pack("<I", len(entries))
    for entry in entries:
        raw = entry.encode()
        out += struct.pack("<I", len(raw)) + raw
    return out


def _flac(entries, picture_bytes=0):
    comment = _vorbis(entries)
    blocks = bytes([0x00]) + (34).to_bytes(3, "big") + b"\x00" * 34
    if picture_bytes:
        blocks += bytes([0x06]) + picture_bytes.to_bytes(3, "big")
        blocks += b"\xff" * picture_bytes
    blocks += bytes([0x84]) + len(comment).to_bytes(3, "big") + comment
    return b"fLaC" + blocks + b"\xff\xf8" + b"\x00" * 32


def _ogg_page(packet, serial=1, sequence=0):
    segments = []
    remaining = len(packet)
    while remaining >= 255:
        segments.append(255)
        remaining -= 255
    segments.append(remaining)
    return (
        b"OggS\x00\x02"
        + b"\x00" * 8
        + struct.pack("<II", serial, sequence)
        + b"\x00" * 4
        + bytes([len(segments)])
        + bytes(segments)
        + packet
    )


def _atom(atom_type, payload):
    return struct.pack(">I", 8 + len(payload)) + atom_type + payload


def _data_atom(text):
    return _atom(b"data", struct.pack(">II", 1, 0) + text.encode())


def _m4a(items, chapters=()):
    ilst = _atom(
        b"ilst", b"".join(_atom(key, _data_atom(value)) for key, value in items)
    )
    meta = _atom(b"meta", b"\x00" * 4 + _atom(b"hdlr", b"\x00" * 24) + ilst)
    udta = meta
    if chapters:
        body = b"\x01\x00\x00\x00\x00" + struct.pack(">I", len(chapters))
        for index, title in enumerate(chapters):
            raw = title.encode()
            body += struct.pack(">Q", index * 10_000_000) + bytes([len(raw)]) + raw
        udta += _atom(b"chpl", body)
    moov = _atom(b"moov", _atom(b"udta", udta))
    return (
        _atom(b"ftyp", b"M4A \x00\x00\x00\x00M4A ")
        + _atom(b"mdat", b"\x00" * 64)
        + moov
    )


def test_mp3_uslt_lrc_sorted_with_header(tmp_path):
    doc = _write(tmp_path, "song.mp3", _mp3_with_uslt())
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["song.txt"])]
    assert _read(groups[0][1][0]) == "青花瓷 - 周杰伦\n第一行\n第二行\n"


def test_mp3_sylt_and_chap(tmp_path):
    sylt_payload = b"\x03eng\x02\x01\x00"
    for stamp, text in ((2000, "后唱"), (1000, "先唱")):
        sylt_payload += text.encode() + b"\x00" + struct.pack(">I", stamp)
    doc = _write(
        tmp_path,
        "sync.mp3",
        _id3([_text_frame(b"TIT2", "同步歌"), _frame(b"SYLT", sylt_payload)])
        + b"\xff\xfb",
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "同步歌\n先唱\n后唱\n"

    chap = _frame(
        b"CHAP",
        b"ch1\x00"
        + struct.pack(">IIII", 0, 1000, 0xFFFFFFFF, 0xFFFFFFFF)
        + _text_frame(b"TIT2", "第一章"),
    )
    book = _write(
        tmp_path, "book.mp3", _id3([_text_frame(b"TIT2", "有声书"), chap]) + b"\xff\xfb"
    )
    groups = classify_import_urls([book.as_uri()])
    assert _read(groups[0][1][0]) == "有声书\n第一章\n"


def test_id3v24_utf16_and_gbk_latin1_slot(tmp_path):
    uslt = _frame(
        b"USLT",
        b"\x01eng\x00\x00" + "歌词一行\n歌词二行".encode("utf-16"),
        version=4,
    )
    doc = _write(
        tmp_path,
        "v24.mp3",
        _id3([_text_frame(b"TIT2", "标题", version=4), uslt], version=4) + b"\xff\xfb",
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "标题\n歌词一行\n歌词二行\n"

    gbk_uslt = _frame(b"USLT", b"\x00eng\x00" + "中文歌词".encode("gbk"))
    gbk_title = _frame(b"TIT2", b"\x00" + "中文歌名".encode("gbk"))
    doc = _write(tmp_path, "gbk.mp3", _id3([gbk_title, gbk_uslt]) + b"\xff\xfb")
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "中文歌名\n中文歌词\n"


def test_title_only_and_bad_return_empty(tmp_path):
    title_only = _write(
        tmp_path, "a.mp3", _id3([_text_frame(b"TIT2", "只有歌名")]) + b"\xff\xfb"
    )
    bad = _write(tmp_path, "b.flac", b"not flac at all")
    empty = _write(tmp_path, "c.ogg", b"")
    for doc in (title_only, bad, empty):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.mp3").as_uri()]) == []


def test_flac_vorbis_picture_block_skipped(tmp_path):
    doc = _write(
        tmp_path,
        "song.flac",
        _flac(
            ["TITLE=晴天", "ARTIST=周杰伦", "LYRICS=故事的小黄花\n从出生那年就飘着"],
            picture_bytes=4096,
        ),
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "晴天 - 周杰伦\n故事的小黄花\n从出生那年就飘着\n"


def test_ogg_vorbis_opus_and_speex(tmp_path):
    entries = ["TITLE=稻香", "LYRICS=还记得你说家是唯一的城堡"]
    vorbis = _write(
        tmp_path,
        "a.ogg",
        _ogg_page(b"\x01vorbis" + b"\x00" * 23)
        + _ogg_page(b"\x03vorbis" + _vorbis(entries), sequence=1),
    )
    opus = _write(tmp_path, "b.opus", _ogg_page(b"OpusTags" + _vorbis(entries)))
    speex = _write(
        tmp_path,
        "c.spx",
        _ogg_page(b"Speex   " + b"\x00" * 72) + _ogg_page(_vorbis(entries), sequence=1),
    )
    for doc in (vorbis, opus, speex):
        groups = classify_import_urls([doc.as_uri()])
        assert _read(groups[0][1][0]) == "稻香\n还记得你说家是唯一的城堡\n"


def test_m4a_ilst_lyrics_and_chpl_fallback(tmp_path):
    doc = _write(
        tmp_path,
        "song.m4a",
        _m4a(
            [
                (b"\xa9nam", "夜曲"),
                (b"\xa9ART", "周杰伦"),
                (b"\xa9lyr", "一群嗜血的蚂蚁\n被腐肉所吸引"),
            ]
        ),
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "夜曲 - 周杰伦\n一群嗜血的蚂蚁\n被腐肉所吸引\n"

    book = _write(
        tmp_path,
        "book.m4b",
        _m4a([(b"\xa9nam", "有声书")], chapters=["第一章 开始", "第二章 继续"]),
    )
    groups = classify_import_urls([book.as_uri()])
    assert _read(groups[0][1][0]) == "有声书\n第一章 开始\n第二章 继续\n"


def _riff_chunk(chunk_id, payload):
    return (
        chunk_id
        + struct.pack("<I", len(payload))
        + payload
        + (b"\x00" if len(payload) % 2 else b"")
    )


def test_wav_id3_and_info(tmp_path):
    id3 = _id3(
        [
            _frame(b"USLT", b"\x03eng\x00" + "波形歌词".encode()),
        ]
    )
    info = b"INFO" + _riff_chunk(b"INAM", "波形歌\x00".encode())
    body = b"WAVE" + _riff_chunk(b"fmt ", b"\x00" * 16)
    body += _riff_chunk(b"data", b"\x00" * 100)
    body += _riff_chunk(b"LIST", info) + _riff_chunk(b"id3 ", id3)
    doc = _write(tmp_path, "song.wav", b"RIFF" + struct.pack("<I", len(body)) + body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "波形歌\n波形歌词\n"


def test_aiff_id3_chunk(tmp_path):
    id3 = _id3([_frame(b"USLT", b"\x03eng\x00" + "苹果歌词".encode())])
    chunk = b"ID3 " + struct.pack(">I", len(id3)) + id3
    if len(id3) % 2:
        chunk += b"\x00"
    body = b"AIFF" + chunk
    doc = _write(tmp_path, "song.aiff", b"FORM" + struct.pack(">I", len(body)) + body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "苹果歌词\n"


def _asf_object(guid_hex, payload):
    return bytes.fromhex(guid_hex) + struct.pack("<Q", 24 + len(payload)) + payload


def test_wma_asf_lyrics(tmp_path):
    def utf16(text):
        return (text + "\x00").encode("utf-16-le")

    title, author = utf16("威玛歌"), utf16("歌手")
    content = struct.pack("<HHHHH", len(title), len(author), 0, 0, 0) + title + author
    name, value = utf16("WM/Lyrics"), utf16("威玛歌词一行\n威玛歌词二行")
    ext_entry = struct.pack("<H", len(name)) + name
    ext_entry += struct.pack("<HH", 0, len(value)) + value
    ext = struct.pack("<H", 1) + ext_entry
    objects = _asf_object("3326b2758e66cf11a6d900aa0062ce6c", content)
    objects += _asf_object("4026b2758e66cf11a6d900aa0062ce6c", ext)
    header = bytes.fromhex("3026b2758e66cf11a6d900aa0062ce6c")
    header += struct.pack("<Q", 30 + len(objects)) + struct.pack("<I", 2) + b"\x01\x02"
    doc = _write(tmp_path, "song.wma", header + objects + b"\x00" * 64)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "威玛歌 - 歌手\n威玛歌词一行\n威玛歌词二行\n"


def _ape_tag(items):
    body = b""
    for key, value in items:
        raw = value.encode()
        body += struct.pack("<II", len(raw), 0) + key.encode() + b"\x00" + raw
    footer = b"APETAGEX" + struct.pack("<IIII", 2000, len(body) + 32, len(items), 0)
    footer += b"\x00" * 8
    return body + footer


def test_ape_family_and_lyrics3_id3v1(tmp_path):
    doc = _write(
        tmp_path,
        "song.wv",
        b"wvpk"
        + b"\x00" * 64
        + _ape_tag([("Title", "猿歌"), ("Lyrics", "猿歌词一行")]),
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "猿歌\n猿歌词一行\n"

    lyr = "LYR" + f"{len('旧歌词'.encode('gbk')):05d}" + "旧歌词"
    fields = ("LYRICSBEGIN" + lyr).encode("gbk")
    lyrics3 = fields + f"{len(fields):06d}".encode() + b"LYRICS200"
    id3v1 = b"TAG" + "旧歌".encode("gbk").ljust(30, b"\x00")
    id3v1 += "旧歌手".encode("gbk").ljust(30, b"\x00") + b"\x00" * 65
    doc = _write(tmp_path, "old.mp3", b"\xff\xfb" + b"\x00" * 64 + lyrics3 + id3v1)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "旧歌 - 旧歌手\n旧歌词\n"


def test_dsf_metadata_offset_id3(tmp_path):
    id3 = _id3([_frame(b"USLT", b"\x03eng\x00" + "高清歌词".encode())])
    header = b"DSD " + struct.pack("<QQQ", 28, 28 + 64 + len(id3), 28 + 64)
    doc = _write(tmp_path, "song.dsf", header + b"\x00" * 64 + id3)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "高清歌词\n"


def test_audio_uppercase_suffix(tmp_path):
    doc = _write(tmp_path, "SONG.MP3", _mp3_with_uslt())
    groups = classify_import_urls([doc.as_uri()])
    assert "第一行" in _read(groups[0][1][0])


def test_audio_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    _write(folder, "02-song.mp3", _mp3_with_uslt())
    _write(folder, "03-bad.flac", b"bad")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["01-序.txt", "02-song.txt", "04-尾.txt"])]


def test_folder_plus_same_audio_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "song.mp3", _mp3_with_uslt())
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["song.txt"])]


def test_audio_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path, "inner.mp3", _mp3_with_uslt())
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.mp3")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_audio_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.mp3", _mp3_with_uslt())
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert "音频" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.mp3", b"not audio")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "音频里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个音频文件" in decision.stderr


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


def test_text_dialog_audio_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.flac", _flac(["LYRICS=对话框歌词"]))
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for suffix in ("*.mp3", "*.flac", "*.m4a", "*.wma", "*.dsf"):
        assert suffix in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_audio(tmp_path):
    doc = _write(tmp_path, "a.mp3", _mp3_with_uslt())
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
