"""DMN 决策模型导入（ADR-980）。

盘点：图表侧已认 drawio/
Excalidraw/SVG、GraphML 与
GEXF/XGMML/TGF/Graphviz/
Pajek/SIF/LEDA/Tulip/GUESS/
UCINET DL 图数据（ADR-966
至 ADR-975）、PlantUML 图
（ADR-976）、Mermaid 图
（ADR-977）、D2 图
（ADR-978）与 BPMN 流程图
（ADR-979），唯同为 OMG
三件套的 DMN 决策模型
.dmn 全路不认——决策表与
规则只能在建模工具里逐格
复制。格式实为 DMN 的 XML
交换形（根 definitions，
决策/输入数据/知识模型靠
需求元素以 href 互指，逻
辑是决策表与 FEEL 表达
式）。改：有界解析抽决策
与规则成单个纯文本 .txt
进同一缓存与文本预览队
列；顶层拖放/粘贴/命令
行/转发、文本对话框、文
件夹内成员都认；形不符/没
有可抽文字不认，压缩包内
成员不递归。测试数据手写
同形结构（含决策表/需求/
上下文/调用/关系表/GBK
编码声明）。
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


_MODEL = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<definitions xmlns="https://www.omg.org/spec/DMN/20191111/MODEL/"'
    ' xmlns:dmndi="https://www.omg.org/spec/DMN/20191111/DMNDI/"'
    ' id="defs" name="贷款审批模型">\n'
    '  <inputData id="age" name="申请人年龄">'
    '<variable name="ageVar" typeRef="number"/></inputData>\n'
    '  <inputData id="income" name="月收入"/>\n'
    '  <decision id="limit" name="授信额度">\n'
    "    <description>按年龄与收入定额度</description>\n"
    '    <variable name="limitVar" typeRef="number"/>\n'
    "    <informationRequirement>"
    '<requiredInput href="#age"/></informationRequirement>\n'
    "    <informationRequirement>"
    '<requiredInput href="#income"/></informationRequirement>\n'
    '    <decisionTable hitPolicy="FIRST">\n'
    '      <input label="年龄"><inputExpression typeRef="number">'
    "<text>申请人年龄</text></inputExpression></input>\n"
    "      <input><inputExpression><text>月收入</text>"
    "</inputExpression></input>\n"
    '      <output name="额度" typeRef="number"/>\n'
    "      <rule><inputEntry><text>&lt; 18</text></inputEntry>"
    "<inputEntry><text>-</text></inputEntry>"
    "<outputEntry><text>0</text></outputEntry>"
    "<annotationEntry><text>未成年不授信</text></annotationEntry></rule>\n"
    "      <rule><inputEntry><text>&gt;= 18</text></inputEntry>"
    "<inputEntry><text>&gt;= 10000</text></inputEntry>"
    "<outputEntry><text>50000</text></outputEntry></rule>\n"
    "    </decisionTable>\n"
    "    <extensionElements>"
    '<vendor:props xmlns:vendor="urn:x" name="扩展不进正文"/>'
    "</extensionElements>\n"
    "  </decision>\n"
    '  <textAnnotation id="note"><text>额度每年复核</text></textAnnotation>\n'
    '  <association><sourceRef href="#note"/>'
    '<targetRef href="#limit"/></association>\n'
    '  <dmndi:DMNDI><dmndi:DMNDiagram name="图元不进正文"/></dmndi:DMNDI>\n'
    "</definitions>\n"
)
_EXPECTED = [
    "贷款审批模型",
    "申请人年龄",
    "月收入",
    "授信额度",
    "按年龄与收入定额度",
    "申请人年龄 → 授信额度",
    "月收入 → 授信额度",
    "年龄、月收入 → 额度",
    "< 18、- → 0（未成年不授信）",
    ">= 18、>= 10000 → 50000",
    "额度每年复核",
    "额度每年复核 — 授信额度",
]


def _write_model(path, document=_MODEL):
    path.write_text(document, encoding="utf-8")
    return path


def test_decision_table_and_requirements(tmp_path):
    # 模型名/输入/决策/说明/
    # 需求箭头/决策表表头与规
    # 则/注释关联逐行出，扩展
    # 与图元不进。
    path = _write_model(tmp_path / "loan.dmn")
    assert _lines(path) == _EXPECTED


def test_knowledge_model_context_and_invocation(tmp_path):
    # 业务知识模型、知识来源、
    # 知识/权威需求、上下文条
    # 目、调用绑定认；大写后
    # 缀同口径。
    document = (
        '<definitions name="定价模型">'
        '<knowledgeSource id="policy" name="定价政策"/>'
        '<businessKnowledgeModel id="calc" name="折扣计算">'
        "<authorityRequirement>"
        '<requiredKnowledgeSource href="#policy"/>'
        "</authorityRequirement>"
        "<encapsulatedLogic><functionDefinition>"
        '<formalParameter name="原价"/>'
        '<formalParameter name="折扣率"/>'
        "<literalExpression><text>原价 * (1 - 折扣率)</text>"
        "</literalExpression></functionDefinition></encapsulatedLogic>"
        "</businessKnowledgeModel>"
        '<decision id="price" name="成交价">'
        "<knowledgeRequirement>"
        '<requiredKnowledge href="#calc"/></knowledgeRequirement>'
        "<context>"
        '<contextEntry><variable name="基础价"/>'
        "<literalExpression><text>100</text></literalExpression>"
        "</contextEntry>"
        "<contextEntry><invocation>"
        "<calledFunction><literalExpression>"
        "<text>折扣计算</text></literalExpression></calledFunction>"
        '<binding><parameter name="原价"/>'
        "<literalExpression><text>基础价</text></literalExpression>"
        "</binding></invocation></contextEntry>"
        "</context></decision></definitions>"
    )
    path = _write_model(tmp_path / "PRICE.DMN", document)
    assert _lines(path) == [
        "定价模型",
        "定价政策",
        "折扣计算",
        "定价政策 → 折扣计算",
        "原价、折扣率",
        "原价 * (1 - 折扣率)",
        "成交价",
        "折扣计算 → 成交价",
        "基础价：100",
        "折扣计算",
        "原价：基础价",
    ]


def test_item_definition_and_decision_service(tmp_path):
    # 条目定义/组件/允许值、
    # 决策服务认，类型引用与
    # 服务内引用不进正文。
    document = (
        "<definitions>"
        '<itemDefinition id="level" name="风险等级">'
        "<typeRef>string</typeRef>"
        '<allowedValues><text>"低", "中", "高"</text></allowedValues>'
        '<itemComponent id="score" name="评分">'
        "<typeRef>number</typeRef></itemComponent>"
        "</itemDefinition>"
        '<decision id="grade" name="评级">'
        '<literalExpression><text>"中"</text></literalExpression>'
        "</decision>"
        '<decisionService id="svc" name="评级服务">'
        '<outputDecision href="#grade"/>'
        '<inputData href="#grade"/></decisionService>'
        "</definitions>"
    )
    path = _write_model(tmp_path / "grade.dmn", document)
    assert _lines(path) == [
        "风险等级",
        '"低", "中", "高"',
        "评分",
        "评级",
        '"中"',
        "评级服务",
    ]


def test_relation_and_list(tmp_path):
    # 关系表表头与行、列表表
    # 达式逐行出。
    document = (
        "<definitions>"
        '<decision id="rates" name="费率表"><relation>'
        '<column name="地区"/><column name="费率"/>'
        '<row><literalExpression><text>"华东"</text>'
        "</literalExpression><literalExpression><text>0.05</text>"
        "</literalExpression></row>"
        '<row><literalExpression><text>"华西"</text>'
        "</literalExpression><literalExpression><text>0.08</text>"
        "</literalExpression></row>"
        "</relation></decision>"
        '<decision id="tags" name="标签"><list>'
        '<literalExpression><text>"优质"</text></literalExpression>'
        '<literalExpression><text>"新客"</text></literalExpression>'
        "</list></decision></definitions>"
    )
    path = _write_model(tmp_path / "rates.dmn", document)
    assert _lines(path) == [
        "费率表",
        "地区、费率",
        '"华东"，0.05',
        '"华西"，0.08',
        "标签",
        '"优质"',
        '"新客"',
    ]


def test_question_and_annotation_multiline(tmp_path):
    # 问题/允许答案/注释多行
    # 逐行出。
    document = (
        '<definitions><decision id="d" name="是否放款">'
        "<question>申请人信用是否达标？</question>"
        "<allowedAnswers>是\n否</allowedAnswers>"
        "<literalExpression><text>true</text></literalExpression>"
        "</decision>"
        '<textAnnotation id="n" name="备注题">'
        "<text>备注一\n备注二</text></textAnnotation>"
        "</definitions>"
    )
    path = _write_model(tmp_path / "doc.dmn", document)
    assert _lines(path) == [
        "是否放款",
        "申请人信用是否达标？",
        "是",
        "否",
        "true",
        "备注题",
        "备注一",
        "备注二",
    ]


def test_unlabeled_requirement_and_external_href(tmp_path):
    # 需求方无名时只出被需求
    # 方名，外部 href 不解析、
    # 无名关联不出行。
    document = (
        "<definitions>"
        '<inputData id="age" name="年龄"/>'
        '<decision id="d"><informationRequirement>'
        '<requiredInput href="#age"/></informationRequirement>'
        "<informationRequirement>"
        '<requiredDecision href="other.dmn#x"/>'
        "</informationRequirement>"
        "<literalExpression><text>1</text></literalExpression>"
        "</decision>"
        '<association><sourceRef href="#age"/>'
        '<targetRef href="#d"/></association>'
        "</definitions>"
    )
    path = _write_model(tmp_path / "unlabeled.dmn", document)
    assert _lines(path) == ["年龄", "年龄", "1"]


def test_gbk_encoded_model(tmp_path):
    # 中文建模工具常见 GBK 编
    # 码声明，走大纲 XML 单点。
    path = tmp_path / "loan.dmn"
    path.write_bytes(_MODEL.replace('encoding="UTF-8"', 'encoding="gbk"').encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 根形不符、XML 损坏、带
    # ENTITY、没有 DRG 元素、
    # 没有可抽文字整份拒绝。
    cases = {
        "wrong-root.dmn": '<decision name="决策"/>',
        "malformed.dmn": "<definitions><decision>",
        "entity.dmn": (
            '<?xml version="1.0"?><!DOCTYPE definitions [<!ENTITY x "决策">]>'
            '<definitions><decision name="&x;"/></definitions>'
        ),
        "no-container.dmn": (
            '<definitions><itemDefinition id="i" name="条目"/></definitions>'
        ),
        "no-text.dmn": (
            '<definitions><decision id="d">'
            '<variable name="v" typeRef="number"/></decision></definitions>'
        ),
        "empty.dmn": "",
    }
    for name, document in cases.items():
        path = _write_model(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_model(folder / "2.dmn")
    (folder / "3.dmn").write_text("<definitions>", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_dmn_inside_archive_not_recursive(tmp_path):
    inner = _write_model(tmp_path / "a.dmn")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.dmn")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_dmn_accepted_bad_and_cap(tmp_path):
    path = _write_model(tmp_path / "loan.dmn")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "DMN 决策模型 .dmn" in usage_text("0.0.0")

    bad = tmp_path / "bad.dmn"
    bad.write_text("<definitions>", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "DMN 决策模型里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个DMN 决策模型" in decision.stderr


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


def test_text_dialog_dmn_expands_and_filter_lists_it(tmp_path):
    path = _write_model(tmp_path / "loan.dmn")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["loan.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_dmn(tmp_path):
    path = _write_model(tmp_path / "loan.dmn")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
