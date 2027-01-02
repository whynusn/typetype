"""BNFC .cf 导入（ADR-1107）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/Jison/Coco/R/
SableCC/LALRPOP 等，唯
BNFC 的 LBNF 文法 .cf 全路
不认。严格对账单元：comment
注释声明、entrypoints 入
口、separator/terminator
列表分隔、coercions 强制层
级、layout 布局、token/
position token 记号正则、
define 定义、internal 内部
规则与标签规则；形不符整份
拒绝，文法抽成单个纯文本
.txt 进同一缓存与文本预览
队列，define 表达式只渲染
不执行；顶层拖放/粘贴/命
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


_DOCUMENT = """-- 表达式
comment "/*" "*/" ;
comment "#" ;

entrypoints Exp ;
separator Exp "," ;
coercions Exp 2 ;

EAdd. Exp ::= Exp "+" Exp1 ;
EMul. Exp1 ::= Exp1 "*" Exp2 ;
EInt. Exp2 ::= Integer ;
_. Exp ::= Exp1 ;
"""
_EXPECTED = [
    "BNFC 文法 Expr",
    '注释 comment "/*" "*/";',
    '注释 comment "#";',
    "入口 entrypoints Exp;",
    '分隔符 separator Exp ",";',
    "强制层级 coercions Exp 2;",
    '规则 EAdd. Exp ::= Exp "+" Exp1;',
    '规则 EMul. Exp1 ::= Exp1 "*" Exp2;',
    "规则 EInt. Exp2 ::= Integer;",
    "规则 _. Exp ::= Exp1;",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_expression(tmp_path):
    path = _write_doc(tmp_path / "Expr.cf")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "entrypoints Program, [Stm] ;\n"
        "layout toplevel ;\n"
        'layout stop "in", "where" ;\n'
        'terminator nonempty Stm ";" ;\n'
        "token Ident (letter (letter | digit | '_')*) ;\n"
        "position token PIdent (letter (letter | digit)*) ;\n"
        'token Symbol (["!#$%&*+./<=>?@\\\\^|-~"]+) ;\n'
        "define id x = x ;\n"
        "Prog. Program ::= [Stm] ;\n"
        'SExp. Stm ::= Exp ";" ;\n'
        "EVar. Exp ::= Ident ;\n"
        "EPos. Exp ::= PIdent ;\n"
        "ESym. Exp ::= Symbol ;\n"
        "internal EHidden. Exp ::= Integer ;\n"
        "ENone. Exp ::= ;\n"
    )
    path = _write_doc(tmp_path / "full.cf", document)
    lines = _lines(path)
    assert lines[0] == "BNFC 文法 full"
    assert "入口 entrypoints Program, [Stm];" in lines
    assert "布局 layout toplevel;" in lines
    assert '布局 layout stop "in", "where";' in lines
    assert '终止符 terminator nonempty Stm ";";' in lines
    assert "记号 token Ident (letter (letter | digit | '_')*);" in lines
    assert "位置记号 position token PIdent (letter (letter | digit)*);" in lines
    assert '记号 token Symbol (["!#$%&*+./<=>?@\\\\^|-~"]+);' in lines
    assert "定义 define id x = x;" in lines
    assert "规则 Prog. Program ::= [Stm];" in lines
    assert "内部规则 internal EHidden. Exp ::= Integer;" in lines
    assert lines[-1] == "规则 ENone. Exp ::=;"


def test_minimal_rule(tmp_path):
    document = 'E. Exp ::= "x" ;\n'
    path = _write_doc(tmp_path / "bare.cf", document)
    assert _lines(path) == ["BNFC 文法 bare", '规则 E. Exp ::= "x";']


def test_gbk_bnfc(tmp_path):
    document = _DOCUMENT.replace("-- 表达式", "-- 表达式文法")
    path = tmp_path / "Expr.cf"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "BNFC 文法 Expr"
    assert lines[-1] == _EXPECTED[-1]


_GOOD = 'E. Exp ::= "x" ;\n'


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.cf": "",
        "comments-only.cf": "-- 只有注释\n",
        "prose.cf": "这不是 文法\nhello world\n",
        "no-rule.cf": 'comment "#" ;\nentrypoints Exp ;\n',
        "trailing.cf": _GOOD + "extra\n",
        "dup-label.cf": _GOOD + 'E. Exp ::= "y" ;\n',
        "dup-entrypoints.cf": "entrypoints Exp ;\nentrypoints Exp ;\n" + _GOOD,
        "dup-layout.cf": "layout toplevel ;\nlayout toplevel ;\n" + _GOOD,
        "dup-separator.cf": 'separator Exp "," ;\nseparator Exp ";" ;\n' + _GOOD,
        "dup-token.cf": "token T (letter) ;\ntoken T (digit) ;\n" + _GOOD,
        "token-collides-cat.cf": "token Exp (letter) ;\n" + _GOOD,
        "dup-define.cf": "define f x = x ;\ndefine f y = y ;\n" + _GOOD,
        "ref-undefined.cf": "E. Exp ::= Missing ;\n",
        "entry-undefined.cf": "entrypoints Missing ;\n" + _GOOD,
        "keyword-label.cf": 'token. Exp ::= "x" ;\n',
        "rule-no-assign.cf": 'E. Exp "x" ;\n',
        "rule-no-semi.cf": 'E. Exp ::= "x"\n',
        "rule-no-dot.cf": 'E Exp ::= "x" ;\n',
        "unclosed-string.cf": 'E. Exp ::= "x ;\n',
        "unclosed-char.cf": "token T ('x) ;\n" + _GOOD,
        "regex-unknown-class.cf": "token T (foo) ;\n" + _GOOD,
        "regex-double-postfix.cf": "token T (letter**) ;\n" + _GOOD,
        "regex-empty.cf": "token T () ;\n" + _GOOD,
        "comment-no-string.cf": "comment ;\n" + _GOOD,
        "coercions-no-number.cf": "coercions Exp ;\n" + _GOOD,
        "layout-unknown.cf": "layout sideways ;\n" + _GOOD,
        "define-no-body.cf": "define f x = ;\n" + _GOOD,
        "lalrpop-style.cf": 'S = { "x" };\n',
        "sablecc-style.cf": "Tokens\n  t = 'x';\nProductions\n  s = t;\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.cf")
    (folder / "3.cf").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_bnfc_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Expr.cf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Expr.cf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_bnfc_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Expr.cf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "BNFC .cf" in usage_text("0.0.0")

    bad = tmp_path / "bad.cf"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "BNFC里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个BNFC" in decision.stderr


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


def test_text_dialog_bnfc_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Expr.cf")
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
    path = _write_doc(tmp_path / "Expr.CF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
