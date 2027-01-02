"""AVISPA HLPSL .hlpsl 导入（ADR-1062）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k、B 机器 .mch、VDM-SL
.vdmsl、Lustre .lus、UPPAAL .xta、Petri 网 .pnml、
Event-B .bum/.buc、Tamarin .spthy、ProVerif .pv、
EasyCrypt .ec、Scyther .spdl，唯 AVISPA 高层协议规
格 .hlpsl 全路不认。格式是 role 名(参数)
[played_by 名] def= local/init/transition/
composition/const/intruder_knowledge 段 end role，
末尾可带 goal secrecy_of/authentication_on …
end goal。改：严格对账顶层与段头、须有角色与转移/
组合、角色名不重名、未知头整份拒绝，角色/段/目标
抽成单个纯文本 .txt 进同一缓存与文本预览队列，只渲
染不调 AVISPA、不验证；顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都认；压缩包内成员不递
归。测试数据手写同形结构（含注释/GBK）。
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


_DOCUMENT = """% 演示协议
role alice (A, B: agent, Kab: symmetric_key,
            Snd, Rcv: channel(dy))
played_by A def=
  local State: nat, Na: text
  init State := 0
  transition
    1. State = 0 /\\ Rcv(start) =|>
       State' := 1 /\\ Snd({Na}_Kab)
    2. State = 1 /\\ Rcv({Na.Nb}_Kab) =|>
       State' := 2 /\\ Snd({Nb}_Kab)
end role

role session (A, B: agent, Kab: symmetric_key) def=
  local SA, SB, RA, RB: channel(dy)
  composition alice(A, B, Kab, SA, RA)
              /\\ bob(B, A, Kab, SB, RB)
end role

role environment () def=
  const alice, bob: agent, kab: symmetric_key
  intruder_knowledge = {alice, bob, kab}
  composition session(alice, bob, kab)
end role

goal
  secrecy_of sec_nb
  authentication_on alice_bob_nb
end goal
"""
_EXPECTED = [
    "AVISPA 协议 Demo",
    "角色 role alice (A, B: agent, Kab: symmetric_key, Snd, Rcv: channel(dy)) played_by A def=",
    "本地 local State: nat, Na: text",
    "初始 init State := 0",
    "转移 transition 1. State = 0 /\\ Rcv(start) =|> State' := 1 /\\ Snd({Na}_Kab)",
    "转移 transition 2. State = 1 /\\ Rcv({Na.Nb}_Kab) =|> State' := 2 /\\ Snd({Nb}_Kab)",
    "结束 end role",
    "角色 role session (A, B: agent, Kab: symmetric_key) def=",
    "本地 local SA, SB, RA, RB: channel(dy)",
    "组合 composition alice(A, B, Kab, SA, RA) /\\ bob(B, A, Kab, SB, RB)",
    "结束 end role",
    "角色 role environment () def=",
    "常量 const alice, bob: agent, kab: symmetric_key",
    "攻击者知识 intruder_knowledge = {alice, bob, kab}",
    "组合 composition session(alice, bob, kab)",
    "结束 end role",
    "目标 goal",
    "保密 secrecy_of sec_nb",
    "认证 authentication_on alice_bob_nb",
    "结束 end goal",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_protocol(tmp_path):
    path = _write_doc(tmp_path / "Demo.hlpsl")
    assert _lines(path) == _EXPECTED


def test_no_goal_and_no_played_by(tmp_path):
    document = """role ping (Snd: channel(dy)) def=
  local State: nat
  init State := 0
  transition 1. State = 0 =|> State' := 1 /\\ Snd(hello)
end role
"""
    path = _write_doc(tmp_path / "Ping.hlpsl", document)
    lines = _lines(path)
    assert lines[0] == "AVISPA 协议 Ping"
    assert lines[1] == "角色 role ping (Snd: channel(dy)) def="
    assert lines[-1] == "结束 end role"


def test_gbk_hlpsl(tmp_path):
    document = _DOCUMENT.replace(
        "secrecy_of sec_nb",
        "secrecy_of sec_nb",
    ).replace("% 演示协议", "% 全部演示")
    # GBK 正文经注释去掉后不进正文，改把中文放进目标名不可行；
    # 用 local 类型名承载中文标识位置的原文保留验证。
    document = document.replace("Na: text", "Na: text, Note: 全部")
    path = tmp_path / "Demo.hlpsl"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "AVISPA 协议 Demo"
    assert "全部" in lines[2]


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.hlpsl": "",
        "plain.hlpsl": "这不是协议\n",
        "no-role.hlpsl": "goal secrecy_of sec end goal\n",
        "no-action.hlpsl": (
            "role a () def= local State: nat init State := 0 end role\n"
        ),
        "unknown-top.hlpsl": _DOCUMENT + "tactic foo\n",
        "include.hlpsl": "include other\n" + _DOCUMENT,
        "unknown-section.hlpsl": _DOCUMENT.replace(
            "local State: nat, Na: text", "wibble State: nat, Na: text"
        ),
        "dup-role.hlpsl": _DOCUMENT.replace("role session", "role alice"),
        "dup-section.hlpsl": _DOCUMENT.replace(
            "init State := 0", "local X: nat init State := 0"
        ),
        "missing-end-role.hlpsl": _DOCUMENT.replace("end role\n\ngoal", "goal"),
        "missing-def.hlpsl": _DOCUMENT.replace("played_by A def=", "played_by A"),
        "bad-transition.hlpsl": _DOCUMENT.replace("=|>", "->", 1),
        "bad-local.hlpsl": _DOCUMENT.replace(
            "local State: nat, Na: text", "local State, Na"
        ),
        "bad-goal.hlpsl": _DOCUMENT.replace("secrecy_of sec_nb", "liveness_of sec_nb"),
        "dup-goal.hlpsl": _DOCUMENT + "\ngoal secrecy_of x end goal\n",
        "trailing.hlpsl": _DOCUMENT + "garbage\n",
        "unbalanced.hlpsl": _DOCUMENT.replace("Snd({Na}_Kab)", "Snd({Na}_Kab"),
        "empty-role.hlpsl": _DOCUMENT.replace(
            "  local SA, SB, RA, RB: channel(dy)\n"
            "  composition alice(A, B, Kab, SA, RA)\n"
            "              /\\ bob(B, A, Kab, SB, RB)\n",
            "",
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.hlpsl")
    (folder / "3.hlpsl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_hlpsl_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.hlpsl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.hlpsl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_hlpsl_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.hlpsl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "AVISPA .hlpsl" in usage_text("0.0.0")

    bad = tmp_path / "bad.hlpsl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "AVISPA 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个AVISPA" in decision.stderr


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


def test_text_dialog_hlpsl_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.hlpsl")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Demo.HLPSL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
