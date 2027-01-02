"""SableCC .sablecc 导入（ADR-1105）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/Jison/Coco/R 等，唯
SableCC 文法规格 .sablecc
全路不认。严格对账单元：
Package 包名、Helpers 辅助
正则、States 词法状态、
Tokens 记号、Ignored Tokens
忽略记号、Productions 产生
式、Abstract Syntax Tree
抽象语法树各节，节序固定；
形不符整份拒绝，文法抽成单
个纯文本 .txt 进同一缓存与
文本预览队列，树变换只标存
在不执行；顶层拖放/粘贴/命
令行/转发、文本对话框、文
件夹内成员都认；压缩包内成
员不递归。测试数据手写同形
结构（含注释/GBK）。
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
Package org.example.expr;

Helpers
  digit = ['0'..'9'];
  letter = [['a'..'z'] + ['A'..'Z']];

Tokens
  number = digit+;
  ident = letter (letter | digit)*;
  plus = '+';
  blank = (' ' | 9 | 10 | 13)+;

Ignored Tokens
  blank;

Productions
  expr = {plus} [left]:expr plus [right]:term
       | {single} term;
  term = {number} number
       | {ident} ident;
"""
_EXPECTED = [
    "SableCC 文法 Expr",
    "包 org.example.expr",
    "辅助 digit = ['0'..'9']",
    "辅助 letter = [['a'..'z'] + ['A'..'Z']]",
    "记号 number = digit+",
    "记号 ident = letter (letter | digit)*",
    "记号 plus = '+'",
    "记号 blank = (' ' | 9 | 10 | 13)+",
    "忽略记号 blank",
    "产生式 expr = {plus} [left]:expr plus [right]:term | {single} term",
    "产生式 term = {number} number | {ident} ident",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_expression(tmp_path):
    path = _write_doc(tmp_path / "Expr.sablecc")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "Helpers\n"
        "  digit = ['0'..'9'];\n"
        "States\n"
        "  normal, comment;\n"
        "Tokens\n"
        "  {normal->comment} comment_start = '/*';\n"
        "  {comment} comment_text = [[0..255] - ['*']]+;\n"
        "  {comment->normal} comment_end = '*/';\n"
        "  number = digit+;\n"
        "Productions\n"
        "  doc = {doc} comment_start comment_text* comment_end number\n"
        "        {-> New Doc(number)};\n"
        "Abstract Syntax Tree\n"
        "  doc = {doc} number;\n"
    )
    path = _write_doc(tmp_path / "full.sablecc", document)
    lines = _lines(path)
    assert lines[0] == "SableCC 文法 full"
    assert "状态 normal, comment" in lines
    assert "记号 {normal->comment} comment_start = '/*'" in lines
    assert "记号 {comment} comment_text = [[0..255] - ['*']]+" in lines
    assert "记号 {comment->normal} comment_end = '*/'" in lines
    assert (
        "产生式 doc = {doc} comment_start comment_text* comment_end number {-> 变换}"
    ) in lines
    assert lines[-1] == "抽象语法树 doc = {doc} number"


def test_minimal_tokens_and_productions(tmp_path):
    document = "Tokens\n  t = 'x';\nProductions\n  s = t;\n"
    path = _write_doc(tmp_path / "bare.sablecc", document)
    assert _lines(path) == [
        "SableCC 文法 bare",
        "记号 t = 'x'",
        "产生式 s = t",
    ]
    document = "Tokens\n  t = 'x';\nProductions\n  s = {some} t | {none};\n"
    path = _write_doc(tmp_path / "opt.sablecc", document)
    assert _lines(path)[-1] == "产生式 s = {some} t | {none}"


def test_gbk_sablecc(tmp_path):
    document = _DOCUMENT.replace("/* 表达式 */", "/* 表达式文法 */")
    path = tmp_path / "Expr.sablecc"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "SableCC 文法 Expr"
    assert lines[-1] == _EXPECTED[-1]


_GOOD = "Tokens\n  t = 'x';\nProductions\n  s = t;\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.sablecc": "",
        "comments-only.sablecc": "/* 只有注释 */\n",
        "prose.sablecc": "这不是 文法\nhello world\n",
        "lowercase.sablecc": _GOOD.replace("Tokens", "tokens"),
        "no-tokens.sablecc": "Productions\n  s = t;\n",
        "no-productions.sablecc": "Tokens\n  t = 'x';\n",
        "trailing.sablecc": _GOOD + "extra\n",
        "section-order.sablecc": ("Productions\n  s = t;\nTokens\n  t = 'x';\n"),
        "section-dup.sablecc": (
            "Tokens\n  t = 'x';\nTokens\n  u = 'y';\nProductions\n  s = t;\n"
        ),
        "empty-section.sablecc": "Helpers\nTokens\n  t = 'x';\nProductions\n  s = t;\n",
        "package-no-semi.sablecc": "Package org.example\n" + _GOOD,
        "package-late.sablecc": _GOOD + "Package org.example;\n",
        "dup-name.sablecc": ("Tokens\n  t = 'x';\nProductions\n  t = t;\n"),
        "dup-token.sablecc": (
            "Tokens\n  t = 'x';\n  t = 'y';\nProductions\n  s = t;\n"
        ),
        "dup-ast.sablecc": (_GOOD + "Abstract Syntax Tree\n  s = t;\n  s = t;\n"),
        "helper-forward-ref.sablecc": ("Helpers\n  a = b;\n  b = ['x'];\n" + _GOOD),
        "helper-self-ref.sablecc": "Helpers\n  a = a;\n" + _GOOD,
        "token-ref-in-regex.sablecc": (
            "Tokens\n  t = 'x';\n  u = t;\nProductions\n  s = t;\n"
        ),
        "prod-ref-undefined.sablecc": (
            "Tokens\n  t = 'x';\nProductions\n  s = missing;\n"
        ),
        "ast-ref-production.sablecc": (
            "Tokens\n  t = 'x';\nProductions\n  s = t;\n  r = s;\n"
            "Abstract Syntax Tree\n  s = r;\n"
        ),
        "ignored-undefined.sablecc": (
            "Tokens\n  t = 'x';\nIgnored Tokens\n  missing;\nProductions\n  s = t;\n"
        ),
        "ignored-production.sablecc": (
            "Tokens\n  t = 'x';\nProductions\n  s = t;\nIgnored Tokens\n  s;\n"
        ),
        "state-undefined.sablecc": (
            "Tokens\n  {normal} t = 'x';\nProductions\n  s = t;\n"
        ),
        "state-dup.sablecc": ("States\n  normal, normal;\n" + _GOOD),
        "token-no-semi.sablecc": "Tokens\n  t = 'x'\nProductions\n  s = t;\n",
        "production-no-eq.sablecc": "Tokens\n  t = 'x';\nProductions\n  s t;\n",
        "empty-regex.sablecc": "Tokens\n  t = ;\nProductions\n  s = t;\n",
        "empty-alternative.sablecc": (
            "Tokens\n  t = 'x';\nProductions\n  s = {a} t | ;\n"
        ),
        "unlabeled-alternatives.sablecc": (
            "Tokens\n  t = 'x';\nProductions\n  s = t | t;\n"
        ),
        "dup-label.sablecc": (
            "Tokens\n  t = 'x';\nProductions\n  s = {a} t | {a} t;\n"
        ),
        "dup-element-name.sablecc": (
            "Tokens\n  t = 'x';\nProductions\n  s = [x]:t [x]:t;\n"
        ),
        "unclosed-literal.sablecc": "Tokens\n  t = 'x;\nProductions\n  s = t;\n",
        "empty-literal.sablecc": "Tokens\n  t = '';\nProductions\n  s = t;\n",
        "unclosed-class.sablecc": ("Helpers\n  a = ['x';\n" + _GOOD),
        "empty-class.sablecc": "Helpers\n  a = [];\n" + _GOOD,
        "range-mismatch.sablecc": ("Helpers\n  a = ['a'..9];\n" + _GOOD),
        "range-reversed.sablecc": ("Helpers\n  a = ['z'..'a'];\n" + _GOOD),
        "range-multichar.sablecc": ("Helpers\n  a = ['ab'..'z'];\n" + _GOOD),
        "number-too-big.sablecc": ("Tokens\n  t = 65536;\nProductions\n  s = t;\n"),
        "double-postfix.sablecc": ("Tokens\n  t = 'x'++;\nProductions\n  s = t;\n"),
        "unclosed-comment.sablecc": "/* 未闭合\n" + _GOOD,
        "keyword-name.sablecc": ("Tokens\n  Tokens = 'x';\nProductions\n  s = t;\n"),
        "transform-empty.sablecc": (
            "Tokens\n  t = 'x';\nProductions\n  s = t {-> };\n"
        ),
        "transform-in-ast.sablecc": (
            _GOOD + "Abstract Syntax Tree\n  s = t {-> New S(t)};\n"
        ),
        "unknown-char.sablecc": ("Tokens\n  t = $;\nProductions\n  s = t;\n"),
        "atg-style.sablecc": 'COMPILER S\nPRODUCTIONS\n  S = "x".\nEND S.\n',
        "jison-style.sablecc": "%%\ns: A ;\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.sablecc")
    (folder / "3.sablecc").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_sablecc_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Expr.sablecc")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Expr.sablecc")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_sablecc_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Expr.sablecc")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SableCC .sablecc" in usage_text("0.0.0")

    bad = tmp_path / "bad.sablecc"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SableCC里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SableCC" in decision.stderr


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


def test_text_dialog_sablecc_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Expr.sablecc")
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
    path = _write_doc(tmp_path / "Expr.SABLECC")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
