"""ASP 回答集程序 .lp 导入（ADR-1028）。

盘点：规则族已认
Notation3 .n3、RIF .rif、
CLIPS .clp、Drools .drl、
Prolog .prolog、MiniZinc
.mzn，唯 ASP（clingo）
回答集程序的 .lp 全路不
认。格式是语句文件：事
实、规则（头 :- 体）、约
束（:- 体）、弱约束
（:~ 体后带权重）、选择
规则（{ } 头）与 # 指令
（show/const/program/
include/external/
minimize/maximize/
edge/heuristic/
project/theory/
defined），句点收尾，
% 与 %* *% 注释，聚合
#count{ }、条件文字、
区间 .. 同形。改：严格
对账语句句点/语句形，
未知形与 #script 内嵌代
码整份拒绝，事实与规则
抽成单个纯文本 .txt 进
同一缓存与文本预览队
列，include 只渲染不跟
随、规则只渲染不求解；
顶层拖放/粘贴/命令行/
转发、文本对话框、文件
夹内成员都认；压缩包内
成员不递归。只认 .lp，
.asp 同名冲突多不认。
测试数据手写同形结构
（含选择/聚合/弱约束/
优化指令/GBK）。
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
    "% 图着色\n"
    "node(1..3).\n"
    "edge(1,2). edge(2,3).\n"
    "color(red; green; blue).\n"
    "1 { assign(N,C) : color(C) } 1 :- node(N).\n"
    ":- edge(X,Y), assign(X,C), assign(Y,C).\n"
    "#show assign/2.\n"
)
_EXPECTED = [
    "ASP 回答集程序",
    "事实 node(1..3)",
    "事实 edge(1, 2)",
    "事实 edge(2, 3)",
    "事实 color(red; green; blue)",
    "选择规则 1 {assign(N, C) : color(C)} 1 :- node(N)",
    "约束 edge(X, Y), assign(X, C), assign(Y, C)",
    "显示 #show assign/2",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_facts_choice_constraint_and_show(tmp_path):
    path = _write_doc(tmp_path / "coloring.lp")
    assert _lines(path) == _EXPECTED


def test_directives_aggregate_weak_and_optimization(tmp_path):
    document = (
        "%* 排班程序 *%\n"
        '#include "base.lp".\n'
        "#program roster(k).\n"
        "#const days = 7.\n"
        "#external holiday(1..days).\n"
        "shift(早班; 晚班).\n"
        "{ roster(D,S) : shift(S) } :- D = 1..days.\n"
        "covered(D) :- #count{ S : roster(D,S) } >= 1, D = 1..days.\n"
        ":- not covered(D), D = 1..days.\n"
        ":~ roster(D,晚班). [1@2, D]\n"
        "#minimize{ 1,D : roster(D,晚班) }.\n"
        "#show roster/2.\n"
    )
    path = _write_doc(tmp_path / "roster.lp", document)
    assert _lines(path) == [
        "ASP 回答集程序",
        '包含 #include "base.lp"',
        "程序 #program roster(k)",
        "常量 #const days = 7",
        "外部 #external holiday(1..days)",
        "事实 shift(早班; 晚班)",
        "选择规则 {roster(D, S) : shift(S)} :- D = 1..days",
        "规则 covered(D) :- #count{S : roster(D, S)} >= 1, D = 1..days",
        "约束 not covered(D), D = 1..days",
        "弱约束 roster(D, 晚班) [1@2, D]",
        "最小化 #minimize{1, D : roster(D, 晚班)}",
        "显示 #show roster/2",
    ]


def test_gbk_lp(tmp_path):
    document = "上限(10).\n数量(N) :- N = 1..10, 上限(M), N <= M.\n#show 数量/1.\n"
    path = tmp_path / "demo.lp"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "ASP 回答集程序",
        "事实 上限(10)",
        "规则 数量(N) :- N = 1..10, 上限(M), N <= M",
        "显示 #show 数量/1",
    ]


def test_bad_shape_and_no_construct_rejected(tmp_path):
    cases = {
        "empty.lp": "",
        "plain.lp": "这不是程序",
        "comment.lp": "% 只有注释\n",
        "facts-only.lp": "node(1). edge(1,2).\n",
        "include-only.lp": '#include "base.lp".\n',
        "const-only.lp": "#const n = 8.\n",
        "no-period.lp": "p :- q\n",
        "empty-stmt.lp": "p :- q..\n",
        "include-nonstring.lp": "p :- q.\n#include base.\n",
        "include-extra.lp": 'p :- q.\n#include "a.lp" "b.lp".\n',
        "const-no-equals.lp": "p :- q.\n#const n 8.\n",
        "const-empty-value.lp": "p :- q.\n#const n = .\n",
        "minimize-nonbrace.lp": "p :- q.\n#minimize p.\n",
        "show-empty.lp": "p :- q.\n#show.\n",
        "script.lp": "p :- q.\n#script (python)\nprint(1)\n#end.\n",
        "unknown-directive.lp": "p :- q.\n#frobnicate x.\n",
        "empty-body.lp": "p :- .\n",
        "empty-constraint.lp": ":- .\n",
        "empty-weak.lp": ":~ .\n",
        "number-head.lp": "42.\np :- q.\n",
        "string-head.lp": '"hello".\np :- q.\n',
        "variable-head.lp": "X.\np :- q.\n",
        "unbalanced.lp": "p(X :- q(X).\n",
        "unclosed-string.lp": 'p :- q.\n#show "未闭合.\n',
        "unclosed-comment.lp": "%* 未闭合\np :- q.\n",
        "stray-close.lp": "p :- q).\n",
        "unknown-char.lp": "p :- q $ 1.\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.lp")
    (folder / "3.lp").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_lp_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.lp")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.lp")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_lp_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "coloring.lp")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "ASP 回答集程序 .lp" in usage_text("0.0.0")

    bad = tmp_path / "bad.lp"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "ASP 回答集程序里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个ASP 回答集程序" in decision.stderr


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


def test_text_dialog_lp_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "coloring.lp")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["coloring.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.LP")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
