"""Pegex .pgx 导入（ADR-1116）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/ocamllex/Jison/
Coco/R/SableCC/LALRPOP/
BNFC/SDF3/Rascal/Alex/
JJTree/Lezer/Lemon/Pegen/
Marpa 等，唯 Pegex 的文法
.pgx 全路不认。严格对账单
元：元数据段（%键 值，
include 可重复、其余键不
许重复）、规则（名字 :
表达式，规则名不许重复，
同行多条须以 ; 分隔）、表
达式三级运算符（OR |、
AND 并置、ALT %/%% 分隔
符）、条目（裸名/<名字>
引用、/正则/、错误消息、
括号组）、紧贴前缀修饰符
（= ! . - +，组只许 .、
错误消息不许修饰）、紧贴
量词 ?/*/+ 与编号量词
（只许 <名字> 与组）、ALT
右侧分隔条目或裸 + / -；
形不符整份拒绝，文法抽成
单个纯文本 .txt 进同一缓
存与文本预览队列，不验证
引用、不执行解析；顶层拖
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


_DOCUMENT = """# JSON 文法
%grammar json
%version 0.1.0
json: map | seq
map: /- LCURLY -/ pair* % /- COMMA -/ /- RCURLY -/
pair: string /- COLON -/ node
seq: /- LSQUARE -/ ( node* % /- COMMA -/ ) ( /- RSQUARE -/ | `missing ']'` )
node: map | seq | scalar
scalar: string | number | true | false | null
"""
_EXPECTED = [
    "Pegex 文法 json",
    "文法名 json",
    "版本 0.1.0",
    "规则 json: map | seq",
    "规则 map: /- LCURLY -/ pair* % /- COMMA -/ /- RCURLY -/",
    "规则 pair: string /- COLON -/ node",
    "规则 seq: /- LSQUARE -/ (node* % /- COMMA -/) (/- RSQUARE -/ | `missing ']'`)",
    "规则 node: map | seq | scalar",
    "规则 scalar: string | number | true | false | null",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "json.pgx")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "%grammar calc # 计算器\n"
        "%version 1.2.3\n"
        "%include pegex/atoms\n"
        "%include other.pgx\n"
        "%author someone\n"
        "calc:\n"
        "    =expr !trailing .ws -flat +wrapped\n"
        "    <digit>2-3 <sign>8 (term op)+ "
        "items %% +\n"
        "expr: term ( / PLUS | DASH / term )*\n"
        "term: /-? [0-9]+ ( '.' [0-9]* )?/ | / LPAREN / expr / RPAREN /\n"
        "word: /\n"
        "    ( ALPHA+ )   # 词\n"
        "    ( DIGIT* )\n"
        "/\n"
        "semi: a; other: b\n"
        "last: `done`\n"
    )
    path = _write_doc(tmp_path / "full.pgx", document)
    lines = _lines(path)
    assert lines[0] == "Pegex 文法 full"
    assert "文法名 calc" in lines
    assert "包含 pegex/atoms" in lines
    assert "包含 other.pgx" in lines
    assert "元数据 %author someone" in lines
    assert (
        "规则 calc: =expr !trailing .ws -flat +wrapped "
        "<digit>2-3 <sign>8 (term op)+ items %% +"
    ) in lines
    assert "规则 expr: term (/PLUS | DASH/ term)*" in lines
    assert "规则 term: /-? [0-9]+ ( '.' [0-9]* )?/ | /LPAREN/ expr /RPAREN/" in lines
    assert "规则 word: /( ALPHA+ ) ( DIGIT* )/" in lines
    assert "规则 semi: a" in lines
    assert "规则 other: b" in lines
    assert lines[-1] == "规则 last: `done`"


def test_minimal_grammar(tmp_path):
    document = "start: number\nnumber: / DIGIT+ /\n"
    path = _write_doc(tmp_path / "bare.pgx", document)
    assert _lines(path) == [
        "Pegex 文法 bare",
        "规则 start: number",
        "规则 number: /DIGIT+/",
    ]


def test_gbk_pegex(tmp_path):
    document = _DOCUMENT.replace("# JSON 文法", "# JSON 文法（全部）")
    path = tmp_path / "json.pgx"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Pegex 文法 json"
    assert lines[-1] == _EXPECTED[-1]


_RULE = "start: number\nnumber: / DIGIT+ /\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.pgx": "",
        "comments-only.pgx": "# 只有注释\n",
        "prose.pgx": "这不是 文法\nhello world\n",
        "meta-only.pgx": "%grammar calc\n%version 1.0\n",
        "dup-meta.pgx": "%grammar a\n%grammar b\n" + _RULE,
        "meta-no-value.pgx": "%grammar\n" + _RULE,
        "meta-spaced-key.pgx": "% grammar calc\n" + _RULE,
        "meta-after-rule.pgx": _RULE + "%grammar calc\n",
        "dup-rule.pgx": "start: a\nstart: b\n",
        "missing-colon.pgx": "start number\n",
        "empty-rule.pgx": "start:\nnumber: / DIGIT+ /\n",
        "empty-branch.pgx": "start: a |\n",
        "leading-bar.pgx": "start: | a\n",
        "empty-group.pgx": "start: ()\n",
        "unclosed-group.pgx": "start: (a b\n",
        "unclosed-angle.pgx": "start: <number\n",
        "unclosed-regex.pgx": "start: / DIGIT+\n",
        "empty-regex.pgx": "start: //\n",
        "unclosed-class.pgx": "start: / [0-9 /\n",
        "unclosed-quote.pgx": "start: / 'abc /\n",
        "unbalanced-regex-paren.pgx": "start: / ( DIGIT+ /\n",
        "unclosed-error.pgx": "start: `oops\n",
        "empty-error.pgx": "start: ``\n",
        "dup-assertion.pgx": "start: =!number\n",
        "dup-capture.pgx": "start: .-number\n",
        "spaced-modifier.pgx": "start: = number\n",
        "group-assertion.pgx": "start: =(a b)\n",
        "error-modifier.pgx": "start: .`oops`\n",
        "spaced-quantifier.pgx": "start: number *\n",
        "double-quantifier.pgx": "start: number**\n",
        "numbered-bare.pgx": "start: number2-3\n",
        "numbered-zero.pgx": "start: <number>0\n",
        "numbered-reversed.pgx": "start: <number>3-2\n",
        "alt-no-separator.pgx": "start: item+ %\n",
        "alt-quantified-separator.pgx": "start: item+ % sep*\n",
        "alt-asserted-separator.pgx": "start: item+ % =sep\n",
        "alt-error-left.pgx": "start: `oops` % sep\n",
        "double-alt.pgx": "start: item+ % sep % other\n",
        "same-line-rules.pgx": "start: a other: b\n",
        "marpa-style.pgx": "start ::= Number\n",
        "trailing.pgx": _RULE + "123\n",
        "semicolon-in-group.pgx": "start: (a; b)\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.pgx")
    (folder / "3.pgx").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_pegex_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "json.pgx")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "json.pgx")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_pegex_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "json.pgx")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Pegex .pgx" in usage_text("0.0.0")

    bad = tmp_path / "bad.pgx"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Pegex里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Pegex" in decision.stderr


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


def test_text_dialog_pegex_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "json.pgx")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["json.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "json.PGX")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
