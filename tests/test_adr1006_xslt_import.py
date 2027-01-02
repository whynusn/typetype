"""XSLT 样式表导入（ADR-1006）。

盘点：建模/语义侧已认 OWL（ADR-985）、
Turtle（ADR-986）、JSON-LD（ADR-987）、
N-Triples/N-Quads（ADR-988）、TriG
（ADR-989）、SPARQL（ADR-990）、GraphQL
（ADR-991）、Protobuf（ADR-992）、Thrift
（ADR-993）、Cap'n Proto（ADR-994）、
FlatBuffers（ADR-995）、Avro（ADR-996）、
XML Schema（ADR-998）、RELAX NG XML 形
（ADR-999）、Schematron（ADR-1000）、DTD
（ADR-1001）、RELAX NG 紧凑语法（ADR-1002）、
YANG（ADR-1003）、ASN.1（ADR-1004）与 WSDL
（ADR-1005），唯 XSLT .xsl/.xslt 全路不认
——样式表只能在文本编辑器里逐行看。格式是
stylesheet/transform 下的 template/param/
variable 与字面结果文字。
改：有界解析抽模板与指令成单个纯文本 .txt
进同一缓存与文本预览队列；顶层拖放/粘贴/
命令行/转发、文本对话框、文件夹内成员都
认；语法损坏/没有模板或函数/没有可抽文字
不认，压缩包内成员不递归。测试数据手写
同形结构（含 2.0 函数/简式样式表/GBK 编码）。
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


_DOCUMENT = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<xsl:stylesheet version="1.0"'
    ' xmlns:xsl="http://www.w3.org/1999/XSL/Transform">\n'
    '  <xsl:import href="common.xsl"/>\n'
    '  <xsl:output method="html" encoding="UTF-8"/>\n'
    '  <xsl:param name="title">图书目录</xsl:param>\n'
    '  <xsl:key name="by-author" match="book" use="author"/>\n'
    '  <xsl:strip-space elements="catalog"/>\n'
    '  <xsl:template match="/">\n'
    "    <html><body>\n"
    '      <h1><xsl:value-of select="$title"/></h1>\n'
    '      <xsl:apply-templates select="catalog/book">\n'
    '        <xsl:sort select="price" order="descending"/>\n'
    "      </xsl:apply-templates>\n"
    '      <xsl:call-template name="footer"/>\n'
    "    </body></html>\n"
    "  </xsl:template>\n"
    '  <xsl:template match="book">\n'
    '    <xsl:variable name="label" select="concat(title, author)"/>\n'
    '    <p>书名：<xsl:value-of select="$label"/></p>\n'
    '    <xsl:if test="price &gt; 100">\n'
    "      <p>贵价书</p>\n"
    "    </xsl:if>\n"
    "    <xsl:choose>\n"
    '      <xsl:when test="stock">有库存</xsl:when>\n'
    "      <xsl:otherwise>缺货</xsl:otherwise>\n"
    "    </xsl:choose>\n"
    '    <xsl:for-each select="tag">\n'
    '      <span><xsl:value-of select="."/></span>\n'
    "    </xsl:for-each>\n"
    "  </xsl:template>\n"
    '  <xsl:template name="footer">\n'
    "    <p>页脚说明</p>\n"
    "    <xsl:message>生成完成</xsl:message>\n"
    "  </xsl:template>\n"
    "</xsl:stylesheet>\n"
)
_EXPECTED = [
    "样式表 版本 1.0",
    "导入 common.xsl",
    "输出 html UTF-8",
    "参数 title",
    "图书目录",
    "键 by-author book author",
    "去除空白 catalog",
    "模板 /",
    "取值 $title",
    "应用模板 catalog/book",
    "排序 price descending",
    "调用模板 footer",
    "模板 book",
    "变量 label concat(title, author)",
    "书名：",
    "取值 $label",
    "条件 price > 100",
    "贵价书",
    "当 stock",
    "有库存",
    "否则",
    "缺货",
    "逐个 tag",
    "取值 .",
    "模板 名称 footer",
    "页脚说明",
    "消息",
    "生成完成",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_stylesheet_template_param_key_instructions(tmp_path):
    path = _write_doc(tmp_path / "catalog.xsl")
    assert _lines(path) == _EXPECTED


def test_xslt2_function_group_analyze(tmp_path):
    document = (
        '<xsl:transform version="2.0"'
        ' xmlns:xsl="http://www.w3.org/1999/XSL/Transform"'
        ' xmlns:fn="http://example.com/fn">\n'
        '  <xsl:function name="fn:double" as="xs:integer">\n'
        '    <xsl:param name="n" as="xs:integer"/>\n'
        '    <xsl:sequence select="$n * 2"/>\n'
        "  </xsl:function>\n"
        '  <xsl:template match="orders" mode="report">\n'
        '    <xsl:for-each-group select="order" group-by="region">\n'
        '      <h2><xsl:value-of select="current-grouping-key()"/></h2>\n'
        "    </xsl:for-each-group>\n"
        '    <xsl:analyze-string select="note" regex="[0-9]+">\n'
        "      <xsl:matching-substring>数字</xsl:matching-substring>\n"
        "      <xsl:non-matching-substring>文字</xsl:non-matching-substring>\n"
        "    </xsl:analyze-string>\n"
        "  </xsl:template>\n"
        "</xsl:transform>\n"
    )
    path = _write_doc(tmp_path / "report.xslt", document)
    assert _lines(path) == [
        "样式表 版本 2.0",
        "函数 fn:double xs:integer",
        "参数 n xs:integer",
        "序列 $n * 2",
        "模板 orders 模式 report",
        "分组 order region",
        "取值 current-grouping-key()",
        "分析字符串 note [0-9]+",
        "匹配子串",
        "数字",
        "非匹配子串",
        "文字",
    ]


def test_simplified_stylesheet_and_foreign_doc(tmp_path):
    simplified = (
        '<html xsl:version="1.0"'
        ' xmlns:xsl="http://www.w3.org/1999/XSL/Transform">'
        "<body><h1>简式标题</h1>"
        '<p><xsl:value-of select="name"/></p>'
        "</body></html>"
    )
    path = _write_doc(tmp_path / "simple.xsl", simplified)
    assert _lines(path) == ["样式表 版本 1.0", "简式标题", "取值 name"]

    document = (
        '<xsl:stylesheet version="1.0"'
        ' xmlns:xsl="http://www.w3.org/1999/XSL/Transform"'
        ' xmlns:doc="http://example.com/doc">\n'
        "  <doc:note>样式说明文字</doc:note>\n"
        '  <xsl:attribute-set name="box">\n'
        '    <xsl:attribute name="class">boxed</xsl:attribute>\n'
        "  </xsl:attribute-set>\n"
        '  <xsl:template match="item">条目</xsl:template>\n'
        "</xsl:stylesheet>\n"
    )
    path = _write_doc(tmp_path / "noted.xsl", document)
    assert _lines(path) == [
        "样式表 版本 1.0",
        "样式说明文字",
        "属性集 box",
        "属性 class",
        "boxed",
        "模板 item",
        "条目",
    ]


def test_gbk_encoded_xslt(tmp_path):
    document = (
        '<?xml version="1.0" encoding="gbk"?>\n'
        '<xsl:stylesheet version="1.0"'
        ' xmlns:xsl="http://www.w3.org/1999/XSL/Transform">\n'
        '  <xsl:template match="/">中文标题</xsl:template>\n'
        "</xsl:stylesheet>\n"
    )
    path = tmp_path / "demo.xsl"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == ["样式表 版本 1.0", "模板 /", "中文标题"]


def test_bad_shape_and_no_text_rejected(tmp_path):
    head = (
        '<xsl:stylesheet version="1.0"'
        ' xmlns:xsl="http://www.w3.org/1999/XSL/Transform">'
    )
    cases = {
        "empty.xsl": "",
        "plain.xsl": "这不是样式表",
        "wrong-root.xsl": "<schema/>",
        "wrong-ns.xsl": (
            '<stylesheet version="1.0" xmlns="http://example.com/other">'
            '<template match="/"/></stylesheet>'
        ),
        "no-version.xsl": (
            '<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform">'
            '<xsl:template match="/"/></xsl:stylesheet>'
        ),
        "doc-only.xsl": head + "<note>只有说明</note></xsl:stylesheet>",
        "template-no-match-name.xsl": head + "<xsl:template/></xsl:stylesheet>",
        "value-of-no-select.xsl": (
            head
            + '<xsl:template match="/"><xsl:value-of/></xsl:template>'
            + "</xsl:stylesheet>"
        ),
        "call-no-name.xsl": (
            head
            + '<xsl:template match="/"><xsl:call-template/></xsl:template>'
            + "</xsl:stylesheet>"
        ),
        "import-no-href.xsl": head + "<xsl:import/></xsl:stylesheet>",
        "key-no-use.xsl": (head + '<xsl:key name="k" match="book"/></xsl:stylesheet>'),
        "choose-no-when.xsl": (
            head
            + '<xsl:template match="/"><xsl:choose>'
            + "<xsl:otherwise>缺货</xsl:otherwise></xsl:choose>"
            + "</xsl:template></xsl:stylesheet>"
        ),
        "unknown-top.xsl": (
            head + '<xsl:template match="/"/><xsl:frobnicate/>' + "</xsl:stylesheet>"
        ),
        "unknown-instruction.xsl": (
            head
            + '<xsl:template match="/"><xsl:frobnicate/></xsl:template>'
            + "</xsl:stylesheet>"
        ),
        "broken.xsl": "<xsl:stylesheet><xsl:template",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.xsl")
    (folder / "3.xslt").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_xslt_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.xsl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.xsl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_xslt_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "catalog.xsl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "XSLT .xsl/.xslt" in usage_text("0.0.0")

    bad = tmp_path / "bad.xslt"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "XSLT 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个XSLT" in decision.stderr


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


def test_text_dialog_xslt_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "catalog.xslt")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["catalog.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.XSLT")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
