"""Agda 证明 .agda 导入（ADR-1041）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+ .tla、
Alloy .als、Promela .pml、NuSMV .smv、PRISM .prism、mCRL2
.mcrl2、CSP .csp、Lean .lean、Coq .v、Isabelle .thy，唯
Agda 的模块文件 .agda 全路不认。格式是可选 module 名
where 头、open import、data/record … where、postulate/
variable 块、签名 name : Type 与定义子句、infix/syntax/
pattern、{-# … #-} 编译指示等顶层声明，-- 与 {- -} 注释
（可嵌套），字符串原样保留。改：严格对账模块头、声明形
与子句先行签名，无定义整份拒绝，声明抽成单个纯文本
.txt 进同一缓存与文本预览队列，只渲染不调 Agda、不跟随
import；顶层拖放/粘贴/命令行/转发、文本对话框、文件夹
内成员都认；压缩包内成员不递归。只认 .agda。
测试数据手写同形结构（含记录/公设/GBK）。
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
    "{-# OPTIONS --safe #-}\n"
    "module Demo where\n"
    "\n"
    "open import Agda.Builtin.Nat using (Nat; zero; suc)\n"
    "\n"
    "data Colour : Set where\n"
    "  red : Colour\n"
    "  green : Colour\n"
    "\n"
    "next : Colour → Colour\n"
    "next red = green\n"
    "next green = red\n"
    "\n"
    "next-next : (c : Colour) → next (next c) ≡ c\n"
    "next-next red = refl\n"
    "next-next green = refl\n"
)
_EXPECTED = [
    "Agda 证明",
    "编译指示 {-# OPTIONS --safe #-}",
    "模块 module Demo where",
    "打开 open import Agda.Builtin.Nat using (Nat; zero; suc)",
    "数据 data Colour : Set where red : Colour green : Colour",
    "签名 next : Colour → Colour",
    "定义 next red = green",
    "定义 next green = red",
    "签名 next-next : (c : Colour) → next (next c) ≡ c",
    "定义 next-next red = refl",
    "定义 next-next green = refl",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_proof(tmp_path):
    path = _write_doc(tmp_path / "Demo.agda")
    assert _lines(path) == _EXPECTED


def test_record_postulate_and_operator(tmp_path):
    document = (
        "module Point where\n"
        "\n"
        "{- 外层\n"
        "   {- 嵌套注释 -} -}\n"
        "record Point : Set where\n"
        "  field\n"
        "    px : Nat\n"
        "    py : Nat\n"
        "\n"
        "postulate\n"
        "  origin : Point\n"
        "\n"
        "infixl 6 _+_\n"
        "\n"
        "_+_ : Nat → Nat → Nat\n"
        "zero + n = n\n"
        "suc m + n = suc (m + n)\n"
        "\n"
        "private\n"
        "  helper : Nat\n"
        "  helper = zero\n"
    )
    path = _write_doc(tmp_path / "Point.agda", document)
    assert _lines(path) == [
        "Agda 证明",
        "模块 module Point where",
        "记录 record Point : Set where field px : Nat py : Nat",
        "公设 postulate origin : Point",
        "中缀 infixl 6 _+_",
        "签名 _+_ : Nat → Nat → Nat",
        "定义 zero + n = n",
        "定义 suc m + n = suc (m + n)",
        "私有 private helper : Nat helper = zero",
    ]


def test_gbk_agda(tmp_path):
    document = "module Demo where\n-- 计数\none : Nat\none = suc zero\n"
    path = tmp_path / "Demo.agda"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Agda 证明",
        "模块 module Demo where",
        "签名 one : Nat",
        "定义 one = suc zero",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    head = "module Demo where\n"
    cases = {
        "empty.agda": "",
        "plain.agda": "这不是证明\n",
        "import-only.agda": head + "open import Agda.Builtin.Nat\n",
        "module-no-where.agda": "module Demo\none : Nat\none = zero\n",
        "module-late.agda": "one : Nat\none = zero\nmodule Demo where\n",
        "module-twice.agda": head + "module Other where\none : Nat\none = zero\n",
        "unknown-decl.agda": head + "frobnicate one\n",
        "clause-no-sig.agda": head + "one = zero\n",
        "sig-no-type.agda": head + "one :\n",
        "sig-keyword.agda": head + "where : Nat\n",
        "sig-dup.agda": head + "one : Nat\none = zero\none : Nat\none = suc zero\n",
        "data-no-colon.agda": head + "data Colour where\n  red : Colour\n",
        "data-where-empty.agda": head + "data Colour : Set where\n",
        "data-ctor-no-type.agda": head + "data Colour : Set where\n  red\n",
        "record-no-where.agda": head + "record Point : Set\n",
        "postulate-empty.agda": head + "postulate\n",
        "postulate-no-type.agda": head + "postulate\n  origin\n",
        "infix-no-level.agda": head + "infixl _+_\none : Nat\none = zero\n",
        "pattern-no-eq.agda": head + "pattern one\n",
        "bad-pragma.agda": "{-# FROBNICATE #-}\n" + head + "one : Nat\none = zero\n",
        "indented-first.agda": "  one : Nat\n  one = zero\n",
        "unbalanced.agda": head + "one : (Nat\none = zero\n",
        "unterminated-comment.agda": head + "{- 没完\none : Nat\n",
        "unterminated-string.agda": head + 'one : Nat\none = "没完\n',
        "open-bad.agda": head + "open import\none : Nat\none = zero\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.agda")
    (folder / "3.agda").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_agda_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.agda")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.agda")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_agda_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.agda")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Agda 证明 .agda" in usage_text("0.0.0")

    bad = tmp_path / "bad.agda"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Agda 证明里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Agda 证明" in decision.stderr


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


def test_text_dialog_agda_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.agda")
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
    path = _write_doc(tmp_path / "UPPER.AGDA")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
