"""Tamarin .spthy 导入（ADR-1058）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k、B 机器 .mch、VDM-SL
.vdmsl、Lustre .lus、UPPAAL .xta、Petri 网 .pnml、
Event-B .bum/.buc，唯 Tamarin 安全协议理论 .spthy 全
路不认。格式是 theory 名 begin … end，内含
builtins/functions/equations、rule（[前提]
--[动作]-> [结论]）、lemma/restriction（公式在双引
号里）、predicates。改：严格对账理论头尾、须有规
则、规则/引理/限制不重名、未知顶层单元整份拒绝，
顶层单元抽成单个纯文本 .txt 进同一缓存与文本预览
队列，只渲染不调 Tamarin、不证明；顶层拖放/粘贴/
命令行/转发、文本对话框、文件夹内成员都认；压缩
包内成员不递归。测试数据手写同形结构（含嵌套注释/
GBK）。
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


_DOCUMENT = """theory Counter
begin
/* 演示 /* 嵌套 */ 注释 */
builtins: hashing, symmetric-encryption
functions: senc/2, sdec/2
equations: sdec(senc(m, k), k) = m
rule Register:
  [ Fr(~k) ]
  --[ Register($A, ~k) ]->
  [ !Key($A, ~k) ]
rule Reveal:
  [ !Key($A, k) ]
  -->
  [ Out(k) ]
lemma secrecy:
  "All A k #i. Register(A, k) @ i ==> not (Ex #j. K(k) @ j)"
restriction Once:
  "All A k #i #j. Register(A, k) @ i & Register(A, k) @ j ==> #i = #j"
end
"""
_EXPECTED = [
    "Tamarin 理论 Counter",
    "内置 builtins: hashing, symmetric-encryption",
    "函数 functions: senc/2, sdec/2",
    "方程 equations: sdec(senc(m, k), k) = m",
    "规则 rule Register: [ Fr(~k) ] --[ Register($A, ~k) ]-> [ !Key($A, ~k) ]",
    "规则 rule Reveal: [ !Key($A, k) ] --> [ Out(k) ]",
    '引理 lemma secrecy: "All A k #i. Register(A, k) @ i ==> not (Ex #j. K(k) @ j)"',
    '限制 restriction Once: "All A k #i #j. Register(A, k) @ i & Register(A, k) @ j ==> #i = #j"',
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_theory(tmp_path):
    path = _write_doc(tmp_path / "Counter.spthy")
    assert _lines(path) == _EXPECTED


def test_private_let_attrs_and_predicates(tmp_path):
    document = """theory Demo
begin
functions: f/1 [private]
predicates: P(x) <=> Ex #i. A(x) @ i
rule (modulo E) Send:
  let m = f(~n)
  in
  [ Fr(~n) ]
  --[ Send(m) ]->
  [ Out(m) ]
lemma reachable [exists-trace]:
  exists-trace
  "Ex m #i. Send(m) @ i"
options: verbose
end
"""
    path = _write_doc(tmp_path / "Demo.spthy", document)
    lines = _lines(path)
    assert lines[0] == "Tamarin 理论 Demo"
    assert lines[1] == "函数 functions: f/1 [private]"
    assert lines[2].startswith("谓词 predicates: P(x) <=>")
    assert lines[3].startswith("规则 rule (modulo E) Send:")
    assert lines[4].startswith("引理 lemma reachable [exists-trace]:")
    assert lines[5] == "选项 options: verbose"


def test_gbk_spthy(tmp_path):
    document = _DOCUMENT.replace("Counter", "Demo").replace("secrecy", "秘密")
    # 引理名须 ASCII，中文只进公式字符串。
    document = document.replace("秘密", "secrecy").replace("All A k", "全部 A k")
    path = tmp_path / "Demo.spthy"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Tamarin 理论 Demo"
    assert "全部" in lines[6]


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.spthy": "",
        "plain.spthy": "这不是理论\n",
        "no-theory.spthy": "begin\nend\n",
        "no-begin.spthy": "theory Demo\nend\n",
        "no-end.spthy": _DOCUMENT.replace("\nend\n", "\n"),
        "trailing.spthy": _DOCUMENT + "rule Extra:\n [ Fr(~x) ] --> [ Out(~x) ]\n",
        "no-rule.spthy": (
            'theory Demo\nbegin\nbuiltins: hashing\nlemma a: "True"\nend\n'
        ),
        "unknown-builtin.spthy": _DOCUMENT.replace("hashing", "magic"),
        "bad-function.spthy": _DOCUMENT.replace("senc/2", "senc"),
        "bad-equation.spthy": _DOCUMENT.replace(
            "sdec(senc(m, k), k) = m", "sdec(senc(m, k), k)"
        ),
        "dup-rule.spthy": _DOCUMENT.replace("rule Reveal:", "rule Register:"),
        "dup-lemma-rule.spthy": _DOCUMENT.replace("lemma secrecy:", "lemma Register:"),
        "empty-conclusion.spthy": _DOCUMENT.replace("[ Out(k) ]", "[ ]"),
        "bad-fact.spthy": _DOCUMENT.replace("[ Out(k) ]", "[ 123 ]"),
        "missing-formula.spthy": _DOCUMENT.replace(
            '"All A k #i. Register(A, k) @ i ==> not (Ex #j. K(k) @ j)"',
            "True",
        ),
        "empty-formula.spthy": _DOCUMENT.replace(
            '"All A k #i. Register(A, k) @ i ==> not (Ex #j. K(k) @ j)"',
            '""',
        ),
        "unknown-top.spthy": _DOCUMENT.replace("builtins:", "tactic Demo:\nbuiltins:"),
        "unclosed-comment.spthy": _DOCUMENT + "/* 未闭合\n",
        "unclosed-string.spthy": _DOCUMENT.replace('"All A k', '"All A k').replace(
            'K(k) @ j)"', "K(k) @ j)"
        ),
        "unbalanced.spthy": _DOCUMENT.replace("[ Out(k) ]", "[ Out(k) "),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.spthy")
    (folder / "3.spthy").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_spthy_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Counter.spthy")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Counter.spthy")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_spthy_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Counter.spthy")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Tamarin .spthy" in usage_text("0.0.0")

    bad = tmp_path / "bad.spthy"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Tamarin 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Tamarin" in decision.stderr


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


def test_text_dialog_spthy_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Counter.spthy")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Counter.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.SPTHY")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
