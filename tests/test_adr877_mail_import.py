""".eml/.mbox 邮件抽主题与正文导入（ADR-877）。

盘点：导入线把文件夹/压缩包/单文件压缩/电子书/
办公文档/网页/RTF/PDF/字幕/歌词/表格全认，唯独
.eml 单封邮件与 .mbox 邮箱导出全路不认；改扩展
名当 txt 会把邮件头、MIME 边界与 base64 一起打。
改：分类单点只抽主题+正文为单个纯文本 .txt 进同
一缓存与文本预览队列，顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；无正文走既有
空包承接面，压缩包内成员不递归。
"""

import base64
import zipfile
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import unquote

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls


def _eml(subject: str, body: str) -> bytes:
    return (
        f"From: teacher@example.com\nTo: student@example.com\n"
        f"Subject: {subject}\nMIME-Version: 1.0\n"
        f"Content-Type: text/plain; charset=utf-8\n\n{body}\n"
    ).encode("utf-8")


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def test_eml_subject_and_body_headers_skipped(tmp_path):
    doc = tmp_path / "lesson.eml"
    doc.write_bytes(_eml("第一课", "正文第一行\n正文第二行"))
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["lesson.txt"])]
    # 主题进正文，发件人/收件人等邮件头不进。
    assert _read(groups[0][1][0]) == "第一课\n正文第一行\n正文第二行\n"


def test_eml_encoded_subject_and_gbk_base64_body(tmp_path):
    subject = base64.b64encode("中文主题".encode("utf-8")).decode("ascii")
    body = base64.b64encode("中文正文\n第二行".encode("gbk")).decode("ascii")
    doc = tmp_path / "gbk.eml"
    doc.write_bytes(
        (
            f"Subject: =?utf-8?B?{subject}?=\nMIME-Version: 1.0\n"
            'Content-Type: multipart/alternative; boundary="B"\n\n'
            "--B\nContent-Type: text/plain; charset=gbk\n"
            f"Content-Transfer-Encoding: base64\n\n{body}\n"
            "--B\nContent-Type: text/html; charset=utf-8\n\n"
            "<p>HTML 版不重复进</p>\n--B--\n"
        ).encode("utf-8")
    )
    groups = classify_import_urls([doc.as_uri()])
    # RFC 2047 主题解码、GBK base64 正文还原；
    # alternative 的 HTML 版不与 plain 重复。
    assert _read(groups[0][1][0]) == "中文主题\n中文正文\n第二行\n"


def test_eml_html_only_body_and_attachment_skipped(tmp_path):
    doc = tmp_path / "html.eml"
    doc.write_bytes(
        (
            "Subject: 网页邮件\nMIME-Version: 1.0\n"
            'Content-Type: multipart/mixed; boundary="M"\n\n'
            "--M\nContent-Type: text/html; charset=utf-8\n\n"
            "<html><head><style>p{color:red}</style></head>"
            "<body><p>第一段</p><p>第二段</p>"
            "<script>evil()</script></body></html>\n"
            "--M\nContent-Type: text/plain; charset=utf-8\n"
            'Content-Disposition: attachment; filename="notes.txt"\n\n'
            "附件内容不进正文\n--M--\n"
        ).encode("utf-8")
    )
    groups = classify_import_urls([doc.as_uri()])
    # 无 plain 正文时抽 HTML（脚本/样式剥掉），
    # text/plain 附件不冒充正文。
    assert _read(groups[0][1][0]) == "网页邮件\n第一段\n第二段\n"


def test_eml_quoted_printable_and_unknown_charset(tmp_path):
    doc = tmp_path / "qp.eml"
    doc.write_bytes(
        b"Subject: qp\nContent-Type: text/plain; charset=utf-8\n"
        b"Content-Transfer-Encoding: quoted-printable\n\n"
        b"=E4=B8=AD=E6=96=87=20=E6=AD=A3=E6=96=87\n"
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "qp\n中文 正文\n"

    unknown = tmp_path / "unknown.eml"
    unknown.write_bytes(
        "Subject: 未知编码\n"
        "Content-Type: text/plain; charset=x-unknown-xyz\n\n"
        "正文照常抽出\n".encode("utf-8")
    )
    groups = classify_import_urls([unknown.as_uri()])
    assert _read(groups[0][1][0]) == "未知编码\n正文照常抽出\n"


def test_eml_forwarded_message_subject_and_body(tmp_path):
    doc = tmp_path / "fwd.eml"
    doc.write_bytes(
        (
            "Subject: 转发：原文\nMIME-Version: 1.0\n"
            'Content-Type: multipart/mixed; boundary="F"\n\n'
            "--F\nContent-Type: text/plain; charset=utf-8\n\n"
            "请看转发内容\n"
            "--F\nContent-Type: message/rfc822\n\n"
            "Subject: 原文主题\n"
            "Content-Type: text/plain; charset=utf-8\n\n"
            "原文正文\n--F--\n"
        ).encode("utf-8")
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "转发：原文\n原文主题\n请看转发内容\n原文正文\n"


def test_mbox_multiple_messages_in_order(tmp_path):
    doc = tmp_path / "inbox.mbox"
    doc.write_bytes(
        b"From teacher@example.com Mon Jan  1 00:00:00 2024\n"
        + _eml("第一封", "第一封正文\n>From 正文里的转义行")
        + b"\nFrom teacher@example.com Tue Jan  2 00:00:00 2024\n"
        + _eml("第二封", "第二封正文")
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["inbox.txt"])]
    # 多封按文件序拼接、封间空一行，mboxrd 的
    # >From 转义剥一层，分隔行不进正文。
    assert _read(groups[0][1][0]) == (
        "第一封\n第一封正文\nFrom 正文里的转义行\n\n第二封\n第二封正文\n"
    )


def test_mbox_body_from_line_not_separator(tmp_path):
    doc = tmp_path / "one.mbox"
    doc.write_bytes(
        b"From teacher@example.com Mon Jan  1 00:00:00 2024\n"
        + _eml("只有一封", "正文里有一行\nFrom 这里开始是正文\n不是分隔行")
    )
    groups = classify_import_urls([doc.as_uri()])
    # 正文中间（非空行后）的 From 行不切分。
    assert _read(groups[0][1][0]) == (
        "只有一封\n正文里有一行\nFrom 这里开始是正文\n不是分隔行\n"
    )


def test_mail_in_folder_at_position_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    (folder / "b.eml").write_bytes(_eml("邮件", "邮件正文"))
    (folder / "bad.eml").write_bytes(b"Subject: \n\n")
    (folder / "c.mbox").write_bytes(
        b"From x@example.com Wed Jan  3 00:00:00 2024\n" + _eml("邮箱", "邮箱正文")
    )
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt", "c.txt", "d.txt"])]


def test_bad_blank_and_missing_classify_empty(tmp_path):
    no_headers = tmp_path / "fake.eml"
    no_headers.write_text("只是纯文本\n没有邮件头\n", encoding="utf-8")
    headers_only = tmp_path / "empty.eml"
    headers_only.write_bytes(b"From: a@example.com\nX-Custom: 1\n\n")
    blank_mbox = tmp_path / "blank.mbox"
    blank_mbox.write_bytes(b"From a@example.com Mon Jan  1 00:00:00 2024\n\n")
    for doc in (no_headers, headers_only, blank_mbox):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.eml").as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.mbox").as_uri()]) == []


def test_folder_plus_same_mail_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = folder / "lesson.eml"
    doc.write_bytes(_eml("第一课", "正文"))
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["lesson.txt"])]


def test_mail_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("inner.eml", _eml("邮件", "正文"))
        bundle.writestr("inner.mbox", _eml("邮箱", "正文"))
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_mail_accepted_bad_and_cap(tmp_path):
    doc = tmp_path / "a.eml"
    doc.write_bytes(_eml("第一课", "正文"))
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".eml" in usage_text("0.0.0")
    assert ".mbox" in usage_text("0.0.0")

    mbox = tmp_path / "a.mbox"
    mbox.write_bytes(
        b"From x@example.com Mon Jan  1 00:00:00 2024\n" + _eml("第一课", "正文")
    )
    decision = evaluate_cli_args([str(mbox)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(mbox),)

    bad = tmp_path / "bad.eml"
    bad.write_bytes(b"From: a@example.com\n\n")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "邮件文件里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个邮件文件" in decision.stderr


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


def test_text_dialog_mail_expands_and_filter_lists_them(tmp_path):
    doc = tmp_path / "a.eml"
    doc.write_bytes(_eml("第一课", "正文"))
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.eml" in _FakeFileDialog.filters[0]
    assert "*.mbox" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选邮件不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_mail(tmp_path):
    eml = tmp_path / "a.eml"
    eml.write_bytes(_eml("第一课", "正文"))
    mbox = tmp_path / "a.mbox"
    mbox.write_bytes(
        b"From x@example.com Mon Jan  1 00:00:00 2024\n" + _eml("第一课", "正文")
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(eml)) == eml.resolve().as_uri()
    assert bridge._open_import_url(str(mbox)) == mbox.resolve().as_uri()
