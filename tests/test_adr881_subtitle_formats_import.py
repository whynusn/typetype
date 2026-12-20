""".ttml/.dfxp/.sbv/.smi/.sami 字幕抽台词导入（ADR-881）。

盘点：字幕家族此前只认 .srt/.vtt/.ass/.ssa，
TTML/DFXP（流媒体/广播）、SBV（YouTube 导出）、
SAMI（韩剧/老播放器）合法文件顶层与文件夹分类
均回 []，只能先转 srt。改：分类单点同抽台词为
单个纯文本 .txt 进同一字幕缓存与文本预览队列，
顶层拖放/粘贴/命令行/转发、文本对话框、文件夹
内成员都认；无台词/损坏走既有空包承接面，压缩
包内字幕不递归。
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

_TTML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<tt xmlns="http://www.w3.org/ns/ttml" '
    'xmlns:tts="http://www.w3.org/ns/ttml#styling" '
    'xmlns:ttm="http://www.w3.org/ns/ttml#metadata">\n'
    "<head><metadata><ttm:title>演示标题</ttm:title></metadata>"
    '<styling><style xml:id="s1" tts:color="yellow"/></styling>'
    '<layout><region xml:id="bottom"/></layout></head>\n'
    '<body><div region="bottom">\n'
    '<p begin="00:00:01.000" end="00:00:03.000">'
    "<span>你好，</span><span>世界。</span><br/>第二行 &amp; 尾巴</p>\n"
    '<p begin="00:00:04.000" end="00:00:05.000" tts:display="none">隐藏轨</p>\n'
    '<p begin="00:00:06.000" end="00:00:08.000">\n'
    "  <span>Hello</span>\n  <span>world</span>\n</p>\n"
    "</div></body></tt>\n"
)

_SBV = (
    "0:00:01.000,0:00:03.000\n你好，世界。\n第二行<br>第三行\n\n"
    "0:00:04.000,0:00:06.500\n<i>下一句</i> &amp; 尾巴\n"
    "0:00:07.000,0:00:08.000\n无空行分隔也切分\n"
)

_SAMI = (
    "<SAMI>\n<HEAD>\n<TITLE>演示标题</TITLE>\n"
    '<STYLE TYPE="text/css"><!-- P { font-family: Arial; } '
    ".ENCC { Name: English; } --></STYLE>\n</HEAD>\n<BODY>\n"
    "<SYNC Start=1000><P Class=ENCC>你好，世界。<br>第二行\n"
    "<SYNC Start=3000><P Class=ENCC>&nbsp;\n"
    "<SYNC Start=4000><P Class=ENCC><font color=yellow>下一句</font>"
    "<P Class=KRCC>다음 문장\n"
    "</BODY>\n</SAMI>\n"
)


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def test_ttml_dialogue_only_head_and_hidden_skipped(tmp_path):
    doc = tmp_path / "movie.ttml"
    doc.write_text(_TTML, encoding="utf-8")
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["movie.txt"])]
    assert _read(groups[0][1][0]) == "你好，世界。\n第二行 & 尾巴\nHello world\n"


def test_dfxp_same_parser_and_gbk_encoding(tmp_path):
    doc = tmp_path / "lesson.dfxp"
    doc.write_bytes(
        (
            '<?xml version="1.0" encoding="GBK"?>'
            '<tt xmlns="http://www.w3.org/2006/04/ttaf1">'
            "<body><div>"
            '<p begin="1s" end="3s">中文台词</p>'
            "</div></body></tt>"
        ).encode("gbk")
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "中文台词\n"


def test_ttml_non_tt_root_and_entity_rejected(tmp_path):
    fake = tmp_path / "fake.ttml"
    fake.write_text("<html><body><p>不是字幕</p></body></html>", encoding="utf-8")
    assert classify_import_urls([fake.as_uri()]) == []

    entity = tmp_path / "entity.ttml"
    entity.write_text(
        '<?xml version="1.0"?><!DOCTYPE tt [<!ENTITY x "膨胀">]>'
        "<tt><body><div><p>&x;</p></div></body></tt>",
        encoding="utf-8",
    )
    assert classify_import_urls([entity.as_uri()]) == []


def test_sbv_dialogue_only(tmp_path):
    doc = tmp_path / "youtube.sbv"
    doc.write_text(_SBV, encoding="utf-8")
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["youtube.txt"])]
    assert (
        _read(groups[0][1][0])
        == "你好，世界。\n第二行\n第三行\n下一句 & 尾巴\n无空行分隔也切分\n"
    )


def test_sami_dialogue_only_clear_cue_and_head_skipped(tmp_path):
    doc = tmp_path / "drama.smi"
    doc.write_text(_SAMI, encoding="utf-8")
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["drama.txt"])]
    assert _read(groups[0][1][0]) == "你好，世界。\n第二行\n下一句\n다음 문장\n"

    sami = tmp_path / "drama.sami"
    sami.write_text(_SAMI, encoding="utf-8")
    groups = classify_import_urls([sami.as_uri()])
    assert _read(groups[0][1][0]).startswith("你好，世界。\n")


def test_sami_without_sync_not_impersonated(tmp_path):
    doc = tmp_path / "page.smi"
    doc.write_text("<html><body><p>网页正文</p></body></html>", encoding="utf-8")
    assert classify_import_urls([doc.as_uri()]) == []


def test_consecutive_duplicate_cues_collapse(tmp_path):
    doc = tmp_path / "rolling.sbv"
    doc.write_text(
        "0:00:01.000,0:00:02.000\n同一句\n\n"
        "0:00:02.000,0:00:03.000\n同一句\n\n"
        "0:00:03.000,0:00:04.000\n下一句\n",
        encoding="utf-8",
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "同一句\n下一句\n"


def test_new_formats_in_folder_at_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    (folder / "b.ttml").write_text(_TTML, encoding="utf-8")
    (folder / "bad.sbv").write_text("没有时间轴\n只有文字\n", encoding="utf-8")
    (folder / "c.smi").write_text(_SAMI, encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt", "c.txt"])]


def test_bad_blank_and_missing_classify_empty(tmp_path):
    bad = tmp_path / "bad.ttml"
    bad.write_text("不是 XML", encoding="utf-8")
    blank = tmp_path / "blank.sbv"
    blank.write_text("0:00:01.000,0:00:02.000\n\n", encoding="utf-8")
    for doc in (bad, blank):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.smi").as_uri()]) == []


def test_folder_plus_same_file_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = folder / "b.sbv"
    doc.write_text(_SBV, encoding="utf-8")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("inner.ttml", _TTML)
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_accepted_bad_and_cap(tmp_path):
    doc = tmp_path / "a.ttml"
    doc.write_text(_TTML, encoding="utf-8")
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".ttml" in usage_text("0.0.0")
    assert ".sami" in usage_text("0.0.0")

    bad = tmp_path / "bad.sbv"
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


def test_text_dialog_expands_and_filter_lists_new_formats(tmp_path):
    doc = tmp_path / "a.smi"
    doc.write_text(_SAMI, encoding="utf-8")
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for pattern in ("*.ttml", "*.dfxp", "*.sbv", "*.smi", "*.sami"):
        assert pattern in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_new_formats(tmp_path):
    doc = tmp_path / "a.sbv"
    doc.write_text(_SBV, encoding="utf-8")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
