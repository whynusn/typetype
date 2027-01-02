"""OWL 本体 .ofn 导入（ADR-1019）。

盘点：本体族已认 OWL RDF/XML
（ADR-985）、Turtle/TriG/
N-Quads、Notation3、RIF，唯
OWL 2 函数语法 .ofn 全路不
认——本体文件只能在文本编
辑器里逐层看括号。格式是
Prefix/Ontology/Import/
Declaration 与类/属性公理、
个体断言、标注断言，类表
达式有交/并/补与限制。改：
有界解析把声明与公理抽成
单个纯文本 .txt 进同一缓
存与文本预览队列；顶层拖
放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；
语法损坏/没有公理不认，压
缩包内成员不递归。测试数
据手写同形结构（含限制表
达式/GBK 编码）。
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
    "Prefix(:=<http://example.com/family#>)\n"
    "Prefix(ex:=<http://example.com/family#>)\n"
    "Prefix(rdfs:=<http://www.w3.org/2000/01/rdf-schema#>)\n"
    "Ontology(<http://example.com/family>\n"
    "Import(<http://example.com/base.ofn>)\n"
    'Annotation(rdfs:label "家谱本体"@zh)\n'
    "Declaration(Class(ex:Person))\n"
    "Declaration(ObjectProperty(ex:hasParent))\n"
    "Declaration(NamedIndividual(ex:Alice))\n"
    "SubClassOf(ex:Student ex:Person)\n"
    "SubClassOf(ex:Child ObjectSomeValuesFrom(ex:hasParent ex:Person))\n"
    "ClassAssertion(ex:Person ex:Alice)\n"
    'AnnotationAssertion(rdfs:label ex:Person "人"@zh)\n'
    ")\n"
)
_EXPECTED = [
    "OWL 本体",
    "本体 http://example.com/family",
    "导入 http://example.com/base.ofn",
    "标注 label 家谱本体",
    "类 Person",
    "对象属性 hasParent",
    "个体 Alice",
    "Student 是 Person 的子类",
    "Child 是 存在 hasParent 指向 Person 的子类",
    "Alice 是 Person",
    "Person label 人",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_declarations_subclass_and_assertions(tmp_path):
    path = _write_doc(tmp_path / "family.ofn")
    assert _lines(path) == _EXPECTED


def test_expressions_and_property_axioms(tmp_path):
    document = (
        "Prefix(ex:=<http://example.com/>)\n"
        "Ontology(<http://example.com/o>\n"
        "EquivalentClasses(ex:Parent "
        "ObjectIntersectionOf(ex:Person "
        "ObjectMinCardinality(1 ex:hasChild ex:Person)))\n"
        "DisjointClasses(ex:Cat ex:Dog ex:Fish)\n"
        "ObjectPropertyDomain(ex:hasParent ex:Person)\n"
        "ObjectPropertyRange(ex:hasParent ex:Person)\n"
        "TransitiveObjectProperty(ex:hasAncestor)\n"
        "SubObjectPropertyOf("
        "ObjectPropertyChain(ex:hasParent ex:hasBrother) ex:hasUncle)\n"
        "InverseObjectProperties(ex:hasParent ex:hasChild)\n"
        "ObjectPropertyAssertion(ex:hasParent ex:Alice ex:Bob)\n"
        "DataPropertyAssertion(ex:age ex:Alice 30)\n"
        ")\n"
    )
    path = _write_doc(tmp_path / "axioms.ofn", document)
    assert _lines(path) == [
        "OWL 本体",
        "本体 http://example.com/o",
        "Parent 与 （Person 且 至少 1 个 hasChild（Person）） 等价",
        "互不相交：Cat、Dog、Fish",
        "hasParent 的定义域是 Person",
        "hasParent 的值域是 Person",
        "hasAncestor 是传递对象属性",
        "hasParent ∘ hasBrother 是 hasUncle 的子属性",
        "hasParent 与 hasChild 互逆",
        "Alice hasParent Bob",
        "Alice age 30",
    ]


def test_keys_same_different_and_annotation_note(tmp_path):
    document = (
        "Prefix(ex:=<http://example.com/>)\n"
        "Prefix(rdfs:=<http://www.w3.org/2000/01/rdf-schema#>)\n"
        "Ontology(\n"
        "HasKey(ex:Person () (ex:hasID))\n"
        "SameIndividual(ex:Alice ex:Alicia)\n"
        "DifferentIndividuals(ex:Alice ex:Bob)\n"
        'SubClassOf(Annotation(rdfs:comment "学生也是人") '
        "ex:Student ex:Person)\n"
        "NegativeObjectPropertyAssertion(ex:hasParent ex:Alice ex:Carol)\n"
        ")\n"
    )
    path = _write_doc(tmp_path / "keys.ofn", document)
    assert _lines(path) == [
        "OWL 本体",
        "Person 的键：hasID",
        "同一：Alice、Alicia",
        "互不相同：Alice、Bob",
        "Student 是 Person 的子类（标注 comment 学生也是人）",
        "Alice 没有 hasParent Carol",
    ]


def test_gbk_encoded_ofn(tmp_path):
    document = (
        "Prefix(ex:=<http://example.com/>)\n"
        "Prefix(rdfs:=<http://www.w3.org/2000/01/rdf-schema#>)\n"
        "Ontology(\n"
        "Declaration(Class(ex:Cat))\n"
        'AnnotationAssertion(rdfs:label ex:Cat "中文猫科动物"@zh)\n'
        ")\n"
    )
    path = tmp_path / "demo.ofn"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "OWL 本体",
        "类 Cat",
        "Cat label 中文猫科动物",
    ]


def test_bad_shape_and_no_axiom_rejected(tmp_path):
    head = "Prefix(ex:=<http://example.com/>)\nOntology(\n"
    cases = {
        "empty.ofn": "",
        "plain.ofn": "这不是本体",
        "no-ontology.ofn": "Prefix(ex:=<http://example.com/>)\n",
        "prefix-only.ofn": head + ")\n",
        "import-only.ofn": ("Ontology(Import(<http://example.com/base.ofn>))\n"),
        "unknown-axiom.ofn": head + "Frobnicate(ex:A)\n)\n",
        "unknown-expr.ofn": head + "SubClassOf(ex:A Frobnicate(ex:B))\n)\n",
        "missing-arg.ofn": head + "SubClassOf(ex:A)\n)\n",
        "empty-decl.ofn": head + "Declaration()\n)\n",
        "bad-cardinality.ofn": (
            head + "SubClassOf(ex:A ObjectMinCardinality(x ex:p))\n)\n"
        ),
        "trailing.ofn": head + "Declaration(Class(ex:A))\n) extra\n",
        "broken.ofn": head + "Declaration(Class(ex:A))\n",
        "two-ontologies.ofn": (
            "Ontology(Declaration(Class(ex:A)))\nOntology(Declaration(Class(ex:B)))\n"
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.ofn")
    (folder / "3.ofn").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_ofn_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.ofn")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.ofn")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_ofn_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "family.ofn")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "OWL 本体 .ofn" in usage_text("0.0.0")

    bad = tmp_path / "bad.ofn"
    bad.write_text("坏行\n", encoding="utf-8")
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


def test_text_dialog_ofn_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "family.ofn")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["family.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.OFN")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
