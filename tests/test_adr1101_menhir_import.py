"""Menhir .mly 导入（ADR-1101）。

盘点：gperf .gperf（ADR-1100）
已认，唯同为代码生成器输入的
Menhir（OCaml 解析器生成器，
兼容 ocamlyacc）文法规格 .mly
全路不认。严格对账单元：声明
段（%{ %} 头代码、%parameter、
%token 带类型与引号别名、优先
级、%type、%start、%attribute、
%on_error_reduce、%merge）、%%
分隔、旧式规则（%public/%inline、
参数化、绑定、应用与 ?/+/*
修饰、{ 动作 }、%prec）与新式
let :=/== 规则、可选 %% 尾部；
起始符须有类型与规则、token
引用须已声明。形不符整份拒绝，
文法抽成单个纯文本 .txt 进同
一缓存与文本预览队列，头代码、
动作与尾部只标存在不执行；顶
层拖放/粘贴/命令行/转发、文本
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


_DOCUMENT = """%{
open Ast
%}
%token <int> INT
%token PLUS "+" MINUS EOF
%left PLUS MINUS
%nonassoc UMINUS
%start <Ast.expr> main
%%
main:
  | e = expr; EOF { e }
expr:
  | i = INT { Int i }
  | e1 = expr; PLUS; e2 = expr { Add (e1, e2) }
  | MINUS; e = expr %prec UMINUS { Neg e }
%%
let extra = 1
"""
_EXPECTED = [
    "Menhir 文法 parser",
    "声明代码 { 代码 }",
    "声明 %token <int> INT",
    '声明 %token PLUS "+", MINUS, EOF',
    "声明 %left PLUS MINUS",
    "声明 %nonassoc UMINUS",
    "声明 %start <Ast.expr> main",
    "规则 main: e = expr; EOF { 代码 }",
    "规则 expr: i = INT { 代码 } | e1 = expr; PLUS; e2 = expr "
    "{ 代码 } | MINUS; e = expr %prec UMINUS { 代码 }",
    "尾部代码 { 代码 }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_parser(tmp_path):
    path = _write_doc(tmp_path / "parser.mly")
    assert _lines(path) == _EXPECTED


def test_parameterized_and_new_syntax(tmp_path):
    document = (
        "%[@grammar 1]\n"
        "%parameter <X : sig type t end>\n"
        "%token <string> ID\n"
        "%token COMMA EOF\n"
        "%type <Ast.expr> main\n"
        "%type <int> expr\n"
        "%start main\n"
        "%on_error_reduce expr\n"
        "%attribute expr [@cost 0]\n"
        "%merge { fun a b -> a }\n"
        "%%\n"
        "(* 注释 (* 嵌套 *) 仍是注释 *)\n"
        "%public option(X):\n"
        "  | { None }\n"
        "  | x = X { Some x }\n"
        "main:\n"
        "  | xs = separated_list(COMMA, expr); EOF { xs }\n"
        "expr:\n"
        "  | i = ID { i }\n"
        "  | es = expr+ { es }\n"
        "%public let pair2 := x = expr; { (x, x) }\n"
    )
    path = _write_doc(tmp_path / "full.mly", document)
    lines = _lines(path)
    assert lines[0] == "Menhir 文法 full"
    assert "声明 %[@grammar 1]" in lines
    assert "声明 %parameter <X: sig type t end>" in lines
    assert "声明 %on_error_reduce expr" in lines
    assert "声明 %attribute expr [@cost 0]" in lines
    assert "声明 %merge { 代码 }" in lines
    assert "规则 %public option(X): { 代码 } | x = X { 代码 }" in lines
    assert "规则 main: xs = separated_list(COMMA, expr); EOF { 代码 }" in lines
    assert "规则 expr: i = ID { 代码 } | es = expr+ { 代码 }" in lines
    assert "规则 %public let pair2 := x = expr; { 代码 }" in lines


def test_alias_and_shared_action(tmp_path):
    document = (
        '%token PLUS "+" MINUS "-" EOF\n'
        "%start <int> main\n"
        "%%\n"
        "main:\n"
        "  | a = expr; EOF { a }\n"
        "expr:\n"
        '  | x = expr; "+"; y = expr\n'
        '  | x = expr; "-"; y = expr { x }\n'
    )
    path = _write_doc(tmp_path / "alias.mly", document)
    lines = _lines(path)
    assert (
        '规则 expr: x = expr; "+"; y = expr | x = expr; "-"; y = expr { 代码 }' in lines
    )


def test_gbk_menhir(tmp_path):
    document = _DOCUMENT.replace("open Ast\n", "open Ast (* 表达式文法 *)\n")
    path = tmp_path / "parser.mly"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Menhir 文法 parser"
    assert lines[-1] == "尾部代码 { 代码 }"


_HEAD = "%token INT EOF\n%start <int> main\n%%\n"
_GOOD = _HEAD + "main: i = INT; EOF { i }\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.mly": "",
        "comments-only.mly": "(* 只有注释 *)\n",
        "prose.mly": "这不是 文法\nhello world\n",
        "no-separator.mly": "%token INT\nmain: INT { 1 }\n",
        "unknown-decl.mly": "%frobnicate INT\n" + _GOOD,
        "token-lowercase.mly": "%token int\n" + _GOOD,
        "token-dup.mly": "%token INT INT\n" + _GOOD,
        "alias-dup.mly": '%token PLUS "+" MINUS "+"\n' + _GOOD,
        "start-dup.mly": "%token INT EOF\n%start <int> main main\n%%\n"
        "main: INT { 1 }\n",
        "start-no-type.mly": "%token INT EOF\n%start main\n%%\nmain: INT { 1 }\n",
        "start-no-rule.mly": "%token INT EOF\n%start <int> other\n%%\n"
        "main: INT { 1 }\n",
        "type-dup.mly": "%token INT EOF\n%type <int> main\n"
        "%type <int> main\n%start main\n%%\nmain: INT { 1 }\n",
        "prec-dup.mly": "%token INT EOF\n%left INT\n%right INT\n"
        "%start <int> main\n%%\nmain: INT { 1 }\n",
        "prec-undeclared.mly": _HEAD + "main: INT %prec FOO { 1 }\n",
        "undeclared-token.mly": _HEAD + "main: FOO { 1 }\n",
        "undeclared-alias.mly": _HEAD + 'main: "+" { 1 }\n',
        "undefined-nonterminal.mly": _HEAD + "main: other { 1 }\n",
        "binding-dup.mly": _HEAD + "main: x = INT; x = EOF { x }\n",
        "shared-binding-mismatch.mly": (_HEAD + "main: x = INT | y = EOF { x }\n"),
        "rule-dup.mly": _GOOD + "expr: INT { 1 }\nexpr: EOF { 0 }\n",
        "header-unclosed.mly": "%{\nopen Ast\n" + _GOOD,
        "header-empty.mly": "%{\n%}\n" + _GOOD,
        "action-unclosed.mly": _HEAD + "main: INT { i \n",
        "action-empty.mly": _HEAD + "main: INT { }\n",
        "no-rules.mly": "%token INT EOF\n%start <int> main\n%%\n",
        "no-tokens.mly": "%start <int> main\n%%\nmain: { 1 }\n",
        "trailer-empty.mly": _GOOD + "%%\n",
        "gperf-style.mly": "%ignore-case\n%%\nfoo\n",
        "bison-style.mly": "%token INT\n%%\nmain: INT { $$ = $1; };\n",
        "new-syntax-no-operator.mly": _HEAD + "let main x = INT { x }\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.mly")
    (folder / "3.mly").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_menhir_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "parser.mly")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "parser.mly")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_menhir_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "parser.mly")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Menhir .mly" in usage_text("0.0.0")

    bad = tmp_path / "bad.mly"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Menhir里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Menhir" in decision.stderr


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


def test_text_dialog_menhir_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "parser.mly")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["parser.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "parser.MLY")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
