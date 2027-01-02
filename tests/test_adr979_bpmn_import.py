"""BPMN 图导入（ADR-979）。

盘点：图表侧已认 drawio/
Excalidraw/SVG、GraphML 与
GEXF/XGMML/TGF/Graphviz/
Pajek/SIF/LEDA/Tulip/GUESS/
UCINET DL 图数据（ADR-966
至 ADR-975）、PlantUML 图
（ADR-976）、Mermaid 图
（ADR-977）、D2 图
（ADR-978），唯 BPMN 流程
图的 .bpmn 全路不认——参与
者/任务/连线只能在建模工具
里逐个复制。格式实为 BPMN
2.0 的 XML 交换形（根
definitions，参与者/泳道/
事件/任务/网关/子流程靠 id
互指，文字在 @name、
documentation 与注释里）。
改：有界解析抽流程/节点/连
线成单个纯文本 .txt 进同一
缓存与文本预览队列；顶层拖
放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；
形不符/没有可抽文字不认，
压缩包内成员不递归。测试数
据手写同形结构（含协作/泳
道/子流程/数据关联/GBK 编
码声明）。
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


_GRAPH = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"'
    ' xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" id="defs">\n'
    '  <bpmn:collaboration id="collab" name="订单协作">\n'
    '    <bpmn:participant id="cust" name="客户" processRef="p1"/>\n'
    '    <bpmn:participant id="shop" name="商家" processRef="p2"/>\n'
    '    <bpmn:messageFlow id="mf1" name="下单" sourceRef="cust" targetRef="shop"/>\n'
    "  </bpmn:collaboration>\n"
    '  <bpmn:process id="p1" name="客户流程">\n'
    "    <bpmn:laneSet>\n"
    '      <bpmn:lane id="lane1" name="客户泳道">'
    "<bpmn:flowNodeRef>start</bpmn:flowNodeRef></bpmn:lane>\n"
    "    </bpmn:laneSet>\n"
    '    <bpmn:startEvent id="start" name="开始"/>\n'
    '    <bpmn:userTask id="fill" name="填写订单">\n'
    "      <bpmn:documentation>请核对地址</bpmn:documentation>\n"
    "      <bpmn:extensionElements>"
    '<vendor:props xmlns:vendor="urn:x" name="扩展不进正文"/>'
    "</bpmn:extensionElements>\n"
    "    </bpmn:userTask>\n"
    '    <bpmn:exclusiveGateway id="gw" name="是否确认"/>\n'
    '    <bpmn:endEvent id="end" name="完成"/>\n'
    '    <bpmn:sequenceFlow id="f1" sourceRef="start" targetRef="fill"/>\n'
    '    <bpmn:sequenceFlow id="f2" name="提交" sourceRef="fill" targetRef="gw"/>\n'
    '    <bpmn:sequenceFlow id="f3" name="是" sourceRef="gw" targetRef="end"/>\n'
    '    <bpmn:textAnnotation id="note"><bpmn:text>注意时效</bpmn:text>'
    "</bpmn:textAnnotation>\n"
    '    <bpmn:association id="a1" sourceRef="note" targetRef="fill"/>\n'
    "  </bpmn:process>\n"
    '  <bpmndi:BPMNDiagram id="diagram" name="图元不进正文"/>\n'
    "</bpmn:definitions>\n"
)
_EXPECTED = [
    "订单协作",
    "客户",
    "商家",
    "客户 → 商家：下单",
    "客户流程",
    "客户泳道",
    "开始",
    "填写订单",
    "请核对地址",
    "是否确认",
    "完成",
    "开始 → 填写订单",
    "填写订单 → 是否确认：提交",
    "是否确认 → 完成：是",
    "注意时效",
    "注意时效 — 填写订单",
]


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_collaboration_lane_and_flows(tmp_path):
    # 协作/参与者/泳道/节点与
    # 消息流、顺序流、注释关联
    # 逐行出，扩展与图元不进。
    path = _write_graph(tmp_path / "order.bpmn")
    assert _lines(path) == _EXPECTED


def test_subprocess_data_and_boundary(tmp_path):
    # 子流程嵌套、数据对象与数
    # 据关联、边界事件、调用活
    # 动认；脚本与条件不进正
    # 文；大写后缀同口径。
    document = (
        '<definitions><process id="p" name="审批流程">'
        '<subProcess id="sub" name="审批子流程">'
        '<userTask id="approve" name="主管审批">'
        "<dataInputAssociation><sourceRef>dataRef</sourceRef>"
        "<targetRef>approve</targetRef></dataInputAssociation>"
        "</userTask>"
        '<boundaryEvent id="timeout" name="超时" attachedToRef="sub"/>'
        "</subProcess>"
        '<dataObject id="data" name="订单数据"/>'
        '<dataObjectReference id="dataRef" dataObjectRef="data"/>'
        '<callActivity id="pay" name="调用支付" calledElement="payProcess"/>'
        '<scriptTask id="auto" name="自动校验">'
        "<script>print('脚本不进正文')</script></scriptTask>"
        '<sequenceFlow id="f" sourceRef="sub" targetRef="pay">'
        "<conditionExpression>amount &gt; 0</conditionExpression>"
        "</sequenceFlow>"
        "</process></definitions>"
    )
    path = _write_graph(tmp_path / "APPROVE.BPMN", document)
    assert _lines(path) == [
        "审批流程",
        "审批子流程",
        "主管审批",
        "订单数据 → 主管审批",
        "超时",
        "订单数据",
        "调用支付",
        "自动校验",
        "审批子流程 → 调用支付",
    ]


def test_message_error_and_group_category(tmp_path):
    # 无命名空间形、消息/错误/
    # 信号名、分组回指分类值。
    document = (
        "<definitions>"
        '<message id="m" name="订单消息"/>'
        '<error id="e" name="支付失败"/>'
        '<signal id="s" name="发货信号"/>'
        '<category id="cat"><categoryValue id="cv" value="重要事项"/></category>'
        '<process id="p"><task id="t" name="处理订单"/>'
        '<group id="g" categoryValueRef="cv"/></process>'
        "</definitions>"
    )
    path = _write_graph(tmp_path / "plain.bpmn", document)
    assert _lines(path) == [
        "订单消息",
        "支付失败",
        "发货信号",
        "重要事项",
        "处理订单",
        "重要事项",
    ]


def test_documentation_and_annotation_multiline(tmp_path):
    # documentation 与注释多行
    # 逐行出，注释名与正文都出。
    document = (
        '<definitions><process id="p" name="流程">'
        "<documentation>第一行说明\n第二行说明</documentation>"
        '<task id="t" name="任务"/>'
        '<textAnnotation id="n" name="备注题">'
        "<text>备注一\n备注二</text></textAnnotation>"
        "</process></definitions>"
    )
    path = _write_graph(tmp_path / "doc.bpmn", document)
    assert _lines(path) == [
        "流程",
        "第一行说明",
        "第二行说明",
        "任务",
        "备注题",
        "备注一",
        "备注二",
    ]


def test_unlabeled_endpoints_flow_name_only(tmp_path):
    # 端点无名时只出流名，无名
    # 流与无名关联不出行。
    document = (
        '<definitions><process id="p">'
        '<startEvent id="s"/><task id="t" name="任务"/>'
        '<sequenceFlow id="f1" name="启动" sourceRef="s" targetRef="t"/>'
        '<sequenceFlow id="f2" sourceRef="t" targetRef="s"/>'
        '<association id="a" sourceRef="s" targetRef="t"/>'
        "</process></definitions>"
    )
    path = _write_graph(tmp_path / "unlabeled.bpmn", document)
    assert _lines(path) == ["任务", "启动"]


def test_choreography_tasks(tmp_path):
    # 编排图参与者与编排任务认。
    document = (
        '<definitions><choreography id="c" name="订票编排">'
        '<participant id="a" name="旅客"/>'
        '<participant id="b" name="航司"/>'
        '<choreographyTask id="t" name="预订座位" initiatingParticipantRef="a"/>'
        "</choreography></definitions>"
    )
    path = _write_graph(tmp_path / "choreo.bpmn", document)
    assert _lines(path) == ["订票编排", "旅客", "航司", "预订座位"]


def test_gbk_encoded_graph(tmp_path):
    # 中文建模工具常见 GBK 编码
    # 声明，走大纲 XML 单点。
    path = tmp_path / "order.bpmn"
    path.write_bytes(_GRAPH.replace('encoding="UTF-8"', 'encoding="gbk"').encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 根形不符、XML 损坏、带
    # ENTITY、没有流程容器、没
    # 有可抽文字整份拒绝。
    cases = {
        "wrong-root.bpmn": '<process><task name="任务"/></process>',
        "malformed.bpmn": "<definitions><process>",
        "entity.bpmn": (
            '<?xml version="1.0"?><!DOCTYPE definitions [<!ENTITY x "任务">]>'
            '<definitions><process><task name="&x;"/></process></definitions>'
        ),
        "no-container.bpmn": (
            '<definitions><message id="m" name="消息"/></definitions>'
        ),
        "no-text.bpmn": (
            '<definitions><process id="p"><startEvent id="s"/>'
            '<endEvent id="e"/><sequenceFlow id="f" sourceRef="s" targetRef="e"/>'
            "</process></definitions>"
        ),
        "empty.bpmn": "",
    }
    for name, document in cases.items():
        path = _write_graph(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.bpmn")
    (folder / "3.bpmn").write_text("<definitions>", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_bpmn_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.bpmn")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.bpmn")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_bpmn_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "order.bpmn")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "BPMN 图 .bpmn" in usage_text("0.0.0")

    bad = tmp_path / "bad.bpmn"
    bad.write_text("<definitions>", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "BPMN 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个BPMN 图" in decision.stderr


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


def test_text_dialog_bpmn_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "order.bpmn")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_bpmn(tmp_path):
    path = _write_graph(tmp_path / "order.bpmn")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
