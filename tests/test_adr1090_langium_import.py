"""Langium .langium 导入（ADR-1090）。

盘点：Ohm .ohm（ADR-1089）
已认，唯同族的 Langium 解析
器文法 .langium 全路不认。严
格对账单元：可选 grammar
Name 语言声明、import '路
径'; 导入，声明含 entry 入
口规则（至多一条）、fragment
片段、infix 中缀、(hidden)?
terminal 终结符、interface
接口、type 类型别名与句法/
数据类型规则；规则体 EBNF
备选 | 分隔、序列并置、&
无序组，元素含赋值
=/+=/?=、关键字、规则调用
（可带 <守卫实参>）、交叉引
用 [+Type:TOKEN]、分组、动
作、守卫前缀，后缀基数
?/*/+ 至多一个；终结符体
JS 正则字面量或 EBNF（区
间、通配、否定、until）；
形不符整份拒绝，文法抽成单
个纯文本 .txt 进同一缓存与
文本预览队列，只渲染不验证
引用/类型/导入目标；顶层拖
放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；
压缩包内成员不递归。测试数
据手写同形结构（含注释/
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


_DOCUMENT = """// 问候语言
grammar HelloWorld
import './common';
entry Model: (persons+=Person | greetings+=Greeting)*;
Person: 'person' name=ID;
Greeting: 'Hello' person=[Person:ID] '!';
hidden terminal WS: /\\s+/;
terminal ID: /[_a-zA-Z][\\w_]*/;
terminal INT returns number: /[0-9]+/;
"""
_EXPECTED = [
    "Langium 文法 hello",
    "语言 HelloWorld",
    "导入 './common'",
    "入口规则 Model:",
    "  备选 ( persons+=Person | greetings+=Greeting )*",
    "结束",
    "句法规则 Person:",
    "  备选 'person' name=ID",
    "结束",
    "句法规则 Greeting:",
    "  备选 'Hello' person=[Person:ID] '!'",
    "结束",
    "隐藏终结符规则 WS:",
    "  备选 /\\s+/",
    "结束",
    "终结符规则 ID:",
    "  备选 /[_a-zA-Z][\\w_]*/",
    "结束",
    "终结符规则 INT returns number:",
    "  备选 /[0-9]+/",
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "hello.langium")
    assert _lines(path) == _EXPECTED


def test_fragment_guard_action_infix_interface_and_terminal_ebnf(tmp_path):
    document = (
        "interface Named { name: string }\n"
        "interface Person extends Named {\n"
        "  age?: number\n"
        "  tags: string[]\n"
        "  friend?: @Person\n"
        "}\n"
        "type Literal = 'a' | 'b';\n"
        "fragment Details: firstName=ID lastName=ID;\n"
        "QualifiedName returns string: ID ('.' ID)*;\n"
        "Element<isRoot>: (<isRoot> isPublic?='public')?\n"
        "  'element' name=ID '{' elements+=Element<false>* '}';\n"
        "Addition returns Expression:\n"
        "  Simple ({Addition.left=current} '+' right=Simple)*\n"
        "  | {infer Other} 'other' name=ID;\n"
        "infix BinaryExpr on Primary:\n"
        "    right assoc '^'\n"
        "    > '*' | '/'\n"
        "    > '+' | '-'\n"
        "    ;\n"
        "Primary: '(' expr=Addition ')' | value=INT;\n"
        "Ref: target=[+Person] & other=[Person:ID];\n"
        "terminal ML: '/*' -> '*/';\n"
        "terminal NONO: (!'no')('a'..'z')+;\n"
        "terminal TAG: '#'.+;\n"
        "hidden terminal SL: /\\/\\/[^\\n\\r]*/;\n"
    )
    path = _write_doc(tmp_path / "full.langium", document)
    lines = _lines(path)
    assert lines[0] == "Langium 文法 full"
    assert "接口 Person extends Named" in lines
    assert "  属性 age?: number" in lines
    assert "  属性 friend?: @Person" in lines
    assert "类型别名 Literal =" in lines
    assert "片段规则 Details:" in lines
    assert "数据类型规则 QualifiedName returns string:" in lines
    assert "句法规则 Element<isRoot>:" in lines
    assert (
        "  备选 ( <isRoot> isPublic?='public' )? "
        "'element' name=ID '{' elements+=Element<false>* '}'" in lines
    )
    assert "  备选 Simple ( {Addition.left=current} '+' right=Simple )*" in lines
    assert "中缀规则 BinaryExpr on Primary:" in lines
    assert "  层级 right assoc '^'" in lines
    assert "  层级 '*' | '/'" in lines
    assert "  备选 target=[+Person] & other=[Person:ID]" in lines
    assert "  备选 '/*' -> '*/'" in lines
    assert "  备选 ( !'no' ) ( 'a'..'z' )+" in lines
    assert "  备选 '#' .+" in lines
    assert lines[-1] == "结束"


def test_gbk_langium(tmp_path):
    document = _DOCUMENT.replace("// 问候语言", "// 问候语言（全部）")
    path = tmp_path / "hello.langium"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Langium 文法 hello"
    assert lines[-1] == "结束"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.langium": "",
        "comment-only.langium": "// 只有注释\n",
        "plain.langium": "这不是文法\n",
        "grammar-only.langium": "grammar X\n",
        "import-only.langium": "import './x';\n",
        "grammar-late.langium": "A: 'x';\ngrammar X\n",
        "two-entry.langium": "entry A: 'x';\nentry B: 'y';\n",
        "dup-decl.langium": "A: 'x';\nA: 'y';\n",
        "dup-type.langium": "interface A {}\nA: 'x';\n",
        "reserved-name.langium": "terminal: 'x';\n",
        "no-colon.langium": "A 'x';\n",
        "no-semicolon.langium": "A: 'x'\n",
        "empty-body.langium": "A: ;\n",
        "trailing-choice.langium": "A: 'x' | ;\n",
        "empty-group.langium": "A: ();\n",
        "unclosed-group.langium": "A: ('x';\n",
        "unclosed-string.langium": "A: 'x;\n",
        "empty-keyword.langium": "A: '';\n",
        "space-keyword.langium": "A: 'x y';\n",
        "double-card.langium": "A: 'x'**;\n",
        "bad-bool-assign.langium": "A: flag?=ID;\n",
        "bad-crossref.langium": "A: b=[C:];\n",
        "dup-guard.langium": "A<g, g>: 'x';\n",
        "bad-action.langium": "A: {B.left=other} 'x';\n",
        "bad-terminal-return.langium": "terminal T returns Person: /x/;\n",
        "bad-regex-flag.langium": "terminal T: /x/q;\n",
        "dup-regex-flag.langium": "terminal T: /x/ii;\n",
        "unclosed-regex.langium": "terminal T: /[x/;\n",
        "reversed-range.langium": "terminal T: 'z'..'a';\n",
        "long-range-end.langium": "terminal T: 'ab'..'z';\n",
        "dup-prop.langium": "interface I { a: string a: number }\n",
        "dup-parent.langium": "interface I extends A, A {}\n",
        "infix-no-on.langium": "infix B Primary: '+';\n",
        "infix-no-operator.langium": "infix B on P: ;\n",
        "unclosed-comment.langium": "/* 未闭合\nA: 'x';\n",
        "trailing-junk.langium": "A: 'x';\n@\n",
        "ohm-style.langium": 'G { Expr = "x" }\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.langium")
    (folder / "3.langium").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_langium_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "hello.langium")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "hello.langium")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_langium_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "hello.langium")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Langium .langium" in usage_text("0.0.0")

    bad = tmp_path / "bad.langium"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Langium里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Langium" in decision.stderr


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


def test_text_dialog_langium_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "hello.langium")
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
    path = _write_doc(tmp_path / "hello.LANGIUM")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
