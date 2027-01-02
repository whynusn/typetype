"""ProVerif .pv 导入（ADR-1059）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k、B 机器 .mch、VDM-SL
.vdmsl、Lustre .lus、UPPAAL .xta、Petri 网 .pnml、
Event-B .bum/.buc、Tamarin .spthy，唯 ProVerif 安全
协议模型 .pv 全路不认。格式是顶层声明以 '.' 结尾，
type/fun/const/reduc/equation/event/table/channel/
free/query/lemma/axiom/restriction/set/let/process。
改：严格对账声明头、须有查询/引理/公理/限制或主
进程、主进程至多一个、声明名不重名、未知顶层声明
整份拒绝，顶层声明抽成单个纯文本 .txt 进同一缓存
与文本预览队列，只渲染不调 ProVerif、不证明；顶层
拖放/粘贴/命令行/转发、文本对话框、文件夹内成员
都认；压缩包内成员不递归。测试数据手写同形结构
（含嵌套注释/GBK）。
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


_DOCUMENT = """(* 演示 (* 嵌套 *) 注释 *)
type key.
fun senc(bitstring, key): bitstring.
fun sdec(bitstring, key): bitstring [private].
reduc forall m: bitstring, k: key; sdec(senc(m, k), k) = m.
const seed: bitstring [private].
channel c.
free s: bitstring [private].
event Register(bitstring, key).
table keys(bitstring, key).
set verboseRules = true.
query attacker(s).
let Client(k: key) =
    out(c, senc(s, k)).
process
    new k: key;
    (!Client(k) | in(c, x: bitstring); event Register(x, k); 0).
"""
_EXPECTED = [
    "ProVerif 模型 Demo",
    "类型 type key.",
    "函数 fun senc(bitstring, key): bitstring.",
    "函数 fun sdec(bitstring, key): bitstring [private].",
    "归约 reduc forall m: bitstring, k: key; sdec(senc(m, k), k) = m.",
    "常量 const seed: bitstring [private].",
    "通道 channel c.",
    "自由名 free s: bitstring [private].",
    "事件 event Register(bitstring, key).",
    "表 table keys(bitstring, key).",
    "设置 set verboseRules = true.",
    "查询 query attacker(s).",
    "进程定义 let Client(k: key) = out(c, senc(s, k)).",
    "主进程 process new k: key; (!Client(k) | in(c, x: bitstring); "
    "event Register(x, k); 0).",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_model(tmp_path):
    path = _write_doc(tmp_path / "Demo.pv")
    assert _lines(path) == _EXPECTED


def test_equation_lemma_axiom_and_multi_names(tmp_path):
    document = """type token [large, fixed].
fun pair(bitstring, bitstring): bitstring [data].
fun fst(bitstring): bitstring.
equation forall x: bitstring, y: bitstring; fst(pair(x, y)) = x.
channel c, d.
const a, b: bitstring.
free n: bitstring.
event Seen.
axiom event Seen ==> true.
lemma secrecy: attacker(n) ==> false.
restriction once: event Seen ==> true.
query secret n.
"""
    path = _write_doc(tmp_path / "Eq.pv", document)
    lines = _lines(path)
    assert lines[0] == "ProVerif 模型 Eq"
    assert lines[1] == "类型 type token [large, fixed]."
    assert lines[2] == "函数 fun pair(bitstring, bitstring): bitstring [data]."
    assert lines[4].startswith("方程 equation forall x: bitstring")
    assert lines[5] == "通道 channel c, d."
    assert lines[6] == "常量 const a, b: bitstring."
    assert lines[8] == "事件 event Seen."
    assert lines[9] == "公理 axiom event Seen ==> true."
    assert lines[10] == "引理 lemma secrecy: attacker(n) ==> false."
    assert lines[11] == "限制 restriction once: event Seen ==> true."
    assert lines[12] == "查询 query secret n."


def test_gbk_pv(tmp_path):
    document = _DOCUMENT.replace(
        "set verboseRules = true.", 'set traceDisplay = "全部".'
    )
    path = tmp_path / "Demo.pv"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "ProVerif 模型 Demo"
    assert "全部" in lines[10]


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.pv": "",
        "plain.pv": "这不是模型\n",
        "no-goal.pv": "type key.\nfun f(key): bitstring.\n",
        "unknown-head.pv": _DOCUMENT + "tactic foo.\n",
        "include.pv": 'include "other.pv".\n' + _DOCUMENT,
        "dup-fun.pv": _DOCUMENT.replace("fun sdec", "fun senc"),
        "dup-cross.pv": _DOCUMENT.replace("channel c.", "channel key."),
        "dup-channel.pv": _DOCUMENT.replace("channel c.", "channel c, c."),
        "two-process.pv": _DOCUMENT + "process 0.\n",
        "empty-process.pv": _DOCUMENT.replace(
            "process\n    new k: key;\n    (!Client(k) | in(c, x: bitstring); "
            "event Register(x, k); 0).",
            "process.",
        ),
        "missing-dot.pv": _DOCUMENT.rstrip()[:-1] + "\n",
        "trailing.pv": _DOCUMENT + "garbage\n",
        "bad-fun.pv": _DOCUMENT.replace(
            "fun senc(bitstring, key): bitstring.", "fun senc(bitstring, key)."
        ),
        "bad-type.pv": _DOCUMENT.replace("type key.", "type 123."),
        "bad-set.pv": _DOCUMENT.replace(
            "set verboseRules = true.", "set verboseRules true."
        ),
        "bad-reduc.pv": _DOCUMENT.replace(
            "sdec(senc(m, k), k) = m.", "sdec(senc(m, k), k)."
        ),
        "bad-let.pv": _DOCUMENT.replace("let Client(k: key) =", "let Client(k: key)"),
        "empty-query.pv": _DOCUMENT.replace("query attacker(s).", "query."),
        "unclosed-comment.pv": _DOCUMENT + "(* 未闭合\n",
        "unclosed-string.pv": _DOCUMENT.replace(
            "set verboseRules = true.", 'set traceDisplay = "全部.'
        ),
        "unbalanced.pv": _DOCUMENT.replace("out(c, senc(s, k))", "out(c, senc(s, k)"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.pv")
    (folder / "3.pv").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_pv_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.pv")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.pv")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_pv_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.pv")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "ProVerif .pv" in usage_text("0.0.0")

    bad = tmp_path / "bad.pv"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "ProVerif 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个ProVerif" in decision.stderr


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


def test_text_dialog_pv_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.pv")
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
    path = _write_doc(tmp_path / "Demo.PV")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
