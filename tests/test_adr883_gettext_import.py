""".po/.pot gettext 翻译文件抽原文与译文导入（ADR-883）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook/网页存档/笔记本/大纲全认，唯独
gettext 翻译文件全路不认；改扩展名当 txt 会把
注释、文件引用与转义一起打。改：分类单点只抽
原文与译文句子为单个纯文本 .txt 进同一缓存与
文本预览队列，顶层拖放/粘贴/命令行/转发、文
本对话框、文件夹内成员都认；无句子走既有空包
承接面，压缩包内成员不递归。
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

_HEADER = (
    'msgid ""\n'
    'msgstr "Project-Id-Version: demo 1.0\\n"\n'
    '"Content-Type: text/plain; charset=UTF-8\\n"\n'
    "\n"
)


def _write(tmp_path, name, text):
    doc = tmp_path / name
    doc.write_text(text, encoding="utf-8")
    return doc


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def _only_text(groups):
    assert len(groups) == 1
    kind, urls = groups[0]
    assert kind == "text"
    assert len(urls) == 1
    return _read(urls[0])


def test_po_source_and_translation_adjacent_header_skipped(tmp_path):
    doc = _write(
        tmp_path,
        "app.po",
        _HEADER
        + '#: src/main.py:10\nmsgid "Hello world"\nmsgstr "你好世界"\n\n'
        + 'msgid "Goodbye"\nmsgstr "再见"\n',
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "Hello world\n你好世界\nGoodbye\n再见\n"
    )


def test_po_multiline_concat_and_escapes(tmp_path):
    doc = _write(
        tmp_path,
        "app.po",
        _HEADER
        + 'msgid "First line\\n"\n"second \\"quoted\\" line"\n'
        + 'msgstr "第一行\\n第二行"\n',
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        'First line\nsecond "quoted" line\n第一行\n第二行\n'
    )


def test_po_plural_forms_all_kept(tmp_path):
    doc = _write(
        tmp_path,
        "app.po",
        _HEADER
        + 'msgid "One file"\nmsgid_plural "%d files"\n'
        + 'msgstr[0] "一个文件"\nmsgstr[1] "%d 个文件"\n',
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "One file\n%d files\n一个文件\n%d 个文件\n"
    )


def test_po_context_obsolete_previous_skipped_fuzzy_kept(tmp_path):
    doc = _write(
        tmp_path,
        "app.po",
        _HEADER
        + '#, fuzzy\n#| msgid "Old wording"\nmsgctxt "menu"\n'
        + 'msgid "File"\nmsgstr "文件"\n\n'
        + '#~ msgid "Removed"\n#~ msgstr "已删"\n',
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "File\n文件\n"


def test_pot_untranslated_source_only(tmp_path):
    doc = _write(
        tmp_path,
        "app.pot",
        _HEADER.replace("charset=UTF-8", "charset=CHARSET")
        + 'msgid "Not yet translated"\nmsgstr ""\n',
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == ("Not yet translated\n")


def test_po_repeated_sentence_deduped_first_wins(tmp_path):
    doc = _write(
        tmp_path,
        "app.po",
        _HEADER
        + 'msgctxt "button"\nmsgid "OK"\nmsgstr "确定"\n\n'
        + 'msgctxt "dialog"\nmsgid "OK"\nmsgstr "确定"\n\n'
        + 'msgid "Cancel"\nmsgstr "确定"\n',
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "OK\n确定\nCancel\n"


def test_po_charset_declaration_latin1(tmp_path):
    doc = tmp_path / "app.po"
    doc.write_bytes(
        b'msgid ""\nmsgstr "Content-Type: text/plain; charset=ISO-8859-1\\n"\n\n'
        b'msgid "Caf\xe9"\nmsgstr "Coffee"\n'
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "Café\nCoffee\n"


def test_po_gbk_bytes_without_declaration(tmp_path):
    doc = tmp_path / "app.po"
    doc.write_bytes('msgid "你好"\nmsgstr "Hello"\n'.encode("gbk"))
    assert _only_text(classify_import_urls([doc.as_uri()])) == "你好\nHello\n"


def test_not_po_returns_empty(tmp_path):
    plain = _write(tmp_path, "plain.po", "只是普通文本\n没有条目\n")
    header_only = _write(tmp_path, "head.po", _HEADER)
    for doc in (plain, header_only):
        assert classify_import_urls([doc.as_uri()]) == []


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write(folder, "b.po", 'msgid "乙"\nmsgstr ""\n')
    (folder / "c.po").write_text("不是翻译文件", encoding="utf-8")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_bad_empty_missing_return_empty(tmp_path):
    empty = _write(tmp_path, "empty.pot", "")
    assert classify_import_urls([empty.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.po").as_uri()]) == []


def test_folder_plus_same_po_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "app.po", 'msgid "正文"\nmsgstr ""\n')
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["app.txt"])]


def test_po_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("inner.po", 'msgid "正文"\nmsgstr ""\n')
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_po_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.po", 'msgid "正文"\nmsgstr ""\n')
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".po/.pot" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.po", "不是翻译文件")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "翻译文件里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个翻译文件" in decision.stderr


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


def test_text_dialog_po_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.po", 'msgid "正文"\nmsgstr ""\n')
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.po *.pot" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选翻译文件不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_po(tmp_path):
    doc = _write(tmp_path, "a.pot", 'msgid "正文"\nmsgstr ""\n')
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
