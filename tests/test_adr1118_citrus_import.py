"""Citrus .citrus 导入（ADR-1118）。

盘点：解析器生成器族已认
ANTLR/JavaCC/CUP/Bison/
Menhir/ocamllex/Jison/
Coco/R/SableCC/LALRPOP/
BNFC/SDF3/Rascal/Alex/
JJTree/Lezer/Lemon/Pegen/
Marpa/Pegex/Treetop 等，
唯 Citrus 的文法 .citrus
全路不认。严格对账单元：
require 引用（不许重复）、
至少一个 grammar 常量名
（不许重复）、include（不
许重复）、root 根规则名
（至多一个）、rule 规则
（至少一条、同文法规则名
不许重复）、表达式选择 |
与并置序列、条目标签/前
缀断言 & ! ~/量词 ? + 与
通用形 N*M/扩展 <常量>
或代码块（只标存在）、原
子（字符串含反引号/正则/
字符类/任意字符/规则引
用/super/括号组）；形不
符整份拒绝，文法抽成单个
纯文本 .txt 进同一缓存与
文本预览队列，不验证引
用、不执行解析与代码块；
顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内
成员都认；压缩包内成员不
递归。测试数据手写同形结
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


_DOCUMENT = """# 加法文法
grammar Addition
  rule additive
    number plus (additive | number)
  end
  rule number
    [0-9]+ space
  end
  rule plus
    '+' space
  end
  rule space
    [ \\t]*
  end
end
"""
_EXPECTED = [
    "Citrus 文法 addition",
    "文法名 Addition",
    "规则 additive: number plus (additive | number)",
    "规则 number: [0-9]+ space",
    "规则 plus: '+' space",
    "规则 space: [ \\t]*",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "addition.citrus")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "require 'shared/tokens' # 共享\n"
        "grammar Number\n"
        "  root number\n"
        "  rule number\n"
        "    [0-9]+ { to_str.to_i }\n"
        "  end\n"
        "end\n"
        "grammar FloatingPoint\n"
        "  include Number\n"
        "  include Shared::Tokens\n"
        "  rule number\n"
        "    super ('.' super)?\n"
        "  end\n"
        "  rule coupon-code\n"
        "    chars:/[a-z]+/i `abc` 'x'1*2 'y'*2 'z'1* [a-z0-9]5*9 <CouponCode>\n"
        "      &'a' !'b' ~'c' . [^a-z\\]]? [[:alpha:]_] \"str\\n\"\n"
        "      term:(number | super) { |m| m.value }\n"
        "  end\n"
        "end\n"
    )
    path = _write_doc(tmp_path / "full.citrus", document)
    lines = _lines(path)
    assert lines[0] == "Citrus 文法 full"
    assert "引用 'shared/tokens'" in lines
    assert "文法名 Number" in lines
    assert "根规则 number" in lines
    assert "规则 number: [0-9]+（代码）" in lines
    assert "文法名 FloatingPoint" in lines
    assert "包含 Number" in lines
    assert "包含 Shared::Tokens" in lines
    assert "规则 number: super ('.' super)?" in lines
    assert (
        "规则 coupon-code: chars:/[a-z]+/i `abc` 'x'1*2 'y'*2 'z'1* "
        "[a-z0-9]5*9 <CouponCode> &'a' !'b' ~'c' . [^a-z\\]]? "
        '[[:alpha:]_] "str\\n" term:(number | super)（代码）'
    ) in lines


def test_minimal_grammar(tmp_path):
    document = "grammar Bare\n  rule start\n    number\n  end\nend\n"
    path = _write_doc(tmp_path / "bare.citrus", document)
    assert _lines(path) == [
        "Citrus 文法 bare",
        "文法名 Bare",
        "规则 start: number",
    ]


def test_gbk_citrus(tmp_path):
    document = _DOCUMENT.replace("# 加法文法", "# 加法文法（全部）")
    path = tmp_path / "addition.citrus"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Citrus 文法 addition"
    assert lines[-1] == _EXPECTED[-1]


_RULE = "grammar G\n  rule start\n    number\n  end\nend\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.citrus": "",
        "comments-only.citrus": "# 只有注释\n",
        "prose.citrus": "这不是 文法\nhello world\n",
        "require-only.citrus": "require 'tokens'\n",
        "dup-require.citrus": "require 'a'\nrequire 'a'\n" + _RULE,
        "bare-require.citrus": "require tokens\n" + _RULE,
        "no-grammar.citrus": "rule start\n  number\nend\n",
        "lower-grammar.citrus": "grammar bare\n  rule s\n    n\n  end\nend\n",
        "dup-grammar.citrus": _RULE + _RULE,
        "no-rules.citrus": "grammar G\nend\n",
        "include-only.citrus": "grammar G\n  include Common\nend\n",
        "dup-include.citrus": (
            "grammar G\n  include Common\n  include Common\n"
            "  rule s\n    n\n  end\nend\n"
        ),
        "dup-root.citrus": (
            "grammar G\n  root s\n  root s\n  rule s\n    n\n  end\nend\n"
        ),
        "reserved-root.citrus": (
            "grammar G\n  root super\n  rule s\n    n\n  end\nend\n"
        ),
        "dup-rule.citrus": (
            "grammar G\n  rule s\n    a\n  end\n  rule s\n    b\n  end\nend\n"
        ),
        "digit-rule.citrus": "grammar G\n  rule 9lives\n    n\n  end\nend\n",
        "reserved-rule.citrus": "grammar G\n  rule end\n    n\n  end\nend\n",
        "super-rule.citrus": "grammar G\n  rule super\n    n\n  end\nend\n",
        "empty-rule.citrus": "grammar G\n  rule s\n  end\nend\n",
        "missing-rule-end.citrus": "grammar G\n  rule s\n    n\nend\n",
        "missing-grammar-end.citrus": "grammar G\n  rule s\n    n\n  end\n",
        "trailing.citrus": _RULE + "hello\n",
        "empty-branch.citrus": "grammar G\n  rule s\n    a |\n  end\nend\n",
        "leading-bar.citrus": "grammar G\n  rule s\n    | a\n  end\nend\n",
        "empty-group.citrus": "grammar G\n  rule s\n    ()\n  end\nend\n",
        "unclosed-group.citrus": "grammar G\n  rule s\n    (a b\n  end\nend\n",
        "unclosed-string.citrus": "grammar G\n  rule s\n    'abc\n  end\nend\n",
        "empty-string.citrus": "grammar G\n  rule s\n    ''\n  end\nend\n",
        "unclosed-regex.citrus": "grammar G\n  rule s\n    /abc\n  end\nend\n",
        "empty-regex.citrus": "grammar G\n  rule s\n    //\n  end\nend\n",
        "dup-regex-flag.citrus": "grammar G\n  rule s\n    /a/ii\n  end\nend\n",
        "unclosed-class.citrus": "grammar G\n  rule s\n    [0-9\n  end\nend\n",
        "empty-class.citrus": "grammar G\n  rule s\n    []\n  end\nend\n",
        "reversed-range.citrus": "grammar G\n  rule s\n    [z-a]\n  end\nend\n",
        "bad-posix.citrus": "grammar G\n  rule s\n    [[:9lives:]]\n  end\nend\n",
        "reserved-reference.citrus": "grammar G\n  rule s\n    rule\n  end\nend\n",
        "double-quantifier.citrus": "grammar G\n  rule s\n    n**\n  end\nend\n",
        "quantifier-first.citrus": "grammar G\n  rule s\n    * n\n  end\nend\n",
        "bare-count.citrus": "grammar G\n  rule s\n    'a'2\n  end\nend\n",
        "reversed-count.citrus": "grammar G\n  rule s\n    'a'3*2\n  end\nend\n",
        "reserved-label.citrus": "grammar G\n  rule s\n    super:n\n  end\nend\n",
        "lower-extension.citrus": "grammar G\n  rule s\n    n <node>\n  end\nend\n",
        "unclosed-extension.citrus": "grammar G\n  rule s\n    n <Node\n  end\nend\n",
        "double-extension.citrus": (
            "grammar G\n  rule s\n    n <Node> { x }\n  end\nend\n"
        ),
        "unclosed-code.citrus": "grammar G\n  rule s\n    n { def x; 1\n  end\nend\n",
        "empty-code.citrus": "grammar G\n  rule s\n    n {}\n  end\nend\n",
        "treetop-style.citrus": ("grammar G\n  rule s\n    a / b\n  end\nend\n"),
        "semicolon.citrus": "grammar G\n  rule s\n    a; b\n  end\nend\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.citrus")
    (folder / "3.citrus").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_citrus_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "addition.citrus")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "addition.citrus")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_citrus_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "addition.citrus")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Citrus .citrus" in usage_text("0.0.0")

    bad = tmp_path / "bad.citrus"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Citrus里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Citrus" in decision.stderr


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


def test_text_dialog_citrus_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "addition.citrus")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["addition.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "addition.CITRUS")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
