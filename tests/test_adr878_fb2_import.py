""".fb2 FictionBook 电子书抽书名与正文导入（ADR-878）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件全
认，唯独 .fb2 XML 电子书全路不认；改扩展名当
txt 会把 XML 标签与 base64 图片一起打。改：
分类单点只抽书名+body 正文为单个纯文本 .txt
进同一缓存与文本预览队列，顶层拖放/粘贴/命
令行/转发、文本对话框、文件夹内成员都认；
无正文走既有空包承接面，压缩包内成员不递归。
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

_NS = 'xmlns="http://www.gribuser.ru/xml/fictionbook/2.0"'


def _fb2(body: str, title: str = "测试之书") -> bytes:
    return (
        f'<?xml version="1.0" encoding="utf-8"?>'
        f"<FictionBook {_NS}>"
        f"<description><title-info>"
        f"<genre>prose</genre>"
        f"<author><first-name>某</first-name>"
        f"<last-name>作者</last-name></author>"
        f"<book-title>{title}</book-title>"
        f"<annotation><p>简介不进正文</p></annotation>"
        f"</title-info></description>"
        f"{body}"
        f'<binary id="cover.jpg" content-type="image/jpeg">'
        f"aGVsbG8td29ybGQ=</binary>"
        f"</FictionBook>"
    ).encode("utf-8")


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def test_fb2_title_and_body_metadata_skipped(tmp_path):
    doc = tmp_path / "book.fb2"
    doc.write_bytes(
        _fb2(
            "<body><section>"
            "<title><p>第一章</p></title>"
            "<p>正文第一段。</p>"
            "<empty-line/>"
            "<p>正文<emphasis>第二</emphasis>段。</p>"
            "</section></body>"
        )
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["book.txt"])]
    # 书名进正文首行；作者/简介/binary 图片不进。
    assert _read(groups[0][1][0]) == ("测试之书\n第一章\n正文第一段。\n正文第二段。\n")


def test_fb2_nested_sections_poem_cite_epigraph(tmp_path):
    doc = tmp_path / "nested.fb2"
    doc.write_bytes(
        _fb2(
            "<body>"
            "<epigraph><p>题词一行</p>"
            "<text-author>题词作者</text-author></epigraph>"
            "<section><title><p>上卷</p></title>"
            "<section><title>第一节</title>"
            "<subtitle>小标题</subtitle>"
            "<poem><stanza><v>诗行一</v><v>诗行二</v></stanza></poem>"
            "<cite><p>引文一段</p></cite>"
            "<p>尾段。</p>"
            "</section></section></body>"
        )
    )
    groups = classify_import_urls([doc.as_uri()])
    # title 无 p 子项时整段作一行；诗行/引文/题词照进。
    assert _read(groups[0][1][0]) == (
        "测试之书\n题词一行\n题词作者\n上卷\n第一节\n"
        "小标题\n诗行一\n诗行二\n引文一段\n尾段。\n"
    )


def test_fb2_notes_body_and_note_links_skipped(tmp_path):
    doc = tmp_path / "notes.fb2"
    doc.write_bytes(
        _fb2(
            "<body><section><p>正文带脚注"
            '<a l:href="#n1" type="note" '
            'xmlns:l="http://www.w3.org/1999/xlink">[1]</a>'
            "继续。</p></section></body>"
            '<body name="notes"><section id="n1">'
            "<p>脚注内容不进</p></section></body>"
        )
    )
    groups = classify_import_urls([doc.as_uri()])
    # 脚注标记与脚注 body 都不进，正文不断。
    assert _read(groups[0][1][0]) == "测试之书\n正文带脚注继续。\n"


def test_fb2_table_cells_joined(tmp_path):
    doc = tmp_path / "table.fb2"
    doc.write_bytes(
        _fb2(
            "<body><section><table>"
            "<tr><th>词</th><th>释义</th></tr>"
            "<tr><td>苹果</td><td></td><td>水果</td></tr>"
            "</table></section></body>"
        )
    )
    groups = classify_import_urls([doc.as_uri()])
    # 表格按行抽单元格、制表符连、空位保列对齐。
    assert _read(groups[0][1][0]) == "测试之书\n词\t释义\n苹果\t\t水果\n"


def test_fb2_no_namespace_and_gbk_encoding(tmp_path):
    plain = tmp_path / "plain.fb2"
    plain.write_bytes(
        (
            '<?xml version="1.0"?>'
            "<FictionBook><body><section><p>无命名空间正文</p>"
            "</section></body></FictionBook>"
        ).encode("utf-8")
    )
    groups = classify_import_urls([plain.as_uri()])
    assert _read(groups[0][1][0]) == "无命名空间正文\n"

    gbk = tmp_path / "gbk.fb2"
    gbk.write_bytes(
        (
            '<?xml version="1.0" encoding="gbk"?>'
            f"<FictionBook {_NS}><body><section>"
            "<p>中文正文</p></section></body></FictionBook>"
        ).encode("gbk")
    )
    groups = classify_import_urls([gbk.as_uri()])
    # expat 不认识 gbk 声明时回落按声明解码。
    assert _read(groups[0][1][0]) == "中文正文\n"


def test_fb2_windows1251_encoding(tmp_path):
    doc = tmp_path / "ru.fb2"
    doc.write_bytes(
        (
            '<?xml version="1.0" encoding="windows-1251"?>'
            f"<FictionBook {_NS}><body><section>"
            "<p>Привет мир</p></section></body></FictionBook>"
        ).encode("cp1251")
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "Привет мир\n"


def test_fb2_bare_doctype_ok_entity_rejected(tmp_path):
    doc = tmp_path / "doctype.fb2"
    doc.write_bytes(
        (
            '<?xml version="1.0"?>'
            '<!DOCTYPE FictionBook SYSTEM "fictionbook.dtd">'
            f"<FictionBook {_NS}><body><section><p>正文</p>"
            "</section></body></FictionBook>"
        ).encode("utf-8")
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "正文\n"

    evil = tmp_path / "evil.fb2"
    evil.write_bytes(
        (
            '<?xml version="1.0"?>'
            '<!DOCTYPE FictionBook [<!ENTITY x "膨胀">]>'
            f"<FictionBook {_NS}><body><section><p>&x;</p>"
            "</section></body></FictionBook>"
        ).encode("utf-8")
    )
    # ENTITY 声明拒绝，防实体膨胀。
    assert classify_import_urls([evil.as_uri()]) == []


def test_fb2_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    (folder / "02-book.fb2").write_bytes(
        _fb2("<body><section><p>书正文</p></section></body>")
    )
    (folder / "03-bad.fb2").write_bytes(b"not xml at all")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    # 抽出文本占原文件在夹内排序中的位置，
    # 坏书静默跳过不拖垮同夹。
    assert _names(groups) == [("text", ["01-序.txt", "02-book.txt", "04-尾.txt"])]


def test_fb2_bad_empty_missing_return_empty(tmp_path):
    not_book = tmp_path / "notbook.fb2"
    not_book.write_bytes(b'<?xml version="1.0"?><html><body>hi</body></html>')
    no_body = tmp_path / "nobody.fb2"
    no_body.write_bytes(_fb2(""))
    empty_body = tmp_path / "empty.fb2"
    empty_body.write_bytes(_fb2("<body><section><empty-line/></section></body>"))
    for doc in (not_book, no_body, empty_body):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.fb2").as_uri()]) == []


def test_folder_plus_same_fb2_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = folder / "book.fb2"
    doc.write_bytes(_fb2("<body><section><p>正文</p></section></body>"))
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["book.txt"])]


def test_fb2_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr(
            "inner.fb2", _fb2("<body><section><p>正文</p></section></body>")
        )
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_fb2_accepted_bad_and_cap(tmp_path):
    doc = tmp_path / "a.fb2"
    doc.write_bytes(_fb2("<body><section><p>正文</p></section></body>"))
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".fb2" in usage_text("0.0.0")

    bad = tmp_path / "bad.fb2"
    bad.write_bytes(b"not xml")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "FictionBook 电子书里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个FictionBook 电子书" in decision.stderr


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


def test_text_dialog_fb2_expands_and_filter_lists_it(tmp_path):
    doc = tmp_path / "a.fb2"
    doc.write_bytes(_fb2("<body><section><p>正文</p></section></body>"))
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.fb2" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选电子书不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_fb2(tmp_path):
    doc = tmp_path / "a.fb2"
    doc.write_bytes(_fb2("<body><section><p>正文</p></section></body>"))
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
