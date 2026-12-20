""".xmind/.mm/.opml 大纲/思维导图抽节点文字导入（ADR-882）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook/网页存档/笔记本全认，唯独思维导图
与大纲全路不认；改扩展名当 txt 会把 JSON/XML
结构与样式一起打。改：分类单点只抽节点标题
（层级缩进）与备注/标签为单个纯文本 .txt 进
同一缓存与文本预览队列，顶层拖放/粘贴/命令
行/转发、文本对话框、文件夹内成员都认；无节
点文字走既有空包承接面，压缩包内成员不递归。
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


def _write(tmp_path, name, text):
    doc = tmp_path / name
    doc.write_text(text, encoding="utf-8")
    return doc


def _xmind_json(tmp_path, name, sheets):
    doc = tmp_path / name
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr("content.json", json.dumps(sheets, ensure_ascii=False))
        bundle.writestr("manifest.json", "{}")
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


def test_xmind_json_hierarchy_labels_notes_detached(tmp_path):
    doc = _xmind_json(
        tmp_path,
        "book.xmind",
        [
            {
                "title": "画布 1",
                "rootTopic": {
                    "title": "根主题",
                    "labels": ["重点", "必背"],
                    "notes": {"plain": {"content": "根备注\n第二行"}},
                    "children": {
                        "attached": [
                            {
                                "title": "子一",
                                "children": {
                                    "attached": [{"title": "孙"}],
                                    "summary": [{"title": "概要复述"}],
                                },
                            },
                            {"title": "子二"},
                        ],
                        "detached": [{"title": "浮动主题"}],
                    },
                },
            }
        ],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "根主题（重点、必背）\n  根备注\n  第二行\n  子一\n    孙\n  子二\n  浮动主题\n"
    )


def test_xmind_multi_sheet_titles_kept(tmp_path):
    doc = _xmind_json(
        tmp_path,
        "multi.xmind",
        [
            {"title": "第一张", "rootTopic": {"title": "甲根"}},
            {"title": "第二张", "rootTopic": {"title": "乙根"}},
        ],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "第一张\n  甲根\n第二张\n  乙根\n"
    )


def test_xmind_legacy_xml_notes_labels_detached(tmp_path):
    doc = tmp_path / "old.xmind"
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<xmap-content xmlns="urn:xmind:xmap:xmlns:content:2.0">'
        "<sheet><title>画布 1</title>"
        "<topic><title>根</title>"
        "<notes><plain>旧备注</plain></notes>"
        "<labels><label>标记</label></labels>"
        "<children>"
        '<topics type="attached"><topic><title>子</title></topic></topics>'
        '<topics type="detached"><topic><title>浮动</title></topic></topics>'
        "</children></topic></sheet></xmap-content>"
    )
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr("content.xml", content)
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "根（标记）\n  旧备注\n  子\n  浮动\n"
    )


def test_xmind_not_xmind_returns_empty(tmp_path):
    plain_zip = tmp_path / "plain.xmind"
    with zipfile.ZipFile(plain_zip, "w") as bundle:
        bundle.writestr("a.txt", "甲")
    wrong_json = _xmind_json(tmp_path, "wrong.xmind", [{"foo": 1}])
    not_zip = _write(tmp_path, "broken.xmind", "不是 zip")
    for doc in (plain_zip, wrong_json, not_zip):
        assert classify_import_urls([doc.as_uri()]) == []


def test_mm_text_richcontent_note_folded_kept(tmp_path):
    doc = _write(
        tmp_path,
        "notes.mm",
        '<map version="1.0.1"><node TEXT="根">'
        '<node TEXT="子" FOLDED="true"><icon BUILTIN="yes"/>'
        '<node TEXT="孙"/></node>'
        '<node><richcontent TYPE="NODE"><html><body>'
        "<p>富文本节点</p></body></html></richcontent>"
        '<richcontent TYPE="NOTE"><html><body>'
        "<p>备注行</p></body></html></richcontent></node>"
        "</node></map>",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "根\n  子\n    孙\n  富文本节点\n    备注行\n"
    )


def test_mm_gbk_encoding_declaration_read(tmp_path):
    doc = tmp_path / "gbk.mm"
    doc.write_bytes(
        (
            '<?xml version="1.0" encoding="GBK"?>'
            '<map><node TEXT="中文根"><node TEXT="中文子"/></node></map>'
        ).encode("gbk")
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "中文根\n  中文子\n"


def test_mm_not_map_and_entity_return_empty(tmp_path):
    not_map = _write(tmp_path, "page.mm", "<html><body>正文</body></html>")
    entity = _write(
        tmp_path,
        "entity.mm",
        '<?xml version="1.0"?><!DOCTYPE map [<!ENTITY x "膨胀">]>'
        '<map><node TEXT="&x;"/></map>',
    )
    for doc in (not_map, entity):
        assert classify_import_urls([doc.as_uri()]) == []


def test_opml_head_title_note_hierarchy(tmp_path):
    doc = _write(
        tmp_path,
        "book.opml",
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<opml version="2.0"><head><title>读书大纲</title></head><body>'
        '<outline text="第一章" _note="章备注">'
        '<outline text="第一节"/></outline>'
        '<outline text="第二章"/></body></opml>',
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "读书大纲\n  第一章\n    章备注\n    第一节\n  第二章\n"
    )


def test_opml_subscription_titles_only(tmp_path):
    doc = _write(
        tmp_path,
        "feeds.opml",
        '<opml version="1.0"><head><title>订阅清单</title></head><body>'
        '<outline text="博客甲" xmlUrl="https://example.com/a.xml"/>'
        '<outline title="博客乙" xmlUrl="https://example.com/b.xml"/>'
        "</body></opml>",
    )
    text = _only_text(classify_import_urls([doc.as_uri()]))
    assert "博客甲" in text
    assert "博客乙" in text
    assert "example.com" not in text


def test_opml_not_opml_returns_empty(tmp_path):
    not_opml = _write(tmp_path, "page.opml", "<html><body>正文</body></html>")
    no_outline = _write(
        tmp_path, "empty.opml", "<opml><head><title>空</title></head><body/></opml>"
    )
    for doc in (not_opml, no_outline):
        assert classify_import_urls([doc.as_uri()]) == []


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write(folder, "b.opml", '<opml><body><outline text="乙"/></body></opml>')
    (folder / "c.mm").write_text("不是 XML", encoding="utf-8")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_bad_empty_missing_return_empty(tmp_path):
    empty_mm = _write(tmp_path, "empty.mm", "<map><node/></map>")
    broken = _write(tmp_path, "broken.opml", "<opml><body>")
    for doc in (empty_mm, broken):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.xmind").as_uri()]) == []


def test_folder_plus_same_outline_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(
        folder, "page.opml", '<opml><body><outline text="正文"/></body></opml>'
    )
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["page.txt"])]


def test_outline_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr(
            "inner.opml", '<opml><body><outline text="正文"/></body></opml>'
        )
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_outline_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.opml", '<opml><body><outline text="正文"/></body></opml>')
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".xmind/.mm/.opml" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.mm", "不是导图")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "大纲/思维导图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个大纲/思维导图文件" in decision.stderr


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


def test_text_dialog_outline_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.opml", '<opml><body><outline text="正文"/></body></opml>')
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.xmind *.mm *.opml" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选大纲不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_outline(tmp_path):
    doc = _write(tmp_path, "a.mm", '<map><node TEXT="正文"/></map>')
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
