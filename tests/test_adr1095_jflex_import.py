"""JFlex .flex/.jflex 导入（ADR-1095）。

盘点：CUP .cup（ADR-1094）已
认，唯其配套扫描器 JFlex 的词
法规格 .flex/.jflex 全路不认。
严格对账单元：用户代码段、选
项与状态/宏声明、代码块、词
法规则；形不符整份拒绝，词法
规格抽成单个纯文本 .txt 进同
一缓存与文本预览队列，Java
代码只标存在不执行、规则引用
状态与正则引用宏须已声明；顶
层拖放/粘贴/命令行/转发、文
本对话框、文件夹内成员都认；
压缩包内成员不递归。测试数据
手写同形结构（含注释/GBK）。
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


_DOCUMENT = """package calc;
import java_cup.runtime.*;
%%
%class Lexer
%unicode
%cup
%line
%column
%{
  StringBuffer string = new StringBuffer();
%}
LineTerminator = \\r|\\n|\\r\\n
WhiteSpace = {LineTerminator} | [ \\t\\f]
Digit = [0-9]
%xstate COMMENT
%%
<YYINITIAL> {
  "if" { return symbol(sym.IF); }
}
<YYINITIAL> {Digit}+ { return symbol(sym.NUMBER); }
<YYINITIAL> "+" { return symbol(sym.PLUS); }
"/*" { yybegin(COMMENT); }
<COMMENT> "*/" { yybegin(YYINITIAL); }
<COMMENT> [^] { }
{WhiteSpace} { }
[^] { throw new Error("非法字符"); }
"""
_EXPECTED = [
    "JFlex 词法 lexer",
    "用户代码 { Java 代码 }",
    "选项 %class Lexer",
    "选项 %unicode",
    "选项 %cup",
    "选项 %line",
    "选项 %column",
    "类代码 { Java 代码 }",
    "宏 LineTerminator = \\r|\\n|\\r\\n",
    "宏 WhiteSpace = {LineTerminator} | [ \\t\\f]",
    "宏 Digit = [0-9]",
    "独占状态: COMMENT",
    '规则 <YYINITIAL> "if" { Java 代码 }',
    "规则 <YYINITIAL> {Digit}+ { Java 代码 }",
    '规则 <YYINITIAL> "+" { Java 代码 }',
    '规则 "/*" { Java 代码 }',
    '规则 <COMMENT> "*/" { Java 代码 }',
    "规则 <COMMENT> [^] { Java 代码 }",
    "规则 {WhiteSpace} { Java 代码 }",
    "规则 [^] { Java 代码 }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_lexer(tmp_path):
    path = _write_doc(tmp_path / "lexer.flex")
    assert _lines(path) == _EXPECTED


def test_options_code_blocks_eof_and_context(tmp_path):
    document = (
        "%%\n"
        "%public\n"
        "%final\n"
        "%extends BaseLexer\n"
        "%implements Scanner, java.io.Closeable\n"
        "%type java_cup.runtime.Symbol\n"
        "%function nextToken\n"
        "%buffer 4096\n"
        "%state STRING, CHAR\n"
        "%init{\n  init();\n%init}\n"
        "%eofval{\n  return symbol(sym.EOF);\n%eofval}\n"
        "Id = [a-zA-Z_][a-zA-Z0-9_]*\n"
        "%%\n"
        '<*> {Id}/"(" { return symbol(sym.CALL); }\n'
        '^"#"[^\\n]* { }\n'
        "<<EOF>> { return symbol(sym.EOF); }\n"
        "<STRING> <<EOF>> { throw new Error(); }\n"
    )
    path = _write_doc(tmp_path / "full.jflex", document)
    lines = _lines(path)
    assert lines[0] == "JFlex 词法 full"
    assert "选项 %implements Scanner, java.io.Closeable" in lines
    assert "选项 %type java_cup.runtime.Symbol" in lines
    assert "状态: STRING, CHAR" in lines
    assert "初始化代码 { Java 代码 }" in lines
    assert "文件结束值代码 { Java 代码 }" in lines
    assert '规则 <*> {Id}/"(" { Java 代码 }' in lines
    assert "规则 <<EOF>> { Java 代码 }" in lines
    assert "规则 <STRING> <<EOF>> { Java 代码 }" in lines


def test_gbk_jflex(tmp_path):
    document = _DOCUMENT.replace("package calc;", "// 计算器词法\npackage calc;")
    path = tmp_path / "lexer.flex"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "JFlex 词法 lexer"
    assert lines[-1].startswith("规则 [^]")


_HEAD = "%%\n%class L\n%%\n"
_RULE = '"a" { }\n'


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.flex": "",
        "comment-only.flex": "// 只有注释\n",
        "plain.flex": "这不是词法\n",
        "one-sep.flex": "%%\n" + _RULE,
        "three-sep.flex": _HEAD + "%%\n" + _RULE,
        "no-rule.flex": _HEAD,
        "unknown-option.flex": "%%\n%option foo\n%%\n" + _RULE,
        "dup-class.flex": "%%\n%class A\n%class B\n%%\n" + _RULE,
        "dup-flag.flex": "%%\n%unicode\n%unicode\n%%\n" + _RULE,
        "flag-with-arg.flex": "%%\n%unicode yes\n%%\n" + _RULE,
        "class-keyword.flex": "%%\n%class class\n%%\n" + _RULE,
        "dup-state.flex": "%%\n%state A\n%xstate A\n%%\n" + _RULE,
        "redeclare-yyinitial.flex": "%%\n%state YYINITIAL\n%%\n" + _RULE,
        "rule-undeclared-state.flex": _HEAD + "<NOPE> " + _RULE,
        "rule-dup-state.flex": "%%\n%state A\n%%\n<A, A> " + _RULE,
        "dup-macro.flex": "%%\nA = a\nA = b\n%%\n" + _RULE,
        "macro-forward-ref.flex": "%%\nA = {B}\nB = b\n%%\n" + _RULE,
        "macro-undeclared.flex": _HEAD + "{Nope} { }\n",
        "macro-empty.flex": "%%\nA =\n%%\n" + _RULE,
        "bad-regex-alt.flex": _HEAD + "a| { }\n",
        "bad-regex-paren.flex": _HEAD + "(a { }\n",
        "bad-regex-class.flex": _HEAD + "[a- { }\n",
        "bad-regex-repeat.flex": _HEAD + "a{3,2} { }\n",
        "bad-regex-double-postfix.flex": _HEAD + "a** { }\n",
        "bad-regex-string.flex": _HEAD + '"abc { }\n',
        "two-context.flex": _HEAD + "a/b/c { }\n",
        "no-action.flex": _HEAD + '"a"\n',
        "unclosed-action.flex": _HEAD + '"a" { oops();\n',
        "unclosed-code-block.flex": "%%\n%{\n  int x;\n%%\n" + _RULE,
        "init-dup.flex": "%%\n%init{\n%init}\n%init{\n%init}\n%%\n" + _RULE,
        "stray-decl.flex": "%%\nhello world\n%%\n" + _RULE,
        "trailing-junk.flex": _HEAD + _RULE + "@\n",
        "cup-style.flex": "terminal A;\nnon terminal s;\ns ::= A;\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.flex")
    (folder / "3.jflex").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_jflex_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "lexer.flex")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "lexer.flex")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_jflex_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "lexer.jflex")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "JFlex .flex/.jflex" in usage_text("0.0.0")

    bad = tmp_path / "bad.flex"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "JFlex里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个JFlex" in decision.stderr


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


def test_text_dialog_jflex_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "lexer.flex")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["lexer.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "lexer.FLEX")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
