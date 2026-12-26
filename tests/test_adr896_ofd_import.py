""".ofd OFD 版式文档抽正文导入（ADR-896）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook/网页存档/笔记本/大纲/翻译文件/文
献库/日历名片/标记文本/剧本/MIDI 全认，唯独
OFD 全路不认；OFD 是国内政务/发票/教材的国标
版式文档，改扩展名当 zip 只能看到 XML 结构。
改：分类单点按 OFD.xml → Document.xml → 逐页
Content 的 TextObject 位置抽标题/作者+正文为
单个纯文本 .txt 进同一缓存与文本预览队列，顶
层拖放/粘贴/命令行/转发、文本对话框、文件夹
内成员都认；无正文走既有空包承接面，压缩包
内成员不递归。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock
from xml.sax.saxutils import escape

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

NS = 'xmlns:ofd="http://www.ofdspec.org/2016"'


def _text_object(x, y, w, h, text, extra=""):
    return (
        f'<ofd:TextObject ID="1" Boundary="{x} {y} {w} {h}" '
        f'Size="4" {extra}>'
        f'<ofd:TextCode X="0" Y="{h}">{escape(text)}</ofd:TextCode>'
        "</ofd:TextObject>"
    )


def _page(objects):
    if isinstance(objects, str):
        body = objects
    else:
        body = "".join(_text_object(*item) for item in objects)
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f"<ofd:Page {NS}><ofd:Content>"
        f'<ofd:Layer ID="1">{body}</ofd:Layer>'
        "</ofd:Content></ofd:Page>"
    )


def _write_ofd(
    tmp_path,
    name="doc.ofd",
    pages=(((10, 10, 100, 5, "正文第一行"),),),
    title="",
    author="",
    extra_members=None,
    doc_root="Doc_0/Document.xml",
    page_locs=None,
):
    doc = tmp_path / name
    locs = page_locs or [
        f"Pages/Page_{index}/Content.xml" for index in range(len(pages))
    ]
    page_refs = "".join(
        f'<ofd:Page ID="{index + 1}" BaseLoc="{loc}"/>'
        for index, loc in enumerate(locs)
    )
    info = ""
    if title:
        info += f"<ofd:Title>{escape(title)}</ofd:Title>"
    if author:
        info += f"<ofd:Author>{escape(author)}</ofd:Author>"
    info += "<ofd:Creator>不应进正文的生成器</ofd:Creator>"
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr(
            "OFD.xml",
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f"<ofd:OFD {NS}><ofd:DocBody>"
            f"<ofd:DocInfo>{info}</ofd:DocInfo>"
            f"<ofd:DocRoot>{escape(doc_root)}</ofd:DocRoot>"
            "</ofd:DocBody></ofd:OFD>",
        )
        bundle.writestr(
            "Doc_0/Document.xml",
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f"<ofd:Document {NS}>"
            "<ofd:CommonData>"
            '<ofd:TemplatePage ID="9" BaseLoc="Temps/Temp.xml"/>'
            "</ofd:CommonData>"
            f"<ofd:Pages>{page_refs}</ofd:Pages>"
            '<ofd:Outlines><ofd:OutlineElem Title="目录不进"/>'
            "</ofd:Outlines></ofd:Document>",
        )
        for index, page in enumerate(pages):
            loc = locs[index]
            member = loc.lstrip("/") if loc.startswith("/") else "Doc_0/" + loc
            bundle.writestr(member, page if isinstance(page, str) else _page(page))
        for member, payload in (extra_members or {}).items():
            bundle.writestr(member, payload)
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


def test_title_author_pages_and_paragraph_gap(tmp_path):
    doc = _write_ofd(
        tmp_path,
        title="语文课文",
        author="张三",
        pages=[
            [
                (10, 10, 100, 5, "第一行"),
                (10, 17, 100, 5, "第二行"),
                (10, 24, 100, 5, "第三行"),
                (10, 40, 100, 5, "新段落"),
            ],
            [(10, 10, 100, 5, "第二页")],
        ],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "语文课文\n张三\n\n第一行\n第二行\n第三行\n\n新段落\n\n第二页\n"
    )


def test_same_line_fragments_sorted_and_joined(tmp_path):
    doc = _write_ofd(
        tmp_path,
        pages=[
            [
                (24, 10, 12, 5, "world"),
                (10, 10, 12, 5, "hello"),
                (10, 20, 20, 5, "中文"),
                (32, 20, 20, 5, "片段"),
                (10, 30, 20, 5, "姓名"),
                (60, 30, 20, 5, "张三"),
            ]
        ],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "hello world\n中文片段\n姓名\t张三\n"
    )


def test_hidden_pageblock_and_cgtransform(tmp_path):
    body = (
        '<ofd:Layer ID="2" Visible="false">'
        + _text_object(10, 50, 100, 5, "隐藏层不进")
        + "</ofd:Layer>"
        + _text_object(10, 60, 100, 5, "隐藏对象不进", 'Visible="false"')
        + _text_object(10, 70, 100, 5, "透明对象不进", 'Alpha="0"')
        + '<ofd:PageBlock ID="3">'
        + _text_object(10, 10, 100, 5, "分组里的正文")
        + "</ofd:PageBlock>"
        + '<ofd:TextObject ID="4" Boundary="10 20 100 5" Size="4">'
        '<ofd:TextCode X="0" Y="5">正文'
        "<ofd:CGTransform><ofd:Glyphs>123 456</ofd:Glyphs>"
        "</ofd:CGTransform>继续</ofd:TextCode></ofd:TextObject>"
    )
    doc = _write_ofd(tmp_path, pages=[_page(body)])
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "分组里的正文\n正文继续\n"
    )


def test_title_only_plain_zip_and_fake_return_empty(tmp_path):
    title_only = _write_ofd(tmp_path, "title.ofd", pages=[[]], title="只有标题")
    plain = tmp_path / "plain.ofd"
    with zipfile.ZipFile(plain, "w") as bundle:
        bundle.writestr("a.txt", "甲")
    fake = tmp_path / "fake.ofd"
    fake.write_bytes(b"not a zip at all")
    for doc in (title_only, plain, fake):
        assert classify_import_urls([doc.as_uri()]) == []


def test_member_path_variants_and_escape_rejected(tmp_path):
    absolute = _write_ofd(
        tmp_path,
        "abs.ofd",
        page_locs=["/Doc_0/Pages/Page_0/Content.xml"],
    )
    assert _only_text(classify_import_urls([absolute.as_uri()])) == "正文第一行\n"

    escaped = _write_ofd(
        tmp_path,
        "esc.ofd",
        page_locs=["../../outside.xml"],
        extra_members={"outside.xml": _page([(10, 10, 100, 5, "越界不进")])},
    )
    assert classify_import_urls([escaped.as_uri()]) == []


def test_gbk_declared_page_xml(tmp_path):
    page = (
        '<?xml version="1.0" encoding="GBK"?>'
        f'<ofd:Page {NS}><ofd:Content><ofd:Layer ID="1">'
        + _text_object(10, 10, 100, 5, "中文正文")
        + "</ofd:Layer></ofd:Content></ofd:Page>"
    ).encode("gbk")
    doc = tmp_path / "gbk.ofd"
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr(
            "OFD.xml",
            f"<ofd:OFD {NS}><ofd:DocBody>"
            "<ofd:DocRoot>Doc_0/Document.xml</ofd:DocRoot>"
            "</ofd:DocBody></ofd:OFD>",
        )
        bundle.writestr(
            "Doc_0/Document.xml",
            f"<ofd:Document {NS}><ofd:Pages>"
            '<ofd:Page ID="1" BaseLoc="Pages/Page_0/Content.xml"/>'
            "</ofd:Pages></ofd:Document>",
        )
        bundle.writestr("Doc_0/Pages/Page_0/Content.xml", page)
    assert _only_text(classify_import_urls([doc.as_uri()])) == "中文正文\n"


def test_entity_declaration_rejected(tmp_path):
    page = (
        '<?xml version="1.0"?>'
        '<!DOCTYPE ofd:Page [<!ENTITY x "膨胀">]>'
        f'<ofd:Page {NS}><ofd:Content><ofd:Layer ID="1">'
        + _text_object(10, 10, 100, 5, "&x;")
        + "</ofd:Layer></ofd:Content></ofd:Page>"
    )
    doc = _write_ofd(tmp_path, pages=[page])
    assert classify_import_urls([doc.as_uri()]) == []


def test_broken_page_salvages_other_pages(tmp_path):
    doc = _write_ofd(
        tmp_path,
        pages=["<ofd:Page><broken", [(10, 10, 100, 5, "完好页")]],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "完好页\n"


def test_repeated_header_kept_title_deduped(tmp_path):
    doc = _write_ofd(
        tmp_path,
        title="页眉",
        pages=[
            [(10, 5, 100, 5, "页眉"), (10, 15, 100, 5, "第一页正文")],
            [(10, 5, 100, 5, "页眉"), (10, 15, 100, 5, "第二页正文")],
        ],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "页眉\n第一页正文\n\n页眉\n第二页正文\n"
    )


def test_multiple_doc_bodies(tmp_path):
    doc = tmp_path / "two.ofd"
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr(
            "OFD.xml",
            f"<ofd:OFD {NS}>"
            "<ofd:DocBody><ofd:DocInfo><ofd:Title>第一份</ofd:Title>"
            "</ofd:DocInfo><ofd:DocRoot>Doc_0/Document.xml</ofd:DocRoot>"
            "</ofd:DocBody>"
            "<ofd:DocBody><ofd:DocInfo><ofd:Title>第二份</ofd:Title>"
            "</ofd:DocInfo><ofd:DocRoot>Doc_1/Document.xml</ofd:DocRoot>"
            "</ofd:DocBody></ofd:OFD>",
        )
        for index, text in enumerate(("甲正文", "乙正文")):
            bundle.writestr(
                f"Doc_{index}/Document.xml",
                f"<ofd:Document {NS}><ofd:Pages>"
                '<ofd:Page ID="1" BaseLoc="Pages/Page_0/Content.xml"/>'
                "</ofd:Pages></ofd:Document>",
            )
            bundle.writestr(
                f"Doc_{index}/Pages/Page_0/Content.xml",
                _page([(10, 10, 100, 5, text)]),
            )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "第一份\n\n甲正文\n\n第二份\n\n乙正文\n"
    )


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write_ofd(folder, "b.ofd")
    (folder / "c.ofd").write_bytes(b"junk")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_bad_empty_missing_and_uppercase(tmp_path):
    empty = tmp_path / "empty.ofd"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.ofd").as_uri()]) == []
    upper = _write_ofd(tmp_path, "UPPER.OFD")
    assert _only_text(classify_import_urls([upper.as_uri()])) == "正文第一行\n"


def test_folder_plus_same_ofd_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write_ofd(folder, "doc.ofd")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["doc.txt"])]


def test_ofd_inside_archive_not_recursive(tmp_path):
    inner = _write_ofd(tmp_path, "inner.ofd")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.ofd")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_ofd_accepted_bad_and_cap(tmp_path):
    doc = _write_ofd(tmp_path, "a.ofd")
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".ofd" in usage_text("0.0.0")

    bad = tmp_path / "bad.ofd"
    bad.write_bytes(b"junk")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "OFD 文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个OFD 文档" in decision.stderr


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


def test_text_dialog_ofd_expands_and_filter_lists_it(tmp_path):
    doc = _write_ofd(tmp_path, "a.ofd")
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.ofd" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    # 字体对话框选 OFD 不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_ofd(tmp_path):
    doc = _write_ofd(tmp_path, "a.ofd")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
