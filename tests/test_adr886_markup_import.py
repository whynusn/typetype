""".tex/.org/.rst/.adoc/.asciidoc 标记文本抽正文导入（ADR-886）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook/网页存档/笔记本/大纲/翻译文件/文
献库/日历名片全认，唯独标记文本全路不认
（ADR-885 盘点留的缺口）；改扩展名当 txt 会把
命令、注释、代码块与链接地址一起打。改：分类
单点只抽标题/段落/列表/表格单元格为单个纯文
本 .txt 进同一缓存与文本预览队列，顶层拖放/
粘贴/命令行/转发、文本对话框、文件夹内成员
都认；无正文走既有空包承接面，压缩包内成员
不递归。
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


def test_tex_title_sections_lists_and_commands(tmp_path):
    doc = _write(
        tmp_path,
        "paper.tex",
        "\\documentclass{article}\n"
        "\\usepackage{hyperref}\n"
        "\\title{打字练习}\n"
        "\\author{张三}\n"
        "\\begin{document}\n"
        "\\maketitle\n"
        "\\section{第一章}\n"
        "这是\\textbf{重要}的一段，见"
        "\\href{https://example.com}{链接文字}与\\cite{doe2020}。\n"
        "% 注释不进\n"
        "\\begin{itemize}\n"
        "\\item 第一项\n"
        "\\item[标签] 第二项 100\\%\n"
        "\\end{itemize}\n"
        "\\end{document}\n"
        "尾巴不进\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "打字练习\n张三\n\n第一章\n"
        "这是重要的一段，见链接文字与。\n\n"
        "第一项\n标签 第二项 100%\n"
    )


def test_tex_verbatim_math_and_tabular(tmp_path):
    doc = _write(
        tmp_path,
        "paper.tex",
        "\\begin{document}\n"
        "\\begin{verbatim}\ncode 不进\n\\end{verbatim}\n"
        "\\begin{equation}\nx^2 不进\n\\end{equation}\n"
        "\\begin{tabular}{ll}\n甲 & 乙 \\\\\n丙 & 丁 \\\\\n\\end{tabular}\n"
        "公式 $x^2+\\alpha$ 在行内。\n"
        "\\end{document}\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "甲\t乙\n丙\t丁\n公式 x^2+α 在行内。\n"
    )


def test_tex_fragment_without_document(tmp_path):
    doc = _write(tmp_path, "frag.tex", "\\section{片段}\n正文一段。\n")
    assert _only_text(classify_import_urls([doc.as_uri()])) == "片段\n正文一段。\n"


def test_org_headings_lists_table_and_blocks(tmp_path):
    doc = _write(
        tmp_path,
        "notes.org",
        "#+TITLE: 笔记标题\n"
        "#+AUTHOR: 李四\n"
        "* TODO 第一节 :work:\n"
        "SCHEDULED: <2026-12-21 Mon>\n"
        "正文 *加粗* 与 [[https://example.com][链接]]。\n"
        "- [ ] 待办项\n"
        "- 完成项\n"
        "#+BEGIN_SRC python\nprint('不进')\n#+END_SRC\n"
        "| 甲 | 乙 |\n|----+----|\n| 丙 | 丁 |\n"
        ":PROPERTIES:\n:ID: abc\n:END:\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "笔记标题\n李四\n第一节\n正文 加粗 与 链接。\n待办项\n完成项\n甲\t乙\n丙\t丁\n"
    )


def test_rst_title_directives_lists_and_literal(tmp_path):
    doc = _write(
        tmp_path,
        "doc.rst",
        "文档标题\n========\n\n"
        "第一段 **加粗** 与 `链接 <https://example.com>`_。\n\n"
        ".. note:: 注意这一句。\n\n"
        ".. image:: pic.png\n   :alt: 图片说明不进\n\n"
        "- 列表项一\n- 列表项二\n\n"
        "示例::\n\n    code 不进\n\n"
        "+----+----+\n| 甲 | 乙 |\n+----+----+\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "文档标题\n\n第一段 加粗 与 链接。\n\n"
        "注意这一句。\n\n列表项一\n列表项二\n\n示例:\n甲\t乙\n"
    )


def test_adoc_title_admonition_lists_and_table(tmp_path):
    doc = _write(
        tmp_path,
        "doc.adoc",
        "= 文档标题\n:author: 王五\n\n"
        "第一段 *加粗* 与 link:https://example.com[链接]。\n\n"
        "NOTE: 提示一句。\n\n"
        "// 注释不进\n----\ncode 不进\n----\n"
        "* 列表项\n. 编号项\n"
        "|===\n|甲 |乙\n|丙 |丁\n|===\n"
        "image::pic.png[图片]\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "文档标题\n\n第一段 加粗 与 链接。\n\n"
        "提示一句。\n\n列表项\n编号项\n甲\t乙\n丙\t丁\n"
    )


def test_asciidoc_suffix_and_gbk_bytes(tmp_path):
    doc = tmp_path / "doc.asciidoc"
    doc.write_bytes("= 中文标题\n\n正文一段。\n".encode("gbk"))
    assert (
        _only_text(classify_import_urls([doc.as_uri()])) == "中文标题\n\n正文一段。\n"
    )


def test_repeated_paragraphs_kept(tmp_path):
    doc = _write(tmp_path, "doc.rst", "重复段。\n\n重复段。\n")
    assert _only_text(classify_import_urls([doc.as_uri()])) == "重复段。\n\n重复段。\n"


def test_markup_without_prose_returns_empty(tmp_path):
    preamble = _write(
        tmp_path,
        "only.tex",
        "\\documentclass{article}\n\\usepackage{x}\n"
        "\\begin{document}\n% 只有注释\n\\end{document}\n",
    )
    directives = _write(tmp_path, "only.rst", ".. image:: pic.png\n   :alt: 说明\n")
    code_only = _write(
        tmp_path, "only.org", "#+BEGIN_SRC python\nprint(1)\n#+END_SRC\n"
    )
    for doc in (preamble, directives, code_only):
        assert classify_import_urls([doc.as_uri()]) == []


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write(folder, "b.tex", "\\section{乙}\n")
    (folder / "c.rst").write_text(".. image:: x.png\n", encoding="utf-8")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_bad_empty_missing_return_empty(tmp_path):
    empty = _write(tmp_path, "empty.tex", "")
    assert classify_import_urls([empty.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.org").as_uri()]) == []


def test_folder_plus_same_tex_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "doc.tex", "\\section{正文}\n")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["doc.txt"])]


def test_tex_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("inner.tex", "\\section{正文}\n")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_tex_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.tex", "\\section{正文}\n")
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".tex/.org/.rst/.adoc/.asciidoc" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.rst", ".. image:: x.png\n")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "标记文本里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个标记文本文件" in decision.stderr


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


def test_text_dialog_tex_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.tex", "\\section{正文}\n")
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.tex *.org *.rst *.adoc *.asciidoc" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选标记文本不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_org(tmp_path):
    doc = _write(tmp_path, "a.org", "* 正文\n")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
