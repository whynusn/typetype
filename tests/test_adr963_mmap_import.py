"""MindManager 导图导入（ADR-963）。

盘点：大纲/思维导图侧已认 XMind、
FreeMind .mm 与 OPML（ADR-882），
唯 MindManager 原生导图 .mmap 全
路不认——主题与备注只能在
MindManager 里逐个复制。格式实为
zip 包（Document.xml 是导图本体，
主题树 Text/@PlainText、Notes
XHTML 备注），.mmat 模板同容器，
.xmmap/.xmmat 是同一 XML 裸存。
改：有界解析抽主题与备注成单个
纯文本 .txt 进同一缓存与文本预览
队列，层级由缩进表达；顶层拖放/
粘贴/命令行/转发、文本对话框、
文件夹内成员都认；根形不符、没
有主题文字不认，压缩包内成员不
递归。测试数据手写包结构（与真
实文件同形，含样式/附件成员）。
"""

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


_NS = 'xmlns:ap="http://schemas.mindjet.com/MindManager/Application/2003"'
_MAP = f"""<?xml version="1.0" encoding="UTF-8"?>
<ap:Map {_NS}>
  <ap:OneTopic>
    <ap:Topic OId="1">
      <ap:Text PlainText="中心主题"><ap:Font Name="SimSun"/></ap:Text>
      <ap:Notes><ap:NotesXhtmlData>
        <html xmlns="http://www.w3.org/1999/xhtml"><body>
          <p>中心备注第一段</p>
          <ul><li>要点一</li><li>要点二</li></ul>
          <table><tr><td>甲</td><td>乙</td></tr></table>
        </body></html>
      </ap:NotesXhtmlData></ap:Notes>
      <ap:SubTopics>
        <ap:Topic OId="2">
          <ap:Text PlainText="分支一"/>
          <ap:SubTopics>
            <ap:Topic OId="3"><ap:Text PlainText="叶子"/></ap:Topic>
          </ap:SubTopics>
          <ap:CalloutTopics>
            <ap:Topic OId="4"><ap:Text PlainText="标注说明"/></ap:Topic>
          </ap:CalloutTopics>
        </ap:Topic>
        <ap:Topic OId="5"><ap:Text PlainText="分支二"/></ap:Topic>
      </ap:SubTopics>
    </ap:Topic>
  </ap:OneTopic>
  <ap:FloatingTopics>
    <ap:Topic OId="6"><ap:Text PlainText="浮动主题"/></ap:Topic>
  </ap:FloatingTopics>
  <ap:Relationships>
    <ap:Relationship OId="7">
      <ap:Text PlainText="依赖关系"/>
      <ap:CalloutTopics>
        <ap:Topic OId="8"><ap:Text PlainText="关系标注"/></ap:Topic>
      </ap:CalloutTopics>
    </ap:Relationship>
  </ap:Relationships>
  <ap:Styles><ap:Style><ap:Topic><ap:Text PlainText="样式秘密"/></ap:Topic></ap:Style></ap:Styles>
</ap:Map>
"""
_EXPECTED = [
    "中心主题",
    "  中心备注第一段",
    "  要点一",
    "  要点二",
    "  甲\t乙",
    "  分支一",
    "    叶子",
    "    标注说明",
    "  分支二",
    "浮动主题",
    "依赖关系",
    "  关系标注",
]


def _write_package(path, document=_MAP, extra=()):
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr("Document.xml", document)
        bundle.writestr("Preview.png", b"\x89PNG")
        for name, data in extra:
            bundle.writestr(name, data)
    return path


def test_mmap_topics_notes_and_hierarchy(tmp_path):
    # 中心/子/标注/浮动主题缩进层级，
    # 备注缩进一层跟随，关系标签与标
    # 注殿后；样式子树不进正文。
    path = _write_package(tmp_path / "plan.mmap")
    assert _lines(path) == _EXPECTED


def test_mmat_template_and_uppercase_suffix(tmp_path):
    path = _write_package(tmp_path / "TEMPLATE.MMAT")
    assert _lines(path) == _EXPECTED
    path = _write_package(tmp_path / "PLAN.MMAP")
    assert _lines(path) == _EXPECTED


def test_xmmap_plain_xml_form(tmp_path):
    # .xmmap/.xmmat 是同一 XML 裸存，
    # 与 zip 包同口径。
    path = tmp_path / "plan.xmmap"
    path.write_text(_MAP, encoding="utf-8")
    assert _lines(path) == _EXPECTED
    path = tmp_path / "plan.xmmat"
    path.write_text(_MAP, encoding="utf-8")
    assert _lines(path) == _EXPECTED


def test_notes_plain_and_escaped_forms(tmp_path):
    document = f"""<ap:Map {_NS}><ap:OneTopic><ap:Topic>
      <ap:Text PlainText="主题"/>
      <ap:Notes>纯文本备注
第二行</ap:Notes>
      <ap:SubTopics><ap:Topic>
        <ap:Text PlainText="子主题"/>
        <ap:Notes>&lt;p&gt;转义备注&lt;/p&gt;</ap:Notes>
      </ap:Topic></ap:SubTopics>
    </ap:Topic></ap:OneTopic></ap:Map>"""
    path = _write_package(tmp_path / "notes.mmap", document)
    assert _lines(path) == [
        "主题",
        "  纯文本备注",
        "  第二行",
        "  子主题",
        "    转义备注",
    ]


def test_duplicate_topic_text_not_deduped(tmp_path):
    document = f"""<ap:Map {_NS}><ap:OneTopic><ap:Topic>
      <ap:Text PlainText="重复"/>
      <ap:SubTopics>
        <ap:Topic><ap:Text PlainText="重复"/></ap:Topic>
        <ap:Topic><ap:Text PlainText="重复"/></ap:Topic>
      </ap:SubTopics>
    </ap:Topic></ap:OneTopic></ap:Map>"""
    path = _write_package(tmp_path / "dup.mmap", document)
    assert _lines(path) == ["重复", "  重复", "  重复"]


def test_garbage_and_wrong_shape_rejected(tmp_path):
    bad = tmp_path / "bad.mmap"
    bad.write_text("不是导图", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    # zip 包里没有 Document.xml：改后
    # 缀的压缩包不冒充导图。
    no_doc = tmp_path / "nodoc.mmap"
    with zipfile.ZipFile(no_doc, "w") as bundle:
        bundle.writestr("readme.txt", "正文")
    assert classify_import_urls([no_doc.as_uri()]) == []

    # 根不是 Map / 无 Mindjet 命名空间
    # 且无中心主题：不认。
    wrong = _write_package(
        tmp_path / "wrong.mmap", "<Map><Topic><Text PlainText='x'/></Topic></Map>"
    )
    assert classify_import_urls([wrong.as_uri()]) == []

    empty = tmp_path / "empty.xmmap"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_no_topic_text_rejected(tmp_path):
    # 只有样式/空主题：没有主题文字
    # 与备注不认。
    document = f"""<ap:Map {_NS}><ap:OneTopic><ap:Topic>
      <ap:Text PlainText=""/>
    </ap:Topic></ap:OneTopic>
    <ap:Styles><ap:Style><ap:Topic>
      <ap:Text PlainText="样式秘密"/>
    </ap:Topic></ap:Style></ap:Styles></ap:Map>"""
    path = _write_package(tmp_path / "empty.mmap", document)
    assert classify_import_urls([path.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_package(folder / "2.mmap")
    (folder / "3.mmap").write_text("不是导图", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_mmap_inside_archive_not_recursive(tmp_path):
    inner = _write_package(tmp_path / "a.mmap")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.mmap")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_mmap_accepted_bad_and_cap(tmp_path):
    path = _write_package(tmp_path / "plan.mmap")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "MindManager 导图 .mmap/.mmat/.xmmap/.xmmat" in usage_text("0.0.0")

    plain = tmp_path / "plan.xmmap"
    plain.write_text(_MAP, encoding="utf-8")
    decision = evaluate_cli_args([str(plain)], "0.0.0")
    assert decision.exit_code is None

    bad = tmp_path / "bad.mmap"
    bad.write_text("不是导图", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "MindManager 导图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个MindManager 导图" in decision.stderr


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


def test_text_dialog_mmap_expands_and_filter_lists_it(tmp_path):
    path = _write_package(tmp_path / "plan.mmap")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.ai *.ait *.mmap *.mmat *.xmmap *.xmmat" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["plan.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_mmap(tmp_path):
    path = _write_package(tmp_path / "plan.mmap")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
