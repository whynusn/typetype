"""DocBook 文档 .dbk 导入（ADR-945）。

盘点：DocBook 是 OASIS 技术文档/书籍
标记标准（DocBook 5 命名空间形与
DocBook 4 无命名空间形并存，
book/article/chapter/section 等根），
全路不认——正文只能在编辑器里逐段复
制；.xml 已走结构化口径（ADR-926），
与其它 XML 导入冲突，只认专用扩展名
.dbk。改：ElementTree 有界解析（info
题名作卷首、摘要与正文块各成一行、作
者出版元数据不进正文、脚注与公式源跳
过），题名与正文抽单个纯文本 .txt 进
同一缓存与文本预览队列，顶层拖放/粘
贴/命令行/转发、文本对话框、文件夹内
成员都认；根不是 DocBook 文档根/只有
题名不认，压缩包内成员不递归。测试数
据手写 DocBook（与真实文件同形）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_BASIC = """<?xml version="1.0" encoding="UTF-8"?>
<book xmlns="http://docbook.org/ns/docbook"
      xmlns:xlink="http://www.w3.org/1999/xlink" version="5.0">
<info>
<title>打字练习手册</title>
<subtitle>从入门到熟练</subtitle>
<authorgroup><author><personname>作者甲不进</personname></author></authorgroup>
<copyright><year>2026</year><holder>版权人不进</holder></copyright>
<keywordset><keyword>关键词不进</keyword></keywordset>
<abstract><para>本书介绍每日练习的方法。</para></abstract>
</info>
<toc><tocentry>目录不进</tocentry></toc>
<chapter>
<title>第一章：入门</title>
<para>持续练习可以提速<footnote><para>脚注不进</para></footnote>，
见<link xlink:href="https://example.org">练习指南</link>与
<ulink url="https://example.org">外部资料</ulink>，
<emphasis>贵在坚持</emphasis>。<indexterm><primary>索引不进</primary></indexterm></para>
<itemizedlist>
<listitem><para>第一项</para></listitem>
<listitem><para>第二项</para></listitem>
</itemizedlist>
<orderedlist><listitem><para>步骤一</para></listitem></orderedlist>
<note><title>提示</title><para>注意坐姿。</para></note>
<warning><para>不要疲劳练习。</para></warning>
</chapter>
</book>
"""
_BASIC_LINES = [
    "打字练习手册",
    "从入门到熟练",
    "本书介绍每日练习的方法。",
    "第一章：入门",
    "持续练习可以提速， 见练习指南与外部资料， 贵在坚持。",
    "第一项",
    "第二项",
    "步骤一",
    "提示",
    "注意坐姿。",
    "不要疲劳练习。",
]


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


def test_book_title_abstract_blocks_and_metadata_skipped(tmp_path):
    path = tmp_path / "a.dbk"
    path.write_text(_BASIC, encoding="utf-8")
    assert _lines(path) == _BASIC_LINES


def test_table_figure_quote_varlist_and_pre(tmp_path):
    path = tmp_path / "a.dbk"
    path.write_text(
        '<book xmlns="http://docbook.org/ns/docbook">'
        "<info><title>结果</title></info><chapter><title>数据</title>"
        '<table><title>速度一览</title><tgroup cols="2">'
        "<thead><row><entry>组别</entry><entry>速度</entry></row></thead>"
        "<tbody><row><entry>实验组</entry>"
        "<entry><para>每分钟八十字。</para></entry></row></tbody>"
        "</tgroup></table>"
        '<informaltable><tgroup cols="2"><tbody>'
        "<row><entry>对照组</entry><entry>每分钟六十字。</entry></row>"
        "</tbody></tgroup></informaltable>"
        "<figure><title>速度曲线</title>"
        '<mediaobject><imageobject><imagedata fileref="fig1.png"/></imageobject>'
        "<textobject><phrase>图注不进</phrase></textobject></mediaobject>"
        "<caption><para>曲线说明。</para></caption></figure>"
        "<blockquote><attribution>出处甲</attribution>"
        "<para>引用一段话。</para></blockquote>"
        "<variablelist><varlistentry><term>术语甲</term>"
        "<listitem><para>术语甲的解释。</para></listitem></varlistentry>"
        "</variablelist>"
        "<programlisting>第一行代码\n第二行代码</programlisting>"
        "<screen>屏幕输出一\n屏幕输出二</screen>"
        "<literallayout>原样一行\n原样二行</literallayout>"
        "<equation><title>公式</title><mathphrase>E=mc^2 不进</mathphrase></equation>"
        "</chapter></book>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "结果",
        "数据",
        "速度一览",
        "组别\t速度",
        "实验组\t每分钟八十字。",
        "对照组\t每分钟六十字。",
        "速度曲线",
        "曲线说明。",
        "出处甲",
        "引用一段话。",
        "术语甲",
        "术语甲的解释。",
        "第一行代码",
        "第二行代码",
        "屏幕输出一",
        "屏幕输出二",
        "原样一行",
        "原样二行",
    ]


def test_docbook4_no_namespace_article_and_procedure(tmp_path):
    path = tmp_path / "a.dbk"
    path.write_text(
        '<?xml version="1.0"?>'
        '<!DOCTYPE article PUBLIC "-//OASIS//DTD DocBook XML V4.5//EN" '
        '"http://www.oasis-open.org/docbook/xml/4.5/docbookx.dtd">'
        "<article><articleinfo><title>旧版文章</title>"
        "<author><firstname>作者乙不进</firstname></author></articleinfo>"
        "<sect1><title>第一节</title>"
        "<simpara>简单段落。</simpara>"
        "<formalpara><title>小标题</title><para>正式段落。</para></formalpara>"
        "<procedure><step><para>先打开软件。</para></step>"
        "<step><para>再开始练习。</para></step></procedure>"
        "<qandaset><qandaentry><question><para>为何练习？</para></question>"
        "<answer><para>为了提速。</para></answer></qandaentry></qandaset>"
        "</sect1></article>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "旧版文章",
        "第一节",
        "简单段落。",
        "小标题",
        "正式段落。",
        "先打开软件。",
        "再开始练习。",
        "为何练习？",
        "为了提速。",
    ]


def test_uppercase_suffix_and_gbk_fallback(tmp_path):
    path = tmp_path / "A.DBK"
    path.write_text(
        "<chapter><title>章</title><para>只有正文。</para></chapter>",
        encoding="utf-8",
    )
    assert _lines(path) == ["章", "只有正文。"]

    xml = (
        '<?xml version="1.0" encoding="GBK"?>'
        "<book><info><title>手册</title></info>"
        "<chapter><para>正文内容。</para></chapter></book>"
    )
    path = tmp_path / "b.dbk"
    path.write_bytes(xml.encode("gbk"))
    assert _lines(path) == ["手册", "正文内容。"]


def test_wrong_root_bad_xml_and_entity_rejected(tmp_path):
    wrong = tmp_path / "a.dbk"
    wrong.write_text(
        "<topic><title>题</title><body><p>正文</p></body></topic>",
        encoding="utf-8",
    )
    assert classify_import_urls([wrong.as_uri()]) == []

    bad = tmp_path / "b.dbk"
    bad.write_text("<book><chapter><para>正文", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    entity = tmp_path / "c.dbk"
    entity.write_text(
        '<?xml version="1.0"?><!DOCTYPE book [<!ENTITY x "正文">]>'
        "<book><chapter><para>&x;</para></chapter></book>",
        encoding="utf-8",
    )
    assert classify_import_urls([entity.as_uri()]) == []


def test_title_only_metadata_only_and_empty_rejected(tmp_path):
    title_only = tmp_path / "a.dbk"
    title_only.write_text(
        "<book><info><title>空手册</title></info>"
        "<chapter><title>只有章题</title></chapter></book>",
        encoding="utf-8",
    )
    assert classify_import_urls([title_only.as_uri()]) == []

    metadata_only = tmp_path / "b.dbk"
    metadata_only.write_text(
        "<book><info><title>只有元数据</title>"
        "<authorgroup><author><personname>作者</personname></author>"
        "</authorgroup></info></book>",
        encoding="utf-8",
    )
    assert classify_import_urls([metadata_only.as_uri()]) == []

    headings_only = tmp_path / "c.dbk"
    headings_only.write_text(
        "<section><title>只有标题</title>"
        "<note><title>只有提示题</title></note></section>",
        encoding="utf-8",
    )
    assert classify_import_urls([headings_only.as_uri()]) == []

    empty = tmp_path / "d.dbk"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_empty_blocks_skipped_nested_blocks_not_doubled(tmp_path):
    path = tmp_path / "a.dbk"
    path.write_text(
        "<chapter><title>节</title>"
        "<para>  </para><para></para>"
        "<itemizedlist><listitem><para>项内段落</para></listitem></itemizedlist>"
        "<sidebar><para>框内段落</para></sidebar>"
        "<para>正常段落</para>"
        "</chapter>",
        encoding="utf-8",
    )
    assert _lines(path) == ["节", "项内段落", "框内段落", "正常段落"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    docbook_path = folder / "2.dbk"
    docbook_path.write_text(
        "<chapter><para>夹内正文。</para></chapter>",
        encoding="utf-8",
    )
    (folder / "3.dbk").write_text("<book><chapter><para>正文", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), docbook_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_docbook_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(
            "a.dbk",
            "<chapter><para>包内正文。</para></chapter>",
        )
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    paragraphs = "".join(f"<para>段{i}。</para>" for i in range(120_000))
    path = tmp_path / "big.dbk"
    path.write_text(
        f"<book><info><title>大手册</title></info>"
        f"<chapter>{paragraphs}</chapter></book>",
        encoding="utf-8",
    )
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "大手册"
    assert lines[-1] == "段99998。"


def test_cli_docbook_accepted_bad_and_cap(tmp_path):
    path = tmp_path / "a.dbk"
    path.write_text(
        "<chapter><para>正文。</para></chapter>",
        encoding="utf-8",
    )
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "DocBook 文档 .dbk" in usage_text("0.0.0")

    bad = tmp_path / "bad.dbk"
    bad.write_text("<book><chapter><para>正文", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "DocBook 文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个DocBook 文档" in decision.stderr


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


def test_text_dialog_docbook_expands_and_filter_lists_it(tmp_path):
    path = tmp_path / "a.dbk"
    path.write_text(
        "<chapter><para>正文。</para></chapter>",
        encoding="utf-8",
    )
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.dita *.ditamap *.nxml *.dbk" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_docbook(tmp_path):
    path = tmp_path / "a.dbk"
    path.write_text(
        "<chapter><para>正文。</para></chapter>",
        encoding="utf-8",
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_refentry_glossary_and_bibliography(tmp_path):
    path = tmp_path / "a.dbk"
    path.write_text(
        "<book><info><title>参考手册</title></info>"
        "<refentry><refnamediv><refname>练习命令</refname>"
        "<refpurpose>开始一次练习</refpurpose></refnamediv>"
        "<refsynopsisdiv><synopsis>练习命令 [选项]</synopsis></refsynopsisdiv>"
        "<refsect1><title>说明</title><para>命令说明正文。</para></refsect1>"
        "</refentry>"
        "<glossary><title>术语表</title>"
        "<glossentry><glossterm>盲打</glossterm>"
        "<glossdef><para>不看键盘打字。</para></glossdef></glossentry>"
        "</glossary>"
        "<bibliography><title>参考文献</title>"
        "<biblioentry><author><personname>作者丙不进</personname></author>"
        "<title>练习研究</title><bibliomisc>期刊, 2020.</bibliomisc>"
        "</biblioentry>"
        "<bibliomixed>作者丁. 另一研究. 2021.</bibliomixed>"
        "</bibliography></book>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "参考手册",
        "练习命令",
        "开始一次练习",
        "练习命令 [选项]",
        "说明",
        "命令说明正文。",
        "术语表",
        "盲打",
        "不看键盘打字。",
        "参考文献",
        "练习研究",
        "期刊, 2020.",
        "作者丁. 另一研究. 2021.",
    ]


def test_section_root_admonition_text_literal_and_cjk_spaces(tmp_path):
    path = tmp_path / "a.dbk"
    path.write_text(
        '<section xmlns="http://docbook.org/ns/docbook">'
        "<title>小节</title>"
        "<para>汉字 折行 与 English 空格保留。</para>"
        "<para>使用<literal>print()</literal>函数输出，"
        '见<xref linkend="ch1"/>之后。</para>'
        "<caution>直接提示文字。</caution>"
        "<simplelist><member>成员一</member><member>成员二</member></simplelist>"
        "</section>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "小节",
        "汉字折行与 English 空格保留。",
        "使用print()函数输出，见之后。",
        "直接提示文字。",
        "成员一",
        "成员二",
    ]
