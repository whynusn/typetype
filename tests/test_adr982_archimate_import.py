"""ArchiMate 架构模型导入（ADR-982）。

盘点：建模侧已认 PlantUML
图（ADR-976）、Mermaid 图
（ADR-977）、D2 图
（ADR-978）与 OMG 三件套
BPMN/DMN/CMMN
（ADR-979 至 ADR-981），
唯企业架构建模的 ArchiMate
模型 .archimate 全路不
认——元素/关系只能在建模
工具里逐项复制。格式有两
形：Open Group 交换形（根
model，element 带
identifier 与子元素
name，relationship 以
source/target 指元素）与
Archi 原生形（根
archimate:model，folder
下 element 带 @name，关系
也是 element）。改：有界解
析抽元素与关系成单个纯文
本 .txt 进同一缓存与文本
预览队列；顶层拖放/粘贴/
命令行/转发、文本对话
框、文件夹内成员都认；形
不符/没有可抽文字不认，
压缩包内成员不递归。测试
数据手写同形结构（含两形
/关系箭头/属性/GBK 编码
声明）。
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
    '<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/"'
    ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
    ' identifier="id-model">\n'
    "  <name>企业架构模型</name>\n"
    "  <documentation>架构说明第一行\n架构说明第二行</documentation>\n"
    "  <elements>\n"
    '    <element identifier="id-customer" xsi:type="BusinessActor">\n'
    "      <name>客户</name>\n"
    "      <documentation>重要客户</documentation>\n"
    "      <properties>\n"
    '        <property propertyDefinitionRef="id-owner">'
    "<value>架构组</value></property>\n"
    "      </properties>\n"
    "    </element>\n"
    '    <element identifier="id-service" xsi:type="BusinessService">\n'
    "      <name>订单服务</name>\n"
    "    </element>\n"
    '    <element identifier="id-system" xsi:type="ApplicationComponent">\n'
    "      <name>订单系统</name>\n"
    "    </element>\n"
    "  </elements>\n"
    "  <relationships>\n"
    '    <relationship identifier="id-r1" source="id-service"'
    ' target="id-customer" xsi:type="Serving">\n'
    "      <name>服务客户</name>\n"
    "    </relationship>\n"
    '    <relationship identifier="id-r2" source="id-system"'
    ' target="id-service" xsi:type="Realization"/>\n'
    "  </relationships>\n"
    "  <organizations>\n"
    '    <item identifierRef="id-customer"><label>组织不进正文</label></item>\n'
    "  </organizations>\n"
    "  <propertyDefinitions>\n"
    '    <propertyDefinition identifier="id-owner" type="string">\n'
    "      <name>负责人</name>\n"
    "    </propertyDefinition>\n"
    "  </propertyDefinitions>\n"
    "  <views>\n"
    '    <view identifier="id-view" xsi:type="Diagram">\n'
    "      <name>总览视图</name>\n"
    '      <node identifier="id-node" elementRef="id-customer"'
    ' x="10" y="20" w="100" h="50">\n'
    "        <label>图元不进正文</label>\n"
    "      </node>\n"
    '      <connection identifier="id-conn" relationshipRef="id-r1"'
    ' source="id-node" target="id-node"/>\n'
    "    </view>\n"
    "  </views>\n"
    "</model>\n"
)
_EXPECTED = [
    "企业架构模型",
    "架构说明第一行",
    "架构说明第二行",
    "客户",
    "重要客户",
    "负责人：架构组",
    "订单服务",
    "订单系统",
    "订单服务 → 客户（服务客户）",
    "订单系统 → 订单服务",
    "总览视图",
]


def _write_model(path, document=_MODEL):
    path.write_text(document, encoding="utf-8")
    return path


def test_exchange_elements_relationships_and_view(tmp_path):
    # 交换形：模型/说明/元素/
    # 属性/关系箭头/视图逐行
    # 出，组织与图元不进。
    path = _write_model(tmp_path / "enterprise.archimate")
    assert _lines(path) == _EXPECTED


def test_native_archi_model(tmp_path):
    # 原生形：folder 下元素、
    # 关系元素、图元素同口径，
    # folder 名与图元不进。
    document = (
        '<archimate:model xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
        ' xmlns:archimate="http://www.archimatetool.com/archimate"'
        ' name="原生模型" id="m1">'
        "<purpose>梳理系统边界</purpose>"
        '<folder name="Business" id="f1" type="business">'
        '<element xsi:type="archimate:BusinessActor" name="客户" id="a">'
        "<documentation>重要客户</documentation>"
        '<property key="等级" value="重要"/>'
        "</element>"
        '<element xsi:type="archimate:ApplicationComponent"'
        ' name="订单系统" id="b"/>'
        '<element xsi:type="archimate:ServingRelationship" name="支撑"'
        ' id="r" source="b" target="a"/>'
        "</folder>"
        '<folder name="Views" id="f2" type="diagrams">'
        '<element xsi:type="archimate:ArchimateDiagramModel" name="总览" id="v">'
        '<child xsi:type="archimate:DiagramObject" id="c1" archimateElement="a">'
        '<bounds x="10" y="20" width="100" height="50"/>'
        "</child>"
        '<connection xsi:type="archimate:DiagramModelArchimateConnection"'
        ' id="c2" relationship="r" source="c1" target="c1"/>'
        "</element>"
        "</folder>"
        "</archimate:model>"
    )
    path = _write_model(tmp_path / "native.archimate", document)
    assert _lines(path) == [
        "原生模型",
        "梳理系统边界",
        "客户",
        "重要客户",
        "等级：重要",
        "订单系统",
        "订单系统 → 客户（支撑）",
        "总览",
    ]


def test_dangling_and_unnamed_relationship(tmp_path):
    # 引用悬空的关系不出假箭
    # 头行，有名出关系名、无名
    # 不出。
    document = (
        "<model><name>模型</name><elements>"
        '<element identifier="a"><name>甲</name></element>'
        "</elements><relationships>"
        '<relationship identifier="r1" source="a" target="missing">'
        "<name>指向未知</name></relationship>"
        '<relationship identifier="r2" source="x" target="y"/>'
        "</relationships></model>"
    )
    path = _write_model(tmp_path / "dangling.archimate", document)
    assert _lines(path) == ["模型", "甲", "指向未知"]


def test_label_fallback_and_sketch_view(tmp_path):
    # 元素只有 label 时以
    # label 作名；草图/画布图
    # 元素只出图名。
    document = (
        '<model xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        "<elements>"
        '<element identifier="a"><label>标签元素</label></element>'
        "</elements>"
        '<folder name="Views">'
        '<element xsi:type="archimate:SketchModel" name="草图" id="s">'
        '<child name="草图子项不进"/></element>'
        '<element xsi:type="archimate:CanvasModel" name="画布" id="c"/>'
        "</folder></model>"
    )
    path = _write_model(tmp_path / "label.archimate", document)
    assert _lines(path) == ["标签元素", "草图", "画布"]


def test_view_documentation_and_property(tmp_path):
    # 视图说明与属性逐行出，
    # 视图内节点标签不进。
    document = (
        "<model><views>"
        '<view identifier="v"><name>视图</name>'
        "<documentation>视图说明</documentation>"
        "<properties>"
        '<property propertyDefinitionRef="missing"><value>仅值</value></property>'
        "</properties>"
        '<node identifier="n"><label>节点不进</label></node>'
        "</view></views></model>"
    )
    path = _write_model(tmp_path / "view.archimate", document)
    assert _lines(path) == ["视图", "视图说明", "仅值"]


def test_property_key_only_and_value_only(tmp_path):
    document = (
        "<model><elements>"
        '<element identifier="a"><name>甲</name>'
        '<property key="仅键"/>'
        '<property value="仅值"/>'
        "</element></elements></model>"
    )
    path = _write_model(tmp_path / "prop.archimate", document)
    assert _lines(path) == ["甲", "仅键", "仅值"]


def test_gbk_encoded_model(tmp_path):
    # 中文建模工具常见 GBK 编
    # 码声明，走大纲 XML 单点。
    path = tmp_path / "enterprise.archimate"
    path.write_bytes(_MODEL.replace('encoding="UTF-8"', 'encoding="gbk"').encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 根形不符、XML 损坏、带
    # ENTITY、没有元素关系视
    # 图、没有可抽文字整份拒
    # 绝。
    cases = {
        "wrong-root.archimate": "<elements><element><name>甲</name></element></elements>",
        "malformed.archimate": "<model><elements>",
        "entity.archimate": (
            '<?xml version="1.0"?><!DOCTYPE model [<!ENTITY x "甲">]>'
            "<model><elements><element><name>&x;</name></element>"
            "</elements></model>"
        ),
        "no-element.archimate": "<model><name>只有模型名</name></model>",
        "no-text.archimate": (
            '<model><elements><element identifier="a"/></elements></model>'
        ),
        "empty.archimate": "",
    }
    for name, document in cases.items():
        path = _write_model(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_model(folder / "2.archimate")
    (folder / "3.archimate").write_text("<model>", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_archimate_inside_archive_not_recursive(tmp_path):
    inner = _write_model(tmp_path / "a.archimate")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.archimate")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_archimate_accepted_bad_and_cap(tmp_path):
    path = _write_model(tmp_path / "enterprise.archimate")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "ArchiMate 架构模型 .archimate" in usage_text("0.0.0")

    bad = tmp_path / "bad.archimate"
    bad.write_text("<model>", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "ArchiMate 架构模型里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个ArchiMate 架构模型" in decision.stderr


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


def test_text_dialog_archimate_expands_and_filter_lists_it(tmp_path):
    path = _write_model(tmp_path / "enterprise.archimate")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["enterprise.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_archimate(tmp_path):
    path = _write_model(tmp_path / "enterprise.archimate")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
