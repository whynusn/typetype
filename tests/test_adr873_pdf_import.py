""".pdf 抽文字层导入（ADR-873）。

盘点：导入线把文件夹/压缩包/单文件压缩/电子书/
办公文档/网页/RTF 全认，唯独课文/教材最常见的
.pdf 全路不认。改：分类单点经已声明依赖
pyside6-addons 的 QtPdf 逐页抽文字层为单个纯
文本 .txt 进同一缓存与文本预览队列，顶层拖放/
粘贴/命令行/转发、文本对话框、文件夹内成员都
认；加密/扫描图片型（无文字层）/损坏走既有空
包承接面，压缩包内 .pdf 不递归。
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


def _build_pdf(pages, extra_objects=()):
    """最小合法 PDF：pages 是每页内容流 bytes。

    字体对象紧跟内容流之后（编号 3+2*页数），
    extra_objects 从字体开始依次编号。
    """
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    kids = b" ".join(b"%d 0 R" % (3 + i) for i in range(len(pages)))
    objects.append(b"<< /Type /Pages /Kids [" + kids + b"] /Count %d >>" % len(pages))
    content_base = 3 + len(pages)
    font_number = content_base + len(pages)
    for index in range(len(pages)):
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents %d 0 R /Resources << /Font << /F1 %d 0 R >> >> >>"
            % (content_base + index, font_number)
        )
    for content in pages:
        objects.append(
            b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content)
        )
    objects.extend(extra_objects)
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (
        len(objects) + 1,
        xref,
    )
    return out


_HELVETICA = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"


def _ascii_pdf(*page_texts):
    pages = [b"BT /F1 24 Tf 72 720 Td (" + text + b") Tj ET" for text in page_texts]
    return _build_pdf(pages, [_HELVETICA])


def _cjk_pdf():
    """Type0 + ToUnicode 的中文 PDF（真实中文教材形态）。"""
    cmap = (
        b"/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
        b"/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) "
        b"/Supplement 0 >> def\n/CMapName /Adobe-Identity-UCS def\n"
        b"/CMapType 2 def\n1 begincodespacerange\n<0000> <FFFF>\n"
        b"endcodespacerange\n3 beginbfchar\n<0001> <4E2D>\n"
        b"<0002> <6587>\n<0003> <8BFE>\nendbfchar\nendcmap\n"
        b"CMapName currentdict /CMap defineresource pop\nend\nend"
    )
    # 单页：字体 5、后代字体 6、ToUnicode 7、描述符 8。
    font = (
        b"<< /Type /Font /Subtype /Type0 /BaseFont /FakeCJK "
        b"/Encoding /Identity-H /DescendantFonts [6 0 R] "
        b"/ToUnicode 7 0 R >>"
    )
    descendant = (
        b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /FakeCJK "
        b"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) "
        b"/Supplement 0 >> /FontDescriptor 8 0 R /DW 1000 >>"
    )
    to_unicode = b"<< /Length %d >>\nstream\n%s\nendstream" % (len(cmap), cmap)
    descriptor = (
        b"<< /Type /FontDescriptor /FontName /FakeCJK /Flags 4 "
        b"/FontBBox [0 0 1000 1000] /Ascent 800 /Descent -200 "
        b"/CapHeight 700 /StemV 80 >>"
    )
    content = b"BT /F1 24 Tf 72 720 Td <000100020003> Tj 0 -30 Td <000300020001> Tj ET"
    return _build_pdf([content], [font, descendant, to_unicode, descriptor])


def test_pdf_text_extracted_single_txt(tmp_path):
    doc = tmp_path / "lesson.pdf"
    doc.write_bytes(_ascii_pdf(b"Hello PDF"))
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["lesson.txt"])]
    assert _read(groups[0][1][0]) == "Hello PDF\n"


def test_pdf_cjk_tounicode_and_multipage_order(tmp_path):
    cjk = tmp_path / "中文课.pdf"
    cjk.write_bytes(_cjk_pdf())
    groups = classify_import_urls([cjk.as_uri()])
    assert _names(groups) == [("text", ["中文课.txt"])]
    assert _read(groups[0][1][0]) == "中文课\n课文中\n"

    multi = tmp_path / "multi.pdf"
    multi.write_bytes(_ascii_pdf(b"Page One", b"", b"Page Three"))
    groups = classify_import_urls([multi.as_uri()])
    # 空白页（扫描页形态）不产空行，页序保持。
    assert _read(groups[0][1][0]) == "Page One\nPage Three\n"


def test_pdf_in_folder_at_its_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    (folder / "b.pdf").write_bytes(_ascii_pdf(b"Bing"))
    (folder / "bad.pdf").write_bytes(b"%PDF-1.4 garbage")
    (folder / "c.txt").write_text("丙", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt", "c.txt"])]


def test_bad_blank_and_missing_pdf_classify_empty(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf at all")
    blank = tmp_path / "scan.pdf"
    blank.write_bytes(_ascii_pdf(b""))
    for doc in (bad, blank):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.pdf").as_uri()]) == []


def test_folder_plus_same_pdf_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = folder / "b.pdf"
    doc.write_bytes(_ascii_pdf(b"Bing"))
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_pdf_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("inner.pdf", _ascii_pdf(b"Inner"))
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_pdf_accepted_bad_and_cap(tmp_path):
    doc = tmp_path / "a.pdf"
    doc.write_bytes(_ascii_pdf(b"Body"))
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".pdf" in usage_text("0.0.0")

    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "PDF 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个PDF 文件" in decision.stderr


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


def test_text_dialog_pdf_expands_and_filter_lists_it(tmp_path):
    doc = tmp_path / "a.pdf"
    doc.write_bytes(_ascii_pdf(b"Body"))
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.pdf" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选 PDF 不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_pdf(tmp_path):
    doc = tmp_path / "a.pdf"
    doc.write_bytes(_ascii_pdf(b"Body"))
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
