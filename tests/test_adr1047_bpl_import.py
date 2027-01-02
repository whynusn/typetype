"""Boogie 程序 .bpl 导入（ADR-1047）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs，唯 Boogie 中间验证语言的
程序文件 .bpl 全路不认。格式是 type/const/var/
function/axiom/procedure/implementation 顶层声明，
procedure 后跟 requires/ensures/modifies 规格，
{:...} 属性，// 与 /* */ 注释，字符串字面量原样保
留。改：严格对账声明形，无定义整份拒绝，声明抽成单
个纯文本 .txt 进同一缓存与文本预览队列，只渲染不调
Boogie、不验证；顶层拖放/粘贴/命令行/转发、文本对
话框、文件夹内成员都认；压缩包内成员不递归。测试数
据手写同形结构（含规格/实现/GBK）。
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
    "type Ref;\n"
    "\n"
    "const unique nil: Ref;\n"
    "\n"
    "var counter: int;\n"
    "\n"
    "function {:inline} next(x: int): int { x + 1 }\n"
    "\n"
    "axiom (forall x: int :: next(x) > x);\n"
    "\n"
    "procedure Inc(x: int) returns (y: int)\n"
    "  requires x >= 0;\n"
    "  ensures y == x + 1;\n"
    "{\n"
    "  y := next(x);\n"
    "}\n"
)
_EXPECTED = [
    "Boogie 程序",
    "类型 type Ref",
    "常量 const unique nil: Ref",
    "变量 var counter: int",
    "函数 function {:inline} next(x: int): int { x + 1 }",
    "公理 axiom (forall x: int :: next(x) > x)",
    "过程 procedure Inc(x: int) returns (y: int) requires x >= 0; "
    "ensures y == x + 1; { y := next(x); }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_program(tmp_path):
    path = _write_doc(tmp_path / "Demo.bpl")
    assert _lines(path) == _EXPECTED


def test_specs_implementation_and_attrs(tmp_path):
    document = (
        "/* 堆模型 */\n"
        "type Heap = [Ref]int;\n"
        "type Ref;\n"
        "const {:extern} $Heap: Heap;\n"
        "var a, b: int, flag: bool;\n"
        "function f<T>(x: T): T;\n"
        "procedure {:inline} Bump(n: int);\n"
        "  modifies a;\n"
        "  free requires n > 0;\n"
        '  ensures {:msg "变大了"} a > old(a);\n'
        "implementation Bump(n: int)\n"
        "{\n"
        "  a := a + n;\n"
        "  if (a > 10) { assert a > 0; }\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "Heap.bpl", document)
    assert _lines(path) == [
        "Boogie 程序",
        "类型 type Heap = [Ref]int",
        "类型 type Ref",
        "常量 const {:extern} $Heap: Heap",
        "变量 var a, b: int, flag: bool",
        "函数 function f<T>(x: T): T",
        "过程 procedure {:inline} Bump(n: int); modifies a; "
        'free requires n > 0; ensures {:msg "变大了"} a > old(a)',
        "实现 implementation Bump(n: int) { a := a + n; "
        "if (a > 10) { assert a > 0; } }",
    ]


def test_gbk_bpl(tmp_path):
    document = "// 计数\nprocedure P() { assert true; }\n"
    path = tmp_path / "Demo.bpl"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Boogie 程序",
        "过程 procedure P() { assert true; }",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.bpl": "",
        "plain.bpl": "这不是程序\n",
        "decl-only.bpl": "type Ref;\nvar x: int;\n",
        "no-semi.bpl": "type Ref\nprocedure P() { assert true; }\n",
        "type-no-rhs.bpl": "type Map =;\naxiom true;\n",
        "var-no-type.bpl": "var x;\naxiom true;\n",
        "const-no-type.bpl": "const unique nil;\naxiom true;\n",
        "function-no-return.bpl": "function f(x: int);\n",
        "function-no-params.bpl": "function f: int;\n",
        "axiom-empty.bpl": "axiom;\n",
        "procedure-no-params.bpl": "procedure P;\n",
        "implementation-no-body.bpl": "implementation P();\n",
        "spec-outside.bpl": "requires x > 0;\naxiom true;\n",
        "spec-bad.bpl": "procedure P();\n  frobnicate x;\n",
        "spec-empty.bpl": "procedure P()\n  requires;\n{ assert true; }\n",
        "modifies-bad.bpl": "procedure P();\n  modifies 3;\n",
        "dup.bpl": "function f(x: int): int;\nfunction f(x: int): int;\n",
        "dup-procedure.bpl": "procedure P();\nprocedure P();\n",
        "dup-implementation.bpl": (
            "implementation P() { assert true; }\nimplementation P() { assert true; }\n"
        ),
        "unknown-decl.bpl": "frobnicate x;\naxiom true;\n",
        "keyword-name.bpl": "function axiom(x: int): int;\n",
        "unbalanced.bpl": "procedure P() { assert (true; }\n",
        "unterminated-string.bpl": 'axiom {:msg "没完} true;\n',
        "unterminated-comment.bpl": "/* 没完\naxiom true;\n",
        "trailing.bpl": "axiom true;\nextra\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.bpl")
    (folder / "3.bpl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_bpl_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.bpl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.bpl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_bpl_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.bpl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Boogie 程序 .bpl" in usage_text("0.0.0")

    bad = tmp_path / "bad.bpl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Boogie 程序里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Boogie 程序" in decision.stderr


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


def test_text_dialog_bpl_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.bpl")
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
    path = _write_doc(tmp_path / "UPPER.BPL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
