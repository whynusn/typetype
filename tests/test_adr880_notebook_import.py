""".ipynb 笔记本抽单元正文导入（ADR-880）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook/网页存档全认，唯独 .ipynb 全路不
认；改扩展名当 txt 会把 JSON 结构与 base64 图
片输出一起打。改：分类单点只抽 markdown/
code/raw 单元源码与文本输出为单个纯文本 .txt
进同一缓存与文本预览队列，顶层拖放/粘贴/命
令行/转发、文本对话框、文件夹内成员都认；
无正文走既有空包承接面，压缩包内成员不递归。
"""

import json
import zipfile
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import unquote

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls


def _notebook(cells, metadata=None, nbformat=4):
    return json.dumps(
        {
            "cells": cells,
            "metadata": metadata or {},
            "nbformat": nbformat,
            "nbformat_minor": 5,
        },
        ensure_ascii=False,
    )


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


def test_markdown_code_raw_cells_in_order_indent_kept(tmp_path):
    doc = _write(
        tmp_path,
        "lesson.ipynb",
        _notebook(
            [
                {
                    "cell_type": "markdown",
                    "source": ["# 第一课\n", "\n", "正文一行。\n"],
                },
                {
                    "cell_type": "code",
                    "source": "def f():\n    return 1  \n",
                    "outputs": [],
                },
                {"cell_type": "raw", "source": "原始行"},
            ]
        ),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "# 第一课\n正文一行。\ndef f():\n    return 1\n原始行\n"
    )


def test_text_outputs_in_image_html_outputs_out(tmp_path):
    doc = _write(
        tmp_path,
        "out.ipynb",
        _notebook(
            [
                {
                    "cell_type": "code",
                    "source": "print(1)",
                    "outputs": [
                        {
                            "output_type": "stream",
                            "name": "stdout",
                            "text": ["结果 1\n"],
                        },
                        {
                            "output_type": "execute_result",
                            "data": {
                                "text/plain": ["'值'"],
                                "text/html": "<b>值</b>",
                                "image/png": "iVBORw0KGgo=",
                            },
                        },
                        {
                            "output_type": "display_data",
                            "data": {"image/png": "iVBORw0KGgo="},
                        },
                    ],
                }
            ]
        ),
    )
    text = _only_text(classify_import_urls([doc.as_uri()]))
    assert text == "print(1)\n结果 1\n'值'\n"
    assert "iVBOR" not in text
    assert "<b>" not in text


def test_error_output_ename_evalue_only_ansi_stripped(tmp_path):
    doc = _write(
        tmp_path,
        "err.ipynb",
        _notebook(
            [
                {
                    "cell_type": "code",
                    "source": "1/0",
                    "outputs": [
                        {
                            "output_type": "error",
                            "ename": "ZeroDivisionError",
                            "evalue": "division by zero",
                            "traceback": ["\x1b[31mTraceback 噪声\x1b[0m"],
                        },
                        {
                            "output_type": "stream",
                            "name": "stderr",
                            "text": "\x1b[33m警告一行\x1b[0m\n",
                        },
                    ],
                }
            ]
        ),
    )
    text = _only_text(classify_import_urls([doc.as_uri()]))
    assert text == "1/0\nZeroDivisionError: division by zero\n警告一行\n"
    assert "\x1b" not in text
    assert "Traceback" not in text


def test_markdown_attachments_and_metadata_out(tmp_path):
    doc = _write(
        tmp_path,
        "attach.ipynb",
        _notebook(
            [
                {
                    "cell_type": "markdown",
                    "source": "看图说话。",
                    "attachments": {"图.png": {"image/png": "iVBORw0KGgo="}},
                }
            ],
            metadata={
                "kernelspec": {"name": "python3"},
                "language_info": {"name": "python"},
            },
        ),
    )
    text = _only_text(classify_import_urls([doc.as_uri()]))
    assert text == "看图说话。\n"
    assert "iVBOR" not in text
    assert "python3" not in text


def test_metadata_title_first_line_deduped(tmp_path):
    doc = _write(
        tmp_path,
        "titled.ipynb",
        _notebook(
            [{"cell_type": "markdown", "source": "正文。"}],
            metadata={"title": "课程笔记本"},
        ),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "课程笔记本\n正文。\n"

    same = _write(
        tmp_path,
        "same.ipynb",
        _notebook(
            [{"cell_type": "markdown", "source": "课程笔记本\n正文。"}],
            metadata={"title": "课程笔记本"},
        ),
    )
    assert _only_text(classify_import_urls([same.as_uri()])) == "课程笔记本\n正文。\n"


def test_nbformat3_worksheets_heading_input_pyout(tmp_path):
    doc = _write(
        tmp_path,
        "old.ipynb",
        json.dumps(
            {
                "worksheets": [
                    {
                        "cells": [
                            {"cell_type": "heading", "level": 2, "source": ["旧标题"]},
                            {
                                "cell_type": "code",
                                "input": ["x = 1"],
                                "outputs": [
                                    {"output_type": "pyout", "text": ["1"]},
                                    {
                                        "output_type": "pyerr",
                                        "ename": "NameError",
                                        "evalue": "name 'y' is not defined",
                                    },
                                ],
                            },
                            {"cell_type": "markdown", "source": "旧正文。"},
                        ]
                    }
                ],
                "metadata": {},
                "nbformat": 3,
                "nbformat_minor": 0,
            },
            ensure_ascii=False,
        ),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "## 旧标题\nx = 1\n1\nNameError: name 'y' is not defined\n旧正文。\n"
    )


def test_gbk_encoded_notebook_read(tmp_path):
    doc = tmp_path / "gbk.ipynb"
    doc.write_bytes(
        _notebook([{"cell_type": "markdown", "source": "中文正文。"}]).encode("gbk")
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "中文正文。\n"


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write(folder, "b.ipynb", _notebook([{"cell_type": "markdown", "source": "乙"}]))
    (folder / "c.ipynb").write_text("不是 JSON", encoding="utf-8")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_bad_empty_missing_return_empty(tmp_path):
    plain_json = _write(tmp_path, "plain.ipynb", '{"cells": "不是列表"}')
    no_cells = _write(tmp_path, "nocells.ipynb", '{"foo": 1}')
    empty_cells = _write(tmp_path, "empty.ipynb", _notebook([]))
    only_image = _write(
        tmp_path,
        "image.ipynb",
        _notebook(
            [
                {
                    "cell_type": "code",
                    "source": "",
                    "outputs": [
                        {"output_type": "display_data", "data": {"image/png": "iVBOR"}}
                    ],
                }
            ]
        ),
    )
    broken = _write(tmp_path, "broken.ipynb", "{未闭合")
    for doc in (plain_json, no_cells, empty_cells, only_image, broken):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.ipynb").as_uri()]) == []


def test_folder_plus_same_notebook_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(
        folder, "page.ipynb", _notebook([{"cell_type": "markdown", "source": "正文"}])
    )
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["page.txt"])]


def test_notebook_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr(
            "inner.ipynb", _notebook([{"cell_type": "markdown", "source": "正文"}])
        )
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_notebook_accepted_bad_and_cap(tmp_path):
    doc = _write(
        tmp_path, "a.ipynb", _notebook([{"cell_type": "markdown", "source": "正文"}])
    )
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".ipynb" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.ipynb", "不是笔记本")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "笔记本里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个笔记本" in decision.stderr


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


def test_text_dialog_notebook_expands_and_filter_lists_it(tmp_path):
    doc = _write(
        tmp_path, "a.ipynb", _notebook([{"cell_type": "markdown", "source": "正文"}])
    )
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.ipynb" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选笔记本不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_notebook(tmp_path):
    doc = _write(
        tmp_path, "a.ipynb", _notebook([{"cell_type": "markdown", "source": "正文"}])
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
