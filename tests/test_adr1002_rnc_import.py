"""RELAX NG 紧凑语法导入（ADR-1002）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）、Cap'n Proto
（ADR-994）、FlatBuffers（ADR-995）、Avro
（ADR-996）、XML Schema（ADR-998）、RELAX NG
XML 形（ADR-999）、Schematron（ADR-1000）与
DTD（ADR-1001），唯 RELAX NG 紧凑语法 .rnc
全路不认——模式定义文件只能在文本编辑器里逐行
看。格式是 namespace/datatypes 声明、include
包含、start 与命名定义、element/attribute 名
类与组合器，# 注释与 a:documentation 注解是
人写的说明。
改：有界解析抽定义与元素成单个纯文本 .txt 进同
一缓存与文本预览队列；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；语法损坏/没
有开始或命名定义/没有可抽文字不认，压缩包内成
员不递归。测试数据手写同形结构（含注释/命名空
间/组合器/数据类型/包含/GBK 编码）。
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


_GRAMMAR = (
    "# 订单模式\n"
    'namespace a = "http://relaxng.org/ns/compatibility/annotations/1.0"\n'
    'default namespace = "订单.服务"\n'
    "start = 订单\n"
    "订单 =\n"
    "  element 订单 {\n"
    '    [ a:defaultValue = "CNY" ]\n'
    "    attribute 币种 { text },\n"
    "    element 编号 { text },\n"
    "    明细*\n"
    "  }\n"
)
_EXPECTED = [
    "订单模式",
    "命名空间 a http://relaxng.org/ns/compatibility/annotations/1.0",
    "默认命名空间 订单.服务",
    "开始",
    "引用 订单",
    "定义 订单",
    "元素 订单",
    "组",
    "属性 币种 默认 CNY",
    "文本",
    "元素 编号",
    "文本",
    "引用 明细",
    "零或多",
]


def _write_doc(path, document=_GRAMMAR):
    path.write_text(document, encoding="utf-8")
    return path


def test_start_define_and_element(tmp_path):
    path = _write_doc(tmp_path / "order.rnc")
    assert _lines(path) == _EXPECTED


def test_choice_data_and_value(tmp_path):
    document = (
        'datatypes xsd = "http://www.w3.org/2001/XMLSchema-datatypes"\n'
        "start = 状态 | 金额\n"
        '状态 = element 状态 { "待付" | "已付" }\n'
        "金额 = element 金额 {\n"
        '  xsd:decimal { fractionDigits = "2" }\n'
        "}\n"
    )
    path = _write_doc(tmp_path / "state.rnc", document)
    assert _lines(path) == [
        "数据类型 xsd http://www.w3.org/2001/XMLSchema-datatypes",
        "开始",
        "选择",
        "引用 状态",
        "引用 金额",
        "定义 状态",
        "元素 状态",
        "选择",
        "值 待付",
        "值 已付",
        "定义 金额",
        "元素 金额",
        "数据 xsd:decimal",
        "参数 fractionDigits 2",
    ]


def test_name_class_except_and_combinators(tmp_path):
    document = (
        "start = element * - 订单 {\n"
        "  attribute ns:* { text }?,\n"
        "  mixed { element 备注 { text }+ },\n"
        "  list { xsd:integer+ },\n"
        "  (empty & notAllowed)\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "any.rnc", document)
    assert _lines(path) == [
        "开始",
        "元素 * - 订单",
        "组",
        "属性 ns:*",
        "文本",
        "可选",
        "混合",
        "元素 备注",
        "文本",
        "一或多",
        "列表",
        "数据 xsd:integer",
        "一或多",
        "交叠",
        "空",
        "不允许",
    ]


def test_include_div_grammar_and_merge_ops(tmp_path):
    document = (
        'include "defs/common.rnc" {\n'
        "  start |= 附录\n"
        "}\n"
        "div {\n"
        "  附录 = element 附录 { text }\n"
        "}\n"
        "扩展 &= grammar {\n"
        "  start = element 扩展 { parent 附录 }\n"
        "}\n"
        '外部模式 = external "other/extra.rnc"\n'
    )
    path = _write_doc(tmp_path / "main.rnc", document)
    assert _lines(path) == [
        "包含 common.rnc",
        "开始 |=",
        "引用 附录",
        "分段",
        "定义 附录",
        "元素 附录",
        "文本",
        "定义 扩展 &=",
        "语法",
        "开始",
        "元素 扩展",
        "父引用 附录",
        "定义 外部模式",
        "外部 extra.rnc",
    ]


def test_documentation_annotation_and_typed_value(tmp_path):
    document = (
        '[ a:documentation [ "数量说明" ] ]\n'
        'start = element 数量 { xsd:integer "5" }\n'
        '名称 = element 名称 { string - "" }\n'
    )
    path = _write_doc(tmp_path / "doc.rnc", document)
    assert _lines(path) == [
        "数量说明",
        "开始",
        "元素 数量",
        "值 xsd:integer 5",
        "定义 名称",
        "元素 名称",
        "数据 string",
        "除外",
        '值 ""',
    ]


def test_gbk_encoded_rnc(tmp_path):
    path = tmp_path / "order.rnc"
    path.write_bytes(_GRAMMAR.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.rnc": "",
        "plain.rnc": "这不是模式",
        "comment-only.rnc": "# 只有说明\n",
        "namespace-only.rnc": 'namespace a = "urn:x"\n',
        "include-only.rnc": 'include "common.rnc"\n',
        "no-pattern.rnc": "start =\n",
        "unbalanced.rnc": "start = element 订单 { text\n",
        "mixed-separators.rnc": "start = 甲, 乙 | 丙\n",
        "keyword-name.rnc": "start = element text { text }\n",
        "bad-datatype.rnc": "start = element 甲 { xsd:* }\n",
        "empty-params.rnc": "start = element 甲 { xsd:string { } }\n",
        "unterminated-string.rnc": 'start = element 甲 { "待付 }\n',
        "unterminated-annotation.rnc": '[ a:documentation [ "说明" ]\n',
        "trailing.rnc": _GRAMMAR + "多余\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.rnc")
    (folder / "3.rnc").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_rnc_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.rnc")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.rnc")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_rnc_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "order.rnc")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "RELAX NG 紧凑语法 .rnc" in usage_text("0.0.0")

    bad = tmp_path / "bad.rnc"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "RELAX NG 紧凑语法里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个RELAX NG 紧凑语法" in decision.stderr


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


def test_text_dialog_rnc_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "order.rnc")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.RNC")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
