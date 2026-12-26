""".xliff/.xlf/.sdlxliff/.tmx 翻译文件抽句对导入（ADR-900）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook/网页存档/笔记本/大纲/gettext 翻
译文件/文献库/日历名片/标记文本/剧本/MIDI/
OFD/MOBI 全认，唯独 XLIFF/TMX 句对容器全路
不认；翻译工具与本地化工程导出的句对是现成
跟打材料，改扩展名当 txt 会把 XML 标签一起
打。改：分类单点按 trans-unit/segment/tu 抽
原文与译文为单个纯文本 .txt 进同一缓存与文
本预览队列，顶层拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；坏文件/无句子走既
有空包承接面，压缩包内成员不递归。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


def _write(tmp_path, name, body):
    doc = tmp_path / name
    if isinstance(body, bytes):
        doc.write_bytes(body)
    else:
        doc.write_text(body, encoding="utf-8")
    return doc


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _only_text(groups):
    assert len(groups) == 1
    kind, urls = groups[0]
    assert kind == "text"
    assert len(urls) == 1
    return Path(file_url_to_path(urls[0])).read_text(encoding="utf-8")


_XLIFF12 = """<?xml version="1.0" encoding="UTF-8"?>
<xliff version="1.2" xmlns="urn:oasis:names:tc:xliff:document:1.2">
 <file source-language="en" target-language="zh" datatype="plaintext">
  <header><tool tool-id="x" tool-name="不进"/></header>
  <body>
   <group id="g1">
    <trans-unit id="1">
     <source>Hello <g id="1">world</g><x id="2"/></source>
     <target>你好，世界</target>
     <note>注释不进</note>
     <alt-trans><source>备选原文不进</source><target>备选译文不进</target></alt-trans>
    </trans-unit>
   </group>
   <trans-unit id="2"><source>Untranslated line</source><target/></trans-unit>
   <trans-unit id="3"><source>Hello world</source><target>Hello world</target></trans-unit>
  </body>
 </file>
</xliff>
"""


def test_xliff12_source_target_pairs(tmp_path):
    doc = _write(tmp_path, "a.xliff", _XLIFF12)
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "Hello world\n你好，世界\nUntranslated line\n"
    )


def test_xliff12_seg_source_fallback_and_mrk(tmp_path):
    doc = _write(
        tmp_path,
        "a.xlf",
        """<?xml version="1.0"?>
<xliff version="1.2"><file><body>
<trans-unit id="1">
 <seg-source><mrk mtype="seg" mid="0">First part.</mrk> <mrk mtype="seg" mid="1">Second part.</mrk></seg-source>
 <target><mrk mtype="seg" mid="0">第一部分。</mrk> <mrk mtype="seg" mid="1">第二部分。</mrk></target>
</trans-unit>
</body></file></xliff>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "First part. Second part.\n第一部分。 第二部分。\n"
    )


def test_xliff20_segments_ignorable_skipped(tmp_path):
    doc = _write(
        tmp_path,
        "a.xliff",
        """<?xml version="1.0"?>
<xliff version="2.0" xmlns="urn:oasis:names:tc:xliff:document:2.0" srcLang="en" trgLang="zh">
 <file id="f1">
  <unit id="u1">
   <notes><note>注释不进</note></notes>
   <segment>
    <source>Click <pc id="1">here</pc><ph id="2" equivText="[br]"/> now</source>
    <target>现在点<pc id="1">这里</pc></target>
   </segment>
   <ignorable><source>   </source><target>   </target></ignorable>
  </unit>
 </file>
</xliff>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "Click here now\n现在点这里\n"
    )


def test_sdlxliff_namespace_and_code_tags(tmp_path):
    doc = _write(
        tmp_path,
        "a.sdlxliff",
        """<?xml version="1.0" encoding="UTF-8"?>
<xliff version="1.2" xmlns:sdl="http://sdl.com/FileTypes/SdlXliff/1.0">
 <file source-language="en-US" target-language="zh-CN">
  <header><sdl:seg-defs><sdl:seg id="1" conf="Translated"/></sdl:seg-defs></header>
  <body>
   <trans-unit id="1">
    <source>Open <ph id="1">&lt;b&gt;</ph>the file</source>
    <target>打开<ph id="1">&lt;b&gt;</ph>文件</target>
   </trans-unit>
  </body>
 </file>
</xliff>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "Open the file\n打开文件\n"
    )


def test_tmx_pairs_inline_and_notes(tmp_path):
    doc = _write(
        tmp_path,
        "a.tmx",
        """<?xml version="1.0" encoding="UTF-8"?>
<tmx version="1.4">
 <header srclang="en" adminlang="en"/>
 <body>
  <tu tuid="1">
   <note>注释不进</note>
   <prop type="x-Context">上下文不进</prop>
   <tuv xml:lang="en"><seg>Press <bpt i="1">&lt;b&gt;</bpt><hi>Save</hi><ept i="1">&lt;/b&gt;</ept>.</seg></tuv>
   <tuv xml:lang="zh-CN"><seg>按「保存」。</seg></tuv>
   <tuv xml:lang="ja"><seg>「保存」を押す。</seg></tuv>
  </tu>
  <tu tuid="2">
   <tuv xml:lang="en"><seg>Press Save.</seg></tuv>
   <tuv xml:lang="zh-CN"><seg>按「保存」。</seg></tuv>
  </tu>
 </body>
</tmx>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "Press Save.\n按「保存」。\n「保存」を押す。\n"
    )


def test_root_mismatch_and_fake_files_return_empty(tmp_path):
    # 根与后缀对不上不冒充：tmx 根改名 .xliff、
    # xliff 根改名 .tmx、普通 XML、纯文本都回空。
    tmx_as_xliff = _write(
        tmp_path,
        "a.xliff",
        '<tmx version="1.4"><body><tu><tuv xml:lang="en">'
        "<seg>Hello</seg></tuv></tu></body></tmx>",
    )
    xliff_as_tmx = _write(
        tmp_path,
        "b.tmx",
        '<xliff version="1.2"><file><body><trans-unit id="1">'
        "<source>Hello</source></trans-unit></body></file></xliff>",
    )
    plain_xml = _write(tmp_path, "c.xlf", "<root><source>Hello</source></root>")
    plain_text = _write(tmp_path, "d.tmx", "Hello world")
    broken = _write(tmp_path, "e.xliff", "<xliff><file><body><trans-unit")
    missing = tmp_path / "gone.xliff"
    for doc in (tmx_as_xliff, xliff_as_tmx, plain_xml, plain_text, broken, missing):
        assert classify_import_urls([doc.as_uri()]) == [], doc.name


def test_header_only_and_entity_rejected(tmp_path):
    header_only = _write(
        tmp_path,
        "a.xliff",
        '<?xml version="1.0"?><xliff version="1.2"><file>'
        '<header><tool tool-name="x"/></header><body/></file></xliff>',
    )
    entity = _write(
        tmp_path,
        "b.xliff",
        '<?xml version="1.0"?><!DOCTYPE xliff [<!ENTITY x "膨胀">]>'
        '<xliff version="1.2"><file><body><trans-unit id="1">'
        "<source>&x;</source></trans-unit></body></file></xliff>",
    )
    assert classify_import_urls([header_only.as_uri()]) == []
    assert classify_import_urls([entity.as_uri()]) == []


def test_gbk_encoding_declaration_fallback(tmp_path):
    body = (
        '<?xml version="1.0" encoding="gbk"?>'
        '<xliff version="1.2"><file><body><trans-unit id="1">'
        "<source>中文原文</source><target>中文译文</target>"
        "</trans-unit></body></file></xliff>"
    )
    doc = _write(tmp_path, "a.xliff", body.encode("gbk"))
    assert _only_text(classify_import_urls([doc.as_uri()])) == "中文原文\n中文译文\n"


def test_uppercase_suffix_and_multiline_sentence(tmp_path):
    doc = _write(
        tmp_path,
        "A.XLIFF",
        '<xliff version="1.2"><file><body><trans-unit id="1">'
        "<source>第一行\n第二行</source><target>译文</target>"
        "</trans-unit></body></file></xliff>",
    )
    # 句内换行被排版空白折叠成空格，一句一行。
    assert _only_text(classify_import_urls([doc.as_uri()])) == "第一行 第二行\n译文\n"


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write(folder, "b.xliff", _XLIFF12)
    _write(folder, "c.tmx", "junk")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_folder_plus_same_xliff_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "book.xliff", _XLIFF12)
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["book.txt"])]


def test_xliff_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path, "inner.xliff", _XLIFF12)
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.xliff")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_xliff_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.xliff", _XLIFF12)
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".xliff" in usage_text("0.0.0")
    assert ".tmx" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.tmx", "junk")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "翻译文件里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个XLIFF/TMX 翻译文件" in decision.stderr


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


def test_text_dialog_xliff_expands_and_filter_lists_it(tmp_path):
    doc = _write(
        tmp_path,
        "a.tmx",
        '<tmx version="1.4"><body><tu>'
        '<tuv xml:lang="en"><seg>Hello</seg></tuv>'
        '<tuv xml:lang="zh"><seg>你好</seg></tuv></tu></body></tmx>',
    )
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.xliff" in _FakeFileDialog.filters[0]
    assert "*.sdlxliff" in _FakeFileDialog.filters[0]
    assert "*.tmx" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    # 字体对话框选翻译文件不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_xliff(tmp_path):
    doc = _write(tmp_path, "a.xlf", _XLIFF12)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
