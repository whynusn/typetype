"""UPPAAL 模型 .xta 导入（ADR-1055）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k、B 机器 .mch、VDM-SL
.vdmsl、Lustre .lus，唯 UPPAAL 时间自动机模型 .xta
全路不认。格式是顶层 clock/chan/int/bool 声明、
typedef、function 定义、process 模板（state/
branchpoint/init/trans）与 system 组合，另可有实例
声明，// 行注释与 /* */ 块注释。改：严格对账顶层
单元与进程四节，无 process/system 整份拒绝，顶层
单元抽成单个纯文本 .txt 进同一缓存与文本预览队
列，只渲染不调 UPPAAL 验证器、不验证；顶层拖放/
粘贴/命令行/转发、文本对话框、文件夹内成员都认；
压缩包内成员不递归。测试数据手写同形结构（含类
型/函数/实例/注释/GBK）。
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
    "// 信号灯\n"
    "clock x;\n"
    "chan go;\n"
    "const int LIMIT = 10;\n"
    "typedef int[0, 9] digit;\n"
    "int inc(int v) { return v + 1; }\n"
    "process Light() {\n"
    "  state red { x <= LIMIT }, green;\n"
    "  init red;\n"
    "  trans red -> green { guard x >= 5; sync go!; assign x = 0; },\n"
    "        green -> red { guard x >= 3; };\n"
    "}\n"
    "L1 = Light();\n"
    "system L1;\n"
)
_EXPECTED = [
    "UPPAAL 模型",
    "声明 clock x;",
    "声明 chan go;",
    "声明 const int LIMIT = 10;",
    "类型 typedef int[0, 9] digit;",
    "函数 int inc(int v) { return v + 1; }",
    (
        "进程 process Light() { state red { x <= LIMIT }, green; "
        "init red; trans red -> green { guard x >= 5; sync go!; "
        "assign x = 0; }, green -> red { guard x >= 3; }; }"
    ),
    "实例 L1 = Light();",
    "系统 system L1;",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_model(tmp_path):
    path = _write_doc(tmp_path / "Light.xta")
    assert _lines(path) == _EXPECTED


def test_struct_branchpoint_and_params(tmp_path):
    document = (
        "/* 分组 */\n"
        "typedef struct { int a; bool b; } point;\n"
        "urgent chan tick, tock;\n"
        "int[0, 10] count = 0;\n"
        "process Worker(int id) {\n"
        "  clock y;\n"
        "  state idle, busy;\n"
        "  branchpoint bp;\n"
        "  init idle;\n"
        "  trans idle -> bp { sync tick?; },\n"
        "        bp -> busy { guard id > 0; },\n"
        "        bp -> idle { guard id == 0; },\n"
        "        busy -> idle { assign count = inc(count); };\n"
        "}\n"
        "void noop() { }\n"
        "system Worker;\n"
    )
    path = _write_doc(tmp_path / "Worker.xta", document)
    lines = _lines(path)
    assert lines[0] == "UPPAAL 模型"
    assert lines[1] == "类型 typedef struct { int a; bool b; } point;"
    assert lines[2] == "声明 urgent chan tick, tock;"
    assert lines[3] == "声明 int[0, 10] count = 0;"
    assert lines[4].startswith("进程 process Worker(int id) {")
    assert lines[5] == "函数 void noop() { }"
    assert lines[6] == "系统 system Worker;"


def test_gbk_xta(tmp_path):
    document = (
        "// 计数\nprocess P() { state s; init s; trans s -> s { }; }\nsystem P;\n"
    )
    path = tmp_path / "Demo.xta"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "UPPAAL 模型",
        "进程 process P() { state s; init s; trans s -> s { }; }",
        "系统 system P;",
    ]


def test_bad_shape_and_no_system_rejected(tmp_path):
    base = "process P() { state s; init s; trans s -> s { }; }\n"
    cases = {
        "empty.xta": "",
        "plain.xta": "这不是模型\n",
        "no-system.xta": base,
        "no-process.xta": "clock x;\nsystem P;\n",
        "only-decl.xta": "clock x;\n",
        "unknown-top.xta": "query E<> P.s;\n" + base + "system P;\n",
        "init-undeclared.xta": (
            "process P() { state s; init t; trans s -> s { }; }\nsystem P;\n"
        ),
        "trans-undeclared.xta": (
            "process P() { state s; init s; trans s -> t { }; }\nsystem P;\n"
        ),
        "two-init.xta": (
            "process P() { state s, t; init s; init t; trans s -> t { }; }\nsystem P;\n"
        ),
        "no-trans.xta": "process P() { state s; init s; }\nsystem P;\n",
        "no-state.xta": "process P() { init s; }\nsystem P;\n",
        "dup-state.xta": (
            "process P() { state s, s; init s; trans s -> s { }; }\nsystem P;\n"
        ),
        "dup-process.xta": base + base + "system P;\n",
        "keyword-name.xta": (
            "process state() { state s; init s; trans s -> s { }; }\nsystem state;\n"
        ),
        "function-no-return.xta": ("int f() { int v = 1; }\n" + base + "system P;\n"),
        "decl-no-name.xta": "clock ;\n" + base + "system P;\n",
        "two-system.xta": base + "system P;\nsystem P;\n",
        "trailing.xta": base + "system P;\nextra\n",
        "unbalanced.xta": base + "system P;\n}\n",
        "unterminated-comment.xta": "/* 没完\n" + base + "system P;\n",
        "string.xta": 'clock x; "s"\n' + base + "system P;\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.xta")
    (folder / "3.xta").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_xta_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Light.xta")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Light.xta")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_xta_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Light.xta")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "UPPAAL 模型 .xta" in usage_text("0.0.0")

    bad = tmp_path / "bad.xta"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "UPPAAL 模型里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个UPPAAL 模型" in decision.stderr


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


def test_text_dialog_xta_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Light.xta")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Light.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.XTA")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
