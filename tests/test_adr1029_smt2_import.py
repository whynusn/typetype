"""SMT-LIB 约束问题 .smt2 导入（ADR-1029）。

盘点：规则/约束族已认
Notation3 .n3、RIF .rif、
CLIPS .clp、Drools .drl、
Prolog .prolog、MiniZinc
.mzn、ASP .lp，唯
SMT-LIB 2.x 约束求解问
题的 .smt2 全路不认。格
式是括号命令文件：
set-logic/declare-
const/declare-fun/
define-fun/assert/
check-sat/get-model
等，; 注释，字符串双写
引号转义，| | 引符号，
: 关键字，#x/#b 数同
形。改：严格对账顶层命
令与参数形，未知命令与
无断言整份拒绝，声明与
断言抽成单个纯文本
.txt 进同一缓存与文本
预览队列，断言只渲染不
求解；顶层拖放/粘贴/命
令行/转发、文本对话
框、文件夹内成员都认；
压缩包内成员不递归。只
认 .smt2，.smt 旧版与
同名冲突多不认。测试数
据手写同形结构（含数据
类型/优化目标/GBK）。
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
    "; 图着色\n"
    "(set-logic QF_LIA)\n"
    "(declare-const c1 Int)\n"
    "(declare-const c2 Int)\n"
    "(assert (and (>= c1 0) (< c1 3)))\n"
    "(assert (distinct c1 c2))\n"
    "(check-sat)\n"
    "(get-model)\n"
)
_EXPECTED = [
    "SMT-LIB 约束问题",
    "逻辑 (set-logic QF_LIA)",
    "常量声明 (declare-const c1 Int)",
    "常量声明 (declare-const c2 Int)",
    "断言 (assert (and (>= c1 0) (< c1 3)))",
    "断言 (assert (distinct c1 c2))",
    "求解检查 (check-sat)",
    "取模型 (get-model)",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_declarations_asserts_and_check(tmp_path):
    path = _write_doc(tmp_path / "coloring.smt2")
    assert _lines(path) == _EXPECTED


def test_datatype_define_and_optimization(tmp_path):
    document = (
        "(set-logic QF_DT)\n"
        "(set-option :produce-models true)\n"
        "(declare-datatype Color ((red) (green) (blue)))\n"
        "(declare-fun assign (Int) Color)\n"
        "(define-fun ok ((n Int)) Bool (distinct (assign n) red))\n"
        "(assert (ok 1))\n"
        "(maximize (+ 1 2))\n"
        "(check-sat)\n"
        '(echo "完成 ""好""")\n'
    )
    path = _write_doc(tmp_path / "roster.smt2", document)
    assert _lines(path) == [
        "SMT-LIB 约束问题",
        "逻辑 (set-logic QF_DT)",
        "选项 (set-option :produce-models true)",
        "数据类型 (declare-datatype Color ((red) (green) (blue)))",
        "函数声明 (declare-fun assign (Int) Color)",
        "函数定义 (define-fun ok ((n Int)) Bool (distinct (assign n) red))",
        "断言 (assert (ok 1))",
        "最大化 (maximize (+ 1 2))",
        "求解检查 (check-sat)",
        '回显 (echo "完成 ""好""")',
    ]


def test_gbk_smt2(tmp_path):
    document = (
        "(set-logic QF_LIA)\n"
        "(declare-const 上限 Int)\n"
        "(assert (<= 上限 10))\n"
        "(check-sat)\n"
    )
    path = tmp_path / "demo.smt2"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "SMT-LIB 约束问题",
        "逻辑 (set-logic QF_LIA)",
        "常量声明 (declare-const 上限 Int)",
        "断言 (assert (<= 上限 10))",
        "求解检查 (check-sat)",
    ]


def test_bad_shape_and_no_assert_rejected(tmp_path):
    cases = {
        "empty.smt2": "",
        "plain.smt2": "这不是问题",
        "comment.smt2": "; 只有注释\n",
        "decl-only.smt2": "(set-logic QF_LIA)\n(declare-const x Int)\n(check-sat)\n",
        "bare-atom.smt2": "QF_LIA\n(assert true)\n",
        "unknown-command.smt2": "(assert true)\n(frobnicate x)\n",
        "logic-non-symbol.smt2": "(set-logic (QF_LIA))\n(assert true)\n",
        "logic-extra.smt2": "(set-logic QF_LIA QF_LRA)\n(assert true)\n",
        "const-missing-sort.smt2": "(declare-const x)\n(assert true)\n",
        "const-bad-sort.smt2": "(declare-const x 42)\n(assert true)\n",
        "fun-params-not-list.smt2": "(declare-fun f Int Bool)\n(assert true)\n",
        "fun-bad-param-sort.smt2": "(declare-fun f (42) Bool)\n(assert true)\n",
        "assert-empty.smt2": "(assert)\n",
        "assert-two.smt2": "(assert true false)\n",
        "check-sat-arg.smt2": "(assert true)\n(check-sat now)\n",
        "echo-nonstring.smt2": "(assert true)\n(echo hello)\n",
        "push-nonnumber.smt2": "(assert true)\n(push many)\n",
        "option-nonkeyword.smt2": "(set-option produce-models true)\n(assert true)\n",
        "unbalanced.smt2": "(assert (and true false)\n",
        "stray-close.smt2": "(assert true))\n",
        "unclosed-string.smt2": '(assert true)\n(echo "未闭合)\n',
        "unclosed-quoted.smt2": "(assert |未闭合)\n",
        "unknown-char.smt2": "(assert true) \\ \n",
        "empty-command.smt2": "()\n(assert true)\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.smt2")
    (folder / "3.smt2").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_smt2_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.smt2")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.smt2")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_smt2_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "coloring.smt2")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SMT-LIB 约束问题 .smt2" in usage_text("0.0.0")

    bad = tmp_path / "bad.smt2"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SMT-LIB 约束问题里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SMT-LIB 约束问题" in decision.stderr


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


def test_text_dialog_smt2_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "coloring.smt2")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["coloring.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.SMT2")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
