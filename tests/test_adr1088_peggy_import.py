"""Peggy .pegjs/.peggy 导入（ADR-1088）。

盘点：Nearley .ne（ADR-1087）
已认，唯同族的 Peggy（PEG.js
后继）解析器文法 .pegjs/.peggy
全路不认。严格对账单元：顶层
import 外部规则、全局初始化
{{ }} 与每次解析初始化 { }，
规则 name "显示名"? = 备选，
备选 / 分隔、序列空白并置，
元素含标签 label:、抽取 @、
文本 $、断言 &/! 与语义谓词
&{ }/!{ }、序列末动作 { }，
主体含规则引用、字符串（可带
i）、字符类 [...]（可带 i/u、
\\p{...}、[^] 特例）、任意字
符 . 与分组 (...)，后缀
?/*/+ 与重复 |count|、
|min..max, 分隔|（界可为整数/
前置标签/代码块），// 与
/* */ 注释，形不符整份拒绝，
文法抽成单个纯文本 .txt 进同
一缓存与文本预览队列，只渲染
不验证引用、不执行代码、不读
外部文件；顶层拖放/粘贴/命令
行/转发、文本对话框、文件夹
内成员都认；压缩包内成员不递
归。测试数据手写同形结构（含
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


_DOCUMENT = """// 算术表达式文法
{{
  const LIMIT = 100;
}}
{
  let depth = 0;
}
Expression
  = head:Term tail:(_ ("+" / "-") _ Term)* { return head; }
Term
  = head:Factor tail:(_ ("*" / "/") _ Factor)*
Factor "因子"
  = "(" _ @Expression _ ")"
  / Integer
Integer
  = digits:$[0-9]+ { return parseInt(digits, 10); }
_ = [ \\t\\n\\r]*
"""
_EXPECTED = [
    "Peggy 文法 ArithExpr",
    "全局初始化 {{ const LIMIT = 100; }}",
    "初始化 { let depth = 0; }",
    "规则 Expression =",
    '  备选 head:Term tail:( _ ( "+" / "-" ) _ Term )* { return head; }',
    "结束",
    "规则 Term =",
    '  备选 head:Factor tail:( _ ( "*" / "/" ) _ Factor )*',
    "结束",
    '规则 Factor "因子" =',
    '  备选 "(" _ @Expression _ ")"',
    "  备选 Integer",
    "结束",
    "规则 Integer =",
    "  备选 digits:$[0-9]+ { return parseInt(digits, 10); }",
    "结束",
    "规则 _ =",
    "  备选 [ \\t\\n\\r]*",
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.pegjs")
    assert _lines(path) == _EXPECTED


def test_import_repetition_predicate_pluck_and_class_flags(tmp_path):
    document = (
        'import { number, float as Float, "hex" as Hex } from "./number.js";\n'
        'import * as lib from "./lib.js"\n'
        "/* 列表与谓词 */\n"
        'list = word|1.., _ "," _|\n'
        "word = @num:$[a-z]i+ &{ return num.length < 10; }\n"
        'pair = count:small "x"|count| "y"|{ return 2; }|\n'
        "small = [0-9] { return 1; }\n"
        "any = [^]u / [\\p{ASCII}] / [^0-9]iu / . !.\n"
        "温度 = '温度' [一-龥]+\n"
    )
    path = _write_doc(tmp_path / "Word.peggy", document)
    lines = _lines(path)
    assert lines[0] == "Peggy 文法 Word"
    assert (
        '导入 import { number, float as Float, "hex" as Hex } from "./number.js"'
        in lines
    )
    assert '导入 import * as lib from "./lib.js"' in lines
    assert '  备选 word|1.., _ "," _|' in lines
    assert "  备选 @num:$[a-z]i+ &{ return num.length < 10; }" in lines
    assert '  备选 count:small "x"|count| "y"|{ return 2; }|' in lines
    assert "  备选 [^]u" in lines
    assert "  备选 [\\p{ASCII}]" in lines
    assert "  备选 [^0-9]iu" in lines
    assert "  备选 . !." in lines
    assert "规则 温度 =" in lines
    assert "  备选 '温度' [一-龥]+" in lines
    assert lines[-1] == "结束"


def test_gbk_peggy(tmp_path):
    document = _DOCUMENT.replace("// 算术表达式文法", "// 算术表达式文法（全部）")
    path = tmp_path / "ArithExpr.pegjs"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Peggy 文法 ArithExpr"
    assert lines[-1] == "结束"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.pegjs": "",
        "comment-only.pegjs": "// 只有注释\n",
        "init-only.pegjs": "{ const x = 1; }\n",
        "plain.pegjs": "这不是文法\n",
        "nearley-style.pegjs": 'expr -> "x"\n',
        "lark-style.pegjs": 'expr: "x"\n',
        "no-eq.pegjs": 'expr "x"\n',
        "digit-name.pegjs": '1expr = "x"\n',
        "empty-rule.pegjs": "expr =\n",
        "trailing-choice.pegjs": 'expr = "x" /\n',
        "leading-choice.pegjs": 'expr = / "x"\n',
        "empty-group.pegjs": "expr = ()\n",
        "unclosed-group.pegjs": 'expr = ("x"\n',
        "unclosed-string.pegjs": 'expr = "x\n',
        "bad-escape.pegjs": 'expr = "\\q"\n',
        "bad-unicode-escape.pegjs": 'expr = "\\u{d800}"\n',
        "reversed-class.pegjs": "expr = [z-a]\n",
        "empty-class.pegjs": "expr = []\n",
        "unclosed-class.pegjs": "expr = [a-z\n",
        "double-suffix.pegjs": 'expr = "x"*+\n',
        "suffix-after-repetition.pegjs": 'expr = "x"|2|*\n',
        "reversed-repetition.pegjs": 'expr = "x"|3..2|\n',
        "unknown-bound-label.pegjs": 'expr = "x"|count|\n',
        "unclosed-repetition.pegjs": 'expr = "x"|2\n',
        "empty-delimiter.pegjs": 'expr = "x"|2..,|\n',
        "dup-rule.pegjs": 'expr = "x"\nexpr = "y"\n',
        "dup-label.pegjs": 'expr = a:"x" a:"y"\n',
        "reserved-label.pegjs": 'expr = const:"x"\n',
        "action-not-last.pegjs": 'expr = "x" { return 1; } "y"\n',
        "unclosed-action.pegjs": 'expr = "x" { return 1;\n',
        "unclosed-comment.pegjs": '/* 未闭合\nexpr = "x"\n',
        "double-global-init.pegjs": '{{ const a = 1; }}\n{{ const b = 2; }}\nexpr = "x"\n',
        "import-collides-rule.pegjs": 'import { expr } from "./x.js"\nexpr = "x"\n',
        "import-no-source.pegjs": 'import { expr }\nmain = "x"\n',
        "trailing-junk.pegjs": 'expr = "x"\n@\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.pegjs")
    (folder / "3.peggy").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_peggy_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ArithExpr.pegjs")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ArithExpr.pegjs")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_peggy_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.peggy")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Peggy .pegjs/.peggy" in usage_text("0.0.0")

    bad = tmp_path / "bad.pegjs"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Peggy里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Peggy" in decision.stderr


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


def test_text_dialog_peggy_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.pegjs")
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
        "*.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ArithExpr.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.PEGGY")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
