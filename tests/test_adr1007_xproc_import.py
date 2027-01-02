"""XProc 管道导入（ADR-1007）。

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
YANG（ADR-1003）、ASN.1（ADR-1004）、WSDL
（ADR-1005）与 XSLT（ADR-1006），唯 XProc
.xpl 全路不认——管道只能在文本编辑器里逐
行看。格式是 declare-step/pipeline 下的
input/output 端口、option/variable 与按文
档序串联的步骤。改：有界解析抽步骤与端口
成单个纯文本 .txt 进同一缓存与文本预览队
列；顶层拖放/粘贴/命令行/转发、文本对话
框、文件夹内成员都认；语法损坏/没有步骤/
没有可抽文字不认，压缩包内成员不递归。测
试数据手写同形结构（含 1.0 pipeline/自定
义步/GBK 编码）。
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
    '<p:declare-step version="3.0" type="ex:main"'
    ' xmlns:p="http://www.w3.org/ns/xproc"'
    ' xmlns:ex="http://example.com/ex">\n'
    "  <p:documentation>图书目录管道</p:documentation>\n"
    '  <p:import href="lib/common.xpl"/>\n'
    '  <p:input port="source" primary="true"/>\n'
    '  <p:output port="result" primary="true"/>\n'
    '  <p:option name="title" select="\'图书\'"/>\n'
    '  <p:variable name="limit" select="100"/>\n'
    '  <p:load name="load" href="data/catalog.xml"/>\n'
    '  <p:xslt name="render">\n'
    '    <p:with-input port="stylesheet" href="style/catalog.xsl"/>\n'
    '    <p:with-option name="title" select="$title"/>\n'
    "  </p:xslt>\n"
    '  <p:for-each name="each">\n'
    '    <p:iteration-source select="/catalog/book"/>\n'
    '    <p:identity name="keep"/>\n'
    "  </p:for-each>\n"
    "  <p:choose>\n"
    '    <p:when test="/catalog/book">\n'
    '      <p:store href="out/result.html"/>\n'
    "    </p:when>\n"
    "    <p:otherwise>\n"
    '      <p:error code="ex:empty"/>\n'
    "    </p:otherwise>\n"
    "  </p:choose>\n"
    "</p:declare-step>\n"
)
_EXPECTED = [
    "步骤声明 ex:main 版本 3.0",
    "说明 图书目录管道",
    "导入 common.xpl",
    "输入端口 source true",
    "输出端口 result true",
    "选项 title '图书'",
    "变量 limit 100",
    "加载 load catalog.xml",
    "XSLT转换 render",
    "输入绑定 stylesheet catalog.xsl",
    "选项绑定 title $title",
    "逐个 each",
    "迭代源 /catalog/book",
    "恒等 keep",
    "选择",
    "当 /catalog/book",
    "存储 result.html",
    "否则",
    "报错 ex:empty",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_declare_step_ports_options_steps(tmp_path):
    path = _write_doc(tmp_path / "catalog.xpl")
    assert _lines(path) == _EXPECTED


def test_pipeline_1_0_pipe_inline_custom_step(tmp_path):
    document = (
        '<p:pipeline version="1.0" name="main"'
        ' xmlns:p="http://www.w3.org/ns/xproc"'
        ' xmlns:ex="http://example.com/ex">\n'
        '  <p:input port="source"/>\n'
        '  <p:output port="result">\n'
        '    <p:pipe step="tidy" port="result"/>\n'
        "  </p:output>\n"
        '  <ex:tidy name="tidy">\n'
        '    <p:input port="source">\n'
        "      <p:inline><book>书名</book></p:inline>\n"
        "    </p:input>\n"
        '    <p:with-param name="mode" select="\'fast\'"/>\n'
        '    <p:log port="result" href="logs/tidy.xml"/>\n'
        "  </ex:tidy>\n"
        "  <p:try>\n"
        '    <p:validate-with-xml-schema name="check"/>\n'
        '    <p:catch code="err:XD0030">\n'
        '      <p:identity name="fallback"/>\n'
        "    </p:catch>\n"
        "  </p:try>\n"
        "</p:pipeline>\n"
    )
    path = _write_doc(tmp_path / "legacy.xpl", document)
    assert _lines(path) == [
        "管道 main 版本 1.0",
        "输入端口 source",
        "输出端口 result",
        "管道 tidy result",
        "步骤 tidy",
        "输入端口 source",
        "内联",
        "书名",
        "参数绑定 mode 'fast'",
        "日志 result tidy.xml",
        "尝试",
        "模式校验 check",
        "捕获 err:XD0030",
        "恒等 fallback",
    ]


def test_library_nested_declare_and_foreign_doc(tmp_path):
    document = (
        '<p:library version="3.0"'
        ' xmlns:p="http://www.w3.org/ns/xproc"'
        ' xmlns:doc="http://example.com/doc">\n'
        "  <doc:note>管道库说明</doc:note>\n"
        '  <p:declare-step type="ex:shout">\n'
        '    <p:input port="source"/>\n'
        '    <p:output port="result"/>\n'
        '    <p:string-replace match="a" replacement="A"/>\n'
        "  </p:declare-step>\n"
        "</p:library>\n"
    )
    path = _write_doc(tmp_path / "lib.xpl", document)
    assert _lines(path) == [
        "管道库 版本 3.0",
        "管道库说明",
        "步骤声明 ex:shout",
        "输入端口 source",
        "输出端口 result",
        "字符串替换 a A",
    ]


def test_gbk_encoded_xproc(tmp_path):
    document = (
        '<?xml version="1.0" encoding="gbk"?>\n'
        '<p:pipeline version="1.0"'
        ' xmlns:p="http://www.w3.org/ns/xproc">\n'
        "  <p:documentation>中文管道</p:documentation>\n"
        '  <p:identity name="keep"/>\n'
        "</p:pipeline>\n"
    )
    path = tmp_path / "demo.xpl"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == ["管道 版本 1.0", "说明 中文管道", "恒等 keep"]


def test_bad_shape_and_no_text_rejected(tmp_path):
    head = '<p:pipeline version="1.0" xmlns:p="http://www.w3.org/ns/xproc">'
    cases = {
        "empty.xpl": "",
        "plain.xpl": "这不是管道",
        "wrong-root.xpl": "<schema/>",
        "wrong-ns.xpl": (
            '<pipeline version="1.0" xmlns="http://example.com/other">'
            "<identity/></pipeline>"
        ),
        "no-version.xpl": (
            '<p:pipeline xmlns:p="http://www.w3.org/ns/xproc">'
            '<p:identity name="keep"/></p:pipeline>'
        ),
        "doc-only.xpl": head
        + "<p:documentation>只有说明</p:documentation></p:pipeline>",
        "input-no-name.xpl": head + "<p:input/><p:identity/></p:pipeline>",
        "option-no-name.xpl": head + "<p:option/><p:identity/></p:pipeline>",
        "import-no-href.xpl": head + "<p:import/><p:identity/></p:pipeline>",
        "when-no-test.xpl": (
            head + "<p:choose><p:when><p:identity/></p:when></p:choose></p:pipeline>"
        ),
        "choose-no-when.xpl": (
            head
            + "<p:choose><p:otherwise><p:identity/></p:otherwise></p:choose>"
            + "</p:pipeline>"
        ),
        "if-no-test.xpl": head + "<p:if><p:identity/></p:if></p:pipeline>",
        "viewport-no-match.xpl": (
            head + "<p:viewport><p:identity/></p:viewport></p:pipeline>"
        ),
        "try-no-catch.xpl": head + "<p:try><p:identity/></p:try></p:pipeline>",
        "unknown-step.xpl": head + "<p:frobnicate/></p:pipeline>",
        "broken.xpl": "<p:pipeline><p:identity",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.xpl")
    (folder / "3.xpl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_xproc_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.xpl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.xpl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_xproc_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "catalog.xpl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "XProc .xpl" in usage_text("0.0.0")

    bad = tmp_path / "bad.xpl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "XProc 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个XProc" in decision.stderr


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


def test_text_dialog_xproc_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "catalog.xpl")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["catalog.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.XPL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
