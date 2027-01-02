"""白板文字导入（ADR-924）。

盘点：图表认标签、设计稿认界面文字，唯白
板文件本身全路不认——Obsidian Canvas/
tldraw 里的文字卡片只能逐张复制。改：有界
解析抽文字（分组/页面/画框名作小节行、卡
片文字为正文；路径/URL/资产数据不进正文）
为单个纯文本 .txt 进同一缓存与文本预览队
列，顶层拖放/粘贴/命令行/转发、文本对话
框、文件夹内成员都认；无文字走既有空包承
接面，压缩包内成员不递归。
"""

import json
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
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    return path


def _lines(tmp_path, name, content):
    doc = _write(tmp_path, name, content)
    groups = classify_import_urls([doc.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return _read(groups[0][1][0]).splitlines()


def _canvas():
    return json.dumps(
        {
            "nodes": [
                {"id": "g1", "type": "group", "label": "读书笔记"},
                {
                    "id": "t1",
                    "type": "text",
                    "text": "# 第一章\n核心观点是布局自己会说话",
                },
                {"id": "f1", "type": "file", "file": "笔记/第二章.md"},
                {"id": "l1", "type": "link", "url": "https://example.com/a"},
                {"id": "g2", "type": "group", "label": "Group 2"},
                {"id": "t2", "type": "text", "text": "核心观点是布局自己会说话"},
            ],
            "edges": [
                {"id": "e1", "fromNode": "t1", "toNode": "f1", "label": "引出下文"},
                {"id": "e2", "fromNode": "t1", "toNode": "l1"},
            ],
        },
        ensure_ascii=False,
    )


def test_canvas_text_group_and_edge_label(tmp_path):
    assert _lines(tmp_path, "a.canvas", _canvas()) == [
        "读书笔记",
        "# 第一章",
        "核心观点是布局自己会说话",
        "引出下文",
    ]


def _tldr():
    return json.dumps(
        {
            "tldrawFileFormatVersion": 1,
            "records": [
                {"id": "page:1", "typeName": "page", "name": "项目规划"},
                {
                    "id": "shape:f1",
                    "typeName": "shape",
                    "type": "frame",
                    "parentId": "page:1",
                    "props": {"name": "第一阶段"},
                },
                {
                    "id": "shape:t1",
                    "typeName": "shape",
                    "type": "note",
                    "parentId": "shape:f1",
                    "props": {
                        "richText": {
                            "type": "doc",
                            "content": [
                                {
                                    "type": "paragraph",
                                    "content": [
                                        {"type": "text", "text": "先确认功能"},
                                        {"type": "hardBreak"},
                                        {"type": "text", "text": "再优化界面"},
                                    ],
                                },
                                {
                                    "type": "paragraph",
                                    "content": [
                                        {"type": "text", "text": "最后优化交互"}
                                    ],
                                },
                            ],
                        }
                    },
                },
                {
                    "id": "shape:t2",
                    "typeName": "shape",
                    "type": "text",
                    "parentId": "page:1",
                    "props": {"text": "旧形文字照进"},
                },
                {
                    "id": "asset:1",
                    "typeName": "asset",
                    "type": "image",
                    "props": {"src": "data:image/png;base64,AAAA"},
                },
                {"id": "page:2", "typeName": "page", "name": "Page 2"},
                {
                    "id": "shape:t3",
                    "typeName": "shape",
                    "type": "geo",
                    "parentId": "page:2",
                    "props": {"text": "第二页的卡片"},
                },
            ],
        },
        ensure_ascii=False,
    )


def test_tldr_page_frame_rich_and_plain_text(tmp_path):
    assert _lines(tmp_path, "a.tldr", _tldr()) == [
        "项目规划",
        "第一阶段",
        "先确认功能",
        "再优化界面",
        "最后优化交互",
        "旧形文字照进",
        "第二页的卡片",
    ]


def test_tldr_store_snapshot_form(tmp_path):
    content = json.dumps(
        {
            "store": {
                "shape:t1": {
                    "id": "shape:t1",
                    "typeName": "shape",
                    "type": "note",
                    "parentId": "page:1",
                    "props": {"text": "快照形卡片"},
                }
            },
            "schema": {"schemaVersion": 2},
        },
        ensure_ascii=False,
    )
    assert _lines(tmp_path, "a.tldr", content) == ["快照形卡片"]


def test_headings_only_and_renamed_json_return_empty(tmp_path):
    headings = _write(
        tmp_path,
        "a.canvas",
        json.dumps(
            {
                "nodes": [
                    {"id": "g1", "type": "group", "label": "只有分组名"},
                    {"id": "f1", "type": "file", "file": "a.md"},
                ],
                "edges": [],
            }
        ),
    )
    assert classify_import_urls([headings.as_uri()]) == []
    renamed = _write(tmp_path, "b.canvas", '{"title": "普通 JSON"}')
    assert classify_import_urls([renamed.as_uri()]) == []
    renamed_tldr = _write(tmp_path, "b.tldr", '{"nodes": []}')
    assert classify_import_urls([renamed_tldr.as_uri()]) == []
    bad = _write(tmp_path, "bad.tldr", "not json")
    assert classify_import_urls([bad.as_uri()]) == []
    empty = _write(tmp_path, "empty.canvas", '{"nodes": [], "edges": []}')
    assert classify_import_urls([empty.as_uri()]) == []


def test_board_uppercase_suffix(tmp_path):
    assert _lines(tmp_path, "A.CANVAS", _canvas())[0] == "读书笔记"
    assert _lines(tmp_path, "A.TLDR", _tldr())[0] == "项目规划"


def test_board_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "boards"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    (folder / "2.canvas").write_text(_canvas(), encoding="utf-8")
    (folder / "3.tldr").write_text("not json", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_folder_plus_same_board_dedupes(tmp_path):
    folder = tmp_path / "boards"
    folder.mkdir()
    doc = folder / "a.tldr"
    doc.write_text(_tldr(), encoding="utf-8")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["a.txt"])]


def test_board_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.canvas", _canvas())
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_board_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.canvas", _canvas())
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert "白板" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.tldr", '{"records": []}')
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "白板里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个白板文件" in decision.stderr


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


def test_text_dialog_board_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.tldr", _tldr())
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for suffix in ("*.canvas", "*.tldr"):
        assert suffix in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_board(tmp_path):
    doc = _write(tmp_path, "a.canvas", _canvas())
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
