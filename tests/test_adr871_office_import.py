""".docx/.odt 办公文档抽正文导入，与拖放同口径（ADR-871）。

盘点：导入线把文件夹/压缩包/单文件压缩/电子书全认了，
唯独 .docx/.odt 全路不认——Word 文档是最常见的跟打
文本来源之一，只能先另存为 txt。改：分类单点把正文
XML（word/document.xml / content.xml）按段落/标题/
表格抽成单个纯文本 .txt 进同一缓存与文本预览队列，
顶层拖放/粘贴/命令行/转发、文本对话框、文件夹内
成员都认；修订删除/域代码/注音/批注/脚注不进正文，
坏文档走既有空包承接面。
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

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _make_docx(path, body_xml):
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr(
            "word/document.xml",
            f'<?xml version="1.0"?><w:document {_W}><w:body>'
            f"{body_xml}</w:body></w:document>",
        )
    return path


def _p(text):
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def _make_odt(path, body_xml):
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr(
            "content.xml",
            '<?xml version="1.0"?>'
            "<office:document-content "
            'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
            'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
            'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0">'
            f"<office:body><office:text>{body_xml}</office:text>"
            "</office:body></office:document-content>",
        )
    return path


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def test_docx_paragraphs_table_and_skips(tmp_path):
    doc = _make_docx(
        tmp_path / "课文.docx",
        _p("第一章")
        + "<w:p><w:r><w:t>正文</w:t></w:r>"
        + "<w:del><w:r><w:delText>删掉的</w:delText></w:r></w:del>"
        + "<w:r><w:instrText> PAGE </w:instrText></w:r>"
        + "<w:r><w:rPr><w:vanish/></w:rPr><w:t>隐藏的</w:t></w:r>"
        + "<w:r><w:tab/></w:r><w:r><w:t>后半</w:t></w:r>"
        + "<w:r><w:br/></w:r><w:r><w:t>换行后</w:t></w:r></w:p>"
        + "<w:tbl><w:tr>"
        + f"<w:tc>{_p('甲')}</w:tc><w:tc>{_p('乙')}{_p('丙')}</w:tc>"
        + "</w:tr></w:tbl>"
        + _p(""),
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["课文.txt"])]
    # 修订删除/域代码/隐藏文字不进正文；表格行制表符
    # 分格、多段单元格空格相连；空段落不占行。
    assert _read(groups[0][1][0]) == "第一章\n正文\t后半\n换行后\n甲\t乙 丙\n"


def test_odt_headings_spaces_table_and_skips(tmp_path):
    doc = _make_odt(
        tmp_path / "notes.odt",
        "<text:h>标题</text:h>"
        '<text:p>甲<text:s text:c="3"/>乙<text:tab/>丙'
        "<text:line-break/>丁</text:p>"
        "<text:p>汉字<text:ruby><text:ruby-base>拼音</text:ruby-base>"
        "<text:ruby-text>pinyin</text:ruby-text></text:ruby></text:p>"
        "<office:annotation><text:p>批注</text:p></office:annotation>"
        "<table:table><table:table-row>"
        "<table:table-cell><text:p>一</text:p></table:table-cell>"
        "<table:table-cell><text:p>二</text:p></table:table-cell>"
        "</table:table-row></table:table>",
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["notes.txt"])]
    # 注音注释与批注不进正文。
    assert _read(groups[0][1][0]) == "标题\n甲   乙\t丙\n丁\n汉字拼音\n一\t二\n"


def test_office_in_folder_at_its_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _make_docx(folder / "b.docx", _p("乙"))
    (folder / "bad.docx").write_bytes(b"not a zip")
    _make_odt(folder / "c.odt", "<text:p>丙</text:p>")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt", "c.txt"])]


def test_bad_empty_and_missing_office_classify_empty(tmp_path):
    bad = tmp_path / "bad.docx"
    bad.write_bytes(b"\xd0\xcf\x11\xe0 ole encrypted")
    empty = _make_docx(tmp_path / "empty.docx", _p(""))
    no_body = tmp_path / "no_body.odt"
    with zipfile.ZipFile(no_body, "w") as bundle:
        bundle.writestr("mimetype", "application/vnd.oasis.opendocument.text")
    doctype = tmp_path / "doctype.docx"
    with zipfile.ZipFile(doctype, "w") as bundle:
        bundle.writestr(
            "word/document.xml",
            f'<?xml version="1.0"?><!DOCTYPE w:document [<!ENTITY x "y">]>'
            f"<w:document {_W}><w:body>{_p('甲')}</w:body></w:document>",
        )
    for doc in (bad, empty, no_body, doctype):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.docx").as_uri()]) == []


def test_folder_plus_same_office_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _make_docx(folder / "b.docx", _p("乙"))
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_office_inside_archive_not_recursive(tmp_path):
    inner = _make_docx(tmp_path / "inner.docx", _p("乙"))
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.docx")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_office_accepted_bad_and_cap(tmp_path):
    doc = _make_docx(tmp_path / "a.docx", _p("正文"))
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".docx" in usage_text("0.0.0")

    bad = tmp_path / "bad.odt"
    bad.write_bytes(b"not a zip")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "办公文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个办公文档" in decision.stderr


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


def test_text_dialog_office_expands_and_filter_lists_it(tmp_path):
    doc = _make_docx(tmp_path / "a.docx", _p("正文"))
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.docx" in _FakeFileDialog.filters[0]
    assert "*.odt" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选办公文档不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_office(tmp_path):
    doc = _make_odt(tmp_path / "a.odt", "<text:p>正文</text:p>")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
