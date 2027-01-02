"""Coco/R .atg 导入（ADR-1104）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/Jison 等，唯 Coco/R
文法规格 .atg 全路不认。严格
对账单元：COMPILER 名开头，
CHARACTERS 字符集、TOKENS
记号、PRAGMAS 指示、
COMMENTS FROM…TO…注释定
界、IGNORE 忽略字符、
PRODUCTIONS 产生式各节，
END 名. 结尾且名一致；形不
符整份拒绝，文法抽成单个纯
文本 .txt 进同一缓存与文本
预览队列，语义动作只标存在
不执行；顶层拖放/粘贴/命令
行/转发、文本对话框、文件
夹内成员都认；压缩包内成员
不递归。测试数据手写同形结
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


_DOCUMENT = """/* 表达式 */
COMPILER Expr
CHARACTERS
  letter = 'a'..'z' + 'A'..'Z'.
  digit = '0'..'9'.
  cr = '\\r'.
  lf = '\\n'.
  tab = '\\t'.
TOKENS
  number = digit {digit}.
  ident = letter {letter | digit}.
COMMENTS FROM "/*" TO "*/" NESTED
COMMENTS FROM "//" TO lf
IGNORE cr + lf + tab
PRODUCTIONS
  Expr = Term {("+" | "-") Term}.
  Term = Factor {("*" | "/") Factor}.
  Factor = number | ident | "(" Expr ")".
END Expr.
"""
_EXPECTED = [
    "Coco/R 文法 Expr",
    "编译器 Expr",
    "字符集 letter = 'a'..'z' + 'A'..'Z'",
    "字符集 digit = '0'..'9'",
    "字符集 cr = '\\r'",
    "字符集 lf = '\\n'",
    "字符集 tab = '\\t'",
    "记号 number = digit { digit }",
    "记号 ident = letter { letter | digit }",
    '注释定界 FROM "/*" TO "*/" NESTED',
    '注释定界 FROM "//" TO lf',
    "忽略字符 IGNORE cr + lf + tab",
    '产生式 Expr = Term { ( "+" | "-" ) Term }',
    '产生式 Term = Factor { ( "*" | "/" ) Factor }',
    '产生式 Factor = number | ident | "(" Expr ")"',
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_expression(tmp_path):
    path = _write_doc(tmp_path / "Expr.atg")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "COMPILER Full (. Init(); .)\n"
        "CHARACTERS\n"
        "  letter = 'a'..'z'.\n"
        '  vowel = "aeiou".\n'
        "  consonant = letter - vowel.\n"
        "  digit = '0'..'9'.\n"
        "TOKENS\n"
        '  ident = letter {letter | digit} CONTEXT ("x").\n'
        "  number.\n"
        "PRAGMAS\n"
        '  trace = "$" letter (. Trace(); .) .\n'
        "PRODUCTIONS\n"
        "  Full <int n> (. int x; .) = WEAK ident [number] "
        "{ANY | SYNC} IF (x > 0) Item <ref n> "
        "(. Use(\".)\"); .) 'z'.\n"
        "  Item = ident | number.\n"
        "END Full.\n"
    )
    path = _write_doc(tmp_path / "full.atg", document)
    lines = _lines(path)
    assert lines[0] == "Coco/R 文法 full"
    assert "编译器 Full (. 代码 .)" in lines
    assert '字符集 vowel = "aeiou"' in lines
    assert "字符集 consonant = letter - vowel" in lines
    assert '记号 ident = letter { letter | digit } CONTEXT ( "x" )' in lines
    assert "记号 number" in lines
    assert '指示 trace = "$" letter (. 代码 .)' in lines
    assert (
        "产生式 Full <int n> (. 代码 .) = WEAK ident [ number ] "
        "{ ANY | SYNC } IF ( 代码 ) Item <ref n> (. 代码 .) 'z'"
    ) in lines
    assert lines[-1] == "产生式 Item = ident | number"


def test_productions_only(tmp_path):
    document = 'COMPILER Bare\nPRODUCTIONS\n  Bare = "x".\nEND Bare.\n'
    path = _write_doc(tmp_path / "bare.atg", document)
    assert _lines(path) == [
        "Coco/R 文法 bare",
        "编译器 Bare",
        '产生式 Bare = "x"',
    ]


def test_gbk_atg(tmp_path):
    document = _DOCUMENT.replace("/* 表达式 */", "/* 表达式文法 */")
    path = tmp_path / "Expr.atg"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Coco/R 文法 Expr"
    assert lines[-1] == _EXPECTED[-1]


_GOOD = 'COMPILER S\nPRODUCTIONS\n  S = "x".\nEND S.\n'


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.atg": "",
        "comments-only.atg": "/* 只有注释 */\n",
        "prose.atg": "这不是 文法\nhello world\n",
        "lowercase.atg": _GOOD.replace("COMPILER", "compiler"),
        "no-end.atg": 'COMPILER S\nPRODUCTIONS\n  S = "x".\n',
        "end-mismatch.atg": _GOOD.replace("END S.", "END T."),
        "end-no-dot.atg": _GOOD.replace("END S.", "END S"),
        "trailing.atg": _GOOD + "extra\n",
        "no-productions.atg": "COMPILER S\nTOKENS\n  t.\nEND S.\n",
        "empty-section.atg": (
            'COMPILER S\nCHARACTERS\nPRODUCTIONS\n  S = "x".\nEND S.\n'
        ),
        "section-dup.atg": (
            "COMPILER S\nCHARACTERS\n  a = 'a'.\n"
            "CHARACTERS\n  b = 'b'.\n"
            'PRODUCTIONS\n  S = "x".\nEND S.\n'
        ),
        "ignore-dup.atg": (
            "COMPILER S\nCHARACTERS\n  a = 'a'.\n"
            "IGNORE a\nIGNORE a\n"
            'PRODUCTIONS\n  S = "x".\nEND S.\n'
        ),
        "dup-name.atg": ('COMPILER S\nTOKENS\n  S.\nPRODUCTIONS\n  S = "x".\nEND S.\n'),
        "dup-charset.atg": (
            "COMPILER S\nCHARACTERS\n  a = 'a'.\n  a = 'b'.\n"
            'PRODUCTIONS\n  S = "x".\nEND S.\n'
        ),
        "charset-ref-undefined.atg": (
            "COMPILER S\nTOKENS\n  t = missing.\nPRODUCTIONS\n  S = t.\nEND S.\n"
        ),
        "prod-ref-undefined.atg": ("COMPILER S\nPRODUCTIONS\n  S = missing.\nEND S.\n"),
        "weak-production.atg": (
            'COMPILER S\nPRODUCTIONS\n  S = WEAK T.\n  T = "x".\nEND S.\n'
        ),
        "pragma-no-action.atg": (
            'COMPILER S\nPRAGMAS\n  p = "x".\nPRODUCTIONS\n  S = "x".\nEND S.\n'
        ),
        "token-no-dot.atg": (
            'COMPILER S\nTOKENS\n  t = "x"\nPRODUCTIONS\n  S = t.\nEND S.\n'
        ),
        "production-no-eq.atg": 'COMPILER S\nPRODUCTIONS\n  S "x".\nEND S.\n',
        "production-no-dot.atg": 'COMPILER S\nPRODUCTIONS\n  S = "x"\nEND S.\n',
        "empty-expression.atg": "COMPILER S\nPRODUCTIONS\n  S = .\nEND S.\n",
        "empty-alternative.atg": ('COMPILER S\nPRODUCTIONS\n  S = "x" | .\nEND S.\n'),
        "empty-group.atg": "COMPILER S\nPRODUCTIONS\n  S = ().\nEND S.\n",
        "unclosed-string.atg": 'COMPILER S\nPRODUCTIONS\n  S = "x.\nEND S.\n',
        "empty-string.atg": 'COMPILER S\nPRODUCTIONS\n  S = "".\nEND S.\n',
        "unclosed-action.atg": (
            'COMPILER S\nPRODUCTIONS\n  S = (. code . "x".\nEND S.\n'
        ),
        "empty-action.atg": ('COMPILER S\nPRODUCTIONS\n  S = (. .) "x".\nEND S.\n'),
        "unclosed-attrs.atg": ('COMPILER S\nPRODUCTIONS\n  S <int = "x".\nEND S.\n'),
        "empty-attrs.atg": 'COMPILER S\nPRODUCTIONS\n  S <> = "x".\nEND S.\n',
        "unclosed-comment.atg": "/* 未闭合\n" + _GOOD,
        "keyword-name.atg": ('COMPILER S\nPRODUCTIONS\n  TOKENS = "x".\nEND S.\n'),
        "comments-no-to.atg": (
            'COMPILER S\nCOMMENTS FROM "/*"\nPRODUCTIONS\n  S = "x".\nEND S.\n'
        ),
        "ignore-undefined.atg": (
            'COMPILER S\nIGNORE missing\nPRODUCTIONS\n  S = "x".\nEND S.\n'
        ),
        "if-empty.atg": ('COMPILER S\nPRODUCTIONS\n  S = IF () "x".\nEND S.\n'),
        "set-range-mismatch.atg": (
            "COMPILER S\nCHARACTERS\n  a = 'a'..\"z\".\n"
            'PRODUCTIONS\n  S = "x".\nEND S.\n'
        ),
        "unknown-char.atg": "COMPILER S\nPRODUCTIONS\n  S = $.\nEND S.\n",
        "number-factor.atg": "COMPILER S\nPRODUCTIONS\n  S = 123.\nEND S.\n",
        "jison-style.atg": "%%\ns: A ;\n",
        "bison-style.atg": "%token NUM\n%%\ns: NUM ;\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.atg")
    (folder / "3.atg").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_atg_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Expr.atg")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Expr.atg")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_atg_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Expr.atg")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Coco/R .atg" in usage_text("0.0.0")

    bad = tmp_path / "bad.atg"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Coco/R里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Coco/R" in decision.stderr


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


def test_text_dialog_atg_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Expr.atg")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Expr.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Expr.ATG")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
