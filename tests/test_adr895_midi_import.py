""".mid/.midi/.kar MIDI 卡拉OK抽歌词导入（ADR-895）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook/网页存档/笔记本/大纲/翻译文件/文
献库/日历名片/标记文本/剧本全认，唯独 MIDI 卡
拉OK全路不认；.kar/.mid 是歌词的另一大现成来
源，改扩展名当 txt 会把二进制事件流一起打。
改：分类单点只抽歌词事件（无歌词事件回落 KAR
文本事件）为单个纯文本 .txt 进同一缓存与文本
预览队列，顶层拖放/粘贴/命令行/转发、文本对
话框、文件夹内成员都认；无歌词走既有空包承
接面，压缩包内成员不递归。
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

BS = chr(92)


def _vlq(value):
    out = [value & 0x7F]
    value >>= 7
    while value:
        out.append(0x80 | (value & 0x7F))
        value >>= 7
    return bytes(reversed(out))


def _meta(meta_type, data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return b"\xff" + bytes([meta_type]) + _vlq(len(data)) + data


def _track(events):
    body = b"".join(_vlq(delta) + event for delta, event in events)
    return b"MTrk" + struct.pack(">I", len(body)) + body


def _smf(fmt, tracks):
    return b"MThd" + struct.pack(">IHHH", 6, fmt, len(tracks), 96) + b"".join(tracks)


def _write(tmp_path, name, data):
    doc = tmp_path / name
    doc.write_bytes(data)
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


def _lyric_track(*fragments):
    events = [(0, _meta(0x05, fragment)) for fragment in fragments]
    events.append((0, _meta(0x2F, b"")))
    return _track(events)


def test_lyric_events_syllables_lines_and_paragraphs(tmp_path):
    doc = _write(
        tmp_path,
        "song.mid",
        _smf(
            0,
            [
                _lyric_track(
                    "hel-",
                    "lo ",
                    "world",
                    "/",
                    "你",
                    "好",
                    BS,
                    "第二段",
                    "/",
                )
            ],
        ),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "hello world\n你好\n\n第二段\n"
    )


def test_kar_text_events_title_and_headers(tmp_path):
    doc = _write(
        tmp_path,
        "song.kar",
        _smf(
            0,
            [
                _track(
                    [
                        (0, _meta(0x01, "@KMIDI KARAOKE FILE")),
                        (0, _meta(0x01, "@T夜行人")),
                        (0, _meta(0x01, "@L中文")),
                        (0, _meta(0x01, "@I作词：张三")),
                        (0, _meta(0x01, "雨")),
                        (96, _meta(0x01, "声")),
                        (96, _meta(0x01, "/")),
                        (0, _meta(0x01, "敲窗")),
                        (0, _meta(0x2F, b"")),
                    ]
                )
            ],
        ),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "夜行人\n\n雨声\n敲窗\n"
    )


def test_gbk_lyric_bytes(tmp_path):
    doc = _write(
        tmp_path,
        "song.kar",
        _smf(
            0,
            [
                _track(
                    [
                        (0, _meta(0x01, "@T夜行人".encode("gbk"))),
                        (0, _meta(0x01, "雨声敲窗".encode("gbk"))),
                        (0, _meta(0x2F, b"")),
                    ]
                )
            ],
        ),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == ("夜行人\n\n雨声敲窗\n")


def test_format1_tracks_running_status_and_sysex(tmp_path):
    conductor = _track(
        [
            (0, _meta(0x03, "夜行人")),
            (0, _meta(0x02, "版权不进")),
            (0, _meta(0x51, b"\x07\xa1\x20")),
            (0, _meta(0x2F, b"")),
        ]
    )
    notes = _track(
        [
            (0, b"\xc0\x00"),  # program change：1 数据字节
            (0, b"\x90\x3c\x64"),  # note on
            (96, b"\x3c\x00"),  # running status note on
            (0, b"\xf0\x03\x7e\x7f\x09"),  # SysEx 跳过
            (0, b"\xe0\x00\x40"),  # pitch bend：2 数据字节
            (0, _meta(0x2F, b"")),
        ]
    )
    lyrics = _track(
        [
            (0, _meta(0x04, "人声")),
            (0, _meta(0x06, "主歌")),
            (0, _meta(0x05, "雨声")),
            (96, _meta(0x05, "/")),
            (0, _meta(0x05, "敲窗")),
            (0, _meta(0x2F, b"")),
        ]
    )
    doc = _write(tmp_path, "song.midi", _smf(1, [conductor, notes, lyrics]))
    assert _only_text(classify_import_urls([doc.as_uri()])) == "雨声\n敲窗\n"


def test_duet_tracks_merge_by_tick(tmp_path):
    first = _track(
        [
            (0, _meta(0x05, "甲")),
            (192, _meta(0x05, "丙")),
            (0, _meta(0x2F, b"")),
        ]
    )
    second = _track(
        [
            (96, _meta(0x05, "乙")),
            (192, _meta(0x05, "丁")),
            (0, _meta(0x2F, b"")),
        ]
    )
    doc = _write(tmp_path, "duet.mid", _smf(1, [first, second]))
    assert _only_text(classify_import_urls([doc.as_uri()])) == "甲乙丙丁\n"


def test_lyric_events_win_over_text_events(tmp_path):
    doc = _write(
        tmp_path,
        "song.kar",
        _smf(
            0,
            [
                _track(
                    [
                        (0, _meta(0x01, "文本事件不进")),
                        (0, _meta(0x05, "歌词事件")),
                        (0, _meta(0x2F, b"")),
                    ]
                )
            ],
        ),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "歌词事件\n"


def test_format2_tracks_keep_track_order(tmp_path):
    doc = _write(
        tmp_path,
        "two.mid",
        _smf(2, [_lyric_track("第一首"), _lyric_track("第二首")]),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "第一首第二首\n"


def test_unknown_chunk_skipped_and_truncated_track_salvaged(tmp_path):
    unknown = b"Xtra" + struct.pack(">I", 4) + b"junk"
    body = _vlq(0) + _meta(0x05, "已收歌词") + b"\x81"  # 截断的 delta
    truncated = b"MTrk" + struct.pack(">I", len(body)) + body
    data = b"MThd" + struct.pack(">IHHH", 6, 0, 1, 96) + unknown + truncated
    doc = _write(tmp_path, "song.mid", data)
    assert _only_text(classify_import_urls([doc.as_uri()])) == "已收歌词\n"


def test_repeated_chorus_kept(tmp_path):
    doc = _write(
        tmp_path,
        "song.mid",
        _smf(0, [_lyric_track("副歌", "/", "主歌", "/", "副歌", "/")]),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == ("副歌\n主歌\n副歌\n")


def test_instrumental_and_fake_return_empty(tmp_path):
    instrumental = _write(
        tmp_path,
        "inst.mid",
        _smf(
            1,
            [
                _track(
                    [
                        (0, _meta(0x03, "钢琴")),
                        (0, b"\x90\x3c\x64"),
                        (96, b"\x80\x3c\x40"),
                        (0, _meta(0x2F, b"")),
                    ]
                )
            ],
        ),
    )
    headers_only = _write(
        tmp_path,
        "head.kar",
        _smf(
            0,
            [
                _track(
                    [
                        (0, _meta(0x01, "@KMIDI KARAOKE FILE")),
                        (0, _meta(0x01, "@T只有标题")),
                        (0, _meta(0x2F, b"")),
                    ]
                )
            ],
        ),
    )
    fake = _write(tmp_path, "fake.mid", b"not a midi file at all")
    for doc in (instrumental, headers_only, fake):
        assert classify_import_urls([doc.as_uri()]) == []


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write(folder, "b.kar", _smf(0, [_lyric_track("歌词")]))
    _write(folder, "c.mid", b"junk")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_bad_empty_missing_return_empty(tmp_path):
    empty = _write(tmp_path, "empty.mid", b"")
    assert classify_import_urls([empty.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.kar").as_uri()]) == []


def test_folder_plus_same_kar_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "song.kar", _smf(0, [_lyric_track("歌词")]))
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["song.txt"])]


def test_midi_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("inner.kar", _smf(0, [_lyric_track("歌词")]))
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_midi_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.kar", _smf(0, [_lyric_track("歌词")]))
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".mid/.midi/.kar" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.mid", b"junk")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "MIDI 文件里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个MIDI 文件" in decision.stderr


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


def test_text_dialog_kar_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.kar", _smf(0, [_lyric_track("歌词")]))
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.mid *.midi *.kar" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    # 字体对话框选 MIDI 不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_kar(tmp_path):
    doc = _write(tmp_path, "a.kar", _smf(0, [_lyric_track("歌词")]))
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
