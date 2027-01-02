"""Manchester 本体 .omn 导入（ADR-1022）。

盘点：语义网族已认 OWL
RDF/XML、Turtle/TriG/
N-Quads、Notation3、RIF、
OWL 函数语法、OBO 本体、
ShEx 形状，唯 OWL
Manchester 语法 .omn 全
路不认——Protege 导出的
本体只能在文本编辑器里
逐帧看类与属性关系。格
式是 Prefix/Ontology/
Import 指令 + 类/个体/
属性/数据类型帧 + 类表
达式与数据范围。改：有
界分词递归下降把帧与关
系抽成单个纯文本 .txt
进同一缓存与文本预览队
列；顶层拖放/粘贴/命令
行/转发、文本对话框、
文件夹内成员都认；语法
损坏/没有帧不认，压缩
包内成员不递归。测试数
据手写同形结构（含特性/
属性链/面/GBK 编码）。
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
    "Prefix: ex: <http://example.org/>\n"
    "Prefix: rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
    "Ontology: <http://example.org/clinic>\n"
    "Import: <http://example.org/base>\n"
    'Annotations: rdfs:label "诊所本体"@zh\n'
    "\n"
    "Class: ex:Patient\n"
    '    Annotations: rdfs:label "患者"\n'
    "    SubClassOf: ex:Person,\n"
    "        ex:hasDiagnosis some ex:Diagnosis,\n"
    "        ex:age only integer[>= 0, <= 150]\n"
    "    DisjointWith: ex:Doctor\n"
    "\n"
    "ObjectProperty: ex:hasDiagnosis\n"
    "    Domain: ex:Patient\n"
    "    Range: ex:Diagnosis\n"
    "    InverseOf: ex:isDiagnosisOf\n"
    "\n"
    "DataProperty: ex:age\n"
    "    Domain: ex:Patient\n"
    "    Range: integer[>= 0]\n"
    "    Characteristics: Functional\n"
    "\n"
    "Individual: ex:John\n"
    "    Types: ex:Patient\n"
    "    Facts: ex:age 30, not ex:hasDiagnosis ex:Flu\n"
    "    DifferentFrom: ex:Mary\n"
)
_EXPECTED = [
    "Manchester 本体",
    "本体 http://example.org/clinic",
    "导入 http://example.org/base",
    "标注 rdfs:label：诊所本体",
    "类 ex:Patient",
    "标注 rdfs:label：患者",
    "上位类 ex:Person",
    "上位类 ex:hasDiagnosis 存在 ex:Diagnosis",
    "上位类 ex:age 仅限 integer（不小于 0，不大于 150）",
    "互不相交 ex:Doctor",
    "对象属性 ex:hasDiagnosis",
    "定义域 ex:Patient",
    "值域 ex:Diagnosis",
    "逆属性 ex:isDiagnosisOf",
    "数据属性 ex:age",
    "定义域 ex:Patient",
    "值域 integer（不小于 0）",
    "特性：函数性",
    "个体 ex:John",
    "类型 ex:Patient",
    "事实 ex:age → 30",
    "事实 非 ex:hasDiagnosis → ex:Flu",
    "不同个体 ex:Mary",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_frames_relations_and_annotations(tmp_path):
    path = _write_doc(tmp_path / "clinic.omn")
    assert _lines(path) == _EXPECTED


def test_characteristics_chain_ranges_and_oneof(tmp_path):
    document = (
        "Prefix: ex: <http://example.org/>\n"
        "Ontology: <http://example.org/geo>\n"
        "Class: ex:Place\n"
        "    EquivalentTo: ex:City or ex:Town\n"
        "    DisjointUnionOf: ex:City, ex:Town\n"
        "    HasKey: ex:hasCode\n"
        "Class: ex:Capital\n"
        "    SubClassOf: ex:locatedIn value ex:China,\n"
        "        ex:near min 2 ex:City,\n"
        "        inverse ex:contains some ex:Place,\n"
        "        not ex:Ocean,\n"
        "        {ex:Beijing, ex:Shanghai}\n"
        "ObjectProperty: ex:locatedIn\n"
        "    Characteristics: Transitive\n"
        "    SubPropertyChain: ex:locatedIn o ex:partOf\n"
        "Datatype: ex:Code\n"
        '    EquivalentTo: string[pattern "^[A-Z]+$", length 4]\n'
        "AnnotationProperty: ex:note\n"
        "    Domain: ex:Place\n"
        "    SubPropertyOf: rdfs:comment\n"
    )
    path = _write_doc(tmp_path / "geo.omn", document)
    assert _lines(path) == [
        "Manchester 本体",
        "本体 http://example.org/geo",
        "类 ex:Place",
        "等价于 ex:City 或 ex:Town",
        "互不相交并集 ex:City、ex:Town",
        "键属性 ex:hasCode",
        "类 ex:Capital",
        "上位类 ex:locatedIn 取值 ex:China",
        "上位类 ex:near 至少 2 个 ex:City",
        "上位类 逆 ex:contains 存在 ex:Place",
        "上位类 非 ex:Ocean",
        "上位类 取自 {ex:Beijing、ex:Shanghai}",
        "对象属性 ex:locatedIn",
        "特性：传递性",
        "属性链 ex:locatedIn → ex:partOf",
        "数据类型 ex:Code",
        "等价于 string（模式「^[A-Z]+$」，长度 4）",
        "标注属性 ex:note",
        "定义域 ex:Place",
        "上位属性 rdfs:comment",
    ]


def test_gbk_encoded_omn(tmp_path):
    document = (
        "Prefix: ex: <http://example.org/>\n"
        "Ontology: <http://example.org/demo>\n"
        "Class: ex:Person\n"
        '    Annotations: rdfs:label "中文标注"\n'
    )
    path = tmp_path / "demo.omn"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Manchester 本体",
        "本体 http://example.org/demo",
        "类 ex:Person",
        "标注 rdfs:label：中文标注",
    ]


def test_bad_frame_and_no_frame_rejected(tmp_path):
    head = "Prefix: ex: <http://example.org/>\nOntology: <http://example.org/o>\n"
    cases = {
        "empty.omn": "",
        "plain.omn": "这不是本体",
        "prefix-only.omn": "Prefix: ex: <http://example.org/>\n",
        "ontology-only.omn": head,
        "no-ontology.omn": "Prefix: ex: <http://example.org/>\nClass: ex:A\n",
        "undeclared.omn": "Ontology: <http://example.org/o>\nClass: zz:A\n",
        "unknown-frame.omn": head + "Widget: ex:A\n",
        "unknown-section.omn": head + "Class: ex:A\n    Frobnicate: ex:B\n",
        "wrong-section.omn": head + "Class: ex:A\n    Facts: ex:p ex:B\n",
        "unknown-characteristic.omn": head
        + "ObjectProperty: ex:p\n    Characteristics: Sparkly\n",
        "unbalanced.omn": head + "Class: ex:A\n    SubClassOf: (ex:B\n",
        "broken-string.omn": head
        + 'Class: ex:A\n    Annotations: rdfs:label "没闭合\n',
        "broken-iri.omn": head + "Class: <http://example.org/A\n",
        "bad-cardinality.omn": head + "Class: ex:A\n    SubClassOf: ex:p min x ex:B\n",
        "bad-facet.omn": head + "Datatype: ex:D\n    EquivalentTo: integer[wide 3]\n",
        "late-prefix.omn": head + "Class: ex:A\nPrefix: zz: <http://z/>\n",
        "dup-prefix.omn": "Prefix: ex: <http://example.org/>\n"
        "Prefix: ex: <http://example.org/>\n"
        "Ontology: <http://example.org/o>\nClass: ex:A\n",
        "bare-name.omn": head + "Class: Person\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.omn")
    (folder / "3.omn").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_omn_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.omn")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.omn")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_omn_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "clinic.omn")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Manchester 本体 .omn" in usage_text("0.0.0")

    bad = tmp_path / "bad.omn"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Manchester 本体里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Manchester 本体" in decision.stderr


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


def test_text_dialog_omn_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "clinic.omn")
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
    path = _write_doc(tmp_path / "UPPER.OMN")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
