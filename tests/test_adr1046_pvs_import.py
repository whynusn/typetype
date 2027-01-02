"""PVS 理论 .pvs 导入（ADR-1046）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+ .tla、
Alloy .als、Promela .pml、NuSMV .smv、PRISM .prism、mCRL2
.mcrl2、CSP .csp、Lean .lean、Coq .v、Isabelle .thy、Agda
.agda、Idris .idr、Dafny .dfy、F* .fst、ATS .dats，唯 PVS
定理证明器的理论文件 .pvs 全路不认。格式是 name: THEORY
BEGIN ... END name 包住 IMPORTING、TYPE/DATATYPE/
CODATATYPE、VAR、ASSUMING/ASSUMPTION、AXIOM/LEMMA/
THEOREM 等公式、带类型与 = 的定义（RECURSIVE/MACRO 同
口径）、只有类型的声明、JUDGEMENT、CONVERSION/
AUTO_REWRITE 与 EXPORTING，% 行注释，字符串字面量原样
保留，关键字大小写不敏感。改：严格对账声明形，无定义整
份拒绝，声明抽成单个纯文本 .txt 进同一缓存与文本预览队
列，只渲染不调 PVS、不跟随 IMPORTING；顶层拖放/粘贴/命
令行/转发、文本对话框、文件夹内成员都认；压缩包内成员
不递归。测试数据手写同形结构（含数据类型/假设/GBK）。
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
    "% 颜色理论\n"
    "colours: THEORY\n"
    "BEGIN\n"
    "  IMPORTING orders;\n"
    "\n"
    "  colour: TYPE = {red, green};\n"
    "\n"
    "  next(c: colour): colour =\n"
    "    CASES c OF red: green, green: red ENDCASES;\n"
    "\n"
    "  next_next: LEMMA FORALL (c: colour): next(next(c)) = c;\n"
    "END colours\n"
)
_EXPECTED = [
    "PVS 理论",
    "理论 colours: THEORY BEGIN",
    "导入 IMPORTING orders",
    "类型 colour: TYPE = {red, green}",
    "定义 next(c: colour): colour = CASES c OF red: green, green: red ENDCASES",
    "引理 next_next: LEMMA FORALL (c: colour): next(next(c)) = c",
    "结束 END colours",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_theory(tmp_path):
    path = _write_doc(tmp_path / "Demo.pvs")
    assert _lines(path) == _EXPECTED


def test_datatype_assuming_recursive_and_exporting(tmp_path):
    document = (
        "stacks[T: TYPE]: THEORY\n"
        "BEGIN\n"
        "  IMPORTING lists[T];\n"
        "\n"
        "  stack: DATATYPE\n"
        "  BEGIN\n"
        "    empty: empty?\n"
        "    push(top: T, rest: stack): push?\n"
        "  END stack;\n"
        "\n"
        "  x, y: VAR nat;\n"
        "\n"
        "  ASSUMING\n"
        "    pos: ASSUMPTION x > 0;\n"
        "  ENDASSUMING\n"
        "\n"
        "  depth(s: stack): RECURSIVE nat =\n"
        "    CASES s OF empty: 0, push(t, r): depth(r) + 1 ENDCASES\n"
        "    MEASURE s;\n"
        "\n"
        "  empty_depth: AXIOM depth(empty) = 0;\n"
        "\n"
        "  CONVERSION depth;\n"
        "\n"
        "  EXPORTING ALL\n"
        "END stacks\n"
    )
    path = _write_doc(tmp_path / "Stacks.pvs", document)
    assert _lines(path) == [
        "PVS 理论",
        "理论 stacks[T: TYPE]: THEORY BEGIN",
        "导入 IMPORTING lists[T]",
        "数据类型 stack: DATATYPE BEGIN empty: empty? "
        "push(top: T, rest: stack): push? END stack",
        "变量 x, y: VAR nat",
        "假设 ASSUMING pos: ASSUMPTION x > 0",
        "假设 ENDASSUMING",
        "定义 depth(s: stack): RECURSIVE nat = CASES s OF "
        "empty: 0, push(t, r): depth(r) + 1 ENDCASES MEASURE s",
        "公理 empty_depth: AXIOM depth(empty) = 0",
        "转换 CONVERSION depth",
        "导出 EXPORTING ALL END stacks",
    ]


def test_gbk_pvs(tmp_path):
    document = "% 计数\ncounts: THEORY BEGIN one: nat = 1; END counts\n"
    path = tmp_path / "Demo.pvs"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "PVS 理论",
        "理论 counts: THEORY BEGIN",
        "定义 one: nat = 1",
        "结束 END counts",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.pvs": "",
        "plain.pvs": "这不是理论\n",
        "import-only.pvs": "t: THEORY BEGIN IMPORTING orders; END t\n",
        "no-end.pvs": "t: THEORY BEGIN one: nat = 1;\n",
        "end-mismatch.pvs": "t: THEORY BEGIN one: nat = 1; END u\n",
        "empty-theory.pvs": "t: THEORY BEGIN END t\n",
        "type-no-rhs.pvs": "t: THEORY BEGIN colour: TYPE =; END t\n",
        "lemma-no-formula.pvs": "t: THEORY BEGIN p: LEMMA; END t\n",
        "def-no-body.pvs": "t: THEORY BEGIN one: nat =; END t\n",
        "var-no-type.pvs": "t: THEORY BEGIN x: VAR; END t\n",
        "datatype-mismatch.pvs": (
            "t: THEORY BEGIN stack: DATATYPE BEGIN empty: empty? END queue; END t\n"
        ),
        "assumption-outside.pvs": ("t: THEORY BEGIN pos: ASSUMPTION TRUE; END t\n"),
        "assuming-no-end.pvs": (
            "t: THEORY BEGIN ASSUMING pos: ASSUMPTION TRUE; one: nat = 1; END t\n"
        ),
        "dup.pvs": "t: THEORY BEGIN one: nat = 1; one: nat = 2; END t\n",
        "dup-theory.pvs": (
            "t: THEORY BEGIN one: nat = 1; END t\nt: THEORY BEGIN two: nat = 2; END t\n"
        ),
        "unknown-decl.pvs": "t: THEORY BEGIN frobnicate one; END t\n",
        "keyword-name.pvs": "t: THEORY BEGIN lemma: nat = 1; END t\n",
        "unbalanced.pvs": "t: THEORY BEGIN one: nat = (1 + 2; END t\n",
        "unterminated-string.pvs": 't: THEORY BEGIN s: string = "没完; END t\n',
        "trailing.pvs": "t: THEORY BEGIN one: nat = 1; END t extra\n",
        "conversion-empty.pvs": ("t: THEORY BEGIN one: nat = 1; CONVERSION; END t\n"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.pvs")
    (folder / "3.pvs").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_pvs_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.pvs")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.pvs")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_pvs_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.pvs")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "PVS 理论 .pvs" in usage_text("0.0.0")

    bad = tmp_path / "bad.pvs"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "PVS 理论里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个PVS 理论" in decision.stderr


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


def test_text_dialog_pvs_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.pvs")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.PVS")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
