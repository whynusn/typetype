"""Jison .jison 导入（ADR-1103）。

盘点：Bison .y/.ypp（ADR-1096）
与 Flex .l/.lex（ADR-1097）已
认，唯 JavaScript 版 Bison 的
Jison 文法规格 .jison 全路不
认。严格对账单元：声明段可选
%{ 序言代码 %}、%lex … /lex
词法块（宏定义/%options/%s/%x
状态、%%、模式 动作规则）、
%left/%right/%nonassoc 优先
级、%start 起始符号、%ebnf
开关，%% 后规则段（名 : 备选
| 备选 ;、%prec、{ 动作 }），
可选 %% 尾部代码；形不符整份
拒绝，文法抽成单个纯文本
.txt 进同一缓存与文本预览队
列，代码只标存在不执行；顶层
拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；压
缩包内成员不递归。测试数据手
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


_DOCUMENT = """/* 计算器 */
%lex
%%
\\s+                   /* skip whitespace */
[0-9]+("."[0-9]+)?\\b  return 'NUMBER';
"+"                   return '+';
"-"                   return '-';
<<EOF>>               return 'EOF';
/lex
%left '+' '-'
%left UMINUS
%start expressions
%% /* language grammar */
expressions
    : e EOF
        { return $1; }
    ;
e
    : e '+' e
        {$$ = $1+$3;}
    | '-' e %prec UMINUS
        {$$ = -$2;}
    | NUMBER
        {$$ = Number(yytext);}
    ;
"""
_EXPECTED = [
    "Jison 文法 calculator",
    "词法规则 \\s+ { 代码 }",
    '词法规则 [0-9]+("."[0-9]+)?\\b { 代码 }',
    '词法规则 "+" { 代码 }',
    '词法规则 "-" { 代码 }',
    "词法规则 <<EOF>> { 代码 }",
    "优先级 %left '+' '-'",
    "优先级 %left UMINUS",
    "起始符号 %start expressions",
    "规则 expressions: e EOF { 代码 }",
    "规则 e: e '+' e { 代码 } | '-' e %prec UMINUS { 代码 } | NUMBER { 代码 }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_calculator(tmp_path):
    path = _write_doc(tmp_path / "calculator.jison")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "%{\nfunction helper() { return 1; }\n%}\n"
        "%lex\n"
        "%options flex\n"
        "%x string\n"
        "digit [0-9]\n"
        "%%\n"
        "{digit}+ return 'NUM';\n"
        '["] this.begin("string");\n'
        '<string>[^"\\n]* return "STRING";\n'
        "<string><<EOF>> return 'EOF_IN_STRING';\n"
        '<string>[\\"] this.popState();\n'
        ". return 'INVALID';\n"
        "/lex\n"
        "%ebnf\n"
        "%right '^'\n"
        "%nonassoc '<'\n"
        "%start prog\n"
        "%%\n"
        "prog: item* EOF { return $1; } ;\n"
        "item: NUM | STRING | '(' item ')' | ;\n"
        "%%\n"
        "exports.parser = parser;\n"
    )
    path = _write_doc(tmp_path / "full.jison", document)
    lines = _lines(path)
    assert lines[0] == "Jison 文法 full"
    assert "序言代码 { 代码 }" in lines
    assert "词法选项 %options flex" in lines
    assert "独占状态 %x string" in lines
    assert "词法定义 digit [0-9]" in lines
    assert "词法规则 {digit}+ { 代码 }" in lines
    assert '词法规则 <string>[^"\\n]* { 代码 }' in lines
    assert "词法规则 <string><<EOF>> { 代码 }" in lines
    assert "EBNF 模式 %ebnf" in lines
    assert "优先级 %right '^'" in lines
    assert "优先级 %nonassoc '<'" in lines
    assert "规则 prog: item* EOF { 代码 }" in lines
    assert "规则 item: NUM | STRING | '(' item ')' | （空）" in lines
    assert lines[-1] == "尾部代码 { 代码 }"


def test_no_lex_no_start(tmp_path):
    document = "%%\ns: A B { $$ = $1; } ;\n"
    path = _write_doc(tmp_path / "bare.jison", document)
    assert _lines(path) == [
        "Jison 文法 bare",
        "规则 s: A B { 代码 }",
    ]


def test_gbk_jison(tmp_path):
    document = _DOCUMENT.replace("/* 计算器 */", "/* 计算器文法 */")
    path = tmp_path / "calculator.jison"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Jison 文法 calculator"
    assert lines[-1] == _EXPECTED[-1]


_GOOD = "%%\ns: A ;\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.jison": "",
        "comments-only.jison": "/* 只有注释 */\n",
        "prose.jison": "这不是 文法\nhello world\n",
        "no-separator.jison": "s: A ;\n",
        "no-rules.jison": "%start s\n%%\n",
        "prologue-empty.jison": "%{\n%}\n" + _GOOD,
        "prologue-unclosed.jison": "%{\nvar x;\n" + _GOOD,
        "unknown-directive.jison": "%token A\n" + _GOOD,
        "start-dup.jison": "%start s\n%start s\n" + _GOOD,
        "start-undefined.jison": "%start missing\n" + _GOOD,
        "start-string.jison": "%start 's'\n" + _GOOD,
        "ebnf-dup.jison": "%ebnf\n%ebnf\n" + _GOOD,
        "prec-dup-symbol.jison": "%left '+'\n%right '+'\n" + _GOOD,
        "prec-no-symbol.jison": "%left\n" + _GOOD,
        "rule-dup.jison": "%%\ns: A ;\ns: B ;\n",
        "rule-no-colon.jison": "%%\ns A ;\n",
        "rule-no-semi.jison": "%%\ns: A\n",
        "action-empty.jison": "%%\ns: A { } ;\n",
        "action-unclosed.jison": "%%\ns: A { $$ = $1; ;\n",
        "prec-undeclared.jison": "%%\ns: '-' s %prec UMINUS ;\n",
        "prec-first.jison": "%left UMINUS\n%%\ns: %prec UMINUS A ;\n",
        "ebnf-suffix-without-ebnf.jison": "%%\ns: A* ;\n",
        "ebnf-group-without-ebnf.jison": "%%\ns: ( A | B ) ;\n",
        "empty-string-symbol.jison": "%%\ns: '' ;\n",
        "epilogue-empty.jison": _GOOD + "%%\n",
        "lex-unclosed.jison": "%lex\n%%\n[0-9]+ return 'NUM';\n" + _GOOD,
        "lex-no-separator.jison": "%lex\n[0-9]+ return 'NUM';\n/lex\n" + _GOOD,
        "lex-no-rules.jison": "%lex\n%%\n/lex\n" + _GOOD,
        "lex-dup.jison": (
            "%lex\n%%\na return 'A';\n/lex\n%lex\n%%\nb return 'B';\n/lex\n" + _GOOD
        ),
        "lex-macro-dup.jison": (
            "%lex\ndigit [0-9]\ndigit [0-9]\n%%\n{digit}+ return 'NUM';\n/lex\n" + _GOOD
        ),
        "lex-macro-undefined.jison": "%lex\n%%\n{digit}+ return 'NUM';\n/lex\n" + _GOOD,
        "lex-state-undefined.jison": (
            "%lex\n%%\n<string>a return 'A';\n/lex\n" + _GOOD
        ),
        "lex-state-dup.jison": "%lex\n%x s\n%s s\n%%\na return 'A';\n/lex\n" + _GOOD,
        "lex-pattern-unclosed-class.jison": "%lex\n%%\n[0-9+ return 'NUM';\n/lex\n"
        + _GOOD,
        "bison-style.jison": "%token NUM\n%%\ns: NUM ;\n%%\nint main() {}\n",
        "menhir-style.jison": "%token <int> NUM\n%%\ns: NUM { $1 }\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.jison")
    (folder / "3.jison").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_jison_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "calculator.jison")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "calculator.jison")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_jison_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "calculator.jison")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Jison .jison" in usage_text("0.0.0")

    bad = tmp_path / "bad.jison"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Jison里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Jison" in decision.stderr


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


def test_text_dialog_jison_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "calculator.jison")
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
        "*.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["calculator.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "calculator.JISON")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
