"""OBO 本体 .obo 导入（ADR-1020）。

盘点：本体族已认 OWL RDF/XML
（ADR-985）、Turtle/TriG/
N-Quads、Notation3、RIF、
OWL 函数语法，唯 OBO 格式
本体 .obo 全路不认——基因
本体等文件只能在文本编辑
器里逐段看 tag。格式是
format-version 头 +
[Term]/[Typedef]/
[Instance] 段，段内
id/name/def/synonym/
is_a/relationship 等行。
改：有界行解析把术语与关
系抽成单个纯文本 .txt 进
同一缓存与文本预览队列；
顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内
成员都认；语法损坏/没有
术语段不认，压缩包内成员
不递归。测试数据手写同形
结构（含关系段/GBK 编码）。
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
    "format-version: 1.2\n"
    "ontology: go\n"
    "remark: 基因本体示例\n"
    'subsetdef: goslim_generic "通用子集"\n'
    "\n"
    "[Term]\n"
    "id: GO:0008150\n"
    "name: biological_process\n"
    "namespace: biological_process\n"
    'def: "任何由生物体执行的进程。" [GOC:go_curators]\n'
    'synonym: "biological process" EXACT []\n'
    "is_a: GO:0000000 ! 全部\n"
    "\n"
    "[Term]\n"
    "id: GO:0009987\n"
    "name: cellular process\n"
    "is_a: GO:0008150 ! biological_process\n"
    "relationship: part_of GO:0008150 ! biological_process\n"
    "comment: 细胞层面的进程\n"
)
_EXPECTED = [
    "OBO 本体",
    "本体 go",
    "备注 基因本体示例",
    "子集 goslim_generic：通用子集",
    "术语 biological_process（GO:0008150）",
    "定义：任何由生物体执行的进程。",
    "同义词（精确）：biological process",
    "是 全部（GO:0000000） 的子类",
    "术语 cellular process（GO:0009987）",
    "是 biological_process（GO:0008150） 的子类",
    "part_of biological_process（GO:0008150）",
    "注释：细胞层面的进程",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_terms_definitions_and_relationships(tmp_path):
    path = _write_doc(tmp_path / "go.obo")
    assert _lines(path) == _EXPECTED


def test_typedef_and_instance(tmp_path):
    document = (
        "format-version: 1.4\n"
        "ontology: demo\n"
        "\n"
        "[Typedef]\n"
        "id: part_of\n"
        "name: part of\n"
        'def: "整体与部分的关系。" []\n'
        "is_transitive: true\n"
        "domain: GO:0008150 ! biological_process\n"
        "range: GO:0008150 ! biological_process\n"
        "inverse_of: has_part\n"
        "\n"
        "[Instance]\n"
        "id: demo:cell1\n"
        "name: 细胞一号\n"
        "instance_of: CL:0000000 ! cell\n"
    )
    path = _write_doc(tmp_path / "rel.obo", document)
    assert _lines(path) == [
        "OBO 本体",
        "本体 demo",
        "关系 part of（part_of）",
        "定义：整体与部分的关系。",
        "传递关系",
        "定义域 biological_process（GO:0008150）",
        "值域 biological_process（GO:0008150）",
        "逆关系 has_part",
        "实例 细胞一号（demo:cell1）",
        "是 cell（CL:0000000） 的实例",
    ]


def test_intersection_synonym_scope_and_obsolete(tmp_path):
    document = (
        "format-version: 1.2\n"
        "\n"
        "[Term]\n"
        "id: GO:0000001\n"
        "name: mitochondrion inheritance\n"
        'synonym: "线粒体遗传" RELATED []\n'
        "intersection_of: GO:0048308 ! organelle inheritance\n"
        "intersection_of: part_of GO:0000002 ! 线粒体\n"
        "disjoint_from: GO:0000003 ! 核遗传\n"
        "xref: EC:1.2.3\n"
        "\n"
        "[Term]\n"
        "id: GO:0000009\n"
        "name: old term\n"
        "is_obsolete: true\n"
        "replaced_by: GO:0000001 ! mitochondrion inheritance\n"
    )
    path = _write_doc(tmp_path / "mix.obo", document)
    assert _lines(path) == [
        "OBO 本体",
        "术语 mitochondrion inheritance（GO:0000001）",
        "同义词（相关）：线粒体遗传",
        "交集：organelle inheritance（GO:0048308）",
        "交集：part_of 线粒体（GO:0000002）",
        "与 核遗传（GO:0000003） 互不相交",
        "交叉引用：EC:1.2.3",
        "术语 old term（GO:0000009）",
        "已废弃",
        "替代为 mitochondrion inheritance（GO:0000001）",
    ]


def test_gbk_encoded_obo(tmp_path):
    document = (
        "format-version: 1.2\n"
        "ontology: demo\n"
        "\n"
        "[Term]\n"
        "id: DEMO:0001\n"
        "name: 中文术语\n"
        'def: "中文定义文字。" []\n'
    )
    path = tmp_path / "demo.obo"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "OBO 本体",
        "本体 demo",
        "术语 中文术语（DEMO:0001）",
        "定义：中文定义文字。",
    ]


def test_bad_shape_and_no_term_rejected(tmp_path):
    head = "format-version: 1.2\n\n"
    cases = {
        "empty.obo": "",
        "plain.obo": "这不是本体",
        "no-version.obo": "[Term]\nid: GO:1\nname: x\n",
        "bad-version.obo": "format-version: 2.0\n\n[Term]\nid: GO:1\nname: x\n",
        "header-only.obo": head + "ontology: go\n",
        "unknown-stanza.obo": head + "[Frobnicate]\nid: GO:1\nname: x\n",
        "unknown-tag.obo": head + "[Term]\nid: GO:1\nname: x\nfrobnicate: y\n",
        "unknown-header.obo": "format-version: 1.2\nfrobnicate: y\n\n[Term]\nid: GO:1\nname: x\n",
        "no-id.obo": head + "[Term]\nname: x\n",
        "no-name-def.obo": head + "[Term]\nid: GO:1\nnamespace: demo\n",
        "dup-id.obo": head + "[Term]\nid: GO:1\nname: x\n\n[Term]\nid: GO:1\nname: y\n",
        "unquoted-def.obo": head + "[Term]\nid: GO:1\nname: x\ndef: 没有引号 []\n",
        "broken-quote.obo": head + '[Term]\nid: GO:1\nname: x\ndef: "没闭合 []\n',
        "bad-bool.obo": head + "[Term]\nid: GO:1\nname: x\nis_obsolete: maybe\n",
        "bad-relationship.obo": head
        + "[Term]\nid: GO:1\nname: x\nrelationship: part_of\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.obo")
    (folder / "3.obo").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_obo_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.obo")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.obo")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_obo_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "go.obo")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "OBO 本体 .obo" in usage_text("0.0.0")

    bad = tmp_path / "bad.obo"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "OBO 本体里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个OBO 本体" in decision.stderr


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


def test_text_dialog_obo_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "go.obo")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["go.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.OBO")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
