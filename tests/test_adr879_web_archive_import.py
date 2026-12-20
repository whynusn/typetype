""".mhtml/.mht 网页存档抽标题与正文导入（ADR-879）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook 全认，唯独浏览器「另存为单文件」
的 .mhtml/.mht 全路不认；改扩展名当 txt 会把
MIME 边界、quoted-printable 与 base64 图片一
起打。改：分类单点只抽标题+HTML 部件正文为
单个纯文本 .txt 进同一缓存与文本预览队列，
顶层拖放/粘贴/命令行/转发、文本对话框、文
件夹内成员都认；无正文走既有空包承接面，压
缩包内成员不递归。
"""

import base64
import quopri
import zipfile
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import unquote

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls

_BOUNDARY = "----=_NextPart_000_0001"


def _part(content_type: str, body: bytes, extra: str = "") -> bytes:
    return (
        (
            f"--{_BOUNDARY}\r\n"
            f"Content-Type: {content_type}\r\n"
            "Content-Transfer-Encoding: base64\r\n"
            f"{extra}"
            "\r\n"
        ).encode("ascii")
        + base64.encodebytes(body)
        + b"\r\n"
    )


def _mhtml(parts: list[bytes], subject: str = "课文课程") -> bytes:
    encoded_subject = base64.b64encode(subject.encode("utf-8")).decode("ascii")
    head = (
        "From: <Saved by Blink>\r\n"
        "Snapshot-Content-Location: https://example.com/lesson\r\n"
        f"Subject: =?utf-8?B?{encoded_subject}?=\r\n"
        "MIME-Version: 1.0\r\n"
        'Content-Type: multipart/related; type="text/html"; '
        f'boundary="{_BOUNDARY}"\r\n'
        "\r\n"
    ).encode("ascii")
    return head + b"".join(parts) + f"--{_BOUNDARY}--\r\n".encode("ascii")


def _html(body: str, title: str = "页面标题") -> bytes:
    return (
        f"<html><head><title>{title}</title>"
        "<style>.x{color:red}</style></head>"
        f"<body>{body}<script>var secret=1;</script></body></html>"
    ).encode("utf-8")


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def test_mhtml_subject_and_body_resources_skipped(tmp_path):
    doc = tmp_path / "lesson.mhtml"
    doc.write_bytes(
        _mhtml(
            [
                _part(
                    'text/html; charset="utf-8"',
                    _html("<h1>第一课</h1><p>正文一段。</p><p>正文二段。</p>"),
                    "Content-Location: https://example.com/lesson\r\n",
                ),
                _part("text/css", b".x{color:red}"),
                _part("image/png", b"\x89PNG hello"),
                _part("application/javascript", b"var secret=1;"),
            ]
        )
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["lesson.txt"])]
    # Subject 作首行；样式/图片/脚本部件与
    # 页面内 script/style 不进正文。
    assert _read(groups[0][1][0]) == "课文课程\n第一课\n正文一段。\n正文二段。\n"


def test_mhtml_quoted_printable_soft_breaks(tmp_path):
    html = _html("<p>软换行拼回一整句。</p>")
    part = (
        (
            f"--{_BOUNDARY}\r\n"
            'Content-Type: text/html; charset="utf-8"\r\n'
            "Content-Transfer-Encoding: quoted-printable\r\n"
            "\r\n"
        ).encode("ascii")
        + quopri.encodestring(html)
        + b"\r\n"
    )
    doc = tmp_path / "qp.mht"
    doc.write_bytes(_mhtml([part], subject=""))
    groups = classify_import_urls([doc.as_uri()])
    # 无 Subject 时取页面标题作首行。
    assert _read(groups[0][1][0]) == "页面标题\n软换行拼回一整句。\n"


def test_mhtml_title_not_duplicated_with_first_line(tmp_path):
    doc = tmp_path / "same.mhtml"
    doc.write_bytes(
        _mhtml(
            [
                _part(
                    'text/html; charset="utf-8"',
                    _html("<h1>页面标题</h1><p>正文。</p>"),
                )
            ],
            subject="",
        )
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "页面标题\n正文。\n"


def test_mhtml_frames_in_order_duplicate_part_skipped(tmp_path):
    main = _part('text/html; charset="utf-8"', _html("<p>主文档正文。</p>"))
    frame = _part('text/html; charset="utf-8"', _html("<p>框架页正文。</p>", "框架"))
    doc = tmp_path / "frames.mhtml"
    doc.write_bytes(_mhtml([main, frame, frame]))
    groups = classify_import_urls([doc.as_uri()])
    # 框架页按文件序随后；逐字相同的重复部件
    # 只留一份。
    assert _read(groups[0][1][0]) == "课文课程\n主文档正文。\n框架页正文。\n"


def test_mhtml_gbk_charset_and_meta_fallback(tmp_path):
    gbk_html = "<html><head><title>中文页</title></head><body><p>中文正文。</p></body></html>".encode(
        "gbk"
    )
    doc = tmp_path / "gbk.mhtml"
    doc.write_bytes(_mhtml([_part('text/html; charset="gbk"', gbk_html)], subject=""))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "中文页\n中文正文。\n"

    meta_html = (
        '<html><head><meta charset="gbk"><title>元信息页</title></head>'
        "<body><p>按声明解码。</p></body></html>"
    ).encode("gbk")
    doc2 = tmp_path / "meta.mhtml"
    doc2.write_bytes(_mhtml([_part("text/html", meta_html)], subject=""))
    groups = classify_import_urls([doc2.as_uri()])
    # 部件未声明字符集时按 meta charset 解。
    assert _read(groups[0][1][0]) == "元信息页\n按声明解码。\n"


def test_mhtml_plain_fallback_and_html_preferred(tmp_path):
    plain_only = tmp_path / "plain.mhtml"
    plain_only.write_bytes(
        _mhtml(
            [_part('text/plain; charset="utf-8"', "纯文本正文。\n第二行。".encode())]
        )
    )
    groups = classify_import_urls([plain_only.as_uri()])
    assert _read(groups[0][1][0]) == "课文课程\n纯文本正文。\n第二行。\n"

    both = tmp_path / "both.mhtml"
    both.write_bytes(
        _mhtml(
            [
                _part('text/plain; charset="utf-8"', "纯文本版不重复。".encode()),
                _part('text/html; charset="utf-8"', _html("<p>网页版正文。</p>")),
            ]
        )
    )
    groups = classify_import_urls([both.as_uri()])
    # 有 HTML 部件时纯文本版不重复进。
    assert _read(groups[0][1][0]) == "课文课程\n网页版正文。\n"


def test_mht_single_part_html(tmp_path):
    doc = tmp_path / "single.mht"
    doc.write_bytes(
        b"MIME-Version: 1.0\r\n"
        b'Content-Type: text/html; charset="utf-8"\r\n'
        b"Content-Transfer-Encoding: base64\r\n"
        b"\r\n" + base64.encodebytes(_html("<p>单部件正文。</p>"))
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "页面标题\n单部件正文。\n"


def test_mhtml_attachment_html_and_xhtml_part(tmp_path):
    doc = tmp_path / "attach.mhtml"
    doc.write_bytes(
        _mhtml(
            [
                _part(
                    'text/html; charset="utf-8"',
                    _html("<p>附件页不进。</p>"),
                    'Content-Disposition: attachment; filename="a.html"\r\n',
                ),
                _part(
                    'application/xhtml+xml; charset="utf-8"',
                    _html("<p>XHTML 正文。</p>"),
                ),
            ]
        )
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "课文课程\nXHTML 正文。\n"


def test_mhtml_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    (folder / "02-page.mhtml").write_bytes(
        _mhtml([_part('text/html; charset="utf-8"', _html("<p>存档正文</p>"))])
    )
    (folder / "03-bad.mht").write_bytes(b"not mime at all")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    # 抽出文本占原文件在夹内排序中的位置，
    # 坏存档静默跳过不拖垮同夹。
    assert _names(groups) == [("text", ["01-序.txt", "02-page.txt", "04-尾.txt"])]


def test_mhtml_bad_empty_missing_return_empty(tmp_path):
    renamed = tmp_path / "renamed.mhtml"
    renamed.write_bytes(_html("<p>纯网页冒充</p>"))
    only_image = tmp_path / "image.mhtml"
    only_image.write_bytes(_mhtml([_part("image/png", b"\x89PNG")]))
    only_subject = tmp_path / "subject.mhtml"
    only_subject.write_bytes(_mhtml([_part('text/html; charset="utf-8"', _html(""))]))
    for doc in (renamed, only_image, only_subject):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.mhtml").as_uri()]) == []


def test_folder_plus_same_mhtml_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = folder / "page.mhtml"
    doc.write_bytes(_mhtml([_part('text/html; charset="utf-8"', _html("<p>正文</p>"))]))
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["page.txt"])]


def test_mhtml_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr(
            "inner.mhtml",
            _mhtml([_part('text/html; charset="utf-8"', _html("<p>正文</p>"))]),
        )
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_mhtml_accepted_bad_and_cap(tmp_path):
    doc = tmp_path / "a.mhtml"
    doc.write_bytes(_mhtml([_part('text/html; charset="utf-8"', _html("<p>正文</p>"))]))
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".mhtml" in usage_text("0.0.0")

    bad = tmp_path / "bad.mht"
    bad.write_bytes(b"not mime")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "网页存档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个网页存档" in decision.stderr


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


def test_text_dialog_mhtml_expands_and_filter_lists_it(tmp_path):
    doc = tmp_path / "a.mhtml"
    doc.write_bytes(_mhtml([_part('text/html; charset="utf-8"', _html("<p>正文</p>"))]))
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.mhtml" in _FakeFileDialog.filters[0]
    assert "*.mht" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选网页存档不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_mhtml(tmp_path):
    doc = tmp_path / "a.mht"
    doc.write_bytes(_mhtml([_part('text/html; charset="utf-8"', _html("<p>正文</p>"))]))
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
