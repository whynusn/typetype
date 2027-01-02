"""CLIPS 规则 .clp 导入（ADR-1024）。

盘点：规则族已认
Notation3 .n3、RIF .rif，
本体族已认 OWL 各语法，
唯 CLIPS 专家系统构造文件
.clp 全路不认。格式是
defmodule/deftemplate/
deffacts/defrule/defclass
等 s 表达式构造，; 注释。
改：严格对账构造名/槽面/
defrule 的 => 两侧/重名，
未知构造整份拒绝，模板与
规则抽成单个纯文本 .txt
进同一缓存与文本预览队
列，顶层命令只渲染不执
行、不跟随 load；顶层拖
放/粘贴/命令行/转发、文
本对话框、文件夹内成员都
认；压缩包内成员不递归。
测试数据手写同形结构（含
绑定/否定/优先级/GBK）。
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
    "; 诊所规则\n"
    '(defmodule MAIN "主模块" (export ?ALL))\n'
    '(deftemplate person "人员"\n'
    "  (slot name (type STRING))\n"
    "  (slot age (type INTEGER) (range 0 150) (default 0))\n"
    "  (multislot tags (type SYMBOL)))\n"
    '(deffacts people "初始人员"\n'
    '  (person (name "张三") (age 30) (tags a b))\n'
    "  (color red))\n"
    "(defglobal ?*limit* = 18)\n"
    '(defrule greet "打招呼"\n'
    "  (declare (salience 10))\n"
    "  ?p <- (person (name ?n) (age ?a&:(> ?a ?*limit*)))\n"
    "  (not (greeted ?n))\n"
    "  =>\n"
    '  (printout t "你好 " ?n crlf)\n'
    "  (assert (greeted ?n)))\n"
    '(defclass Employee "员工" (is-a USER) (role concrete)\n'
    "  (slot salary (type FLOAT) (create-accessor read-write)))\n"
    "(definstances staff ([li] of Employee (salary 100.0)))\n"
    '(deffunction double (?x) "翻倍" (* ?x 2))\n'
    "(reset)\n(run)\n"
)
_EXPECTED = [
    "CLIPS 规则",
    "模块 MAIN：主模块（(export ?ALL)）",
    "模板 person：人员（name（STRING）；"
    "age（INTEGER，范围 0–150，默认 0）；tags（多值）（SYMBOL））",
    "事实集 people：初始人员",
    "事实 person：name=张三，age=30，tags=a b",
    "事实 color red",
    "全局变量 ?*limit* = 18",
    "规则 greet（优先级 10）：打招呼；若 ?p ← "
    "person：name=?n，age=?a&:(> ?a ?*limit*) 且 非（greeted ?n），"
    "则 (printout t 你好 ?n crlf)；(assert (greeted ?n))",
    "类 Employee：员工（上位类 USER；角色 concrete；"
    "salary（FLOAT，访问器 read-write））",
    "实例集 staff",
    "实例 li：Employee，salary=100.0",
    "函数 double（?x）：翻倍；(* ?x 2)",
    "命令 (reset)",
    "命令 (run)",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_constructs_facts_and_rule(tmp_path):
    path = _write_doc(tmp_path / "clinic.clp")
    assert _lines(path) == _EXPECTED


def test_pattern_forms_and_handlers(tmp_path):
    document = (
        "(deftemplate item (slot id) (slot state))\n"
        "(defrule check-all\n"
        "  (forall (item (id ?i)) (exists (item (id ?i) (state ok))))\n"
        "  (test (> ?i 0))\n"
        "  (or (flag on) (flag auto))\n"
        "  => (assert (checked)))\n"
        '(defgeneric describe "描述")\n'
        "(defmethod describe ((?x INTEGER)) (str-cat ?x))\n"
        "(defmessage-handler Employee print primary (?out) "
        "(printout ?out (send ?self get-salary)))\n"
    )
    path = _write_doc(tmp_path / "check.clp", document)
    assert _lines(path) == [
        "CLIPS 规则",
        "模板 item（id；state）",
        "规则 check-all；若 对所有 item：id=?i 均 "
        "存在（item：id=?i，state=ok） 且 条件 (> ?i 0) 且 "
        "flag on 或 flag auto，则 (assert (checked))",
        "泛型函数 describe：描述",
        "方法 describe（(?x INTEGER)）；(str-cat ?x)",
        "消息处理 Employee primary print（?out）；"
        "(printout ?out (send ?self get-salary))",
    ]


def test_gbk_clp(tmp_path):
    document = (
        '(deftemplate person "人员" (slot name))\n'
        '(deffacts init (person (name "李四")))\n'
    )
    path = tmp_path / "demo.clp"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "CLIPS 规则",
        "模板 person：人员（name）",
        "事实集 init",
        "事实 person：name=李四",
    ]


def test_bad_shape_and_no_construct_rejected(tmp_path):
    cases = {
        "empty.clp": "",
        "plain.clp": "这不是规则",
        "comment.clp": "; 只有注释\n",
        "commands.clp": "(reset)\n(run)\n",
        "unknown.clp": "(defwidget thing)\n",
        "no-arrow.clp": "(defrule r (a) (assert (b)))\n",
        "empty-lhs.clp": "(defrule r => (assert (b)))\n",
        "empty-rhs.clp": "(defrule r (a) =>)\n",
        "two-arrows.clp": "(defrule r (a) => (b) => (c))\n",
        "dup-template.clp": "(deftemplate a (slot x))\n(deftemplate a (slot y))\n",
        "dup-slot.clp": "(deftemplate a (slot x) (slot x))\n",
        "unknown-facet.clp": "(deftemplate a (slot x (sparkly 1)))\n",
        "no-slot.clp": "(deftemplate a)\n",
        "bad-declare.clp": "(defrule r (declare (speed 1)) (a) => (b))\n",
        "bad-global.clp": "(defglobal ?x = 1)\n",
        "bad-instance.clp": "(definstances s (li of Employee))\n",
        "unbalanced.clp": "(deftemplate a (slot x)\n",
        "extra-close.clp": "(deftemplate a (slot x)))\n",
        "unclosed-string.clp": '(deftemplate a "人员 (slot x))\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.clp")
    (folder / "3.clp").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_clp_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.clp")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.clp")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_clp_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "clinic.clp")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CLIPS 规则 .clp" in usage_text("0.0.0")

    bad = tmp_path / "bad.clp"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CLIPS 规则里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CLIPS 规则" in decision.stderr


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


def test_text_dialog_clp_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "clinic.clp")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["clinic.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.CLP")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
