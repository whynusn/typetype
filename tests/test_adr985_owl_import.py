"""OWL 本体导入（ADR-985）。

盘点：建模侧已认 PlantUML/Mermaid/D2 图（ADR-976 至
ADR-978）、OMG 三件套 BPMN/DMN/CMMN（ADR-979 至
ADR-981）、ArchiMate 架构模型（ADR-982）、UML XMI
模型（ADR-983）与 EMF Ecore 元模型（ADR-984），唯
W3C OWL 本体 .owl 全路不认——类/属性/个体/公理只能
在 Protégé 等本体编辑器里逐项复制。格式是 XML，两
种形并存：RDF/XML（根 rdf:RDF，owl:Class 等实体以
rdf:about 命名，rdfs:label/comment 注解，
subClassOf/domain/range 指关系，owl:Restriction
嵌在 subClassOf 里）与 OWL/XML（根 Ontology，
Declaration 声明、公理元素以 IRI 互指）。改：有界
解析抽实体与关系成单个纯文本 .txt 进同一缓存与文本
预览队列；顶层拖放/粘贴/命令行/转发、文本对话框、
文件夹内成员都认；形不符/没有可抽文字不认，压缩包
内成员不递归。测试数据手写同形结构（含限制/等价/
不交/逆属性/个体断言/OWL/XML 形/GBK 编码声明）。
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
    '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"'
    ' xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"'
    ' xmlns:owl="http://www.w3.org/2002/07/owl#"'
    ' xmlns:ex="http://example/order#"'
    ' xml:base="http://example/order">\n'
    '  <owl:Ontology rdf:about="">\n'
    "    <rdfs:label>订单本体</rdfs:label>\n"
    "    <rdfs:comment>订单领域第一行\n订单领域第二行</rdfs:comment>\n"
    '    <owl:imports rdf:resource="http://example/base"/>\n'
    "  </owl:Ontology>\n"
    '  <owl:Class rdf:about="#命名元素">\n'
    "    <rdfs:label>命名元素</rdfs:label>\n"
    "  </owl:Class>\n"
    '  <owl:Class rdf:about="#订单">\n'
    "    <rdfs:label>销售订单</rdfs:label>\n"
    '    <rdfs:subClassOf rdf:resource="#命名元素"/>\n'
    "    <rdfs:subClassOf>\n"
    "      <owl:Restriction>\n"
    '        <owl:onProperty rdf:resource="#明细"/>\n'
    '        <owl:someValuesFrom rdf:resource="#订单明细"/>\n'
    "      </owl:Restriction>\n"
    "    </rdfs:subClassOf>\n"
    '    <owl:equivalentClass rdf:resource="#采购单"/>\n'
    '    <owl:disjointWith rdf:resource="#退货单"/>\n'
    "  </owl:Class>\n"
    '  <owl:ObjectProperty rdf:about="#明细">\n'
    '    <rdfs:domain rdf:resource="#订单"/>\n'
    '    <rdfs:range rdf:resource="#订单明细"/>\n'
    '    <owl:inverseOf rdf:resource="#所属订单"/>\n'
    "  </owl:ObjectProperty>\n"
    '  <owl:DatatypeProperty rdf:about="#金额">\n'
    '    <rdfs:domain rdf:resource="#订单"/>\n'
    '    <rdfs:range rdf:resource="http://www.w3.org/2001/XMLSchema#decimal"/>\n'
    "  </owl:DatatypeProperty>\n"
    '  <owl:Class rdf:about="#状态集合">\n'
    '    <owl:unionOf rdf:parseType="Collection">\n'
    '      <owl:Class rdf:about="#待支付"/>\n'
    '      <owl:Class rdf:about="#已完成"/>\n'
    "    </owl:unionOf>\n"
    "  </owl:Class>\n"
    '  <owl:NamedIndividual rdf:about="#待支付">\n'
    '    <rdf:type rdf:resource="#订单状态"/>\n'
    "  </owl:NamedIndividual>\n"
    '  <ex:订单 rdf:about="#订单一">\n'
    "    <ex:金额>99.5</ex:金额>\n"
    '    <ex:明细 rdf:resource="#明细一"/>\n'
    "  </ex:订单>\n"
    "</rdf:RDF>\n"
)
_EXPECTED = [
    "订单本体",
    "订单领域第一行",
    "订单领域第二行",
    "导入 base",
    "命名元素",
    "订单",
    "销售订单",
    "订单 → 命名元素",
    "订单 → 明细（存在 订单明细）",
    "订单 = 采购单",
    "订单 ≠ 退货单",
    "明细",
    "明细 定义域 订单",
    "明细 值域 订单明细",
    "明细 ↔ 所属订单",
    "金额",
    "金额 定义域 订单",
    "金额 值域 decimal",
    "状态集合",
    "状态集合 = 待支付、已完成",
    "待支付",
    "待支付 → 订单状态",
    "订单一",
    "订单一 → 订单",
    "订单一 金额 99.5",
    "订单一 明细 明细一",
]

_OWLXML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Ontology xmlns="http://www.w3.org/2002/07/owl#"'
    ' ontologyIRI="http://example/order">\n'
    '  <Prefix name="ex" IRI="http://example/order#"/>\n'
    "  <Import>http://example/base</Import>\n"
    "  <Annotation>"
    '<AnnotationProperty abbreviatedIRI="rdfs:label"/>'
    "<Literal>订单本体</Literal></Annotation>\n"
    '  <Declaration><Class IRI="#订单"/></Declaration>\n'
    '  <Declaration><Class IRI="#命名元素"/></Declaration>\n'
    '  <Declaration><ObjectProperty IRI="#明细"/></Declaration>\n'
    "  <SubClassOf>"
    '<Class IRI="#订单"/><Class IRI="#命名元素"/></SubClassOf>\n'
    "  <SubClassOf>"
    '<Class IRI="#订单"/>'
    "<ObjectSomeValuesFrom>"
    '<ObjectProperty IRI="#明细"/><Class IRI="#订单明细"/>'
    "</ObjectSomeValuesFrom></SubClassOf>\n"
    "  <ObjectPropertyDomain>"
    '<ObjectProperty IRI="#明细"/><Class IRI="#订单"/>'
    "</ObjectPropertyDomain>\n"
    "  <AnnotationAssertion>"
    '<AnnotationProperty abbreviatedIRI="rdfs:comment"/>'
    "<IRI>#订单</IRI><Literal>客户下单后生成</Literal>"
    "</AnnotationAssertion>\n"
    "  <ClassAssertion>"
    '<Class IRI="#订单"/><NamedIndividual IRI="#订单一"/>'
    "</ClassAssertion>\n"
    "  <DataPropertyAssertion>"
    '<DataProperty IRI="#金额"/><NamedIndividual IRI="#订单一"/>'
    "<Literal>99.5</Literal></DataPropertyAssertion>\n"
    "</Ontology>\n"
)


def _write_model(path, document=_MODEL):
    path.write_text(document, encoding="utf-8")
    return path


def test_owl_rdfxml_entities_and_relations(tmp_path):
    # 本体头/导入/类/标签/注释
    # /父类/限制/等价/不交/属
    # 性定义域值域/逆属性/并集
    # /个体与断言逐行出。
    path = _write_model(tmp_path / "order.owl")
    assert _lines(path) == _EXPECTED


def test_owl_xml_form(tmp_path):
    # OWL/XML 形：声明/公理/注
    # 解断言/个体断言逐行出，
    # 前缀声明不进正文。
    path = _write_model(tmp_path / "order.owl", _OWLXML)
    assert _lines(path) == [
        "导入 base",
        "订单本体",
        "订单",
        "命名元素",
        "明细",
        "订单 → 命名元素",
        "订单 → 明细（存在 订单明细）",
        "明细 定义域 订单",
        "客户下单后生成",
        "订单一 → 订单",
        "订单一 金额 99.5",
    ]


def test_percent_encoded_and_cardinality_restriction(tmp_path):
    # IRI 百分号编码解回中文名，
    # 基数限制出「至少 N」。
    document = (
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"'
        ' xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"'
        ' xmlns:owl="http://www.w3.org/2002/07/owl#">'
        '<owl:Class rdf:about="#%E8%AE%A2%E5%8D%95">'
        "<rdfs:subClassOf><owl:Restriction>"
        '<owl:onProperty rdf:resource="#明细"/>'
        '<owl:minCardinality rdf:datatype="http://www.w3.org/2001/XMLSchema#nonNegativeInteger">1</owl:minCardinality>'
        "</owl:Restriction></rdfs:subClassOf>"
        "</owl:Class></rdf:RDF>"
    )
    path = _write_model(tmp_path / "enc.owl", document)
    assert _lines(path) == ["订单", "订单 → 明细（至少 1）"]


def test_gbk_encoded_model(tmp_path):
    # 中文建模工具常见 GBK 编
    # 码声明，走大纲 XML 单点。
    path = tmp_path / "order.owl"
    path.write_bytes(_MODEL.replace('encoding="UTF-8"', 'encoding="gbk"').encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 根形不符、XML 损坏、带
    # ENTITY、没有实体、没有
    # 可抽文字整份拒绝。
    cases = {
        "wrong-root.owl": "<elements><element name='甲'/></elements>",
        "malformed.owl": "<rdf:RDF><owl:Class>",
        "entity.owl": (
            '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY x "甲">]>'
            '<rdf:RDF><owl:Class rdf:about="#&x;"/></rdf:RDF>'
        ),
        "no-entity.owl": "<rdf:RDF/>",
        "no-text.owl": "<rdf:RDF><owl:Class/></rdf:RDF>",
        "empty-ontology.owl": "<Ontology/>",
        "empty.owl": "",
    }
    for name, document in cases.items():
        path = _write_model(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_model(folder / "2.owl")
    (folder / "3.owl").write_text("<rdf:RDF>", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_owl_inside_archive_not_recursive(tmp_path):
    inner = _write_model(tmp_path / "a.owl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.owl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_owl_accepted_bad_and_cap(tmp_path):
    path = _write_model(tmp_path / "order.owl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "OWL 本体 .owl" in usage_text("0.0.0")

    bad = tmp_path / "bad.owl"
    bad.write_text("<rdf:RDF>", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "OWL 本体里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个OWL 本体" in decision.stderr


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


def test_text_dialog_owl_expands_and_filter_lists_it(tmp_path):
    path = _write_model(tmp_path / "order.owl")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_owl(tmp_path):
    path = _write_model(tmp_path / "order.owl")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_uppercase_suffix_and_description(tmp_path):
    # 后缀大小写不敏感；
    # rdf:Description 带 type
    # 与标签时同样认。
    document = (
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"'
        ' xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#">'
        '<rdf:Description rdf:about="#张三">'
        '<rdf:type rdf:resource="#人"/>'
        "<rdfs:label>张三丰</rdfs:label>"
        "</rdf:Description></rdf:RDF>"
    )
    path = _write_model(tmp_path / "UPPER.OWL", document)
    assert _lines(path) == ["张三", "张三丰", "张三 → 人"]


def test_subproperty_and_equivalent_property(tmp_path):
    # 父属性箭头与等价属性等号
    # 行。
    document = (
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"'
        ' xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"'
        ' xmlns:owl="http://www.w3.org/2002/07/owl#">'
        '<owl:ObjectProperty rdf:about="#父亲">'
        '<rdfs:subPropertyOf rdf:resource="#父母"/>'
        '<owl:equivalentProperty rdf:resource="#爸爸"/>'
        "</owl:ObjectProperty></rdf:RDF>"
    )
    path = _write_model(tmp_path / "family.owl", document)
    assert _lines(path) == ["父亲", "父亲 → 父母", "父亲 = 爸爸"]
