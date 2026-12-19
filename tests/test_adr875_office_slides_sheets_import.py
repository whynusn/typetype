""".pptx/.xlsx/.odp/.ods 演示文稿与表格抽文本导入（ADR-875）。

盘点：办公家族只认 .docx/.odt，课件 .pptx 与词表
.xlsx 全路不认（探针顶层与文件夹分类均回 []），
只能先另存 txt。改：同一办公展开单点按播放序抽
幻灯片文字、按表序抽单元格，顶层拖放/粘贴/命令
行/转发、文本对话框、文件夹内成员都认；隐藏页/
隐藏表/演讲者备注不进正文，坏文档走既有空包承接。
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

_A = (
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/'
    'relationships"'
)
_S = (
    'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/'
    'relationships"'
)
_O = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
    'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
    'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
    'xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:'
    'presentation:1.0"'
)
_RELS = (
    '<?xml version="1.0"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
    '2006/relationships">{}</Relationships>'
)


def _slide(*paras):
    body = "".join(f"<a:p><a:r><a:t>{text}</a:t></a:r></a:p>" for text in paras)
    return (
        f'<?xml version="1.0"?><p:sld {_A}><p:cSld><p:spTree>'
        f"<p:sp><p:txBody>{body}</p:txBody></p:sp>"
        "</p:spTree></p:cSld></p:sld>"
    )


def _make_pptx(path):
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr(
            "ppt/presentation.xml",
            f'<?xml version="1.0"?><p:presentation {_A}><p:sldIdLst>'
            '<p:sldId id="256" r:id="rId2"/>'
            '<p:sldId id="257" r:id="rId3" show="0"/>'
            '<p:sldId id="258" r:id="rId4"/>'
            "</p:sldIdLst></p:presentation>",
        )
        bundle.writestr(
            "ppt/_rels/presentation.xml.rels",
            _RELS.format(
                '<Relationship Id="rId2" Target="slides/slide2.xml"/>'
                '<Relationship Id="rId3" Target="slides/slide3.xml"/>'
                '<Relationship Id="rId4" Target="slides/slide1.xml"/>'
            ),
        )
        bundle.writestr("ppt/slides/slide1.xml", _slide("第三页"))
        bundle.writestr("ppt/slides/slide2.xml", _slide("第一页标题", "正文一"))
        bundle.writestr("ppt/slides/slide3.xml", _slide("隐藏页"))
        bundle.writestr("ppt/notesSlides/notesSlide1.xml", _slide("备注不进"))
    return path


def _make_xlsx(path):
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr(
            "xl/workbook.xml",
            f'<?xml version="1.0"?><workbook {_S}><sheets>'
            '<sheet name="生词" sheetId="1" r:id="rId1"/>'
            '<sheet name="隐藏表" sheetId="2" state="hidden" r:id="rId2"/>'
            '<sheet name="练习" sheetId="3" r:id="rId3"/>'
            "</sheets></workbook>",
        )
        bundle.writestr(
            "xl/_rels/workbook.xml.rels",
            _RELS.format(
                '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/>'
                '<Relationship Id="rId3" Target="worksheets/sheet3.xml"/>'
            ),
        )
        bundle.writestr(
            "xl/sharedStrings.xml",
            f'<?xml version="1.0"?><sst {_S}>'
            "<si><t>苹果</t><rPh><t>pingguo</t></rPh></si>"
            "<si><r><t>香</t></r><r><t>蕉</t></r></si></sst>",
        )
        bundle.writestr(
            "xl/worksheets/sheet1.xml",
            f'<?xml version="1.0"?><worksheet {_S}><sheetData>'
            '<row r="1"><c r="A1" t="s"><v>0</v></c>'
            '<c r="C1"><v>3.0</v></c></row>'
            '<row r="2"><c r="A2" t="s"><v>1</v></c>'
            '<c r="B2" t="inlineStr"><is><t>内联</t></is></c>'
            '<c r="C2"><f>SUM(A1:A2)</f><v>42.5</v></c>'
            '<c r="D2" t="e"><v>#DIV/0!</v></c></row>'
            "</sheetData></worksheet>",
        )
        bundle.writestr(
            "xl/worksheets/sheet2.xml",
            f'<?xml version="1.0"?><worksheet {_S}><sheetData>'
            '<row><c t="inlineStr"><is><t>隐藏表内容</t></is></c></row>'
            "</sheetData></worksheet>",
        )
        bundle.writestr(
            "xl/worksheets/sheet3.xml",
            f'<?xml version="1.0"?><worksheet {_S}><sheetData>'
            '<row><c t="str"><f>CONCAT()</f><v>公式串</v></c>'
            '<c t="b"><v>1</v></c></row>'
            "</sheetData></worksheet>",
        )
    return path


def _make_odp(path):
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr(
            "content.xml",
            f'<?xml version="1.0"?><office:document-content {_O}>'
            "<office:body><office:presentation>"
            '<draw:page draw:name="page1"><draw:frame><draw:text-box>'
            "<text:p>标题页</text:p></draw:text-box></draw:frame>"
            "<presentation:notes><draw:frame><draw:text-box>"
            "<text:p>备注不进</text:p></draw:text-box></draw:frame>"
            "</presentation:notes></draw:page>"
            '<draw:page draw:name="page2"><draw:frame><draw:text-box>'
            "<text:p>第二页</text:p></draw:text-box></draw:frame>"
            "</draw:page></office:presentation></office:body>"
            "</office:document-content>",
        )
    return path


def _make_ods(path):
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr(
            "content.xml",
            f'<?xml version="1.0"?><office:document-content {_O}>'
            "<office:body><office:spreadsheet>"
            '<table:table table:name="甲表"><table:table-row>'
            "<table:table-cell><text:p>一</text:p></table:table-cell>"
            "<table:covered-table-cell/>"
            '<table:table-cell table:number-columns-repeated="2">'
            "<text:p>二</text:p></table:table-cell></table:table-row>"
            '<table:table-row table:number-rows-repeated="1048576">'
            "<table:table-cell/></table:table-row></table:table>"
            '<table:table table:name="乙表"><table:table-row>'
            "<table:table-cell><text:p>三</text:p></table:table-cell>"
            "</table:table-row></table:table>"
            "</office:spreadsheet></office:body>"
            "</office:document-content>",
        )
    return path


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def test_pptx_play_order_hidden_and_notes_skipped(tmp_path):
    doc = _make_pptx(tmp_path / "课件.pptx")
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["课件.txt"])]
    assert _read(groups[0][1][0]) == "第一页标题\n正文一\n第三页\n"


def test_pptx_without_rels_falls_back_to_natural_order(tmp_path):
    doc = tmp_path / "无关系.pptx"
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr("ppt/slides/slide10.xml", _slide("第十页"))
        bundle.writestr("ppt/slides/slide2.xml", _slide("第二页"))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "第二页\n第十页\n"


def test_xlsx_sheets_shared_sparse_and_hidden(tmp_path):
    doc = _make_xlsx(tmp_path / "词表.xlsx")
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["词表.txt"])]
    assert _read(groups[0][1][0]) == (
        "生词\n苹果\t\t3\n香蕉\t内联\t42.5\n练习\n公式串\tTRUE\n"
    )


def test_xlsx_single_sheet_has_no_name_line(tmp_path):
    doc = tmp_path / "单表.xlsx"
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr(
            "xl/worksheets/sheet1.xml",
            f'<?xml version="1.0"?><worksheet {_S}><sheetData>'
            '<row><c t="inlineStr"><is><t>只有一行</t></is></c></row>'
            "</sheetData></worksheet>",
        )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "只有一行\n"


def test_odp_pages_and_notes_skipped(tmp_path):
    doc = _make_odp(tmp_path / "讲义.odp")
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "标题页\n第二页\n"


def test_ods_tables_repeats_and_covered_cells(tmp_path):
    doc = _make_ods(tmp_path / "表.ods")
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "甲表\n一\t\t二\t二\n乙表\n三\n"


def test_slides_sheets_in_folder_at_their_position(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _make_pptx(folder / "b.pptx")
    _make_xlsx(folder / "c.xlsx")
    bad = folder / "d.pptx"
    bad.write_bytes(b"not a zip")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt", "c.txt"])]


def test_bad_empty_and_missing_slides_sheets_classify_empty(tmp_path):
    bad = tmp_path / "bad.xlsx"
    bad.write_bytes(b"not a zip")
    empty = tmp_path / "empty.pptx"
    with zipfile.ZipFile(empty, "w") as bundle:
        bundle.writestr("ppt/slides/slide1.xml", _slide())
    missing = tmp_path / "missing.ods"
    assert classify_import_urls([bad.as_uri()]) == []
    assert classify_import_urls([empty.as_uri()]) == []
    assert classify_import_urls([missing.as_uri()]) == []


def test_slides_sheets_inside_archive_not_recursive(tmp_path):
    inner = _make_pptx(tmp_path / "inner.pptx")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.pptx")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_slides_sheets_accepted_bad_and_cap(tmp_path):
    doc = _make_pptx(tmp_path / "a.pptx")
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".pptx" in usage_text("0.0.0")
    assert ".xlsx" in usage_text("0.0.0")

    bad = tmp_path / "bad.ods"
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


def test_text_dialog_slides_sheets_expand_and_filter_lists_them(tmp_path):
    doc = _make_xlsx(tmp_path / "a.xlsx")
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for pattern in ("*.pptx", "*.xlsx", "*.odp", "*.ods"):
        assert pattern in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选表格不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_slides_sheets(tmp_path):
    doc = _make_odp(tmp_path / "a.odp")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
