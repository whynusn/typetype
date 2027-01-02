"""Isabelle 证明 .thy 导入（ADR-1040）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+ .tla、
Alloy .als、Promela .pml、NuSMV .smv、PRISM .prism、mCRL2
.mcrl2、CSP .csp、Lean .lean、Coq .v，唯 Isabelle/HOL 的
theory 文件 .thy 全路不认。格式是 theory 名 imports … begin
头、definition/fun/datatype/record、lemma/theorem +
proof … qed（或 by/apply … done）、locale/context/
instantiation … end 等顶层命令，(* *) 注释可嵌套，字符串
与 cartouche 原样保留。改：严格对账 theory 头、命令形与
证明/context 配平，无定义整份拒绝，命令抽成单个纯文本
.txt 进同一缓存与文本预览队列，只渲染不调 Isabelle、不
跟随 imports；顶层拖放/粘贴/命令行/转发、文本对话框、
文件夹内成员都认；压缩包内成员不递归。只认 .thy。
测试数据手写同形结构（含 locale/数据类型/GBK）。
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
    "(* 自然数加法 *)\n"
    "theory Demo imports Main begin\n"
    "\n"
    "datatype colour = Red | Green\n"
    "\n"
    'fun next :: "colour \\<Rightarrow> colour" where\n'
    '  "next Red = Green"\n'
    '  | "next Green = Red"\n'
    "\n"
    'lemma next_next: "next (next c) = c"\n'
    "  by (cases c) simp_all\n"
    "\n"
    'theorem one_plus_one: "(1::nat) + 1 = 2"\n'
    "proof -\n"
    "  show ?thesis by simp\n"
    "qed\n"
    "\n"
    "end\n"
)
_EXPECTED = [
    "Isabelle 证明",
    "理论 theory Demo imports Main begin",
    "数据类型 datatype colour = Red | Green",
    '函数 fun next :: "colour \\<Rightarrow> colour" where "next Red = Green" | "next Green = Red"',
    '引理 lemma next_next: "next (next c) = c" by (cases c) simp_all',
    '定理 theorem one_plus_one: "(1::nat) + 1 = 2"',
    "证明 proof - show ?thesis by simp",
    "证毕 qed",
    "结束 end",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_proof(tmp_path):
    path = _write_doc(tmp_path / "Demo.thy")
    assert _lines(path) == _EXPECTED


def test_locale_record_and_text(tmp_path):
    document = (
        "theory Point imports Main\n"
        '  "HOL-Library.Real_Vector_Spaces" begin\n'
        "\n"
        "section \\<open>点与距离\\<close>\n"
        "\n"
        "(* 外层\n"
        "   (* 嵌套注释 *) *)\n"
        "record point =\n"
        "  px :: nat\n"
        "  py :: nat\n"
        "\n"
        "locale sized =\n"
        '  fixes size :: "point \\<Rightarrow> nat"\n'
        '  assumes size_pos: "0 \\<le> size p"\n'
        "begin\n"
        "\n"
        'lemma size_nonneg: "0 \\<le> size p"\n'
        "  by (rule size_pos)\n"
        "\n"
        "end\n"
        "\n"
        "text \\<open>收尾说明\\<close>\n"
        "\n"
        "end\n"
    )
    path = _write_doc(tmp_path / "Point.thy", document)
    assert _lines(path) == [
        "Isabelle 证明",
        '理论 theory Point imports Main "HOL-Library.Real_Vector_Spaces" begin',
        "节 section \\<open>点与距离\\<close>",
        "记录 record point = px :: nat py :: nat",
        '区域设置 locale sized = fixes size :: "point \\<Rightarrow> nat" assumes size_pos: "0 \\<le> size p" begin',
        '引理 lemma size_nonneg: "0 \\<le> size p" by (rule size_pos)',
        "结束 end",
        "文本 text \\<open>收尾说明\\<close>",
        "结束 end",
    ]


def test_gbk_isabelle(tmp_path):
    document = (
        "theory Demo imports Main begin\n"
        "(* 计数 *)\n"
        'definition one :: nat where "one = 1"\n'
        "end\n"
    )
    path = tmp_path / "Demo.thy"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Isabelle 证明",
        "理论 theory Demo imports Main begin",
        '定义 definition one :: nat where "one = 1"',
        "结束 end",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    head = "theory Demo imports Main begin\n"
    cases = {
        "empty.thy": "",
        "plain.thy": "这不是证明\n",
        "no-theory.thy": 'definition one :: nat where "one = 1"\nend\n',
        "no-imports.thy": "theory Demo begin\nend\n",
        "no-begin.thy": "theory Demo imports Main\nend\n",
        "import-only.thy": head + "end\n",
        "section-only.thy": head + "section \\<open>节\\<close>\nend\n",
        "unknown-decl.thy": head + "frobnicate one\nend\n",
        "def-no-where.thy": head + "definition one :: nat\nend\n",
        "def-keyword-name.thy": (
            head + 'definition lemma :: nat where "lemma = 1"\nend\n'
        ),
        "def-dup.thy": (
            head
            + 'definition one :: nat where "one = 1"\n'
            + 'definition one :: nat where "one = 2"\nend\n'
        ),
        "lemma-no-proof.thy": (
            head
            + 'lemma one: "(1::nat) = 1"\n'
            + 'definition two :: nat where "two = 2"\nend\n'
        ),
        "lemma-unfinished.thy": (head + 'lemma one: "(1::nat) = 1"\nproof -\nend\n'),
        "proof-stray.thy": (
            head + 'definition one :: nat where "one = 1"\nproof -\nqed\nend\n'
        ),
        "qed-stray.thy": (head + 'definition one :: nat where "one = 1"\nqed\nend\n'),
        "decl-in-proof.thy": (
            head
            + 'lemma one: "(1::nat) = 1"\nproof -\n'
            + 'definition two :: nat where "two = 2"\nqed\nend\n'
        ),
        "context-unclosed.thy": (
            head + "context begin\n" + 'definition one :: nat where "one = 1"\nend\n'
        ),
        "end-stray.thy": (head + 'definition one :: nat where "one = 1"\nend\nend\n'),
        "no-final-end.thy": head + 'definition one :: nat where "one = 1"\n',
        "unbalanced.thy": head + "definition one :: nat where one = (1\nend\n",
        "unterminated-comment.thy": head + "(* 没完\nend\n",
        "unterminated-string.thy": head + 'definition s where "s = 1\nend\n',
        "unterminated-cartouche.thy": head + "text \\<open>没完\nend\n",
        "indented-first.thy": "  theory Demo imports Main begin\nend\n",
        "datatype-no-eq.thy": head + "datatype colour\nend\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.thy")
    (folder / "3.thy").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_isabelle_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.thy")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.thy")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_isabelle_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.thy")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Isabelle 证明 .thy" in usage_text("0.0.0")

    bad = tmp_path / "bad.thy"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Isabelle 证明里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Isabelle 证明" in decision.stderr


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


def test_text_dialog_isabelle_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.thy")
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
    path = _write_doc(tmp_path / "UPPER.THY")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
