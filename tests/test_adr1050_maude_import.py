"""Maude 规约 .maude 导入（ADR-1050）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw，唯 Maude 重写逻辑规约文件 .maude 全路不
认。格式是 fmod/mod/omod/th 顶层块以 endfm/endm/
endom/endth 收尾，块内 protecting/sort/op/var/eq/
rl 等声明每条以句点收尾，*** 行注释与 ***( ) 块注
释，字符串字面量原样保留。改：严格对账块与声明形，
无定义整份拒绝，声明抽成单个纯文本 .txt 进同一缓存
与文本预览队列，只渲染不调 Maude、不验证；顶层拖放/
粘贴/命令行/转发、文本对话框、文件夹内成员都认；压
缩包内成员不递归。测试数据手写同形结构（含参数化模
块/对象模块/GBK）。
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
    "*** 计数器规约\n"
    "fmod COUNTER is\n"
    "  protecting NAT .\n"
    "  sort Counter .\n"
    "  subsort NzNat < Nat .\n"
    "  op zero : -> Counter .\n"
    "  op inc_ : Counter -> Counter .\n"
    "  var C : Counter .\n"
    "  eq inc zero = zero .\n"
    "  ceq inc C = C if C == zero .\n"
    "endfm\n"
    "\n"
    "mod COUNTER-SYS is\n"
    "  including COUNTER .\n"
    "  sort State .\n"
    "  op init : -> State .\n"
    "  rl [tick] : init => init .\n"
    "endm\n"
)
_EXPECTED = [
    "Maude 规约",
    "功能模块 fmod COUNTER is",
    "保护导入 protecting NAT .",
    "类 sort Counter .",
    "子类 subsort NzNat < Nat .",
    "运算 op zero : -> Counter .",
    "运算 op inc_ : Counter -> Counter .",
    "变量 var C : Counter .",
    "方程 eq inc zero = zero .",
    "条件方程 ceq inc C = C if C == zero .",
    "模块 mod COUNTER-SYS is",
    "包含导入 including COUNTER .",
    "类 sort State .",
    "运算 op init : -> State .",
    "规则 rl [tick] : init => init .",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_spec(tmp_path):
    path = _write_doc(tmp_path / "Demo.maude")
    assert _lines(path) == _EXPECTED


def test_parameterized_object_and_block_comment(tmp_path):
    document = (
        "***( 外层 (内层) 仍是注释 )\n"
        "fmod LIST{X :: TRIV} is\n"
        "  extending NAT + INT .\n"
        "  sorts List NeList .\n"
        "  subsorts NeList < List .\n"
        "  ops nil empty : -> List .\n"
        "  vars X Y : Elt .\n"
        "  mb nil : List .\n"
        "  cmb X : Elt if X == X .\n"
        "endfm\n"
        "omod ACCOUNT is\n"
        "  class Account | bal : Nat .\n"
        "  subclass Savings < Account .\n"
        "  msg deposit_ : Oid Nat -> Msg .\n"
        "  var A : Oid .\n"
        "  crl [dep] : < A : Account | bal : 0 > =>\n"
        "    < A : Account | bal : 1 > if true .\n"
        "endom\n"
        "th ORDER is\n"
        "  sort Elt .\n"
        "  op _<_ : Elt Elt -> Bool .\n"
        "endth\n"
    )
    path = _write_doc(tmp_path / "Lists.maude", document)
    assert _lines(path) == [
        "Maude 规约",
        "功能模块 fmod LIST{X :: TRIV} is",
        "扩展导入 extending NAT + INT .",
        "类 sorts List NeList .",
        "子类 subsorts NeList < List .",
        "运算 ops nil empty : -> List .",
        "变量 vars X Y : Elt .",
        "成员 mb nil : List .",
        "条件成员 cmb X : Elt if X == X .",
        "对象模块 omod ACCOUNT is",
        "对象类 class Account | bal : Nat .",
        "对象子类 subclass Savings < Account .",
        "消息 msg deposit_ : Oid Nat -> Msg .",
        "变量 var A : Oid .",
        "条件规则 crl [dep] : < A : Account | bal : 0 > => "
        "< A : Account | bal : 1 > if true .",
        "理论 th ORDER is",
        "类 sort Elt .",
        "运算 op _<_ : Elt Elt -> Bool .",
    ]


def test_deep_indent_continuation_folds(tmp_path):
    document = (
        "fmod DEEP is\n"
        "    sort Thing .\n"
        "    op make : -> Thing .\n"
        "    eq make =\n"
        "        make .\n"
        "endfm\n"
    )
    path = _write_doc(tmp_path / "Deep.maude", document)
    assert _lines(path) == [
        "Maude 规约",
        "功能模块 fmod DEEP is",
        "类 sort Thing .",
        "运算 op make : -> Thing .",
        "方程 eq make = make .",
    ]


def test_gbk_maude(tmp_path):
    document = "*** 计数\nfmod DEMO is\n  sort Thing .\nendfm\n"
    path = tmp_path / "Demo.maude"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Maude 规约",
        "功能模块 fmod DEMO is",
        "类 sort Thing .",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.maude": "",
        "plain.maude": "这不是规约\n",
        "import-only.maude": "fmod T is\n  protecting NAT .\nendfm\n",
        "var-only.maude": "fmod T is\n  var X : Nat .\nendfm\n",
        "no-end.maude": "fmod T is\n  sort Thing .\n",
        "mismatch-end.maude": "fmod T is\n  sort Thing .\nendm\n",
        "extra-end.maude": "fmod T is\n  sort Thing .\nendfm\nendfm\n",
        "trailing.maude": "fmod T is\n  sort Thing .\nendfm\nextra\n",
        "load-top.maude": "load nat.maude\nfmod T is\n  sort Thing .\nendfm\n",
        "unknown-decl.maude": "fmod T is\n  frobnicate Thing .\nendfm\n",
        "no-period.maude": "fmod T is\n  sort Thing\nendfm\n",
        "sort-two.maude": "fmod T is\n  sort A B .\nendfm\n",
        "sort-bare.maude": "fmod T is\n  sort .\nendfm\n",
        "subsort-no-lt.maude": "fmod T is\n  subsort A B .\nendfm\n",
        "op-no-arrow.maude": "fmod T is\n  op f : Nat .\nendfm\n",
        "op-no-name.maude": "fmod T is\n  op : -> Nat .\nendfm\n",
        "var-two.maude": "fmod T is\n  var X Y : Nat .\n  sort Thing .\nendfm\n",
        "var-no-sort.maude": "fmod T is\n  var X .\n  sort Thing .\nendfm\n",
        "eq-no-eq.maude": "fmod T is\n  eq f g .\nendfm\n",
        "ceq-no-if.maude": "fmod T is\n  ceq f = g .\nendfm\n",
        "rl-no-arrow.maude": "mod T is\n  rl a b .\nendm\n",
        "crl-no-if.maude": "mod T is\n  crl a => b .\nendm\n",
        "mb-no-colon.maude": "fmod T is\n  mb nil List .\nendfm\n",
        "import-no-name.maude": "fmod T is\n  protecting .\n  sort Thing .\nendfm\n",
        "dup-sort.maude": "fmod T is\n  sort Thing .\n  sort Thing .\nendfm\n",
        "dup-module.maude": (
            "fmod T is\n  sort Thing .\nendfm\nmod T is\n  sort Other .\nendm\n"
        ),
        "keyword-module.maude": "fmod sort is\n  sort Thing .\nendfm\n",
        "unbalanced.maude": "fmod T is\n  eq f(x = x .\nendfm\n",
        "unterminated-comment.maude": ("***( 没完\nfmod T is\n  sort Thing .\nendfm\n"),
        "unterminated-string.maude": (
            'fmod T is\n  op f : -> String .\n  eq f = "没完 .\nendfm\n'
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.maude")
    (folder / "3.maude").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_maude_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.maude")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.maude")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_maude_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.maude")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Maude 规约 .maude" in usage_text("0.0.0")

    bad = tmp_path / "bad.maude"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Maude 规约里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Maude 规约" in decision.stderr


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


def test_text_dialog_maude_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.maude")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr "
        "*.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.MAUDE")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
