"""DITA 技术文档 .dita/.ditamap 导入（ADR-943）。

盘点：OASIS DITA 是技术写作与产品文档
的主题化标准（topic/concept/task/
reference/glossentry 主题 + map/
bookmap 地图组织），全路不认——正文只
能在编辑器里逐段复制。改：ElementTree
有界解析（根题名作卷首、shortdesc 与
body 块各成一行、prolog 元数据与
related-links 导航不进正文、地图只出
引用题名不跟随外链主题），题名与正文
抽单个纯文本 .txt 进同一缓存与文本预
览队列，顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都认；根不是
DITA 主题/地图/只有题名不认，压缩包
内成员不递归。测试数据手写 DITA（与
真实文件同形）。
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
<!DOCTYPE concept PUBLIC "-//OASIS//DTD DITA Concept//EN" "concept.dtd">
<concept id="c1">
<title>安装说明</title>
<titlealts><navtitle>备选导航题名不进</navtitle></titlealts>
<shortdesc>本文说明如何安装。</shortdesc>
<prolog><author>作者甲</author><keywords><keyword>元数据词不进</keyword></keywords></prolog>
<conbody>
<p>先打开<menucascade><uicontrol>文件</uicontrol><uicontrol>打开</uicontrol></menucascade>，再点<xref href="other.dita">参见主题</xref>。<indexterm>索引词不进</indexterm></p>
<note type="warning">操作前请备份数据。</note>
<ul><li>第一项</li><li>第二项<ul><li>子项</li></ul></li></ul>
<section><title>注意事项</title><p>保持网络畅通。<fn>脚注不进</fn></p></section>
</conbody>
<related-links><link href="x.dita"><linktext>相关链接不进</linktext></link></related-links>
</concept>
"""
_BASIC_LINES = [
    "安装说明",
    "本文说明如何安装。",
    "先打开文件 > 打开，再点参见主题。",
    "操作前请备份数据。",
    "第一项",
    "第二项",
    "子项",
    "注意事项",
    "保持网络畅通。",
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


def test_concept_title_shortdesc_blocks_and_metadata_skipped(tmp_path):
    path = tmp_path / "a.dita"
    path.write_text(_BASIC, encoding="utf-8")
    assert _lines(path) == _BASIC_LINES


def test_task_steps_table_codeblock_and_fig(tmp_path):
    path = tmp_path / "a.dita"
    path.write_text(
        "<task><title>导出报表</title><taskbody>"
        "<prereq><p>先登录系统。</p></prereq>"
        "<steps>"
        "<step><cmd>点击导出按钮。</cmd><info>等待生成完成。</info></step>"
        "<step><cmd>选择格式。</cmd>"
        "<choices><choice>CSV 格式</choice><choice>Excel 格式</choice></choices>"
        "</step></steps>"
        "<result><p>报表已下载。</p></result>"
        "</taskbody></task>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "导出报表",
        "先登录系统。",
        "点击导出按钮。",
        "等待生成完成。",
        "选择格式。",
        "CSV 格式",
        "Excel 格式",
        "报表已下载。",
    ]

    path = tmp_path / "b.dita"
    path.write_text(
        "<reference><title>参数表</title><refbody>"
        '<table><title>参数一览</title><tgroup cols="2">'
        "<thead><row><entry>参数</entry><entry>说明</entry></row></thead>"
        "<tbody><row><entry>端口</entry><entry><p>默认八零八零。</p></entry></row>"
        "</tbody></tgroup></table>"
        "<codeblock>第一行命令\n第二行命令</codeblock>"
        "<fig><title>界面示意</title><desc>主窗口布局。</desc>"
        '<image href="ui.png"><alt>图片替代文字不进</alt></image></fig>'
        "<dl><dlentry><dt>术语甲</dt><dd>术语甲的解释。</dd></dlentry></dl>"
        "</refbody></reference>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "参数表",
        "参数一览",
        "参数\t说明",
        "端口\t默认八零八零。",
        "第一行命令",
        "第二行命令",
        "界面示意",
        "主窗口布局。",
        "术语甲",
        "术语甲的解释。",
    ]


def test_glossentry_and_nested_topic(tmp_path):
    path = tmp_path / "a.dita"
    path.write_text(
        "<glossgroup><title>术语表</title>"
        "<glossentry><glossterm>缓存</glossterm>"
        "<glossdef>临时存放数据的区域。</glossdef>"
        "<glossAlt><glossAcronym>Cache</glossAcronym></glossAlt></glossentry>"
        "</glossgroup>",
        encoding="utf-8",
    )
    assert _lines(path) == ["术语表", "缓存", "临时存放数据的区域。"]

    path = tmp_path / "b.dita"
    path.write_text(
        "<topic><title>外层主题</title><body><p>外层正文。</p></body>"
        "<topic><title>内层主题</title><body><p>内层正文。</p></body></topic>"
        "</topic>",
        encoding="utf-8",
    )
    assert _lines(path) == ["外层主题", "外层正文。", "内层主题", "内层正文。"]


def test_map_navtitles_shortdesc_and_no_follow(tmp_path):
    (tmp_path / "other.dita").write_text(
        "<topic><title>外链主题</title><body><p>外链正文不进。</p></body></topic>",
        encoding="utf-8",
    )
    path = tmp_path / "book.ditamap"
    path.write_text(
        "<bookmap><booktitle><mainbooktitle>产品手册</mainbooktitle></booktitle>"
        "<bookmeta><author>作者甲</author></bookmeta>"
        '<chapter href="ch1.dita" navtitle="第一章 入门">'
        "<topicmeta><shortdesc>入门概览。</shortdesc></topicmeta>"
        '<topicref href="other.dita"><topicmeta>'
        "<navtitle>安装主题</navtitle><linktext>链接文字</linktext>"
        "</topicmeta></topicref>"
        '<topichead navtitle="进阶部分">'
        '<topicref href="adv.dita" navtitle="高级配置"/>'
        "</topichead></chapter>"
        '<keydef keys="product"><topicmeta>'
        "<keywords><keyword>键定义不进</keyword></keywords>"
        "</topicmeta></keydef>"
        "<reltable><relrow><relcell>"
        '<topicref href="x.dita" navtitle="关系表不进"/>'
        "</relcell></relrow></reltable>"
        "</bookmap>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "产品手册",
        "第一章 入门",
        "入门概览。",
        "安装主题",
        "进阶部分",
        "高级配置",
    ]


def test_specialized_class_root_and_uppercase_suffix(tmp_path):
    path = tmp_path / "A.DITA"
    path.write_text(
        '<mytopic class="- topic/topic my/mytopic ">'
        "<title>特化主题</title><body><p>特化正文。</p></body></mytopic>",
        encoding="utf-8",
    )
    assert _lines(path) == ["特化主题", "特化正文。"]


def test_gbk_encoding_declaration_fallback(tmp_path):
    xml = (
        '<?xml version="1.0" encoding="GBK"?>'
        "<topic><title>手册</title><body><p>正文内容。</p></body></topic>"
    )
    path = tmp_path / "a.dita"
    path.write_bytes(xml.encode("gbk"))
    assert _lines(path) == ["手册", "正文内容。"]


def test_wrong_root_bad_xml_and_entity_rejected(tmp_path):
    wrong = tmp_path / "a.dita"
    wrong.write_text(
        "<book><title>书</title><body><p>正文</p></body></book>",
        encoding="utf-8",
    )
    assert classify_import_urls([wrong.as_uri()]) == []

    bad = tmp_path / "b.dita"
    bad.write_text("<topic><title>题</title><body><p>正文", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    entity = tmp_path / "c.dita"
    entity.write_text(
        '<?xml version="1.0"?><!DOCTYPE topic [<!ENTITY x "正文">]>'
        "<topic><title>题</title><body><p>&x;</p></body></topic>",
        encoding="utf-8",
    )
    assert classify_import_urls([entity.as_uri()]) == []


def test_title_only_metadata_only_and_empty_rejected(tmp_path):
    title_only = tmp_path / "a.dita"
    title_only.write_text(
        "<topic><title>空主题</title><body></body></topic>",
        encoding="utf-8",
    )
    assert classify_import_urls([title_only.as_uri()]) == []

    metadata_only = tmp_path / "b.dita"
    metadata_only.write_text(
        "<topic><title>只有元数据</title>"
        "<prolog><author>作者甲</author></prolog></topic>",
        encoding="utf-8",
    )
    assert classify_import_urls([metadata_only.as_uri()]) == []

    map_title_only = tmp_path / "c.ditamap"
    map_title_only.write_text(
        "<map><title>空地图</title>"
        '<keydef keys="k"><topicmeta><keywords>'
        "<keyword>词</keyword></keywords></topicmeta></keydef></map>",
        encoding="utf-8",
    )
    assert classify_import_urls([map_title_only.as_uri()]) == []

    term_only = tmp_path / "d.dita"
    term_only.write_text(
        "<glossentry><glossterm>只有术语</glossterm></glossentry>",
        encoding="utf-8",
    )
    assert classify_import_urls([term_only.as_uri()]) == []

    empty = tmp_path / "e.dita"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_empty_blocks_skipped_nested_blocks_not_doubled(tmp_path):
    path = tmp_path / "a.dita"
    path.write_text(
        "<topic><title>题</title><body>"
        "<p>  </p><p></p>"
        "<ul><li><p>项内段落</p></li></ul>"
        "<note><p>提示内段落</p></note>"
        "<draft-comment>草稿批注不进</draft-comment>"
        "<p>正常段落</p>"
        "</body></topic>",
        encoding="utf-8",
    )
    assert _lines(path) == ["题", "项内段落", "提示内段落", "正常段落"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    dita_path = folder / "2.dita"
    dita_path.write_text(
        "<topic><title>题</title><body><p>夹内正文。</p></body></topic>",
        encoding="utf-8",
    )
    (folder / "3.dita").write_text("<topic><title>题", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), dita_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_dita_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(
            "a.dita",
            "<topic><title>题</title><body><p>包内正文。</p></body></topic>",
        )
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    paragraphs = "".join(f"<p>段{i}。</p>" for i in range(120_000))
    path = tmp_path / "big.dita"
    path.write_text(
        f"<topic><title>大文档</title><body>{paragraphs}</body></topic>",
        encoding="utf-8",
    )
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "大文档"
    assert lines[-1] == "段99998。"


def test_cli_dita_accepted_bad_and_cap(tmp_path):
    path = tmp_path / "a.dita"
    path.write_text(
        "<topic><title>题</title><body><p>正文。</p></body></topic>",
        encoding="utf-8",
    )
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "DITA 技术文档 .dita/.ditamap" in usage_text("0.0.0")

    bad = tmp_path / "bad.dita"
    bad.write_text("<topic><title>题", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "DITA 技术文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个DITA 技术文档" in decision.stderr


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


def test_text_dialog_dita_expands_and_filter_lists_it(tmp_path):
    path = tmp_path / "a.dita"
    path.write_text(
        "<topic><title>题</title><body><p>正文。</p></body></topic>",
        encoding="utf-8",
    )
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.tei *.dita *.ditamap" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_dita(tmp_path):
    path = tmp_path / "a.ditamap"
    path.write_text(
        '<map><title>手册</title><topicref href="a.dita" navtitle="第一章"/></map>',
        encoding="utf-8",
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
