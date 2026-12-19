""".srt/.vtt/.ass/.ssa 字幕抽台词导入（ADR-874）。

盘点：导入线把文件夹/压缩包/单文件压缩/电子书/
办公文档/网页/RTF/PDF 全认，唯独影视/课程字幕
全路不认；改扩展名当 txt 又会把序号、时间轴、样
式标签一起打进去。改：分类单点只抽台词为单个纯
文本 .txt 进同一缓存与文本预览队列，顶层拖放/粘
贴/命令行/转发、文本对话框、文件夹内成员都认；
无台词/损坏走既有空包承接面，压缩包内字幕不递归。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import unquote

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls

_SRT = (
    "1\n00:00:01,000 --> 00:00:03,000\n你好，世界。\n\n"
    "2\n00:00:04,000 --> 00:00:06,500\n<i>第二句</i> &amp; 尾巴\n"
    "{\\an8}第三行\n\n"
    "3\n00:00:07,000 --> 00:00:08,000\n你好，世界。\n"
)

_VTT = (
    "WEBVTT - 课程\n\n"
    "NOTE 这是注释\n不进正文\n\n"
    "STYLE\n::cue { color: lime }\n\n"
    "cue-1\n00:00:01.000 --> 00:00:03.000 align:start\n"
    "<v 老师>同学们好</v>\n\n"
    "00:00:04.000 --> 00:00:06.000\n"
    "看<00:00:05.000>这里 &lt;重点&gt;\n"
)

_ASS = (
    "[Script Info]\nTitle: 演示\n\n"
    "[V4+ Styles]\nFormat: Name, Fontname\nStyle: Default,Arial\n\n"
    "[Events]\n"
    "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    "Comment: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,注释不进正文\n"
    "Dialogue: 0,0:00:01.00,0:00:03.00,Default,,0,0,0,,"
    "{\\pos(10,10)\\fad(200,200)}第一句，含逗号\\N第二行\\h硬空格\n"
    "Dialogue: 0,0:00:04.00,0:00:05.00,Default,,0,0,0,,第二句\n"
)


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def test_srt_dialogue_extracted_single_txt(tmp_path):
    doc = tmp_path / "movie.srt"
    doc.write_text(_SRT, encoding="utf-8")
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["movie.txt"])]
    # 非相邻重复台词照留；标签/覆写块/实体不进正文。
    assert (
        _read(groups[0][1][0]) == "你好，世界。\n第二句 & 尾巴\n第三行\n你好，世界。\n"
    )


def test_vtt_skips_header_note_style_and_tags(tmp_path):
    doc = tmp_path / "lesson.vtt"
    doc.write_text(_VTT, encoding="utf-8")
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["lesson.txt"])]
    assert _read(groups[0][1][0]) == "同学们好\n看这里 <重点>\n"


def test_ass_dialogue_only_with_format_text_column(tmp_path):
    doc = tmp_path / "anime.ass"
    doc.write_text(_ASS, encoding="utf-8")
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["anime.txt"])]
    assert _read(groups[0][1][0]) == "第一句，含逗号\n第二行 硬空格\n第二句\n"

    # SSA 列序不同（Text 不在末列）按 Format 判定。
    ssa = tmp_path / "old.ssa"
    ssa.write_text(
        "[Events]\nFormat: Start, End, Text, Style\n"
        "Dialogue: 0:00:01.00,0:00:02.00,台词在此,Default\n",
        encoding="utf-8",
    )
    groups = classify_import_urls([ssa.as_uri()])
    assert _read(groups[0][1][0]) == "台词在此\n"


def test_consecutive_duplicate_cues_collapse(tmp_path):
    doc = tmp_path / "rolling.srt"
    doc.write_text(
        "1\n00:00:01,000 --> 00:00:02,000\n同一句\n\n"
        "2\n00:00:02,000 --> 00:00:03,000\n同一句\n\n"
        "3\n00:00:03,000 --> 00:00:04,000\n下一句\n",
        encoding="utf-8",
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "同一句\n下一句\n"


def test_gbk_and_utf16_subtitles_decode(tmp_path):
    gbk = tmp_path / "gbk.srt"
    gbk.write_bytes("1\n00:00:01,000 --> 00:00:02,000\n中文台词\n".encode("gbk"))
    groups = classify_import_urls([gbk.as_uri()])
    assert _read(groups[0][1][0]) == "中文台词\n"

    utf16 = tmp_path / "utf16.ass"
    utf16.write_bytes(_ASS.encode("utf-16"))
    groups = classify_import_urls([utf16.as_uri()])
    assert _read(groups[0][1][0]).startswith("第一句，含逗号\n")


def test_subtitle_in_folder_at_its_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    (folder / "b.srt").write_text(_SRT, encoding="utf-8")
    (folder / "bad.vtt").write_text("没有时间轴\n只有文字\n", encoding="utf-8")
    (folder / "c.txt").write_text("丙", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt", "c.txt"])]


def test_bad_blank_and_missing_subtitle_classify_empty(tmp_path):
    bad = tmp_path / "bad.srt"
    bad.write_text("纯文字没有时间轴\n", encoding="utf-8")
    blank = tmp_path / "blank.ass"
    blank.write_text("[Events]\nFormat: Text\n", encoding="utf-8")
    for doc in (bad, blank):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.srt").as_uri()]) == []


def test_folder_plus_same_subtitle_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = folder / "b.vtt"
    doc.write_text(_VTT, encoding="utf-8")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_subtitle_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("inner.srt", _SRT)
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_subtitle_accepted_bad_and_cap(tmp_path):
    doc = tmp_path / "a.srt"
    doc.write_text(_SRT, encoding="utf-8")
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".srt" in usage_text("0.0.0")

    bad = tmp_path / "bad.srt"
    bad.write_text("没有时间轴\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "字幕文件里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个字幕文件" in decision.stderr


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


def test_text_dialog_subtitle_expands_and_filter_lists_it(tmp_path):
    doc = tmp_path / "a.ass"
    doc.write_text(_ASS, encoding="utf-8")
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.srt" in _FakeFileDialog.filters[0]
    assert "*.ass" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选字幕不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_subtitle(tmp_path):
    doc = tmp_path / "a.vtt"
    doc.write_text(_VTT, encoding="utf-8")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
