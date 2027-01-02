"""ShEx 形状 .shex 导入（ADR-1021）。

盘点：语义网族已认 OWL
RDF/XML、Turtle/TriG/
N-Quads、Notation3、RIF、
OWL 函数语法、OBO 本体，
唯 ShEx 形状表达式 .shex
全路不认——数据形状文件
只能在文本编辑器里逐条看
三元组约束。格式是
PREFIX/BASE/IMPORT 指令
+ start 起始形状 + 形状
声明（CLOSED/EXTRA 与
三元组约束、节点约束/
取值集合/面/基数、标注
与语义动作）。改：有界
分词递归下降把形状与三
元组约束抽成单个纯文本
.txt 进同一缓存与文本预
览队列；顶层拖放/粘贴/
命令行/转发、文本对话
框、文件夹内成员都认；
语法损坏/没有形状声明
不认，压缩包内成员不递
归。测试数据手写同形结
构（含抽象/一选一/GBK
编码）。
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
    "PREFIX ex: <http://example.org/>\n"
    "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n"
    "IMPORT <http://example.org/base.shex>\n"
    "start = @ex:Patient\n"
    "\n"
    "ex:Patient CLOSED {\n"
    "  a [ex:Patient] ;\n"
    "  ex:name xsd:string ;\n"
    "  ex:age xsd:integer MININCLUSIVE 0 MAXINCLUSIVE 150 ? ;\n"
    "  ex:diagnosis @ex:Diagnosis + ;\n"
    "  ^ex:patient @ex:Hospital *\n"
    "}\n"
    "ex:Diagnosis {\n"
    '  ex:code xsd:string PATTERN "^[A-Z][0-9]+$" ;\n'
    '  ex:severity [ex:mild ex:severe "未知"@zh] ;\n'
    "  ex:note xsd:string ?\n"
    '} // ex:comment "诊断形状"\n'
    "ex:Hospital { ex:name xsd:string }\n"
)
_EXPECTED = [
    "ShEx 形状",
    "导入 http://example.org/base.shex",
    "起始形状 形状 ex:Patient",
    "形状 ex:Patient",
    "封闭形状（不许其他谓词）",
    "类型 → 取值 ex:Patient",
    "ex:name → 数据类型 xsd:string",
    "ex:age → 数据类型 xsd:integer，不小于 0，不大于 150（可选）",
    "ex:diagnosis → 形状 ex:Diagnosis（至少一个）",
    "逆 ex:patient → 形状 ex:Hospital（任意多个）",
    "形状 ex:Diagnosis",
    "ex:code → 数据类型 xsd:string，模式「^[A-Z][0-9]+$」",
    "ex:severity → 取值 ex:mild、ex:severe、未知",
    "ex:note → 数据类型 xsd:string（可选）",
    "标注 ex:comment：诊断形状",
    "形状 ex:Hospital",
    "ex:name → 数据类型 xsd:string",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_shapes_triples_and_annotations(tmp_path):
    path = _write_doc(tmp_path / "patient.shex")
    assert _lines(path) == _EXPECTED


def test_abstract_extra_group_and_stems(tmp_path):
    document = (
        "PREFIX ex: <http://example.org/>\n"
        "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n"
        "ABSTRACT ex:Base EXTRA ex:tag {\n"
        "  ex:id xsd:string LENGTH 8 ;\n"
        '  ex:kind [ex:~ -ex:secret "公开"~] ;\n'
        "  ex:ref @ex:Base OR NOT @ex:Base ;\n"
        "  ( ex:a . | ex:b IRI ) + ;\n"
        "  $ex:pair ( ex:left . ; ex:right . ) ;\n"
        "  &ex:pair ;\n"
        "  ex:inner { ex:deep xsd:boolean } ? ;\n"
        "  ex:score xsd:decimal TOTALDIGITS 5 FRACTIONDIGITS 2 {1,3}\n"
        "} %<http://example.org/act>{ doThing(); %}\n"
        "_:anon LITERAL\n"
        "<http://example.org/Plain> NONLITERAL\n"
    )
    path = _write_doc(tmp_path / "base.shex", document)
    assert _lines(path) == [
        "ShEx 形状",
        "形状 ex:Base（抽象）",
        "另许谓词：ex:tag",
        "ex:id → 数据类型 xsd:string，长度 8",
        "ex:kind → 取值 ex: 开头（除 ex:secret）、公开 开头",
        "ex:ref → 形状 ex:Base 或 非 形状 ex:Base",
        "一组（至少一个）：",
        "ex:a → 任意节点",
        "或 ex:b → IRI 节点",
        "三元组组 ex:pair：",
        "ex:left → 任意节点",
        "ex:right → 任意节点",
        "包含 ex:pair 的三元组约束",
        "ex:inner → 内嵌形状（可选）",
        "· ex:deep → 数据类型 xsd:boolean",
        "ex:score → 数据类型 xsd:decimal，总位数 5，小数位数 2（1 到 3 个）",
        "形状 _:anon",
        "字面量",
        "形状 http://example.org/Plain",
        "非字面量节点",
    ]


def test_gbk_encoded_shex(tmp_path):
    document = (
        "PREFIX ex: <http://example.org/>\n"
        "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n"
        "ex:Person { ex:name xsd:string } "
        '// ex:comment "中文标注"\n'
    )
    path = tmp_path / "demo.shex"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "ShEx 形状",
        "形状 ex:Person",
        "ex:name → 数据类型 xsd:string",
        "标注 ex:comment：中文标注",
    ]


def test_bad_shape_and_no_shape_rejected(tmp_path):
    head = "PREFIX ex: <http://example.org/>\n"
    cases = {
        "empty.shex": "",
        "plain.shex": "这不是形状",
        "prefix-only.shex": head,
        "start-only.shex": head + "start = @ex:A\n",
        "dup-label.shex": head + "ex:A { ex:p . }\nex:A { ex:q . }\n",
        "undeclared.shex": "ex:A { ex:p . }\n",
        "undeclared-pred.shex": head + "ex:A { zz:p . }\n",
        "unknown.shex": head + "ex:A { ex:p FROBNICATE }\n",
        "unbalanced.shex": head + "ex:A { ex:p . \n",
        "broken-string.shex": head + 'ex:A { ex:p [ "没闭合 ] }\n',
        "broken-iri.shex": head + "ex:A { ex:p <http://example.org }\n",
        "bad-card.shex": head + "ex:A { ex:p . {3,2} }\n",
        "bad-facet.shex": head + "ex:A { ex:p LENGTH -1 }\n",
        "no-value.shex": head + "ex:A { ex:p }\n",
        "late-prefix.shex": head + "ex:A { ex:p . }\nPREFIX zz: <http://z/>\n",
        "dup-start.shex": head + "start = @ex:A\nstart = @ex:A\nex:A { ex:p . }\n",
        "broken-action.shex": head + "ex:A { ex:p . } %<http://e/a>{ code \n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.shex")
    (folder / "3.shex").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_shex_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.shex")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.shex")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_shex_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "patient.shex")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "ShEx 形状 .shex" in usage_text("0.0.0")

    bad = tmp_path / "bad.shex"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "ShEx 形状里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个ShEx 形状" in decision.stderr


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


def test_text_dialog_shex_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "patient.shex")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["patient.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.SHEX")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
