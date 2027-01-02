"""Ohm .ohm 导入（ADR-1089）。

盘点：Peggy .pegjs/.peggy
（ADR-1088）已认，唯同族的
Ohm（PEG 变体）解析器文法
.ohm 全路不认。严格对账单
元：一份文件一个或多个文法
Name (<: Super)? { 规则* }，
规则 name (<形参>)? (描述)?
(=|:=|+=) 备选，备选 |
分隔（首个可省）、序列空白
并置、备选末 -- 情形名，:=
备选可为超类拼接 ...，元素
前缀 &/~/ # 至多一个，主体
含规则引用（可带 <实参>）、
终结符、终结符区间、分组，
后缀 ?/*/+ 至多一个，// 与
/* */ 注释，规则名首字母大
小写分句法/词法，形不符整份
拒绝，文法抽成单个纯文本
.txt 进同一缓存与文本预览队
列，只渲染不验证引用与超
类；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成
员都认；压缩包内成员不递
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


_DOCUMENT = """// 算术表达式文法
Arithmetic {
  Expr = AddExp
  AddExp
    = AddExp "+" MulExp  -- plus
    | AddExp "-" MulExp  -- minus
    | MulExp
  MulExp
    = MulExp "*" PriExp  -- times
    | PriExp
  PriExp
    = "(" Expr ")"  -- paren
    | number
  number = digit+
  ident (an identifier)
    = ~keyword letter alnum*
  keyword = "if" | "else"
}
"""
_EXPECTED = [
    "Ohm 文法 Arith",
    "文法 Arithmetic",
    "句法规则 Expr =",
    "  备选 AddExp",
    "结束",
    "句法规则 AddExp =",
    '  备选 AddExp "+" MulExp -- plus',
    '  备选 AddExp "-" MulExp -- minus',
    "  备选 MulExp",
    "结束",
    "句法规则 MulExp =",
    '  备选 MulExp "*" PriExp -- times',
    "  备选 PriExp",
    "结束",
    "句法规则 PriExp =",
    '  备选 "(" Expr ")" -- paren',
    "  备选 number",
    "结束",
    "词法规则 number =",
    "  备选 digit+",
    "结束",
    "词法规则 ident (an identifier) =",
    "  备选 ~keyword letter alnum*",
    "结束",
    "词法规则 keyword =",
    '  备选 "if"',
    '  备选 "else"',
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "Arith.ohm")
    assert _lines(path) == _EXPECTED


def test_inheritance_splice_params_lexify_and_range(tmp_path):
    document = (
        "Base {\n"
        "  comment = multiLineComment\n"
        '  keyword = "if"\n'
        "}\n"
        "/* 子文法 */\n"
        "Child <: Base {\n"
        "  comment := ... | singleLineComment\n"
        '  keyword += "def"\n'
        "  Repeat<x> = x x\n"
        '  Items = ListOf<item, ",">\n'
        '  KeyAndValue = #(letter alnum+) ":" #(digit+)\n'
        '  letterRange = "a".."z" | "\\u{1F600}".."\\u{1F64F}"\n'
        '  ci = caseInsensitive<"ohm"> &letter\n'
        '  温度 = "温度" digit+\n'
        "}\n"
    )
    path = _write_doc(tmp_path / "Child.ohm", document)
    lines = _lines(path)
    assert lines[0] == "Ohm 文法 Child"
    assert "文法 Base" in lines
    assert "文法 Child <: Base" in lines
    assert "词法规则 comment :=" in lines
    assert "  备选 ..." in lines
    assert "  备选 singleLineComment" in lines
    assert "词法规则 keyword +=" in lines
    assert "句法规则 Repeat<x> =" in lines
    assert "  备选 x x" in lines
    assert '  备选 ListOf<item, ",">' in lines
    assert '  备选 #( letter alnum+ ) ":" #( digit+ )' in lines
    assert '  备选 "a".."z"' in lines
    assert '  备选 "\\u{1F600}".."\\u{1F64F}"' in lines
    assert '  备选 caseInsensitive<"ohm"> &letter' in lines
    assert "规则 温度 =" in lines
    assert '  备选 "温度" digit+' in lines
    assert lines[-1] == "结束"


def test_gbk_ohm(tmp_path):
    document = _DOCUMENT.replace("// 算术表达式文法", "// 算术表达式文法（全部）")
    path = tmp_path / "Arith.ohm"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Ohm 文法 Arith"
    assert lines[-1] == "结束"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.ohm": "",
        "comment-only.ohm": "// 只有注释\n",
        "plain.ohm": "这不是文法\n",
        "no-braces.ohm": 'Expr = "x"\n',
        "empty-grammar.ohm": "G {}\n",
        "unclosed-grammar.ohm": 'G { Expr = "x"\n',
        "dup-grammar.ohm": 'G { a = "x" }\nG { b = "y" }\n',
        "dup-rule.ohm": 'G { a = "x"\n a = "y" }\n',
        "dup-param.ohm": "G { R<x, x> = x }\n",
        "dup-case.ohm": 'G { A = "x" -- one | "y" -- one }\n',
        "no-eq.ohm": 'G { Expr "x" }\n',
        "digit-name.ohm": 'G { 1expr = "x" }\n',
        "empty-rule.ohm": "G { Expr = }\n",
        "trailing-choice.ohm": 'G { Expr = "x" | }\n',
        "empty-group.ohm": "G { Expr = () }\n",
        "unclosed-group.ohm": 'G { Expr = ("x" }\n',
        "unclosed-string.ohm": 'G { Expr = "x }\n',
        "single-quote.ohm": "G { Expr = 'x' }\n",
        "bad-escape.ohm": 'G { Expr = "\\q" }\n',
        "bad-unicode-escape.ohm": 'G { Expr = "\\u{d800}" }\n',
        "reversed-range.ohm": 'G { a = "z".."a" }\n',
        "long-range-end.ohm": 'G { a = "ab".."z" }\n',
        "double-prefix.ohm": 'G { a = ~~"x" }\n',
        "double-suffix.ohm": 'G { a = "x"*+ }\n',
        "splice-in-define.ohm": 'G { a = ... | "x" }\n',
        "splice-in-extend.ohm": 'G { a += ... | "x" }\n',
        "splice-in-group.ohm": "G { a := (... | b) }\n",
        "case-in-group.ohm": 'G { A = ("x" -- one) }\n',
        "unclosed-comment.ohm": '/* 未闭合\nG { a = "x" }\n',
        "trailing-junk.ohm": 'G { a = "x" }\n@\n',
        "peggy-style.ohm": 'expr = "x" / "y"\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.ohm")
    (folder / "3.ohm").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_ohm_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Arith.ohm")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Arith.ohm")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_ohm_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Arith.ohm")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Ohm .ohm" in usage_text("0.0.0")

    bad = tmp_path / "bad.ohm"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Ohm里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Ohm" in decision.stderr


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


def test_text_dialog_ohm_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Arith.ohm")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Arith.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Arith.OHM")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
