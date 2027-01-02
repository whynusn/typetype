"""OWL/XML 本体 .owx 导入（ADR-1023）。

盘点：语义网族已认 OWL
RDF/XML 与宽松 OWL/XML 形
（.owl）、Manchester 语法
.omn，唯 OWL/XML 专用扩
展名 .owx 全路不认——
Protege 按 OWL/XML 导出
的本体改名才能进。格式是
根 Ontology + Prefix/
Import/Annotation 先行 +
Declaration 与公理元素。
改：严格对账命名空间/元
素序/前缀/元数，未知构造
整份拒绝，声明与公理抽成
单个纯文本 .txt 进同一缓
存与文本预览队列；顶层拖
放/粘贴/命令行/转发、文
本对话框、文件夹内成员都
认；压缩包内成员不递归。
测试数据手写同形结构（含
属性链/键/面/否定断言/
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


_DOCUMENT = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Ontology xmlns="http://www.w3.org/2002/07/owl#"'
    ' ontologyIRI="http://example.org/clinic">\n'
    '  <Prefix name="ex:" fullIRI="http://example.org/"/>\n'
    '  <Prefix name="rdfs:"'
    ' fullIRI="http://www.w3.org/2000/01/rdf-schema#"/>\n'
    "  <Import>http://example.org/base</Import>\n"
    "  <Annotation>"
    '<AnnotationProperty abbreviatedIRI="rdfs:label"/>'
    '<Literal xml:lang="zh">诊所本体</Literal>'
    "</Annotation>\n"
    "  <Declaration>"
    '<Class abbreviatedIRI="ex:Patient"/>'
    "</Declaration>\n"
    "  <SubClassOf>"
    "<Annotation>"
    '<AnnotationProperty abbreviatedIRI="rdfs:comment"/>'
    "<Literal>患者类</Literal>"
    "</Annotation>"
    '<Class abbreviatedIRI="ex:Patient"/>'
    "<ObjectIntersectionOf>"
    '<Class abbreviatedIRI="ex:Person"/>'
    "<ObjectSomeValuesFrom>"
    '<ObjectProperty abbreviatedIRI="ex:hasDiagnosis"/>'
    '<Class abbreviatedIRI="ex:Diagnosis"/>'
    "</ObjectSomeValuesFrom>"
    "<DataAllValuesFrom>"
    '<DataProperty abbreviatedIRI="ex:age"/>'
    "<DatatypeRestriction>"
    '<Datatype abbreviatedIRI="xsd:integer"/>'
    '<FacetRestriction facet="xsd:minInclusive">'
    "<Literal>0</Literal>"
    "</FacetRestriction>"
    '<FacetRestriction facet="xsd:maxInclusive">'
    "<Literal>150</Literal>"
    "</FacetRestriction>"
    "</DatatypeRestriction>"
    "</DataAllValuesFrom>"
    "</ObjectIntersectionOf>"
    "</SubClassOf>\n"
    "  <ObjectPropertyDomain>"
    '<ObjectProperty abbreviatedIRI="ex:hasDiagnosis"/>'
    '<Class abbreviatedIRI="ex:Patient"/>'
    "</ObjectPropertyDomain>\n"
    "  <InverseObjectProperties>"
    '<ObjectProperty abbreviatedIRI="ex:hasDiagnosis"/>'
    '<ObjectProperty abbreviatedIRI="ex:isDiagnosisOf"/>'
    "</InverseObjectProperties>\n"
    "  <FunctionalDataProperty>"
    '<DataProperty abbreviatedIRI="ex:age"/>'
    "</FunctionalDataProperty>\n"
    "  <ClassAssertion>"
    '<Class abbreviatedIRI="ex:Patient"/>'
    '<NamedIndividual abbreviatedIRI="ex:John"/>'
    "</ClassAssertion>\n"
    "  <DataPropertyAssertion>"
    '<DataProperty abbreviatedIRI="ex:age"/>'
    '<NamedIndividual abbreviatedIRI="ex:John"/>'
    "<Literal>30</Literal>"
    "</DataPropertyAssertion>\n"
    "  <NegativeObjectPropertyAssertion>"
    '<ObjectProperty abbreviatedIRI="ex:hasDiagnosis"/>'
    '<NamedIndividual abbreviatedIRI="ex:John"/>'
    '<NamedIndividual abbreviatedIRI="ex:Flu"/>'
    "</NegativeObjectPropertyAssertion>\n"
    "  <AnnotationAssertion>"
    '<AnnotationProperty abbreviatedIRI="rdfs:label"/>'
    "<AbbreviatedIRI>ex:Patient</AbbreviatedIRI>"
    "<Literal>患者</Literal>"
    "</AnnotationAssertion>\n"
    "</Ontology>\n"
)
_EXPECTED = [
    "OWL/XML 本体",
    "本体 http://example.org/clinic",
    "导入 http://example.org/base",
    "标注 rdfs:label：诊所本体",
    "类 ex:Patient",
    "ex:Patient 上位类 ex:Person 且 ex:hasDiagnosis 存在 ex:Diagnosis"
    " 且 ex:age 仅限 xsd:integer（不小于 0，不大于 150）",
    "标注 rdfs:comment：患者类",
    "ex:hasDiagnosis 定义域 ex:Patient",
    "逆属性 ex:hasDiagnosis ↔ ex:isDiagnosisOf",
    "函数性数据属性 ex:age",
    "类型 ex:John：ex:Patient",
    "事实 ex:John ex:age → 30",
    "事实 非 ex:John ex:hasDiagnosis → ex:Flu",
    "标注 ex:Patient rdfs:label：患者",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_declarations_axioms_and_annotations(tmp_path):
    path = _write_doc(tmp_path / "clinic.owx")
    assert _lines(path) == _EXPECTED


def test_chain_key_cardinality_and_oneof(tmp_path):
    document = (
        '<Ontology xmlns="http://www.w3.org/2002/07/owl#"'
        ' ontologyIRI="http://example.org/geo">'
        '<Prefix name="ex:" fullIRI="http://example.org/"/>'
        "<EquivalentClasses>"
        '<Class abbreviatedIRI="ex:Place"/>'
        "<ObjectUnionOf>"
        '<Class abbreviatedIRI="ex:City"/>'
        '<Class abbreviatedIRI="ex:Town"/>'
        "</ObjectUnionOf>"
        "</EquivalentClasses>"
        "<DisjointUnion>"
        '<Class abbreviatedIRI="ex:Place"/>'
        '<Class abbreviatedIRI="ex:City"/>'
        '<Class abbreviatedIRI="ex:Town"/>'
        "</DisjointUnion>"
        "<HasKey>"
        '<Class abbreviatedIRI="ex:Place"/>'
        '<ObjectProperty abbreviatedIRI="ex:hasCode"/>'
        "</HasKey>"
        "<SubClassOf>"
        '<Class abbreviatedIRI="ex:Capital"/>'
        '<ObjectMinCardinality cardinality="2">'
        "<ObjectInverseOf>"
        '<ObjectProperty abbreviatedIRI="ex:contains"/>'
        "</ObjectInverseOf>"
        '<Class abbreviatedIRI="ex:City"/>'
        "</ObjectMinCardinality>"
        "</SubClassOf>"
        "<SubObjectPropertyOf>"
        "<ObjectPropertyChain>"
        '<ObjectProperty abbreviatedIRI="ex:locatedIn"/>'
        '<ObjectProperty abbreviatedIRI="ex:partOf"/>'
        "</ObjectPropertyChain>"
        '<ObjectProperty abbreviatedIRI="ex:locatedIn"/>'
        "</SubObjectPropertyOf>"
        "<TransitiveObjectProperty>"
        '<ObjectProperty abbreviatedIRI="ex:locatedIn"/>'
        "</TransitiveObjectProperty>"
        "<DatatypeDefinition>"
        '<Datatype abbreviatedIRI="ex:Code"/>'
        "<DataOneOf><Literal>A</Literal><Literal>B</Literal></DataOneOf>"
        "</DatatypeDefinition>"
        "<DifferentIndividuals>"
        '<NamedIndividual abbreviatedIRI="ex:Beijing"/>'
        '<NamedIndividual abbreviatedIRI="ex:Shanghai"/>'
        "</DifferentIndividuals>"
        "</Ontology>"
    )
    path = _write_doc(tmp_path / "geo.owx", document)
    assert _lines(path) == [
        "OWL/XML 本体",
        "本体 http://example.org/geo",
        "等价类 ex:Place = ex:City 或 ex:Town",
        "互不相交并集 ex:Place = ex:City、ex:Town",
        "键属性 ex:Place：ex:hasCode",
        "ex:Capital 上位类 逆 ex:contains 至少 2 个 ex:City",
        "属性链 ex:locatedIn → ex:partOf 上位 ex:locatedIn",
        "传递对象属性 ex:locatedIn",
        "数据类型定义 ex:Code = 取自 {A、B}",
        "不同个体 ex:Beijing ≠ ex:Shanghai",
    ]


def test_gbk_declared_owx(tmp_path):
    document = (
        '<?xml version="1.0" encoding="GBK"?>'
        '<Ontology xmlns="http://www.w3.org/2002/07/owl#"'
        ' ontologyIRI="http://example.org/demo">'
        '<Prefix name="ex:" fullIRI="http://example.org/"/>'
        "<Declaration>"
        '<Class abbreviatedIRI="ex:Person"/>'
        "</Declaration>"
        "<AnnotationAssertion>"
        '<AnnotationProperty abbreviatedIRI="rdfs:label"/>'
        "<AbbreviatedIRI>ex:Person</AbbreviatedIRI>"
        "<Literal>中文标注</Literal>"
        "</AnnotationAssertion>"
        "</Ontology>"
    )
    path = tmp_path / "demo.owx"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "OWL/XML 本体",
        "本体 http://example.org/demo",
        "类 ex:Person",
        "标注 ex:Person rdfs:label：中文标注",
    ]


def test_bad_shape_and_no_axiom_rejected(tmp_path):
    head = (
        '<Ontology xmlns="http://www.w3.org/2002/07/owl#"'
        ' ontologyIRI="http://example.org/o">'
        '<Prefix name="ex:" fullIRI="http://example.org/"/>'
    )
    declaration = '<Declaration><Class abbreviatedIRI="ex:A"/></Declaration>'
    cases = {
        "empty.owx": "",
        "plain.owx": "这不是本体",
        "wrong-root.owx": '<Ontology xmlns="http://example.org/"/>',
        "no-ns.owx": "<Ontology>" + declaration + "</Ontology>",
        "prefix-only.owx": head + "</Ontology>",
        "import-only.owx": head + "<Import>http://example.org/base</Import></Ontology>",
        "undeclared.owx": head
        + "<Declaration>"
        + '<Class abbreviatedIRI="zz:A"/>'
        + "</Declaration></Ontology>",
        "unknown-axiom.owx": head + "<Widget/></Ontology>",
        "unknown-attr.owx": head.replace(
            'ontologyIRI="http://example.org/o"',
            'ontologyIRI="http://example.org/o" sparkly="1"',
        )
        + declaration
        + "</Ontology>",
        "late-prefix.owx": head
        + declaration
        + '<Prefix name="zz:" fullIRI="http://z/"/>'
        + "</Ontology>",
        "dup-prefix.owx": head
        + '<Prefix name="ex:" fullIRI="http://example.org/"/>'
        + declaration
        + "</Ontology>",
        "bad-arity.owx": head
        + "<SubClassOf>"
        + '<Class abbreviatedIRI="ex:A"/>'
        + "</SubClassOf></Ontology>",
        "bad-cardinality.owx": head
        + "<SubClassOf>"
        + '<Class abbreviatedIRI="ex:A"/>'
        + '<ObjectMinCardinality cardinality="x">'
        + '<ObjectProperty abbreviatedIRI="ex:p"/>'
        + "</ObjectMinCardinality></SubClassOf></Ontology>",
        "bad-facet.owx": head
        + "<DatatypeDefinition>"
        + '<Datatype abbreviatedIRI="ex:D"/>'
        + "<DatatypeRestriction>"
        + '<Datatype abbreviatedIRI="xsd:integer"/>'
        + '<FacetRestriction facet="xsd:wide">'
        + "<Literal>3</Literal></FacetRestriction>"
        + "</DatatypeRestriction></DatatypeDefinition></Ontology>",
        "entity-iri.owx": head
        + '<!DOCTYPE Ontology [<!ENTITY x "y">]>'
        + declaration
        + "</Ontology>",
        "broken.owx": head + declaration,
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.owx")
    (folder / "3.owx").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_owx_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.owx")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.owx")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_owx_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "clinic.owx")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "OWL/XML 本体 .owx" in usage_text("0.0.0")

    bad = tmp_path / "bad.owx"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "OWL/XML 本体里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个OWL/XML 本体" in decision.stderr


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


def test_text_dialog_owx_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "clinic.owx")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["clinic.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.OWX")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
