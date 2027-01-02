"""Lustre 程序 .lus 导入（ADR-1054）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k、B 机器 .mch、VDM-SL
.vdmsl，唯 Lustre 同步数据流程序 .lus 全路不认。格式
是顶层 type/const 声明与 node/function 定义（extern
只有头），node/function 头为 Name(参数) returns
(输出);其后可选 var 局部声明，let 方程组以 tel 收
尾，-- 行注释与 /* */ 块注释；include/package 不认。
改：严格对账顶层单元与方程形，无 node/function 定义
整份拒绝，顶层单元抽成单个纯文本 .txt 进同一缓存与
文本预览队列，只渲染不调 Lustre 编译器、不验证；顶
层拖放/粘贴/命令行/转发、文本对话框、文件夹内成员
都认；压缩包内成员不递归。测试数据手写同形结构（含
类型/常量/外部节点/注释/GBK）。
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
    "-- 计数器\n"
    "type State = enum {On, Off};\n"
    "const limit : int = 10;\n"
    "extern node sensor() returns (v : int);\n"
    "node counter(reset : bool) returns (n : int);\n"
    "var prev : int;\n"
    "let\n"
    "  prev = 0 -> pre(n);\n"
    "  n = if reset then 0 else prev + 1;\n"
    "  assert n <= limit;\n"
    "tel\n"
    "function inc(x : int) returns (y : int);\n"
    "let y = x + 1; tel\n"
)
_EXPECTED = [
    "Lustre 程序",
    "类型 type State = enum {On, Off};",
    "常量 const limit : int = 10;",
    "外部节点 extern node sensor() returns (v : int);",
    (
        "节点 node counter(reset : bool) returns (n : int); "
        "var prev : int; let prev = 0 -> pre(n); "
        "n = if reset then 0 else prev + 1; "
        "assert n <= limit; tel"
    ),
    "函数 function inc(x : int) returns (y : int); let y = x + 1; tel",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_program(tmp_path):
    path = _write_doc(tmp_path / "Counter.lus")
    assert _lines(path) == _EXPECTED


def test_grouped_decls_struct_and_tuple_equation(tmp_path):
    document = (
        "/* 分组声明 */\n"
        "type Point = struct {x : int; y : int};\n"
        "     Flag = bool;\n"
        "const zero = 0;\n"
        "      one : int = 1;\n"
        "node pair(a, b : int) returns (s, d : int);\n"
        "let (s, d) = (a + b, a - b); tel;\n"
    )
    path = _write_doc(tmp_path / "Pair.lus", document)
    assert _lines(path) == [
        "Lustre 程序",
        "类型 type Point = struct {x : int; y : int}; Flag = bool;",
        "常量 const zero = 0; one : int = 1;",
        (
            "节点 node pair(a, b : int) returns (s, d : int); "
            "let (s, d) = (a + b, a - b); tel"
        ),
    ]


def test_no_locals_and_underscore_target(tmp_path):
    document = "node main() returns (ok : bool);\nlet _ = 1; ok = true; tel\n"
    path = _write_doc(tmp_path / "Main.lus", document)
    assert _lines(path) == [
        "Lustre 程序",
        "节点 node main() returns (ok : bool); let _ = 1; ok = true; tel",
    ]


def test_gbk_lustre(tmp_path):
    document = "-- 计数\nnode f(x : int) returns (y : int);\nlet y = x; tel\n"
    path = tmp_path / "Demo.lus"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Lustre 程序",
        "节点 node f(x : int) returns (y : int); let y = x; tel",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.lus": "",
        "plain.lus": "这不是程序\n",
        "include.lus": 'include "other.lus"\nnode f() returns (y : int);\nlet y = 1; tel\n',
        "package.lus": "package P\nnode f() returns (y : int);\nlet y = 1; tel\n",
        "only-type.lus": "type T = int;\n",
        "only-extern.lus": "extern node f() returns (y : int);\n",
        "no-returns.lus": "node f(x : int);\nlet y = x; tel\n",
        "empty-returns.lus": "node f() returns ();\nlet y = 1; tel\n",
        "param-no-colon.lus": "node f(x) returns (y : int);\nlet y = x; tel\n",
        "var-no-colon.lus": (
            "node f() returns (y : int);\nvar prev;\nlet y = 1; tel\n"
        ),
        "var-no-semi.lus": (
            "node f() returns (y : int);\nvar prev : int\nlet y = 1; tel\n"
        ),
        "no-let.lus": "node f() returns (y : int);\ny = 1; tel\n",
        "no-tel.lus": "node f() returns (y : int);\nlet y = 1;\n",
        "empty-let.lus": "node f() returns (y : int);\nlet tel\n",
        "assert-only.lus": "node f() returns (y : int);\nlet assert true; tel\n",
        "equation-no-eq.lus": "node f() returns (y : int);\nlet y + 1; tel\n",
        "equation-double-eq.lus": "node f() returns (y : int);\nlet y == 1; tel\n",
        "equation-le.lus": "node f() returns (y : int);\nlet y <= 1; tel\n",
        "const-no-eq.lus": (
            "const limit : int;\nnode f() returns (y : int);\nlet y = 1; tel\n"
        ),
        "duplicate.lus": (
            "node f() returns (y : int);\nlet y = 1; tel\n"
            "function f(x : int) returns (y : int);\nlet y = x; tel\n"
        ),
        "keyword-name.lus": "node let() returns (y : int);\nlet y = 1; tel\n",
        "trailing.lus": "node f() returns (y : int);\nlet y = 1; tel\nextra\n",
        "unbalanced.lus": "node f() returns (y : int);\nlet y = (1; tel\n",
        "unterminated-comment.lus": "/* 没完\nnode f() returns (y : int);\nlet y = 1; tel\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.lus")
    (folder / "3.lus").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_lustre_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Counter.lus")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Counter.lus")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_lustre_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Counter.lus")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Lustre 程序 .lus" in usage_text("0.0.0")

    bad = tmp_path / "bad.lus"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Lustre 程序里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Lustre 程序" in decision.stderr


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


def test_text_dialog_lustre_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Counter.lus")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Counter.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.LUS")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
