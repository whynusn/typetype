"""MiniZinc 约束模型 .mzn 导入（ADR-1027）。

盘点：规则族已认
Notation3 .n3、RIF .rif、
CLIPS .clp、Drools .drl、
Prolog .prolog，唯
MiniZinc 约束模型的
.mzn 全路不认。格式是条
目文件：include/声明/
赋值/constraint/solve/
output 与 predicate/
function/test/
annotation/enum 定义，
分号收尾，% 与 /* */
注释，字符串可带插值。
改：严格对账条目分号/
条目形，未知形整份拒绝，
声明与约束抽成单个纯文
本 .txt 进同一缓存与文
本预览队列，include 只
渲染不跟随、约束只渲染
不求解；顶层拖放/粘贴/
命令行/转发、文本对话
框、文件夹内成员都认；
压缩包内成员不递归。只
认 .mzn，数据文件 .dzn
不认。测试数据手写同形
结构（含枚举/谓词/函数/
注解/插值输出/GBK）。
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
    "% 八皇后\n"
    'include "globals.mzn";\n'
    "int: n = 8;\n"
    "array[1..n] of var 1..n: queens;\n"
    "constraint alldifferent(queens);\n"
    "constraint forall(i, j in 1..n where i < j)"
    "(queens[i] + i != queens[j] + j /\\ queens[i] - i != queens[j] - j);\n"
    "solve satisfy;\n"
    'output ["queens = \\(queens)\\n"];\n'
)
_EXPECTED = [
    "MiniZinc 约束模型",
    '包含 "globals.mzn"',
    "声明 int: n = 8",
    "声明 array[1..n] of var 1..n: queens",
    "约束 alldifferent(queens)",
    "约束 forall(i, j in 1..n where i < j)"
    "(queens[i] + i != queens[j] + j /\\ queens[i] - i != queens[j] - j)",
    "求解 satisfy",
    '输出 ["queens = \\(queens)\\n"]',
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_include_declarations_constraints_and_output(tmp_path):
    path = _write_doc(tmp_path / "queens.mzn")
    assert _lines(path) == _EXPECTED


def test_definitions_annotations_and_optimization(tmp_path):
    document = (
        "/* 排班模型 */\n"
        "enum SHIFT = {早班, 晚班};\n"
        "annotation priority(int: level);\n"
        "predicate covered(array[int] of var SHIFT: roster) =\n"
        "  forall(s in SHIFT)(count(roster, s) >= 1);\n"
        "function var int: cost(var int: x) = if x < 0 then -x else x endif;\n"
        "test positive(int: x) = x > 0;\n"
        "int: days = 7;\n"
        "array[1..days] of var SHIFT: roster :: priority(1);\n"
        "var int: total = sum(d in 1..days)(bool2int(roster[d] = 早班));\n"
        "constraint covered(roster);\n"
        "solve :: int_search(roster, first_fail, indomain_min) maximize total;\n"
        'output ["total = \\(total) roster = \\(roster)\\n"];\n'
    )
    path = _write_doc(tmp_path / "roster.mzn", document)
    assert _lines(path) == [
        "MiniZinc 约束模型",
        "枚举 SHIFT = {早班, 晚班}",
        "注解 priority(int: level)",
        "谓词 covered(array[int] of var SHIFT: roster) = "
        "forall(s in SHIFT)(count(roster, s) >= 1)",
        "函数 var int: cost(var int: x) = if x < 0 then -x else x endif",
        "测试 positive(int: x) = x > 0",
        "声明 int: days = 7",
        "声明 array[1..days] of var SHIFT: roster :: priority(1)",
        "声明 var int: total = sum(d in 1..days)(bool2int(roster[d] = 早班))",
        "约束 covered(roster)",
        "求解 :: int_search(roster, first_fail, indomain_min) maximize total",
        '输出 ["total = \\(total) roster = \\(roster)\\n"]',
    ]


def test_gbk_mzn(tmp_path):
    document = (
        "int: 上限 = 10;\n"
        "var 0..上限: 数量;\n"
        "constraint 数量 >= 1;\n"
        "solve minimize 数量;\n"
    )
    path = tmp_path / "demo.mzn"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "MiniZinc 约束模型",
        "声明 int: 上限 = 10",
        "声明 var 0..上限: 数量",
        "约束 数量 >= 1",
        "求解 minimize 数量",
    ]


def test_bad_shape_and_no_construct_rejected(tmp_path):
    cases = {
        "empty.mzn": "",
        "plain.mzn": "这不是模型",
        "comment.mzn": "% 只有注释\n",
        "include-only.mzn": 'include "globals.mzn";\n',
        "decl-only.mzn": "int: n = 8;\nvar 1..n: q;\n",
        "assign-only.mzn": "n = 8;\n",
        "no-semicolon.mzn": "constraint x > 0\n",
        "empty-item.mzn": "constraint x > 0;;\n",
        "include-nonstring.mzn": "include globals;\nconstraint x > 0;\n",
        "include-extra.mzn": 'include "a.mzn" "b.mzn";\nconstraint x > 0;\n',
        "empty-constraint.mzn": "constraint;\n",
        "solve-no-goal.mzn": "constraint x > 0;\nsolve;\n",
        "solve-satisfy-extra.mzn": "constraint x > 0;\nsolve satisfy x;\n",
        "solve-minimize-empty.mzn": "constraint x > 0;\nsolve minimize;\n",
        "output-nonarray.mzn": 'constraint x > 0;\noutput "x";\n',
        "output-empty.mzn": "constraint x > 0;\noutput;\n",
        "decl-empty-name.mzn": "int:;\nconstraint x > 0;\n",
        "assign-empty.mzn": "n =;\nconstraint x > 0;\n",
        "number-head.mzn": "42;\nconstraint x > 0;\n",
        "string-head.mzn": '"hello";\nconstraint x > 0;\n',
        "bare-name.mzn": "queens;\nconstraint x > 0;\n",
        "unbalanced.mzn": "constraint forall(i in 1..n)(q[i] > 0;\n",
        "unclosed-string.mzn": 'constraint x > 0;\noutput ["未闭合];\n',
        "unclosed-comment.mzn": "/* 未闭合\nconstraint x > 0;\n",
        "stray-close.mzn": "constraint x > 0);\n",
        "unknown-char.mzn": "constraint x > 0 $ 1;\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.mzn")
    (folder / "3.mzn").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_mzn_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.mzn")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.mzn")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_mzn_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "queens.mzn")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "MiniZinc 约束模型 .mzn" in usage_text("0.0.0")

    bad = tmp_path / "bad.mzn"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "MiniZinc 约束模型里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个MiniZinc 约束模型" in decision.stderr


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


def test_text_dialog_mzn_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "queens.mzn")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["queens.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.MZN")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
