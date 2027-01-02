"""Xtext .xtext 导入（ADR-1091）。

盘点：Langium .langium
（ADR-1090）已认，唯其前身
Eclipse Xtext 解析器文法
.xtext 全路不认。严格对账单
元：grammar 限定名语言声明
（必填）、with 混入、
hidden(...) 隐藏终结符、
generate/import EPackage
（可 as 别名，不读外部文
件），规则含句法规则（注解
@Override/@Final/
@Deprecated/@Exported、
returns 类型、hidden(...)）、
terminal（fragment）终结符与
enum 枚举；规则体 EBNF 备选
| 分隔、序列并置、& 无序
组，元素含赋值 =/+=/?=、关
键字、规则调用、交叉引用
[类型|终结符]、分组、动作、
谓词 =>/-> 前缀，后缀基数
?/*/+ 至多一个；终结符体
EBNF（区间、通配、否定、
until、EOF）；标识符可 ^
转义保留字；形不符整份拒
绝，文法抽成单个纯文本 .txt
进同一缓存与文本预览队列，
只渲染不验证引用/类型/导入
目标；顶层拖放/粘贴/命令行/
转发、文本对话框、文件夹内
成员都认；压缩包内成员不递
归。测试数据手写同形结构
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


_DOCUMENT = """// 问候语言
grammar org.example.Hello with org.eclipse.xtext.common.Terminals
generate hello "http://www.example.org/Hello"
Model: greetings+=Greeting*;
Greeting: 'Hello' name=ID '!';
terminal ID: '^'?('a'..'z'|'A'..'Z'|'_')('a'..'z'|'A'..'Z'|'_'|'0'..'9')*;
"""
_EXPECTED = [
    "Xtext 文法 hello",
    "语言 org.example.Hello",
    "混入 org.eclipse.xtext.common.Terminals",
    '生成包 hello "http://www.example.org/Hello"',
    "句法规则 Model:",
    "  备选 greetings+=Greeting*",
    "结束",
    "句法规则 Greeting:",
    "  备选 'Hello' name=ID '!'",
    "结束",
    "终结符规则 ID:",
    "  备选 '^'? ( 'a'..'z' | 'A'..'Z' | '_' ) "
    "( 'a'..'z' | 'A'..'Z' | '_' | '0'..'9' )*",
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "hello.xtext")
    assert _lines(path) == _EXPECTED


def test_annotations_hidden_enum_action_predicate_and_terminal(tmp_path):
    document = (
        "grammar org.example.Full hidden(WS, ML_COMMENT)\n"
        'import "http://www.eclipse.org/emf/2002/Ecore" as ecore\n'
        "generate full 'http://www.example.org/Full' as full\n"
        "Model: elements+=Element*;\n"
        "@Override\n"
        "Element returns Named hidden():\n"
        "  (isPublic?='public')? 'element' name=ID\n"
        "  ('extends' superType=[Named|QualifiedName])?\n"
        "  '{' elements+=Element* '}';\n"
        "Expression: TerminalExpression\n"
        "  ({Operation.left=current} op=('+'|'-') right=TerminalExpression)*;\n"
        "TerminalExpression returns Expression:\n"
        "  '(' Expression ')' | {IntLiteral} value=INT;\n"
        "Condition: 'if' '(' condition=Expression ')' then=Expression\n"
        "  (=>'else' else=Expression)?;\n"
        "Modifier: static?='static'? & final?='final'? & visibility=Visibility;\n"
        "enum Visibility:\n"
        "  PUBLIC='public' | PRIVATE='private' | PROTECTED='protected';\n"
        "enum ChangeKind: ADD='add' | ADD='+' | MOVE='move';\n"
        "QualifiedName returns ecore::EString: ID ('.' ID)*;\n"
        "^hidden: 'x';\n"
        "terminal fragment ESCAPED_CHAR: '\\\\' ('n'|'t'|'r'|'\\\\');\n"
        "terminal STRING: '\"' (ESCAPED_CHAR | !('\\\\'|'\"'))* '\"';\n"
        "terminal ML_COMMENT: '/*' -> '*/';\n"
        "terminal UNCLOSED: '\"' (!'\"')* EOF;\n"
        "terminal INT returns ecore::EInt: ('0'..'9')+;\n"
        "terminal WS: (' '|'\\t'|'\\r'|'\\n')+;\n"
    )
    path = _write_doc(tmp_path / "full.xtext", document)
    lines = _lines(path)
    assert lines[0] == "Xtext 文法 full"
    assert "文法 hidden(WS, ML_COMMENT)" in lines
    assert '导入包 "http://www.eclipse.org/emf/2002/Ecore" as ecore' in lines
    assert "生成包 full 'http://www.example.org/Full' as full" in lines
    assert "句法规则 @Override Element returns Named hidden():" in lines
    assert "  备选 ( isPublic?='public' )? 'element' name=ID " in " ".join(lines)
    assert "superType=[Named|QualifiedName]" in " ".join(lines)
    assert (
        "  备选 TerminalExpression "
        "( {Operation.left=current} op=( '+' | '-' ) right=TerminalExpression )*"
        in lines
    )
    assert "  备选 '(' Expression ')'" in lines
    assert "  备选 {IntLiteral} value=INT" in lines
    assert "( =>'else' else=Expression )?" in " ".join(lines)
    assert "  备选 static?='static'? & final?='final'? & visibility=Visibility" in lines
    assert "枚举规则 Visibility:" in lines
    assert "  字面量 PUBLIC = 'public'" in lines
    assert "  字面量 ADD = '+'" in lines
    assert "句法规则 QualifiedName returns ecore::EString:" in lines
    assert "句法规则 hidden:" in lines
    assert "终结符片段 ESCAPED_CHAR:" in lines
    assert "  备选 '/*' -> '*/'" in lines
    assert "  备选 '\"' ( !'\"' )* EOF" in lines
    assert "终结符规则 INT returns ecore::EInt:" in lines
    assert lines[-1] == "结束"


def test_gbk_xtext(tmp_path):
    document = _DOCUMENT.replace("// 问候语言", "// 问候语言（全部）")
    path = tmp_path / "hello.xtext"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Xtext 文法 hello"
    assert lines[-1] == "结束"


def test_bad_shape_rejected(tmp_path):
    head = "grammar org.example.X\n"
    cases = {
        "empty.xtext": "",
        "comment-only.xtext": "// 只有注释\n",
        "plain.xtext": "这不是文法\n",
        "no-grammar.xtext": "Model: 'x';\n",
        "grammar-only.xtext": head,
        "grammar-late.xtext": head + "A: 'x';\ngrammar org.example.Y\n",
        "generate-late.xtext": head + "A: 'x';\ngenerate x 'http://x'\n",
        "dup-rule.xtext": head + "A: 'x';\nA: 'y';\n",
        "dup-terminal.xtext": head + "A: 'x';\nterminal A: 'y';\n",
        "reserved-name.xtext": head + "terminal: 'x';\n",
        "no-colon.xtext": head + "A 'x';\n",
        "no-semicolon.xtext": head + "A: 'x'\n",
        "empty-body.xtext": head + "A: ;\n",
        "trailing-choice.xtext": head + "A: 'x' | ;\n",
        "empty-group.xtext": head + "A: ();\n",
        "unclosed-group.xtext": head + "A: ('x';\n",
        "unclosed-string.xtext": head + "A: 'x;\n",
        "empty-keyword.xtext": head + "A: '';\n",
        "bad-escape.xtext": head + "A: '\\s';\n",
        "double-card.xtext": head + "A: 'x'**;\n",
        "bad-bool-assign.xtext": head + "A: flag?=ID;\n",
        "bad-crossref.xtext": head + "A: b=[C|];\n",
        "unassigned-crossref.xtext": head + "A: [C];\n",
        "bad-action.xtext": head + "A: {B.left=other} 'x';\n",
        "unknown-annotation.xtext": head + "@Foo\nA: 'x';\n",
        "dup-annotation.xtext": head + "@Final @Final\nA: 'x';\n",
        "annotation-terminal.xtext": head + "@Final\nterminal T: 'x';\n",
        "dup-hidden.xtext": "grammar org.example.X hidden(WS, WS)\nA: 'x';\n",
        "dup-mixin.xtext": (
            "grammar org.example.X with org.example.Y, org.example.Y\nA: 'x';\n"
        ),
        "dup-generate-alias.xtext": (
            head + "generate a 'http://a'\ngenerate b 'http://b' as a\nA: 'x';\n"
        ),
        "empty-import-uri.xtext": head + "import ''\nA: 'x';\n",
        "dup-enum-literal.xtext": head + "enum E: A='x' | B='x';\n",
        "empty-enum-literal.xtext": head + "enum E: A='';\n",
        "reversed-range.xtext": head + "terminal T: 'z'..'a';\n",
        "long-range-end.xtext": head + "terminal T: 'ab'..'z';\n",
        "negated-eof.xtext": head + "terminal T: !EOF;\n",
        "cardinality-eof.xtext": head + "terminal T: EOF*;\n",
        "until-first.xtext": head + "terminal T: -> 'x';\n",
        "unclosed-comment.xtext": "/* 未闭合\n" + head + "A: 'x';\n",
        "trailing-junk.xtext": head + "A: 'x';\n@\n",
        "langium-style.xtext": "grammar X\nentry A: 'x';\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.xtext")
    (folder / "3.xtext").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_xtext_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "hello.xtext")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "hello.xtext")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_xtext_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "hello.xtext")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Xtext .xtext" in usage_text("0.0.0")

    bad = tmp_path / "bad.xtext"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Xtext里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Xtext" in decision.stderr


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


def test_text_dialog_xtext_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "hello.xtext")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["hello.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "hello.XTEXT")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
