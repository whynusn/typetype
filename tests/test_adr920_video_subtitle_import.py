"""视频内嵌字幕导入（ADR-920）。

盘点：字幕认 .srt/.vtt/.ass 等外挂文件、音频
认内嵌歌词，唯视频文件本身全路不认——内嵌
在 MP4 tx3g、MKV S_TEXT、AVI txts、FLV 脚
本、ASF CAPTION 里的台词只能在播放器里逐
句复制。改：只 seek 走容器结构抽字幕（章
节/简介兜底、片名作首行）为单个纯文本
.txt 进同一缓存与文本预览队列，顶层拖放/
粘贴/命令行/转发、文本对话框、文件夹内成
员都认；无字幕走既有空包承接面，压缩包内
成员不递归，音视频数据从不读入。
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


def _atom(atom_type, payload):
    return struct.pack(">I", 8 + len(payload)) + atom_type + payload


def _tx3g(text):
    raw = text.encode()
    return struct.pack(">H", len(raw)) + raw + _atom(b"styl", b"\x00" * 8)


def _trak(track_id, handler, fmt, samples, chunk_offset):
    tkhd = _atom(
        b"tkhd",
        b"\x00" * 4 + struct.pack(">IIII", 0, 0, track_id, 0) + b"\x00" * 64,
    )
    hdlr = _atom(b"hdlr", b"\x00" * 8 + handler + b"\x00" * 12)
    stsd = _atom(
        b"stsd",
        b"\x00" * 4 + struct.pack(">I", 1) + struct.pack(">I", 16) + fmt + b"\x00" * 8,
    )
    stsz = _atom(
        b"stsz",
        b"\x00" * 4
        + struct.pack(">II", 0, len(samples))
        + b"".join(struct.pack(">I", len(sample)) for sample in samples),
    )
    stco = _atom(b"stco", b"\x00" * 4 + struct.pack(">II", 1, chunk_offset))
    stsc = _atom(b"stsc", b"\x00" * 4 + struct.pack(">IIII", 1, 1, len(samples), 1))
    stbl = _atom(b"stbl", stsd + stsz + stco + stsc)
    mdia = _atom(b"mdia", hdlr + _atom(b"minf", stbl))
    return _atom(b"trak", tkhd + mdia)


def _mp4(title=""):
    ftyp = _atom(b"ftyp", b"isom\x00\x00\x00\x00isomiso2")
    video_samples = [b"\x00\x00\x00\x01\x67video-junk"]
    subtitle_samples = [
        _tx3g("<i>第一句台词</i>"),
        _tx3g(""),
        _tx3g("第二句\\N换行"),
        _tx3g("第二句\\N换行"),
    ]
    mdat_payload = b"".join(video_samples + subtitle_samples)
    mdat_offset = len(ftyp) + 8
    subtitle_offset = mdat_offset + len(video_samples[0])
    moov_children = _trak(1, b"vide", b"avc1", video_samples, mdat_offset)
    moov_children += _trak(2, b"sbtl", b"tx3g", subtitle_samples, subtitle_offset)
    if title:
        data = _atom(b"data", struct.pack(">II", 1, 0) + title.encode())
        ilst = _atom(b"ilst", _atom(b"\xa9nam", data))
        meta = _atom(b"meta", b"\x00" * 4 + ilst)
        moov_children += _atom(b"udta", meta)
    return ftyp + _atom(b"mdat", mdat_payload) + _atom(b"moov", moov_children)


def test_mp4_tx3g_subtitles_with_title(tmp_path):
    doc = _write(tmp_path, "film.mp4", _mp4(title="示例电影"))
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["film.txt"])]
    assert _read(groups[0][1][0]) == "示例电影\n第一句台词\n第二句\n换行\n"


def test_mp4_stpp_and_wvtt_samples(tmp_path):
    ftyp = _atom(b"ftyp", b"isom\x00\x00\x00\x00isom")
    stpp = (
        '<?xml version="1.0"?><tt xmlns="http://www.w3.org/ns/ttml">'
        "<body><div><p>TTML 台词</p></div></body></tt>"
    ).encode()
    wvtt = _atom(b"vttc", _atom(b"payl", "VTT 台词".encode()))
    samples = [stpp, wvtt]
    # 两条轨各一样本，台词字数同量级时取先到轨；
    # 这里分开两份文件逐个验样本口径。
    for name, fmt, sample in (
        ("a.mov", b"stpp", stpp),
        ("b.m4v", b"wvtt", wvtt),
    ):
        offset = len(ftyp) + 8
        moov = _atom(b"moov", _trak(1, b"subt", fmt, [sample], offset))
        doc = _write(tmp_path, name, ftyp + _atom(b"mdat", sample) + moov)
        groups = classify_import_urls([doc.as_uri()])
        assert "台词" in _read(groups[0][1][0])
    assert samples


def test_mp4_fragmented_trun_subtitles(tmp_path):
    ftyp = _atom(b"ftyp", b"isom\x00\x00\x00\x00isom")
    sample = _tx3g("碎片台词")
    moov = _atom(b"moov", _trak(3, b"sbtl", b"tx3g", [], 0))
    # moof 在 mdat 之前：trun data-offset 相对
    # moof 起点，样本紧跟 moof 之后 mdat 载荷。
    tfhd = _atom(
        b"tfhd", b"\x00\x02\x00\x00" + struct.pack(">I", 3)
    )  # default-base-is-moof
    trun_body = b"\x00\x00\x02\x01" + struct.pack(">IiI", 1, 0, len(sample))
    placeholder = _atom(b"moof", _atom(b"traf", tfhd + _atom(b"trun", trun_body)))
    data_offset = len(placeholder) + 8
    trun_body = b"\x00\x00\x02\x01" + struct.pack(">IiI", 1, data_offset, len(sample))
    moof = _atom(b"moof", _atom(b"traf", tfhd + _atom(b"trun", trun_body)))
    doc = _write(tmp_path, "frag.mp4", ftyp + moov + moof + _atom(b"mdat", sample))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "碎片台词\n"


def test_mp4_title_only_and_c608_return_empty(tmp_path):
    ftyp = _atom(b"ftyp", b"isom\x00\x00\x00\x00isom")
    data = _atom(b"data", struct.pack(">II", 1, 0) + "只有片名".encode())
    ilst = _atom(b"ilst", _atom(b"\xa9nam", data))
    meta = _atom(b"meta", b"\x00" * 4 + ilst)
    moov = _atom(b"moov", _atom(b"udta", meta))
    doc = _write(tmp_path, "title.mp4", ftyp + _atom(b"mdat", b"\x00" * 8) + moov)
    assert classify_import_urls([doc.as_uri()]) == []

    sample = _tx3g("闭路字幕二进制不该抽")
    offset = len(ftyp) + 8
    moov = _atom(b"moov", _trak(1, b"sbtl", b"c608", [sample], offset))
    doc = _write(tmp_path, "cc.mp4", ftyp + _atom(b"mdat", sample) + moov)
    assert classify_import_urls([doc.as_uri()]) == []


def _ebml(element_id, payload):
    if len(payload) < 127:
        size = bytes([0x80 | len(payload)])
    elif len(payload) < 16383:
        size = struct.pack(">H", 0x4000 | len(payload))
    else:
        size = b"\x20" + len(payload).to_bytes(3, "big")
    return element_id + size + payload


def _ebml_uint(element_id, value):
    raw = value.to_bytes(max(1, (value.bit_length() + 7) // 8), "big")
    return _ebml(element_id, raw)


def _ebml_str(element_id, text):
    return _ebml(element_id, text.encode())


def _track(number, track_type, codec, private=b"", forced=False, default=True):
    entry = _ebml_uint(b"\xd7", number) + _ebml_uint(b"\x83", track_type)
    entry += _ebml_str(b"\x86", codec)
    if private:
        entry += _ebml(b"\x63\xa2", private)
    if forced:
        entry += _ebml_uint(b"\x55\xaa", 1)
    if not default:
        entry += _ebml_uint(b"\x88", 0)
    return _ebml(b"\xae", entry)


def _block(track, timecode, payload, *, group=False):
    body = bytes([0x80 | track]) + struct.pack(">h", timecode) + b"\x00" + payload
    if group:
        return _ebml(b"\xa0", _ebml(b"\xa1", body))
    return _ebml(b"\xa3", body)


def _mkv(tracks, blocks, info=b"", chapters=b"", tags=b""):
    segment = info + _ebml(b"\x16\x54\xae\x6b", tracks) + chapters + tags
    segment += _ebml(b"\x1f\x43\xb6\x75", _ebml_uint(b"\xe7", 0) + blocks)
    return _ebml(b"\x1a\x45\xdf\xa3", b"\x42\x86\x81\x01") + _ebml(
        b"\x18\x53\x80\x67", segment
    )


def test_mkv_ass_subtitles_sorted_forced_ignored(tmp_path):
    private = (
        "[Script Info]\n[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text\n"
    ).encode()
    tracks = _track(1, 1, "V_MPEG4/ISO/AVC")
    tracks += _track(2, 17, "S_TEXT/ASS", private)
    tracks += _track(3, 17, "S_TEXT/UTF8", forced=True)
    blocks = _block(1, 0, b"\x00" * 64)
    blocks += _block(2, 2000, "2,0,Default,,0,0,0,,{\\an8}第二句,带逗号".encode())
    blocks += _block(3, 500, "招牌字".encode())
    blocks += _block(2, 1000, "1,0,Default,,0,0,0,,第一句".encode(), group=True)
    info = _ebml(b"\x15\x49\xa9\x66", _ebml_str(b"\x7b\xa9", "MKV 电影"))
    doc = _write(tmp_path, "film.mkv", _mkv(tracks, blocks, info=info))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "MKV 电影\n第一句\n第二句,带逗号\n"


def test_webm_utf8_lacing_and_chapters_fallback(tmp_path):
    tracks = _track(1, 17, "S_TEXT/WEBVTT")
    frame_a, frame_b = "甲句".encode(), "乙句".encode()
    laced = bytes([1, len(frame_a)]) + frame_a + frame_b
    body = bytes([0x81]) + struct.pack(">h", 0) + b"\x02" + laced
    blocks = _ebml(b"\xa3", body)
    doc = _write(tmp_path, "clip.webm", _mkv(tracks, blocks))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "甲句\n乙句\n"

    tracks = _track(1, 17, "S_HDMV/PGS")
    blocks = _block(1, 0, b"\x00" * 32)
    chapter = _ebml(b"\xb6", _ebml(b"\x80", _ebml_str(b"\x85", "第一章 开场")))
    chapters = _ebml(b"\x10\x43\xa7\x70", _ebml(b"\x45\xb9", chapter))
    doc = _write(tmp_path, "pgs.mkv", _mkv(tracks, blocks, chapters=chapters))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "第一章 开场\n"


def _riff_chunk(chunk_id, payload):
    pad = b"\x00" if len(payload) % 2 else b""
    return chunk_id + struct.pack("<I", len(payload)) + payload + pad


def _riff_list(form, payload):
    return _riff_chunk(b"LIST", form + payload)


def test_avi_text_stream_gbk_and_info(tmp_path):
    strl_video = _riff_list(b"strl", _riff_chunk(b"strh", b"vids" + b"\x00" * 52))
    strl_text = _riff_list(b"strl", _riff_chunk(b"strh", b"txts" + b"\x00" * 52))
    hdrl = _riff_list(
        b"hdrl", _riff_chunk(b"avih", b"\x00" * 56) + strl_video + strl_text
    )
    info = _riff_list(
        b"INFO",
        _riff_chunk(b"INAM", "AVI 电影".encode("gbk") + b"\x00")
        + _riff_chunk(b"ICMT", "简介一行".encode("gbk") + b"\x00"),
    )
    movi = _riff_list(
        b"movi",
        _riff_chunk(b"00dc", b"\xff" * 64)
        + _riff_chunk(b"01tx", "第一句台词".encode("gbk") + b"\x00")
        + _riff_list(b"rec ", _riff_chunk(b"01tx", "第二句台词".encode("gbk"))),
    )
    content = b"RIFF" + struct.pack("<I", 4 + len(hdrl + info + movi)) + b"AVI "
    doc = _write(tmp_path, "film.avi", content + hdrl + info + movi)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "AVI 电影\n第一句台词\n第二句台词\n"


def _amf_string(text):
    raw = text.encode()
    return b"\x02" + struct.pack(">H", len(raw)) + raw


def _amf_object(items, *, ecma=False):
    body = b""
    for key, value in items:
        raw_key = key.encode()
        body += struct.pack(">H", len(raw_key)) + raw_key + _amf_string(value)
    body += b"\x00\x00\x09"
    if ecma:
        return b"\x08" + struct.pack(">I", len(items)) + body
    return b"\x03" + body


def _flv_tag(tag_type, payload):
    header = bytes([tag_type]) + len(payload).to_bytes(3, "big") + b"\x00" * 7
    return header + payload + struct.pack(">I", 11 + len(payload))


def test_flv_script_captions_and_metadata(tmp_path):
    tags = _flv_tag(
        18,
        _amf_string("onMetaData")
        + _amf_object([("title", "FLV 电影"), ("description", "简介")], ecma=True),
    )
    tags += _flv_tag(9, b"\x17" + b"\x00" * 64)
    tags += _flv_tag(
        18, _amf_string("onTextData") + _amf_object([("text", "第一句字幕")])
    )
    tags += _flv_tag(
        18, _amf_string("onTextData") + _amf_object([("text", "第二句字幕")])
    )
    content = b"FLV\x01\x05" + struct.pack(">I", 9) + struct.pack(">I", 0) + tags
    doc = _write(tmp_path, "film.flv", content)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "FLV 电影\n第一句字幕\n第二句字幕\n"


def _asf_object(guid_hex, payload):
    return bytes.fromhex(guid_hex) + struct.pack("<Q", 24 + len(payload)) + payload


def _asf_file(objects):
    header = bytes.fromhex("3026b2758e66cf11a6d900aa0062ce6c")
    header += struct.pack("<Q", 30 + len(objects)) + struct.pack("<I", 2) + b"\x01\x02"
    return header + objects + b"\x00" * 64


def test_wmv_caption_commands_sorted(tmp_path):
    def utf16(text):
        return (text + "\x00").encode("utf-16-le")

    title, author = utf16("WMV 电影"), utf16("导演")
    description = utf16("剧情简介")
    content = (
        struct.pack("<HHHHH", len(title), len(author), 0, len(description), 0)
        + title
        + author
        + description
    )
    objects = _asf_object("3326b2758e66cf11a6d900aa0062ce6c", content)
    types = [utf16("URL"), utf16("CAPTION")]
    commands = [(2000, 1, utf16("第二句")), (1000, 1, utf16("第一句"))]
    commands.append((500, 0, utf16("https://example.invalid")))
    script = b"\x00" * 16 + struct.pack("<I", 0)
    script += struct.pack("<HH", len(commands), len(types))
    for name in types:
        script += struct.pack("<H", len(name)) + name
    for stamp, type_index, command in commands:
        script += struct.pack("<IHH", stamp, type_index, len(command)) + command
    objects += _asf_object("301afb1e620bd011a39b00a0c90348f6", script)
    doc = _write(tmp_path, "film.wmv", _asf_file(objects))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "WMV 电影 - 导演\n第一句\n第二句\n"


def test_wmv_description_fallback_title_only_empty(tmp_path):
    def utf16(text):
        return (text + "\x00").encode("utf-16-le")

    title, description = utf16("只有简介"), utf16("简介正文一行")
    content = struct.pack("<HHHHH", len(title), 0, 0, len(description), 0)
    content += title + description
    objects = _asf_object("3326b2758e66cf11a6d900aa0062ce6c", content)
    doc = _write(tmp_path, "desc.asf", _asf_file(objects))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "只有简介\n简介正文一行\n"

    content = struct.pack("<HHHHH", len(title), 0, 0, 0, 0) + title
    objects = _asf_object("3326b2758e66cf11a6d900aa0062ce6c", content)
    doc = _write(tmp_path, "title.wmv", _asf_file(objects))
    assert classify_import_urls([doc.as_uri()]) == []


def test_video_uppercase_suffix(tmp_path):
    doc = _write(tmp_path, "FILM.MP4", _mp4())
    groups = classify_import_urls([doc.as_uri()])
    assert "第一句台词" in _read(groups[0][1][0])


def test_video_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    _write(folder, "02-film.mp4", _mp4())
    _write(folder, "03-bad.mkv", b"bad")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["01-序.txt", "02-film.txt", "04-尾.txt"])]


def test_folder_plus_same_video_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "film.mp4", _mp4())
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["film.txt"])]


def test_video_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path, "inner.mp4", _mp4())
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.mp4")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_video_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.mp4", _mp4())
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert "视频" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.mkv", b"not video")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "视频里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个视频文件" in decision.stderr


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


def test_text_dialog_video_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.mp4", _mp4())
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for suffix in ("*.mp4", "*.mkv", "*.webm", "*.avi", "*.wmv", "*.flv"):
        assert suffix in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_video(tmp_path):
    doc = _write(tmp_path, "a.mkv", _mp4())
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
