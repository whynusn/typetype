"""Nearley .ne 导入（ADR-1087）。

盘点：Pest .pest（ADR-1086）
已认，唯同族的 Nearley 解析
器文法 .ne 全路不认。严格对
账单元：规则 name -> 备选，
备选 | 分隔、序列空白并置，
符号含非终结名、字符串、字
符类 [...]、词元 %name、空
符号 null、分组 ()、宏定义
name[X, Y] 与宏调用
name[符号]，EBNF 后缀
:?/:*/:+，备选末后处理
{% %}、顶层指令
@builtin/@include/@lexer/
@preprocessor 与 JS 代码块
@{ %}，# 行注释，形不符整
份拒绝，文法抽成单个纯文本
.txt 进同一缓存与文本预览队
列，只渲染不验证引用、不执
行代码；顶层拖放/粘贴/命令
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


_DOCUMENT = """# 算术表达式文法
@builtin "number.ne"
main -> expression {% id %}
expression -> term (("+" | "-") term):*
term -> factor (("*" | "/") factor):*
factor -> number | "(" expression ")"
"""
_EXPECTED = [
    "Nearley 文法 ArithExpr",
    '指令 @builtin "number.ne"',
    "规则 main ->",
    "  备选 expression {% id %}",
    "结束",
    "规则 expression ->",
    '  备选 term ( ( "+" | "-" ) term ):*',
    "结束",
    "规则 term ->",
    '  备选 factor ( ( "*" | "/" ) factor ):*',
    "结束",
    "规则 factor ->",
    "  备选 number",
    '  备选 "(" expression ")"',
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.ne")
    assert _lines(path) == _EXPECTED


def test_macro_token_class_null_code_and_directives(tmp_path):
    document = (
        "@{ const moo = require('moo'); # 代码内井号不是注释 %}\n"
        "@lexer lexer\n"
        "@preprocessor typescript\n"
        '@include "extra.ne"\n'
        'pair[X] -> X "," X {% d => [d[0], d[2]] %}\n'
        "main -> pair[%word] [a-zA-Z_] [^0-9] null\n"
        "word -> '温度' [一-龥]:+ item:?\n"
        "main -> pair[number]\n"
    )
    path = _write_doc(tmp_path / "Word.ne", document)
    lines = _lines(path)
    assert lines[0] == "Nearley 文法 Word"
    assert "代码块 @{ const moo = require('moo'); # 代码内井号不是注释 %}" in lines
    assert "指令 @lexer lexer" in lines
    assert "指令 @preprocessor typescript" in lines
    assert '指令 @include "extra.ne"' in lines
    assert "规则 pair[X] ->" in lines
    assert '  备选 X "," X {% d => [d[0], d[2]] %}' in lines
    assert "  备选 pair[%word] [a-zA-Z_] [^0-9] null" in lines
    assert "  备选 '温度' [一-龥]:+ item:?" in lines
    assert lines.count("规则 main ->") == 2
    assert lines[-1] == "结束"


def test_gbk_nearley(tmp_path):
    document = _DOCUMENT.replace("# 算术表达式文法", "# 算术表达式文法（全部）")
    path = tmp_path / "ArithExpr.ne"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Nearley 文法 ArithExpr"
    assert lines[-1] == "结束"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.ne": "",
        "comment-only.ne": "# 只有注释\n",
        "directive-only.ne": '@builtin "number.ne"\n',
        "plain.ne": "这不是文法\n",
        "pest-style.ne": 'expr = { "x" }\n',
        "lark-style.ne": 'expr: "x"\n',
        "peg-style.ne": 'expr <- "x"\n',
        "no-arrow.ne": 'expr "x"\n',
        "digit-name.ne": '1expr -> "x"\n',
        "empty-rule.ne": "expr ->\n",
        "trailing-choice.ne": 'expr -> "x" |\n',
        "leading-choice.ne": 'expr -> | "x"\n',
        "empty-group.ne": "expr -> ()\n",
        "unclosed-group.ne": 'expr -> ("x"\n',
        "unclosed-string.ne": 'expr -> "x\n',
        "bad-escape.ne": 'expr -> "\\q"\n',
        "bad-unicode-escape.ne": 'expr -> "\\u{d800}"\n',
        "reversed-class.ne": "expr -> [z-a]\n",
        "empty-class.ne": "expr -> []\n",
        "unclosed-class.ne": "expr -> [a-z\n",
        "double-suffix.ne": 'expr -> "x":*:+\n',
        "bad-suffix.ne": 'expr -> "x":2\n',
        "bare-percent.ne": "expr -> %\n",
        "empty-macro-def.ne": 'pair[] -> "x"\n',
        "dup-macro-param.ne": "pair[X, X] -> X\n",
        "empty-macro-call.ne": "main -> pair[]\n",
        "unclosed-postprocessor.ne": 'expr -> "x" {% id\n',
        "empty-postprocessor.ne": 'expr -> "x" {% %}\n',
        "unclosed-code.ne": '@{ const x = 1;\nexpr -> "x"\n',
        "unknown-directive.ne": '@export "x"\nexpr -> "x"\n',
        "builtin-no-string.ne": '@builtin number\nexpr -> "x"\n',
        "lexer-no-name.ne": '@lexer\nexpr -> "x"\n',
        "non-ascii-name.ne": '表达式 -> "x"\n',
        "non-ascii-bare.ne": "expr -> 表达式\n",
        "trailing-junk.ne": 'expr -> "x"\n@\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.ne")
    (folder / "3.ne").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_nearley_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ArithExpr.ne")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ArithExpr.ne")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_nearley_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.ne")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Nearley .ne" in usage_text("0.0.0")

    bad = tmp_path / "bad.ne"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Nearley里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Nearley" in decision.stderr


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


def test_text_dialog_nearley_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.ne")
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
    path = _write_doc(tmp_path / "ArithExpr.NE")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
