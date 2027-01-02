"""SDF3 .sdf3 导入（ADR-1108）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/Jison/Coco/R/
SableCC/LALRPOP/BNFC 等，
唯 Spoofax 的 SDF3 语法定
义 .sdf3 全路不认。严格对
账单元：module 模块、
imports 导入、sorts 类别
声明、context-free
start-symbols 起始符号、
context-free/lexical/
syntax 产生式（模板或符
号序列带属性）、
restrictions 跟随限制、
context-free priorities
优先级链；形不符整份拒
绝，语法抽成单个纯文本
.txt 进同一缓存与文本预览
队列；顶层拖放/粘贴/命令
行/转发、文本对话框、文
件夹内成员都认；压缩包内
成员不递归。测试数据手写
同形结构（含注释/GBK）。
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
module syntax/Expressions

context-free start-symbols Exp

context-free syntax
  Exp.Add = <<Exp> + <Exp>> {left}
  Exp.Mul = <<Exp> * <Exp>> {left}
  Exp = Int

lexical syntax
  Int = [0-9]+

lexical restrictions
  Int -/- [0-9]

context-free priorities
  Exp.Mul > Exp.Add
"""
_EXPECTED = [
    "SDF3 语法 Expressions",
    "模块 module syntax/Expressions",
    "起始符号 context-free start-symbols Exp",
    "产生式 Exp.Add = <<Exp> + <Exp>> {left}",
    "产生式 Exp.Mul = <<Exp> * <Exp>> {left}",
    "产生式 Exp = Int",
    "词法产生式 Int = [0-9]+",
    "限制 lexical restrictions Int -/- [0-9]",
    "优先级 Exp.Mul > Exp.Add",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_expression(tmp_path):
    path = _write_doc(tmp_path / "Expressions.sdf3")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "module syntax/Program\n"
        "imports syntax/Names syntax/Types\n"
        "sorts Program Stm\n"
        "context-free start-symbols Program\n"
        "context-free syntax\n"
        '  Program.Prog = {Stm ";"}*\n'
        "  Stm.Assign = <<Id> := <Exp>;>>\n"
        "  Stm.If = <<if <Exp> then <Stm> else <Stm>> {prefer}\n"
        "  Exp.Paren = <<(<Exp>)>> {bracket}\n"
        "lexical syntax\n"
        "  Id = [a-zA-Z] [a-zA-Z0-9_]*\n"
        "  LAYOUT = [ \\t\\n]\n"
        "context-free priorities\n"
        "  {left: Exp.Add, Exp.Sub} > Exp.Paren\n"
    )
    path = _write_doc(tmp_path / "full.sdf3", document)
    lines = _lines(path)
    assert lines[0] == "SDF3 语法 full"
    assert "导入 imports syntax/Names" in lines
    assert "导入 imports syntax/Types" in lines
    assert "类别 sorts Program Stm" in lines
    assert '产生式 Program.Prog = {Stm ";"}*' in lines
    assert "产生式 Stm.Assign = <<Id> := <Exp>;>>" in lines
    assert "产生式 Stm.If = <<if <Exp> then <Stm> else <Stm>> {prefer}" in lines
    assert "词法产生式 Id = [a-zA-Z] [a-zA-Z0-9_]*" in lines
    assert lines[-1] == "优先级 {left: Exp.Add, Exp.Sub} > Exp.Paren"


def test_minimal_production(tmp_path):
    document = 'module M\ncontext-free syntax\n  Exp.Lit = "x"\n'
    path = _write_doc(tmp_path / "bare.sdf3", document)
    assert _lines(path) == [
        "SDF3 语法 bare",
        "模块 module M",
        '产生式 Exp.Lit = "x"',
    ]


def test_gbk_sdf3(tmp_path):
    document = _DOCUMENT.replace("// 表达式", "// 表达式语法")
    path = tmp_path / "Expressions.sdf3"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "SDF3 语法 Expressions"
    assert lines[-1] == _EXPECTED[-1]


_GOOD = 'module M\ncontext-free syntax\n  Exp.Lit = "x"\n'


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.sdf3": "",
        "comments-only.sdf3": "// 只有注释\n",
        "prose.sdf3": "这不是 语法\nhello world\n",
        "no-module.sdf3": 'context-free syntax\n  Exp.Lit = "x"\n',
        "no-production.sdf3": "module M\nsorts Exp\n",
        "trailing.sdf3": _GOOD + "extra\n",
        "dup-module.sdf3": "module M\nmodule N\n" + _GOOD.split("\n", 1)[1],
        "dup-constructor.sdf3": _GOOD + '  Exp.Lit = "y"\n',
        "dup-sort.sdf3": "module M\nsorts Exp Exp\n" + _GOOD.split("\n", 1)[1],
        "dup-import.sdf3": "module M\nimports a/B a/B\n" + _GOOD.split("\n", 1)[1],
        "ref-undefined.sdf3": "module M\ncontext-free syntax\n  Exp = Missing\n",
        "template-ref-undefined.sdf3": (
            "module M\ncontext-free syntax\n  Exp.Add = <<Missing> + <Exp>>\n"
        ),
        "priority-undefined.sdf3": (
            _GOOD + "context-free priorities\n  Exp.Lit > Exp.Nope\n"
        ),
        "start-undefined.sdf3": (
            "module M\ncontext-free start-symbols Missing\n" + _GOOD.split("\n", 1)[1]
        ),
        "unknown-section.sdf3": _GOOD + "aliases\n  Exp = Int\n",
        "production-no-assign.sdf3": 'module M\ncontext-free syntax\n  Exp.Lit "x"\n',
        "production-empty-rhs.sdf3": "module M\ncontext-free syntax\n  Exp.Lit =\n",
        "unclosed-string.sdf3": 'module M\ncontext-free syntax\n  Exp.Lit = "x\n',
        "unclosed-class.sdf3": "module M\nlexical syntax\n  Int = [0-9\n",
        "unclosed-template.sdf3": (
            "module M\ncontext-free syntax\n  Exp.Add = <<Exp> + <Exp>\n"
        ),
        "unclosed-comment.sdf3": "/* 未闭合\n" + _GOOD,
        "double-postfix.sdf3": "module M\nlexical syntax\n  Int = [0-9]**\n",
        "lowercase-sort.sdf3": 'module M\ncontext-free syntax\n  exp.Lit = "x"\n',
        "restriction-no-follow.sdf3": _GOOD + "lexical restrictions\n  Exp\n",
        "priority-single.sdf3": _GOOD + "context-free priorities\n  Exp.Lit\n",
        "bnfc-style.sdf3": 'EAdd. Exp ::= Exp "+" Exp ;\n',
        "lalrpop-style.sdf3": 'S = { "x" };\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.sdf3")
    (folder / "3.sdf3").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_sdf3_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Expressions.sdf3")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Expressions.sdf3")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_sdf3_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Expressions.sdf3")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SDF3 .sdf3" in usage_text("0.0.0")

    bad = tmp_path / "bad.sdf3"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SDF3里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SDF3" in decision.stderr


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


def test_text_dialog_sdf3_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Expressions.sdf3")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == [
        "Expressions.txt"
    ]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Expressions.SDF3")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
