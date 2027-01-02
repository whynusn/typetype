""".rss/.atom/.rdf 订阅源抽标题与正文导入（ADR-902）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页/RTF/PDF/字幕/歌词/表格/
邮件/FictionBook/网页存档/笔记本/大纲/gettext
翻译文件/文献库/日历名片/标记文本/剧本/MIDI/
OFD/MOBI/XLIFF·TMX 全认，唯独 RSS/Atom/RDF
订阅源全路不认；博客/播客/新闻站导出的源文件
装的是现成标题与正文，改扩展名当 txt 会把 XML
标签、链接与 GUID 一起打。改：分类单点按频道/
条目抽标题与正文为单个纯文本 .txt 进同一缓存与
文本预览队列，顶层拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；坏文件/无条目文字走
既有空包承接面，压缩包内成员不递归，只读本地
文件不联网抓取。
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


_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"
     xmlns:dc="http://purl.org/dc/elements/1.1/">
 <channel>
  <title>示例博客</title>
  <link>https://example.com/</link>
  <description>记录日常</description>
  <item>
   <title>第一篇</title>
   <link>https://example.com/1</link>
   <guid>guid-1-不进</guid>
   <pubDate>Mon, 21 Dec 2026 00:00:00 GMT</pubDate>
   <dc:creator>作者不进</dc:creator>
   <category>分类不进</category>
   <description>摘录不重复进</description>
   <content:encoded><![CDATA[<p>全文第一段。</p><p>全文第二段。</p>
   <script>脚本不进</script>]]></content:encoded>
   <enclosure url="https://example.com/a.mp3" type="audio/mpeg"/>
  </item>
  <item>
   <title>第二篇</title>
   <description>只有摘录的一篇。</description>
  </item>
 </channel>
</rss>
"""


def test_rss_full_text_preferred_metadata_skipped(tmp_path):
    doc = _write(tmp_path, "a.rss", _RSS)
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "示例博客\n记录日常\n"
        "\n第一篇\n全文第一段。\n全文第二段。\n"
        "\n第二篇\n只有摘录的一篇。\n"
    )


def test_rss_description_html_and_plain_less_than(tmp_path):
    doc = _write(
        tmp_path,
        "a.rss",
        """<?xml version="1.0"?>
<rss version="2.0"><channel><title>源</title>
 <item><title>甲 &amp; 乙</title>
  <description><![CDATA[<p>段一</p><ul><li>条一</li><li>条二</li></ul>]]></description>
 </item>
 <item><title>比较</title><description>a &lt; b 且 c &gt; d</description></item>
</channel></rss>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "源\n\n甲 & 乙\n段一\n条一\n条二\n\n比较\na < b 且 c > d\n"
    )


def test_atom_content_preferred_over_summary(tmp_path):
    doc = _write(
        tmp_path,
        "a.atom",
        """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
 <title>Atom 源</title><subtitle>副标题</subtitle>
 <link href="https://example.com/"/><id>urn:feed-不进</id>
 <updated>2026-12-21T00:00:00Z</updated>
 <entry>
  <title>条目一</title><link href="https://example.com/1"/>
  <id>urn:1-不进</id><updated>2026-12-21T00:00:00Z</updated>
  <author><name>作者不进</name></author>
  <summary>摘要不重复进</summary>
  <content type="html">&lt;p&gt;正文一段。&lt;/p&gt;&lt;p&gt;正文二段。&lt;/p&gt;</content>
 </entry>
 <entry><title>条目二</title><summary>只有摘要。</summary></entry>
</feed>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "Atom 源\n副标题\n\n条目一\n正文一段。\n正文二段。\n\n条目二\n只有摘要。\n"
    )


def test_atom_xhtml_content_blocks_script_hidden_skipped(tmp_path):
    doc = _write(
        tmp_path,
        "a.atom",
        """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>源</title>
 <entry><title>篇</title>
  <content type="xhtml"><div xmlns="http://www.w3.org/1999/xhtml">
   <p>第一段 <strong>加粗</strong> 尾巴</p>
   <ul><li>甲</li><li>乙</li></ul>
   <script>脚本不进</script>
   <p style="display:none">隐藏不进</p>
   <p hidden="hidden">也隐藏不进</p>
  </div></content>
 </entry>
</feed>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "源\n\n篇\n第一段 加粗 尾巴\n甲\n乙\n"
    )


def test_atom_external_content_falls_back_summary_plain_multiline(tmp_path):
    doc = _write(
        tmp_path,
        "a.atom",
        """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>源</title>
 <entry><title>外链篇</title>
  <content type="text/html" src="https://example.com/full"/>
  <summary type="text">回落摘要第一行
回落摘要第二行</summary>
 </entry>
</feed>
""",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "源\n\n外链篇\n回落摘要第一行\n回落摘要第二行\n"
    )


def test_rdf_rss10_sibling_items(tmp_path):
    body = """<?xml version="1.0"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns="http://purl.org/rss/1.0/"
         xmlns:content="http://purl.org/rss/1.0/modules/content/">
 <channel rdf:about="https://example.com/">
  <title>RDF 源</title><description>简介</description>
 </channel>
 <item rdf:about="https://example.com/1">
  <title>旧篇</title><link>https://example.com/1</link>
  <description>摘录不重复进</description>
  <content:encoded><![CDATA[<p>全文在此。</p>]]></content:encoded>
 </item>
</rdf:RDF>
"""
    for name in ("a.rdf", "a.rss"):
        doc = _write(tmp_path, name, body)
        assert _only_text(classify_import_urls([doc.as_uri()])) == (
            "RDF 源\n简介\n\n旧篇\n全文在此。\n"
        ), name


def test_root_mismatch_and_fake_files_return_empty(tmp_path):
    atom_as_rss = _write(
        tmp_path,
        "a.rss",
        '<feed xmlns="http://www.w3.org/2005/Atom"><title>源</title>'
        "<entry><title>篇</title><summary>摘</summary></entry></feed>",
    )
    rss_as_atom = _write(tmp_path, "b.atom", _RSS)
    rss_as_rdf = _write(tmp_path, "c.rdf", _RSS)
    plain_xml = _write(tmp_path, "d.rss", "<root><title>甲</title></root>")
    plain_text = _write(tmp_path, "e.atom", "Hello world")
    broken = _write(tmp_path, "f.rss", "<rss><channel><item")
    missing = tmp_path / "gone.rss"
    for doc in (
        atom_as_rss,
        rss_as_atom,
        rss_as_rdf,
        plain_xml,
        plain_text,
        broken,
        missing,
    ):
        assert classify_import_urls([doc.as_uri()]) == [], doc.name


def test_header_only_link_only_and_entity_rejected(tmp_path):
    header_only = _write(
        tmp_path,
        "a.rss",
        '<rss version="2.0"><channel><title>只有频道</title>'
        "<description>简介</description></channel></rss>",
    )
    link_only = _write(
        tmp_path,
        "b.rss",
        '<rss version="2.0"><channel><title>源</title>'
        "<item><link>https://example.com/1</link>"
        "<guid>g1</guid></item></channel></rss>",
    )
    entity = _write(
        tmp_path,
        "c.rss",
        '<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY x "膨胀">]>'
        '<rss version="2.0"><channel><title>源</title>'
        "<item><title>篇</title><description>&x;</description>"
        "</item></channel></rss>",
    )
    for doc in (header_only, link_only, entity):
        assert classify_import_urls([doc.as_uri()]) == [], doc.name


def test_gbk_encoding_declaration_fallback(tmp_path):
    body = (
        '<?xml version="1.0" encoding="gbk"?>'
        '<rss version="2.0"><channel><title>中文源</title>'
        "<item><title>中文篇</title><description>中文正文</description>"
        "</item></channel></rss>"
    )
    doc = _write(tmp_path, "a.rss", body.encode("gbk"))
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "中文源\n\n中文篇\n中文正文\n"
    )


def test_uppercase_suffix_and_repeated_paragraph_kept(tmp_path):
    doc = _write(
        tmp_path,
        "A.RSS",
        '<rss version="2.0"><channel><title>源</title>'
        "<item><title>一</title><description>副歌</description></item>"
        "<item><title>二</title><description>副歌</description></item>"
        "</channel></rss>",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "源\n\n一\n副歌\n\n二\n副歌\n"
    )


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write(folder, "b.rss", _RSS)
    _write(folder, "c.atom", "junk")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_folder_plus_same_feed_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "blog.rss", _RSS)
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["blog.txt"])]


def test_feed_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path, "inner.rss", _RSS)
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.rss")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_feed_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.rss", _RSS)
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".rss" in usage_text("0.0.0")
    assert ".atom" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.atom", "junk")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "订阅源文件里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个订阅源文件" in decision.stderr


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


def test_text_dialog_feed_expands_and_filter_lists_it(tmp_path):
    doc = _write(
        tmp_path,
        "a.atom",
        """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>源</title>
 <entry><title>篇</title><summary>摘要</summary></entry></feed>
""",
    )
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.rss" in _FakeFileDialog.filters[0]
    assert "*.atom" in _FakeFileDialog.filters[0]
    assert "*.rdf" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    # 字体对话框选订阅源不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_feed(tmp_path):
    doc = _write(tmp_path, "a.rss", _RSS)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
