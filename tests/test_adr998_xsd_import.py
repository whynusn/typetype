"""XML Schema 导入（ADR-998）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）、Cap'n Proto
（ADR-994）、FlatBuffers（ADR-995）与 Avro
（ADR-996），唯 XML Schema .xsd 全路不认——模式
定义文件只能在文本编辑器里逐行看。格式是 XML 形
element/complexType/simpleType/attribute 命名
定义与 annotation/documentation 说明。
改：有界解析抽元素与类型成单个纯文本 .txt 进同
一缓存与文本预览队列；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；XML 损坏/根
不是 schema/没有命名定义/没有可抽文字不认，压
缩包内成员不递归。测试数据手写同形结构（含
documentation/命名空间/组合器/约束面/导入/键/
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


_SCHEMA = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"'
    ' targetNamespace="订单.服务">\n'
    "  <xs:annotation><xs:documentation>订单模式</xs:documentation>"
    "</xs:annotation>\n"
    '  <xs:element name="订单" type="订单类型"/>\n'
    '  <xs:complexType name="订单类型">\n'
    "    <xs:sequence>\n"
    '      <xs:element name="编号" type="xs:long"/>\n'
    '      <xs:element name="明细" type="明细类型"'
    ' minOccurs="0" maxOccurs="unbounded"/>\n'
    "    </xs:sequence>\n"
    '    <xs:attribute name="币种" type="xs:string"'
    ' use="required" default="CNY"/>\n'
    "  </xs:complexType>\n"
    "</xs:schema>\n"
)
_EXPECTED = [
    "订单模式",
    "模式 订单.服务",
    "元素 订单 订单类型",
    "复杂类型 订单类型",
    "序列",
    "元素 编号 long",
    "元素 明细 明细类型 出现 0..unbounded",
    "属性 币种 string 必填 默认 CNY",
]


def _write_doc(path, document=_SCHEMA):
    path.write_text(document, encoding="utf-8")
    return path


def test_element_and_complex_type(tmp_path):
    path = _write_doc(tmp_path / "order.xsd")
    assert _lines(path) == _EXPECTED


def test_simple_type_facets_and_union(tmp_path):
    document = (
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
        '<xs:simpleType name="状态">'
        "<xs:annotation><xs:documentation>订单状态</xs:documentation>"
        "</xs:annotation>"
        '<xs:restriction base="xs:string">'
        '<xs:enumeration value="待付"/>'
        '<xs:enumeration value="已付"/>'
        '<xs:maxLength value="8"/>'
        "</xs:restriction></xs:simpleType>"
        '<xs:simpleType name="编号或名">'
        '<xs:union memberTypes="xs:long xs:string"/>'
        "</xs:simpleType>"
        '<xs:simpleType name="标签表">'
        '<xs:list itemType="xs:string"/>'
        "</xs:simpleType>"
        "</xs:schema>"
    )
    path = _write_doc(tmp_path / "state.xsd", document)
    assert _lines(path) == [
        "订单状态",
        "简单类型 状态",
        "限制 string",
        "枚举值 待付",
        "枚举值 已付",
        "最长 8",
        "简单类型 编号或名",
        "联合 long string",
        "简单类型 标签表",
        "列表 string",
    ]


def test_anonymous_nested_and_choice(tmp_path):
    document = (
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
        '<xs:element name="轨迹"><xs:complexType><xs:choice>'
        '<xs:element name="点" type="点类型"/>'
        '<xs:element ref="线"/>'
        "</xs:choice></xs:complexType></xs:element>"
        "</xs:schema>"
    )
    path = _write_doc(tmp_path / "track.xsd", document)
    assert _lines(path) == [
        "元素 轨迹",
        "复杂类型 匿名",
        "选择",
        "元素 点 点类型",
        "元素 线 引用",
    ]


def test_groups_import_and_keys(tmp_path):
    document = (
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"'
        ' targetNamespace="订单.服务">'
        '<xs:import namespace="客户.服务" schemaLocation="customer.xsd"/>'
        '<xs:include schemaLocation="common.xsd"/>'
        '<xs:attributeGroup name="审计">'
        '<xs:attribute name="创建人" type="xs:string"/>'
        "</xs:attributeGroup>"
        '<xs:element name="订单"><xs:complexType>'
        '<xs:attributeGroup ref="审计"/>'
        "</xs:complexType>"
        '<xs:key name="订单键"><xs:selector xpath="明细"/>'
        '<xs:field xpath="@编号"/></xs:key>'
        "</xs:element>"
        "</xs:schema>"
    )
    path = _write_doc(tmp_path / "svc.xsd", document)
    assert _lines(path) == [
        "模式 订单.服务",
        "导入 客户.服务",
        "包含 common.xsd",
        "属性组 审计",
        "属性 创建人 string",
        "元素 订单",
        "复杂类型 匿名",
        "属性组 审计 引用",
        "键 订单键",
        "选择器 明细",
        "字段 @编号",
    ]


def test_extension_and_abstract(tmp_path):
    document = (
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
        '<xs:complexType name="单据" abstract="true"/>'
        '<xs:complexType name="发票"><xs:complexContent>'
        '<xs:extension base="单据"><xs:sequence>'
        '<xs:element name="税额" type="xs:decimal" nillable="true"/>'
        "</xs:sequence></xs:extension>"
        "</xs:complexContent></xs:complexType>"
        "</xs:schema>"
    )
    path = _write_doc(tmp_path / "doc.xsd", document)
    assert _lines(path) == [
        "复杂类型 单据 抽象",
        "复杂类型 发票",
        "扩展 单据",
        "序列",
        "元素 税额 decimal 可空",
    ]


def test_gbk_declared_schema(tmp_path):
    document = _SCHEMA.replace('encoding="UTF-8"', 'encoding="GBK"')
    path = tmp_path / "order.xsd"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.xsd": "",
        "plain.xsd": "这不是模式",
        "wrong-root.xsd": "<html><body>正文</body></html>",
        "no-defs.xsd": (
            '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"'
            ' targetNamespace="空.服务"/>'
        ),
        "import-only.xsd": (
            '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
            '<xs:import namespace="客户.服务"/></xs:schema>'
        ),
        "nameless-element.xsd": (
            '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
            '<xs:element type="xs:string"/></xs:schema>'
        ),
        "bad-use.xsd": (
            '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
            '<xs:attribute name="甲" use="sideways"/></xs:schema>'
        ),
        "unknown-child.xsd": (
            '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
            "<xs:whatever/></xs:schema>"
        ),
        "entity.xsd": (
            '<!DOCTYPE xs:schema [<!ENTITY x "膨胀">]>'
            '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
            '<xs:element name="订单"/></xs:schema>'
        ),
        "trailing.xsd": _SCHEMA + "多余",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.xsd")
    (folder / "3.xsd").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_xsd_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.xsd")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.xsd")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_xsd_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "order.xsd")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "XML Schema .xsd" in usage_text("0.0.0")

    bad = tmp_path / "bad.xsd"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "XML Schema 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个XML Schema" in decision.stderr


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


def test_text_dialog_xsd_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "order.xsd")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.XSD")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
