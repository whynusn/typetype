""".html/.htm/.xhtml 网页与 .rtf 抽正文导入（ADR-872）。

盘点：导入线把文件夹/压缩包/单文件压缩/电子书/
办公文档全认，唯独浏览器另存的网页与写字板/Word
另存的 .rtf 全路不认。改：分类单点把正文抽成单个
纯文本 .txt 进同一缓存与文本预览队列，顶层拖放/
粘贴/命令行/转发、文本对话框、文件夹内成员都认；
脚本/样式/隐藏元素与 RTF 目的地组/隐藏文字不进
正文，坏文件走既有空包承接面。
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


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def test_html_blocks_and_skips(tmp_path):
    page = tmp_path / "课文.html"
    page.write_text(
        "<html><head><title>标题不进正文</title>"
        "<style>.x{color:red}</style></head><body>"
        "<h1>第一章</h1>"
        "<p>正文&amp;后半<script>evil()</script>"
        "<span hidden>藏一</span>"
        '<span style="display:none">藏二<div>藏三</div></span>'
        '<span aria-hidden="true">藏四</span></p>'
        "<p>汉字<ruby>拼音<rt>pinyin</rt></ruby><br>换行后</p>"
        "<noscript>无脚本</noscript><template>模板</template>"
        "<svg><text>图形</text></svg>"
        "<select><option>选项</option></select>"
        "<pre>诗一行\n诗二行</pre>"
        "<table><tr><td>甲</td><td>乙</td></tr></table>"
        "</body></html>",
        encoding="utf-8",
    )
    groups = classify_import_urls([page.as_uri()])
    assert _names(groups) == [("text", ["课文.txt"])]
    assert _read(groups[0][1][0]) == (
        "第一章\n正文&后半\n汉字拼音\n换行后\n诗一行\n诗二行\n甲\n乙\n"
    )


def test_html_gbk_meta_charset_and_utf16_bom(tmp_path):
    gbk_page = tmp_path / "gbk.htm"
    gbk_page.write_bytes(
        '<html><head><meta charset="gb2312"></head>'
        "<body><p>中文课文</p></body></html>".encode("gbk")
    )
    groups = classify_import_urls([gbk_page.as_uri()])
    assert _read(groups[0][1][0]) == "中文课文\n"

    utf16_page = tmp_path / "utf16.xhtml"
    utf16_page.write_bytes(
        '<?xml version="1.0" encoding="UTF-16"?>'
        "<html><body><p>第二课</p></body></html>".encode("utf-16")
    )
    groups = classify_import_urls([utf16_page.as_uri()])
    assert _read(groups[0][1][0]) == "第二课\n"


def test_rtf_destinations_and_structure(tmp_path):
    doc = tmp_path / "notes.rtf"
    doc.write_bytes(
        rb"{\rtf1\ansi\deff0"
        rb"{\fonttbl{\f0 Arial;}}"
        rb"{\info{\title Secret}}"
        rb"{\pict\pngblip abcdef}"
        rb"{\*\bkmkstart bookmark}"
        rb"First\par Second\tab tail\line "
        rb"cell one\cell cell two\cell\row "
        rb"brace \{x\} backslash \\ dash\emdash end}"
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["notes.txt"])]
    assert _read(groups[0][1][0]) == (
        "First\nSecond\ttail\ncell one\tcell two\nbrace {x} backslash \\ dash—end\n"
    )


def test_rtf_codepage_unicode_and_hidden(tmp_path):
    doc = tmp_path / "cn.rtf"
    doc.write_bytes(
        rb"{\rtf1\ansi\ansicpg936\uc1 "
        rb"\'d5\'c2\u19968?\u-10179?\u-8704?\par"
        rb"{\v hidden}visible {\deleted gone}kept}"
    )
    groups = classify_import_urls([doc.as_uri()])
    # \'d5\'c2 按 GBK 解为「章」，\u 回落字 ? 跳过，
    # 代理对合并为表情；隐藏/修订删除文字不进正文。
    assert _read(groups[0][1][0]) == "章一\U0001f600\nvisible kept\n"


def test_rich_text_in_folder_at_its_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    (folder / "b.html").write_text("<p>乙</p>", encoding="utf-8")
    (folder / "bad.rtf").write_bytes(b"not rtf")
    (folder / "c.rtf").write_bytes(rb"{\rtf1\ansi Bing}")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt", "c.txt"])]


def test_bad_empty_and_missing_rich_text_classify_empty(tmp_path):
    script_only = tmp_path / "script.html"
    script_only.write_text(
        "<html><body><script>evil()</script></body></html>",
        encoding="utf-8",
    )
    not_rtf = tmp_path / "fake.rtf"
    not_rtf.write_bytes(b"plain text, not rtf")
    empty_rtf = tmp_path / "empty.rtf"
    empty_rtf.write_bytes(rb"{\rtf1\ansi\par}")
    for doc in (script_only, not_rtf, empty_rtf):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.html").as_uri()]) == []


def test_folder_plus_same_rich_text_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    page = folder / "b.html"
    page.write_text("<p>乙</p>", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri(), page.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_rich_text_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("inner.html", "<p>乙</p>")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_rich_text_accepted_bad_and_cap(tmp_path):
    page = tmp_path / "a.html"
    page.write_text("<p>正文</p>", encoding="utf-8")
    decision = evaluate_cli_args([str(page)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(page),)
    assert ".html" in usage_text("0.0.0")
    assert ".rtf" in usage_text("0.0.0")

    bad = tmp_path / "bad.rtf"
    bad.write_bytes(b"not rtf")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "富文本文件里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(page)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个富文本文件" in decision.stderr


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


def test_text_dialog_rich_text_expands_and_filter_lists_it(tmp_path):
    doc = tmp_path / "a.rtf"
    doc.write_bytes(rb"{\rtf1\ansi Body}")
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.html" in _FakeFileDialog.filters[0]
    assert "*.rtf" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选富文本不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_rich_text(tmp_path):
    page = tmp_path / "a.html"
    page.write_text("<p>正文</p>", encoding="utf-8")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(page)) == page.resolve().as_uri()
