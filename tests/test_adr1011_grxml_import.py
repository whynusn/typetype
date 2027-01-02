"""SRGS 语法 .grxml 导入（ADR-1011）。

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
（ADR-1005）、XSLT（ADR-1006）、XProc
（ADR-1007）、XQuery（ADR-1008）、SCXML
（ADR-1009）与 VoiceXML（ADR-1010），唯
SRGS XML 形语法 .grxml 全路不认——语音
识别语法只能在文本编辑器里逐行看。格式
是 grammar 根下的 rule 规则、one-of/
item 择一与项、ruleref 引用、token 词、
tag 标签与 example 例句。改：有界解析抽
规则与择一成单个纯文本 .txt 进同一缓存
与文本预览队列；顶层拖放/粘贴/命令行/
转发、文本对话框、文件夹内成员都认；语
法损坏/没有规则/没有可抽文字不认，压缩
包内成员不递归。测试数据手写同形结构
（含按键语法/外部引用/GBK 编码）。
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
    '<grammar version="1.0" mode="voice" root="main" xml:lang="zh-CN"'
    ' tag-format="semantics/1.0"'
    ' xmlns="http://www.w3.org/2001/06/grammar">\n'
    '  <meta name="author" content="图书馆"/>\n'
    '  <lexicon uri="dict/pron.pls" type="application/pls+xml"/>\n'
    '  <rule id="main" scope="public">\n'
    "    <one-of>\n"
    "      <item>借书<tag>out.action='borrow';</tag></item>\n"
    '      <item weight="0.5">还书</item>\n'
    "    </one-of>\n"
    '    <ruleref uri="#code"/>\n'
    "    <example>借书 一二三</example>\n"
    "  </rule>\n"
    '  <rule id="code">\n'
    '    <item repeat="1-"><token>数字</token></item>\n'
    '    <ruleref special="GARBAGE"/>\n'
    "  </rule>\n"
    "</grammar>\n"
)
_EXPECTED = [
    "语音语法 版本 1.0 模式 voice 根规则 main 语言 zh-CN 标签格式 semantics/1.0",
    "元信息 author 图书馆",
    "词典 pron.pls application/pls+xml",
    "规则 main public",
    "择一",
    "项",
    "借书",
    "标签 out.action='borrow';",
    "项 权重 0.5",
    "还书",
    "引用规则 #code",
    "例 借书 一二三",
    "规则 code",
    "项 重复 1-",
    "词 数字",
    "引用规则 GARBAGE",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_rule_one_of_ruleref_example(tmp_path):
    path = _write_doc(tmp_path / "borrow.grxml")
    assert _lines(path) == _EXPECTED


def test_dtmf_nested_external_foreign_no_namespace(tmp_path):
    document = (
        '<grammar version="1.0" mode="dtmf"'
        ' xmlns:doc="http://example.com/doc">\n'
        "  <metadata><doc:note>按键语法</doc:note></metadata>\n"
        '  <rule id="menu" scope="private">\n'
        "    请按键\n"
        '    <item repeat="0-1" repeat-prob="0.8">\n'
        "      <one-of>\n"
        "        <item>一</item>\n"
        "        <item>二</item>\n"
        "      </one-of>\n"
        "    </item>\n"
        '    <ruleref uri="grammar/common.grxml#digits"'
        ' type="application/srgs+xml"/>\n'
        '    <ruleref special="NULL"/>\n'
        "  </rule>\n"
        "</grammar>\n"
    )
    path = _write_doc(tmp_path / "menu.grxml", document)
    assert _lines(path) == [
        "语音语法 版本 1.0 模式 dtmf",
        "按键语法",
        "规则 menu private",
        "请按键",
        "项 重复 0-1 重复概率 0.8",
        "择一",
        "项",
        "一",
        "项",
        "二",
        "引用规则 common.grxml application/srgs+xml",
        "引用规则 NULL",
    ]


def test_base_root_tag_token_lang(tmp_path):
    document = (
        '<grammar version="1.0" root="r" base="res/base.grxml"'
        ' xmlns="http://www.w3.org/2001/06/grammar">\n'
        "  <tag>out = {};</tag>\n"
        '  <rule id="r"><token xml:lang="en-US">hello</token> 世界</rule>\n'
        "</grammar>\n"
    )
    path = _write_doc(tmp_path / "hello.grxml", document)
    assert _lines(path) == [
        "语音语法 版本 1.0 根规则 r 基址 base.grxml",
        "标签 out = {};",
        "规则 r",
        "词 hello en-US",
        "世界",
    ]


def test_gbk_encoded_grxml(tmp_path):
    document = (
        '<?xml version="1.0" encoding="gbk"?>\n'
        '<grammar version="1.0" root="main"'
        ' xmlns="http://www.w3.org/2001/06/grammar">\n'
        '  <rule id="main">中文语音语法</rule>\n'
        "</grammar>\n"
    )
    path = tmp_path / "demo.grxml"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "语音语法 版本 1.0 根规则 main",
        "规则 main",
        "中文语音语法",
    ]


def test_bad_shape_and_no_text_rejected(tmp_path):
    head = '<grammar version="1.0" xmlns="http://www.w3.org/2001/06/grammar">'
    rule = '<rule id="a">你好</rule>'
    cases = {
        "empty.grxml": "",
        "plain.grxml": "这不是语音语法",
        "wrong-root.grxml": "<vxml/>",
        "wrong-ns.grxml": (
            '<grammar version="1.0" xmlns="http://example.com/other">'
            + rule
            + "</grammar>"
        ),
        "no-version.grxml": (
            '<grammar xmlns="http://www.w3.org/2001/06/grammar">' + rule + "</grammar>"
        ),
        "bad-mode.grxml": (
            '<grammar version="1.0" mode="text"'
            ' xmlns="http://www.w3.org/2001/06/grammar">' + rule + "</grammar>"
        ),
        "no-rule.grxml": head + '<meta name="a" content="b"/></grammar>',
        "rule-no-id.grxml": head + "<rule>你好</rule></grammar>",
        "dup-id.grxml": head + rule + rule + "</grammar>",
        "root-missing.grxml": (
            '<grammar version="1.0" root="nope"'
            ' xmlns="http://www.w3.org/2001/06/grammar">' + rule + "</grammar>"
        ),
        "bad-scope.grxml": (head + '<rule id="a" scope="global">你好</rule></grammar>'),
        "rule-empty.grxml": head + '<rule id="a"/></grammar>',
        "rule-tag-only.grxml": (
            head + '<rule id="a"><tag>out=1;</tag></rule></grammar>'
        ),
        "rule-example-only.grxml": (
            head + '<rule id="a"><example>你好</example></rule></grammar>'
        ),
        "one-of-empty.grxml": (head + '<rule id="a"><one-of/></rule></grammar>'),
        "one-of-non-item.grxml": (
            head
            + '<rule id="a"><one-of><token>一</token></one-of></rule>'
            + "</grammar>"
        ),
        "item-empty.grxml": head + '<rule id="a"><item/></rule></grammar>',
        "item-tag-only.grxml": (
            head + '<rule id="a"><item><tag>out=1;</tag></item></rule></grammar>'
        ),
        "bad-repeat.grxml": (
            head + '<rule id="a"><item repeat="many">一</item></rule></grammar>'
        ),
        "bad-weight.grxml": (
            head + '<rule id="a"><item weight="heavy">一</item></rule></grammar>'
        ),
        "ruleref-empty.grxml": (head + '<rule id="a"><ruleref/></rule></grammar>'),
        "ruleref-bad-special.grxml": (
            head + '<rule id="a"><ruleref special="ANY"/></rule></grammar>'
        ),
        "token-empty.grxml": (head + '<rule id="a"><token/></rule></grammar>'),
        "tag-empty.grxml": (head + '<rule id="a">你好<tag/></rule></grammar>'),
        "example-empty.grxml": (head + '<rule id="a">你好<example/></rule></grammar>'),
        "lexicon-no-uri.grxml": head + "<lexicon/>" + rule + "</grammar>",
        "meta-no-content.grxml": (head + '<meta name="author"/>' + rule + "</grammar>"),
        "unknown.grxml": head + "<frobnicate/>" + rule + "</grammar>",
        "unknown-in-rule.grxml": (
            head + '<rule id="a"><prompt>你好</prompt></rule></grammar>'
        ),
        "broken.grxml": "<grammar><rule",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.grxml")
    (folder / "3.grxml").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_grxml_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.grxml")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.grxml")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_grxml_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "borrow.grxml")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SRGS 语法 .grxml" in usage_text("0.0.0")

    bad = tmp_path / "bad.grxml"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SRGS 语法里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SRGS 语法" in decision.stderr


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


def test_text_dialog_grxml_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "borrow.grxml")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["borrow.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.GRXML")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
