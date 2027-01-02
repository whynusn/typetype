"""Flex .l/.lex 导入（ADR-1097）。

盘点：Bison .y/.ypp
（ADR-1096）已认，唯其配对的
GNU Flex 词法规格 .l/.lex 全
路不认。严格对账单元：定义段
选项/状态/名定义/序言代码、
规则段模式与动作；形不符整份
拒绝，词法抽成单个纯文本
.txt 进同一缓存与文本预览队
列，C 代码只标存在不执行、状
态与定义引用须已声明；顶层拖
放/粘贴/命令行/转发、文本对
话框、文件夹内成员都认；压缩
包内成员不递归。测试数据手写
同形结构（含注释/GBK）。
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
#include "calc.tab.h"
%}
%option noyywrap nounput noinput
%option outfile="lex.yy.c"
%x COMMENT
DIGIT [0-9]
ID [a-zA-Z_][a-zA-Z0-9_]*
%%
{DIGIT}+ { yylval.ival = atoi(yytext); return NUM; }
"if" { return IF; }
{ID} { return ID; }
"+"|"-" { return yytext[0]; }
[ \\t\\n]+ ;
"/*" { BEGIN(COMMENT); }
<COMMENT>"*/" { BEGIN(INITIAL); }
<COMMENT>.|\\n ;
. { return yytext[0]; }
%%
int main(void) { return yylex(); }
"""
_EXPECTED = [
    "Flex 词法 calc",
    "序言代码 { C 代码 }",
    "选项 %option noyywrap nounput noinput",
    '选项 %option outfile="lex.yy.c"',
    "独占状态 %x COMMENT",
    "定义 DIGIT [0-9]",
    "定义 ID [a-zA-Z_][a-zA-Z0-9_]*",
    "规则 {DIGIT}+ { C 代码 }",
    '规则 "if" { C 代码 }',
    "规则 {ID} { C 代码 }",
    '规则 "+"|"-" { C 代码 }',
    "规则 [ \\t\\n]+ { C 代码 }",
    '规则 "/*" { C 代码 }',
    '规则 <COMMENT>"*/" { C 代码 }',
    "规则 <COMMENT>.|\\n { C 代码 }",
    "规则 . { C 代码 }",
    "尾声代码 { C 代码 }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_scanner(tmp_path):
    path = _write_doc(tmp_path / "calc.l")
    assert _lines(path) == _EXPECTED


def test_states_pipe_eof_and_multiline_action(tmp_path):
    document = (
        "%option yylineno stack\n"
        "%s INSTRING\n"
        "WS [ \\t]+\n"
        "%%\n"
        "^[ ]+ |\n"
        "{WS} { /* 跳过空白\n"
        '   含 { 花括号 } 与 "引号" */ }\n'
        '<INSTRING,INITIAL>\\" { BEGIN(INITIAL); }\n'
        "<<EOF>> { return 0; }\n"
        "<*>\\n { return NL; }\n"
    )
    path = _write_doc(tmp_path / "full.lex", document)
    lines = _lines(path)
    assert lines[0] == "Flex 词法 full"
    assert "选项 %option yylineno stack" in lines
    assert "包含状态 %s INSTRING" in lines
    assert "规则 ^[ ]+ |" in lines
    assert "规则 {WS} { C 代码 }" in lines
    assert "规则 <<EOF>> { C 代码 }" in lines
    assert "规则 <*>\\n { C 代码 }" in lines


def test_gbk_flex(tmp_path):
    document = _DOCUMENT.replace("%{\n", "%{\n/* 计算器词法 */\n")
    path = tmp_path / "calc.l"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Flex 词法 calc"
    assert lines[-1] == "尾声代码 { C 代码 }"


_HEAD = "DIGIT [0-9]\n%%\n"
_RULE = "a { return 1; }\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.l": "",
        "comment-only.l": "/* 只有注释 */\n",
        "plain.l": "这不是词法\n",
        "no-sep.l": _HEAD.replace("%%\n", "") + _RULE,
        "three-sep.l": _HEAD + _RULE + "%%\n%%\n",
        "no-rule.l": _HEAD,
        "unknown-option.l": "%option frobnicate\n" + _HEAD + _RULE,
        "dup-option.l": "%option noyywrap\n%option noyywrap\n" + _HEAD + _RULE,
        "option-no-value.l": "%option outfile\n" + _HEAD + _RULE,
        "unknown-directive.l": "%class Lexer\n" + _HEAD + _RULE,
        "dup-state.l": "%x A\n%s A\n" + _HEAD + _RULE,
        "initial-state.l": "%x INITIAL\n" + _HEAD + _RULE,
        "dup-def.l": "DIGIT [0-9]\n" + _HEAD + _RULE,
        "undef-def.l": _HEAD + "{NOPE} { return 1; }\n",
        "forward-def.l": "A {B}\nB x\n%%\n" + _RULE,
        "undef-state.l": _HEAD + "<NOPE>a { return 1; }\n",
        "undef-begin.l": _HEAD + "a { BEGIN(NOPE); }\n",
        "no-action.l": _HEAD + "abc\n",
        "pipe-last.l": _HEAD + "a |\n",
        "unclosed-class.l": _HEAD + "[a-z { return 1; }\n",
        "unclosed-quote.l": _HEAD + '"abc { return 1; }\n',
        "unclosed-group.l": _HEAD + "(ab { return 1; }\n",
        "bad-range.l": _HEAD + "[z-a] { return 1; }\n",
        "bad-repeat.l": _HEAD + "a{3,1} { return 1; }\n",
        "double-repeat.l": _HEAD + "a** { return 1; }\n",
        "unclosed-action.l": _HEAD + "a { oops( ;\n",
        "unclosed-prologue.l": "%{\nint x;\n" + _HEAD + _RULE,
        "action-junk.l": _HEAD + "a { return 1; } junk\n",
        "stray-def.l": "hello\n" + _HEAD + _RULE,
        "bad-posix.l": _HEAD + "[[:word:]] { return 1; }\n",
        "bison-style.l": "%token A\n%%\na { return 1; }\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.l")
    (folder / "3.lex").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_flex_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "calc.l")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "calc.l")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_flex_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "calc.lex")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Flex .l/.lex" in usage_text("0.0.0")

    bad = tmp_path / "bad.l"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Flex里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Flex" in decision.stderr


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


def test_text_dialog_flex_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "calc.l")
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
    path = _write_doc(tmp_path / "calc.L")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
