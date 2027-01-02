"""CSP 规约 .csp 导入（ADR-1037）。

盘点：规则/约束族已认 Notation3 .n3、RIF .rif、CLIPS .clp、
Drools .drl、Prolog .prolog、MiniZinc .mzn、ASP .lp、SMT-LIB
.smt2、TPTP .tptp、TLA+ .tla、Alloy .als、Promela .pml、NuSMV
.smv、PRISM .prism、mCRL2 .mcrl2，唯 CSP 进程代数（FDR 的
CSPm 方言）的规约 .csp 全路不认。格式是 channel 通道、
datatype/nametype/subtype 类型、进程/函数定义、assert 断言，
-- 行注释与 {- -} 块注释，顶层声明顶格、续行缩进。改：严格
对账声明与定义/断言形，include 与无定义整份拒绝，声明抽成
单个纯文本 .txt 进同一缓存与文本预览队列，只渲染不调 FDR；
顶层拖放/粘贴/命令行/转发、文本对话框、文件夹内成员都认；
压缩包内成员不递归。只认 .csp。测试数据手写同形结构
（含模式方程/复制选择/GBK）。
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
    "-- 交通灯\n"
    "datatype Colour = Red | Green\n"
    "channel press\n"
    "channel light : Colour\n"
    "nametype Small = {0..2}\n"
    "subtype Even = {x | x <- Small, x % 2 == 0}\n"
    "next(Red) = Green\n"
    "next(Green) = Red\n"
    "Lamp(c) = press -> light.c -> Lamp(next(c))\n"
    "MAIN = Lamp(Red) [| {|press|} |] press -> SKIP\n"
    "transparent next\n"
    "assert MAIN :[deadlock free]\n"
    "assert Lamp(Red) [T= MAIN\n"
    'print "done"\n'
)
_EXPECTED = [
    "CSP 规约",
    "数据类型 datatype Colour = Red | Green",
    "通道 channel press",
    "通道 channel light : Colour",
    "命名类型 nametype Small = {0..2}",
    "子类型 subtype Even = {x | x <- Small, x % 2 == 0}",
    "定义 next(Red) = Green",
    "定义 next(Green) = Red",
    "定义 Lamp(c) = press -> light.c -> Lamp(next(c))",
    "定义 MAIN = Lamp(Red) [| {|press|} |] press -> SKIP",
    "透明 transparent next",
    "断言 assert MAIN :[deadlock free]",
    "断言 assert Lamp(Red) [T= MAIN",
    '输出 print "done"',
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_lamp_spec(tmp_path):
    path = _write_doc(tmp_path / "lamp.csp")
    assert _lines(path) == _EXPECTED


def test_choice_parallel_let_and_replicated(tmp_path):
    document = (
        "{- 缓冲 -}\n"
        "datatype Msg = Data.Int.Bool | Ack\n"
        "channel in, out : Msg\n"
        "channel tick\n"
        "Buffer = in?x -> out!x -> Buffer\n"
        "        [] tick -> Buffer\n"
        "        |~| STOP\n"
        "Pair = Buffer ||| tick -> SKIP\n"
        "Hidden = Buffer \\ {|tick|}\n"
        "Renamed = Buffer[[in <- out]]\n"
        "Choice = [] x : {0..2} @ tick -> SKIP\n"
        "Local = let P = tick -> P within P\n"
        "Guarded(n) = if n > 0 then tick -> Guarded(n - 1) else SKIP\n"
        "assert Buffer :[has trace] <tick>\n"
        "assert Pair [FD= Hidden\n"
    )
    path = _write_doc(tmp_path / "buffer.csp", document)
    assert _lines(path) == [
        "CSP 规约",
        "数据类型 datatype Msg = Data.Int.Bool | Ack",
        "通道 channel in, out : Msg",
        "通道 channel tick",
        "定义 Buffer = in?x -> out!x -> Buffer [] tick -> Buffer |~| STOP",
        "定义 Pair = Buffer ||| tick -> SKIP",
        "定义 Hidden = Buffer \\ {|tick|}",
        "定义 Renamed = Buffer[[in <- out]]",
        "定义 Choice = [] x : {0..2} @ tick -> SKIP",
        "定义 Local = let P = tick -> P within P",
        "定义 Guarded(n) = if n > 0 then tick -> Guarded(n - 1) else SKIP",
        "断言 assert Buffer :[has trace] <tick>",
        "断言 assert Pair [FD= Hidden",
    ]


def test_gbk_csp(tmp_path):
    document = "-- 计数模型\nchannel inc\nP = inc -> P\n"
    path = tmp_path / "demo.csp"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "CSP 规约",
        "通道 channel inc",
        "定义 P = inc -> P",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.csp": "",
        "plain.csp": "这不是规约\n",
        "channel-only.csp": "channel tick\n",
        "assert-only.csp": "assert STOP :[deadlock free]\n",
        "include.csp": 'include "other.csp"\nP = STOP\n',
        "indented.csp": "  P = STOP\n",
        "channel-keyword.csp": "channel assert\nP = STOP\n",
        "channel-bad-type.csp": "channel a : {0..}\nP = STOP\n",
        "channel-dup.csp": "channel a\nchannel a\nP = STOP\n",
        "datatype-lower.csp": "datatype colour = Red\nP = STOP\n",
        "datatype-lower-ctor.csp": "datatype Colour = red\nP = STOP\n",
        "datatype-no-eq.csp": "datatype Colour Red\nP = STOP\n",
        "nametype-no-expr.csp": "nametype Small =\nP = STOP\n",
        "def-no-eq.csp": "P STOP\n",
        "def-keyword-name.csp": "assert = STOP\n",
        "def-stop.csp": "STOP = STOP\n",
        "def-dup.csp": "P = STOP\nP = SKIP\n",
        "def-plain-and-equation.csp": "P = STOP\nP(x) = SKIP\n",
        "def-trailing-op.csp": "P = STOP ->\n",
        "def-leading-op.csp": "P = [] STOP\n",
        "def-let-no-within.csp": "P = let Q = STOP\n",
        "def-if-no-else.csp": "P = if true then STOP\n",
        "assert-no-claim.csp": "P = STOP\nassert P\n",
        "assert-trace-missing.csp": "P = STOP\nassert P :[has trace]\n",
        "assert-unknown-claim.csp": "P = STOP\nassert P :[livelock free]\n",
        "unbalanced.csp": "P = (STOP\n",
        "stray-close.csp": "P = STOP)\n",
        "unterminated-comment.csp": "{- 没完\nP = STOP\n",
        "unterminated-string.csp": 'P = STOP\nprint "没完\n',
        "continuation-flush.csp": "channel tick\nP = tick ->\nQ\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.csp")
    (folder / "3.csp").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_csp_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "lamp.csp")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "lamp.csp")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_csp_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "lamp.csp")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CSP 规约 .csp" in usage_text("0.0.0")

    bad = tmp_path / "bad.csp"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CSP 规约里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CSP 规约" in decision.stderr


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


def test_text_dialog_csp_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "lamp.csp")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["lamp.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.CSP")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
