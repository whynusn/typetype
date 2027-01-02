"""Pegen .gram 导入（ADR-1114）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/ocamllex/Jison/
Coco/R/SableCC/LALRPOP/
BNFC/SDF3/Rascal/Alex/
JJTree/Lezer/Lemon 等，唯
CPython 的 pegen PEG 文法
.gram 全路不认。严格对账
单元：小写规则名 [返回类
型] [(memo)] : 分支序列
（| 分隔、首分支可另起一
行以 | 开头；条目含规则/
大写记号引用、'字面量'、
命名 a=条目/a[类型]=条
目、( 分组 )、[ 可选 ]、
量词 ?/*/+、分隔收集
','.条目+、&/! 前瞻、
&& 急切、~ 截断，分支尾
可选 { 动作 }）、
@header/@subheader/
@trailer 代码串、
@include 相对 .gram 路
径；形不符整份拒绝，文法
抽成单个纯文本 .txt 进同
一缓存与文本预览队列，动
作与元指令代码只标存在不
渲染、不执行、不跟随
@include；顶层拖放/粘贴/
命令行/转发、文本对话框、
文件夹内成员都认；压缩包
内成员不递归。测试数据手
写同形结构（含注释/GBK）。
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


_DOCUMENT = """# 计算器文法
file[mod_ty]: a=[statements] ENDMARKER { make_module(a) }
statements[stmt_seq*]: statement+
statement[stmt_ty] (memo):
    | assignment
    | e=expression NEWLINE { Expr(e) }
assignment: target '=' ~ expression NEWLINE
expression: term (('+' | '-') term)*
term: NUMBER | NAME | '(' expression ')'
target: NAME !'.'
"""
_EXPECTED = [
    "Pegen 文法 calc",
    "规则 file[mod_ty]: a=[statements] ENDMARKER（动作）",
    "规则 statements[stmt_seq*]: statement+",
    "规则 statement[stmt_ty] (memo): assignment | e=expression NEWLINE（动作）",
    "规则 assignment: target '=' ~ expression NEWLINE",
    "规则 expression: term (('+' | '-') term)*",
    "规则 term: NUMBER | NAME | '(' expression ')'",
    "规则 target: NAME !'.'",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "calc.gram")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "@header '''\n"
        '#include "calc.h"\n'
        "static int depth = 0;\n"
        "'''\n"
        "@subheader 'from calc import Node'\n"
        "@include 'invalid.gram'\n"
        "@include 'sub/extra.gram'\n"
        "start[frozenset[str]]: a=','.NAME+ &&'end' &lookahead { {a} }\n"
        "lookahead: 'x'? 'y'* [ 'z' ]\n"
        "typed: a[asdl_expr_seq*]=','.expression+ { a }\n"
        "expression: NAME\n"
        "@trailer '''\n"
        "void *parse(void) { return NULL; }\n"
        "'''\n"
    )
    path = _write_doc(tmp_path / "full.gram", document)
    lines = _lines(path)
    assert lines[0] == "Pegen 文法 full"
    assert "头部代码" in lines
    assert "子头部代码" in lines
    assert "包含文法 invalid.gram" in lines
    assert "包含文法 sub/extra.gram" in lines
    assert "规则 start[frozenset[str]]: a=','.NAME+ &&'end' &lookahead（动作）" in lines
    assert "规则 lookahead: 'x'? 'y'* ['z']" in lines
    assert "规则 typed: a[asdl_expr_seq*]=','.expression+（动作）" in lines
    assert lines[-1] == "尾部代码"


def test_minimal_grammar(tmp_path):
    document = "start: NAME ENDMARKER\n"
    path = _write_doc(tmp_path / "bare.gram", document)
    assert _lines(path) == [
        "Pegen 文法 bare",
        "规则 start: NAME ENDMARKER",
    ]


def test_gbk_pegen(tmp_path):
    document = _DOCUMENT.replace("# 计算器文法", "# 计算器文法（全部）")
    path = tmp_path / "calc.gram"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Pegen 文法 calc"
    assert lines[-1] == _EXPECTED[-1]


_RULE = "start: NAME\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.gram": "",
        "comments-only.gram": "# 只有注释\n",
        "prose.gram": "这不是 文法\nhello world\n",
        "no-rule.gram": "@header 'x'\n",
        "upper-head.gram": "START: NAME\n",
        "mixed-head.gram": "Start: NAME\n",
        "missing-colon.gram": "start NAME\n",
        "empty-alt.gram": "start:\n",
        "trailing-bar.gram": "start: NAME |\n",
        "leading-bar-only.gram": "start:\n    |\n",
        "dup-rule.gram": _RULE + _RULE,
        "dup-var.gram": "start: a=NAME a=NUMBER\n",
        "dup-meta.gram": "@header 'x'\n@header 'y'\n" + _RULE,
        "empty-meta.gram": "@header ''\n" + _RULE,
        "unknown-meta.gram": "@bytecode 'x'\n" + _RULE,
        "dup-include.gram": "@include 'a.gram'\n@include 'a.gram'\n" + _RULE,
        "include-abs.gram": "@include '/tmp/a.gram'\n" + _RULE,
        "include-parent.gram": "@include '../a.gram'\n" + _RULE,
        "include-suffix.gram": "@include 'a.txt'\n" + _RULE,
        "bad-flag.gram": "start (loop): NAME\n",
        "empty-type.gram": "start[]: NAME\n",
        "bad-type.gram": "start[int;]: NAME\n",
        "empty-literal.gram": "start: ''\n",
        "gather-no-plus.gram": "start: ','.NAME\n",
        "cut-only.gram": "start: ~\n",
        "action-only.gram": "start: { x }\n",
        "empty-action.gram": "start: NAME { }\n",
        "after-action.gram": "start: NAME { x } NUMBER\n",
        "unclosed-group.gram": "start: (NAME\n",
        "unclosed-optional.gram": "start: [NAME\n",
        "unclosed-action.gram": "start: NAME { x\n",
        "unclosed-string.gram": "start: 'abc\n",
        "unclosed-meta.gram": "@header '''\nx\n" + _RULE,
        "trailing.gram": _RULE + "extra\n",
        "lemon-style.gram": "input ::= expr.\n",
        "bison-style.gram": "%token PLUS\n%%\nexpr: NUMBER;\n",
        "mixed-ref.gram": "start: Foo\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.gram")
    (folder / "3.gram").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_pegen_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "calc.gram")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "calc.gram")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_pegen_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "calc.gram")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Pegen .gram" in usage_text("0.0.0")

    bad = tmp_path / "bad.gram"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Pegen里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Pegen" in decision.stderr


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


def test_text_dialog_pegen_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "calc.gram")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr "
        "*.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc "
        "*.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 "
        "*.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl "
        "*.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne "
        "*.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex "
        "*.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll "
        "*.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt "
        "*.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["calc.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "calc.GRAM")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
