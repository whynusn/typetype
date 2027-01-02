"""Marpa .slif 导入（ADR-1115）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/ocamllex/Jison/
Coco/R/SableCC/LALRPOP/
BNFC/SDF3/Rascal/Alex/
JJTree/Lezer/Lemon/Pegen
等，唯 Marpa 的 Scanless
DSL 文法 .slif 全路不认。
严格对账单元：G1 规则
（符号 ::= 分支序列，| 与
|| 分隔，分支是符号/尖括
号符号/'字面量' 序列加副
词 action/bless/rank/
assoc/name/null-ranking；
量词规则条目+/* 可带
separator/proper）、L0 词
素规则（符号 ~ 模式序列，
模式含符号/'字面量'/字符
类与量词 ?/*/+，| 分隔）、
:start/:default/:discard/
:lexeme 声明、lexeme/
discard default、event 事
件、inaccessible 默认；
形不符整份拒绝，文法抽成
单个纯文本 .txt 进同一缓
存与文本预览队列，不执行
动作、不验证引用；顶层拖
放/粘贴/命令行/转发、文
本对话框、文件夹内成员都
认；压缩包内成员不递归。
测试数据手写同形结构（含
注释/GBK）。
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


_DOCUMENT = """# 计算器文法
:default ::= action => [values]
:start ::= Expression
Expression ::= Term
    | Expression '+' Term action => do_add
    | Expression '-' Term action => do_subtract
Term ::= Factor
    | Term '*' Factor action => do_multiply
Factor ::= Number
    | '(' Expression ')' action => do_paren assoc => group
Number ~ [\\d]+
:discard ~ whitespace
whitespace ~ [\\s]+
"""
_EXPECTED = [
    "Marpa 文法 calc",
    "默认 action => [values]",
    "起始符号 Expression",
    "规则 Expression ::= Term | Expression '+' Term action => do_add"
    " | Expression '-' Term action => do_subtract",
    "规则 Term ::= Factor | Term '*' Factor action => do_multiply",
    "规则 Factor ::= Number | '(' Expression ')' action => do_paren assoc => group",
    "词素 Number ~ [\\d]+",
    "丢弃 whitespace",
    "词素 whitespace ~ [\\s]+",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "calc.slif")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "inaccessible is warn by default\n"
        "lexeme default = latm => 1 forgiving => 1\n"
        "discard default = event => 'discard ws'\n"
        ":default ::= action => [name, values] bless => Calc::Node\n"
        ":start ::= <start symbol>\n"
        "event 'done expr' = completed Expression\n"
        "event predicted_term = predicted Term\n"
        "event empty_items = nulled MaybeItems\n"
        ":lexeme ~ Number pause => before event => 'before number'"
        " priority => 2\n"
        "<start symbol> ::= Expression\n"
        "Expression ::= Term rank => 1 name => 'expr'\n"
        "    || Expression '+' Term assoc => left null-ranking => low\n"
        "Items ::= Item+ separator => ',' proper => 1\n"
        "MaybeItems ::= Item*\n"
        "Term ::= Number | <quoted string>\n"
        "Number ~ [\\d]+ | [+-]? [\\d]+ '.' [\\d]*\n"
        "<quoted string> ~ '\"' [^\"]* '\"'\n"
        ":discard ~ [\\s]+ event => ws\n"
    )
    path = _write_doc(tmp_path / "full.slif", document)
    lines = _lines(path)
    assert lines[0] == "Marpa 文法 full"
    assert "不可达符号默认 warn" in lines
    assert "词素默认 latm => 1 forgiving => 1" in lines
    assert "丢弃默认 event => 'discard ws'" in lines
    assert "默认 action => [name, values] bless => Calc::Node" in lines
    assert "起始符号 <start symbol>" in lines
    assert "事件 'done expr' = completed Expression" in lines
    assert "事件 predicted_term = predicted Term" in lines
    assert "事件 empty_items = nulled MaybeItems" in lines
    assert (
        "词素声明 Number pause => before event => 'before number' priority => 2"
    ) in lines
    assert (
        "规则 Expression ::= Term rank => 1 name => 'expr'"
        " || Expression '+' Term assoc => left null-ranking => low"
    ) in lines
    assert "规则 Items ::= Item+ separator => ',' proper => 1" in lines
    assert "规则 MaybeItems ::= Item*" in lines
    assert "词素 Number ~ [\\d]+ | [+-]? [\\d]+ '.' [\\d]*" in lines
    assert lines[-1] == "丢弃 [\\s]+ event => ws"


def test_minimal_grammar(tmp_path):
    document = "start ::= Number\nNumber ~ [0-9]+\n"
    path = _write_doc(tmp_path / "bare.slif", document)
    assert _lines(path) == [
        "Marpa 文法 bare",
        "规则 start ::= Number",
        "词素 Number ~ [0-9]+",
    ]


def test_gbk_marpa(tmp_path):
    document = _DOCUMENT.replace("# 计算器文法", "# 计算器文法（全部）")
    path = tmp_path / "calc.slif"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Marpa 文法 calc"
    assert lines[-1] == _EXPECTED[-1]


_RULE = "start ::= Number\nNumber ~ [0-9]+\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.slif": "",
        "comments-only.slif": "# 只有注释\n",
        "prose.slif": "这不是 文法\nhello world\n",
        "no-rule.slif": ":start ::= Expression\n",
        "missing-op.slif": "start Number\n",
        "empty-alt.slif": "start ::=\n",
        "trailing-bar.slif": "start ::= Number |\n",
        "dup-start.slif": ":start ::= A\n:start ::= B\n" + _RULE,
        "dup-default.slif": ":default ::= action => [values]\n"
        ":default ::= bless => Node\n" + _RULE,
        "dup-lexeme-default.slif": "lexeme default = latm => 1\n"
        "lexeme default = forgiving => 1\n" + _RULE,
        "dup-inaccessible.slif": "inaccessible is ok by default\n"
        "inaccessible is warn by default\n" + _RULE,
        "dup-event.slif": "event done = completed start\n"
        "event done = predicted start\n" + _RULE,
        "dup-lexeme-decl.slif": ":lexeme ~ Number\n:lexeme ~ Number\n" + _RULE,
        "dup-discard.slif": ":discard ~ whitespace\n:discard ~ whitespace\n" + _RULE,
        "dup-adverb.slif": "start ::= Number rank => 1 rank => 2\n",
        "unknown-directive.slif": ":lexer ~ Number\n" + _RULE,
        "unknown-adverb.slif": "start ::= Number foo => bar\n",
        "separator-normal.slif": "start ::= Number separator => ','\n",
        "pause-g1.slif": "start ::= Number pause => before\n",
        "bad-assoc.slif": "start ::= Number assoc => middle\n",
        "bad-proper.slif": "start ::= Number+ proper => 2\n",
        "bad-latm.slif": "lexeme default = latm => 3\n" + _RULE,
        "bad-rank.slif": "start ::= Number rank => high\n",
        "empty-string.slif": "start ::= ''\n",
        "unclosed-string.slif": "start ::= 'abc\n",
        "unclosed-class.slif": "start ::= Number\nNumber ~ [0-9\n",
        "unclosed-angle.slif": "start ::= <quoted string\n",
        "quantified-alt.slif": "start ::= Number+ | Term\n",
        "quantified-not-alone.slif": "start ::= Term Number+\n",
        "spaced-quantifier.slif": "start ::= Number +\n",
        "g1-class.slif": "start ::= [0-9]\n",
        "l0-loosen.slif": "start ::= Number\nNumber ~ [0-9] || [a-z]\n",
        "g1-l0-same.slif": "Number ::= Term\nNumber ~ [0-9]+\n",
        "bad-event-kind.slif": "event done = finished start\n" + _RULE,
        "bad-inaccessible.slif": "inaccessible is silent by default\n" + _RULE,
        "lexeme-default-arrow.slif": "lexeme default => latm => 1\n" + _RULE,
        "empty-action-array.slif": ":default ::= action => []\n" + _RULE,
        "dup-action-array.slif": ":default ::= action => [name, name]\n" + _RULE,
        "start-two-symbols.slif": ":start ::= A B\n" + _RULE,
        "action-no-value.slif": "start ::= Number action =>\n",
        "trailing.slif": _RULE + "123\n",
        "pegen-style.slif": "start: NUMBER\n",
        "lemon-style.slif": "input ::= expr.\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.slif")
    (folder / "3.slif").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_marpa_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "calc.slif")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "calc.slif")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_marpa_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "calc.slif")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Marpa .slif" in usage_text("0.0.0")

    bad = tmp_path / "bad.slif"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Marpa里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Marpa" in decision.stderr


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


def test_text_dialog_marpa_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "calc.slif")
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
    path = _write_doc(tmp_path / "calc.SLIF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
