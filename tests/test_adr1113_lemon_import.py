"""Lemon .lemon 导入（ADR-1113）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/ocamllex/Jison/
Coco/R/SableCC/LALRPOP/
BNFC/SDF3/Rascal/Alex/
JJTree/Lezer 等，唯 SQLite
的 Lemon LALR 文法 .lemon
全路不认。严格对账单元：
小写非终结符 [(标签)] ::=
符号序列 . 规则（右部可空、
句点后 [记号] 优先级覆盖与
{ C 动作 }）、%name/
%token_prefix/%start_symbol/
%stack_size 单参、%left/
%right/%nonassoc 结合性、
%fallback 记号回退、
%wildcard 通配记号、
%token_class 记号类、%type/
%destructor、%token_type/
%default_type/%extra_argument/
%extra_context 类型块、
%include/%code 与处理代码
块、%ifdef/%ifndef/%else/
%endif 条件编译；形不符整
份拒绝，文法抽成单个纯文
本 .txt 进同一缓存与文本
预览队列，C 代码只标存在
不渲染、不执行；顶层拖放/
粘贴/命令行/转发、文本对
话框、文件夹内成员都认；
压缩包内成员不递归。测试
数据手写同形结构（含注释/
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


_DOCUMENT = """/* 计算器文法 */
%name Calc
%token_prefix TK_
%left PLUS MINUS.
%left STAR SLASH.
%right UMINUS.
input ::= expr.
expr(A) ::= expr(B) PLUS expr(C). { A = B + C; }
expr(A) ::= MINUS expr(B). [UMINUS] { A = -B; }
expr(A) ::= NUMBER(B). { A = atoi(B); }
"""
_EXPECTED = [
    "Lemon 文法 calc",
    "解析器名 Calc",
    "记号前缀 TK_",
    "左结合 PLUS MINUS",
    "左结合 STAR SLASH",
    "右结合 UMINUS",
    "规则 input ::= expr .",
    "规则 expr(A) ::= expr(B) PLUS expr(C) .（动作）",
    "规则 expr(A) ::= MINUS expr(B) . [UMINUS]（动作）",
    "规则 expr(A) ::= NUMBER(B) .（动作）",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "calc.lemon")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "%include {\n"
        '#include "calc.h"\n'
        "static int depth = 0; /* } 注释内花括号 */\n"
        'static const char *brace = "}";\n'
        "}\n"
        "%token_type {Token}\n"
        "%default_type {Token}\n"
        "%extra_argument {sqlite3 *db}\n"
        "%extra_context {int depth}\n"
        "%start_symbol input\n"
        "%stack_size 100\n"
        "%nonassoc EQ NE.\n"
        "%fallback ID INDEXED JOIN_KW.\n"
        "%wildcard ANY.\n"
        "%token_class id ID|INDEXED.\n"
        "%type expr {int}\n"
        "%destructor expr { free($$); }\n"
        "%default_destructor { cleanup($$); }\n"
        "%token_destructor { token_cleanup($$); }\n"
        "%parse_accept { done(); }\n"
        "%parse_failure { failed(); }\n"
        "%syntax_error { report(); }\n"
        "%stack_overflow { overflow(); }\n"
        "%ifdef WITH_EXTRA\n"
        "input ::= cmdlist.\n"
        "%else\n"
        "input ::= expr.\n"
        "%endif\n"
        "cmdlist ::= cmdlist SEMI expr.\n"
        "cmdlist ::= .\n"
        "expr ::= id.\n"
        "%code { int helper(void) { return 1; } }\n"
    )
    path = _write_doc(tmp_path / "full.lemon", document)
    lines = _lines(path)
    assert lines[0] == "Lemon 文法 full"
    assert "包含代码" in lines
    assert "记号类型 {Token}" in lines
    assert "默认类型 {Token}" in lines
    assert "额外参数 {sqlite3 *db}" in lines
    assert "额外上下文 {int depth}" in lines
    assert "起始符号 input" in lines
    assert "栈大小 100" in lines
    assert "无结合 EQ NE" in lines
    assert "记号回退 INDEXED, JOIN_KW → ID" in lines
    assert "通配记号 ANY" in lines
    assert "记号类 id: ID | INDEXED" in lines
    assert "类型 expr {int}" in lines
    assert "析构器 expr 代码" in lines
    assert "默认析构代码" in lines
    assert "记号析构代码" in lines
    assert "接受处理代码" in lines
    assert "失败处理代码" in lines
    assert "语法错误处理代码" in lines
    assert "栈溢出处理代码" in lines
    assert "条件编译 %ifdef WITH_EXTRA" in lines
    assert "条件编译 %else" in lines
    assert "条件编译 %endif" in lines
    assert "规则 input ::= cmdlist ." in lines
    assert "规则 cmdlist ::= ." in lines
    assert "规则 expr ::= id ." in lines
    assert lines[-1] == "附加代码"


def test_minimal_grammar(tmp_path):
    document = "input ::= expr.\n"
    path = _write_doc(tmp_path / "bare.lemon", document)
    assert _lines(path) == [
        "Lemon 文法 bare",
        "规则 input ::= expr .",
    ]


def test_gbk_lemon(tmp_path):
    document = _DOCUMENT.replace("/* 计算器文法 */", "/* 计算器文法（全部） */")
    path = tmp_path / "calc.lemon"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Lemon 文法 calc"
    assert lines[-1] == _EXPECTED[-1]


_RULE = "input ::= expr.\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.lemon": "",
        "comments-only.lemon": "/* 只有注释 */\n",
        "prose.lemon": "这不是 文法\nhello world\n",
        "no-rule.lemon": "%name Calc\n",
        "upper-head.lemon": "INPUT ::= expr.\n",
        "missing-dot.lemon": "input ::= expr\n",
        "missing-assign.lemon": "input expr.\n",
        "dup-label.lemon": "expr(A) ::= expr(A) PLUS NUMBER.\n",
        "dup-singleton.lemon": "%name A\n%name B\n" + _RULE,
        "dup-precedence.lemon": "%left PLUS.\n%right PLUS.\n" + _RULE,
        "empty-precedence.lemon": "%left .\n" + _RULE,
        "lower-precedence.lemon": "%left plus.\n" + _RULE,
        "fallback-single.lemon": "%fallback ID.\n" + _RULE,
        "fallback-self.lemon": "%fallback ID ID.\n" + _RULE,
        "dup-fallback.lemon": "%fallback ID INDEXED.\n%fallback NAME INDEXED.\n"
        + _RULE,
        "dup-token-class.lemon": "%token_class id ID.\n%token_class id NAME.\n" + _RULE,
        "token-class-rule.lemon": "%token_class id ID.\nid ::= ID.\n",
        "dup-type.lemon": "%type expr {int}\n%type expr {long}\n" + _RULE,
        "empty-type.lemon": "%token_type {}\n" + _RULE,
        "bad-stack-size.lemon": "%stack_size 0\n" + _RULE,
        "unknown-directive.lemon": "%token PLUS.\n" + _RULE,
        "unclosed-code.lemon": _RULE + "expr ::= NUMBER. { A = 1;\n",
        "unclosed-string.lemon": '%include { const char *s = "abc; }\n' + _RULE,
        "unclosed-comment.lemon": "/* 未闭合\n" + _RULE,
        "unclosed-ifdef.lemon": "%ifdef X\n" + _RULE,
        "stray-endif.lemon": "%endif\n" + _RULE,
        "stray-else.lemon": "%else\n" + _RULE,
        "double-else.lemon": "%ifdef X\n%else\n%else\n%endif\n" + _RULE,
        "lower-prec-override.lemon": "expr ::= NUMBER. [plus]\n",
        "trailing.lemon": _RULE + "extra\n",
        "lezer-style.lemon": "@top Program { expression }\n",
        "bison-style.lemon": "%token PLUS\n%%\nexpr: NUMBER;\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.lemon")
    (folder / "3.lemon").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_lemon_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "calc.lemon")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "calc.lemon")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_lemon_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "calc.lemon")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Lemon .lemon" in usage_text("0.0.0")

    bad = tmp_path / "bad.lemon"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Lemon里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Lemon" in decision.stderr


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


def test_text_dialog_lemon_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "calc.lemon")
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
    path = _write_doc(tmp_path / "calc.LEMON")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
