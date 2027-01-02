"""Alice & Bob .anb 导入（ADR-1064）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k、B 机器 .mch、VDM-SL
.vdmsl、Lustre .lus、UPPAAL .xta、Petri 网 .pnml、
Event-B .bum/.buc、Tamarin .spthy、ProVerif .pv、
EasyCrypt .ec、Scyther .spdl、AVISPA .hlpsl、Verifpal
.vp，唯 OFMC/AnBx 的 Alice & Bob 协议记法 .anb 全路
不认。格式是 Protocol: 名、Types: 类型名表;、
Knowledge: 主体: 知识项、Actions: A -> B: 消息、
Goals: 保密/认证目标。改：严格对账段序与类型/目标、
须有主体/知识/动作、动作与知识主体须已声明、未知
段整份拒绝，类型/知识/动作/目标抽成单个纯文本 .txt
进同一缓存与文本预览队列，只渲染不调 OFMC、不验证；
顶层拖放/粘贴/命令行/转发、文本对话框、文件夹内
成员都认；压缩包内成员不递归。测试数据手写同形
结构（含注释/GBK）。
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


_DOCUMENT = """# 演示协议
Protocol: NSL

Types:
 Agent A,B;
 Number Na,Nb;
 Function pk,sk;

Knowledge:
 A: A,B,sk(A),pk(B)
 B: A,B,sk(B),pk(A)

Actions:
 A -> B: {Na,A}pk(B)
 B -> A: {Na,Nb}pk(A)
 A -> B: {Nb}pk(B)

Goals:
 Na secret between A,B
 B authenticates A on Na
 A authenticates B on Nb
"""
_EXPECTED = [
    "Alice & Bob 协议 NSL",
    "类型 Types:",
    "类型 Agent A,B;",
    "类型 Number Na,Nb;",
    "类型 Function pk,sk;",
    "知识 Knowledge:",
    "知识 A: A,B,sk(A),pk(B)",
    "知识 B: A,B,sk(B),pk(A)",
    "动作 Actions:",
    "动作 A -> B: {Na,A}pk(B)",
    "动作 B -> A: {Na,Nb}pk(A)",
    "动作 A -> B: {Nb}pk(B)",
    "目标 Goals:",
    "保密 Na secret between A,B",
    "认证 B authenticates A on Na",
    "认证 A authenticates B on Nb",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_protocol(tmp_path):
    path = _write_doc(tmp_path / "NSL.anb")
    assert _lines(path) == _EXPECTED


def test_channel_star_and_no_goals(tmp_path):
    document = """Protocol: Ping
Types:
 Agent A,B;
 Number Na;
Knowledge:
 A: A,B,Na
 B: A,B
Actions:
 A *-> B: Na
"""
    path = _write_doc(tmp_path / "Ping.anb", document)
    lines = _lines(path)
    assert lines[0] == "Alice & Bob 协议 Ping"
    assert lines[-1] == "动作 A *-> B: Na"


def test_gbk_anb(tmp_path):
    document = _DOCUMENT.replace("{Nb}pk(B)", "{Nb,全部}pk(B)")
    path = tmp_path / "NSL.anb"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Alice & Bob 协议 NSL"
    assert any("全部" in line for line in lines)


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.anb": "",
        "plain.anb": "这不是协议\n",
        "no-protocol.anb": _DOCUMENT.replace("Protocol: NSL\n", ""),
        "dup-protocol.anb": _DOCUMENT.replace("Types:", "Protocol: Other\nTypes:", 1),
        "no-types.anb": _DOCUMENT.replace("Types:\n", ""),
        "bad-type.anb": _DOCUMENT.replace("Number Na,Nb;", "Widget Na,Nb;"),
        "no-agent.anb": _DOCUMENT.replace(" Agent A,B;\n", ""),
        "unknown-knowledge.anb": _DOCUMENT.replace(" B: A,B,sk(B),pk(A)", " C: A,B"),
        "no-actions.anb": _DOCUMENT.replace(
            " A -> B: {Na,A}pk(B)\n B -> A: {Na,Nb}pk(A)\n A -> B: {Nb}pk(B)\n",
            "",
        ),
        "undeclared-endpoint.anb": _DOCUMENT.replace(
            "A -> B: {Na,A}pk(B)", "A -> C: {Na,A}pk(B)"
        ),
        "unknown-section.anb": _DOCUMENT + "\nTactics:\n foo\n",
        "bad-goal.anb": _DOCUMENT.replace(
            "Na secret between A,B", "Na liveness between A,B"
        ),
        "empty-goals.anb": _DOCUMENT.split("Goals:")[0] + "Goals:\n",
        "out-of-order.anb": _DOCUMENT.replace("Knowledge:", "Actions:", 1),
        "include.anb": "include other\n" + _DOCUMENT,
        "trailing.anb": _DOCUMENT + "garbage\n",
        "unbalanced.anb": _DOCUMENT.replace("{Na,A}pk(B)", "{Na,A}pk(B"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.anb")
    (folder / "3.anb").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_anb_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "NSL.anb")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "NSL.anb")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_anb_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "NSL.anb")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Alice & Bob .anb" in usage_text("0.0.0")

    bad = tmp_path / "bad.anb"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Alice & Bob 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Alice & Bob" in decision.stderr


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


def test_text_dialog_anb_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "NSL.anb")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["NSL.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "NSL.ANB")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
