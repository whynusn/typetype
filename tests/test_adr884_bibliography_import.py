""".bib/.ris/.nbib 文献库抽题名与摘要导入（ADR-884）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook/网页存档/笔记本/大纲/翻译文件全
认，唯独文献库全路不认；改扩展名当 txt 会把
条目键、字段名、LaTeX 标记与 DOI 一起打。改：
分类单点只抽题名/作者/出处/摘要/关键词为单
个纯文本 .txt 进同一缓存与文本预览队列，顶
层拖放/粘贴/命令行/转发、文本对话框、文件
夹内成员都认；无条目文字走既有空包承接面，
压缩包内成员不递归。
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


def _write(tmp_path, name, text):
    doc = tmp_path / name
    doc.write_text(text, encoding="utf-8")
    return doc


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def _only_text(groups):
    assert len(groups) == 1
    kind, urls = groups[0]
    assert kind == "text"
    assert len(urls) == 1
    return _read(urls[0])


def test_bib_title_author_source_abstract_keywords(tmp_path):
    doc = _write(
        tmp_path,
        "refs.bib",
        "@article{smith2020,\n"
        "  title = {Deep Learning for Typing},\n"
        "  author = {Smith, John and Doe, Jane},\n"
        "  journal = {Journal of Typing},\n"
        "  year = {2020}, pages = {1--20}, doi = {10.1000/xyz},\n"
        "  abstract = {We study typing practice.},\n"
        "  keywords = {typing; practice},\n"
        "}\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "Deep Learning for Typing\n"
        "John Smith, Jane Doe\n"
        "Journal of Typing\n"
        "We study typing practice.\n"
        "typing, practice\n"
    )


def test_bib_latex_accents_and_markup_restored(tmp_path):
    doc = _write(
        tmp_path,
        "refs.bib",
        "@article{x,\n"
        "  title = {Caf\\'e {C}ulture \\& \\emph{Typing}},\n"
        '  author = {M\\"uller, Hans},\n'
        "  abstract = {100\\% practice -- daily.},\n"
        "}\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "Café Culture & Typing\nHans Müller\n100% practice – daily.\n"
    )


def test_bib_string_macro_and_concat(tmp_path):
    doc = _write(
        tmp_path,
        "refs.bib",
        "@string{jmlr = {Journal of Machine Learning}}\n"
        "@article{x, title = {A Title}, journal = jmlr # { Research}}\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "A Title\nJournal of Machine Learning Research\n"
    )


def test_bib_editor_only_without_author_and_corporate(tmp_path):
    doc = _write(
        tmp_path,
        "refs.bib",
        "@book{a, title = {Handbook}, editor = {Doe, Jane},"
        " publisher = {Academic Press}}\n"
        "@misc{b, title = {Annual Report},"
        " author = {{Barnes and Noble}}}\n"
        "@article{c, title = {Many Hands},"
        " author = {Smith, John and others}}\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "Handbook\nJane Doe\nAcademic Press\n"
        "Annual Report\nBarnes and Noble\n"
        "Many Hands\nJohn Smith、等\n"
    )


def test_bib_quoted_paren_and_comment_forms(tmp_path):
    doc = _write(
        tmp_path,
        "refs.bib",
        "% leading comment\n"
        "@comment{not an entry, title = {Hidden}}\n"
        '@inproceedings(x, title = "Quoted {T}itle",'
        " booktitle = {Proceedings of Typing})\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "Quoted Title\nProceedings of Typing\n"
    )


def test_ris_fields_continuation_and_keywords(tmp_path):
    doc = _write(
        tmp_path,
        "refs.ris",
        "TY  - JOUR\n"
        "TI  - RIS Title Here\n"
        "AU  - Zhang, San\n"
        "AU  - Li, Si\n"
        "JO  - Some Journal\n"
        "AB  - Abstract first part\n"
        "  continues here.\n"
        "KW  - alpha\n"
        "KW  - beta\n"
        "DO  - 10.1000/xyz\n"
        "ER  - \n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "RIS Title Here\nSan Zhang, Si Li\nSome Journal\n"
        "Abstract first part continues here.\nalpha, beta\n"
    )


def test_nbib_same_as_ris_and_repeated_source_deduped(tmp_path):
    record = "TY  - JOUR\nTI  - {title}\nJO  - Same Journal\nAB  - {abstract}\nER  - \n"
    doc = _write(
        tmp_path,
        "pubmed.nbib",
        record.format(title="First Paper", abstract="One.")
        + record.format(title="Second Paper", abstract="Two."),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "First Paper\nSame Journal\nOne.\nSecond Paper\nTwo.\n"
    )


def test_bib_gbk_bytes(tmp_path):
    doc = tmp_path / "refs.bib"
    doc.write_bytes(
        "@article{x, title = {中文打字研究}, author = {张三 and 李四}}".encode("gbk")
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "中文打字研究\n张三、李四\n"
    )


def test_not_bibliography_returns_empty(tmp_path):
    plain_bib = _write(tmp_path, "plain.bib", "只是普通文本\n没有条目\n")
    string_only = _write(tmp_path, "macro.bib", "@string{x = {Journal}}\n")
    plain_ris = _write(tmp_path, "plain.ris", "只是普通文本\n")
    for doc in (plain_bib, string_only, plain_ris):
        assert classify_import_urls([doc.as_uri()]) == []


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write(folder, "b.bib", "@article{x, title = {乙}}\n")
    (folder / "c.ris").write_text("不是文献库", encoding="utf-8")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_bad_empty_missing_return_empty(tmp_path):
    empty = _write(tmp_path, "empty.bib", "")
    assert classify_import_urls([empty.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.ris").as_uri()]) == []


def test_folder_plus_same_bib_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "refs.bib", "@article{x, title = {正文}}\n")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["refs.txt"])]


def test_bib_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("inner.bib", "@article{x, title = {正文}}\n")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_bib_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.bib", "@article{x, title = {正文}}\n")
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".bib/.ris/.nbib" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.ris", "不是文献库")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "文献库里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个文献库文件" in decision.stderr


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


def test_text_dialog_bib_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.bib", "@article{x, title = {正文}}\n")
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.bib *.ris *.nbib" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选文献库不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_ris(tmp_path):
    doc = _write(tmp_path, "a.ris", "TY  - JOUR\nTI  - 正文\nER  - \n")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
