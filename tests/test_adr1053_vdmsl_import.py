"""VDM-SL 规约 .vdmsl 导入（ADR-1053）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k、B 机器 .mch，唯
VDM-SL 规约 .vdmsl 全路不认。格式是可选 module Name
头与 end Name 收尾（扁平规约无头尾），其间
types/state/values/functions/operations 定义节，--
行注释与 /* */ 块注释，字符串字面量原样保留；
module 接口 imports/exports 与 VDM++ class/traces
不认。改：严格对账定义节与 state 闭合，无定义整份
拒绝，定义节抽成单个纯文本 .txt 进同一缓存与文本预
览队列，只渲染不调 VDM 工具、不验证；顶层拖放/粘
贴/命令行/转发、文本对话框、文件夹内成员都认；压
缩包内成员不递归。测试数据手写同形结构（含模块/注
释/字符串/GBK）。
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
    "-- 计数器规约\n"
    "module Counter\n"
    "types\n"
    "  State = <On> | <Off>;\n"
    "state Sys of\n"
    "  count : nat\n"
    "  mode : State\n"
    "inv mk_Sys(c, m) == c <= 10\n"
    "init s == s = mk_Sys(0, <Off>)\n"
    "end\n"
    "values\n"
    "  limit : nat = 10;\n"
    "functions\n"
    "  inc : nat -> nat\n"
    "  inc(x) == x + 1;\n"
    "operations\n"
    "  Inc() == count := inc(count)\n"
    "    ext wr count : nat\n"
    "    pre count < limit;\n"
    "end Counter\n"
)
_EXPECTED = [
    "VDM-SL 规约",
    "模块 module Counter",
    "类型 types State = <On> | <Off>;",
    (
        "状态 state Sys of count : nat mode : State "
        "inv mk_Sys(c, m) == c <= 10 "
        "init s == s = mk_Sys(0, <Off>) end"
    ),
    "值 values limit : nat = 10;",
    "函数 functions inc : nat -> nat inc(x) == x + 1;",
    (
        "操作 operations Inc() == count := inc(count) "
        "ext wr count : nat pre count < limit;"
    ),
    "模块 end Counter",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_module(tmp_path):
    path = _write_doc(tmp_path / "Counter.vdmsl")
    assert _lines(path) == _EXPECTED


def test_flat_spec_comments_and_strings(tmp_path):
    document = (
        "/* 扁平规约 */\n"
        "types\n"
        "  Token;\n"
        "  Label = seq of char\n"
        "    inv l == l <> [];\n"
        "values\n"
        '  label : Label = "a -- 不是注释 /* 也不是 */";\n'
        "functions\n"
        "  greet : () -> Label\n"
        "  greet() == label\n"
    )
    path = _write_doc(tmp_path / "Flat.vdmsl", document)
    assert _lines(path) == [
        "VDM-SL 规约",
        "类型 types Token; Label = seq of char inv l == l <> [];",
        '值 values label : Label = "a -- 不是注释 /* 也不是 */";',
        "函数 functions greet : () -> Label greet() == label",
    ]


def test_repeated_sections_and_not_yet_specified(tmp_path):
    document = (
        "functions\n"
        "  f : nat -> nat\n"
        "  f(x) == x;\n"
        "values\n"
        "  zero : nat = 0;\n"
        "functions\n"
        "  g : nat -> nat\n"
        "  g(x) is not yet specified;\n"
        "operations\n"
        "  Skip() is not yet specified\n"
    )
    path = _write_doc(tmp_path / "Repeat.vdmsl", document)
    assert _lines(path) == [
        "VDM-SL 规约",
        "函数 functions f : nat -> nat f(x) == x;",
        "值 values zero : nat = 0;",
        "函数 functions g : nat -> nat g(x) is not yet specified;",
        "操作 operations Skip() is not yet specified",
    ]


def test_gbk_vdmsl(tmp_path):
    document = "-- 计数\nvalues\n  limit : nat = 10;\n"
    path = tmp_path / "Demo.vdmsl"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "VDM-SL 规约",
        "值 values limit : nat = 10;",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.vdmsl": "",
        "plain.vdmsl": "这不是规约\n",
        "module-no-end.vdmsl": "module T\nvalues\n  x = 1;\n",
        "module-wrong-end.vdmsl": "module T\nvalues\n  x = 1;\nend U\n",
        "module-no-section.vdmsl": "module T\nend T\n",
        "module-keyword-name.vdmsl": "module values\nvalues\n  x = 1;\nend values\n",
        "imports.vdmsl": ("module T\nimports from U all\nvalues\n  x = 1;\nend T\n"),
        "class.vdmsl": "class T\nvalues\n  x = 1;\nend T\n",
        "traces.vdmsl": "values\n  x = 1;\ntraces\n  T1: skip;\n",
        "empty-section.vdmsl": "types\nvalues\n  x = 1;\n",
        "values-no-eq.vdmsl": "values\n  x : nat;\n",
        "values-double-eq.vdmsl": "values\n  x == 1;\n",
        "functions-no-body.vdmsl": "functions\n  f : nat -> nat;\n",
        "operations-no-body.vdmsl": "operations\n  Op() pre true;\n",
        "state-no-of.vdmsl": "state\n  Sys count : nat\nend\n",
        "state-no-field.vdmsl": "state\n  Sys of\ninv true\nend\n",
        "state-unclosed.vdmsl": "state\n  Sys of count : nat\n",
        "state-twice.vdmsl": (
            "state\n  A of x : nat\nend\nstate\n  B of y : nat\nend\n"
        ),
        "state-init-before-inv.vdmsl": (
            "state\n  Sys of count : nat\ninit s == s = mk_Sys(0)\ninv true\nend\n"
        ),
        "trailing.vdmsl": "module T\nvalues\n  x = 1;\nend T\nextra\n",
        "unbalanced.vdmsl": "values\n  x = [1, 2;\n",
        "unterminated-comment.vdmsl": "/* 没完\nvalues\n  x = 1;\n",
        "unterminated-string.vdmsl": 'values\n  x = "没完;\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.vdmsl")
    (folder / "3.vdmsl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_vdmsl_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Counter.vdmsl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Counter.vdmsl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_vdmsl_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Counter.vdmsl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "VDM-SL 规约 .vdmsl" in usage_text("0.0.0")

    bad = tmp_path / "bad.vdmsl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "VDM-SL 规约里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个VDM-SL 规约" in decision.stderr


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


def test_text_dialog_vdmsl_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Counter.vdmsl")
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
    path = _write_doc(tmp_path / "UPPER.VDMSL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
