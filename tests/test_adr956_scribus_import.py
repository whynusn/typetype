"""Scribus 文档导入（ADR-956）。

盘点：.sla/.scd 是 Scribus 桌面排
版的 XML 文档，全路不认——文本框
正文只能在 Scribus 里逐框复制。
改：XML 解析抽取（DOCUMENT 题名
先行，PAGEOBJECT 文本框按文档序、
框间空一行，1.5 起 StoryText/
ITEXT 与 para/breakline、1.4 及
以前直属 ITEXT 与 CH 段落控制符
同口径，嵌套框照收；母版页对象/
样式/颜色/字体定义不进），抽单
个纯文本 .txt 进同一缓存与文本预
览队列，顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都
认；只有题名/只有母版件不认，压
缩包内成员不递归。测试数据手写
Scribus 文档（与真实文件同形）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_BASIC = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<SCRIBUSUTF8NEW Version="1.6.0">'
    '<DOCUMENT TITLE="排版标题" AUTHOR="作者">'
    '<COLOR NAME="Black" CMYK="#000000"/>'
    '<STYLE NAME="正文样式"/>'
    '<MASTERPAGE NAM="Normal"/>'
    "<MASTEROBJECT><StoryText>"
    '<ITEXT CH="母版页眉"/>'
    "</StoryText></MASTEROBJECT>"
    '<PAGE PAGEXPOS="0"/>'
    '<PAGEOBJECT PTYPE="4" ANNAME="Headline"><StoryText>'
    '<DefaultStyle PARENT="Default Paragraph Style"/>'
    '<ITEXT CH="第一框标题"/>'
    '<para PARENT="TITLE"/>'
    '<ITEXT CH="第一段  正文"/>'
    "<breakline/>"
    '<ITEXT CH="换行后"/>'
    "<tab/>"
    '<ITEXT CH="制表后"/>'
    "</StoryText></PAGEOBJECT>"
    '<PAGEOBJECT PTYPE="4"><StoryText>'
    '<ITEXT CH="第二框正文"/>'
    "</StoryText></PAGEOBJECT>"
    "</DOCUMENT></SCRIBUSUTF8NEW>"
)
_BASIC_LINES = [
    "排版标题",
    "第一框标题",
    "第一段 正文",
    "换行后\t制表后",
    "",
    "第二框正文",
]


def _write(path, text=_BASIC):
    path.write_text(text, encoding="utf-8")
    return path


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return (
        Path(file_url_to_path(groups[0][1][0])).read_text(encoding="utf-8").splitlines()
    )


def test_title_and_frames(tmp_path):
    path = _write(tmp_path / "a.sla")
    assert _lines(path) == _BASIC_LINES


def test_legacy_direct_itext_and_control_separator(tmp_path):
    text = (
        '<SCRIBUSUTF8 Version="1.2.0"><DOCUMENT>'
        '<PAGEOBJECT PTYPE="4">'
        '<ITEXT CH="旧版第一段&#x5;旧版第二段"/>'
        '<ITEXT CH="续行&#x2029;末段"/>'
        "</PAGEOBJECT></DOCUMENT></SCRIBUSUTF8>"
    )
    path = _write(tmp_path / "old.scd", text)
    assert _lines(path) == ["旧版第一段", "旧版第二段续行", "末段"]


def test_nested_group_and_table_frames(tmp_path):
    text = (
        '<SCRIBUSUTF8NEW Version="1.6.0"><DOCUMENT>'
        '<PAGEOBJECT PTYPE="6">'
        '<PAGEOBJECT PTYPE="4"><StoryText>'
        '<ITEXT CH="组内框"/>'
        "</StoryText></PAGEOBJECT>"
        '<PAGEOBJECT PTYPE="4"><StoryText>'
        '<ITEXT CH="表格单元格"/>'
        "</StoryText></PAGEOBJECT>"
        "</PAGEOBJECT></DOCUMENT></SCRIBUSUTF8NEW>"
    )
    path = _write(tmp_path / "group.sla", text)
    assert _lines(path) == ["组内框", "", "表格单元格"]


def test_title_same_as_first_line_not_duplicated(tmp_path):
    text = (
        '<SCRIBUSUTF8NEW Version="1.6.0">'
        '<DOCUMENT TITLE="同名标题">'
        "<PAGEOBJECT><StoryText>"
        '<ITEXT CH="同名标题"/>'
        "</StoryText></PAGEOBJECT></DOCUMENT></SCRIBUSUTF8NEW>"
    )
    path = _write(tmp_path / "same.sla", text)
    assert _lines(path) == ["同名标题"]


def test_uppercase_suffix(tmp_path):
    path = _write(tmp_path / "A.SLA")
    assert _lines(path) == _BASIC_LINES


def test_garbage_wrong_root_and_entity_rejected(tmp_path):
    bad = _write(tmp_path / "bad.sla", "不是排版文档")
    assert classify_import_urls([bad.as_uri()]) == []
    wrong = _write(
        tmp_path / "wrong.sla",
        "<DOCUMENT><PAGEOBJECT><StoryText>"
        '<ITEXT CH="正文"/>'
        "</StoryText></PAGEOBJECT></DOCUMENT>",
    )
    assert classify_import_urls([wrong.as_uri()]) == []
    entity = _write(
        tmp_path / "entity.sla",
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "正文">]>'
        '<SCRIBUSUTF8NEW Version="1.6.0"><DOCUMENT>'
        "<PAGEOBJECT><StoryText>"
        '<ITEXT CH="&e;"/>'
        "</StoryText></PAGEOBJECT></DOCUMENT></SCRIBUSUTF8NEW>",
    )
    assert classify_import_urls([entity.as_uri()]) == []


def test_title_only_and_master_only_rejected(tmp_path):
    title_only = _write(
        tmp_path / "title.sla",
        '<SCRIBUSUTF8NEW Version="1.6.0"><DOCUMENT TITLE="只有题名"/></SCRIBUSUTF8NEW>',
    )
    assert classify_import_urls([title_only.as_uri()]) == []
    master_only = _write(
        tmp_path / "master.sla",
        '<SCRIBUSUTF8NEW Version="1.6.0"><DOCUMENT>'
        "<MASTEROBJECT><StoryText>"
        '<ITEXT CH="母版文字"/>'
        "</StoryText></MASTEROBJECT></DOCUMENT></SCRIBUSUTF8NEW>",
    )
    assert classify_import_urls([master_only.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    sla_path = _write(folder / "2.sla")
    _write(folder / "3.sla", "不是排版文档")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), sla_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_scribus_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.sla", _BASIC)
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    body = "&#x5;".join(f"段{i}" for i in range(120_000))
    text = (
        '<SCRIBUSUTF8NEW Version="1.6.0"><DOCUMENT>'
        f'<PAGEOBJECT><StoryText><ITEXT CH="{body}"/></StoryText></PAGEOBJECT>'
        "</DOCUMENT></SCRIBUSUTF8NEW>"
    )
    path = _write(tmp_path / "big.sla", text)
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "段0"
    assert lines[-1] == "段99999"


def test_cli_scribus_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "a.sla")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Scribus 文档 .sla/.scd" in usage_text("0.0.0")

    bad = _write(tmp_path / "bad.sla", "不是排版文档")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Scribus 文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Scribus 文档" in decision.stderr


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


def test_text_dialog_scribus_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "a.sla")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.tcx *.hwpx *.sla *.scd" in (_FakeFileDialog.filters[0])
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_scribus(tmp_path):
    path = _write(tmp_path / "a.sla")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
