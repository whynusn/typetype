"""WSDL 服务描述导入（ADR-1005）。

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
YANG（ADR-1003）与 ASN.1（ADR-1004），唯
WSDL .wsdl 全路不认——服务描述文件只能在
文本编辑器里逐行看。格式是 definitions/
description 下的 types/message/portType
或 interface/binding/service，
documentation 是人写的说明。
改：有界解析抽消息与操作成单个纯文本 .txt
进同一缓存与文本预览队列；顶层拖放/粘贴/
命令行/转发、文本对话框、文件夹内成员都
认；语法损坏/没有命名定义/没有可抽文字
不认，压缩包内成员不递归。测试数据手写
同形结构（含 SOAP 绑定/2.0 接口/GBK 编码）。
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
    '<definitions name="StockQuote"'
    ' targetNamespace="http://example.com/stockquote"'
    ' xmlns="http://schemas.xmlsoap.org/wsdl/"'
    ' xmlns:tns="http://example.com/stockquote"'
    ' xmlns:xsd="http://www.w3.org/2001/XMLSchema"'
    ' xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/">\n'
    "  <documentation>股票报价服务说明</documentation>\n"
    '  <import namespace="http://example.com/types"'
    ' location="types.xsd"/>\n'
    "  <types>\n"
    '    <xsd:schema targetNamespace="http://example.com/stockquote">\n'
    '      <xsd:element name="GetPrice" type="tns:GetPriceType"/>\n'
    '      <xsd:complexType name="GetPriceType">\n'
    "        <xsd:sequence>\n"
    '          <xsd:element name="symbol" type="xsd:string"/>\n'
    "        </xsd:sequence>\n"
    "      </xsd:complexType>\n"
    "    </xsd:schema>\n"
    "  </types>\n"
    '  <message name="GetPriceRequest">\n'
    '    <part name="symbol" type="xsd:string"/>\n'
    "  </message>\n"
    '  <message name="GetPriceResponse">\n'
    '    <part name="price" type="xsd:float"/>\n'
    "  </message>\n"
    '  <portType name="StockQuotePortType">\n'
    '    <operation name="GetPrice">\n'
    "      <documentation>查询最新报价</documentation>\n"
    '      <input message="tns:GetPriceRequest"/>\n'
    '      <output message="tns:GetPriceResponse"/>\n'
    "    </operation>\n"
    "  </portType>\n"
    '  <binding name="StockQuoteBinding" type="tns:StockQuotePortType">\n'
    '    <soap:binding style="document"'
    ' transport="http://schemas.xmlsoap.org/soap/http"/>\n'
    '    <operation name="GetPrice">\n'
    '      <soap:operation soapAction="http://example.com/GetPrice"/>\n'
    "      <input>\n"
    '        <soap:body use="literal"/>\n'
    "      </input>\n"
    "      <output>\n"
    '        <soap:body use="literal"/>\n'
    "      </output>\n"
    "    </operation>\n"
    "  </binding>\n"
    '  <service name="StockQuoteService">\n'
    '    <port name="StockQuotePort" binding="tns:StockQuoteBinding">\n'
    '      <soap:address location="http://example.com/stockquote"/>\n'
    "    </port>\n"
    "  </service>\n"
    "</definitions>\n"
)
_EXPECTED = [
    "股票报价服务说明",
    "服务描述 StockQuote http://example.com/stockquote",
    "导入 http://example.com/types types.xsd",
    "类型元素 GetPrice GetPriceType",
    "复杂类型 GetPriceType",
    "类型元素 symbol string",
    "消息 GetPriceRequest",
    "部分 symbol string",
    "消息 GetPriceResponse",
    "部分 price float",
    "端口类型 StockQuotePortType",
    "查询最新报价",
    "操作 GetPrice",
    "输入 GetPriceRequest",
    "输出 GetPriceResponse",
    "绑定 StockQuoteBinding StockQuotePortType",
    "绑定方式 document http://schemas.xmlsoap.org/soap/http",
    "操作 GetPrice",
    "动作 http://example.com/GetPrice",
    "输入",
    "正文 literal",
    "输出",
    "正文 literal",
    "服务 StockQuoteService",
    "端口 StockQuotePort StockQuoteBinding",
    "地址 http://example.com/stockquote",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_definitions_message_porttype_binding_service(tmp_path):
    path = _write_doc(tmp_path / "stockquote.wsdl")
    assert _lines(path) == _EXPECTED


def test_wsdl2_description_interface_endpoint(tmp_path):
    document = (
        '<description targetNamespace="http://example.com/calc"'
        ' xmlns="http://www.w3.org/ns/wsdl"'
        ' xmlns:tns="http://example.com/calc">\n'
        '  <include location="common.wsdl"/>\n'
        '  <interface name="Calculator">\n'
        '    <fault name="DivisionFault" element="tns:DivisionFault"/>\n'
        '    <operation name="Divide">\n'
        '      <input element="tns:DivideRequest"/>\n'
        '      <output element="tns:DivideResponse"/>\n'
        '      <outfault ref="tns:DivisionFault"/>\n'
        "    </operation>\n"
        "  </interface>\n"
        '  <binding name="CalculatorBinding" interface="tns:Calculator"/>\n'
        '  <service name="CalculatorService" interface="tns:Calculator">\n'
        '    <endpoint name="CalculatorEndpoint"'
        ' binding="tns:CalculatorBinding"'
        ' address="http://example.com/calc"/>\n'
        "  </service>\n"
        "</description>\n"
    )
    path = _write_doc(tmp_path / "calc.wsdl", document)
    assert _lines(path) == [
        "服务描述 http://example.com/calc",
        "包含 common.wsdl",
        "接口 Calculator",
        "故障 DivisionFault DivisionFault",
        "操作 Divide",
        "输入 DivideRequest",
        "输出 DivideResponse",
        "输出故障 DivisionFault",
        "绑定 CalculatorBinding Calculator",
        "服务 CalculatorService Calculator",
        "端点 CalculatorEndpoint CalculatorBinding",
        "地址 http://example.com/calc",
    ]


def test_fault_header_and_http_binding(tmp_path):
    document = (
        '<definitions xmlns="http://schemas.xmlsoap.org/wsdl/"'
        ' xmlns:tns="http://example.com/x"'
        ' xmlns:http="http://schemas.xmlsoap.org/wsdl/http/"'
        ' xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/">\n'
        '  <message name="AuthHeader">'
        '<part name="token" type="tns:Token"/></message>\n'
        '  <portType name="Api">\n'
        '    <operation name="Fetch">\n'
        '      <input message="tns:AuthHeader"/>\n'
        '      <fault name="NotFound" message="tns:AuthHeader"/>\n'
        "    </operation>\n"
        "  </portType>\n"
        '  <binding name="ApiBinding" type="tns:Api">\n'
        '    <http:binding verb="GET"/>\n'
        '    <operation name="Fetch">\n'
        '      <http:operation location="/fetch"/>\n'
        "      <input>\n"
        '        <soap:header message="tns:AuthHeader"'
        ' part="token" use="literal"/>\n'
        "      </input>\n"
        "    </operation>\n"
        "  </binding>\n"
        "</definitions>\n"
    )
    path = _write_doc(tmp_path / "api.wsdl", document)
    lines = _lines(path)
    assert "故障 NotFound AuthHeader" in lines
    assert "绑定方式 GET" in lines
    assert "动作 /fetch" in lines
    assert "头部 AuthHeader token literal" in lines


def test_gbk_encoded_wsdl(tmp_path):
    document = (
        '<?xml version="1.0" encoding="gbk"?>\n'
        '<definitions name="Demo"'
        ' xmlns="http://schemas.xmlsoap.org/wsdl/">\n'
        "  <documentation>中文服务说明</documentation>\n"
        '  <message name="Ping"><part name="text"'
        ' type="xsd:string"/></message>\n'
        "</definitions>\n"
    )
    path = tmp_path / "demo.wsdl"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "中文服务说明",
        "服务描述 Demo",
        "消息 Ping",
        "部分 text string",
    ]


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.wsdl": "",
        "plain.wsdl": "这不是服务描述",
        "wrong-root.wsdl": "<schema/>",
        "wrong-ns.wsdl": (
            '<definitions xmlns="http://example.com/other">'
            '<message name="M"/></definitions>'
        ),
        "doc-only.wsdl": (
            '<definitions xmlns="http://schemas.xmlsoap.org/wsdl/">'
            "<documentation>只有说明</documentation></definitions>"
        ),
        "unnamed-message.wsdl": (
            '<definitions xmlns="http://schemas.xmlsoap.org/wsdl/">'
            "<message/></definitions>"
        ),
        "part-no-ref.wsdl": (
            '<definitions xmlns="http://schemas.xmlsoap.org/wsdl/">'
            '<message name="M"><part name="p"/></message></definitions>'
        ),
        "operation-no-message.wsdl": (
            '<definitions xmlns="http://schemas.xmlsoap.org/wsdl/">'
            '<portType name="P"><operation name="Op"><input/>'
            "</operation></portType></definitions>"
        ),
        "binding-no-type.wsdl": (
            '<definitions xmlns="http://schemas.xmlsoap.org/wsdl/">'
            '<binding name="B"/></definitions>'
        ),
        "port-no-binding.wsdl": (
            '<definitions xmlns="http://schemas.xmlsoap.org/wsdl/">'
            '<service name="S"><port name="P"/></service></definitions>'
        ),
        "unknown-child.wsdl": (
            '<definitions xmlns="http://schemas.xmlsoap.org/wsdl/">'
            '<message name="M"/><frobnicate/></definitions>'
        ),
        "broken.wsdl": "<definitions><message",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.wsdl")
    (folder / "3.wsdl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_wsdl_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.wsdl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.wsdl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_wsdl_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "stockquote.wsdl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "WSDL .wsdl" in usage_text("0.0.0")

    bad = tmp_path / "bad.wsdl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "WSDL 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个WSDL" in decision.stderr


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


def test_text_dialog_wsdl_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "stockquote.wsdl")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["stockquote.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.WSDL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
