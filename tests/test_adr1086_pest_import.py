"""Pest .pest 导入（ADR-1086）。

盘点：Lark .lark（ADR-1085）
已认，唯同族的 Rust Pest 解析
器文法 .pest 全路不认。严格对
账单元：规则 name = 修饰
{ 表达式 }、修饰 _/@/$/! 至
多一个，备选 | 分隔、序列 ~
连接，前缀 !/&，后缀 ?/*/+ 与
{n}/{n,}/{,m}/{n,m}，字符串
与不分大小写 ^"..."、字符区
间 'a'..'z'、分组 ()、栈操
作 PUSH(...)/PEEK[..]/
PEEK_ALL/DROP，// 行注释与
/* */ 块注释可嵌套，形不符
整份拒绝，文法抽成单个纯文
本 .txt 进同一缓存与文本预
览队列，只渲染不验证引用；
顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都
认；压缩包内成员不递归。测
试数据手写同形结构（含注释/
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


_DOCUMENT = """// 算术表达式文法
WHITESPACE = _{ " " | "\\t" }
number = @{ ASCII_DIGIT+ }
expr = { term ~ (("+" | "-") ~ term)* }
term = { factor ~ (("*" | "/") ~ factor)* }
factor = { number | "(" ~ expr ~ ")" }
"""
_EXPECTED = [
    "Pest 文法 ArithExpr",
    "规则 WHITESPACE = _",
    '  备选 " "',
    '  备选 "\\t"',
    "结束",
    "规则 number = @",
    "  备选 ASCII_DIGIT+",
    "结束",
    "规则 expr =",
    '  备选 term ~ ( ( "+" | "-" ) ~ term )*',
    "结束",
    "规则 term =",
    '  备选 factor ~ ( ( "*" | "/" ) ~ factor )*',
    "结束",
    "规则 factor =",
    "  备选 number",
    '  备选 "(" ~ expr ~ ")"',
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.pest")
    assert _lines(path) == _EXPECTED


def test_modifier_insensitive_range_bounds_prefix_stack_and_comment(tmp_path):
    document = (
        '/* 外层 /* 内层 "引号" */ 仍是注释 */\n'
        'word = ${ ^"温度" ~ (!"end" ~ ANY){1,} }\n'
        "pair = !{ item{2} ~ item{,3} ~ item{2,4} ~ &'x'..'y' }\n"
        "lower = { 'a'..'z' | '\\u{4e2d}'..'\\u{6587}' }\n"
        "quoted = { PUSH( word ) ~ PEEK[-1..] ~ PEEK_ALL ~ DROP }\n"
    )
    path = _write_doc(tmp_path / "Word.pest", document)
    lines = _lines(path)
    assert lines[0] == "Pest 文法 Word"
    assert "规则 word = $" in lines
    assert '  备选 ^"温度" ~ ( !"end" ~ ANY ){1,}' in lines
    assert "规则 pair = !" in lines
    assert "  备选 item{2} ~ item{,3} ~ item{2,4} ~ &'x'..'y'" in lines
    assert "  备选 'a'..'z'" in lines
    assert "  备选 '\\u{4e2d}'..'\\u{6587}'" in lines
    assert "  备选 PUSH( word ) ~ PEEK[-1..] ~ PEEK_ALL ~ DROP" in lines
    assert lines[-1] == "结束"


def test_gbk_pest(tmp_path):
    document = _DOCUMENT.replace("// 算术表达式文法", "// 算术表达式文法（全部）")
    path = tmp_path / "ArithExpr.pest"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Pest 文法 ArithExpr"
    assert lines[-1] == "结束"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.pest": "",
        "comment-only.pest": "// 只有注释\n/* 还是注释 */\n",
        "plain.pest": "这不是文法\n",
        "lark-style.pest": 'expr: "x"\n',
        "peg-style.pest": 'expr <- "x"\n',
        "no-braces.pest": 'expr = "x"\n',
        "dup-rule.pest": _DOCUMENT + 'expr = { "x" }\n',
        "stack-name.pest": 'PUSH = { "x" }\n',
        "digit-name.pest": '1expr = { "x" }\n',
        "bad-modifier.pest": 'expr = # { "x" }\n',
        "double-modifier.pest": 'expr = @@ { "x" }\n',
        "empty-rule.pest": "expr = { }\n",
        "unclosed-rule.pest": 'expr = { "x"\n',
        "unclosed-string.pest": 'expr = { "x }\n',
        "bad-escape.pest": 'expr = { "\\q" }\n',
        "bad-unicode-escape.pest": 'expr = { "\\u{d800}" }\n',
        "bare-char.pest": "expr = { 'a' }\n",
        "reversed-range.pest": "expr = { 'z'..'a' }\n",
        "empty-char.pest": "expr = { ''..'a' }\n",
        "double-quantifier.pest": 'expr = { "x"** }\n',
        "reversed-bounds.pest": 'expr = { "x"{3,1} }\n',
        "empty-bounds.pest": 'expr = { "x"{} }\n',
        "comma-bounds.pest": 'expr = { "x"{,} }\n',
        "double-prefix.pest": 'expr = { !!"x" }\n',
        "juxtaposition.pest": 'expr = { "x" "y" }\n',
        "trailing-choice.pest": 'expr = { "x" | }\n',
        "leading-choice.pest": 'expr = { | "x" }\n',
        "empty-group.pest": "expr = { () }\n",
        "unclosed-group.pest": 'expr = { ("x" }\n',
        "unclosed-comment.pest": '/* 没关\nexpr = { "x" }\n',
        "push-no-parens.pest": "expr = { PUSH }\n",
        "peek-no-range.pest": "expr = { PEEK[1] }\n",
        "non-ascii-name.pest": '表达式 = { "x" }\n',
        "non-ascii-bare.pest": "expr = { 表达式 }\n",
        "trailing-junk.pest": 'expr = { "x" }\n@\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.pest")
    (folder / "3.pest").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_pest_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ArithExpr.pest")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ArithExpr.pest")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_pest_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.pest")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Pest .pest" in usage_text("0.0.0")

    bad = tmp_path / "bad.pest"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Pest里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Pest" in decision.stderr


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


def test_text_dialog_pest_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.pest")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ArithExpr.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.PEST")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
