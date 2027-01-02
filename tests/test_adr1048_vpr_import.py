"""Viper 程序 .vpr 导入（ADR-1048）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl，唯 Viper
验证语言的程序文件 .vpr 全路不认。格式是
field/function/method/predicate/domain/import
顶层声明，function/method 后跟 requires/ensures/
decreases 规格，domain 体内 function/axiom，// 与
/* */ 注释，字符串字面量原样保留。改：严格对账声明
形，无定义整份拒绝，声明抽成单个纯文本 .txt 进同一
缓存与文本预览队列，只渲染不调 Viper、不验证；顶层
拖放/粘贴/命令行/转发、文本对话框、文件夹内成员都
认；压缩包内成员不递归。测试数据手写同形结构（含规
格/域/GBK）。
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
    "// 计数器\n"
    "field val: Int\n"
    "\n"
    "predicate Counter(c: Ref) {\n"
    "  acc(c.val)\n"
    "}\n"
    "\n"
    "function next(x: Int): Int\n"
    "  requires x >= 0\n"
    "  ensures result == x + 1\n"
    "{\n"
    "  x + 1\n"
    "}\n"
    "\n"
    "method inc(c: Ref)\n"
    "  requires Counter(c)\n"
    "  ensures Counter(c)\n"
    "{\n"
    "  unfold Counter(c)\n"
    "  c.val := next(c.val)\n"
    "  fold Counter(c)\n"
    "}\n"
)
_EXPECTED = [
    "Viper 程序",
    "字段 field val: Int",
    "谓词 predicate Counter(c: Ref) { acc(c.val) }",
    "函数 function next(x: Int): Int requires x >= 0 ensures result == x + 1 { x + 1 }",
    "方法 method inc(c: Ref) requires Counter(c) "
    "ensures Counter(c) { unfold Counter(c) "
    "c.val := next(c.val) fold Counter(c) }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_program(tmp_path):
    path = _write_doc(tmp_path / "Demo.vpr")
    assert _lines(path) == _EXPECTED


def test_specs_domain_and_import(tmp_path):
    document = (
        'import "lib.vpr"\n'
        "/* 堆模型 */\n"
        "domain Heap {\n"
        "  function lookup(h: Heap, r: Ref): Int\n"
        "  axiom lookup_pos {\n"
        "    forall h: Heap, r: Ref :: lookup(h, r) >= 0\n"
        "  }\n"
        "}\n"
        "field next: Ref\n"
        "function size(s: Seq[Int]): Int\n"
        "  decreases s\n"
        "method bump(n: Int) returns (y: Int)\n"
        "  requires n > 0\n"
        "  ensures y == n + 1\n"
        "{\n"
        "  y := n + 1\n"
        "}\n"
        "predicate Empty()\n"
    )
    path = _write_doc(tmp_path / "Heap.vpr", document)
    assert _lines(path) == [
        "Viper 程序",
        '导入 import "lib.vpr"',
        "域 domain Heap { function lookup(h: Heap, r: Ref): Int "
        "axiom lookup_pos { forall h: Heap, r: Ref :: "
        "lookup(h, r) >= 0 } }",
        "字段 field next: Ref",
        "函数 function size(s: Seq[Int]): Int decreases s",
        "方法 method bump(n: Int) returns (y: Int) "
        "requires n > 0 ensures y == n + 1 { y := n + 1 }",
        "谓词 predicate Empty()",
    ]


def test_gbk_vpr(tmp_path):
    document = "// 计数\nmethod m() { assert true }\n"
    path = tmp_path / "Demo.vpr"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Viper 程序",
        "方法 method m() { assert true }",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.vpr": "",
        "plain.vpr": "这不是程序\n",
        "decl-only.vpr": "field val: Int\n",
        "import-only.vpr": 'import "lib.vpr"\n',
        "field-no-type.vpr": "field val\nmethod m() { assert true }\n",
        "function-no-return.vpr": "function f(x: Int)\n",
        "function-no-params.vpr": "function f: Int\n",
        "method-no-params.vpr": "method m\n",
        "predicate-spec.vpr": "predicate P() requires true { true }\n",
        "domain-no-body.vpr": "domain D\n",
        "domain-empty.vpr": "domain D { }\n",
        "domain-no-axiom.vpr": "domain D { field x: Int }\n",
        "import-bad.vpr": "import lib\nmethod m() { assert true }\n",
        "spec-outside.vpr": "requires true\nmethod m() { assert true }\n",
        "spec-bad.vpr": "method m()\n  frobnicate true\n{ assert true }\n",
        "spec-empty.vpr": "method m()\n  requires\n  ensures true\n{ assert true }\n",
        "function-spec-empty.vpr": "function f(): Int requires\n",
        "dup.vpr": "function f(): Int\nfunction f(): Int\n",
        "dup-method.vpr": "method m() { assert true }\nmethod m() { assert true }\n",
        "unknown-decl.vpr": "frobnicate x\nmethod m() { assert true }\n",
        "keyword-name.vpr": "function method(): Int\n",
        "unbalanced.vpr": "method m() { assert (true }\n",
        "unterminated-string.vpr": 'import "没完\nmethod m() { assert true }\n',
        "unterminated-comment.vpr": "/* 没完\nmethod m() { assert true }\n",
        "trailing.vpr": "method m() { assert true }\nextra\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.vpr")
    (folder / "3.vpr").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_vpr_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.vpr")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.vpr")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_vpr_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.vpr")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Viper 程序 .vpr" in usage_text("0.0.0")

    bad = tmp_path / "bad.vpr"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Viper 程序里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Viper 程序" in decision.stderr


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


def test_text_dialog_vpr_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.vpr")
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
    path = _write_doc(tmp_path / "UPPER.VPR")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
