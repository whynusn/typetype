"""RELAX NG 导入（ADR-999）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）、Cap'n Proto
（ADR-994）、FlatBuffers（ADR-995）、Avro
（ADR-996）与 XML Schema（ADR-998），唯 RELAX
NG .rng 全路不认——模式定义文件只能在文本编辑器
里逐行看。格式是 XML 形 grammar/start/define
命名定义、element/attribute 名类与组合器，
a:documentation 是人写的说明。
改：有界解析抽定义与元素成单个纯文本 .txt 进同
一缓存与文本预览队列；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；XML 损坏/根
不是 grammar/没有命名定义/没有可抽文字不认，
压缩包内成员不递归。测试数据手写同形结构（含
documentation/命名空间/组合器/数据类型/包含/
GBK 编码声明）。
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
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<grammar xmlns="http://relaxng.org/ns/structure/1.0"'
    ' xmlns:a="http://relaxng.org/ns/compatibility/annotations/1.0"'
    ' ns="订单.服务">\n'
    "  <a:documentation>订单模式</a:documentation>\n"
    '  <start><ref name="订单"/></start>\n'
    '  <define name="订单">\n'
    '    <element name="订单">\n'
    '      <attribute name="币种" a:defaultValue="CNY">'
    "<text/></attribute>\n"
    "      <group>\n"
    '        <element name="编号"><text/></element>\n'
    '        <zeroOrMore><ref name="明细"/></zeroOrMore>\n'
    "      </group>\n"
    "    </element>\n"
    "  </define>\n"
    "</grammar>\n"
)
_EXPECTED = [
    "订单模式",
    "命名空间 订单.服务",
    "开始",
    "引用 订单",
    "定义 订单",
    "元素 订单",
    "属性 币种 默认 CNY",
    "文本",
    "组",
    "元素 编号",
    "文本",
    "零或多",
    "引用 明细",
]


def _write_doc(path, document=_GRAMMAR):
    path.write_text(document, encoding="utf-8")
    return path


def test_start_define_and_element(tmp_path):
    path = _write_doc(tmp_path / "order.rng")
    assert _lines(path) == _EXPECTED


def test_choice_data_and_value(tmp_path):
    document = (
        '<grammar xmlns="http://relaxng.org/ns/structure/1.0">'
        "<start><choice>"
        '<element name="状态"><choice>'
        "<value>待付</value><value>已付</value>"
        "</choice></element>"
        '<element name="金额">'
        '<data type="decimal" datatypeLibrary="http://www.w3.org/2001/XMLSchema-datatypes">'
        '<param name="fractionDigits">2</param>'
        "</data></element>"
        "</choice></start></grammar>"
    )
    path = _write_doc(tmp_path / "state.rng", document)
    assert _lines(path) == [
        "开始",
        "选择",
        "元素 状态",
        "选择",
        "值 待付",
        "值 已付",
        "元素 金额",
        "数据 decimal",
        "参数 fractionDigits 2",
    ]


def test_name_classes_and_except(tmp_path):
    document = (
        '<grammar xmlns="http://relaxng.org/ns/structure/1.0">'
        "<start><element><anyName>"
        '<except><nsName ns="内部.服务"/></except>'
        "</anyName><mixed><text/></mixed></element></start>"
        '<define name="备注" combine="interleave">'
        "<element><name>备注</name><empty/></element>"
        "</define></grammar>"
    )
    path = _write_doc(tmp_path / "any.rng", document)
    assert _lines(path) == [
        "开始",
        "元素 任意名 除外 命名空间名 内部.服务",
        "混合",
        "文本",
        "定义 备注 合并 交错",
        "元素 备注",
        "空",
    ]


def test_include_parent_and_external_ref(tmp_path):
    document = (
        '<grammar xmlns="http://relaxng.org/ns/structure/1.0">'
        '<include href="common.rng">'
        '<define name="审计"><element name="创建人"><text/></element></define>'
        "</include>"
        "<start><interleave>"
        '<parentRef name="单据"/>'
        '<externalRef href="customer.rng"/>'
        '<optional><element name="备注"><notAllowed/></element></optional>'
        "</interleave></start></grammar>"
    )
    path = _write_doc(tmp_path / "svc.rng", document)
    assert _lines(path) == [
        "包含 common.rng",
        "定义 审计",
        "元素 创建人",
        "文本",
        "开始",
        "交错",
        "父引用 单据",
        "外部引用 customer.rng",
        "可选",
        "元素 备注",
        "不允许",
    ]


def test_list_and_one_or_more(tmp_path):
    document = (
        '<grammar xmlns="http://relaxng.org/ns/structure/1.0">'
        '<define name="标签表"><element name="标签">'
        "<list><oneOrMore>"
        '<data type="string"><except><value>空</value></except></data>'
        "</oneOrMore></list></element></define>"
        '<start><ref name="标签表"/></start></grammar>'
    )
    path = _write_doc(tmp_path / "tags.rng", document)
    assert _lines(path) == [
        "定义 标签表",
        "元素 标签",
        "列表",
        "一或多",
        "数据 string",
        "除外",
        "值 空",
        "开始",
        "引用 标签表",
    ]


def test_gbk_declared_grammar(tmp_path):
    document = _GRAMMAR.replace('encoding="UTF-8"', 'encoding="GBK"')
    path = tmp_path / "order.rng"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.rng": "",
        "plain.rng": "这不是模式",
        "wrong-root.rng": "<html><body>正文</body></html>",
        "no-defs.rng": (
            '<grammar xmlns="http://relaxng.org/ns/structure/1.0" ns="空.服务"/>'
        ),
        "include-only.rng": (
            '<grammar xmlns="http://relaxng.org/ns/structure/1.0">'
            '<include href="common.rng"/></grammar>'
        ),
        "nameless-define.rng": (
            '<grammar xmlns="http://relaxng.org/ns/structure/1.0">'
            '<define><element name="订单"/></define></grammar>'
        ),
        "nameless-element.rng": (
            '<grammar xmlns="http://relaxng.org/ns/structure/1.0">'
            "<start><element><text/></element></start></grammar>"
        ),
        "bad-combine.rng": (
            '<grammar xmlns="http://relaxng.org/ns/structure/1.0">'
            '<define name="甲" combine="sideways">'
            '<element name="乙"/></define></grammar>'
        ),
        "unknown-child.rng": (
            '<grammar xmlns="http://relaxng.org/ns/structure/1.0"><whatever/></grammar>'
        ),
        "entity.rng": (
            '<!DOCTYPE grammar [<!ENTITY x "膨胀">]>'
            '<grammar xmlns="http://relaxng.org/ns/structure/1.0">'
            '<start><element name="订单"/></start></grammar>'
        ),
        "trailing.rng": _GRAMMAR + "多余",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.rng")
    (folder / "3.rng").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_rng_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.rng")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.rng")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_rng_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "order.rng")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "RELAX NG .rng" in usage_text("0.0.0")

    bad = tmp_path / "bad.rng"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "RELAX NG 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个RELAX NG" in decision.stderr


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


def test_text_dialog_rng_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "order.rng")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.RNG")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
