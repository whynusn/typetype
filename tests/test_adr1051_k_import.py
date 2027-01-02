"""K 规约 .k 导入（ADR-1051）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude，唯 K Framework 重写规约文
件 .k 全路不认。格式是 requires "file.k" 文件依赖与
module NAME ... endmodule 模块（模块名可含连字符/
数字），模块内 imports/syntax/configuration/rule/
context/alias/claim 声明以行首关键字切分，// 行注释
与 /* */ 块注释，字符串字面量原样保留；参数化
module NAME{Sort} 明确不认。改：严格对账模块与声明
形，无定义整份拒绝，声明抽成单个纯文本 .txt 进同一
缓存与文本预览队列，只渲染不调 K 工具、不验证；顶
层拖放/粘贴/命令行/转发、文本对话框、文件夹内成员
都认；压缩包内成员不递归。测试数据手写同形结构（含
多模块/requires/GBK）。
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


_DOCUMENT = (
    "// 计数器规约\n"
    'requires "domains.k"\n'
    "\n"
    "module SIMPLE-UNTYPED-SYNTAX\n"
    "  imports DOMAINS\n"
    '  syntax Exp ::= Int | Id | Exp "+" Exp [left]\n'
    '               | "(" Exp ")" [bracket]\n'
    '  syntax priority Exp "+" Exp > Exp\n'
    "endmodule\n"
    "\n"
    "module SIMPLE-UNTYPED\n"
    "  imports SIMPLE-UNTYPED-SYNTAX\n"
    "  configuration <k> $PGM:Exp </k>\n"
    "                <env> .Map </env>\n"
    "  rule [add]: <k> I1:Int + I2:Int => I1 +Int I2 ... </k>\n"
    "  context HOLE + _\n"
    "  alias <k> X:Int => X ... </k>\n"
    "  claim <k> 1 + 2 => 3 </k>\n"
    "endmodule\n"
)
_EXPECTED = [
    "K 规约",
    '文件依赖 requires "domains.k"',
    "模块 module SIMPLE-UNTYPED-SYNTAX",
    "导入 imports DOMAINS",
    '语法 syntax Exp ::= Int | Id | Exp "+" Exp [left] | "(" Exp ")" [bracket]',
    '语法 syntax priority Exp "+" Exp > Exp',
    "模块 module SIMPLE-UNTYPED",
    "导入 imports SIMPLE-UNTYPED-SYNTAX",
    "配置 configuration <k> $PGM:Exp </k> <env> .Map </env>",
    "规则 rule [add]: <k> I1:Int + I2:Int => I1 +Int I2 ... </k>",
    "上下文 context HOLE + _",
    "规则别名 alias <k> X:Int => X ... </k>",
    "断言 claim <k> 1 + 2 => 3 </k>",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_spec(tmp_path):
    path = _write_doc(tmp_path / "Demo.k")
    assert _lines(path) == _EXPECTED


def test_requires_public_block_comment_and_strings(tmp_path):
    document = (
        "/* 外层注释\n"
        "   仍是注释 */\n"
        'requires "a.k"\n'
        'requires "b.k"\n'
        "module DEMO-2\n"
        "  imports public DOMAINS\n"
        "  imports private INTERNAL\n"
        '  syntax Exp ::= "http://x" | r"[0-9]+" [token]\n'
        '  syntax left Exp "+" Exp\n'
        '  syntax non-assoc Exp "<" Exp\n'
        "  rule <k> X:Int => X +Int 1 ... </k>\n"
        "    requires X >Int 0\n"
        "    ensures true\n"
        "endmodule\n"
    )
    path = _write_doc(tmp_path / "Demo2.k", document)
    assert _lines(path) == [
        "K 规约",
        '文件依赖 requires "a.k"',
        '文件依赖 requires "b.k"',
        "模块 module DEMO-2",
        "导入 imports public DOMAINS",
        "导入 imports private INTERNAL",
        '语法 syntax Exp ::= "http://x" | r"[0-9]+" [token]',
        '语法 syntax left Exp "+" Exp',
        '语法 syntax non-assoc Exp "<" Exp',
        "规则 rule <k> X:Int => X +Int 1 ... </k> requires X >Int 0 ensures true",
    ]


def test_deep_indent_continuation_folds(tmp_path):
    document = (
        "module DEEP\n"
        "    syntax Thing ::= Int\n"
        "        | Id\n"
        "    rule <k> X:Int\n"
        "        => X ... </k>\n"
        "endmodule\n"
    )
    path = _write_doc(tmp_path / "Deep.k", document)
    assert _lines(path) == [
        "K 规约",
        "模块 module DEEP",
        "语法 syntax Thing ::= Int | Id",
        "规则 rule <k> X:Int => X ... </k>",
    ]


def test_gbk_k(tmp_path):
    document = "// 计数\nmodule DEMO\n  syntax Thing ::= Int\nendmodule\n"
    path = tmp_path / "Demo.k"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "K 规约",
        "模块 module DEMO",
        "语法 syntax Thing ::= Int",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.k": "",
        "plain.k": "这不是规约\n",
        "requires-only.k": 'requires "a.k"\n',
        "imports-only.k": "module T\n  imports DOMAINS\nendmodule\n",
        "empty-module.k": "module T\nendmodule\n",
        "no-end.k": "module T\n  syntax Thing ::= Int\n",
        "extra-end.k": "module T\n  syntax Thing ::= Int\nendmodule\nendmodule\n",
        "trailing.k": "module T\n  syntax Thing ::= Int\nendmodule\nextra\n",
        "unknown-top.k": "load a.k\nmodule T\n  syntax Thing ::= Int\nendmodule\n",
        "parameterized.k": "module T{Sort}\n  syntax Thing ::= Int\nendmodule\n",
        "keyword-module.k": "module rule\n  syntax Thing ::= Int\nendmodule\n",
        "trailing-hyphen.k": "module T-\n  syntax Thing ::= Int\nendmodule\n",
        "dup-module.k": (
            "module T\n  syntax Thing ::= Int\nendmodule\n"
            "module T\n  syntax Other ::= Int\nendmodule\n"
        ),
        "dup-requires.k": (
            'requires "a.k"\nrequires "a.k"\n'
            "module T\n  syntax Thing ::= Int\nendmodule\n"
        ),
        "requires-after.k": (
            'module T\n  syntax Thing ::= Int\nendmodule\nrequires "a.k"\n'
        ),
        "requires-not-k.k": (
            'requires "a.txt"\nmodule T\n  syntax Thing ::= Int\nendmodule\n'
        ),
        "requires-unquoted.k": (
            "requires a.k\nmodule T\n  syntax Thing ::= Int\nendmodule\n"
        ),
        "unknown-decl.k": "module T\n  frobnicate Thing\nendmodule\n",
        "syntax-no-def.k": "module T\n  syntax Thing\nendmodule\n",
        "syntax-empty-prod.k": "module T\n  syntax Thing ::= Int |\nendmodule\n",
        "syntax-priority-no-gt.k": (
            "module T\n  syntax priority Thing Thing\nendmodule\n"
        ),
        "syntax-left-bare.k": "module T\n  syntax left\nendmodule\n",
        "imports-no-name.k": (
            "module T\n  imports\n  syntax Thing ::= Int\nendmodule\n"
        ),
        "imports-two.k": (
            "module T\n  imports A B\n  syntax Thing ::= Int\nendmodule\n"
        ),
        "config-no-tag.k": "module T\n  configuration $PGM\nendmodule\n",
        "config-mismatch.k": ("module T\n  configuration <k> $PGM </env>\nendmodule\n"),
        "config-unclosed.k": "module T\n  configuration <k> $PGM\nendmodule\n",
        "rule-no-arrow.k": "module T\n  rule <k> X </k>\nendmodule\n",
        "rule-empty-lhs.k": "module T\n  rule => X\nendmodule\n",
        "claim-no-arrow.k": "module T\n  claim <k> X </k>\nendmodule\n",
        "alias-no-arrow.k": "module T\n  alias <k> X </k>\nendmodule\n",
        "context-no-hole.k": "module T\n  context X + _\nendmodule\n",
        "unbalanced.k": "module T\n  rule f(X => X\nendmodule\n",
        "unterminated-comment.k": (
            "/* 没完\nmodule T\n  syntax Thing ::= Int\nendmodule\n"
        ),
        "unterminated-string.k": ('module T\n  syntax Thing ::= "没完\nendmodule\n'),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.k")
    (folder / "3.k").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_k_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.k")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.k")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_k_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.k")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "K 规约 .k" in usage_text("0.0.0")

    bad = tmp_path / "bad.k"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "K 规约里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个K 规约" in decision.stderr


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


def test_text_dialog_k_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.k")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr "
        "*.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.K")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
