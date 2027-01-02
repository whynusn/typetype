"""UML XMI 模型导入（ADR-983）。

盘点：建模侧已认 PlantUML
图（ADR-976）、Mermaid 图
（ADR-977）、D2 图
（ADR-978）、OMG 三件套
BPMN/DMN/CMMN
（ADR-979 至 ADR-981）与
ArchiMate 架构模型
（ADR-982），唯 UML 模型
的交换形 .xmi 与 Eclipse
UML2 的 .uml 全路不认——
类/属性/操作/关系只能在
建模工具里逐项复制。格式
是 XML：根 xmi:XMI 内
uml:Model/Package，
packagedElement 以
xmi:type 分型、xmi:id 互
指；.uml 根即 uml:Model。
改：有界解析抽元素与关系
成单个纯文本 .txt 进同一
缓存与文本预览队列；顶层
拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员
都认；形不符/没有可抽文
字不认，压缩包内成员不递
归。测试数据手写同形结构
（含两形/关系箭头/属性
操作/GBK 编码声明）。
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
    '<xmi:XMI xmlns:xmi="http://www.omg.org/spec/XMI/20131001"'
    ' xmlns:uml="http://www.omg.org/spec/UML/20131001"'
    ' xmlns:StandardProfile="http://www.omg.org/spec/UML/20131001/StandardProfile">\n'
    '  <uml:Model xmi:id="m1" name="订单模型">\n'
    '    <ownedComment xmi:id="c1" body="模型说明第一行&#10;模型说明第二行"/>\n'
    '    <packagedElement xmi:type="uml:Package" xmi:id="p1" name="领域包">\n'
    '      <packagedElement xmi:type="uml:Class" xmi:id="cls-order" name="订单">\n'
    '        <ownedAttribute xmi:id="a1" name="编号" type="cls-string"/>\n'
    '        <ownedAttribute xmi:id="a2" name="金额">\n'
    '          <type xmi:idref="cls-money"/>\n'
    '          <defaultValue xmi:type="uml:LiteralReal" value="0.0"/>\n'
    "        </ownedAttribute>\n"
    '        <ownedOperation xmi:id="op1" name="提交">\n'
    '          <ownedParameter xmi:id="pm1" name="备注" type="cls-string"/>\n'
    '          <ownedParameter xmi:id="pm2" direction="return" type="cls-order"/>\n'
    '          <ownedComment xmi:id="c2"><body>提交后不可改</body></ownedComment>\n'
    "        </ownedOperation>\n"
    "      </packagedElement>\n"
    '      <packagedElement xmi:type="uml:Class" xmi:id="cls-string" name="字符串"/>\n'
    '      <packagedElement xmi:type="uml:Class" xmi:id="cls-money" name="金额类型"/>\n'
    '      <packagedElement xmi:type="uml:Class" xmi:id="cls-vip" name="贵宾订单">\n'
    '        <generalization xmi:id="g1" general="cls-order"/>\n'
    "      </packagedElement>\n"
    '      <packagedElement xmi:type="uml:Class" xmi:id="cls-customer" name="客户"/>\n'
    '      <packagedElement xmi:type="uml:Association" xmi:id="as1" name="下单">\n'
    '        <ownedEnd xmi:id="e1" type="cls-customer"/>\n'
    '        <ownedEnd xmi:id="e2" type="cls-order"/>\n'
    "      </packagedElement>\n"
    '      <packagedElement xmi:type="uml:Dependency" xmi:id="d1" name="依赖支付"'
    ' client="cls-order" supplier="cls-money"/>\n'
    '      <packagedElement xmi:type="uml:Enumeration" xmi:id="en1" name="订单状态">\n'
    '        <ownedLiteral xmi:id="l1" name="待支付"/>\n'
    '        <ownedLiteral xmi:id="l2" name="已完成"/>\n'
    "      </packagedElement>\n"
    "    </packagedElement>\n"
    "  </uml:Model>\n"
    '  <xmi:Extension extender="工具">\n'
    '    <diagram name="图不进正文"><element subject="cls-order"/></diagram>\n'
    "  </xmi:Extension>\n"
    '  <StandardProfile:Create xmi:id="st1" base_UseCase="cls-order"/>\n'
    "</xmi:XMI>\n"
)
_EXPECTED = [
    "订单模型",
    "模型说明第一行",
    "模型说明第二行",
    "领域包",
    "订单",
    "编号：字符串",
    "金额：金额类型 = 0.0",
    "提交（备注：字符串） → 订单",
    "提交后不可改",
    "字符串",
    "金额类型",
    "贵宾订单",
    "贵宾订单 → 订单",
    "客户",
    "客户 — 订单（下单）",
    "订单 → 金额类型（依赖支付）",
    "订单状态",
    "待支付",
    "已完成",
]


def _write_model(path, document=_MODEL):
    path.write_text(document, encoding="utf-8")
    return path


def test_xmi_model_elements_and_relationships(tmp_path):
    # XMI 形：模型/注释/包/
    # 类/属性/操作/泛化/关
    # 联/依赖/枚举逐行出，
    # Extension 图与构造型应
    # 用不进。
    path = _write_model(tmp_path / "order.xmi")
    assert _lines(path) == _EXPECTED


def test_eclipse_uml_model(tmp_path):
    # Eclipse 形：根 uml:Model，
    # 接口实现与用例包含拼箭
    # 头行，href 类型取片段名。
    document = (
        '<uml:Model xmlns:xmi="http://www.omg.org/spec/XMI/20131001"'
        ' xmlns:uml="http://www.omg.org/spec/UML/20131001"'
        ' xmi:id="m1" name="用例模型">'
        '<packagedElement xmi:type="uml:Interface" xmi:id="i1" name="可支付"/>'
        '<packagedElement xmi:type="uml:Class" xmi:id="c1" name="支付服务">'
        '<interfaceRealization xmi:id="r1" contract="i1"/>'
        '<ownedAttribute xmi:id="a1" name="币种">'
        '<type href="pathmap://UML_LIBRARIES/PrimitiveTypes.xmi#String"/>'
        "</ownedAttribute>"
        "</packagedElement>"
        '<packagedElement xmi:type="uml:UseCase" xmi:id="u1" name="下单">'
        '<include xmi:id="in1" addition="u2"/>'
        "</packagedElement>"
        '<packagedElement xmi:type="uml:UseCase" xmi:id="u2" name="登录"/>'
        "</uml:Model>"
    )
    path = _write_model(tmp_path / "usecase.uml", document)
    assert _lines(path) == [
        "用例模型",
        "可支付",
        "支付服务",
        "支付服务 → 可支付",
        "币种：String",
        "下单",
        "下单 → 登录",
        "登录",
    ]


def test_state_transition_and_activity_edge(tmp_path):
    # 状态迁移与活动边以
    # source/target 拼箭头行。
    document = (
        '<uml:Model xmlns:xmi="http://www.omg.org/spec/XMI/20131001"'
        ' xmlns:uml="http://www.omg.org/spec/UML/20131001" name="行为模型">'
        '<packagedElement xmi:type="uml:StateMachine" xmi:id="sm1" name="订单状态机">'
        '<region xmi:id="rg1" name="主区域">'
        '<subvertex xmi:type="uml:State" xmi:id="s1" name="待支付"/>'
        '<subvertex xmi:type="uml:State" xmi:id="s2" name="已支付"/>'
        '<transition xmi:id="t1" name="付款" source="s1" target="s2"/>'
        "</region>"
        "</packagedElement>"
        '<packagedElement xmi:type="uml:Activity" xmi:id="ac1" name="下单活动">'
        '<node xmi:type="uml:OpaqueAction" xmi:id="n1" name="校验库存"/>'
        '<node xmi:type="uml:OpaqueAction" xmi:id="n2" name="扣减库存"/>'
        '<edge xmi:type="uml:ControlFlow" xmi:id="e1" source="n1" target="n2"/>'
        "</packagedElement>"
        "</uml:Model>"
    )
    path = _write_model(tmp_path / "behavior.uml", document)
    assert _lines(path) == [
        "行为模型",
        "订单状态机",
        "主区域",
        "待支付",
        "已支付",
        "待支付 → 已支付（付款）",
        "下单活动",
        "校验库存",
        "扣减库存",
        "校验库存 → 扣减库存",
    ]


def test_member_end_association_and_constraint(tmp_path):
    # memberEnd 指类内属性端
    # 时按端类型拼关联行；约
    # 束名与规格正文逐行出。
    document = (
        '<uml:Model xmlns:xmi="http://www.omg.org/spec/XMI/20131001"'
        ' xmlns:uml="http://www.omg.org/spec/UML/20131001" name="模型">'
        '<packagedElement xmi:type="uml:Class" xmi:id="c1" name="作者">'
        '<ownedAttribute xmi:id="a1" name="作品" type="c2" association="as1"/>'
        '<ownedRule xmi:id="r1" name="至少一部">'
        '<specification xmi:type="uml:OpaqueExpression" body="作品数大于零"/>'
        "</ownedRule>"
        "</packagedElement>"
        '<packagedElement xmi:type="uml:Class" xmi:id="c2" name="作品">'
        '<ownedAttribute xmi:id="a2" name="作者" type="c1" association="as1"/>'
        "</packagedElement>"
        '<packagedElement xmi:type="uml:Association" xmi:id="as1"'
        ' memberEnd="a1 a2"/>'
        "</uml:Model>"
    )
    path = _write_model(tmp_path / "member.uml", document)
    assert _lines(path) == [
        "模型",
        "作者",
        "作品：作品",
        "至少一部",
        "作品数大于零",
        "作品",
        "作者：作者",
        "作品 — 作者",
    ]


def test_dangling_references_no_fake_lines(tmp_path):
    # 引用悬空的泛化/依赖/关
    # 联不出假行，有名出名、
    # 无名不出。
    document = (
        '<uml:Model xmlns:xmi="http://www.omg.org/spec/XMI/20131001"'
        ' xmlns:uml="http://www.omg.org/spec/UML/20131001" name="模型">'
        '<packagedElement xmi:type="uml:Class" xmi:id="c1" name="甲">'
        '<generalization xmi:id="g1" general="missing"/>'
        "</packagedElement>"
        '<packagedElement xmi:type="uml:Dependency" xmi:id="d1" name="指向未知"'
        ' client="c1" supplier="missing"/>'
        '<packagedElement xmi:type="uml:Association" xmi:id="as1" name="悬空关联">'
        '<ownedEnd xmi:id="e1" type="missing"/>'
        "</packagedElement>"
        "</uml:Model>"
    )
    path = _write_model(tmp_path / "dangling.uml", document)
    assert _lines(path) == ["模型", "甲", "指向未知", "悬空关联"]


def test_gbk_encoded_model(tmp_path):
    # 中文建模工具常见 GBK 编
    # 码声明，走大纲 XML 单点。
    path = tmp_path / "order.xmi"
    path.write_bytes(_MODEL.replace('encoding="UTF-8"', 'encoding="gbk"').encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 根形不符、XML 损坏、带
    # ENTITY、没有 UML 元
    # 素、没有可抽文字整份拒
    # 绝。
    cases = {
        "wrong-root.xmi": "<elements><element name='甲'/></elements>",
        "malformed.xmi": "<xmi:XMI><uml:Model>",
        "entity.xmi": (
            '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY x "甲">]>'
            '<uml:Model name="&x;">'
            '<packagedElement name="乙"/></uml:Model>'
        ),
        "no-element.uml": '<uml:Model name="只有模型名"/>',
        "no-text.uml": ('<uml:Model><packagedElement xmi:id="c1"/></uml:Model>'),
        "empty.xmi": "",
    }
    for name, document in cases.items():
        path = _write_model(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_model(folder / "2.xmi")
    (folder / "3.uml").write_text("<uml:Model>", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_xmi_inside_archive_not_recursive(tmp_path):
    inner = _write_model(tmp_path / "a.xmi")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.xmi")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_xmi_accepted_bad_and_cap(tmp_path):
    path = _write_model(tmp_path / "order.xmi")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "UML XMI 模型 .xmi/.uml" in usage_text("0.0.0")

    bad = tmp_path / "bad.uml"
    bad.write_text("<uml:Model>", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "UML XMI 模型里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个UML XMI 模型" in decision.stderr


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


def test_text_dialog_xmi_expands_and_filter_lists_it(tmp_path):
    path = _write_model(tmp_path / "order.uml")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_xmi(tmp_path):
    path = _write_model(tmp_path / "order.xmi")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
