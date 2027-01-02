"""JJTree .jjt 导入（ADR-1111）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/ocamllex/Jison/
Coco/R/SableCC/LALRPOP/
BNFC/SDF3/Rascal/Alex 等，
唯 JavaCC 的树构建预处理器
JJTree 文法 .jjt 全路不认。
严格对账单元：可选 options
（含 MULTI/NODE_*/VISITOR
等 JJTree 选项）、
PARSER_BEGIN/END 间 Java
编译单元（须含同名 class）、
词法/BNF/JAVACODE/
TOKEN_MGR_DECLS 四类
production、产生式头与展开
单元后的 #节点标注；形不符
整份拒绝，文法抽成单个纯文
本 .txt 进同一缓存与文本预
览队列，Java 代码与节点条
件只标存在不执行；顶层拖放
/粘贴/命令行/转发、文本对
话框、文件夹内成员都认；压
缩包内成员不递归。测试数据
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


_DOCUMENT = """// 计算器树文法
options { MULTI = true; NODE_PACKAGE = "ast"; STATIC = false; }
PARSER_BEGIN(Calc)
public class Calc { public static void main(String[] args) {} }
PARSER_END(Calc)
SKIP : { " " | "\\t" }
TOKEN : { <NUMBER: (["0"-"9"])+> | <PLUS: "+"> }
void calc() #Root : {} { expr() <EOF> }
void expr() #void : {} { term() ( "+" term() #Add(2) )* }
"""
_EXPECTED = [
    "JJTree 文法 calc",
    "选项 MULTI=true",
    '选项 NODE_PACKAGE="ast"',
    "选项 STATIC=false",
    "解析器 Calc",
    "词法 SKIP:",
    '  规格 " "',
    '  规格 "\\t"',
    "结束",
    "词法 TOKEN:",
    '  规格 <NUMBER: ( ["0"-"9"] )+>',
    '  规格 <PLUS: "+">',
    "结束",
    "规则 void calc() #Root:",
    "  备选 expr() <EOF>",
    "结束",
    "规则 void expr() #void:",
    '  备选 term() ( "+" term() #Add( Java 条件 ) )*',
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "calc.jjt")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        'options { VISITOR = true; NODE_PREFIX = "AST"; }\n'
        "PARSER_BEGIN(P)\n"
        "class P {}\n"
        "PARSER_END(P)\n"
        "TOKEN_MGR_DECLS : { int depth; }\n"
        '<DEFAULT, IN_COMMENT> MORE [IGNORE_CASE] : { <"/*"> : IN_COMMENT }\n'
        'TOKEN : { <#DIGIT: ["0"-"9"]> | <ID: <DIGIT> (<DIGIT>)*> }\n'
        "JAVACODE void skip() { int n = 1; }\n"
        "public java.util.List<String> items(int n) throws ParseException"
        " #(n > 0) : {}\n"
        "{ LOOKAHEAD(2, item(), { n > 0 }) Token t = <ID>"
        ' [ "," items(n) ] #List | skip() #void }\n'
    )
    path = _write_doc(tmp_path / "full.jjt", document)
    lines = _lines(path)
    assert lines[0] == "JJTree 文法 full"
    assert "选项 VISITOR=true" in lines
    assert '选项 NODE_PREFIX="AST"' in lines
    assert "解析器 P" in lines
    assert "词法管理器声明:" in lines
    assert "词法 MORE [状态 DEFAULT, IN_COMMENT] [忽略大小写]:" in lines
    assert '  规格 <"/*"> : IN_COMMENT' in lines
    assert '  规格 <#DIGIT: ["0"-"9"]>' in lines
    assert "Java 代码规则 void skip():" in lines
    assert (
        "规则 public java.util.List<String> items(int n) "
        "throws ParseException #( Java 条件 ):" in lines
    )
    assert (
        "  备选 LOOKAHEAD(2, item(), { n > 0 }) Token t = <ID> "
        '[ "," items(n) ] #List' in lines
    )
    assert "  备选 skip() #void" in lines
    assert lines[-1] == "结束"


def test_minimal_grammar(tmp_path):
    document = "PARSER_BEGIN(P)\nclass P {}\nPARSER_END(P)\nvoid a() : {} { <EOF> }\n"
    path = _write_doc(tmp_path / "bare.jjt", document)
    assert _lines(path) == [
        "JJTree 文法 bare",
        "解析器 P",
        "规则 void a():",
        "  备选 <EOF>",
        "结束",
    ]


def test_gbk_jjtree(tmp_path):
    document = _DOCUMENT.replace("// 计算器树文法", "// 计算器树文法（全部）")
    path = tmp_path / "calc.jjt"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "JJTree 文法 calc"
    assert lines[-1] == _EXPECTED[-1]


_HEAD = "PARSER_BEGIN(P)\nclass P {}\nPARSER_END(P)\n"
_GOOD = "void a() : {} { <EOF> }\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.jjt": "",
        "comments-only.jjt": "// 只有注释\n",
        "prose.jjt": "这不是 文法\nhello world\n",
        "no-parser.jjt": _GOOD,
        "no-rule.jjt": _HEAD,
        "lexical-only.jjt": _HEAD + 'TOKEN : { <A: "a"> }\n',
        "wrong-class.jjt": ("PARSER_BEGIN(P)\nclass Q {}\nPARSER_END(P)\n" + _GOOD),
        "wrong-end.jjt": ("PARSER_BEGIN(P)\nclass P {}\nPARSER_END(Q)\n" + _GOOD),
        "dup-option.jjt": (
            "options { MULTI = true; multi = false; }\n" + _HEAD + _GOOD
        ),
        "unknown-option.jjt": "options { FOO = true; }\n" + _HEAD + _GOOD,
        "bad-option-value.jjt": ("options { MULTI = yes; }\n" + _HEAD + _GOOD),
        "empty-options.jjt": "options {}\n" + _HEAD + _GOOD,
        "dup-rule.jjt": _HEAD + _GOOD + _GOOD,
        "dup-label.jjt": (_HEAD + 'TOKEN : { <A: "a"> | <A: "b"> }\n' + _GOOD),
        "dup-state.jjt": (_HEAD + '<S, S> TOKEN : { <A: "a"> }\n' + _GOOD),
        "dup-mgr.jjt": (
            _HEAD
            + "TOKEN_MGR_DECLS : { int a; }\n"
            + "TOKEN_MGR_DECLS : { int b; }\n"
            + _GOOD
        ),
        "empty-string.jjt": _HEAD + 'TOKEN : { <A: ""> }\n' + _GOOD,
        "reversed-range.jjt": (_HEAD + 'TOKEN : { <A: ["9"-"0"]> }\n' + _GOOD),
        "double-suffix.jjt": _HEAD + "void a() : {} { ( b() )** }\n",
        "empty-alternative.jjt": _HEAD + "void a() : {} { b() | }\n",
        "empty-expansion.jjt": _HEAD + "void a() : {} {}\n",
        "bad-node.jjt": _HEAD + "void a() #123 : {} { <EOF> }\n",
        "empty-node-condition.jjt": _HEAD + "void a() #() : {} { <EOF> }\n",
        "node-keyword.jjt": _HEAD + "void a() #class : {} { <EOF> }\n",
        "missing-colon.jjt": _HEAD + "void a() #Root {} { <EOF> }\n",
        "unclosed-group.jjt": _HEAD + "void a() : {} { ( b() }\n",
        "unclosed-string.jjt": _HEAD + 'TOKEN : { <A: "a> }\n' + _GOOD,
        "trailing.jjt": _HEAD + _GOOD + "extra\n",
        "alex-style.jjt": "tokens :-\n  $white+ ;\n",
        "rascal-style.jjt": 'module M;\nsyntax Exp = "x";\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.jjt")
    (folder / "3.jjt").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_jjtree_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "calc.jjt")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "calc.jjt")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_jjtree_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "calc.jjt")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "JJTree .jjt" in usage_text("0.0.0")

    bad = tmp_path / "bad.jjt"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "JJTree里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个JJTree" in decision.stderr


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


def test_text_dialog_jjtree_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "calc.jjt")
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
        "*.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf "
        "*.txt.gz" in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["calc.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "calc.JJT")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
