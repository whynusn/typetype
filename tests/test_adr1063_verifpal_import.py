"""Verifpal .vp 导入（ADR-1063）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k、B 机器 .mch、VDM-SL
.vdmsl、Lustre .lus、UPPAAL .xta、Petri 网 .pnml、
Event-B .bum/.buc、Tamarin .spthy、ProVerif .pv、
EasyCrypt .ec、Scyther .spdl、AVISPA .hlpsl，唯
Verifpal 协议模型 .vp 全路不认。格式是
attacker[active|passive]、principal 名[ knows/
generates/leaks/赋值/表达式 ]、A -> B: 消息、
phase[n]、queries[ confidentiality?/
authentication?/freshness?/unlinkability?/
equivalence? … ]。改：严格对账顶层与主体语句/查
询、须有攻击者与主体且有消息或查询、消息端点须
已声明、未知头整份拒绝，主体/消息/查询抽成单个
纯文本 .txt 进同一缓存与文本预览队列，只渲染不
调 Verifpal、不验证；顶层拖放/粘贴/命令行/转发、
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


_DOCUMENT = """// 演示协议
attacker[active]

principal Alice[
    knows private a
    knows public g
    generates x
    gx = g^x
]

principal Bob[
    knows private b
    generates y
    gy = g^y
]

Alice -> Bob: gx
Bob -> Alice: gy

phase[1]

principal Alice[
    k = HASH(gx, gy)
    leaks k
]

queries[
    confidentiality? k
    authentication? Alice -> Bob: [gx]
    freshness? gx
]
"""
_EXPECTED = [
    "Verifpal 协议 Demo",
    "攻击者 attacker[active] 主动",
    "主体 principal Alice[",
    "知道 knows private a",
    "知道 knows public g",
    "生成 generates x",
    "赋值 gx = g^x",
    "结束 ]",
    "主体 principal Bob[",
    "知道 knows private b",
    "生成 generates y",
    "赋值 gy = g^y",
    "结束 ]",
    "消息 Alice -> Bob: gx",
    "消息 Bob -> Alice: gy",
    "阶段 phase[1]",
    "主体 principal Alice[",
    "赋值 k = HASH(gx, gy)",
    "泄漏 leaks k",
    "结束 ]",
    "查询 queries[",
    "保密 confidentiality? k",
    "认证 authentication? Alice -> Bob: [gx]",
    "新鲜 freshness? gx",
    "结束 ]",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_protocol(tmp_path):
    path = _write_doc(tmp_path / "Demo.vp")
    assert _lines(path) == _EXPECTED


def test_passive_and_no_queries(tmp_path):
    document = """attacker[passive]
principal Alice[
    knows password pw
    generates n
]
principal Bob[
    knows public g
]
Alice -> Bob: n
"""
    path = _write_doc(tmp_path / "Ping.vp", document)
    lines = _lines(path)
    assert lines[0] == "Verifpal 协议 Ping"
    assert lines[1] == "攻击者 attacker[passive] 被动"
    assert lines[-1] == "消息 Alice -> Bob: n"


def test_gbk_vp(tmp_path):
    document = _DOCUMENT.replace("k = HASH(gx, gy)", "k = HASH(gx, 全部)")
    path = tmp_path / "Demo.vp"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Verifpal 协议 Demo"
    assert any("全部" in line for line in lines)


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.vp": "",
        "plain.vp": "这不是协议\n",
        "no-attacker.vp": _DOCUMENT.replace("attacker[active]\n", ""),
        "bad-attacker.vp": _DOCUMENT.replace("attacker[active]", "attacker[both]"),
        "dup-attacker.vp": _DOCUMENT.replace(
            "principal Alice[", "attacker[passive]\nprincipal Alice[", 1
        ),
        "no-principal.vp": "attacker[active]\nqueries[\n    confidentiality? k\n]\n",
        "no-message-no-query.vp": (
            "attacker[active]\nprincipal Alice[\n    generates x\n]\n"
        ),
        "unknown-top.vp": _DOCUMENT + "tactic foo\n",
        "include.vp": "include other\n" + _DOCUMENT,
        "unknown-stmt.vp": _DOCUMENT.replace("generates x", "wibble x"),
        "empty-principal.vp": _DOCUMENT.replace(
            "    knows private b\n    generates y\n    gy = g^y\n", ""
        ),
        "missing-close.vp": _DOCUMENT.replace("]\n\nqueries[", "\nqueries["),
        "bad-query.vp": _DOCUMENT.replace("confidentiality? k", "liveness? k"),
        "dup-queries.vp": _DOCUMENT + "\nqueries[\n    freshness? gx\n]\n",
        "undeclared-endpoint.vp": _DOCUMENT.replace(
            "Alice -> Bob: gx", "Alice -> Carol: gx"
        ),
        "trailing.vp": _DOCUMENT + "garbage\n",
        "unbalanced.vp": _DOCUMENT.replace("HASH(gx, gy)", "HASH(gx, gy"),
        "bad-knows.vp": _DOCUMENT.replace("knows private a", "knows secret a"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.vp")
    (folder / "3.vp").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_vp_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.vp")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.vp")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_vp_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.vp")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Verifpal .vp" in usage_text("0.0.0")

    bad = tmp_path / "bad.vp"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Verifpal 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Verifpal" in decision.stderr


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


def test_text_dialog_vp_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.vp")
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
    path = _write_doc(tmp_path / "Demo.VP")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
