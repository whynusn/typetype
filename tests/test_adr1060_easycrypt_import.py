"""EasyCrypt .ec 导入（ADR-1060）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k、B 机器 .mch、VDM-SL
.vdmsl、Lustre .lus、UPPAAL .xta、Petri 网 .pnml、
Event-B .bum/.buc、Tamarin .spthy、ProVerif .pv，唯
EasyCrypt 密码证明理论 .ec 全路不认。格式是顶层命
令以 '.' 结尾，require/import/export/type/op/pred/
module/lemma/theorem/axiom/section/end/declare/
instance/class/theory/abbrev/notation/hint/search/
print/exit/clone，local/global/abstract 作修饰，
proof...qed 作证明段。改：严格对账命令头、须有引
理/定理/公理或模块/算子定义、声明名不重名、未知
顶层命令整份拒绝，顶层命令抽成单个纯文本 .txt 进
同一缓存与文本预览队列，只渲染不调 EasyCrypt、不
证明；顶层拖放/粘贴/命令行/转发、文本对话框、文
件夹内成员都认；压缩包内成员不递归。测试数据手写
同形结构（含嵌套注释/GBK）。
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


_DOCUMENT = """(* 演示 (* 嵌套 *) 注释 *)
require import AllCore.
import Int.
type key.
type 'a box = 'a.
op [abstract] seed : key.
op inc (x : int) : int = x + 1.
pred positive (x : int) = 0 < x.
module Counter = {
  var c : int
  proc init() : unit = { c <- 0; }
}.
section Demo.
declare module M : Counter.
lemma inc_pos (x : int) : 0 <= x => 0 < inc x.
proof.
move=> hx.
smt.
qed.
axiom seed_key : seed = seed.
end section Demo.
"""
_EXPECTED = [
    "EasyCrypt 理论 Demo",
    "引入 require import AllCore.",
    "导入 import Int.",
    "类型 type key.",
    "类型 type 'a box = 'a.",
    "算子 op [abstract] seed : key.",
    "算子 op inc (x : int) : int = x + 1.",
    "谓词 pred positive (x : int) = 0 < x.",
    "模块 module Counter = { var c : int proc init() : unit = { c <- 0; } }.",
    "节 section Demo.",
    "声明 declare module M : Counter.",
    "引理 lemma inc_pos (x : int) : 0 <= x => 0 < inc x.",
    "证明 proof.",
    "证明 move=> hx.",
    "证明 smt.",
    "证毕 qed.",
    "公理 axiom seed_key : seed = seed.",
    "结束 end section Demo.",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_theory(tmp_path):
    path = _write_doc(tmp_path / "Demo.ec")
    assert _lines(path) == _EXPECTED


def test_theory_theorem_and_modifiers(tmp_path):
    document = """theory Algebra.
type t.
op zero : t.
op (+) (x y : t) : t.
abbrev one = zero.
notation "x ++ y" = x + y.
class ring = { op rzero : t }.
global instance ring with type t = int.
hint simplify zero.
search zero.
print zero.
theorem zero_eq : zero = zero.
local lemma zero_refl : zero = zero.
end Algebra.
"""
    path = _write_doc(tmp_path / "Algebra.ec", document)
    lines = _lines(path)
    assert lines[0] == "EasyCrypt 理论 Algebra"
    assert lines[1] == "理论 theory Algebra."
    assert lines[4] == "算子 op (+) (x y : t) : t."
    assert lines[5] == "缩写 abbrev one = zero."
    assert lines[6] == '记号 notation "x ++ y" = x + y.'
    assert lines[7] == "类 class ring = { op rzero : t }."
    assert lines[8] == "实例 global instance ring with type t = int."
    assert lines[9] == "提示 hint simplify zero."
    assert lines[12] == "定理 theorem zero_eq : zero = zero."
    assert lines[13] == "引理 local lemma zero_refl : zero = zero."
    assert lines[14] == "结束 end Algebra."


def test_gbk_ec(tmp_path):
    document = _DOCUMENT.replace(
        "axiom seed_key : seed = seed.",
        'axiom seed_key : seed = seed.\nsearch "全部".',
    )
    path = tmp_path / "Demo.ec"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "EasyCrypt 理论 Demo"
    assert "全部" in lines[-2]


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.ec": "",
        "plain.ec": "这不是理论\n",
        "no-goal.ec": "require import AllCore.\ntype key.\n",
        "unknown-head.ec": _DOCUMENT + "tactic foo.\n",
        "include.ec": 'include "other.ec".\n' + _DOCUMENT,
        "dup-op.ec": _DOCUMENT.replace("op inc", "op seed"),
        "dup-cross.ec": _DOCUMENT.replace("type key.", "type seed."),
        "dup-lemma.ec": _DOCUMENT.replace("axiom seed_key", "axiom inc_pos"),
        "missing-dot.ec": _DOCUMENT.rstrip()[:-1] + "\n",
        "trailing.ec": _DOCUMENT + "garbage\n",
        "bad-type.ec": _DOCUMENT.replace("type key.", "type 123."),
        "bad-op.ec": _DOCUMENT.replace("op inc (x : int) : int = x + 1.", "op inc."),
        "bad-lemma.ec": _DOCUMENT.replace(
            "lemma inc_pos (x : int) : 0 <= x => 0 < inc x.",
            "lemma inc_pos true.",
        ),
        "empty-lemma.ec": _DOCUMENT.replace(
            "lemma inc_pos (x : int) : 0 <= x => 0 < inc x.",
            "lemma inc_pos :.",
        ),
        "empty-require.ec": _DOCUMENT.replace("require import AllCore.", "require."),
        "bad-end.ec": _DOCUMENT.replace("end section Demo.", "end 123."),
        "proof-no-qed.ec": _DOCUMENT.replace("qed.\n", ""),
        "qed-no-proof.ec": _DOCUMENT + "qed.\n",
        "unclosed-comment.ec": _DOCUMENT + "(* 未闭合\n",
        "unclosed-string.ec": _DOCUMENT.replace("import Int.", 'search "全部.'),
        "unbalanced.ec": _DOCUMENT.replace(
            "proc init() : unit = { c <- 0; }",
            "proc init() : unit = { c <- 0;",
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.ec")
    (folder / "3.ec").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_ec_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.ec")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.ec")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_ec_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.ec")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "EasyCrypt .ec" in usage_text("0.0.0")

    bad = tmp_path / "bad.ec"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "EasyCrypt 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个EasyCrypt" in decision.stderr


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


def test_text_dialog_ec_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.ec")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr "
        "*.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc "
        "*.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Demo.EC")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
