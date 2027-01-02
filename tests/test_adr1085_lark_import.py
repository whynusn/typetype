"""Lark .lark 导入（ADR-1085）。

盘点：PEG .peg（ADR-1083）
已认，唯同族的 Lark 解析器文
法 .lark 全路不认。严格对账
单元：规则 name: 备选、终端
NAME: 定义，备选 | 分隔并置
连接，前缀 ?/!、别名 ->
alias、优先级 .n、量词
?/*/+ 与 ~n..m、分组 () 与
可选 []、字符串与正则
/.../、字符类、指令
%import/%ignore/%declare/
%override/%extend，# 与 //
行注释，定义无收尾符、下一
定义头或指令即新单元，形不
符整份拒绝，文法抽成单个纯
文本 .txt 进同一缓存与文本
预览队列，只渲染不验证引
用、%import 不跟随；顶层拖
放/粘贴/命令行/转发、文本对
话框、文件夹内成员都认；压
缩包内成员不递归。测试数据
手写同形结构（含注释/GBK）。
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
%import common.WS
%ignore WS

start: expr
?expr: term
     | expr "+" term -> add
     | expr "-" term -> sub
?term: factor
     | term "*" factor -> mul
?factor: NUMBER
       | "(" expr ")"
NUMBER: /[0-9]+/
"""
_EXPECTED = [
    "Lark 文法 ArithExpr",
    "指令 %import common.WS",
    "结束",
    "指令 %ignore WS",
    "结束",
    "规则 start :",
    "  备选 expr",
    "结束",
    "规则 ?expr :",
    "  备选 term",
    '  备选 expr "+" term -> add',
    '  备选 expr "-" term -> sub',
    "结束",
    "规则 ?term :",
    "  备选 factor",
    '  备选 term "*" factor -> mul',
    "结束",
    "规则 ?factor :",
    "  备选 NUMBER",
    '  备选 "(" expr ")"',
    "结束",
    "终端 NUMBER :",
    "  备选 /[0-9]+/",
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.lark")
    assert _lines(path) == _EXPECTED


def test_prefix_alias_priority_quantifier_optional_and_comment(tmp_path):
    document = (
        '# 注释里的 "引号" 与 /正则/ 不算原子\n'
        "%import common (WS, NUMBER -> NUM)\n"
        "%declare _INDENT _DEDENT\n"
        '!sign.2: "+" | "-" |\n'
        'word: NAME~1..3 ["=" value] "温度"i\n'
        "pair: item~2 item~..4 item~3..\n"
        "NAME: /[A-Za-z_]\\w*/i\n"
        "DIGIT: [0-9]\n"
        "%override word: NAME\n"
        '%extend sign: "*"\n'
    )
    path = _write_doc(tmp_path / "Word.lark", document)
    lines = _lines(path)
    assert lines[0] == "Lark 文法 Word"
    assert "指令 %import common (WS, NUMBER -> NUM)" in lines
    assert "指令 %declare _INDENT _DEDENT" in lines
    assert "规则 !sign.2 :" in lines
    assert "  备选 （空）" in lines
    assert '  备选 NAME~1..3 [ "=" value ] "温度"i' in lines
    assert "  备选 item~2 item~..4 item~3.." in lines
    assert "  备选 /[A-Za-z_]\\w*/i" in lines
    assert "终端 DIGIT :" in lines
    assert "  备选 [0-9]" in lines
    assert "规则 %override word :" in lines
    assert "规则 %extend sign :" in lines
    assert lines[-1] == "结束"


def test_gbk_lark(tmp_path):
    document = _DOCUMENT.replace("// 算术表达式文法", "// 算术表达式文法（全部）")
    path = tmp_path / "ArithExpr.lark"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Lark 文法 ArithExpr"
    assert lines[-1] == "结束"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.lark": "",
        "comment-only.lark": "# 只有注释\n// 还是注释\n",
        "plain.lark": "这不是文法\n",
        "no-colon.lark": "expr term\n",
        "equals.lark": 'expr = "x"\n',
        "peg-style.lark": 'expr <- "x"\n',
        "dup-rule.lark": _DOCUMENT + 'start: "x"\n',
        "dup-terminal.lark": "start: NUMBER\nNUMBER: /[0-9]/\nNUMBER: /[0-9]/\n",
        "mixed-name.lark": 'Expr: "x"\n',
        "digit-name.lark": '1expr: "x"\n',
        "directive-only.lark": "%import common.WS\n%ignore WS\n",
        "bad-directive.lark": '%frobnicate WS\nstart: "x"\n',
        "bad-import.lark": '%import\nstart: "x"\n',
        "empty-declare.lark": '%declare\nstart: "x"\n',
        "unclosed-string.lark": 'start: "x\n',
        "empty-string.lark": 'start: ""\n',
        "bad-escape.lark": 'start: "\\q"\n',
        "unclosed-regex.lark": "start: /[0-9]+\n",
        "bad-regex-flag.lark": "start: /x/q\n",
        "dup-regex-flag.lark": "start: /x/ii\n",
        "unclosed-group.lark": 'start: ("x"\n',
        "empty-group.lark": "start: ()\n",
        "stray-close.lark": 'start: "x")\n',
        "unclosed-optional.lark": 'start: ["x"\n',
        "bad-optional.lark": 'start: ["x" **]\n',
        "reversed-class.lark": "start: [z-a]\n",
        "double-quantifier.lark": 'start: "x"**\n',
        "spaced-quantifier.lark": 'start: "x" *\n',
        "reversed-quantifier.lark": 'start: "x"~3..1\n',
        "empty-quantifier.lark": 'start: "x"~..\n',
        "bad-alias.lark": 'start: "x" -> 1bad\n',
        "bad-priority.lark": 'start.x: "x"\n',
        "non-ascii-name.lark": '表达式: "x"\n',
        "non-ascii-bare.lark": "start: 表达式\n",
        "trailing-junk.lark": 'start: "x"\n@\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.lark")
    (folder / "3.lark").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_lark_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ArithExpr.lark")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ArithExpr.lark")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_lark_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.lark")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Lark .lark" in usage_text("0.0.0")

    bad = tmp_path / "bad.lark"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Lark里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Lark" in decision.stderr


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


def test_text_dialog_lark_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.lark")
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
    path = _write_doc(tmp_path / "ArithExpr.LARK")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
