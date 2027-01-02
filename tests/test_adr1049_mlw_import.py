"""Why3 程序 .mlw 导入（ADR-1049）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr，
唯 Why3 演绎验证平台的程序文件 .mlw 全路不认。格式
是 theory/module 顶层块以 end 收尾，块内 use/clone/
import/export/type/inductive/constant/function/
predicate/axiom/lemma/goal/val/let/exception 等声
明，(* *) 嵌套注释，字符串字面量原样保留。改：严格
对账块与声明形，无定义整份拒绝，声明抽成单个纯文本
.txt 进同一缓存与文本预览队列，只渲染不调 Why3、不
验证；顶层拖放/粘贴/命令行/转发、文本对话框、文件
夹内成员都认；压缩包内成员不递归。测试数据手写同形
结构（含克隆/归纳类型/GBK）。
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
    "(* 计数器规格 *)\n"
    "theory CounterSpec\n"
    "  use int.Int\n"
    "  type counter = { v: int }\n"
    "  function next (x: int) : int = x + 1\n"
    "  predicate positive (x: int) = x > 0\n"
    "  lemma next_positive: forall x: int. "
    "positive x -> positive (next x)\n"
    "end\n"
    "\n"
    "module Counter\n"
    "  use int.Int\n"
    "  use CounterSpec\n"
    "  val create () : counter ensures { result.v = 0 }\n"
    "  let inc (c: counter) : counter\n"
    "    requires { c.v >= 0 }\n"
    "    ensures { result.v = c.v + 1 }\n"
    "  = { v = c.v + 1 }\n"
    "  goal inc_goal: forall c: counter. "
    "c.v >= 0 -> (inc c).v = c.v + 1\n"
    "end\n"
)
_EXPECTED = [
    "Why3 程序",
    "理论 theory CounterSpec",
    "使用 use int.Int",
    "类型 type counter = { v: int }",
    "函数 function next (x: int) : int = x + 1",
    "谓词 predicate positive (x: int) = x > 0",
    "引理 lemma next_positive: forall x: int. positive x -> positive (next x)",
    "模块 module Counter",
    "使用 use int.Int",
    "使用 use CounterSpec",
    "声明 val create () : counter ensures { result.v = 0 }",
    "定义 let inc (c: counter) : counter requires { c.v >= 0 } "
    "ensures { result.v = c.v + 1 } = { v = c.v + 1 }",
    "目标 goal inc_goal: forall c: counter. c.v >= 0 -> (inc c).v = c.v + 1",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_program(tmp_path):
    path = _write_doc(tmp_path / "Demo.mlw")
    assert _lines(path) == _EXPECTED


def test_clone_inductive_and_nested_comment(tmp_path):
    document = (
        "(* 外层 (* 内层 *) 仍是注释 *)\n"
        "theory Lists\n"
        "  clone list.List as L with type t = int\n"
        "  inductive color = | Red | Green | Blue\n"
        "  constant zero : int = 0\n"
        "  axiom zero_le: zero <= 0\n"
        '  meta "model" "a (* 不是注释 *)"\n'
        "end\n"
        "module Demo\n"
        "  exception Empty\n"
        "  let rec fact (n: int) : int\n"
        "    variant { n }\n"
        "    requires { n >= 0 }\n"
        "  = if n = 0 then 1 else n * fact (n - 1)\n"
        "  val ghost witness : int\n"
        "end\n"
    )
    path = _write_doc(tmp_path / "Lists.mlw", document)
    assert _lines(path) == [
        "Why3 程序",
        "理论 theory Lists",
        "克隆 clone list.List as L with type t = int",
        "归纳类型 inductive color = | Red | Green | Blue",
        "常量 constant zero : int = 0",
        "公理 axiom zero_le: zero <= 0",
        '元信息 meta "model" "a (* 不是注释 *)"',
        "模块 module Demo",
        "异常 exception Empty",
        "定义 let rec fact (n: int) : int variant { n } "
        "requires { n >= 0 } = if n = 0 then 1 else n * fact (n - 1)",
        "声明 val ghost witness : int",
    ]


def test_indented_block_folds_to_one_line(tmp_path):
    document = (
        "theory Deep\n    use int.Int\n    function f (x: int) : int = x + 1\nend\n"
    )
    path = _write_doc(tmp_path / "Deep.mlw", document)
    assert _lines(path) == [
        "Why3 程序",
        "理论 theory Deep use int.Int function f (x: int) : int = x + 1 end",
    ]


def test_gbk_mlw(tmp_path):
    document = "(* 计数 *)\nmodule Demo\n  let one : int = 1\nend\n"
    path = tmp_path / "Demo.mlw"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Why3 程序",
        "模块 module Demo",
        "定义 let one : int = 1",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.mlw": "",
        "plain.mlw": "这不是程序\n",
        "use-only.mlw": "theory T\n  use int.Int\nend\n",
        "no-end.mlw": "module M\n  let x : int = 1\n",
        "extra-end.mlw": "module M\n  let x : int = 1\nend\nend\n",
        "trailing.mlw": "module M\n  let x : int = 1\nend\nextra\n",
        "unknown-top.mlw": "frobnicate x\nmodule M\n  let x : int = 1\nend\n",
        "function-bare.mlw": "theory T\n  function f\nend\n",
        "lemma-no-colon.mlw": "theory T\n  lemma p x > 0\nend\n",
        "lemma-empty.mlw": "theory T\n  lemma p:\nend\n",
        "val-no-colon.mlw": "module M\n  val x\nend\n",
        "let-no-eq.mlw": "module M\n  let x : int\nend\n",
        "constant-no-colon.mlw": "theory T\n  constant c = 0\nend\n",
        "inductive-no-eq.mlw": "theory T\n  inductive color\nend\n",
        "clone-no-target.mlw": "theory T\n  clone\n  type t\nend\n",
        "exception-lower.mlw": "module M\n  exception empty\nend\n",
        "keyword-name.mlw": "theory T\n  function lemma (x: int) : int\nend\n",
        "dup-function.mlw": (
            "theory T\n  function f (x: int) : int\n  function f (x: int) : int\nend\n"
        ),
        "dup-block.mlw": (
            "theory T\n  type t\nend\nmodule T\n  let x : int = 1\nend\n"
        ),
        "unbalanced.mlw": "module M\n  let x : int = (1\nend\n",
        "unterminated-comment.mlw": ("(* 没完\nmodule M\n  let x : int = 1\nend\n"),
        "unterminated-string.mlw": ('theory T\n  meta "没完\n  type t\nend\n'),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.mlw")
    (folder / "3.mlw").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_mlw_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.mlw")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.mlw")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_mlw_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.mlw")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Why3 程序 .mlw" in usage_text("0.0.0")

    bad = tmp_path / "bad.mlw"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Why3 程序里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Why3 程序" in decision.stderr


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


def test_text_dialog_mlw_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.mlw")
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
    path = _write_doc(tmp_path / "UPPER.MLW")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
