"""PostScript 正文导入（ADR-918）。

盘点：版式文档认 pdf/OFD/XPS，唯
.ps/.eps/.epsf 全路不认，论文与图形标
签只能在阅读器里逐段复制。改：show 操
作数正文抽单个纯文本 .txt 进同一缓存与
文本预览队列，顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；无正
文走既有空包承接面，压缩包内成员不递
归，字体/图片/未显示串从不进正文、绝不
执行 PostScript。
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


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def _write(tmp_path, name, content):
    path = tmp_path / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


_PS = """%!PS-Adobe-3.0
%%Title: 打字练习论文
%%Creator: Someone
BT /Helvetica findfont 12 scalefont setfont
(Hello) Tj (,) Tj ( world) Tj T*
[(foo) -300 (bar) 20 (baz)] TJ
(second line) '
1 2 (third line) "
ET showpage
"""


def test_ps_show_text_and_title(tmp_path):
    doc = _write(tmp_path, "paper.ps", _PS)
    groups = classify_import_urls([doc.as_uri()])
    # 标题作首行、Creator 不进；TJ 大间距
    # 补空格小调整不补，'/" 各起新行。
    assert _names(groups) == [("text", ["paper.txt"])]
    assert _read(groups[0][1][0]) == (
        "打字练习论文\nHello, world\nfoo barbaz\nsecond line\nthird line\n"
    )


def test_ps_string_forms_and_escapes(tmp_path):
    doc = _write(
        tmp_path,
        "forms.ps",
        "%!PS\n"
        r"(a\(b\) \050c\051 \n) Tj T*"
        "\n"
        "<48656C6C6F> Tj T*\n"
        "<~87cURDZ~> Tj T*\n"
        "(nested (inner) parens) Tj\n",
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "a(b) (c)\nHello\nHello\nnested (inner) parens\n"


def test_ps_chinese_encodings(tmp_path):
    utf16 = _write(tmp_path, "a.ps", b"%!PS\n<4f60597d4e16754c> Tj\n")
    gbk = _write(tmp_path, "b.ps", "%!PS\n(你好世界) Tj\n".encode("gbk"))
    utf8 = _write(tmp_path, "c.ps", "%!PS\n(你好世界) Tj\n")
    assert _read(classify_import_urls([utf16.as_uri()])[0][1][0]) == "你好世界\n"
    assert _read(classify_import_urls([gbk.as_uri()])[0][1][0]) == "你好世界\n"
    assert _read(classify_import_urls([utf8.as_uri()])[0][1][0]) == "你好世界\n"


def test_ps_pdfmark_docinfo(tmp_path):
    doc = _write(
        tmp_path,
        "doc.ps",
        "%!PS\n[ /Title (Doc Title) /Author (Jane Doe) "
        "/DOCINFO pdfmark\n(body text) Tj\n",
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "Doc Title\nJane Doe\nbody text\n"


def test_ps_alias_and_string_variable(tmp_path):
    doc = _write(
        tmp_path,
        "dvips.ps",
        "%!PS\n/s {show} bind def\n/msg (Aliased text) def\n"
        "10 700 moveto msg s\n10 680 moveto (direct) s\n",
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "Aliased text\ndirect\n"


def test_dos_eps_binary_preview_header(tmp_path):
    ps = b"%!PS-Adobe-3.0 EPSF-3.0\n%%Title: Figure One\n(label text) Tj\n"
    header = struct.pack("<IIIIIIIH", 0xC6D3D0C5, 30, len(ps), 30 + len(ps), 4, 0, 0, 0)
    doc = _write(tmp_path, "fig.eps", header + ps + b"\xff\xd8\xff\xe0")
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "Figure One\nlabel text\n"


def test_ps_binary_sections_and_unshown_strings_skipped(tmp_path):
    doc = _write(
        tmp_path,
        "mixed.ps",
        "%!PS\n"
        "%%BeginFont: Fake\n/CharStrings 1 dict dup begin\n"
        "/A 10 RD abcdefghij ND end\n%%EndFont\n"
        "%%BeginData: 20 Binary Bytes\n(Hidden data) Tj\n%%EndData\n"
        "eexec 813a (Hidden exec) Tj cleartomark\n"
        "BI /W 1 /H 1 ID \x00(Hidden image) Tj EI\n"
        "(unshown) /Helvetica findfont 12 scalefont setfont\n"
        "(visible) Tj\n",
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "visible\n"


def test_ps_moveto_td_and_glyphshow(tmp_path):
    doc = _write(
        tmp_path,
        "lines.ps",
        "%!PS\n10 700 moveto (line one) show\n"
        "10 680 moveto (line two) show\n"
        "0 -14 Td (line three) Tj T*\n"
        "/A glyphshow /uni4e2d glyphshow (x) Tj\n",
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "line one\nline two\nline three\nA中x\n"


def test_postscript_show_cap(tmp_path):
    body = "".join(f"(line{i}) Tj T*\n" for i in range(100_005))
    doc = _write(tmp_path, "many.ps", "%!PS\n" + body)
    groups = classify_import_urls([doc.as_uri()])
    lines = _read(groups[0][1][0]).splitlines()
    assert lines[0] == "line0"
    assert lines[-1] == "line99999"
    assert len(lines) == 100_000


def test_postscript_bad_empty_missing_return_empty(tmp_path):
    plain = _write(tmp_path, "a.ps", "这不是 PostScript\n(Hello) Tj\n")
    title_only = _write(tmp_path, "b.eps", "%!PS\n%%Title: Only Title\nshowpage\n")
    graphics_only = _write(
        tmp_path, "c.epsf", "%!PS\nnewpath 0 0 moveto 10 10 lineto stroke\n"
    )
    bad_dos = _write(
        tmp_path,
        "d.eps",
        struct.pack("<IIIIIIIH", 0xC6D3D0C5, 9999, 10, 0, 0, 0, 0, 0),
    )
    for doc in (plain, title_only, graphics_only, bad_dos):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.ps").as_uri()]) == []


def test_postscript_uppercase_suffix(tmp_path):
    doc = _write(tmp_path, "PAPER.PS", _PS)
    groups = classify_import_urls([doc.as_uri()])
    assert "Hello, world" in _read(groups[0][1][0])


def test_postscript_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    _write(folder, "02-paper.ps", _PS)
    (folder / "03-bad.eps").write_text("不是 PS", encoding="utf-8")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["01-序.txt", "02-paper.txt", "04-尾.txt"])]


def test_folder_plus_same_postscript_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "paper.ps", _PS)
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["paper.txt"])]


def test_postscript_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path, "inner.ps", _PS)
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.ps")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_postscript_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.ps", _PS)
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".ps/.eps/.epsf" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.ps", "不是 PostScript")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "PostScript 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个PostScript 文件" in decision.stderr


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


def test_text_dialog_postscript_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.eps", _PS)
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for suffix in ("*.ps", "*.eps", "*.epsf"):
        assert suffix in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_postscript(tmp_path):
    doc = _write(tmp_path, "a.ps", _PS)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
