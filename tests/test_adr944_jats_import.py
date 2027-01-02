"""JATS 期刊论文 .nxml 导入（ADR-944）。

盘点：NISO JATS 是期刊论文交换标准
（PubMed Central 全文库通用，article
前置元数据/正文/后置三段，BITS 书形
book 同构），全路不认——正文只能在编
辑器里逐段复制。改：ElementTree 有界
解析（题名作卷首、摘要与正文块各成一
行、期刊作者元数据不进正文、脚注与公
式源跳过），题名与正文抽单个纯文本
.txt 进同一缓存与文本预览队列，顶层
拖放/粘贴/命令行/转发、文本对话框、
文件夹内成员都认；根不是 article/
book/只有题名不认，压缩包内成员不递
归。测试数据手写 JATS（与真实文件同
形）。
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
<!DOCTYPE article PUBLIC "-//NLM//DTD JATS (Z39.96) Journal Archiving and Interchange DTD v1.3 20210610//EN" "JATS-archivearticle1.dtd">
<article article-type="research-article" xml:lang="zh">
<front>
<journal-meta><journal-title-group><journal-title>期刊名不进</journal-title></journal-title-group></journal-meta>
<article-meta>
<article-id pub-id-type="pmid">12345678</article-id>
<title-group><article-title>打字练习效果研究</article-title></title-group>
<contrib-group><contrib><name><surname>作者甲不进</surname></name></contrib></contrib-group>
<pub-date><year>2026</year></pub-date>
<abstract><title>摘要</title><p>本文研究每日练习的效果。</p></abstract>
<kwd-group><kwd>关键词不进</kwd></kwd-group>
</article-meta>
</front>
<body>
<sec><title>引言</title>
<p>已有研究表明<xref ref-type="bibr" rid="r1">[1]</xref>，持续练习可以提速。<fn><p>脚注不进</p></fn></p>
<list list-type="bullet"><list-item><p>第一项</p></list-item><list-item><p>第二项</p></list-item></list>
</sec>
<sec><title>方法</title><p>公式<inline-formula><tex-math>E=mc^2 不进</tex-math></inline-formula>之后继续。</p></sec>
</body>
<back>
<ack><title>致谢</title><p>感谢参与者。</p></ack>
<ref-list><title>参考文献</title>
<ref id="r1"><label>1</label><mixed-citation>作者乙. 练习研究. 期刊, 2020.</mixed-citation></ref>
</ref-list>
</back>
</article>
"""
_BASIC_LINES = [
    "打字练习效果研究",
    "摘要",
    "本文研究每日练习的效果。",
    "引言",
    "已有研究表明[1]，持续练习可以提速。",
    "第一项",
    "第二项",
    "方法",
    "公式之后继续。",
    "致谢",
    "感谢参与者。",
    "参考文献",
    "1",
    "作者乙. 练习研究. 期刊, 2020.",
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


def test_article_title_abstract_blocks_and_metadata_skipped(tmp_path):
    path = tmp_path / "a.nxml"
    path.write_text(_BASIC, encoding="utf-8")
    assert _lines(path) == _BASIC_LINES


def test_table_fig_quote_deflist_and_preformat(tmp_path):
    path = tmp_path / "a.nxml"
    path.write_text(
        "<article><front><article-meta><title-group>"
        "<article-title>结果</article-title></title-group>"
        "</article-meta></front><body>"
        "<table-wrap><label>表一</label><caption><title>速度一览</title></caption>"
        "<table><thead><tr><th>组别</th><th>速度</th></tr></thead>"
        "<tbody><tr><td>实验组</td><td><p>每分钟八十字。</p></td></tr></tbody>"
        "</table></table-wrap>"
        "<fig><label>图一</label><caption><p>速度曲线说明。</p></caption>"
        '<graphic href="fig1.png"/></fig>'
        "<disp-quote><p>引用一段话。</p><attrib>出处甲</attrib></disp-quote>"
        "<def-list><def-item><term>术语甲</term>"
        "<def><p>术语甲的解释。</p></def></def-item></def-list>"
        "<preformat>第一行代码\n第二行代码</preformat>"
        "<supplementary-material><label>附件一</label>"
        "<caption><p>附件说明不进</p></caption></supplementary-material>"
        "</body></article>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "结果",
        "表一",
        "速度一览",
        "组别\t速度",
        "实验组\t每分钟八十字。",
        "图一",
        "速度曲线说明。",
        "引用一段话。",
        "出处甲",
        "术语甲",
        "术语甲的解释。",
        "第一行代码",
        "第二行代码",
    ]


def test_book_and_sub_article(tmp_path):
    path = tmp_path / "a.nxml"
    path.write_text(
        "<book><book-meta><book-title-group>"
        "<book-title>练习手册</book-title></book-title-group></book-meta>"
        "<book-body><book-part><book-part-meta><title-group>"
        "<title>第一章</title></title-group></book-part-meta>"
        "<body><p>章节正文。</p></body></book-part></book-body></book>",
        encoding="utf-8",
    )
    assert _lines(path) == ["练习手册", "第一章", "章节正文。"]

    path = tmp_path / "b.nxml"
    path.write_text(
        "<article><front><article-meta><title-group>"
        "<article-title>主文</article-title></title-group>"
        "</article-meta></front>"
        "<body><p>主文正文。</p></body>"
        "<sub-article><front-stub><title-group>"
        "<article-title>附属篇</article-title></title-group></front-stub>"
        "<body><p>附属正文。</p></body></sub-article></article>",
        encoding="utf-8",
    )
    assert _lines(path) == ["主文", "主文正文。", "附属篇", "附属正文。"]


def test_uppercase_suffix_and_gbk_fallback(tmp_path):
    path = tmp_path / "A.NXML"
    path.write_text(
        "<article><body><p>只有正文。</p></body></article>",
        encoding="utf-8",
    )
    assert _lines(path) == ["只有正文。"]

    xml = (
        '<?xml version="1.0" encoding="GBK"?>'
        "<article><front><article-meta><title-group>"
        "<article-title>论文</article-title></title-group>"
        "</article-meta></front><body><p>正文内容。</p></body></article>"
    )
    path = tmp_path / "b.nxml"
    path.write_bytes(xml.encode("gbk"))
    assert _lines(path) == ["论文", "正文内容。"]


def test_wrong_root_bad_xml_and_entity_rejected(tmp_path):
    wrong = tmp_path / "a.nxml"
    wrong.write_text(
        "<topic><title>题</title><body><p>正文</p></body></topic>",
        encoding="utf-8",
    )
    assert classify_import_urls([wrong.as_uri()]) == []

    bad = tmp_path / "b.nxml"
    bad.write_text("<article><body><p>正文", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    entity = tmp_path / "c.nxml"
    entity.write_text(
        '<?xml version="1.0"?><!DOCTYPE article [<!ENTITY x "正文">]>'
        "<article><body><p>&x;</p></body></article>",
        encoding="utf-8",
    )
    assert classify_import_urls([entity.as_uri()]) == []


def test_title_only_metadata_only_and_empty_rejected(tmp_path):
    title_only = tmp_path / "a.nxml"
    title_only.write_text(
        "<article><front><article-meta><title-group>"
        "<article-title>空论文</article-title></title-group>"
        "</article-meta></front><body></body></article>",
        encoding="utf-8",
    )
    assert classify_import_urls([title_only.as_uri()]) == []

    metadata_only = tmp_path / "b.nxml"
    metadata_only.write_text(
        "<article><front><article-meta><title-group>"
        "<article-title>只有元数据</article-title></title-group>"
        "<kwd-group><kwd>词</kwd></kwd-group>"
        "</article-meta></front></article>",
        encoding="utf-8",
    )
    assert classify_import_urls([metadata_only.as_uri()]) == []

    headings_only = tmp_path / "c.nxml"
    headings_only.write_text(
        "<article><body><sec><title>只有标题</title></sec></body></article>",
        encoding="utf-8",
    )
    assert classify_import_urls([headings_only.as_uri()]) == []

    empty = tmp_path / "d.nxml"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_empty_blocks_skipped_nested_blocks_not_doubled(tmp_path):
    path = tmp_path / "a.nxml"
    path.write_text(
        "<article><body><sec><title>节</title>"
        "<p>  </p><p></p>"
        "<list><list-item><p>项内段落</p></list-item></list>"
        "<boxed-text><p>框内段落</p></boxed-text>"
        "<p>正常段落</p>"
        "</sec></body></article>",
        encoding="utf-8",
    )
    assert _lines(path) == ["节", "项内段落", "框内段落", "正常段落"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    jats_path = folder / "2.nxml"
    jats_path.write_text(
        "<article><body><p>夹内正文。</p></body></article>",
        encoding="utf-8",
    )
    (folder / "3.nxml").write_text("<article><body><p>正文", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), jats_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_jats_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(
            "a.nxml",
            "<article><body><p>包内正文。</p></body></article>",
        )
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    paragraphs = "".join(f"<p>段{i}。</p>" for i in range(120_000))
    path = tmp_path / "big.nxml"
    path.write_text(
        f"<article><front><article-meta><title-group>"
        f"<article-title>大论文</article-title></title-group>"
        f"</article-meta></front><body>{paragraphs}</body></article>",
        encoding="utf-8",
    )
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "大论文"
    assert lines[-1] == "段99998。"


def test_cli_jats_accepted_bad_and_cap(tmp_path):
    path = tmp_path / "a.nxml"
    path.write_text(
        "<article><body><p>正文。</p></body></article>",
        encoding="utf-8",
    )
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "JATS 期刊论文 .nxml" in usage_text("0.0.0")

    bad = tmp_path / "bad.nxml"
    bad.write_text("<article><body><p>正文", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "JATS 期刊论文里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个JATS 期刊论文" in decision.stderr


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


def test_text_dialog_jats_expands_and_filter_lists_it(tmp_path):
    path = tmp_path / "a.nxml"
    path.write_text(
        "<article><body><p>正文。</p></body></article>",
        encoding="utf-8",
    )
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.dita *.ditamap *.nxml" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_jats(tmp_path):
    path = tmp_path / "a.nxml"
    path.write_text(
        "<article><body><p>正文。</p></body></article>",
        encoding="utf-8",
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_abstract_variants_and_element_citation(tmp_path):
    path = tmp_path / "a.nxml"
    path.write_text(
        "<article><front><article-meta><title-group>"
        "<article-title>题名</article-title></title-group>"
        "<abstract>摘要直述文字。</abstract>"
        '<trans-abstract xml:lang="en"><p>English abstract.</p></trans-abstract>'
        "</article-meta></front><body><p>正文。</p></body>"
        "<back><ref-list><ref><label>1</label>"
        "<element-citation><person-group><name>"
        "<surname>作者乙</surname></name></person-group>"
        "<article-title>引文题名</article-title>"
        "<source>期刊名</source><year>2021</year>"
        "</element-citation></ref></ref-list></back></article>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "题名",
        "摘要直述文字。",
        "English abstract.",
        "正文。",
        "1",
        "作者乙引文题名期刊名2021",
    ]


def test_namespaced_links_and_math_skipped(tmp_path):
    path = tmp_path / "a.nxml"
    path.write_text(
        '<article xmlns:xlink="http://www.w3.org/1999/xlink" '
        'xmlns:mml="http://www.w3.org/1998/Math/MathML">'
        '<body><p>见<ext-link xlink:href="https://example.org">外部链接</ext-link>'
        "与公式<inline-formula><mml:math><mml:mi>x</mml:mi></mml:math>"
        "</inline-formula>之后。</p></body></article>",
        encoding="utf-8",
    )
    assert _lines(path) == ["见外部链接与公式之后。"]
