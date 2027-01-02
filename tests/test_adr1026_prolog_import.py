"""Prolog 规则 .prolog 导入（ADR-1026）。

盘点：规则族已认
Notation3 .n3、RIF .rif、
CLIPS .clp、Drools .drl，
唯 Prolog 逻辑程序的
.prolog 全路不认。格式是
子句文件：指令/查询/事
实/规则/DCG 文法，句点
收尾，% 与 /* */ 注释。
改：严格对账子句句点/头
形/规则体，未知形整份拒
绝，事实与规则抽成单个纯
文本 .txt 进同一缓存与文
本预览队列，目标只渲染不
执行、不跟随 use_module；
顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内
成员都认；压缩包内成员不
递归。只认 .prolog，泛用
的 .pl/.pro 不认。测试数
据手写同形结构（含模块指
令/文法/列表尾/GBK）。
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
    "% 诊所知识库\n"
    ":- module(clinic, [adult/1, greet/1]).\n"
    ":- use_module(library(lists)).\n"
    "person(tom, 30).\n"
    "person('Mary Jane', 17).\n"
    "adult(Name) :- person(Name, Age), Age >= 18.\n"
    'greet(Name) :- adult(Name), format("你好 ~w~n", [Name]).\n'
    "sentence --> noun_phrase, verb_phrase.\n"
    "noun_phrase --> [the], [cat].\n"
    "?- adult(tom).\n"
)
_EXPECTED = [
    "Prolog 规则",
    "指令 module(clinic, [adult / 1, greet / 1])",
    "指令 use_module(library(lists))",
    "事实 person(tom, 30)",
    "事实 person('Mary Jane', 17)",
    "规则 adult(Name)：若 person(Name, Age), Age >= 18",
    '规则 greet(Name)：若 adult(Name), format("你好 ~w~n", [Name])',
    "文法 sentence：展开 noun_phrase, verb_phrase",
    "文法 noun_phrase：展开 [the], [cat]",
    "查询 adult(tom)",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_directives_facts_rules_and_dcg(tmp_path):
    path = _write_doc(tmp_path / "clinic.prolog")
    assert _lines(path) == _EXPECTED


def test_lists_dicts_and_operators(tmp_path):
    document = (
        "/* 外层 /* 嵌套 */ 仍注释 */\n"
        "append([], Ys, Ys).\n"
        "append([X|Xs], Ys, [X|Zs]) :- append(Xs, Ys, Zs).\n"
        "patient(person{name: tom, age: 30}).\n"
        "score(tom, 9.5).\n"
        "ready :- \\+ busy, (open ; closed), !.\n"
    )
    path = _write_doc(tmp_path / "shapes.prolog", document)
    assert _lines(path) == [
        "Prolog 规则",
        "事实 append([], Ys, Ys)",
        "规则 append([X|Xs], Ys, [X|Zs])：若 append(Xs, Ys, Zs)",
        "事实 patient(person{name:tom, age:30})",
        "事实 score(tom, 9.5)",
        "规则 ready：若 \\+ busy, (open ; closed), !",
    ]


def test_gbk_prolog(tmp_path):
    document = "person('小明', 20).\nadult(Name) :- person(Name, Age), Age >= 18.\n"
    path = tmp_path / "demo.prolog"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Prolog 规则",
        "事实 person('小明', 20)",
        "规则 adult(Name)：若 person(Name, Age), Age >= 18",
    ]


def test_bad_shape_and_no_construct_rejected(tmp_path):
    cases = {
        "empty.prolog": "",
        "plain.prolog": "这不是规则",
        "comment.prolog": "% 只有注释\n",
        "directive-only.prolog": ":- module(a, []).\n:- use_module(library(x)).\n",
        "query-only.prolog": "?- adult(tom).\n",
        "no-dot.prolog": "person(tom, 30)\n",
        "dot-glued.prolog": "person(tom).person(mary).\n",
        "empty-body.prolog": "adult(Name) :- .\n",
        "empty-dcg.prolog": "sentence --> .\n",
        "empty-directive.prolog": ":- .\n",
        "variable-head.prolog": "X(tom).\n",
        "number-head.prolog": "42.\n",
        "string-head.prolog": '"hello".\n',
        "head-tail.prolog": "person(tom) extra.\n",
        "unbalanced.prolog": "person(tom.\n",
        "unclosed-string.prolog": 'greet("你好).\n',
        "unclosed-atom.prolog": "person('tom).\n",
        "unclosed-comment.prolog": "/* 未闭合\nperson(tom).\n",
        "empty-clause.prolog": "person(tom). .\n",
        "stray-close.prolog": "person(tom)).\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.prolog")
    (folder / "3.prolog").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_prolog_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.prolog")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.prolog")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_prolog_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "clinic.prolog")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Prolog 规则 .prolog" in usage_text("0.0.0")

    bad = tmp_path / "bad.prolog"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Prolog 规则里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Prolog 规则" in decision.stderr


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


def test_text_dialog_prolog_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "clinic.prolog")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["clinic.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.PROLOG")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
