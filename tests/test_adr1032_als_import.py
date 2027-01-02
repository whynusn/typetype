"""Alloy 规约 .als 导入（ADR-1032）。

盘点：规则/约束族已认 Notation3 .n3、RIF .rif、CLIPS .clp、
Drools .drl、Prolog .prolog、MiniZinc .mzn、ASP .lp、SMT-LIB
.smt2、TPTP .tptp、TLA+ .tla，唯 Alloy 形式化规约的 .als
全路不认。格式是 module/open/sig/enum/fact/pred/fun/assert/
run/check 顶层单元，// 与 -- 行注释、/* */ 块注释。改：严格
对账顶层单元与声明形，未知单元与无声明整份拒绝，单元抽成
单个纯文本 .txt 进同一缓存与文本预览队列，只渲染不做模型
查找、不跟 open；顶层拖放/粘贴/命令行/转发、文本对话框、
文件夹内成员都认；压缩包内成员不递归。只认 .als。测试数据
手写同形结构（含枚举/函数/追加事实/GBK）。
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
    "module family\n"
    "sig Person { spouse: lone Person, parents: set Person }\n"
    "fact NoSelfParent { no p: Person | p in p.parents }\n"
    "pred show { some Person }\n"
    "run show for 3\n"
)
_EXPECTED = [
    "Alloy 规约 family",
    "签名 sig Person { spouse: lone Person, parents: set Person }",
    "事实 fact NoSelfParent { no p: Person | p in p.parents }",
    "谓词 pred show { some Person }",
    "运行 run show for 3",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_family_spec(tmp_path):
    path = _write_doc(tmp_path / "family.als")
    assert _lines(path) == _EXPECTED


def test_open_enum_fun_assert_and_appended_fact(tmp_path):
    document = (
        "// 队列规约\n"
        "module queue\n"
        "open util/ordering[State] as ord\n"
        "enum Color { Red, Green, Blue }\n"
        "abstract sig Node { next: lone Node }\n"
        "sig Head extends Node { shade: one Color } { shade = Red }\n"
        "-- 函数与断言\n"
        "fun reach[n: Node]: set Node { n.^next }\n"
        "assert Acyclic { no n: Node | n in n.^next }\n"
        "check Acyclic for 5 but 2 Node\n"
    )
    path = _write_doc(tmp_path / "queue.als", document)
    assert _lines(path) == [
        "Alloy 规约 queue",
        "打开 open util/ordering[State] as ord",
        "枚举 enum Color { Red, Green, Blue }",
        "签名 abstract sig Node { next: lone Node }",
        "签名 sig Head extends Node { shade: one Color } { shade = Red }",
        "函数 fun reach[n: Node]: set Node { n.^next }",
        "断言 assert Acyclic { no n: Node | n in n.^next }",
        "检查 check Acyclic for 5 but 2 Node",
    ]


def test_gbk_als(tmp_path):
    document = "module demo\n/* 上限说明 */\nsig Label { text: one Int }\n"
    path = tmp_path / "demo.als"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Alloy 规约 demo",
        "签名 sig Label { text: one Int }",
    ]


def test_bad_shape_and_no_declaration_rejected(tmp_path):
    cases = {
        "empty.als": "",
        "plain.als": "这不是规约\n",
        "module-only.als": "module demo\n",
        "open-only.als": "open util/ordering[State]\n",
        "run-only.als": "run show for 3\n",
        "unknown-top.als": "module demo\nFOO bar\nsig A {}\n",
        "sig-no-brace.als": "sig A\n",
        "sig-bad-name.als": "sig 123 {}\n",
        "sig-keyword-name.als": "sig fact {}\n",
        "sig-field-no-colon.als": "sig A { x Int }\n",
        "sig-field-trailing-comma.als": "sig A { x: Int, }\n",
        "sig-extends-bad.als": "sig A extends 123 {}\n",
        "enum-empty.als": "enum Color {}\n",
        "enum-bad-member.als": "enum Color { Red, 123 }\n",
        "fact-empty.als": "sig A {}\nfact F {}\n",
        "pred-param-no-colon.als": "sig A {}\npred p[x A] { some x }\n",
        "fun-no-type.als": "sig A {}\nfun f[x: A] { x }\n",
        "assert-trailing-op.als": "sig A {}\nassert C { some A and }\n",
        "run-no-name.als": "sig A {}\nrun for 3\n",
        "run-bad-scope.als": "sig A {}\npred p { some A }\nrun p for many\n",
        "module-not-first.als": "sig A {}\nmodule demo\n",
        "unbalanced.als": "sig A { x: Int\n",
        "stray-close.als": "sig A {}}\n",
        "unclosed-comment.als": "/* 未闭合\nsig A {}\n",
        "string-literal.als": 'sig A { x: one Int }\nfact F { x = "上限" }\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.als")
    (folder / "3.als").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_als_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "family.als")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "family.als")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_als_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "family.als")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Alloy 规约 .als" in usage_text("0.0.0")

    bad = tmp_path / "bad.als"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Alloy 规约里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Alloy 规约" in decision.stderr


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


def test_text_dialog_als_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "family.als")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["family.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.ALS")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
