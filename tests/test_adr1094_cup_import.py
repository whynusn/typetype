"""CUP .cup 导入（ADR-1094）。

盘点：JavaCC .jj（ADR-1093）已
认，唯 Java CUP（LALR 解析器生
成器）文法 .cup 全路不认。严格
对账单元：包/导入、用户代码四
段、终结/非终结符号声明、优先
级、起始符号、产生式；形不符
整份拒绝，文法抽成单个纯文本
.txt 进同一缓存与文本预览队
列，Java 代码串只标存在不执
行、引用符号须已声明且类别相
符；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员
都认；压缩包内成员不递归。测
试数据手写同形结构（含注释/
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


_DOCUMENT = """// 计算器文法
package calc;
import java_cup.runtime.*;
init with {: scanner.init(); :};
scan with {: return scanner.next_token(); :};
terminal SEMI, PLUS, MINUS, UMINUS;
terminal Integer NUMBER;
non terminal expr_list, expr_part;
non terminal Integer expr;
precedence left PLUS, MINUS;
precedence left UMINUS;
start with expr_list;
expr_list ::= expr_list expr_part | expr_part;
expr_part ::= expr:e {: System.out.println(e); :} SEMI;
expr ::= expr:e1 PLUS expr:e2 {: RESULT = e1 + e2; :}
       | MINUS expr:e {: RESULT = -e; :} %prec UMINUS
       | NUMBER:n {: RESULT = n; :}
       ;
"""
_EXPECTED = [
    "CUP 文法 calc",
    "包名 calc",
    "导入 java_cup.runtime.*",
    "初始化代码 { Java 代码 }",
    "扫描代码 { Java 代码 }",
    "终结符: SEMI, PLUS, MINUS, UMINUS",
    "终结符（Integer）: NUMBER",
    "非终结符: expr_list, expr_part",
    "非终结符（Integer）: expr",
    "优先级 左结合: PLUS, MINUS",
    "优先级 左结合: UMINUS",
    "起始符号: expr_list",
    "规则 expr_list:",
    "  备选 expr_list expr_part",
    "  备选 expr_part",
    "结束",
    "规则 expr_part:",
    "  备选 expr:e { Java 代码 } SEMI",
    "结束",
    "规则 expr:",
    "  备选 expr:e1 PLUS expr:e2 { Java 代码 }",
    "  备选 MINUS expr:e { Java 代码 } %prec UMINUS",
    "  备选 NUMBER:n { Java 代码 }",
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "calc.cup")
    assert _lines(path) == _EXPECTED


def test_code_sections_generics_and_empty_alternative(tmp_path):
    document = (
        "import static java.lang.Math.max;\n"
        "action code {: int depth; :};\n"
        "parser code {: public void report_error(String m, Object i) {} :};\n"
        "terminal COMMA, ID;\n"
        "nonterminal java.util.List<String> names;\n"
        "non terminal String[] parts;\n"
        "precedence right COMMA;\n"
        "precedence nonassoc ID;\n"
        "names ::= | names COMMA ID | error;\n"
        "parts ::= ID;\n"
    )
    path = _write_doc(tmp_path / "full.cup", document)
    lines = _lines(path)
    assert lines[0] == "CUP 文法 full"
    assert "导入 static java.lang.Math.max" in lines
    assert "动作代码 { Java 代码 }" in lines
    assert "解析器代码 { Java 代码 }" in lines
    assert "非终结符（java.util.List<String>）: names" in lines
    assert "非终结符（String[]）: parts" in lines
    assert "优先级 右结合: COMMA" in lines
    assert "优先级 无结合: ID" in lines
    assert "  备选 （空）" in lines
    assert "  备选 error" in lines
    assert lines[-1] == "结束"


def test_gbk_cup(tmp_path):
    document = _DOCUMENT.replace("// 计算器文法", "// 计算器文法（全部）")
    path = tmp_path / "calc.cup"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "CUP 文法 calc"
    assert lines[-1] == "结束"


_HEAD = "terminal A, B;\nnon terminal s;\n"
_RULE = "s ::= A;\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.cup": "",
        "comment-only.cup": "// 只有注释\n",
        "plain.cup": "这不是文法\n",
        "no-symbols.cup": _RULE,
        "no-nonterminal.cup": "terminal A;\n" + _RULE,
        "no-production.cup": _HEAD,
        "dup-symbol.cup": _HEAD + "terminal s;\n" + _RULE,
        "dup-in-list.cup": "terminal A, A;\nnon terminal s;\n" + _RULE,
        "reserved-name.cup": "terminal A, precedence;\nnon terminal s;\n" + _RULE,
        "keyword-name.cup": "terminal A, class;\nnon terminal s;\n" + _RULE,
        "error-declared.cup": "terminal A, error;\nnon terminal s;\n" + _RULE,
        "prec-undeclared.cup": _HEAD + "precedence left ZZZ;\n" + _RULE,
        "prec-nonterminal.cup": _HEAD + "precedence left s;\n" + _RULE,
        "prec-dup.cup": _HEAD + "precedence left A;\nprecedence right A;\n" + _RULE,
        "prec-bad-assoc.cup": _HEAD + "precedence middle A;\n" + _RULE,
        "start-terminal.cup": _HEAD + "start with A;\n" + _RULE,
        "start-undeclared.cup": _HEAD + "start with zzz;\n" + _RULE,
        "lhs-terminal.cup": _HEAD + "A ::= B;\n",
        "rhs-undeclared.cup": _HEAD + "s ::= ZZZ;\n",
        "dup-label.cup": _HEAD + "s ::= A:x B:x;\n",
        "result-label.cup": _HEAD + "s ::= A:RESULT;\n",
        "prec-undeclared-rule.cup": _HEAD + "s ::= A %prec ZZZ;\n",
        "prec-not-last.cup": _HEAD + "s ::= A %prec B B;\n",
        "code-out-of-order.cup": "scan with {: x(); :};\n"
        "init with {: y(); :};\n" + _HEAD + _RULE,
        "code-dup.cup": "action code {: :};\naction code {: :};\n" + _HEAD + _RULE,
        "decl-after-rule.cup": _HEAD + _RULE + "terminal C;\n",
        "unclosed-code.cup": _HEAD + "s ::= A {: oops ;\n",
        "unclosed-comment.cup": "/* 未闭合\n" + _HEAD + _RULE,
        "missing-semi.cup": _HEAD + "s ::= A\n",
        "trailing-junk.cup": _HEAD + _RULE + "@\n",
        "javacc-style.cup": "void a() : {} { <EOF> }\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.cup")
    (folder / "3.cup").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_cup_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "calc.cup")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "calc.cup")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_cup_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "calc.cup")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CUP .cup" in usage_text("0.0.0")

    bad = tmp_path / "bad.cup"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CUP里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CUP" in decision.stderr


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


def test_text_dialog_cup_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "calc.cup")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["calc.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "calc.CUP")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
