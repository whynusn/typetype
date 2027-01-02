"""ocamllex .mll 导入（ADR-1102）。

盘点：Menhir .mly（ADR-1101）已
认，唯与之配对的 ocamllex（OCaml
词法分析器生成器）词法规格 .mll
全路不认。严格对账单元：可选
{ 头代码 }、let 正则命名、可选
refill { 代码 }、rule 入口（参
数、parse/shortest、| 正则
{ 动作 } 子句、and 多入口）、
可选 { 尾部代码 }；正则认字符/
串/字符集与范围、_、eof、命名
引用、连接、| 选择、*/+/?、#
差集、分组与 as 绑定。形不符整
份拒绝，词法抽成单个纯文本 .txt
进同一缓存与文本预览队列，头代
码/refill/动作/尾部只标存在不
执行；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都
认；压缩包内成员不递归。测试数
据手写同形结构（含注释/GBK）。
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


_DOCUMENT = """{
open Parser
}
let digit = ['0'-'9']
let blank = [' ' '\\t']
rule token = parse
  | blank+ { token lexbuf }
  | digit+ as i { INT (int_of_string i) }
  | '+' { PLUS }
  | eof { EOF }
"""
_EXPECTED = [
    "ocamllex 词法 lexer",
    "头代码 { 代码 }",
    "定义 digit = ['0'-'9']",
    "定义 blank = [' ' '\\t']",
    "规则 token = parse: blank+ { 代码 } | digit+ as i { 代码 } "
    "| '+' { 代码 } | eof { 代码 }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_lexer(tmp_path):
    path = _write_doc(tmp_path / "lexer.mll")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "{\ntype token = EOL | INT of int | PLUS\n}\n"
        "let letter = ['a'-'z' 'A'-'Z']\n"
        "let ident = letter (letter | digit)*\n"
        "let digit = ['0'-'9']\n"
        "refill { refill_handler }\n"
        "rule main = shortest\n"
        "  (* 注释 (* 嵌套 *) 仍是注释 *)\n"
        '  | "(*" { comment 1 lexbuf }\n'
        "  | [^'\\n'] # [' ']+ { main lexbuf }\n"
        "  | _ as c { CHAR c }\n"
        "and comment depth = parse\n"
        '  | "*)" { if depth = 1 then main lexbuf else comment (depth-1) lexbuf }\n'
        "  | eof { raise End_of_file }\n"
        "{\nlet () = ignore main\n}\n"
    )
    # ident 引用了尚未定义的 digit，须先定义后引用：调整顺序后才合法。
    document = document.replace(
        "let ident = letter (letter | digit)*\nlet digit = ['0'-'9']\n",
        "let digit = ['0'-'9']\nlet ident = letter (letter | digit)*\n",
    )
    path = _write_doc(tmp_path / "full.mll", document)
    lines = _lines(path)
    assert lines[0] == "ocamllex 词法 full"
    assert "定义 letter = ['a'-'z' 'A'-'Z']" in lines
    assert "定义 ident = letter (letter | digit)*" in lines
    assert "refill { 代码 }" in lines
    assert (
        "规则 main = shortest: \"(*\" { 代码 } | [^'\\n'] # [' ']+ { 代码 } "
        "| _ as c { 代码 }" in lines
    )
    assert '规则 comment depth = parse: "*)" { 代码 } | eof { 代码 }' in lines
    assert lines[-1] == "尾部代码 { 代码 }"


def test_no_header_no_leading_bar(tmp_path):
    document = "rule token = parse ['0'-'9']+ { INT } | eof { EOF }\n"
    path = _write_doc(tmp_path / "bare.mll", document)
    assert _lines(path) == [
        "ocamllex 词法 bare",
        "规则 token = parse: ['0'-'9']+ { 代码 } | eof { 代码 }",
    ]


def test_gbk_ocamllex(tmp_path):
    document = _DOCUMENT.replace("open Parser\n", "open Parser (* 词法 *)\n")
    path = tmp_path / "lexer.mll"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "ocamllex 词法 lexer"
    assert lines[1] == "头代码 { 代码 }"


_GOOD = "rule token = parse | eof { EOF }\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.mll": "",
        "comments-only.mll": "(* 只有注释 *)\n",
        "prose.mll": "这不是 词法\nhello world\n",
        "header-only.mll": "{ open Parser }\n",
        "header-empty.mll": "{ }\n" + _GOOD,
        "no-rule.mll": "let digit = ['0'-'9']\n",
        "let-dup.mll": "let digit = ['0'-'9']\nlet digit = ['0'-'9']\n" + _GOOD,
        "let-forward-ref.mll": "let a = b\nlet b = 'x'\n" + _GOOD,
        "let-self-ref.mll": "let a = a 'x'\n" + _GOOD,
        "let-uppercase.mll": "let Digit = ['0'-'9']\n" + _GOOD,
        "let-reserved.mll": "let __ocaml_lex_x = 'x'\n" + _GOOD,
        "undefined-ref.mll": "rule token = parse | digit+ { INT }\n",
        "entry-dup.mll": _GOOD + "and token = parse | eof { EOF }\n",
        "entry-uppercase.mll": "rule Token = parse | eof { EOF }\n",
        "arg-dup.mll": "rule comment depth depth = parse | eof { EOF }\n",
        "arg-lexbuf.mll": "rule comment lexbuf = parse | eof { EOF }\n",
        "no-parse.mll": "rule token = | eof { EOF }\n",
        "bad-mode.mll": "rule token = longest | eof { EOF }\n",
        "no-clauses.mll": "rule token = parse\n",
        "clause-no-action.mll": "rule token = parse | eof\n",
        "action-empty.mll": "rule token = parse | eof { }\n",
        "action-unclosed.mll": "rule token = parse | eof { EOF \n",
        "refill-after-rule.mll": _GOOD + "refill { handler }\n",
        "refill-empty.mll": "refill { }\n" + _GOOD,
        "trailer-empty.mll": _GOOD + "{ }\n",
        "double-trailer.mll": _GOOD + "{ let a = 1 }\n{ let b = 2 }\n",
        "set-empty.mll": "rule token = parse | [] { X }\n",
        "set-range-inverted.mll": "rule token = parse | ['z'-'a'] { X }\n",
        "set-unclosed.mll": "rule token = parse | ['a'-'z' { X }\n",
        "diff-non-set.mll": "rule token = parse | \"ab\" # ['a'] { X }\n",
        "double-postfix.mll": "rule token = parse | 'a'** { X }\n",
        "eof-postfix.mll": "rule token = parse | eof+ { X }\n",
        "eof-concat.mll": "rule token = parse | eof 'a' { X }\n",
        "empty-string.mll": 'rule token = parse | "" { X }\n',
        "as-lexbuf.mll": "rule token = parse | 'a' as lexbuf { X }\n",
        "flex-style.mll": "%{\n%}\n%%\n[0-9]+ { return INT; }\n",
        "menhir-style.mll": "%token INT\n%%\nmain: INT { i }\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.mll")
    (folder / "3.mll").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_ocamllex_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "lexer.mll")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "lexer.mll")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_ocamllex_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "lexer.mll")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "ocamllex .mll" in usage_text("0.0.0")

    bad = tmp_path / "bad.mll"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "ocamllex里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个ocamllex" in decision.stderr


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


def test_text_dialog_ocamllex_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "lexer.mll")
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
        "*.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf "
        "*.txt.gz" in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["lexer.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "lexer.MLL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
