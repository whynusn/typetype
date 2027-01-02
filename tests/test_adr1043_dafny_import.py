"""Dafny 程序 .dfy 导入（ADR-1043）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+ .tla、
Alloy .als、Promela .pml、NuSMV .smv、PRISM .prism、mCRL2
.mcrl2、CSP .csp、Lean .lean、Coq .v、Isabelle .thy、Agda
.agda、Idris .idr，唯 Dafny 验证语言的程序文件 .dfy 全路
不认。格式是 module/import/include、class/trait、
datatype/codatatype、newtype/type、const、function/
predicate、lemma、method、iterator 等顶层声明，
ghost/static/abstract/opaque 等修饰与 {:...} 属性前置，
规格子句与函数体续行，// 行注释、/* */ 块注释（可嵌
套），字符串与字符字面量原样保留。改：严格对账声明形，
无定义整份拒绝，声明抽成单个纯文本 .txt 进同一缓存与文
本预览队列，只渲染不调 Dafny、不跟随 import/include；顶
层拖放/粘贴/命令行/转发、文本对话框、文件夹内成员都
认；压缩包内成员不递归。只认 .dfy。测试数据手写同形结
构（含模块/类/GBK）。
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
    "// 自然数加法\n"
    "datatype Colour = Red | Green\n"
    "\n"
    "function Next(c: Colour): Colour\n"
    "{\n"
    "  if c == Red then Green else Red\n"
    "}\n"
    "\n"
    "lemma NextNext(c: Colour)\n"
    "  ensures Next(Next(c)) == c\n"
    "{\n"
    "}\n"
)
_EXPECTED = [
    "Dafny 程序",
    "数据 datatype Colour = Red | Green",
    "函数 function Next(c: Colour): Colour { if c == Red then Green else Red }",
    "引理 lemma NextNext(c: Colour) ensures Next(Next(c)) == c { }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_program(tmp_path):
    path = _write_doc(tmp_path / "Demo.dfy")
    assert _lines(path) == _EXPECTED


def test_module_class_and_attribute(tmp_path):
    document = (
        'include "Helper.dfy"\n'
        "\n"
        "module Demo {\n"
        "  import opened Helper\n"
        "\n"
        "  const Limit: nat := 10\n"
        "}\n"
        "\n"
        "/* 外层\n"
        "   /* 嵌套注释 */ 仍在注释 */\n"
        "class Point {\n"
        "  var px: int\n"
        "  var py: int\n"
        "\n"
        "  constructor(x: int, y: int)\n"
        "    ensures px == x && py == y\n"
        "  {\n"
        "    px, py := x, y;\n"
        "  }\n"
        "}\n"
        "\n"
        "{:extern}\n"
        "method Origin() returns (p: Point)\n"
        "  ensures p.px == 0\n"
        "\n"
        "ghost predicate Small(n: nat)\n"
        "{\n"
        "  n < 10\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "Point.dfy", document)
    assert _lines(path) == [
        "Dafny 程序",
        '包含 include "Helper.dfy"',
        "模块 module Demo { import opened Helper const Limit: nat := 10 }",
        "类 class Point { var px: int var py: int "
        "constructor(x: int, y: int) ensures px == x && py == y "
        "{ px, py := x, y; } }",
        "方法 {:extern} method Origin() returns (p: Point) ensures p.px == 0",
        "谓词 ghost predicate Small(n: nat) { n < 10 }",
    ]


def test_gbk_dafny(tmp_path):
    document = "// 计数\nconst One: nat := 1\n"
    path = tmp_path / "Demo.dfy"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Dafny 程序",
        "常量 const One: nat := 1",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.dfy": "",
        "plain.dfy": "这不是程序\n",
        "import-only.dfy": "import Helper\n",
        "include-only.dfy": 'include "Helper.dfy"\n',
        "module-empty.dfy": "module Demo {\n}\n",
        "module-no-brace.dfy": "module Demo\n",
        "class-empty.dfy": "class Point {\n}\n",
        "datatype-no-ctor.dfy": "datatype Colour =\n",
        "datatype-keyword-ctor.dfy": "datatype Colour = method\n",
        "newtype-no-eq.dfy": "newtype Small\n",
        "type-keyword.dfy": "type method = int\n",
        "const-no-type.dfy": "const Limit\n",
        "function-no-parens.dfy": "function Next: int\n",
        "method-keyword.dfy": "method requires()\n{\n}\n",
        "dup.dfy": "const One: nat := 1\nconst One: nat := 2\n",
        "unknown-decl.dfy": "frobnicate one\n",
        "export-top.dfy": "export Demo provides One\n",
        "constructor-top.dfy": "constructor()\n{\n}\n",
        "indented-first.dfy": "  const One: nat := 1\n",
        "unbalanced.dfy": "function Next(c: int): int\n{\n  c\n",
        "unbalanced-paren.dfy": "function Next(c: int: int\n{\n  c\n}\n",
        "unterminated-comment.dfy": "/* 没完\nconst One: nat := 1\n",
        "unterminated-string.dfy": 'const S: string := "没完\n',
        "import-bad.dfy": "import\nconst One: nat := 1\n",
        "attribute-only.dfy": "{:extern}\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.dfy")
    (folder / "3.dfy").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_dafny_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.dfy")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.dfy")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_dafny_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.dfy")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Dafny 程序 .dfy" in usage_text("0.0.0")

    bad = tmp_path / "bad.dfy"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Dafny 程序里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Dafny 程序" in decision.stderr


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


def test_text_dialog_dafny_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.dfy")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.DFY")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
