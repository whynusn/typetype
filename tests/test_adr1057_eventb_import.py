"""Event-B .bum/.buc 导入（ADR-1057）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k、B 机器 .mch、VDM-SL
.vdmsl、Lustre .lus、UPPAAL .xta、Petri 网 .pnml，唯
Event-B 的 Rodin 形 .bum（机器）/.buc（上下文）全路
不认。格式是根 org.eventb.core.machineFile /
contextFile，子元素同前缀，文字在 identifier/label/
predicate/assignment/target 属性里。改：严格对账根
与后缀、标识标签不重、机器须有事件、上下文须有实
质元素，模型元素抽成单个纯文本 .txt 进同一缓存与
文本预览队列，只渲染不调 Rodin、不生成证明义务；
顶层拖放/粘贴/命令行/转发、文本对话框、文件夹内
成员都认；压缩包内成员不递归。测试数据手写同形结
构（含上下文/卫式动作/GBK）。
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


_P = "org.eventb.core."
_DOCUMENT = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    f'<{_P}machineFile {_P}configuration="org.eventb.core.fwd">\n'
    f'  <{_P}seesContext name="a" {_P}target="CounterCtx"/>\n'
    f'  <{_P}variable name="b" {_P}identifier="count"/>\n'
    f'  <{_P}invariant name="c" {_P}label="inv1" '
    f'{_P}predicate="count \u2208 \u2115"/>\n'
    f'  <{_P}event name="d" {_P}label="INITIALISATION" '
    f'{_P}convergence="0">\n'
    f'    <{_P}action name="e" {_P}label="act1" '
    f'{_P}assignment="count \u2254 0"/>\n'
    f"  </{_P}event>\n"
    f'  <{_P}event name="f" {_P}label="inc">\n'
    f'    <{_P}parameter name="g" {_P}identifier="step"/>\n'
    f'    <{_P}guard name="h" {_P}label="grd1" '
    f'{_P}predicate="step \u003e 0"/>\n'
    f'    <{_P}action name="i" {_P}label="act1" '
    f'{_P}assignment="count \u2254 count + step"/>\n'
    f"  </{_P}event>\n"
    f"</{_P}machineFile>\n"
)
_EXPECTED = [
    "Event-B 机器",
    "看见上下文 CounterCtx",
    "变量 count",
    "不变式 inv1: count \u2208 \u2115",
    "事件 INITIALISATION",
    "动作 act1: count \u2254 0",
    "事件 inc",
    "参数 step",
    "卫式 grd1: step > 0",
    "动作 act1: count \u2254 count + step",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_machine(tmp_path):
    path = _write_doc(tmp_path / "Counter.bum")
    assert _lines(path) == _EXPECTED


def test_context_refines_and_theorem(tmp_path):
    document = (
        f"<{_P}contextFile>"
        f'<{_P}extendsContext name="a" {_P}target="BaseCtx"/>'
        f'<{_P}carrierSet name="b" {_P}identifier="STATE"/>'
        f'<{_P}constant name="c" {_P}identifier="idle"/>'
        f'<{_P}axiom name="d" {_P}label="axm1" '
        f'{_P}predicate="idle \u2208 STATE"/>'
        f'<{_P}axiom name="e" {_P}label="thm1" {_P}theorem="true" '
        f'{_P}predicate="idle = idle"/>'
        f"</{_P}contextFile>"
    )
    path = _write_doc(tmp_path / "CounterCtx.buc", document)
    assert _lines(path) == [
        "Event-B 上下文",
        "扩展上下文 BaseCtx",
        "载体集 STATE",
        "常量 idle",
        "公理 axm1: idle \u2208 STATE",
        "定理 thm1: idle = idle",
    ]
    machine = (
        f"<{_P}machineFile>"
        f'<{_P}refinesMachine name="a" {_P}target="Counter"/>'
        f'<{_P}variant name="b" {_P}expression="n - count"/>'
        f'<{_P}event name="c" {_P}label="inc">'
        f'<{_P}refinesEvent name="d" '
        f'{_P}abstractEventLabel="inc"/>'
        f'<{_P}witness name="e" {_P}label="step" '
        f'{_P}predicate="step = 1"/>'
        f"</{_P}event></{_P}machineFile>"
    )
    path = _write_doc(tmp_path / "Counter2.bum", machine)
    assert _lines(path) == [
        "Event-B 机器",
        "精化机器 Counter",
        "变体 n - count",
        "事件 inc",
        "精化事件 inc",
        "见证 step: step = 1",
    ]


def test_gbk_eventb(tmp_path):
    document = (
        '<?xml version="1.0" encoding="GBK"?>'
        f"<{_P}machineFile>"
        f'<{_P}variable name="a" {_P}identifier="计数"/>'
        f'<{_P}event name="b" {_P}label="清零">'
        f'<{_P}action name="c" {_P}label="act1" '
        f'{_P}assignment="计数 := 0"/>'
        f"</{_P}event></{_P}machineFile>"
    )
    path = tmp_path / "Demo.bum"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Event-B 机器",
        "变量 计数",
        "事件 清零",
        "动作 act1: 计数 := 0",
    ]


def test_bad_shape_rejected(tmp_path):
    base = f'<{_P}machineFile><{_P}event name="a" {_P}label="inc"/></{_P}machineFile>'
    cases = {
        "empty.bum": "",
        "plain.bum": "这不是机器\n",
        "wrong-root.bum": f"<{_P}contextFile/>",
        "root-suffix-mismatch.buc": base,
        "no-event.bum": (
            f"<{_P}machineFile>"
            f'<{_P}variable name="a" {_P}identifier="x"/>'
            f"</{_P}machineFile>"
        ),
        "empty-context.buc": f"<{_P}contextFile/>",
        "dup-variable.bum": (
            f"<{_P}machineFile>"
            f'<{_P}variable name="a" {_P}identifier="x"/>'
            f'<{_P}variable name="b" {_P}identifier="x"/>'
            f'<{_P}event name="c" {_P}label="inc"/>'
            f"</{_P}machineFile>"
        ),
        "dup-event.bum": (
            f"<{_P}machineFile>"
            f'<{_P}event name="a" {_P}label="inc"/>'
            f'<{_P}event name="b" {_P}label="inc"/>'
            f"</{_P}machineFile>"
        ),
        "missing-label.bum": (
            f'<{_P}machineFile><{_P}event name="a"/></{_P}machineFile>'
        ),
        "missing-predicate.bum": (
            f"<{_P}machineFile>"
            f'<{_P}invariant name="a" {_P}label="inv1"/>'
            f'<{_P}event name="b" {_P}label="inc"/>'
            f"</{_P}machineFile>"
        ),
        "missing-assignment.bum": (
            f"<{_P}machineFile>"
            f'<{_P}event name="a" {_P}label="inc">'
            f'<{_P}action name="b" {_P}label="act1"/>'
            f"</{_P}event></{_P}machineFile>"
        ),
        "dup-guard-action.bum": (
            f"<{_P}machineFile>"
            f'<{_P}event name="a" {_P}label="inc">'
            f'<{_P}guard name="b" {_P}label="g1" '
            f'{_P}predicate="x \u003e 0"/>'
            f'<{_P}action name="c" {_P}label="g1" '
            f'{_P}assignment="x \u2254 0"/>'
            f"</{_P}event></{_P}machineFile>"
        ),
        "unknown-element.bum": base.replace(
            f"</{_P}machineFile>", f"<{_P}query/></{_P}machineFile>"
        ),
        "unknown-event-child.bum": (
            f"<{_P}machineFile>"
            f'<{_P}event name="a" {_P}label="inc">'
            f"<{_P}query/></{_P}event></{_P}machineFile>"
        ),
        "entity.bum": (
            f'<?xml version="1.0"?><!DOCTYPE {_P}machineFile [<!ENTITY x "y">]>' + base
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.bum")
    (folder / "3.bum").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_eventb_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Counter.bum")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Counter.bum")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_eventb_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Counter.bum")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Event-B .bum/.buc" in usage_text("0.0.0")

    bad = tmp_path / "bad.bum"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Event-B 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Event-B" in decision.stderr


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


def test_text_dialog_eventb_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Counter.bum")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Counter.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.BUM")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
