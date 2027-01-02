"""Rascal .rsc 导入（ADR-1109）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/Jison/Coco/R/
SableCC/LALRPOP/BNFC/SDF3
等，唯 Rascal 语言工作台
的文法模块 .rsc 全路不认。
严格对账单元：module 模
块、import/extend 导入、
[start] syntax/lexical/
layout/keyword 定义（备
选以 | 或优先级 > 分隔，
可带结合性与标签，符号带
后缀、跟随限制与关键词排
除）；形不符整份拒绝，文
法抽成单个纯文本 .txt 进
同一缓存与文本预览队列；
顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内
成员都认；压缩包内成员不
递归。测试数据手写同形结
构（含注释/GBK）。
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


_DOCUMENT = """// 表达式
module demo::Exp;

start syntax Program = Exp;

syntax Exp
  = left add: Exp "+" Exp
  > left mul: Exp "*" Exp
  | Int
  ;

lexical Int = [0-9]+ !>> [0-9];

layout LAYOUT = [\\ \\t\\n]*;
"""
_EXPECTED = [
    "Rascal 语法 Exp",
    "模块 module demo::Exp",
    "起始语法 start syntax Program = Exp",
    '语法 syntax Exp = left add: Exp "+" Exp > left mul: Exp "*" Exp | Int',
    "词法 lexical Int = [0-9]+ !>> [0-9]",
    "布局 layout LAYOUT = [\\ \\t\\n]*",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_expression(tmp_path):
    path = _write_doc(tmp_path / "Exp.rsc")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "module demo::Program;\n"
        "extend lang::std::Layout;\n"
        "import demo::Names;\n"
        'start syntax Program = {Stm ";"}*;\n'
        'syntax Stm = "if" Exp "then" Stm | Id ":=" Exp;\n'
        "lexical Id = [a-zA-Z] [a-zA-Z0-9_]* \\ Keywords;\n"
        'keyword Keywords = "if" | "then";\n'
        'syntax Exp = left (Exp "+" Exp | Exp "-" Exp) | Id;\n'
    )
    path = _write_doc(tmp_path / "full.rsc", document)
    lines = _lines(path)
    assert lines[0] == "Rascal 语法 full"
    assert "扩展 extend lang::std::Layout" in lines
    assert "导入 import demo::Names" in lines
    assert '起始语法 start syntax Program = {Stm ";"}*' in lines
    assert '语法 syntax Stm = "if" Exp "then" Stm | Id ":=" Exp' in lines
    assert "词法 lexical Id = [a-zA-Z] [a-zA-Z0-9_]* \\ Keywords" in lines
    assert '关键词 keyword Keywords = "if" | "then"' in lines
    assert lines[-1] == '语法 syntax Exp = left (Exp "+" Exp | Exp "-" Exp) | Id'


def test_minimal_syntax(tmp_path):
    document = 'module M;\nsyntax Exp = "x";\n'
    path = _write_doc(tmp_path / "bare.rsc", document)
    assert _lines(path) == [
        "Rascal 语法 bare",
        "模块 module M",
        '语法 syntax Exp = "x"',
    ]


def test_gbk_rascal(tmp_path):
    document = _DOCUMENT.replace("// 表达式", "// 表达式语法")
    path = tmp_path / "Exp.rsc"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Rascal 语法 Exp"
    assert lines[-1] == _EXPECTED[-1]


_GOOD = 'module M;\nsyntax Exp = "x";\n'


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.rsc": "",
        "comments-only.rsc": "// 只有注释\n",
        "prose.rsc": "这不是 文法\nhello world\n",
        "no-module.rsc": 'syntax Exp = "x";\n',
        "no-definition.rsc": "module M;\nimport demo::Names;\n",
        "trailing.rsc": _GOOD + "extra\n",
        "dup-module.rsc": "module M;\nmodule N;\n" + _GOOD.split("\n", 1)[1],
        "dup-definition.rsc": _GOOD + "lexical Exp = [0-9]+;\n",
        "dup-import.rsc": "module M;\nimport a::B;\nimport a::B;\n"
        + _GOOD.split("\n", 1)[1],
        "dup-label.rsc": 'module M;\nsyntax Exp = add: "x" | add: "y";\n',
        "ref-undefined.rsc": "module M;\nsyntax Exp = Missing;\n",
        "keyword-ref-undefined.rsc": "module M;\nlexical Id = [a-z]+ \\ Keywords;\n",
        "start-lexical.rsc": "module M;\nstart lexical Int = [0-9]+;\n",
        "function.rsc": _GOOD + "int f() = 1;\n",
        "data.rsc": _GOOD + "data Tree = leaf(int n);\n",
        "no-semicolon.rsc": 'module M;\nsyntax Exp = "x"\n',
        "empty-alternative.rsc": 'module M;\nsyntax Exp = "x" | ;\n',
        "empty-body.rsc": "module M;\nsyntax Exp = ;\n",
        "unclosed-string.rsc": 'module M;\nsyntax Exp = "x;\n',
        "unclosed-class.rsc": "module M;\nlexical Int = [0-9;\n",
        "unclosed-comment.rsc": "/* 未闭合\n" + _GOOD,
        "double-postfix.rsc": "module M;\nlexical Int = [0-9]**;\n",
        "lowercase-name.rsc": 'module M;\nsyntax exp = "x";\n',
        "lowercase-symbol.rsc": "module M;\nsyntax Exp = missing;\n",
        "sdf3-style.rsc": 'module M\ncontext-free syntax\n  Exp.Lit = "x"\n',
        "bnfc-style.rsc": 'EAdd. Exp ::= Exp "+" Exp ;\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.rsc")
    (folder / "3.rsc").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_rascal_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Exp.rsc")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Exp.rsc")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_rascal_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Exp.rsc")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Rascal .rsc" in usage_text("0.0.0")

    bad = tmp_path / "bad.rsc"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Rascal里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Rascal" in decision.stderr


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


def test_text_dialog_rascal_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Exp.rsc")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Exp.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Exp.RSC")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
