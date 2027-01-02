"""Alex .x 导入（ADR-1110）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/ocamllex/Jison/
Coco/R/SableCC/LALRPOP/
BNFC/SDF3/Rascal 等，唯
Haskell 词法分析器生成器
Alex 的词法规格 .x 全路不
认。严格对账单元：可选头
代码、%wrapper/%encoding
指令、$字符集/@正则宏、
tokens :- 规则段（起始
码、行首锚、动作或跳
过）、可选尾代码；形不符
整份拒绝，词法规格抽成单
个纯文本 .txt 进同一缓存
与文本预览队列；顶层拖放
/粘贴/命令行/转发、文本
对话框、文件夹内成员都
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


_DOCUMENT = """-- 表达式词法
{
module Main (main) where
}
%wrapper "basic"

$digit = 0-9
@decimal = $digit+

tokens :-
  $white+ ;
  "--".* ;
  let { \\s -> Let }
  @decimal { \\s -> Int (read s) }
  \\+ { \\s -> Plus }
"""
_EXPECTED = [
    "Alex 词法 Lexer",
    "头代码 { 代码 }",
    '包装 %wrapper "basic"',
    "字符集 $digit = 0-9",
    "正则 @decimal = $digit+",
    "规则 $white+ ;",
    '规则 "--" .* ;',
    "规则 let { 代码 }",
    "规则 @decimal { 代码 }",
    "规则 \\+ { 代码 }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_lexer(tmp_path):
    path = _write_doc(tmp_path / "Lexer.x")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        '%encoding "utf-8"\n'
        "$alpha = [a-zA-Z]\n"
        "$alnum = [$alpha 0-9_]\n"
        "@ident = $alpha $alnum*\n"
        "tokens :-\n"
        "  <0> ^@ident { \\s -> Id s }\n"
        '  <comment> "*/" { \\_ -> End }\n'
        "  <0, comment> . { \\_ -> Skip }\n"
        "  $white # \\n { \\_ -> Space }\n"
        "  [0-9]{2,4} { \\s -> Num s }\n"
        "{\n"
        'main = print (alexScanTokens "let")\n'
        "}\n"
    )
    path = _write_doc(tmp_path / "full.x", document)
    lines = _lines(path)
    assert lines[0] == "Alex 词法 full"
    assert '编码 %encoding "utf-8"' in lines
    assert "字符集 $alpha = [a-zA-Z]" in lines
    assert "字符集 $alnum = [$alpha0-9_]" in lines
    assert "正则 @ident = $alpha $alnum*" in lines
    assert "规则 <0> ^@ident { 代码 }" in lines
    assert '规则 <comment> "*/" { 代码 }' in lines
    assert "规则 <0, comment> . { 代码 }" in lines
    assert "规则 $white # \\n { 代码 }" in lines
    assert "规则 [0-9]{2,4} { 代码 }" in lines
    assert lines[-1] == "尾代码 { 代码 }"


def test_minimal_tokens(tmp_path):
    document = "tokens :-\n  $white+ ;\n"
    path = _write_doc(tmp_path / "bare.x", document)
    assert _lines(path) == [
        "Alex 词法 bare",
        "规则 $white+ ;",
    ]


def test_gbk_alex(tmp_path):
    document = _DOCUMENT.replace("-- 表达式词法", "-- 表达式词法规格")
    path = tmp_path / "Lexer.x"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Alex 词法 Lexer"
    assert lines[-1] == _EXPECTED[-1]


_GOOD = "tokens :-\n  $white+ ;\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.x": "",
        "comments-only.x": "-- 只有注释\n",
        "prose.x": "这不是 词法\nhello world\n",
        "no-tokens.x": "$digit = 0-9\n",
        "no-rule.x": "tokens :-\n",
        "trailing.x": _GOOD + "extra\n",
        "dup-wrapper.x": '%wrapper "basic"\n%wrapper "posn"\n' + _GOOD,
        "unknown-directive.x": '%token "x"\n' + _GOOD,
        "dup-set.x": "$digit = 0-9\n$digit = [0-9]\n" + _GOOD,
        "dup-regex.x": "@a = $white\n@a = $white\n" + _GOOD,
        "redefine-white.x": "$white = [ ]\n" + _GOOD,
        "ref-undefined-set.x": "tokens :-\n  $digit+ ;\n",
        "ref-undefined-regex.x": "tokens :-\n  @decimal { \\s -> s }\n",
        "forward-ref.x": "@a = @b\n@b = $white\n" + _GOOD,
        "self-ref.x": "@a = @a\n" + _GOOD,
        "no-action.x": "tokens :-\n  let\n",
        "empty-action.x": "tokens :-\n  let {}\n",
        "empty-header.x": "{}\n" + _GOOD,
        "unclosed-header.x": "{\nmodule Main\n" + _GOOD,
        "unclosed-string.x": 'tokens :-\n  "let ;\n',
        "unclosed-set.x": "$digit = [0-9\n" + _GOOD,
        "empty-set.x": "$digit = []\n" + _GOOD,
        "reversed-range.x": "$digit = 9-0\n" + _GOOD,
        "double-postfix.x": "tokens :-\n  $white** ;\n",
        "bad-bounds.x": "tokens :-\n  $white{4,2} ;\n",
        "dup-startcode.x": "tokens :-\n  <0, 0> $white+ ;\n",
        "bad-startcode.x": "tokens :-\n  <1> $white+ ;\n",
        "footer-then-rule.x": _GOOD + "{ main = pure () }\n  let { \\s -> Let }\n",
        "rascal-style.x": 'module M;\nsyntax Exp = "x";\n',
        "ocamllex-style.x": "rule token = parse\n  | ['0'-'9'] { INT }\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.x")
    (folder / "3.x").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_alex_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Lexer.x")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Lexer.x")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_alex_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Lexer.x")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Alex .x" in usage_text("0.0.0")

    bad = tmp_path / "bad.x"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Alex里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Alex" in decision.stderr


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


def test_text_dialog_alex_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Lexer.x")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Lexer.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Lexer.X")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
