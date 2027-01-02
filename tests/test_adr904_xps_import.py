""".xps/.oxps XPS 版式文档抽正文导入（ADR-904）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页/RTF/PDF/字幕/歌词/表格/
邮件/FictionBook/网页存档/笔记本/大纲/gettext
翻译文件/文献库/日历名片/标记文本/剧本/MIDI/
OFD/MOBI/XLIFF·TMX/RSS·Atom·RDF 订阅源/
.enex 笔记导出全认，唯独 Windows 打印存档的
.xps/.oxps 全路不认；版式文档装的是现成逐页
文字，改扩展名当 zip 会把 XML 与字体部件一起
打。改：分类单点按 .fdseq→.fdoc→.fpage 页序
抽 Glyphs 文字为单个纯文本 .txt 进同一缓存与
文本预览队列，顶层拖放/粘贴/命令行/转发、文
本对话框、文件夹内成员都认；坏文件/无正文走
既有空包承接面，压缩包内成员不递归。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_NS = 'xmlns="http://schemas.microsoft.com/xps/2005/06"'


def _glyphs(text, x=10, y=20, size=16):
    return (
        f'<Glyphs OriginX="{x}" OriginY="{y}" '
        f'FontRenderingEmSize="{size}" UnicodeString="{text}"/>'
    )


def _page(*glyphs):
    return f"<FixedPage {_NS}>" + "".join(glyphs) + "</FixedPage>"


def _write_xps(tmp_path, name="a.xps", pages=None, core=None, fdseq=True):
    if pages is None:
        pages = [_page(_glyphs("第一行"), _glyphs("第二行", y=44))]
    doc = tmp_path / name
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr("[Content_Types].xml", "<Types/>")
        if core is not None:
            bundle.writestr("docProps/core.xml", core)
        if fdseq:
            bundle.writestr(
                "FixedDocumentSequence.fdseq",
                f"<FixedDocumentSequence {_NS}>"
                '<DocumentReference Source="Documents/1/FixedDocument.fdoc"/>'
                "</FixedDocumentSequence>",
            )
        refs = "".join(
            f'<PageContent Source="Pages/{index}.fpage"/>'
            for index in range(1, len(pages) + 1)
        )
        bundle.writestr(
            "Documents/1/FixedDocument.fdoc",
            f"<FixedDocument {_NS}>{refs}</FixedDocument>",
        )
        for index, page in enumerate(pages, 1):
            bundle.writestr(f"Documents/1/Pages/{index}.fpage", page)
    return doc


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _only_text(groups):
    assert len(groups) == 1
    kind, urls = groups[0]
    assert kind == "text"
    assert len(urls) == 1
    return Path(file_url_to_path(urls[0])).read_text(encoding="utf-8")


def test_title_author_pages_in_order(tmp_path):
    core = (
        '<cp:coreProperties xmlns:cp="urn:cp" xmlns:dc="urn:dc">'
        "<dc:title>课文标题</dc:title><dc:creator>作者甲</dc:creator>"
        "<cp:keywords>关键词不进</cp:keywords></cp:coreProperties>"
    )
    doc = _write_xps(
        tmp_path,
        core=core,
        pages=[_page(_glyphs("第一页")), _page(_glyphs("第二页"))],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "课文标题\n作者甲\n\n第一页\n\n第二页\n"
    )


def test_fragments_sorted_by_position_same_line_joined(tmp_path):
    page = _page(
        _glyphs("下行", y=60),
        _glyphs("world", x=60),
        _glyphs("hello", x=10),
        _glyphs("中文", x=200, y=60),
        _glyphs("片段", x=232, y=60),
    )
    doc = _write_xps(tmp_path, pages=[page])
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "hello world\n下行\t中文片段\n"
    )


def test_canvas_transform_and_opacity_zero_skipped(tmp_path):
    page = (
        f"<FixedPage {_NS}>"
        '<Canvas RenderTransform="1,0,0,1,0,100">'
        + _glyphs("平移后在下")
        + "</Canvas>"
        + _glyphs("顶部一行")
        + '<Canvas Opacity="0">'
        + _glyphs("隐藏文字", y=200)
        + "</Canvas></FixedPage>"
    )
    doc = _write_xps(tmp_path, pages=[page])
    assert _only_text(classify_import_urls([doc.as_uri()])) == "顶部一行\n平移后在下\n"


def test_paragraph_gap_blank_line_and_repeat_kept(tmp_path):
    page = _page(
        _glyphs("副歌", y=20),
        _glyphs("副歌", y=44),
        _glyphs("主歌", y=68),
        _glyphs("新段", y=160),
    )
    doc = _write_xps(tmp_path, pages=[page])
    assert (
        _only_text(classify_import_urls([doc.as_uri()])) == "副歌\n副歌\n主歌\n\n新段\n"
    )


def test_indices_only_glyphs_and_image_page_skipped(tmp_path):
    page = (
        f"<FixedPage {_NS}>"
        '<Glyphs OriginX="10" OriginY="20" Indices="1;2;3"/>'
        '<Path Data="M0,0 L10,10"/>' + _glyphs("只有这行", y=60) + "</FixedPage>"
    )
    doc = _write_xps(tmp_path, pages=[page, _page()])
    assert _only_text(classify_import_urls([doc.as_uri()])) == "只有这行\n"


def test_no_fdseq_falls_back_to_fdoc(tmp_path):
    doc = _write_xps(tmp_path, fdseq=False)
    assert _only_text(classify_import_urls([doc.as_uri()])) == "第一行\n第二行\n"


def test_fake_zip_and_junk_return_empty(tmp_path):
    fake = tmp_path / "fake.xps"
    with zipfile.ZipFile(fake, "w") as bundle:
        bundle.writestr("a.txt", "甲")
        bundle.writestr("Documents/1/Pages/1.fpage", _page(_glyphs("不冒充")))
    junk = tmp_path / "junk.oxps"
    junk.write_text("junk", encoding="utf-8")
    for doc in (fake, junk):
        assert classify_import_urls([doc.as_uri()]) == [], doc.name


def test_title_only_and_entity_rejected(tmp_path):
    core = (
        '<cp:coreProperties xmlns:cp="urn:cp" xmlns:dc="urn:dc">'
        "<dc:title>只有标题</dc:title></cp:coreProperties>"
    )
    title_only = _write_xps(tmp_path, "a.xps", pages=[_page()], core=core)
    entity_page = (
        '<?xml version="1.0"?><!DOCTYPE FixedPage [<!ENTITY x "膨胀">]>'
        + _page(_glyphs("&x;"))
    )
    entity = _write_xps(tmp_path, "b.xps", pages=[entity_page])
    for doc in (title_only, entity):
        assert classify_import_urls([doc.as_uri()]) == [], doc.name


def test_page_reference_escape_rejected(tmp_path):
    doc = tmp_path / "a.xps"
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr(
            "FixedDocumentSequence.fdseq",
            f"<FixedDocumentSequence {_NS}>"
            '<DocumentReference Source="../outside.fdoc"/>'
            "</FixedDocumentSequence>",
        )
        bundle.writestr("outside.fdoc", f"<FixedDocument {_NS}/>")
    assert classify_import_urls([doc.as_uri()]) == []


def test_uppercase_suffix_and_oxps(tmp_path):
    upper = _write_xps(tmp_path, "A.XPS")
    oxps = _write_xps(tmp_path, "b.oxps")
    assert _only_text(classify_import_urls([upper.as_uri()])) == "第一行\n第二行\n"
    assert _only_text(classify_import_urls([oxps.as_uri()])) == "第一行\n第二行\n"


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write_xps(folder, "b.xps")
    (folder / "c.xps").write_text("junk", encoding="utf-8")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_folder_plus_same_xps_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write_xps(folder, "doc.xps")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["doc.txt"])]


def test_xps_inside_archive_not_recursive(tmp_path):
    inner = _write_xps(tmp_path, "inner.xps")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.xps")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_xps_accepted_bad_and_cap(tmp_path):
    doc = _write_xps(tmp_path)
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".xps/.oxps" in usage_text("0.0.0")

    bad = tmp_path / "bad.xps"
    bad.write_text("junk", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "XPS 文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个XPS 文档" in decision.stderr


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


def test_text_dialog_xps_expands_and_filter_lists_it(tmp_path):
    doc = _write_xps(tmp_path)
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.xps" in _FakeFileDialog.filters[0]
    assert "*.oxps" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    # 字体对话框选 XPS 不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_xps(tmp_path):
    doc = _write_xps(tmp_path)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
