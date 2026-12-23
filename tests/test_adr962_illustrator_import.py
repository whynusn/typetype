"""Illustrator 文档导入（ADR-962）。

盘点：绘图侧已认 Krita、GIMP、
Scribus、KiCad、FreeCAD 与
IDML，唯 Adobe Illustrator 原
生文档 .ai/.ait 全路不认（ADR-923
曾以专有二进制一并排除）——海报/
画册的画板文字只能在 Illustrator
里逐框复制。格式实为双形：现代形
是 PDF 兼容包（%PDF- 头、画板即
PDF 页、私有编辑数据在 PieceInfo
流），旧版（3–8）形是 PostScript
（%!PS 头、文本 Tx/TX 算子）。改：
按文件头分发到 PDF（ADR-873）/
PostScript（ADR-918）展开单点，
私有数据从不读，抽单个纯文本
.txt 进同一缓存与文本预览队列，
顶层拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；头形不
符、未勾 PDF 兼容、文字已转曲不
认，压缩包内成员不递归。测试数
据手写双形结构（与真实文件同形，
含私有流/私有段成员）。
"""

import struct
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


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
    out = b"%PDF-1.6\n"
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
# PieceInfo 私有编辑数据流形态：未被页面内容
# 引用的流，里面的 Tj 不得冒充画板文字。
_PRIVATE_BODY = b"BT (PrivateSecret) Tj ET"
_PRIVATE_STREAM = b"<< /Length %d >>\nstream\n%s\nendstream" % (
    len(_PRIVATE_BODY),
    _PRIVATE_BODY,
)


def _pdf_form(*page_texts, private=False):
    pages = [b"BT /F1 24 Tf 72 720 Td (" + text + b") Tj ET" for text in page_texts]
    extra = [_HELVETICA, _PRIVATE_STREAM] if private else [_HELVETICA]
    return _build_pdf(pages, extra)


_EPS_FORM = """%!PS-Adobe-3.0 EPSF-3.0
%%Creator: Adobe Illustrator(R) 8.0
%%Title: Poster
%%BoundingBox: 0 0 612 792
%%BeginProlog
%%EndProlog
BT /Helvetica 12 Tf 1 0 0 1 72 720 Tm (Hello Poster) Tx (\\r) TX ET
%%BeginPrivate
(PrivateSecret) Tx
%%EndPrivate
%%Trailer
%%EOF
%AI9_PrivateDataBegin
(PrivateCopy) Tx
%AI9_PrivateDataEnd
"""


def _write(path, data):
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8")
    return path


def test_pdf_form_artboards_private_stream_excluded(tmp_path):
    # 现代形：画板即 PDF 页逐页抽，
    # 私有编辑数据流不进正文。
    path = _write(
        tmp_path / "poster.ai",
        _pdf_form(b"Artboard One", b"Artboard Two", private=True),
    )
    assert _lines(path) == ["Artboard One", "Artboard Two"]


def test_ait_template_and_uppercase_suffix(tmp_path):
    path = _write(tmp_path / "TEMPLATE.AIT", _pdf_form(b"Template Text"))
    assert _lines(path) == ["Template Text"]
    path = _write(tmp_path / "LEGACY.AI", _EPS_FORM)
    assert _lines(path) == ["Poster", "Hello Poster"]


def test_eps_form_tx_private_sections_excluded(tmp_path):
    # 旧版形：Tx/TX 文本算子、题名
    # 先行；%%BeginPrivate 私有段与
    # %%EOF 后私有副本同文不重复、
    # 私有串不进正文。Illustrator
    # 存的 .eps 同口径（ADR-918 单点）。
    path = _write(tmp_path / "poster.ai", _EPS_FORM)
    assert _lines(path) == ["Poster", "Hello Poster"]
    path = _write(tmp_path / "poster.eps", _EPS_FORM)
    assert _lines(path) == ["Poster", "Hello Poster"]


def test_eps_form_path_text_glyph_run_merged(tmp_path):
    # 路径文字逐字 Tm 定位：逐字攒
    # 成的缓冲不因 Tm 碎成逐字行，
    # 整词 show 后的 Tm 照常断行。
    path = _write(
        tmp_path / "path.ai",
        "%!PS-Adobe-3.0\n"
        "BT 1 0 0 1 72 720 Tm (H) Tx 1 0 0 1 80 721 Tm (i) Tx "
        "1 0 0 1 88 722 Tm (!) Tx ET\n"
        "BT 1 0 0 1 72 690 Tm (Second Line) Tx "
        "1 0 0 1 72 660 Tm (Third Line) Tx ET\n",
    )
    assert _lines(path) == ["Hi!", "Second Line", "Third Line"]


def test_dos_eps_preview_header_form(tmp_path):
    ps = b"%!PS-Adobe-3.0 EPSF-3.0\n%%Title: Figure\n(label text) Tx\n"
    header = struct.pack("<IIIIIIIH", 0xC6D3D0C5, 30, len(ps), 30 + len(ps), 4, 0, 0, 0)
    path = _write(tmp_path / "fig.ai", header + ps + b"\xff\xd8\xff\xe0")
    assert _lines(path) == ["Figure", "label text"]


def test_garbage_and_wrong_head_rejected(tmp_path):
    for name, data in (
        ("bad.ai", "不是文档"),
        ("zip.ai", b"PK\x03\x04" + b"\x00" * 64),
        # %PDF- 不在文件头：改后缀的文
        # 本不冒充 PDF 兼容形。
        ("late.ai", "说明文字\n%PDF-1.6\n"),
        ("empty.ait", b""),
    ):
        path = _write(tmp_path / name, data)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_no_text_layer_rejected(tmp_path):
    # 未勾 PDF 兼容/文字已转曲：页上
    # 只有路径没有文字层，不认。
    outlined = _build_pdf([b"72 720 200 24 re f"], [_HELVETICA, _PRIVATE_STREAM])
    path = _write(tmp_path / "outlined.ai", outlined)
    assert classify_import_urls([path.as_uri()]) == []

    # 旧版形只有题名没有 show：题名
    # 不冒充正文。
    path = _write(
        tmp_path / "title-only.ai",
        "%!PS-Adobe-3.0\n%%Title: Only Title\n%%EOF\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write(folder / "2.ai", _pdf_form(b"Poster"))
    (folder / "3.ai").write_text("不是文档", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_illustrator_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path / "a.ai", _pdf_form(b"Poster"))
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.ai")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_illustrator_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "poster.ai", _pdf_form(b"Poster"))
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Illustrator 文档 .ai/.ait" in usage_text("0.0.0")

    legacy = _write(tmp_path / "legacy.ai", _EPS_FORM)
    decision = evaluate_cli_args([str(legacy)], "0.0.0")
    assert decision.exit_code is None

    bad = tmp_path / "bad.ai"
    bad.write_text("不是文档", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Illustrator 文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Illustrator 文档" in decision.stderr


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


def test_text_dialog_illustrator_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "poster.ai", _pdf_form(b"Poster"))
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.idml *.ai *.ait" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["poster.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_illustrator(tmp_path):
    path = _write(tmp_path / "poster.ai", _EPS_FORM)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
