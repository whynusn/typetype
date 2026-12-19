"""ADR-870：.epub 电子书章节展开导入，与拖放同口径。

盘点：导入线把文件夹/压缩包/单文件压缩全认了，唯独
.epub 全路不认——书在手边只能先用别的工具转 txt。
改：分类单点按 container.xml → OPF spine 阅读序把
章节抽成纯文本 .txt 进同一缓存与文本预览队列，顶层
拖放/粘贴/命令行/转发、文本对话框、文件夹内成员都
认；nav 目录、linear=no 辅助页、空章节跳过；OPF
损坏回落包内 XHTML 自然序；坏书走既有空包承接面。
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

_CONTAINER = (
    '<?xml version="1.0"?>'
    '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
    "<rootfiles>"
    '<rootfile full-path="OEBPS/content.opf" '
    'media-type="application/oebps-package+xml"/>'
    "</rootfiles></container>"
)


def _opf(items, spine):
    manifest = "".join(
        f'<item id="{i}" href="{href}" media-type="application/xhtml+xml"{props}/>'
        for i, href, props in items
    )
    refs = "".join(f'<itemref idref="{i}"{linear}/>' for i, linear in spine)
    return (
        '<?xml version="1.0"?>'
        '<package xmlns="http://www.idpf.org/2007/opf">'
        f"<manifest>{manifest}</manifest><spine>{refs}</spine></package>"
    )


def _make_epub(path, chapters, *, with_opf=True):
    """chapters: [(成员名, xhtml)]，spine 按给序。"""
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr("mimetype", "application/epub+zip")
        if with_opf:
            bundle.writestr("META-INF/container.xml", _CONTAINER)
            items = [
                (f"c{n}", Path(name).name, "") for n, (name, _x) in enumerate(chapters)
            ]
            spine = [(f"c{n}", "") for n in range(len(chapters))]
            bundle.writestr("OEBPS/content.opf", _opf(items, spine))
        for name, xhtml in chapters:
            bundle.writestr(name, xhtml)
    return path


def _chapter(title, *paragraphs):
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    return (
        f"<html><head><title>{title}</title></head>"
        f"<body><h1>{title}</h1>{body}</body></html>"
    )


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def test_epub_spine_order_and_text_extraction(tmp_path):
    book = tmp_path / "book.epub"
    with zipfile.ZipFile(book, "w") as bundle:
        bundle.writestr("mimetype", "application/epub+zip")
        bundle.writestr("META-INF/container.xml", _CONTAINER)
        bundle.writestr(
            "OEBPS/content.opf",
            _opf(
                [
                    ("nav", "nav.xhtml", ' properties="nav"'),
                    ("c2", "ch2.xhtml", ""),
                    ("c1", "ch1.xhtml", ""),
                    ("cover", "cover.xhtml", ""),
                ],
                [
                    ("cover", ' linear="no"'),
                    ("c1", ""),
                    ("c2", ""),
                    ("nav", ""),
                ],
            ),
        )
        bundle.writestr("OEBPS/nav.xhtml", "<html><body><nav>目录</nav></body></html>")
        bundle.writestr("OEBPS/cover.xhtml", "<html><body><p>封面</p></body></html>")
        bundle.writestr(
            "OEBPS/ch1.xhtml",
            _chapter("第一章", "正文 &amp; 一。", "第二段。").replace(
                "</body>", "<script>evil()</script></body>"
            ),
        )
        bundle.writestr(
            "OEBPS/ch2.xhtml",
            _chapter("第二章", "汉字<ruby>拼音<rt>pinyin</rt></ruby>注音"),
        )

    groups = classify_import_urls([book.as_uri()])

    # spine 阅读序（c1 在 c2 前，与 manifest 序无关）；
    # nav 目录与 linear=no 封面不进队列。
    assert _names(groups) == [("text", ["001 第一章.txt", "002 第二章.txt"])]
    assert _read(groups[0][1][0]) == "第一章\n正文 & 一。\n第二段。\n"
    # 注音 rt 剥掉，基字保留。
    assert _read(groups[0][1][1]) == "第二章\n汉字拼音注音\n"


def test_epub_without_opf_falls_back_to_natural_order(tmp_path):
    book = _make_epub(
        tmp_path / "raw.epub",
        [
            ("text/ch10.xhtml", _chapter("第十章", "十")),
            ("text/ch2.xhtml", _chapter("第二章", "二")),
            ("text/nav.xhtml", "<html><body><nav>目录</nav></body></html>"),
            ("text/cover.xhtml", "<html><body><img/></body></html>"),
        ],
        with_opf=False,
    )

    groups = classify_import_urls([book.as_uri()])

    # 无 OPF 回落自然序（第2章在第10章前）；nav 按名
    # 跳过，空章节（封面图页）跳过。
    assert _names(groups) == [("text", ["001 第二章.txt", "002 第十章.txt"])]


def test_epub_in_folder_at_its_position_and_bad_book_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _make_epub(
        folder / "b.epub",
        [("OEBPS/ch1.xhtml", _chapter("乙章", "乙"))],
    )
    (folder / "bad.epub").write_bytes(b"not a zip")
    (folder / "d.txt").write_text("丁", encoding="utf-8")

    groups = classify_import_urls([folder.as_uri()])

    # 章节占电子书在夹内排序中的位置；坏书静默跳过
    # 不拖垮同夹。
    assert _names(groups) == [("text", ["a.txt", "001 乙章.txt", "d.txt"])]


def test_bad_and_empty_epub_classify_empty(tmp_path):
    bad = tmp_path / "bad.epub"
    bad.write_bytes(b"not a zip")
    empty = _make_epub(
        tmp_path / "empty.epub",
        [("OEBPS/cover.xhtml", "<html><body><img/></body></html>")],
    )
    assert classify_import_urls([bad.as_uri()]) == []
    assert classify_import_urls([empty.as_uri()]) == []
    # 不存在的电子书无从展开，不按后缀照收（同压缩包）。
    assert classify_import_urls([(tmp_path / "gone.epub").as_uri()]) == []


def test_epub_chapters_share_text_cap(tmp_path):
    book = _make_epub(
        tmp_path / "many.epub",
        [
            (f"OEBPS/ch{n}.xhtml", _chapter(f"第{n}章", f"正文{n}"))
            for n in range(1, 26)
        ],
    )
    groups = classify_import_urls([book.as_uri()])
    assert len(groups[0][1]) == 20
    assert _names(groups)[0][1][-1] == "020 第20章.txt"


def test_folder_plus_same_epub_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    book = _make_epub(
        folder / "b.epub",
        [("OEBPS/ch1.xhtml", _chapter("乙章", "乙"))],
    )
    groups = classify_import_urls([folder.as_uri(), book.as_uri()])
    assert _names(groups) == [("text", ["001 乙章.txt"])]


def test_epub_inside_archive_not_recursive(tmp_path):
    # 嵌套容器同嵌套压缩包先例不递归（ADR-865/869）。
    inner = _make_epub(
        tmp_path / "inner.epub",
        [("OEBPS/ch1.xhtml", _chapter("乙章", "乙"))],
    )
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.epub")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_epub_accepted_bad_book_and_cap(tmp_path):
    book = _make_epub(
        tmp_path / "book.epub",
        [("OEBPS/ch1.xhtml", _chapter("第一章", "正文"))],
    )
    decision = evaluate_cli_args([str(book)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(book),)
    assert ".epub" in usage_text("0.0.0")

    bad = tmp_path / "bad.epub"
    bad.write_bytes(b"not a zip")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "电子书里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(book)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个电子书" in decision.stderr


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


def test_text_dialog_epub_expands_and_filter_lists_it(tmp_path):
    book = _make_epub(
        tmp_path / "book.epub",
        [
            ("OEBPS/ch1.xhtml", _chapter("第一章", "一")),
            ("OEBPS/ch2.xhtml", _chapter("第二章", "二")),
        ],
    )
    _FakeFileDialog.files_value = [str(book)]
    bridge = _build_bridge()
    requested = []
    bridge.openTextFilesRequested.connect(requested.append)

    bridge.openTextFileDialog()

    assert "*.epub" in _FakeFileDialog.filters[0]
    assert len(requested) == 1
    assert [Path(unquote(u.removeprefix("file://"))).name for u in requested[0]] == [
        "001 第一章.txt",
        "002 第二章.txt",
    ]
    # 字体对话框选电子书不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(book)], "font") == []


def test_bridge_open_import_url_accepts_epub(tmp_path):
    book = _make_epub(
        tmp_path / "book.epub",
        [("OEBPS/ch1.xhtml", _chapter("第一章", "正文"))],
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(book)) == book.resolve().as_uri()
