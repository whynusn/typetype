"""Idris 程序 .idr 导入（ADR-1042）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+ .tla、
Alloy .als、Promela .pml、NuSMV .smv、PRISM .prism、mCRL2
.mcrl2、CSP .csp、Lean .lean、Coq .v、Isabelle .thy、Agda
.agda，唯 Idris / Idris 2 的模块文件 .idr 全路不认。格式是
可选 module 名头、import、data/record/interface/
implementation、namespace/mutual/parameters 块、% 指令、
infixl 等结合性、签名 name : Type 与定义子句等顶层声明，
-- 与 ||| 行注释、{- -} 块注释（可嵌套），字符串原样保
留。改：严格对账模块头与声明形，无定义整份拒绝，声明抽成
单个纯文本 .txt 进同一缓存与文本预览队列，只渲染不调
Idris、不跟随 import；顶层拖放/粘贴/命令行/转发、文本对
话框、文件夹内成员都认；压缩包内成员不递归。只认 .idr。
测试数据手写同形结构（含记录/接口/GBK）。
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
    "-- 自然数加法\n"
    "||| 演示模块\n"
    "module Demo\n"
    "\n"
    "import Data.Nat\n"
    "\n"
    "%default total\n"
    "\n"
    "data Colour = Red | Green\n"
    "\n"
    "next : Colour -> Colour\n"
    "next Red = Green\n"
    "next Green = Red\n"
    "\n"
    "nextNext : (c : Colour) -> next (next c) = c\n"
    "nextNext Red = Refl\n"
    "nextNext Green = Refl\n"
)
_EXPECTED = [
    "Idris 程序",
    "模块 module Demo",
    "导入 import Data.Nat",
    "指令 %default total",
    "数据 data Colour = Red | Green",
    "签名 next : Colour -> Colour",
    "定义 next Red = Green",
    "定义 next Green = Red",
    "签名 nextNext : (c : Colour) -> next (next c) = c",
    "定义 nextNext Red = Refl",
    "定义 nextNext Green = Refl",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_program(tmp_path):
    path = _write_doc(tmp_path / "Demo.idr")
    assert _lines(path) == _EXPECTED


def test_record_interface_and_operator(tmp_path):
    document = (
        "module Point\n"
        "\n"
        "{- 外层\n"
        "   {- 嵌套注释 -} -}\n"
        "record Point where\n"
        "  constructor MkPoint\n"
        "  px : Nat\n"
        "  py : Nat\n"
        "\n"
        "interface Eq a where\n"
        "  eq : a -> a -> Bool\n"
        "\n"
        "implementation Eq Point where\n"
        "  eq p q = px p == px q\n"
        "\n"
        "infixl 6 <+>\n"
        "\n"
        "public export\n"
        "origin : Point\n"
        "origin = MkPoint 0 0\n"
    )
    path = _write_doc(tmp_path / "Point.idr", document)
    assert _lines(path) == [
        "Idris 程序",
        "模块 module Point",
        "记录 record Point where constructor MkPoint px : Nat py : Nat",
        "接口 interface Eq a where eq : a -> a -> Bool",
        "实现 implementation Eq Point where eq p q = px p == px q",
        "中缀 infixl 6 <+>",
        "签名 public export origin : Point",
        "定义 origin = MkPoint 0 0",
    ]


def test_gbk_idris(tmp_path):
    document = "module Demo\n-- 计数\none : Nat\none = S Z\n"
    path = tmp_path / "Demo.idr"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Idris 程序",
        "模块 module Demo",
        "签名 one : Nat",
        "定义 one = S Z",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    head = "module Demo\n"
    cases = {
        "empty.idr": "",
        "plain.idr": "这不是程序\n",
        "import-only.idr": head + "import Data.Nat\n",
        "module-where.idr": "module Demo where\none : Nat\none = Z\n",
        "module-late.idr": "one : Nat\none = Z\nmodule Demo\n",
        "module-twice.idr": head + "module Other\none : Nat\none = Z\n",
        "unknown-decl.idr": head + "frobnicate one\n",
        "sig-no-type.idr": head + "one :\n",
        "sig-keyword.idr": head + "where : Nat\n",
        "sig-dup.idr": head + "one : Nat\none = Z\none : Nat\none = S Z\n",
        "data-no-ctor.idr": head + "data Colour =\n",
        "data-where-empty.idr": head + "data Colour : Type where\n",
        "data-ctor-no-type.idr": head + "data Colour : Type where\n  Red\n",
        "record-no-where.idr": head + "record Point\n",
        "record-empty.idr": head + "record Point where\n",
        "interface-empty.idr": head + "interface Eq a where\n",
        "implementation-empty.idr": head + "implementation Eq Point where\n",
        "namespace-empty.idr": head + "namespace Inner\n",
        "infix-no-level.idr": head + "infixl <+>\none : Nat\none = Z\n",
        "bad-directive.idr": head + "%frobnicate one\none : Nat\none = Z\n",
        "indented-first.idr": "  one : Nat\n  one = Z\n",
        "unbalanced.idr": head + "one : (Nat\none = Z\n",
        "unterminated-comment.idr": head + "{- 没完\none : Nat\n",
        "unterminated-string.idr": head + 'one : Nat\none = "没完\n',
        "import-bad.idr": head + "import\none : Nat\none = Z\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.idr")
    (folder / "3.idr").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_idris_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.idr")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.idr")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_idris_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.idr")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Idris 程序 .idr" in usage_text("0.0.0")

    bad = tmp_path / "bad.idr"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Idris 程序里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Idris 程序" in decision.stderr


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


def test_text_dialog_idris_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.idr")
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
    path = _write_doc(tmp_path / "UPPER.IDR")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
