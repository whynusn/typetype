"""mCRL2 规约 .mcrl2 导入（ADR-1036）。

盘点：规则/约束族已认 Notation3 .n3、RIF .rif、CLIPS .clp、
Drools .drl、Prolog .prolog、MiniZinc .mzn、ASP .lp、SMT-LIB
.smt2、TPTP .tptp、TLA+ .tla、Alloy .als、Promela .pml、NuSMV
.smv、PRISM .prism，唯 mCRL2 进程代数工具集的规约 .mcrl2
全路不认。格式是 sort/cons/map/var/eqn 数据段 + act/glob/
proc/init 进程段，% 行注释。改：严格对账段与声明/方程/进程
形，未知段与无进程整份拒绝，条目抽成单个纯文本 .txt 进同一
缓存与文本预览队列，只渲染不调 mCRL2；顶层拖放/粘贴/命令行/
转发、文本对话框、文件夹内成员都认；压缩包内成员不递归。
只认 .mcrl2。测试数据手写同形结构（含条件方程/GBK）。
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
    "% 交通灯\n"
    "sort Colour = struct red | green ?is_green;\n"
    "cons limit: Nat;\n"
    "map next: Colour -> Colour;\n"
    "var c: Colour;\n"
    "eqn next(red) = green;\n"
    "    next(green) = red;\n"
    "act press, light: Colour;\n"
    "proc Lamp(c: Colour) = press.light(c).Lamp(next(c)) + delta;\n"
    "init Lamp(red);\n"
)
_EXPECTED = [
    "mCRL2 规约",
    "类型 sort Colour = struct red | green ?is_green;",
    "构造子 cons limit: Nat;",
    "映射 map next: Colour -> Colour;",
    "变量 var c: Colour;",
    "方程 eqn next(red) = green;",
    "方程 eqn next(green) = red;",
    "动作 act press, light: Colour;",
    "进程 proc Lamp(c: Colour) = press.light(c).Lamp(next(c)) + delta;",
    "初始进程 init Lamp(red);",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_lamp_spec(tmp_path):
    path = _write_doc(tmp_path / "lamp.mcrl2")
    assert _lines(path) == _EXPECTED


def test_data_glob_sum_and_allow(tmp_path):
    document = (
        "sort State;\n"
        "sort Pair = Nat # Bool;\n"
        "cons zero, one: Nat;\n"
        "map plus: Nat # Nat -> Nat;\n"
        "var x, y: Nat;\n"
        "eqn x == y -> plus(x, y) = x;\n"
        "    var z: Nat;\n"
        "    plus(z, zero) = z;\n"
        "act tick;\n"
        "glob seen: Bool;\n"
        "proc Counter(x: Nat) = sum y: Nat. tick.Counter(x + y);\n"
        "proc Main = allow({tick}, Counter(zero));\n"
        "init Main;\n"
    )
    path = _write_doc(tmp_path / "counter.mcrl2", document)
    assert _lines(path) == [
        "mCRL2 规约",
        "类型 sort State;",
        "类型 sort Pair = Nat # Bool;",
        "构造子 cons zero, one: Nat;",
        "映射 map plus: Nat # Nat -> Nat;",
        "变量 var x, y: Nat;",
        "方程 eqn x == y -> plus(x, y) = x;",
        "变量 eqn var z: Nat;",
        "方程 eqn plus(z, zero) = z;",
        "动作 act tick;",
        "全局变量 glob seen: Bool;",
        "进程 proc Counter(x: Nat) = sum y: Nat. tick.Counter(x + y);",
        "进程 proc Main = allow({tick}, Counter(zero));",
        "初始进程 init Main;",
    ]


def test_gbk_mcrl2(tmp_path):
    document = "% 计数模型\nact inc;\nproc P = inc.P;\ninit P;\n"
    path = tmp_path / "demo.mcrl2"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "mCRL2 规约",
        "动作 act inc;",
        "进程 proc P = inc.P;",
        "初始进程 init P;",
    ]


def test_bad_shape_and_no_process_rejected(tmp_path):
    cases = {
        "empty.mcrl2": "",
        "plain.mcrl2": "这不是规约\n",
        "data-only.mcrl2": "sort State;\ncons zero: Nat;\n",
        "unknown-section.mcrl2": "foo bar;\nproc P = delta;\n",
        "section-empty.mcrl2": "act\nproc P = delta;\n",
        "sort-keyword-name.mcrl2": "sort proc;\nproc P = delta;\n",
        "sort-bad-struct.mcrl2": "sort S = struct;\nproc P = delta;\n",
        "sort-bad-type.mcrl2": "sort S = Nat ->;\nproc P = delta;\n",
        "cons-no-type.mcrl2": "cons zero;\nproc P = delta;\n",
        "cons-bad-name.mcrl2": "cons 123: Nat;\nproc P = delta;\n",
        "map-keyword-type.mcrl2": "map f: proc;\nproc P = delta;\n",
        "var-no-colon.mcrl2": "var x Nat;\nproc P = delta;\n",
        "eqn-no-eq.mcrl2": "eqn f(x);\nproc P = delta;\n",
        "eqn-empty-rhs.mcrl2": "eqn f(x) = ;\nproc P = delta;\n",
        "eqn-section-word.mcrl2": "eqn f(x) = sort;\nproc P = delta;\n",
        "act-bad-type.mcrl2": "act a: Nat #;\nproc P = delta;\n",
        "proc-no-eq.mcrl2": "proc P delta;\n",
        "proc-keyword-name.mcrl2": "proc delta = delta;\n",
        "proc-param-no-type.mcrl2": "proc P(x) = delta;\n",
        "proc-trailing-op.mcrl2": "proc P = delta +;\n",
        "init-not-last.mcrl2": "init P;\nproc P = delta;\n",
        "init-twice.mcrl2": "proc P = delta;\ninit P;\ninit P;\n",
        "init-no-semi.mcrl2": "proc P = delta;\ninit P\n",
        "unbalanced.mcrl2": "proc P = (delta;\n",
        "stray-close.mcrl2": "proc P = delta);\n",
        "quoted.mcrl2": 'proc P = "x";\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.mcrl2")
    (folder / "3.mcrl2").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_mcrl2_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "lamp.mcrl2")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "lamp.mcrl2")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_mcrl2_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "lamp.mcrl2")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "mCRL2 规约 .mcrl2" in usage_text("0.0.0")

    bad = tmp_path / "bad.mcrl2"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "mCRL2 规约里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个mCRL2 规约" in decision.stderr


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


def test_text_dialog_mcrl2_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "lamp.mcrl2")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["lamp.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.MCRL2")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
