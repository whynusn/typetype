"""Bison .y/.ypp 导入（ADR-1096）。

盘点：JFlex .flex/.jflex
（ADR-1095）已认，唯 GNU
Bison 文法 .y/.ypp 全路不认。
严格对账单元：声明段指令、
序言/联合体/代码块、规则段
备选与动作；形不符整份拒绝，
文法抽成单个纯文本 .txt 进同
一缓存与文本预览队列，C 代
码只标存在不执行、右部符号
与别名须已声明；顶层拖放/粘
贴/命令行/转发、文本对话
框、文件夹内成员都认；压缩
包内成员不递归。测试数据手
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


_DOCUMENT = """%{
#include <stdio.h>
int yylex(void);
%}
%require "3.2"
%define api.value.type union
%token <ival> NUM "number"
%token IF "if"
%type <ival> expr term
%left '+' '-'
%left '*'
%nonassoc UMINUS
%start expr
%%
expr: expr '+' term { $$ = $1 + $3; }
    | term
    ;
term: NUM
    | "if" expr
    | '-' term %prec UMINUS
    | %empty
    ;
%%
int main(void) { return yyparse(); }
"""
_EXPECTED = [
    "Bison 文法 calc",
    "序言代码 { C 代码 }",
    '选项 %require "3.2"',
    "定义 %define api.value.type union",
    '记号 %token <ival> NUM "number"',
    '记号 %token IF "if"',
    "类型 %type <ival> expr term",
    "优先级 %left '+' '-'",
    "优先级 %left '*'",
    "优先级 %nonassoc UMINUS",
    "起始符号 %start expr",
    "规则 expr: expr '+' term { C 代码 } | term",
    "规则 term: NUM | \"if\" expr | '-' term %prec UMINUS | %empty",
    "尾声代码 { C 代码 }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "calc.y")
    assert _lines(path) == _EXPECTED


def test_options_code_and_named_refs(tmp_path):
    document = (
        '%language "C++"\n'
        "%define api.token.prefix {TOK_}\n"
        "%code requires { #include <string> }\n"
        "%union { int ival; char *sval; }\n"
        "%token <sval> ID\n"
        "%nterm program\n"
        "%destructor { free($$); } <sval>\n"
        '%printer { fprintf(yyo, "%s", $$); } ID\n'
        "%expect 0\n"
        "%locations\n"
        "%%\n"
        "program: ID[name] { use($name); }\n"
        "       | program ID\n"
        "       ;\n"
    )
    path = _write_doc(tmp_path / "full.ypp", document)
    lines = _lines(path)
    assert lines[0] == "Bison 文法 full"
    assert '选项 %language "C++"' in lines
    assert "定义 %define api.token.prefix { C 代码 }" in lines
    assert "代码 %code requires { C 代码 }" in lines
    assert "联合体 %union { C 代码 }" in lines
    assert "非终结符 %nterm program" in lines
    assert "析构器 %destructor { C 代码 } <sval>" in lines
    assert "打印器 %printer { C 代码 } ID" in lines
    assert "规则 program: ID[name] { C 代码 } | program ID" in lines


def test_gbk_bison(tmp_path):
    document = _DOCUMENT.replace("%{\n", "%{\n/* 计算器文法 */\n")
    path = tmp_path / "calc.y"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Bison 文法 calc"
    assert lines[-1] == "尾声代码 { C 代码 }"


_HEAD = "%token A\n%%\n"
_RULE = "s: A ;\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.y": "",
        "comment-only.y": "/* 只有注释 */\n",
        "plain.y": "这不是文法\n",
        "no-sep.y": "%token A\n" + _RULE,
        "three-sep.y": _HEAD + _RULE + "%%\n%%\n",
        "no-rule.y": _HEAD,
        "unknown-directive.y": "%option foo\n" + _HEAD + _RULE,
        "dup-token.y": "%token A A\n%%\n" + _RULE,
        "dup-alias.y": '%token A "a"\n%token B "a"\n%%\n' + _RULE,
        "token-lhs.y": _HEAD + "A: A ;\n",
        "undeclared-rhs.y": _HEAD + "s: NOPE ;\n",
        "undeclared-string.y": _HEAD + 's: "nope" ;\n',
        "bad-start.y": "%token A\n%start NOPE\n%%\n" + _RULE,
        "dup-start.y": "%token A\n%start s\n%start s\n%%\n" + _RULE,
        "prec-nonterminal.y": _HEAD + "s: A %prec s ;\n",
        "dup-prec.y": _HEAD + "s: A %prec A %prec A ;\n",
        "empty-with-symbol.y": _HEAD + "s: %empty A ;\n",
        "dup-ref.y": _HEAD + "s: A[x] A[x] ;\n",
        "dup-precedence.y": "%token A\n%left A\n%right A\n%%\n" + _RULE,
        "type-undeclared.y": "%token A\n%type <i> NOPE\n%%\n" + _RULE,
        "unclosed-action.y": _HEAD + "s: A { oops( ;\n",
        "unclosed-prologue.y": "%{\nint x;\n" + _HEAD + _RULE,
        "unclosed-string.y": '%token A "a\n%%\n' + _RULE,
        "missing-semi.y": _HEAD + "s: A\n",
        "missing-colon.y": _HEAD + "s A ;\n",
        "stray-decl.y": "hello\n" + _HEAD + _RULE,
        "trailing-junk.y": _HEAD + _RULE + "@\n",
        "dup-union.y": "%union { int a; }\n%union { int b; }\n" + _HEAD + _RULE,
        "expect-no-number.y": "%expect\n" + _HEAD + _RULE,
        "jflex-style.y": '%%\n%class L\n%%\n"a" { }\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.y")
    (folder / "3.ypp").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_bison_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "calc.y")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "calc.y")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_bison_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "calc.ypp")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Bison .y/.ypp" in usage_text("0.0.0")

    bad = tmp_path / "bad.y"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Bison里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Bison" in decision.stderr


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


def test_text_dialog_bison_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "calc.y")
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
        "*.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["calc.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "calc.Y")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
