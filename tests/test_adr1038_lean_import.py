"""Lean 证明 .lean 导入（ADR-1038）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+ .tla、
Alloy .als、Promela .pml、NuSMV .smv、PRISM .prism、mCRL2
.mcrl2、CSP .csp，唯 Lean 4 定理证明器的源文件 .lean 全路
不认。格式是 import、def/theorem/lemma/example、inductive/
structure/class/instance、namespace/section/end、variable/
open/set_option 等顶层声明，-- 行注释与 /- -/ 块注释，
顶层声明顶格、续行缩进。改：严格对账声明形与命名空间配平，
无定义整份拒绝，声明抽成单个纯文本 .txt 进同一缓存与文本
预览队列，只渲染不调 Lean、不跟随 import；顶层拖放/粘贴/
命令行/转发、文本对话框、文件夹内成员都认；压缩包内成员
不递归。只认 .lean。测试数据手写同形结构（含命名空间/
归纳类型/GBK）。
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
    "-- 自然数加法\n"
    "import Mathlib.Data.Nat.Basic\n"
    "namespace Demo\n"
    "inductive Colour where\n"
    "  | red\n"
    "  | green\n"
    "def next : Colour → Colour\n"
    "  | .red => .green\n"
    "  | .green => .red\n"
    "theorem next_next (c : Colour) : next (next c) = c := by\n"
    "  cases c <;> rfl\n"
    "example : 1 + 1 = 2 := rfl\n"
    "end Demo\n"
)
_EXPECTED = [
    "Lean 证明",
    "导入 import Mathlib.Data.Nat.Basic",
    "命名空间 namespace Demo",
    "归纳类型 inductive Colour where | red | green",
    "定义 def next : Colour → Colour | .red => .green | .green => .red",
    "定理 theorem next_next (c : Colour) : next (next c) = c := by cases c <;> rfl",
    "示例 example : 1 + 1 = 2 := rfl",
    "结束 end Demo",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_proof(tmp_path):
    path = _write_doc(tmp_path / "demo.lean")
    assert _lines(path) == _EXPECTED


def test_structure_class_instance_and_options(tmp_path):
    document = (
        "/- 点与距离\n"
        "   /- 嵌套注释 -/ -/\n"
        "set_option pp.numericTypes true\n"
        "open Nat\n"
        "variable {α : Type}\n"
        "structure Point where\n"
        "  x : Nat\n"
        "  y : Nat\n"
        "deriving Repr\n"
        "class Sized (α : Type) where\n"
        "  size : α → Nat\n"
        "instance : Sized Point where\n"
        "  size p := p.x + p.y\n"
        "abbrev Origin : Point := ⟨0, 0⟩\n"
        "private lemma origin_size : Sized.size Origin = 0 := rfl\n"
        'infixl:65 " ⊕ " => HAdd.hAdd\n'
    )
    path = _write_doc(tmp_path / "point.lean", document)
    assert _lines(path) == [
        "Lean 证明",
        "选项 set_option pp.numericTypes true",
        "打开 open Nat",
        "变量 variable {α : Type}",
        "结构 structure Point where x : Nat y : Nat deriving Repr",
        "类型类 class Sized (α : Type) where size : α → Nat",
        "实例 instance : Sized Point where size p := p.x + p.y",
        "缩写 abbrev Origin : Point := ⟨0, 0⟩",
        "引理 private lemma origin_size : Sized.size Origin = 0 := rfl",
        '中缀记号 infixl:65 " ⊕ " => HAdd.hAdd',
    ]


def test_gbk_lean(tmp_path):
    document = "-- 计数\ndef one : Nat := 1\n"
    path = tmp_path / "demo.lean"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Lean 证明",
        "定义 def one : Nat := 1",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.lean": "",
        "plain.lean": "这不是证明\n",
        "import-only.lean": "import Mathlib\n",
        "namespace-only.lean": "namespace Demo\nend Demo\n",
        "indented.lean": "  def one : Nat := 1\n",
        "unknown-decl.lean": "frobnicate one\ndef one : Nat := 1\n",
        "def-no-body.lean": "def one : Nat\n",
        "def-empty-body.lean": "def one : Nat :=\n",
        "def-keyword-name.lean": "def theorem : Nat := 1\n",
        "def-dup.lean": "def one : Nat := 1\ndef one : Nat := 2\n",
        "theorem-no-type.lean": "theorem one\n",
        "axiom-no-type.lean": "axiom choice\n",
        "import-bad.lean": "import\ndef one : Nat := 1\n",
        "namespace-unclosed.lean": "namespace Demo\ndef one : Nat := 1\n",
        "end-mismatch.lean": ("namespace Demo\ndef one : Nat := 1\nend Other\n"),
        "end-stray.lean": "def one : Nat := 1\nend\n",
        "unbalanced.lean": "def one : Nat := (1\n",
        "stray-close.lean": "def one : Nat := 1)\n",
        "unterminated-comment.lean": "/- 没完\ndef one : Nat := 1\n",
        "unterminated-string.lean": 'def s : String := "没完\n',
        "continuation-flush.lean": "def one : Nat :=\n1\n",
        "open-keyword.lean": "open theorem\ndef one : Nat := 1\n",
        "set-option-no-value.lean": ("set_option pp.all\ndef one : Nat := 1\n"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.lean")
    (folder / "3.lean").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_lean_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.lean")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.lean")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_lean_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.lean")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Lean 证明 .lean" in usage_text("0.0.0")

    bad = tmp_path / "bad.lean"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Lean 证明里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Lean 证明" in decision.stderr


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


def test_text_dialog_lean_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.lean")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.LEAN")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
