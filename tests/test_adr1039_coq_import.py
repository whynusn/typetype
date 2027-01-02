"""Coq 证明 .v 导入（ADR-1039）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+ .tla、
Alloy .als、Promela .pml、NuSMV .smv、PRISM .prism、mCRL2
.mcrl2、CSP .csp、Lean .lean，唯 Coq 定理证明器的源文件
.v 全路不认。格式是 Require Import、Definition/Fixpoint/
Inductive/Record、Theorem/Lemma + Proof … Qed、Module/
Section … End 等以句点结尾的 vernacular 句子，(* *)
注释可嵌套。改：严格对账句子形与证明/模块配平，无定义
整份拒绝，句子抽成单个纯文本 .txt 进同一缓存与文本预览
队列，只渲染不调 Coq、不跟随 Require；顶层拖放/粘贴/
命令行/转发、文本对话框、文件夹内成员都认；压缩包内
成员不递归。只认 .v（同后缀 Verilog 形照样拒绝）。
测试数据手写同形结构（含模块/归纳类型/GBK）。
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
    "(* 自然数加法 *)\n"
    "Require Import Coq.Arith.Arith.\n"
    "Module Demo.\n"
    "Inductive colour : Type := red | green.\n"
    "Definition next (c : colour) : colour :=\n"
    "  match c with red => green | green => red end.\n"
    "Theorem next_next (c : colour) : next (next c) = c.\n"
    "Proof.\n"
    "  destruct c; reflexivity.\n"
    "Qed.\n"
    "Example one_plus_one : 1 + 1 = 2 := eq_refl.\n"
    "End Demo.\n"
)
_EXPECTED = [
    "Coq 证明",
    "导入 Require Import Coq.Arith.Arith.",
    "模块 Module Demo.",
    "归纳类型 Inductive colour : Type := red | green.",
    "定义 Definition next (c : colour) : colour := match c with red => green | green => red end.",
    "定理 Theorem next_next (c : colour) : next (next c) = c.",
    "证明 Proof.",
    "策略步骤 destruct c; reflexivity.",
    "证毕 Qed.",
    "示例 Example one_plus_one : 1 + 1 = 2 := eq_refl.",
    "结束 End Demo.",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_proof(tmp_path):
    path = _write_doc(tmp_path / "demo.v")
    assert _lines(path) == _EXPECTED


def test_record_class_instance_and_options(tmp_path):
    document = (
        "(* 点与距离\n"
        "   (* 嵌套注释 *) *)\n"
        "Set Printing All.\n"
        "Open Scope nat_scope.\n"
        "Section Points.\n"
        "Variable origin_x : nat.\n"
        "Record point : Type := { px : nat; py : nat }.\n"
        "Class Sized (A : Type) := { size : A -> nat }.\n"
        "Instance point_sized : Sized point :=\n"
        "  {| size p := px p + py p |}.\n"
        'Notation "x ⊕ y" := (Nat.add x y) (at level 50).\n'
        "Lemma size_nonneg (p : point) : 0 <= size p.\n"
        "Proof. apply Nat.le_0_l. Qed.\n"
        "End Points.\n"
    )
    path = _write_doc(tmp_path / "point.v", document)
    assert _lines(path) == [
        "Coq 证明",
        "选项 Set Printing All.",
        "作用域 Open Scope nat_scope.",
        "节 Section Points.",
        "变量 Variable origin_x : nat.",
        "记录 Record point : Type := { px : nat; py : nat }.",
        "类型类 Class Sized (A : Type) := { size : A -> nat }.",
        "实例 Instance point_sized : Sized point := {| size p := px p + py p |}.",
        '记号 Notation "x ⊕ y" := (Nat.add x y) (at level 50).',
        "引理 Lemma size_nonneg (p : point) : 0 <= size p.",
        "证明 Proof.",
        "策略步骤 apply Nat.le_0_l.",
        "证毕 Qed.",
        "结束 End Points.",
    ]


def test_gbk_coq(tmp_path):
    document = "(* 计数 *)\nDefinition one : nat := 1.\n"
    path = tmp_path / "demo.v"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Coq 证明",
        "定义 Definition one : nat := 1.",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.v": "",
        "plain.v": "这不是证明\n",
        "import-only.v": "Require Import Coq.Arith.Arith.\n",
        "module-only.v": "Module Demo.\nEnd Demo.\n",
        "unknown-decl.v": "Frobnicate one.\nDefinition one : nat := 1.\n",
        "verilog.v": "module demo; endmodule\n",
        "def-no-body.v": "Definition one : nat.\n",
        "def-empty-body.v": "Definition one : nat :=.\n",
        "def-keyword-name.v": "Definition Theorem : nat := 1.\n",
        "def-dup.v": ("Definition one : nat := 1.\nDefinition one : nat := 2.\n"),
        "theorem-no-type.v": "Theorem one.\nProof. Qed.\n",
        "theorem-no-proof.v": ("Theorem one : 1 = 1.\nDefinition two : nat := 2.\n"),
        "theorem-unfinished.v": "Theorem one : 1 = 1.\nProof. reflexivity.\n",
        "proof-stray.v": "Definition one : nat := 1.\nProof. Qed.\n",
        "qed-stray.v": "Definition one : nat := 1.\nQed.\n",
        "decl-in-proof.v": (
            "Theorem one : 1 = 1.\nProof.\nDefinition two : nat := 2.\nQed.\n"
        ),
        "module-unclosed.v": "Module Demo.\nDefinition one : nat := 1.\n",
        "end-mismatch.v": ("Module Demo.\nDefinition one : nat := 1.\nEnd Other.\n"),
        "end-stray.v": "Definition one : nat := 1.\nEnd Demo.\n",
        "unbalanced.v": "Definition one : nat := (1.\n",
        "stray-close.v": "Definition one : nat := 1).\n",
        "unterminated-comment.v": "(* 没完\nDefinition one : nat := 1.\n",
        "unterminated-string.v": 'Definition s := "没完.\n',
        "no-final-period.v": "Definition one : nat := 1\n",
        "require-bad.v": "Require Import.\nDefinition one : nat := 1.\n",
        "axiom-no-type.v": "Axiom choice.\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.v")
    (folder / "3.v").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_coq_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.v")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.v")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_coq_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.v")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Coq 证明 .v" in usage_text("0.0.0")

    bad = tmp_path / "bad.v"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Coq 证明里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Coq 证明" in decision.stderr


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


def test_text_dialog_coq_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.v")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.V")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
