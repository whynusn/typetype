"""ANTLR .g4 导入（ADR-1079）。

盘点：SysML .sysml（ADR-1078）
已认，唯同族的 ANTLR 4 文法
.g4 全路不认。严格对账单元：
grammar/lexer grammar/parser
grammar 头、import、options/
tokens/channels 块、@动作块、
mode 与规则（小写句法规则、大
写词法规则、fragment 片段，备
选以 | 分隔、动作与字符串/字
符集保留），// 与 /* */ 注释，
形不符整份拒绝，文法抽成单个
纯文本 .txt 进同一缓存与文本
预览队列，只渲染不调 ANTLR 工
具、不验证；顶层拖放/粘贴/命
令行/转发、文本对话框、文件
夹内成员都认；压缩包内成员不
递归。测试数据手写同形结构
（含注释/GBK）。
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


_DOCUMENT = """// 温度表达式文法
grammar TempExpr;

options { tokenVocab = TempLexer; }

expr : term (('+' | '-') term)*
     | NUMBER
     ;

term : NUMBER
     | '(' expr ')'
     ;

NUMBER : [0-9]+ ('.' [0-9]+)? ;
WS : [ \\t\\r\\n]+ -> skip ;
"""
_EXPECTED = [
    "ANTLR 文法 TempExpr",
    "文法 grammar TempExpr;",
    "选项 options {",
    "  tokenVocab = TempLexer;",
    "结束 }",
    "句法规则 expr :",
    "  备选 term (('+' | '-') term)*",
    "  备选 NUMBER",
    "结束 ;",
    "句法规则 term :",
    "  备选 NUMBER",
    "  备选 '(' expr ')'",
    "结束 ;",
    "词法规则 NUMBER :",
    "  备选 [0-9]+ ('.' [0-9]+)?",
    "结束 ;",
    "词法规则 WS :",
    "  备选 [ \\t\\r\\n]+ -> skip",
    "结束 ;",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.g4")
    assert _lines(path) == _EXPECTED


def test_kinds_import_fragment_mode_and_action(tmp_path):
    document = (
        "lexer grammar TempLexer;\n"
        "import CommonLexer;\n"
        "tokens { INDENT, DEDENT }\n"
        "@header { package demo; }\n"
        "fragment DIGIT : [0-9] ;\n"
        "NUMBER : DIGIT+ ;\n"
        "mode COMMENT_MODE;\n"
        "COMMENT_TEXT : ~[\\n]+ -> popMode ;\n"
    )
    path = _write_doc(tmp_path / "TempLexer.g4", document)
    lines = _lines(path)
    assert lines[0] == "ANTLR 文法 TempLexer"
    assert "文法 lexer grammar TempLexer;" in lines
    assert "导入 import CommonLexer;" in lines
    assert "记号 tokens {" in lines
    assert "动作 @header {" in lines
    assert "片段 fragment DIGIT :" in lines
    assert "模式 mode COMMENT_MODE;" in lines
    assert lines[-1] == "结束 ;"


def test_gbk_g4(tmp_path):
    document = _DOCUMENT.replace("// 温度表达式文法", "// 温度表达式文法（全部）")
    path = tmp_path / "TempExpr.g4"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "ANTLR 文法 TempExpr"
    assert lines[-1] == "结束 ;"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.g4": "",
        "plain.g4": "这不是文法\n",
        "no-grammar.g4": "expr : NUMBER ;\n",
        "grammar-only.g4": "grammar P;\n",
        "dup-rule.g4": _DOCUMENT + "expr : NUMBER ;\n",
        "dup-grammar.g4": _DOCUMENT + "grammar Q;\n",
        "unclosed.g4": _DOCUMENT.rsplit(";\n", 1)[0],
        "unknown-top.g4": _DOCUMENT + "hello world ;\n",
        "keyword-name.g4": "grammar P;\nmode : NUMBER ;\n",
        "fragment-lower.g4": "grammar P;\nfragment digit : [0-9] ;\n",
        "empty-rule.g4": "grammar P;\nexpr : ;\n",
        "empty-alt.g4": "grammar P;\nexpr : NUMBER | ;\n",
        "unclosed-string.g4": _DOCUMENT.replace("'+'", "'+"),
        "unclosed-comment.g4": _DOCUMENT + "/* 未闭合\n",
        "trailing.g4": _DOCUMENT + "garbage\n",
        "unbalanced.g4": _DOCUMENT.replace(
            "term (('+' | '-') term)*",
            "term (('+' | '-') term*",
        ),
        "stray-brace.g4": _DOCUMENT + "}\n",
        "grammar-no-name.g4": "grammar ;\nexpr : NUMBER ;\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.g4")
    (folder / "3.g4").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_g4_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "TempExpr.g4")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "TempExpr.g4")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_g4_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.g4")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "ANTLR .g4" in usage_text("0.0.0")

    bad = tmp_path / "bad.g4"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "ANTLR里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个ANTLR" in decision.stderr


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


def test_text_dialog_g4_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.g4")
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
        "*.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["TempExpr.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.G4")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
