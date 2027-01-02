"""EMF Ecore 元模型导入（ADR-984）。

盘点：建模侧已认 PlantUML
图（ADR-976）、Mermaid 图
（ADR-977）、D2 图
（ADR-978）、OMG 三件套
BPMN/DMN/CMMN
（ADR-979 至 ADR-981）、
ArchiMate 架构模型
（ADR-982）与 UML XMI 模
型（ADR-983），唯 Eclipse
EMF 的元模型 .ecore 全路
不认——包/类/属性/引用/
操作只能在 EMF 编辑器里逐
项复制。格式是 XML：根
ecore:EPackage，
eClassifiers 以 xsi:type
分 EClass/EEnum/
EDataType，成员是
eStructuralFeatures/
eOperations，类型以
eType="#//名"互指，父类
在 eSuperTypes，文档在
eAnnotations 的
documentation detail。
改：有界解析抽包/类/成员
成单个纯文本 .txt 进同一
缓存与文本预览队列；顶层
拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员
都认；形不符/没有可抽文
字不认，压缩包内成员不递
归。测试数据手写同形结构
（含子包/多重性/默认值/
枚举/文档注解/GBK 编码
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
    '<ecore:EPackage xmi:version="2.0"'
    ' xmlns:xmi="http://www.omg.org/XMI"'
    ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
    ' xmlns:ecore="http://www.eclipse.org/emf/2002/Ecore"'
    ' name="order" nsURI="http://example/order" nsPrefix="order">\n'
    '  <eAnnotations source="http://www.eclipse.org/emf/2002/GenModel">\n'
    '    <details key="documentation" value="订单元模型第一行&#10;订单元模型第二行"/>\n'
    '    <details key="complianceLevel" value="8.0"/>\n'
    "  </eAnnotations>\n"
    '  <eClassifiers xsi:type="ecore:EClass" name="命名元素" abstract="true">\n'
    '    <eStructuralFeatures xsi:type="ecore:EAttribute" name="名称"'
    ' eType="ecore:EDataType http://www.eclipse.org/emf/2002/Ecore#//EString"/>\n'
    "  </eClassifiers>\n"
    '  <eClassifiers xsi:type="ecore:EClass" name="订单" eSuperTypes="#//命名元素">\n'
    '    <eStructuralFeatures xsi:type="ecore:EAttribute" name="编号"'
    ' lowerBound="1" eType="#//EString"/>\n'
    '    <eStructuralFeatures xsi:type="ecore:EAttribute" name="金额"'
    ' eType="#//金额类型" defaultValueLiteral="0.0"/>\n'
    '    <eStructuralFeatures xsi:type="ecore:EReference" name="明细"'
    ' upperBound="-1" containment="true" eType="#//订单明细"/>\n'
    '    <eOperations name="提交" eType="#//订单状态">\n'
    '      <eParameters name="备注" eType="#//EString"/>\n'
    '      <eAnnotations source="http://www.eclipse.org/emf/2002/GenModel">'
    '<details key="documentation" value="提交后不可改"/></eAnnotations>\n'
    "    </eOperations>\n"
    "  </eClassifiers>\n"
    '  <eClassifiers xsi:type="ecore:EDataType" name="金额类型"'
    ' instanceClassName="java.math.BigDecimal"/>\n'
    '  <eClassifiers xsi:type="ecore:EClass" name="订单明细"/>\n'
    '  <eClassifiers xsi:type="ecore:EEnum" name="订单状态">\n'
    '    <eLiterals name="待支付" value="0"/>\n'
    '    <eLiterals name="已完成" value="1" literal="done"/>\n'
    "  </eClassifiers>\n"
    '  <eSubpackages name="支付">\n'
    '    <eClassifiers xsi:type="ecore:EClass" name="支付单"/>\n'
    "  </eSubpackages>\n"
    "</ecore:EPackage>\n"
)
_EXPECTED = [
    "order",
    "订单元模型第一行",
    "订单元模型第二行",
    "命名元素",
    "名称：EString",
    "订单",
    "订单 → 命名元素",
    "编号：EString [1]",
    "金额：金额类型 = 0.0",
    "明细：订单明细 [0..*]",
    "提交（备注：EString） → 订单状态",
    "提交后不可改",
    "金额类型（java.math.BigDecimal）",
    "订单明细",
    "订单状态",
    "待支付",
    "已完成 = done",
    "支付",
    "支付单",
]


def _write_model(path, document=_MODEL):
    path.write_text(document, encoding="utf-8")
    return path


def test_ecore_package_classes_and_members(tmp_path):
    # 包/文档注解/类/父类箭
    # 头/属性多重性与默认值/
    # 引用/操作/数据类型/枚举
    # /子包逐行出，非文档注解
    # 不进。
    path = _write_model(tmp_path / "order.ecore")
    assert _lines(path) == _EXPECTED


def test_external_and_nested_type_references(tmp_path):
    # 外部文件与子包路径的
    # eType/eSuperTypes 取片
    # 段末名，泛型形参出名、
    # 界与 eGenericType 不进。
    document = (
        '<ecore:EPackage xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
        ' xmlns:ecore="http://www.eclipse.org/emf/2002/Ecore" name="库">'
        '<eClassifiers xsi:type="ecore:EClass" name="容器"'
        ' eSuperTypes="base.ecore#//基础/根元素">'
        '<eTypeParameters name="元素类型">'
        '<eBounds eType="#//根元素"/></eTypeParameters>'
        '<eStructuralFeatures xsi:type="ecore:EReference" name="条目"'
        ' lowerBound="1" upperBound="-1" eType="items.ecore#//条目">'
        '<eGenericType eClassifier="#//条目"/></eStructuralFeatures>'
        "</eClassifiers></ecore:EPackage>"
    )
    path = _write_model(tmp_path / "lib.ecore", document)
    assert _lines(path) == [
        "库",
        "容器",
        "容器 → 根元素",
        "元素类型",
        "条目：条目 [1..*]",
    ]


def test_operation_multiplicity_and_no_return(tmp_path):
    # 操作返回多重性缀在箭头
    # 前，无返回只出签名。
    document = (
        '<ecore:EPackage xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
        ' xmlns:ecore="http://www.eclipse.org/emf/2002/Ecore" name="服务">'
        '<eClassifiers xsi:type="ecore:EClass" name="查询">'
        '<eOperations name="全部" upperBound="-1" eType="#//订单"/>'
        '<eOperations name="清空"/>'
        "</eClassifiers></ecore:EPackage>"
    )
    path = _write_model(tmp_path / "svc.ecore", document)
    assert _lines(path) == ["服务", "查询", "全部（） [0..*] → 订单", "清空（）"]


def test_gbk_encoded_model(tmp_path):
    # 中文建模工具常见 GBK 编
    # 码声明，走大纲 XML 单点。
    path = tmp_path / "order.ecore"
    path.write_bytes(_MODEL.replace('encoding="UTF-8"', 'encoding="gbk"').encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 根形不符、XML 损坏、带
    # ENTITY、没有分类器、没
    # 有可抽文字整份拒绝。
    cases = {
        "wrong-root.ecore": "<elements><element name='甲'/></elements>",
        "malformed.ecore": "<ecore:EPackage><eClassifiers>",
        "entity.ecore": (
            '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY x "甲">]>'
            '<ecore:EPackage name="&x;">'
            '<eClassifiers name="乙"/></ecore:EPackage>'
        ),
        "no-classifier.ecore": '<ecore:EPackage name="只有包名"/>',
        "no-text.ecore": ("<ecore:EPackage><eClassifiers/></ecore:EPackage>"),
        "empty.ecore": "",
    }
    for name, document in cases.items():
        path = _write_model(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_model(folder / "2.ecore")
    (folder / "3.ecore").write_text("<ecore:EPackage>", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_ecore_inside_archive_not_recursive(tmp_path):
    inner = _write_model(tmp_path / "a.ecore")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.ecore")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_ecore_accepted_bad_and_cap(tmp_path):
    path = _write_model(tmp_path / "order.ecore")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "EMF Ecore 元模型 .ecore" in usage_text("0.0.0")

    bad = tmp_path / "bad.ecore"
    bad.write_text("<ecore:EPackage>", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "EMF Ecore 元模型里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个EMF Ecore 元模型" in decision.stderr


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


def test_text_dialog_ecore_expands_and_filter_lists_it(tmp_path):
    path = _write_model(tmp_path / "order.ecore")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_ecore(tmp_path):
    path = _write_model(tmp_path / "order.ecore")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_uppercase_suffix_and_child_etype(tmp_path):
    # 后缀大小写不敏感；eType
    # 写成子元素 href 时同样
    # 解名。
    document = (
        '<ecore:EPackage xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
        ' xmlns:ecore="http://www.eclipse.org/emf/2002/Ecore" name="包">'
        '<eClassifiers xsi:type="ecore:EClass" name="甲">'
        '<eStructuralFeatures xsi:type="ecore:EAttribute" name="值">'
        '<eType href="#//乙"/></eStructuralFeatures>'
        "</eClassifiers></ecore:EPackage>"
    )
    path = _write_model(tmp_path / "UPPER.ECORE", document)
    assert _lines(path) == ["包", "甲", "值：乙"]


def test_subpackage_only_model(tmp_path):
    # 根包无名、只有子包分类
    # 器时仍认，子包名与类逐
    # 行出。
    document = (
        '<ecore:EPackage xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
        ' xmlns:ecore="http://www.eclipse.org/emf/2002/Ecore">'
        '<eSubpackages name="子包">'
        '<eClassifiers xsi:type="ecore:EClass" name="乙"/>'
        "</eSubpackages></ecore:EPackage>"
    )
    path = _write_model(tmp_path / "sub.ecore", document)
    assert _lines(path) == ["子包", "乙"]
