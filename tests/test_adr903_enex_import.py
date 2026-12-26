""".enex 笔记导出抽标题与正文导入（ADR-903）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页/RTF/PDF/字幕/歌词/表格/
邮件/FictionBook/网页存档/笔记本/大纲/gettext
翻译文件/文献库/日历名片/标记文本/剧本/MIDI/
OFD/MOBI/XLIFF·TMX/RSS·Atom·RDF 订阅源全认，
唯独 Evernote/印象笔记导出的 .enex 全路不认；
笔记本导出装的是现成笔记标题与正文，改扩展名
当 txt 会把 XML 标签、附件 base64 与元数据一
起打。改：分类单点按笔记抽标题与 ENML 正文为
单个纯文本 .txt 进同一缓存与文本预览队列，顶
层拖放/粘贴/命令行/转发、文本对话框、文件夹
内成员都认；坏文件/无标题正文走既有空包承接
面，压缩包内成员不递归，只读本地文件。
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


_ENEX = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export3.dtd">
<en-export export-date="20261221T000000Z" application="Evernote" version="10.0">
 <note>
  <title>第一篇笔记</title>
  <content><![CDATA[<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-note SYSTEM "http://xml.evernote.com/pub/enml2.dtd">
<en-note><div>正文第一段。</div><div>正文第二段。</div></en-note>]]></content>
  <created>20261221T000000Z</created>
  <updated>20261221T010000Z</updated>
  <tag>标签不进</tag>
  <note-attributes>
   <author>作者不进</author>
   <source-url>https://example.com/来源不进</source-url>
   <reminder-time>20261222T000000Z</reminder-time>
  </note-attributes>
  <resource>
   <data encoding="base64">aGVsbG8td29ybGQ=</data>
   <mime>image/png</mime>
   <resource-attributes><file-name>附件名不进.png</file-name></resource-attributes>
  </resource>
 </note>
 <note>
  <title>第二篇笔记</title>
  <content><![CDATA[<en-note><div>第二篇正文。</div></en-note>]]></content>
 </note>
</en-export>
"""


def test_enex_title_body_metadata_resource_skipped(tmp_path):
    doc = _write(tmp_path, "notes.enex", _ENEX)
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "第一篇笔记\n正文第一段。\n正文第二段。\n\n第二篇笔记\n第二篇正文。\n"
    )


def test_enml_blocks_todo_link_table_script_hidden(tmp_path):
    doc = _write(
        tmp_path,
        "a.enex",
        """<?xml version="1.0"?>
<en-export><note><title>清单</title>
<content><![CDATA[<en-note>
<div><en-todo checked="true"/>已完成事项</div>
<div><en-todo/>未完成事项</div>
<ul><li>条一</li><li>条二</li></ul>
<div>见<a href="https://example.com/不进">链接文字</a>尾</div>
<table><tr><td>格一</td><td>格二</td></tr></table>
<script>脚本不进</script>
<div style="display:none">隐藏不进</div>
</en-note>]]></content></note></en-export>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "清单\n已完成事项\n未完成事项\n条一\n条二\n见链接文字尾\n格一\n格二\n"
    )


def test_encrypted_block_and_media_placeholder_dropped(tmp_path):
    doc = _write(
        tmp_path,
        "a.enex",
        """<?xml version="1.0"?>
<en-export>
 <note><title>加密篇</title>
  <content><![CDATA[<en-note><div>前文</div>
  <div><en-crypt hint="提示不进">U2VjcmV0Q2lwaGVyVGV4dA==</en-crypt></div>
  <div>后文</div>
  <en-media type="image/png" hash="deadbeef" alt="图注不进">回落不进</en-media>
  </en-note>]]></content>
 </note>
 <note><title>只有密文</title>
  <content><![CDATA[<en-note><en-crypt>Q2lwaGVyT25seQ==</en-crypt></en-note>]]></content>
 </note>
</en-export>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "加密篇\n前文\n后文\n\n只有密文\n"
    )


def test_content_real_child_elements_and_title_after_content(tmp_path):
    doc = _write(
        tmp_path,
        "a.enex",
        """<?xml version="1.0"?>
<en-export><note>
<content><en-note><div>真子元素正文</div><div>第二行</div></en-note></content>
<title>后置标题</title>
</note></en-export>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "后置标题\n真子元素正文\n第二行\n"
    )


def test_plain_text_content_keeps_lines_less_than(tmp_path):
    doc = _write(
        tmp_path,
        "a.enex",
        """<?xml version="1.0"?>
<en-export><note><title>纯文本</title>
<content>第一行
a &lt; b 且 c &gt; d
第三行</content>
</note></en-export>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "纯文本\n第一行\na < b 且 c > d\n第三行\n"
    )


def test_title_only_note_kept_resource_only_skipped(tmp_path):
    doc = _write(
        tmp_path,
        "a.enex",
        """<?xml version="1.0"?>
<en-export>
 <note><title>只有标题</title><created>20261221T000000Z</created></note>
 <note><resource><data encoding="base64">aGVsbG8=</data>
  <mime>application/pdf</mime></resource></note>
 <note><tag>只有标签</tag></note>
</en-export>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "只有标题\n"


def test_root_mismatch_and_fake_files_return_empty(tmp_path):
    rss = _write(
        tmp_path,
        "a.enex",
        '<rss version="2.0"><channel><title>源</title></channel></rss>',
    )
    plain_xml = _write(
        tmp_path, "b.enex", "<root><note><title>甲</title></note></root>"
    )
    plain_text = _write(tmp_path, "c.enex", "Hello world")
    broken = _write(tmp_path, "d.enex", "<en-export><note><title")
    missing = tmp_path / "gone.enex"
    for doc in (rss, plain_xml, plain_text, broken, missing):
        assert classify_import_urls([doc.as_uri()]) == [], doc.name


def test_no_notes_metadata_only_and_entity_rejected(tmp_path):
    empty = _write(tmp_path, "a.enex", "<en-export></en-export>")
    metadata_only = _write(
        tmp_path,
        "b.enex",
        "<en-export><note><created>20261221T000000Z</created>"
        "<tag>标签</tag></note></en-export>",
    )
    entity = _write(
        tmp_path,
        "c.enex",
        '<?xml version="1.0"?><!DOCTYPE en-export [<!ENTITY x "膨胀">]>'
        "<en-export><note><title>&x;</title></note></en-export>",
    )
    for doc in (empty, metadata_only, entity):
        assert classify_import_urls([doc.as_uri()]) == [], doc.name


def test_gbk_encoding_declaration_fallback(tmp_path):
    body = (
        '<?xml version="1.0" encoding="gbk"?>'
        "<en-export><note><title>中文笔记</title>"
        "<content><![CDATA[<en-note><div>中文正文</div></en-note>]]></content>"
        "</note></en-export>"
    )
    doc = _write(tmp_path, "a.enex", body.encode("gbk"))
    assert _only_text(classify_import_urls([doc.as_uri()])) == "中文笔记\n中文正文\n"


def test_uppercase_suffix_and_repeated_paragraph_kept(tmp_path):
    doc = _write(
        tmp_path,
        "A.ENEX",
        "<en-export>"
        "<note><title>一</title><content>副歌</content></note>"
        "<note><title>二</title><content>副歌</content></note>"
        "</en-export>",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "一\n副歌\n\n二\n副歌\n"


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write(folder, "b.enex", _ENEX)
    _write(folder, "c.enex", "junk")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_folder_plus_same_enex_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "notes.enex", _ENEX)
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["notes.txt"])]


def test_enex_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path, "inner.enex", _ENEX)
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.enex")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_enex_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.enex", _ENEX)
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".enex" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.enex", "junk")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "笔记导出文件里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个笔记导出文件" in decision.stderr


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


def test_text_dialog_enex_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.enex", _ENEX)
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.enex" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    # 字体对话框选笔记导出不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_enex(tmp_path):
    doc = _write(tmp_path, "a.enex", _ENEX)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
