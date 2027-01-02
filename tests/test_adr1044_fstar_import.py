"""F* 程序 .fst 导入（ADR-1044）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+ .tla、
Alloy .als、Promela .pml、NuSMV .smv、PRISM .prism、mCRL2
.mcrl2、CSP .csp、Lean .lean、Coq .v、Isabelle .thy、Agda
.agda、Idris .idr、Dafny .dfy，唯 F* 验证语言的程序文件
.fst 全路不认。格式是 module/open/friend、type、let/
let rec、val、assume、exception、new_effect/effect、
class/instance 等顶层声明，private/abstract/unfold/noeq
等修饰与 [@@ ...] 属性前置，#set-options 等指令行，
(* *) 块注释（可嵌套）、// 行注释，字符串与字符字面量
原样保留。改：严格对账声明形，无定义整份拒绝，声明抽成
单个纯文本 .txt 进同一缓存与文本预览队列，只渲染不调
F*、不跟随 open；顶层拖放/粘贴/命令行/转发、文本对话
框、文件夹内成员都认；压缩包内成员不递归。只认 .fst
（.fsti 接口不在口径内）。测试数据手写同形结构（含模
块/类/GBK）。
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
    "module Demo.Colour\n"
    "\n"
    "(* 颜色 *)\n"
    "type colour =\n"
    "  | Red\n"
    "  | Green\n"
    "\n"
    "let next (c: colour) : colour =\n"
    "  match c with\n"
    "  | Red -> Green\n"
    "  | Green -> Red\n"
)
_EXPECTED = [
    "F* 程序",
    "模块 module Demo.Colour",
    "类型 type colour = | Red | Green",
    "定义 let next (c: colour) : colour = match c with | Red -> Green | Green -> Red",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_program(tmp_path):
    path = _write_doc(tmp_path / "Demo.fst")
    assert _lines(path) == _EXPECTED


def test_open_class_attribute_and_directive(tmp_path):
    document = (
        "module Demo.Point\n"
        "\n"
        "open FStar.List.Tot\n"
        "\n"
        '#set-options "--z3rlimit 20"\n'
        "\n"
        "(* 外层\n"
        "   (* 嵌套注释 *) 仍在注释 *)\n"
        "noeq type point = {\n"
        "  px: int;\n"
        "  py: int;\n"
        "}\n"
        "\n"
        "class printable (a: Type) = {\n"
        "  to_string: a -> string;\n"
        "}\n"
        "\n"
        "[@@ erasable]\n"
        "instance printable_point : printable point = {\n"
        '  to_string = (fun _ -> "point");\n'
        "}\n"
        "\n"
        "val origin : point\n"
        "\n"
        "let rec sum (xs: list int) : Tot int =\n"
        "  match xs with\n"
        "  | [] -> 0\n"
        "  | x :: rest -> x + sum rest\n"
        "\n"
        "exception Bad of string\n"
    )
    path = _write_doc(tmp_path / "Point.fst", document)
    assert _lines(path) == [
        "F* 程序",
        "模块 module Demo.Point",
        "打开 open FStar.List.Tot",
        '选项 #set-options "--z3rlimit 20"',
        "类型 noeq type point = { px: int; py: int; }",
        "类 class printable (a: Type) = { to_string: a -> string; }",
        "实例 [@@ erasable] instance printable_point : printable point = "
        '{ to_string = (fun _ -> "point"); }',
        "声明 val origin : point",
        "定义 let rec sum (xs: list int) : Tot int = match xs with "
        "| [] -> 0 | x :: rest -> x + sum rest",
        "异常 exception Bad of string",
    ]


def test_gbk_fstar(tmp_path):
    document = "// 计数\nlet one : nat = 1\n"
    path = tmp_path / "Demo.fst"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "F* 程序",
        "定义 let one : nat = 1",
    ]


def test_bad_shape_and_no_definition_rejected(tmp_path):
    cases = {
        "empty.fst": "",
        "plain.fst": "这不是程序\n",
        "module-only.fst": "module Demo\n",
        "open-only.fst": "open FStar.List\n",
        "directive-only.fst": '#set-options "--z3rlimit 20"\n',
        "module-lower.fst": "module demo\nlet one = 1\n",
        "open-lower.fst": "open helper\nlet one = 1\n",
        "type-no-rhs.fst": "type colour =\n",
        "type-upper.fst": "type Colour = int\n",
        "let-no-eq.fst": "let one : nat\n",
        "let-no-body.fst": "let one =\n",
        "let-keyword.fst": "let match = 1\n",
        "val-no-type.fst": "val origin\n",
        "assume-no-type.fst": "assume val origin\n",
        "exception-lower.fst": "exception bad\n",
        "class-no-eq.fst": "class printable (a: Type)\n",
        "instance-no-eq.fst": "instance printable_point : printable point\n",
        "dup.fst": "let one = 1\nlet one = 2\n",
        "unknown-decl.fst": "frobnicate one\n",
        "indented-first.fst": "  let one = 1\n",
        "unbalanced.fst": "let next (c: int) : int =\n  (c + 1\n",
        "unterminated-comment.fst": "(* 没完\nlet one = 1\n",
        "unterminated-string.fst": 'let s = "没完\n',
        "attribute-only.fst": "[@@ erasable]\n",
        "directive-bad.fst": "#set-options 20\nlet one = 1\n",
        "fsti-shape.fst": "val one : nat\nlet one = 1\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.fst")
    (folder / "3.fst").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_fstar_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.fst")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.fst")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_fstar_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.fst")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "F* 程序 .fst" in usage_text("0.0.0")

    bad = tmp_path / "bad.fst"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "F* 程序里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个F* 程序" in decision.stderr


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


def test_text_dialog_fstar_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.fst")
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
    path = _write_doc(tmp_path / "UPPER.FST")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
