"""Treetop .treetop 导入（ADR-1117）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/ocamllex/Jison/
Coco/R/SableCC/LALRPOP/
BNFC/SDF3/Rascal/Alex/
JJTree/Lezer/Lemon/Pegen/
Marpa/Pegex 等，唯 Treetop
的文法 .treetop 全路不认。
严格对账单元：可选 module
包裹、grammar 常量名、
include（不许重复）、rule
规则（至少一条、规则名不
许重复）、表达式选择 / 与
并置序列、条目标签/前缀断
言/量词/节点类标注/Ruby
代码块（只标存在）、语义
谓词、原子（字符串/字符
类/任意字符/规则引用/括
号组）；形不符整份拒绝，
文法抽成单个纯文本 .txt
进同一缓存与文本预览队
列，不验证引用、不执行解
析与代码块；顶层拖放/粘
贴/命令行/转发、文本对话
框、文件夹内成员都认；压
缩包内成员不递归。测试数
据手写同形结构（含注释/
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


_DOCUMENT = """# 算术文法
grammar Arithmetic
  rule additive
    multitive '+' additive / multitive
  end
  rule multitive
    primary '*' multitive / primary
  end
  rule primary
    '(' additive ')' / number
  end
  rule number
    [0-9]+
  end
end
"""
_EXPECTED = [
    "Treetop 文法 arithmetic",
    "文法名 Arithmetic",
    "规则 additive: multitive '+' additive / multitive",
    "规则 multitive: primary '*' multitive / primary",
    "规则 primary: '(' additive ')' / number",
    "规则 number: [0-9]+",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "arithmetic.treetop")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "module Calc # 计算器\n"
        "  grammar Expr\n"
        "    include Common\n"
        "    include Shared::Tokens\n"
        "    rule expr\n"
        "      head:term tail:(('+' / '-') term)* <ExprNode> {\n"
        "        def value; tail.empty? ? head.value : 0; end\n"
        "      }\n"
        "    end\n"
        "    rule term\n"
        "      &number !'x' . [^a-z\\]]? [[:alpha:]_] \"str\\n\"\n"
        "        &{ true } !{ false }\n"
        "    end\n"
        "    rule number\n"
        "      [0-9]+ ('.' [0-9]*)? { def value; text_value.to_i; end }\n"
        "    end\n"
        "  end\n"
        "end\n"
    )
    path = _write_doc(tmp_path / "full.treetop", document)
    lines = _lines(path)
    assert lines[0] == "Treetop 文法 full"
    assert "模块名 Calc" in lines
    assert "文法名 Expr" in lines
    assert "包含 Common" in lines
    assert "包含 Shared::Tokens" in lines
    assert ("规则 expr: head:term tail:(('+' / '-') term)* <ExprNode>（代码）") in lines
    assert (
        "规则 term: &number !'x' . [^a-z\\]]? [[:alpha:]_] \"str\\n\" "
        "&（谓词） !（谓词）"
    ) in lines
    assert "规则 number: [0-9]+ ('.' [0-9]*)?（代码）" in lines


def test_minimal_grammar(tmp_path):
    document = "grammar Bare\n  rule start\n    number\n  end\nend\n"
    path = _write_doc(tmp_path / "bare.treetop", document)
    assert _lines(path) == [
        "Treetop 文法 bare",
        "文法名 Bare",
        "规则 start: number",
    ]


def test_gbk_treetop(tmp_path):
    document = _DOCUMENT.replace("# 算术文法", "# 算术文法（全部）")
    path = tmp_path / "arithmetic.treetop"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Treetop 文法 arithmetic"
    assert lines[-1] == _EXPECTED[-1]


_RULE = "grammar G\n  rule start\n    number\n  end\nend\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.treetop": "",
        "comments-only.treetop": "# 只有注释\n",
        "prose.treetop": "这不是 文法\nhello world\n",
        "no-grammar.treetop": "rule start\n  number\nend\n",
        "lower-grammar.treetop": "grammar bare\n  rule s\n    n\n  end\nend\n",
        "no-rules.treetop": "grammar G\nend\n",
        "include-only.treetop": "grammar G\n  include Common\nend\n",
        "dup-include.treetop": (
            "grammar G\n  include Common\n  include Common\n"
            "  rule s\n    n\n  end\nend\n"
        ),
        "dup-rule.treetop": (
            "grammar G\n  rule s\n    a\n  end\n  rule s\n    b\n  end\nend\n"
        ),
        "upper-rule.treetop": "grammar G\n  rule Start\n    n\n  end\nend\n",
        "reserved-rule.treetop": "grammar G\n  rule end\n    n\n  end\nend\n",
        "empty-rule.treetop": "grammar G\n  rule s\n  end\nend\n",
        "missing-rule-end.treetop": "grammar G\n  rule s\n    n\nend\n",
        "missing-grammar-end.treetop": "grammar G\n  rule s\n    n\n  end\n",
        "trailing.treetop": _RULE + "grammar H\nend\n",
        "module-no-end.treetop": "module M\n" + _RULE,
        "empty-branch.treetop": "grammar G\n  rule s\n    a /\n  end\nend\n",
        "leading-slash.treetop": "grammar G\n  rule s\n    / a\n  end\nend\n",
        "empty-group.treetop": "grammar G\n  rule s\n    ()\n  end\nend\n",
        "unclosed-group.treetop": "grammar G\n  rule s\n    (a b\n  end\nend\n",
        "unclosed-string.treetop": "grammar G\n  rule s\n    'abc\n  end\nend\n",
        "empty-string.treetop": "grammar G\n  rule s\n    ''\n  end\nend\n",
        "unclosed-class.treetop": "grammar G\n  rule s\n    [0-9\n  end\nend\n",
        "empty-class.treetop": "grammar G\n  rule s\n    []\n  end\nend\n",
        "reversed-range.treetop": "grammar G\n  rule s\n    [z-a]\n  end\nend\n",
        "bad-posix.treetop": "grammar G\n  rule s\n    [[:9lives:]]\n  end\nend\n",
        "upper-reference.treetop": "grammar G\n  rule s\n    Number\n  end\nend\n",
        "reserved-reference.treetop": "grammar G\n  rule s\n    rule\n  end\nend\n",
        "double-quantifier.treetop": "grammar G\n  rule s\n    n**\n  end\nend\n",
        "quantifier-first.treetop": "grammar G\n  rule s\n    * n\n  end\nend\n",
        "asserted-quantifier.treetop": "grammar G\n  rule s\n    &n?\n  end\nend\n",
        "asserted-annotation.treetop": (
            "grammar G\n  rule s\n    &n <Node>\n  end\nend\n"
        ),
        "label-assertion.treetop": "grammar G\n  rule s\n    x:&n\n  end\nend\n",
        "upper-label.treetop": "grammar G\n  rule s\n    X:n\n  end\nend\n",
        "lower-annotation.treetop": "grammar G\n  rule s\n    n <node>\n  end\nend\n",
        "unclosed-annotation.treetop": "grammar G\n  rule s\n    n <Node\n  end\nend\n",
        "unclosed-code.treetop": (
            "grammar G\n  rule s\n    n { def x; 1\n  end\nend\n"
        ),
        "empty-code.treetop": "grammar G\n  rule s\n    n {}\n  end\nend\n",
        "empty-predicate.treetop": "grammar G\n  rule s\n    &{}\n  end\nend\n",
        "pegex-style.treetop": "start: number\n",
        "semicolon.treetop": "grammar G\n  rule s\n    a; b\n  end\nend\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.treetop")
    (folder / "3.treetop").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_treetop_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "arithmetic.treetop")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "arithmetic.treetop")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_treetop_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "arithmetic.treetop")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Treetop .treetop" in usage_text("0.0.0")

    bad = tmp_path / "bad.treetop"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Treetop里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Treetop" in decision.stderr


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


def test_text_dialog_treetop_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "arithmetic.treetop")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["arithmetic.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "arithmetic.TREETOP")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
