"""Scyther .spdl 导入（ADR-1061）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k、B 机器 .mch、VDM-SL
.vdmsl、Lustre .lus、UPPAAL .xta、Petri 网 .pnml、
Event-B .bum/.buc、Tamarin .spthy、ProVerif .pv、
EasyCrypt .ec，唯 Scyther 密码协议描述 .spdl 全路不
认。格式是 protocol 名(参数) { role 名 { fresh/var/
send_N/recv_N/claim 语句; } } 加 usertype/
hashfunction/secret/const/intruderknowledge/
inverseKeys 顶层声明。改：严格对账顶层与角色语句头、
须有协议与发送/接收/断言、声明名不重名、未知头整份
拒绝，协议/角色/语句抽成单个纯文本 .txt 进同一缓存
与文本预览队列，只渲染不调 Scyther、不验证；顶层拖
放/粘贴/命令行/转发、文本对话框、文件夹内成员都认；
压缩包内成员不递归。测试数据手写同形结构（含注释/
GBK）。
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
usertype Secret;
hashfunction hash;
secret SK;
const Alice, Bob;
intruderknowledge {Alice, Bob, hash};
inverseKeys(sk, pk);
protocol Example(I, R) {
  role I {
    fresh Ni: Nonce;
    send_1(I, R, {Ni}pk(R));
    recv_2(R, I, {Ni, Nr}pk(I));
    claim(I, Secret, Ni);
    claim(I, Nisynch);
  }
  role R {
    var Ni: Nonce;
    fresh Nr: Nonce;
    recv_1(I, R, {Ni}pk(R));
    send_2(R, I, {Ni, Nr}pk(I));
    claim(R, Running, I);
  }
}
"""
_EXPECTED = [
    "Scyther 协议 Demo",
    "用户类型 usertype Secret;",
    "哈希函数 hashfunction hash;",
    "秘密 secret SK;",
    "常量 const Alice, Bob;",
    "攻击者知识 intruderknowledge {Alice, Bob, hash};",
    "逆密钥 inverseKeys(sk, pk);",
    "协议 protocol Example(I, R) {",
    "角色 role I {",
    "新鲜值 fresh Ni: Nonce;",
    "发送 send_1(I, R, {Ni}pk(R));",
    "接收 recv_2(R, I, {Ni, Nr}pk(I));",
    "断言 claim(I, Secret, Ni);",
    "断言 claim(I, Nisynch);",
    "}",
    "角色 role R {",
    "变量 var Ni: Nonce;",
    "新鲜值 fresh Nr: Nonce;",
    "接收 recv_1(I, R, {Ni}pk(R));",
    "发送 send_2(R, I, {Ni, Nr}pk(I));",
    "断言 claim(R, Running, I);",
    "}",
    "}",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_protocol(tmp_path):
    path = _write_doc(tmp_path / "Demo.spdl")
    assert _lines(path) == _EXPECTED


def test_block_comment_and_plain_send(tmp_path):
    document = """/* 块注释
   跨行 */
protocol Ping {
  role A {
    fresh Na: Nonce;
    send(A, B, Na);
    claim(A, Alive);
  }
}
"""
    path = _write_doc(tmp_path / "Ping.spdl", document)
    lines = _lines(path)
    assert lines[0] == "Scyther 协议 Ping"
    assert lines[1] == "协议 protocol Ping {"
    assert lines[4] == "发送 send(A, B, Na);"
    assert lines[-1] == "}"


def test_gbk_spdl(tmp_path):
    document = _DOCUMENT.replace(
        "secret SK;",
        'secret SK;\nintruderknowledge {"全部"};',
    )
    path = tmp_path / "Demo.spdl"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Scyther 协议 Demo"
    assert "全部" in lines[4]


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.spdl": "",
        "plain.spdl": "这不是协议\n",
        "no-protocol.spdl": "usertype Secret;\nsecret SK;\n",
        "no-action.spdl": ("protocol P(I) { role I { fresh Ni: Nonce; } }\n"),
        "unknown-top.spdl": _DOCUMENT + "tactic foo;\n",
        "include.spdl": 'include "other.spdl";\n' + _DOCUMENT,
        "unknown-stmt.spdl": _DOCUMENT.replace("claim(I, Nisynch);", "compromised(I);"),
        "dup-protocol.spdl": _DOCUMENT.replace("const Alice, Bob;", "const Example;"),
        "dup-role.spdl": _DOCUMENT.replace("role R {", "role I {"),
        "dup-decl.spdl": _DOCUMENT.replace(
            "hashfunction hash;", "hashfunction Secret;"
        ),
        "missing-semi.spdl": _DOCUMENT.replace(
            "claim(R, Running, I);", "claim(R, Running, I)"
        ),
        "trailing.spdl": _DOCUMENT + "garbage\n",
        "bad-fresh.spdl": _DOCUMENT.replace("fresh Ni: Nonce;", "fresh Ni;"),
        "bad-claim.spdl": _DOCUMENT.replace("claim(I, Nisynch);", "claim(I);"),
        "empty-send.spdl": _DOCUMENT.replace("send_1(I, R, {Ni}pk(R));", "send_1();"),
        "bad-usertype.spdl": _DOCUMENT.replace("usertype Secret;", "usertype 123;"),
        "empty-role.spdl": _DOCUMENT.replace(
            "    var Ni: Nonce;\n    fresh Nr: Nonce;\n"
            "    recv_1(I, R, {Ni}pk(R));\n"
            "    send_2(R, I, {Ni, Nr}pk(I));\n"
            "    claim(R, Running, I);\n",
            "",
        ),
        "unclosed-comment.spdl": _DOCUMENT + "/* 未闭合\n",
        "unclosed-string.spdl": _DOCUMENT.replace(
            "secret SK;", 'intruderknowledge {"全部};'
        ),
        "unbalanced.spdl": _DOCUMENT.replace(
            "send_1(I, R, {Ni}pk(R));", "send_1(I, R, {Ni}pk(R);"
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.spdl")
    (folder / "3.spdl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_spdl_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.spdl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.spdl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_spdl_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.spdl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Scyther .spdl" in usage_text("0.0.0")

    bad = tmp_path / "bad.spdl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Scyther 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Scyther" in decision.stderr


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


def test_text_dialog_spdl_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.spdl")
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
    path = _write_doc(tmp_path / "Demo.SPDL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
