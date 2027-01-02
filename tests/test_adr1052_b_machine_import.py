"""B 机器 .mch 导入（ADR-1052）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k，唯 B 方法机器文件
.mch 全路不认。格式是 MACHINE Name 头、按规范顺序
排列的子句（SETS/常量/PROPERTIES/变量/INVARIANT/
INITIALISATION/OPERATIONS 等）、END 收尾，/* */
块注释可嵌套，字符串字面量原样保留；REFINEMENT/
IMPLEMENTATION 不是 .mch，不认。改：严格对账子句
序与操作头，无定义整份拒绝，子句与操作抽成单个纯
文本 .txt 进同一缓存与文本预览队列，只渲染不调 B
工具、不验证；顶层拖放/粘贴/命令行/转发、文本对话
框、文件夹内成员都认；压缩包内成员不递归。测试数
据手写同形结构（含参数/嵌套注释/GBK）。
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
    "/* 计数器机器 */\n"
    "MACHINE Counter(max)\n"
    "CONSTRAINTS\n"
    "  max : NAT1\n"
    "SETS\n"
    "  STATE = {on, off}\n"
    "CONSTANTS\n"
    "  limit\n"
    "PROPERTIES\n"
    "  limit = max\n"
    "VARIABLES\n"
    "  count, state\n"
    "INVARIANT\n"
    "  count : NAT & count <= max &\n"
    "  state : STATE\n"
    "INITIALISATION\n"
    "  count := 0 || state := on\n"
    "OPERATIONS\n"
    "  inc =\n"
    "    PRE count < max\n"
    "    THEN count := count + 1\n"
    "    END;\n"
    "  value <-- get =\n"
    "    BEGIN value := count END\n"
    "END\n"
)
_EXPECTED = [
    "B 机器",
    "机器 MACHINE Counter(max)",
    "约束 CONSTRAINTS max : NAT1",
    "集合 SETS STATE = {on, off}",
    "常量 CONSTANTS limit",
    "性质 PROPERTIES limit = max",
    "变量 VARIABLES count, state",
    "不变式 INVARIANT count : NAT & count <= max & state : STATE",
    "初始化 INITIALISATION count := 0 || state := on",
    "操作 inc = PRE count < max THEN count := count + 1 END;",
    "操作 value <-- get = BEGIN value := count END",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_machine(tmp_path):
    path = _write_doc(tmp_path / "Counter.mch")
    assert _lines(path) == _EXPECTED


def test_includes_definitions_nested_comment_and_strings(tmp_path):
    document = (
        "/* 外层 /* 内层 */ 仍是注释 */\n"
        "MACHINE Demo\n"
        "INCLUDES\n"
        "  Counter(10), Helper\n"
        "DEFINITIONS\n"
        '  label == "a /* 不是注释 */ b"\n'
        "ABSTRACT_VARIABLES\n"
        "  seen\n"
        "INVARIANT\n"
        "  seen <: NAT\n"
        "OPERATIONS\n"
        "  add(item) =\n"
        "    BEGIN seen := seen \\/ {item} END\n"
        "END\n"
    )
    path = _write_doc(tmp_path / "Demo.mch", document)
    assert _lines(path) == [
        "B 机器",
        "机器 MACHINE Demo",
        "包含 INCLUDES Counter(10), Helper",
        '定义 DEFINITIONS label == "a /* 不是注释 */ b"',
        "抽象变量 ABSTRACT_VARIABLES seen",
        "不变式 INVARIANT seen <: NAT",
        "操作 add(item) = BEGIN seen := seen \\/ {item} END",
    ]


def test_same_line_clause_body(tmp_path):
    document = "MACHINE Small\nVARIABLES count\nINITIALISATION count := 0\nEND\n"
    path = _write_doc(tmp_path / "Small.mch", document)
    assert _lines(path) == [
        "B 机器",
        "机器 MACHINE Small",
        "变量 VARIABLES count",
        "初始化 INITIALISATION count := 0",
    ]


def test_gbk_b_machine(tmp_path):
    document = "/* 计数 */\nMACHINE Demo\nVARIABLES count\nEND\n"
    path = tmp_path / "Demo.mch"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "B 机器",
        "机器 MACHINE Demo",
        "变量 VARIABLES count",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.mch": "",
        "plain.mch": "这不是机器\n",
        "no-end.mch": "MACHINE T\nVARIABLES x\n",
        "extra-end.mch": "MACHINE T\nVARIABLES x\nEND\nEND\n",
        "trailing.mch": "MACHINE T\nVARIABLES x\nEND\nextra\n",
        "refinement.mch": "REFINEMENT T\nVARIABLES x\nEND\n",
        "implementation.mch": "IMPLEMENTATION T\nVARIABLES x\nEND\n",
        "keyword-name.mch": "MACHINE VARIABLES\nVARIABLES x\nEND\n",
        "no-clause.mch": "MACHINE T\nEND\n",
        "only-sees.mch": "MACHINE T\nSEES Other\nEND\n",
        "only-init.mch": "MACHINE T\nINITIALISATION x := 0\nEND\n",
        "unknown-clause.mch": "MACHINE T\nFROBNICATE\n  x\nEND\n",
        "dup-clause.mch": "MACHINE T\nVARIABLES x\nVARIABLES y\nEND\n",
        "out-of-order.mch": ("MACHINE T\nOPERATIONS\n  op = skip\nVARIABLES x\nEND\n"),
        "empty-clause.mch": "MACHINE T\nVARIABLES\nINVARIANT x : NAT\nEND\n",
        "bad-var-list.mch": "MACHINE T\nVARIABLES x y\nEND\n",
        "dup-var.mch": "MACHINE T\nVARIABLES x, x\nEND\n",
        "bad-includes.mch": "MACHINE T\nINCLUDES A B\nVARIABLES x\nEND\n",
        "sets-trailing.mch": "MACHINE T\nSETS S = {a};\nEND\n",
        "definitions-no-eq.mch": "MACHINE T\nDEFINITIONS label = 1\nEND\n",
        "op-no-head.mch": "MACHINE T\nOPERATIONS\n  skip\nEND\n",
        "op-empty.mch": "MACHINE T\nOPERATIONS\n  op =\nEND\n",
        "dup-op.mch": ("MACHINE T\nOPERATIONS\n  op = skip;\n  op = skip\nEND\n"),
        "unbalanced.mch": "MACHINE T\nINVARIANT x : P(NAT\nEND\n",
        "unterminated-comment.mch": "/* 没完\nMACHINE T\nVARIABLES x\nEND\n",
        "unterminated-string.mch": 'MACHINE T\nDEFINITIONS a == "没完\nEND\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.mch")
    (folder / "3.mch").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_b_machine_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Counter.mch")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Counter.mch")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_b_machine_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Counter.mch")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "B 机器 .mch" in usage_text("0.0.0")

    bad = tmp_path / "bad.mch"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "B 机器里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个B 机器" in decision.stderr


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


def test_text_dialog_b_machine_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Counter.mch")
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
    path = _write_doc(tmp_path / "UPPER.MCH")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
