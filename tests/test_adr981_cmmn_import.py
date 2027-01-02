"""CMMN 案例模型导入（ADR-981）。

盘点：图表侧已认 drawio/
Excalidraw/SVG、GraphML 与
GEXF/XGMML/TGF/Graphviz/
Pajek/SIF/LEDA/Tulip/GUESS/
UCINET DL 图数据（ADR-966
至 ADR-975）、PlantUML 图
（ADR-976）、Mermaid 图
（ADR-977）、D2 图
（ADR-978）、BPMN 流程图
（ADR-979）与 DMN 决策模型
（ADR-980），唯同为 OMG
三件套的 CMMN 案例模型
.cmmn 全路不认——阶段/任
务/准则只能在建模工具里逐
项复制。格式实为 CMMN 的
XML 交换形（根
definitions，case 下
planItem 引用阶段/任务/里
程碑定义，sentry 挂入口/
出口准则）。改：有界解析抽
案例与准则成单个纯文本
.txt 进同一缓存与文本预览
队列；顶层拖放/粘贴/命令
行/转发、文本对话框、文件
夹内成员都认；形不符/没有
可抽文字不认，压缩包内成
员不递归。测试数据手写同
形结构（含准则箭头/控制规
则/定时监听/GBK 编码声
明）。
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
    '<definitions xmlns="http://www.omg.org/spec/CMMN/20151109/MODEL"'
    ' xmlns:cmmndi="http://www.omg.org/spec/CMMN/20151109/CMMNDI"'
    ' name="贷款案例模型">\n'
    '  <case id="loan" name="贷款申请案例">\n'
    "    <caseRoles>\n"
    '      <caseRole id="manager" name="客户经理"/>\n'
    '      <caseRole id="approver" name="审批人"/>\n'
    "    </caseRoles>\n"
    "    <caseFileModel>\n"
    '      <caseFileItem id="materials" name="申请材料"/>\n'
    "    </caseFileModel>\n"
    '    <casePlanModel id="plan" name="贷款办理">\n'
    '      <planItem id="pi_apply" definitionRef="ht_apply"/>\n'
    '      <planItem id="pi_review" definitionRef="ht_review">\n'
    '        <entryCriterion sentryRef="s_review"/>\n'
    "        <planItemControl>\n"
    "          <requiredRule><condition>"
    "<expression>材料齐全</expression></condition></requiredRule>\n"
    "        </planItemControl>\n"
    "      </planItem>\n"
    '      <planItem id="pi_done" definitionRef="ms_done">\n'
    '        <entryCriterion sentryRef="s_done"/>\n'
    "      </planItem>\n"
    '      <planItem id="pi_stage" definitionRef="st_close">\n'
    '        <exitCriterion sentryRef="s_exit"/>\n'
    "      </planItem>\n"
    '      <sentry id="s_review">\n'
    '        <onPart><planItemOnPart sourceRef="pi_apply"/></onPart>\n'
    "        <ifPart><condition>"
    "<expression>申请材料齐全</expression></condition></ifPart>\n"
    "      </sentry>\n"
    '      <sentry id="s_done">'
    '<onPart><planItemOnPart sourceRef="pi_review"/></onPart></sentry>\n'
    '      <sentry id="s_exit">\n'
    '        <onPart><planItemOnPart sourceRef="pi_done"/></onPart>\n'
    "        <ifPart><condition>"
    "<expression>案例关闭</expression></condition></ifPart>\n"
    "      </sentry>\n"
    '      <humanTask id="ht_apply" name="提交申请"/>\n'
    '      <humanTask id="ht_review" name="审核材料"/>\n'
    '      <milestone id="ms_done" name="审批完成"/>\n'
    '      <stage id="st_close" name="结案阶段">\n'
    '        <planItem id="pi_archive" definitionRef="ht_archive"/>\n'
    '        <humanTask id="ht_archive" name="归档"/>\n'
    "      </stage>\n"
    '      <timerEventListener id="timer" name="超时提醒">\n'
    "        <timerExpression><expression>3天未处理</expression>"
    "</timerExpression>\n"
    "      </timerEventListener>\n"
    "      <extensionElements>"
    '<vendor:props xmlns:vendor="urn:x" name="扩展不进正文"/>'
    "</extensionElements>\n"
    "    </casePlanModel>\n"
    "  </case>\n"
    '  <textAnnotation id="note"><text>材料保留五年</text></textAnnotation>\n'
    '  <association sourceRef="note" targetRef="pi_review"/>\n'
    '  <cmmndi:CMMNDI><cmmndi:CMMNDiagram name="图元不进正文"/></cmmndi:CMMNDI>\n'
    "</definitions>\n"
)
_EXPECTED = [
    "贷款案例模型",
    "贷款申请案例",
    "客户经理",
    "审批人",
    "申请材料",
    "贷款办理",
    "提交申请 → 审核材料（申请材料齐全）",
    "材料齐全",
    "审核材料 → 审批完成",
    "审批完成 → 结案阶段（退出）（案例关闭）",
    "提交申请",
    "审核材料",
    "审批完成",
    "结案阶段",
    "归档",
    "超时提醒",
    "3天未处理",
    "材料保留五年",
    "材料保留五年 — 审核材料",
]


def _write_model(path, document=_MODEL):
    path.write_text(document, encoding="utf-8")
    return path


def test_case_criteria_and_rules(tmp_path):
    # 模型/案例/角色/文件项/计
    # 划名、入口/出口准则箭头、
    # 控制规则、定义名、定时表
    # 达式、注释关联逐行出，扩
    # 展与图元不进。
    path = _write_model(tmp_path / "loan.cmmn")
    assert _lines(path) == _EXPECTED


def test_task_kinds_and_named_plan_item(tmp_path):
    # 流程/案例/决策任务、用户
    # 事件监听、计划项自带名、
    # 文件项定义名回退、说明多
    # 行逐行出。
    document = (
        "<definitions>"
        '<case name="理赔案例"><casePlanModel name="理赔办理">'
        '<planItem id="p1" name="初审" definitionRef="dt">'
        "<documentation>先核对保单\n再核对发票</documentation>"
        "</planItem>"
        '<processTask id="pt" name="自动核价"/>'
        '<caseTask id="ct" name="子案例调查"/>'
        '<decisionTask id="dt" name="赔付决策"/>'
        '<userEventListener id="ue" name="客户补件"/>'
        "</casePlanModel>"
        "<caseFileModel>"
        '<caseFileItem id="f1" definitionRef="fd"/>'
        "</caseFileModel></case>"
        '<caseFileItemDefinition id="fd" name="发票原件"/>'
        "</definitions>"
    )
    path = _write_model(tmp_path / "claim.cmmn", document)
    assert _lines(path) == [
        "理赔案例",
        "理赔办理",
        "初审",
        "先核对保单",
        "再核对发票",
        "自动核价",
        "子案例调查",
        "赔付决策",
        "客户补件",
        "发票原件",
        "发票原件",
    ]


def test_condition_only_and_unknown_sentry(tmp_path):
    # 准则只有条件时出计划项加
    # 条件；sentryRef 指向不存
    # 在的 sentry 不出假行。
    document = (
        "<definitions>"
        '<case name="案例"><casePlanModel name="计划">'
        '<planItem id="p1" definitionRef="ht">'
        '<entryCriterion sentryRef="s1"/>'
        '<exitCriterion sentryRef="missing"/>'
        "</planItem>"
        '<sentry id="s1"><ifPart><condition>'
        "<expression>金额超限</expression></condition></ifPart></sentry>"
        '<humanTask id="ht" name="复核"/>'
        "</casePlanModel></case></definitions>"
    )
    path = _write_model(tmp_path / "cond.cmmn", document)
    assert _lines(path) == ["案例", "计划", "复核（金额超限）", "复核"]


def test_repetition_and_manual_rules(tmp_path):
    document = (
        "<definitions>"
        '<case name="案例"><casePlanModel name="计划">'
        '<planItem id="p1" definitionRef="ht">'
        "<planItemControl>"
        "<repetitionRule><condition>"
        "<expression>未通过可重做</expression></condition></repetitionRule>"
        "<manualActivationRule><condition>"
        "<expression>经理手动启动</expression></condition>"
        "</manualActivationRule>"
        "</planItemControl></planItem>"
        '<humanTask id="ht" name="复核"/>'
        "</casePlanModel></case></definitions>"
    )
    path = _write_model(tmp_path / "rules.cmmn", document)
    assert _lines(path) == ["案例", "计划", "未通过可重做", "经理手动启动", "复核"]


def test_case_file_source_sentry(tmp_path):
    # 来源是案例文件项时箭头同
    # 样解析。
    document = (
        "<definitions>"
        '<case name="案例">'
        "<caseFileModel>"
        '<caseFileItem id="f1" name="病历"/>'
        "</caseFileModel>"
        '<casePlanModel name="计划">'
        '<planItem id="p1" definitionRef="ht">'
        '<entryCriterion sentryRef="s1"/></planItem>'
        '<sentry id="s1"><onPart>'
        '<caseFileItemOnPart sourceRef="f1"/></onPart></sentry>'
        '<humanTask id="ht" name="评估"/>'
        "</casePlanModel></case></definitions>"
    )
    path = _write_model(tmp_path / "file.cmmn", document)
    assert _lines(path) == ["案例", "病历", "计划", "病历 → 评估", "评估"]


def test_annotation_multiline(tmp_path):
    document = (
        "<definitions>"
        '<case name="案例"><casePlanModel name="计划">'
        '<humanTask id="ht" name="复核"/>'
        "</casePlanModel></case>"
        '<textAnnotation id="n"><text>第一行\n第二行</text></textAnnotation>'
        "</definitions>"
    )
    path = _write_model(tmp_path / "note.cmmn", document)
    assert _lines(path) == ["案例", "计划", "复核", "第一行", "第二行"]


def test_gbk_encoded_model(tmp_path):
    # 中文建模工具常见 GBK 编
    # 码声明，走大纲 XML 单点。
    path = tmp_path / "loan.cmmn"
    path.write_bytes(_MODEL.replace('encoding="UTF-8"', 'encoding="gbk"').encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 根形不符、XML 损坏、带
    # ENTITY、没有 case、没有
    # 可抽文字整份拒绝。
    cases = {
        "wrong-root.cmmn": '<case name="案例"/>',
        "malformed.cmmn": "<definitions><case>",
        "entity.cmmn": (
            '<?xml version="1.0"?><!DOCTYPE definitions [<!ENTITY x "案例">]>'
            '<definitions><case name="&x;"/></definitions>'
        ),
        "no-case.cmmn": (
            '<definitions><caseFileItemDefinition id="i" name="条目"/></definitions>'
        ),
        "no-text.cmmn": (
            "<definitions><case><casePlanModel>"
            '<planItem id="p" definitionRef="missing"/>'
            "</casePlanModel></case></definitions>"
        ),
        "empty.cmmn": "",
    }
    for name, document in cases.items():
        path = _write_model(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_model(folder / "2.cmmn")
    (folder / "3.cmmn").write_text("<definitions>", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_cmmn_inside_archive_not_recursive(tmp_path):
    inner = _write_model(tmp_path / "a.cmmn")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.cmmn")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_cmmn_accepted_bad_and_cap(tmp_path):
    path = _write_model(tmp_path / "loan.cmmn")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CMMN 案例模型 .cmmn" in usage_text("0.0.0")

    bad = tmp_path / "bad.cmmn"
    bad.write_text("<definitions>", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CMMN 案例模型里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CMMN 案例模型" in decision.stderr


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


def test_text_dialog_cmmn_expands_and_filter_lists_it(tmp_path):
    path = _write_model(tmp_path / "loan.cmmn")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["loan.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_cmmn(tmp_path):
    path = _write_model(tmp_path / "loan.cmmn")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
