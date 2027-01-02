"""JavaCC .jj 导入（ADR-1093）。

盘点：textX .tx（ADR-1092）已
认，唯经典 Java 解析器生成器
JavaCC 文法 .jj 全路不认。严格
对账单元：可选 options、PARSER
_BEGIN/END 间 Java 编译单元
（须含同名 class）、词法/BNF/
JAVACODE/TOKEN_MGR_DECLS 四
类 production；形不符整份拒绝，
文法抽成单个纯文本 .txt 进同一
缓存与文本预览队列，Java 代码
块只标存在不执行、只渲染不验
证引用目标；顶层拖放/粘贴/命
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


_DOCUMENT = """// 计算器文法
options { LOOKAHEAD = 2; STATIC = false; }
PARSER_BEGIN(Calc)
public class Calc { public static void main(String[] args) {} }
PARSER_END(Calc)
SKIP : { " " | "\\t" }
TOKEN : { <NUMBER: (["0"-"9"])+> | <PLUS: "+"> }
void calc() : {} { expr() <EOF> }
double expr() : { double a; }
{ a = term() ( "+" term() )* { System.out.println(a); } }
"""
_EXPECTED = [
    "JavaCC 文法 calc",
    "选项 LOOKAHEAD=2",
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
    "规则 void calc():",
    "  备选 expr() <EOF>",
    "结束",
    "规则 double expr():",
    '  备选 a = term() ( "+" term() )* { Java 代码 }',
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "calc.jj")
    assert _lines(path) == _EXPECTED


def test_states_lookahead_javacode_and_mgr_decls(tmp_path):
    document = (
        "PARSER_BEGIN(P)\n"
        "class P {}\n"
        "PARSER_END(P)\n"
        "TOKEN_MGR_DECLS : { int depth; }\n"
        "<DEFAULT, IN_COMMENT> MORE [IGNORE_CASE] : "
        '{ <"/*"> : IN_COMMENT }\n'
        "<IN_COMMENT> SPECIAL_TOKEN : { <~[]> { bump(); } }\n"
        'TOKEN : { <#DIGIT: ["0"-"9"]> | <ID: <DIGIT> (<DIGIT>)*> }\n'
        "JAVACODE void skip() { int n = 1; }\n"
        "public java.util.List<String> items(int n) throws ParseException : {}\n"
        '{ LOOKAHEAD(2, item(), { n > 0 }) item() [ "," items(n) ]'
        " | LOOKAHEAD({ ready }) skip() }\n"
    )
    path = _write_doc(tmp_path / "full.jj", document)
    lines = _lines(path)
    assert lines[0] == "JavaCC 文法 full"
    assert "解析器 P" in lines
    assert "词法管理器声明:" in lines
    assert "词法 MORE [状态 DEFAULT, IN_COMMENT] [忽略大小写]:" in lines
    assert '  规格 <"/*"> : IN_COMMENT' in lines
    assert "词法 SPECIAL_TOKEN [状态 IN_COMMENT]:" in lines
    assert "  规格 <~[]> { Java 代码 }" in lines
    assert '  规格 <#DIGIT: ["0"-"9"]>' in lines
    assert "Java 代码规则 void skip():" in lines
    assert (
        "规则 public java.util.List<String> items(int n) "
        "throws ParseException:" in lines
    )
    assert '  备选 LOOKAHEAD(2, item(), { n > 0 }) item() [ "," items(n) ]' in lines
    assert "  备选 LOOKAHEAD({ ready }) skip()" in lines
    assert lines[-1] == "结束"


def test_gbk_javacc(tmp_path):
    document = _DOCUMENT.replace("// 计算器文法", "// 计算器文法（全部）")
    path = tmp_path / "calc.jj"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "JavaCC 文法 calc"
    assert lines[-1] == "结束"


def _wrap(body, head="PARSER_BEGIN(P)\nclass P {}\nPARSER_END(P)\n"):
    return head + body


def test_bad_shape_rejected(tmp_path):
    good_rule = "void a() : {} { <EOF> }\n"
    cases = {
        "empty.jj": "",
        "comment-only.jj": "// 只有注释\n",
        "plain.jj": "这不是文法\n",
        "no-parser.jj": good_rule,
        "no-production.jj": _wrap(""),
        "parser-name-mismatch.jj": _wrap(
            good_rule, "PARSER_BEGIN(P)\nclass P {}\nPARSER_END(Q)\n"
        ),
        "no-class.jj": _wrap(good_rule, "PARSER_BEGIN(P)\nclass Q {}\nPARSER_END(P)\n"),
        "dup-option.jj": _wrap(
            good_rule,
            "options { STATIC = true; static = false; }\n"
            "PARSER_BEGIN(P)\nclass P {}\nPARSER_END(P)\n",
        ),
        "unknown-option.jj": _wrap(
            good_rule,
            "options { NOPE = true; }\nPARSER_BEGIN(P)\nclass P {}\nPARSER_END(P)\n",
        ),
        "option-type.jj": _wrap(
            good_rule,
            "options { LOOKAHEAD = true; }\n"
            "PARSER_BEGIN(P)\nclass P {}\nPARSER_END(P)\n",
        ),
        "empty-options.jj": _wrap(
            good_rule,
            "options {}\nPARSER_BEGIN(P)\nclass P {}\nPARSER_END(P)\n",
        ),
        "dup-nonterminal.jj": _wrap(good_rule + good_rule),
        "reserved-name.jj": _wrap("void TOKEN() : {} { <EOF> }\n"),
        "keyword-name.jj": _wrap("void class() : {} { <EOF> }\n"),
        "dup-label.jj": _wrap('TOKEN : { <A: "a"> | <A: "b"> }\n' + good_rule),
        "dup-state.jj": _wrap('<S, S> TOKEN : { <A: "a"> }\n' + good_rule),
        "bad-kind.jj": _wrap('<S> WORD : { <A: "a"> }\n' + good_rule),
        "empty-string.jj": _wrap('TOKEN : { "" }\n' + good_rule),
        "bad-escape.jj": _wrap('TOKEN : { "\\q" }\n' + good_rule),
        "range-reversed.jj": _wrap('TOKEN : { <A: ["9"-"0"]> }\n' + good_rule),
        "char-list-multi.jj": _wrap('TOKEN : { <A: ["ab"]> }\n' + good_rule),
        "unclosed-token.jj": _wrap('TOKEN : { <A: "a"> \n' + good_rule),
        "dup-mgr-decls.jj": _wrap(
            "TOKEN_MGR_DECLS : {}\nTOKEN_MGR_DECLS : {}\n" + good_rule
        ),
        "bare-identifier.jj": _wrap("void a() : {} { thing }\n"),
        "empty-lookahead.jj": _wrap("void a() : {} { LOOKAHEAD() <EOF> }\n"),
        "unclosed-group.jj": _wrap('void a() : {} { ( "x" }\n'),
        "unclosed-comment.jj": _wrap("/* 未闭合\n" + good_rule),
        "trailing-junk.jj": _wrap(good_rule + "@\n"),
        "textx-style.jj": "A: 'x';\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.jj")
    (folder / "3.jj").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_javacc_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "calc.jj")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "calc.jj")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_javacc_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "calc.jj")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "JavaCC .jj" in usage_text("0.0.0")

    bad = tmp_path / "bad.jj"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "JavaCC里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个JavaCC" in decision.stderr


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


def test_text_dialog_javacc_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "calc.jj")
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
        "*.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["calc.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "calc.JJ")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
