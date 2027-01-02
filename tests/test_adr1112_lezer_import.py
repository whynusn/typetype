"""Lezer .grammar 导入（ADR-1112）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/ocamllex/Jison/
Coco/R/SableCC/LALRPOP/
BNFC/SDF3/Rascal/Alex/
JJTree 等，唯 CodeMirror 的
Lezer 文法 .grammar 全路不
认。严格对账单元：@top 顶
层规则、模板规则与 [属性]、
@precedence 与 !标记/~歧义
标记、@skip 作用域块、
@tokens/@local tokens 词法
块、@external 外部声明、
@context/@dialects/
@detectDelim；形不符整份拒
绝，文法抽成单个纯文本
.txt 进同一缓存与文本预览
队列，外部模块只标路径不
加载；顶层拖放/粘贴/命令
行/转发、文本对话框、文件
夹内成员都认；压缩包内成
员不递归。测试数据手写同
形结构（含注释/GBK）。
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


_DOCUMENT = """// 计算器文法
@precedence { times @left, plus @left }
@top Program { expression }
expression { Number | BinaryExpression }
BinaryExpression {
  expression !times "*" expression |
  expression !plus "+" expression
}
@skip { space }
@tokens {
  space { @whitespace+ }
  Number { @digit+ }
}
"""
_EXPECTED = [
    "Lezer 文法 calc",
    "优先级 times @left, plus @left",
    "顶层规则 Program:",
    "  备选 expression",
    "结束",
    "规则 expression:",
    "  备选 Number",
    "  备选 BinaryExpression",
    "结束",
    "规则 BinaryExpression:",
    '  备选 expression !times "*" expression',
    '  备选 expression !plus "+" expression',
    "结束",
    "跳过 space",
    "词法 space:",
    "  备选 @whitespace+",
    "结束",
    "词法 Number:",
    "  备选 @digit+",
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "calc.grammar")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "@dialects { ts, jsx }\n"
        "@detectDelim\n"
        '@context trackNewline from "./tokens.js"\n'
        '@external prop myProp as mine from "./props"\n'
        "@top Script { statement* }\n"
        "@top SingleExpression { expression }\n"
        "statement[@isGroup=Statement] {\n"
        '  ReturnStatement { kw<"return"> expression } |\n'
        '  ExpressionStatement { expression ";" }\n'
        "}\n"
        "kw<word> { @specialize[@name={word}]<identifier, word> }\n"
        'commaSep<content> { "" | content ("," content)* }\n'
        'A[@dynamicPrecedence=1] { "!" ~ambig }\n'
        "@skip {} {\n"
        "  String { '\"' (stringContent | StringEscape)* stringEnd }\n"
        "}\n"
        "@local tokens {\n"
        "  stringEnd[@name='\"'] { '\"' }\n"
        '  StringEscape { "\\\\" _ }\n'
        "  @else stringContent\n"
        "}\n"
        '@external tokens insertSemicolon from "./tokens.js" {\n'
        "  @conflict { semi }\n"
        "  insertedSemicolon\n"
        "}\n"
        "@external specialize {identifier} specializeIdent "
        'from "./tokens.js" { keyword1, keyword2 }\n'
        "@tokens {\n"
        "  identifier { $[a-zA-Z_]+ }\n"
        '  LineComment[@dialect=ts] { "//" ![\\n]* }\n'
        '  Divide { "/" }\n'
        '  "("\n'
        '  ")"[mine=ok]\n'
        "  @precedence { LineComment, Divide }\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "full.grammar", document)
    lines = _lines(path)
    assert lines[0] == "Lezer 文法 full"
    assert "方言 ts, jsx" in lines
    assert "自动检测分隔符" in lines
    assert '上下文 trackNewline 自 "./tokens.js"' in lines
    assert '外部属性 myProp as mine 自 "./props"' in lines
    assert "顶层规则 Script:" in lines
    assert "顶层规则 SingleExpression:" in lines
    assert "规则 statement[@isGroup=Statement]:" in lines
    assert '  备选 ReturnStatement { kw<"return"> expression }' in lines
    assert "规则 kw<word>:" in lines
    assert "  备选 @specialize[@name={word}]<identifier, word>" in lines
    assert "规则 commaSep<content>:" in lines
    assert '  备选 ""' in lines
    assert '  备选 content ("," content)*' in lines
    assert "规则 A[@dynamicPrecedence=1]:" in lines
    assert '  备选 "!" ~ambig' in lines
    assert "跳过 （无）:" in lines
    assert "规则 String:" in lines
    assert "局部词法 stringEnd[@name='\"']:" in lines
    assert "局部词法兜底 stringContent" in lines
    assert '外部词法 insertSemicolon 自 "./tokens.js":' in lines
    assert "  冲突 semi" in lines
    assert "  词法 insertedSemicolon" in lines
    assert '外部特化 identifier 经 specializeIdent 自 "./tokens.js":' in lines
    assert "  词法 keyword1" in lines
    assert "词法 identifier:" in lines
    assert "  备选 $[a-zA-Z_]+" in lines
    assert "词法 LineComment[@dialect=ts]:" in lines
    assert '词法字面 "("' in lines
    assert '词法字面 ")"[mine=ok]' in lines
    assert "词法优先级 LineComment, Divide" in lines
    assert lines[-1] == "词法优先级 LineComment, Divide"


def test_minimal_grammar(tmp_path):
    document = "@top Program { expression* }\n"
    path = _write_doc(tmp_path / "bare.grammar", document)
    assert _lines(path) == [
        "Lezer 文法 bare",
        "顶层规则 Program:",
        "  备选 expression*",
        "结束",
    ]


def test_gbk_lezer(tmp_path):
    document = _DOCUMENT.replace("// 计算器文法", "// 计算器文法（全部）")
    path = tmp_path / "calc.grammar"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Lezer 文法 calc"
    assert lines[-1] == _EXPECTED[-1]


_TOP = "@top Program { expression }\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.grammar": "",
        "comments-only.grammar": "// 只有注释\n",
        "prose.grammar": "这不是 文法\nhello world\n",
        "no-top.grammar": "expression { Number }\n",
        "dup-rule.grammar": _TOP + "expression { Number }\nexpression { Name }\n",
        "dup-token.grammar": (
            _TOP + "@tokens { Number { @digit+ } Number { @digit+ } }\n"
        ),
        "rule-token-collision.grammar": (
            _TOP + 'Number { "1" }\n@tokens { Number { @digit+ } }\n'
        ),
        "dup-precedence.grammar": (
            "@precedence { plus @left }\n@precedence { times @left }\n" + _TOP
        ),
        "dup-precedence-name.grammar": (
            "@precedence { plus @left, plus @right }\n" + _TOP
        ),
        "bad-assoc.grammar": "@precedence { plus @middle }\n" + _TOP,
        "empty-body.grammar": "@top Program {}\n",
        "empty-alternative.grammar": _TOP + "expression { Number | }\n",
        "double-suffix.grammar": "@top Program { expression** }\n",
        "marker-suffix.grammar": "@top Program { !plus* expression }\n",
        "unknown-directive.grammar": "@export Program\n" + _TOP,
        "unknown-builtin.grammar": _TOP + "@tokens { Number { @letter+ } }\n",
        "unknown-pseudo-prop.grammar": _TOP + "expression[@foo=bar] { Number }\n",
        "reversed-range.grammar": _TOP + "@tokens { Number { $[9-0] } }\n",
        "empty-set.grammar": _TOP + "@tokens { Number { $[] } }\n",
        "unclosed-group.grammar": "@top Program { (expression }\n",
        "unclosed-string.grammar": '@top Program { "abc }\n',
        "unclosed-comment.grammar": "/* 未闭合\n" + _TOP,
        "empty-skip.grammar": "@skip {}\n" + _TOP,
        "empty-tokens.grammar": _TOP + "@tokens {}\n",
        "dup-else.grammar": (_TOP + "@local tokens { @else a @else b }\n"),
        "else-in-tokens.grammar": _TOP + "@tokens { @else a }\n",
        "specialize-args.grammar": (_TOP + "kw { @specialize<identifier> }\n"),
        "trailing.grammar": _TOP + "extra\n",
        "jjtree-style.grammar": (
            "PARSER_BEGIN(P)\nclass P {}\nPARSER_END(P)\nvoid a() : {} { <EOF> }\n"
        ),
        "alex-style.grammar": "tokens :-\n  $white+ ;\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.grammar")
    (folder / "3.grammar").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_lezer_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "calc.grammar")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "calc.grammar")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_lezer_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "calc.grammar")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Lezer .grammar" in usage_text("0.0.0")

    bad = tmp_path / "bad.grammar"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Lezer里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Lezer" in decision.stderr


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


def test_text_dialog_lezer_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "calc.grammar")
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
    path = _write_doc(tmp_path / "calc.GRAMMAR")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
