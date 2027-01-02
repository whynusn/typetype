"""Promela 规约 .pml 导入（ADR-1033）。

盘点：规则/约束族已认 Notation3 .n3、RIF .rif、CLIPS .clp、
Drools .drl、Prolog .prolog、MiniZinc .mzn、ASP .lp、SMT-LIB
.smt2、TPTP .tptp、TLA+ .tla、Alloy .als，唯 SPIN 模型检查
的 Promela 规约 .pml 全路不认。格式是 mtype/typedef/chan/变
量声明、proctype/init/never/ltl/inline 单元与 #define 行，
/* */ 与 // 注释，printf 处有字符串。改：严格对账顶层单元
与声明形，未知单元与无进程整份拒绝，单元抽成单个纯文本
.txt 进同一缓存与文本预览队列，只渲染不调 SPIN、不跟
#include；顶层拖放/粘贴/命令行/转发、文本对话框、文件夹
内成员都认；压缩包内成员不递归。只认 .pml。测试数据手写
同形结构（含 typedef/ltl/printf 字符串/GBK）。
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
    "mtype = { req, ack };\n"
    "chan q = [2] of { mtype, byte };\n"
    "byte count = 0;\n"
    "active proctype Sender() {\n"
    "  q!req, count;\n"
    "  q?ack, count\n"
    "}\n"
    "init { run Sender() }\n"
)
_EXPECTED = [
    "Promela 规约",
    "消息类型 mtype = { req, ack };",
    "通道 chan q = [2] of { mtype, byte };",
    "声明 byte count = 0;",
    "进程 active proctype Sender() { q!req, count; q?ack, count }",
    "初始进程 init { run Sender() }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_sender_spec(tmp_path):
    path = _write_doc(tmp_path / "sender.pml")
    assert _lines(path) == _EXPECTED


def test_typedef_ltl_inline_define_and_printf(tmp_path):
    document = (
        "#define N 3\n"
        "/* 互斥规约 */\n"
        "typedef Msg { mtype kind; byte id; };\n"
        "Msg inbox;\n"
        "bool flag[2];\n"
        "inline wait(x) { atomic { x > 0 -> x-- } }\n"
        "active [2] proctype Worker(chan reply; byte n) {\n"
        '  printf("worker %d\\n", n); // 打印编号\n'
        "  reply!n\n"
        "}\n"
        "ltl safe { [] (flag[0] -> <> !flag[0]) }\n"
        "never { do :: flag[0] && flag[1] -> break od }\n"
    )
    path = _write_doc(tmp_path / "mutex.pml", document)
    assert _lines(path) == [
        "Promela 规约",
        "定义 #define N 3",
        "类型定义 typedef Msg { mtype kind; byte id; };",
        "声明 Msg inbox;",
        "声明 bool flag[2];",
        "内联 inline wait(x) { atomic { x > 0 -> x-- } }",
        "进程 active [2] proctype Worker(chan reply; byte n) { "
        'printf("worker %d\\n", n); reply!n }',
        "时序性质 ltl safe { [] (flag[0] -> <> !flag[0]) }",
        "永不 never { do :: flag[0] && flag[1] -> break od }",
    ]


def test_gbk_pml(tmp_path):
    document = '/* 上限说明 */\nbyte cap = 4;\ninit { printf("上限") }\n'
    path = tmp_path / "demo.pml"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Promela 规约",
        "声明 byte cap = 4;",
        '初始进程 init { printf("上限") }',
    ]


def test_bad_shape_and_no_process_rejected(tmp_path):
    cases = {
        "empty.pml": "",
        "plain.pml": "这不是规约\n",
        "decl-only.pml": "byte count = 0;\n",
        "mtype-only.pml": "mtype = { req, ack };\n",
        "define-only.pml": "#define N 3\n",
        "include.pml": '#include "other.pml"\ninit { skip }\n',
        "unknown-top.pml": "FOO bar;\ninit { skip }\n",
        "proctype-no-brace.pml": "proctype P()\n",
        "proctype-bad-name.pml": "proctype 123() { skip }\n",
        "proctype-keyword-name.pml": "proctype init() { skip }\n",
        "proctype-param-no-type.pml": "proctype P(x) { skip }\n",
        "proctype-empty-body.pml": "proctype P() {}\n",
        "init-trailing-op.pml": "init { count = }\n",
        "mtype-bad-member.pml": "mtype = { req, 123 };\ninit { skip }\n",
        "mtype-empty.pml": "mtype = {};\ninit { skip }\n",
        "chan-bad-type.pml": "chan q = [2] of { 123 };\ninit { skip }\n",
        "chan-no-of.pml": "chan q = [2];\ninit { skip }\n",
        "decl-keyword-name.pml": "byte init;\ninit { skip }\n",
        "decl-trailing-comma.pml": "byte a,;\ninit { skip }\n",
        "decl-no-semi.pml": "byte count\ninit { skip }\n",
        "typedef-empty.pml": "typedef Msg {};\ninit { skip }\n",
        "typedef-bad-field.pml": "typedef Msg { 123 x; };\ninit { skip }\n",
        "ltl-empty.pml": "ltl safe {}\ninit { skip }\n",
        "inline-bad-param.pml": "inline f(123) { skip }\ninit { skip }\n",
        "unbalanced.pml": "init { skip\n",
        "stray-close.pml": "init { skip }}\n",
        "unclosed-comment.pml": "/* 未闭合\ninit { skip }\n",
        "unclosed-string.pml": 'init { printf("未闭合) }\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.pml")
    (folder / "3.pml").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_pml_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "sender.pml")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "sender.pml")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_pml_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "sender.pml")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Promela 规约 .pml" in usage_text("0.0.0")

    bad = tmp_path / "bad.pml"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Promela 规约里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Promela 规约" in decision.stderr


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


def test_text_dialog_pml_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "sender.pml")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["sender.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.PML")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
