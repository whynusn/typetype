"""Petri 网 .pnml 导入（ADR-1056）。

盘点：形式化族已认 SMT-LIB .smt2、TPTP .tptp、TLA+
.tla、Alloy .als、Promela .pml、NuSMV .smv、PRISM
.prism、mCRL2 .mcrl2、CSP .csp、Lean .lean、Coq .v、
Isabelle .thy、Agda .agda、Idris .idr、Dafny .dfy、F*
.fst、ATS .dats、PVS .pvs、Boogie .bpl、Viper .vpr、
Why3 .mlw、Maude .maude、K .k、B 机器 .mch、VDM-SL
.vdmsl、Lustre .lus、UPPAAL .xta，唯 Petri 网交换形
.pnml 全路不认。格式是根 pnml、net 内 page/place/
transition/arc，库所可带 initialMarking、弧可带
inscription，另有 referencePlace/referenceTransition
跨页引用。改：严格对账网元素与弧两端（二部），无
库所/变迁/弧整份拒绝，网元素抽成单个纯文本 .txt
进同一缓存与文本预览队列，只渲染不调 Petri 网工
具、不做可达性分析；顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都认；压缩包内成员不递
归。测试数据手写同形结构（含页/引用/铭文/GBK）。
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
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    "<pnml>\n"
    '  <net id="n1" type="http://www.pnml.org/version-2009/grammar/ptnet">\n'
    "    <name><text>生产者消费者</text></name>\n"
    '    <page id="pg1">\n'
    "      <name><text>主页面</text></name>\n"
    '      <place id="p1">\n'
    "        <name><text>空槽</text></name>\n"
    "        <initialMarking><text>2</text></initialMarking>\n"
    "      </place>\n"
    '      <place id="p2"><name><text>满槽</text></name></place>\n'
    '      <transition id="t1"><name><text>生产</text></name></transition>\n'
    '      <arc id="a1" source="p1" target="t1">\n'
    "        <inscription><text>1</text></inscription>\n"
    "      </arc>\n"
    '      <arc id="a2" source="t1" target="p2"/>\n'
    "    </page>\n"
    "  </net>\n"
    "</pnml>\n"
)
_EXPECTED = [
    "Petri 网",
    "网 n1 生产者消费者 http://www.pnml.org/version-2009/grammar/ptnet",
    "页 pg1 主页面",
    "库所 p1 空槽 初始标记 2",
    "库所 p2 满槽",
    "变迁 t1 生产",
    "弧 a1 p1 -> t1 1",
    "弧 a2 t1 -> p2",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_net(tmp_path):
    path = _write_doc(tmp_path / "Producer.pnml")
    assert _lines(path) == _EXPECTED


def test_reference_arc_type_and_namespace(tmp_path):
    document = (
        '<pnml xmlns="http://www.pnml.org/version-2009/grammar/pnml">'
        '<net id="n1"><place id="p1"/>'
        '<transition id="t1"><name><text>触发</text></name></transition>'
        '<page id="pg2"><referencePlace id="rp1" ref="p1"/>'
        '<referenceTransition id="rt1" ref="t1"/>'
        '<arc id="a1" source="rp1" target="rt1">'
        "<type><text>inhibitor</text></type></arc>"
        "</page></net></pnml>"
    )
    path = _write_doc(tmp_path / "Ref.pnml", document)
    assert _lines(path) == [
        "Petri 网",
        "网 n1",
        "库所 p1",
        "变迁 t1 触发",
        "页 pg2",
        "引用库所 rp1 -> p1",
        "引用变迁 rt1 -> t1",
        "弧 a1 rp1 -> rt1 inhibitor",
    ]


def test_gbk_pnml(tmp_path):
    document = (
        '<?xml version="1.0" encoding="GBK"?>'
        '<pnml><net id="n1"><name><text>计数</text></name>'
        '<place id="p1"><initialMarking><text>1</text></initialMarking></place>'
        '<transition id="t1"/>'
        '<arc id="a1" source="p1" target="t1"/>'
        "</net></pnml>"
    )
    path = tmp_path / "Demo.pnml"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Petri 网",
        "网 n1 计数",
        "库所 p1 初始标记 1",
        "变迁 t1",
        "弧 a1 p1 -> t1",
    ]


def test_bad_shape_and_bipartite_rejected(tmp_path):
    base = (
        '<pnml><net id="n1"><place id="p1"/><transition id="t1"/>'
        '<arc id="a1" source="p1" target="t1"/></net></pnml>'
    )
    cases = {
        "empty.pnml": "",
        "plain.pnml": "这不是网\n",
        "wrong-root.pnml": '<net id="n1"/>',
        "no-net.pnml": "<pnml/>",
        "no-place.pnml": ('<pnml><net id="n1"><transition id="t1"/></net></pnml>'),
        "no-transition.pnml": '<pnml><net id="n1"><place id="p1"/></net></pnml>',
        "no-arc.pnml": (
            '<pnml><net id="n1"><place id="p1"/><transition id="t1"/></net></pnml>'
        ),
        "dup-id.pnml": (
            '<pnml><net id="n1"><place id="p1"/><place id="p1"/>'
            '<transition id="t1"/><arc id="a1" source="p1" target="t1"/>'
            "</net></pnml>"
        ),
        "missing-id.pnml": (
            '<pnml><net id="n1"><place/><transition id="t1"/>'
            '<arc id="a1" source="p1" target="t1"/></net></pnml>'
        ),
        "arc-undeclared.pnml": (
            '<pnml><net id="n1"><place id="p1"/><transition id="t1"/>'
            '<arc id="a1" source="p1" target="t9"/></net></pnml>'
        ),
        "arc-place-place.pnml": (
            '<pnml><net id="n1"><place id="p1"/><place id="p2"/>'
            '<transition id="t1"/><arc id="a1" source="p1" target="p2"/>'
            "</net></pnml>"
        ),
        "arc-transition-transition.pnml": (
            '<pnml><net id="n1"><place id="p1"/><transition id="t1"/>'
            '<transition id="t2"/><arc id="a1" source="t1" target="t2"/>'
            "</net></pnml>"
        ),
        "bad-marking.pnml": (
            '<pnml><net id="n1"><place id="p1">'
            "<initialMarking><text>-1</text></initialMarking></place>"
            '<transition id="t1"/><arc id="a1" source="p1" target="t1"/>'
            "</net></pnml>"
        ),
        "ref-wrong-kind.pnml": (
            '<pnml><net id="n1"><place id="p1"/><transition id="t1"/>'
            '<referencePlace id="rp1" ref="t1"/>'
            '<arc id="a1" source="p1" target="t1"/></net></pnml>'
        ),
        "unknown-element.pnml": base.replace("</net>", "<query/></net>"),
        "empty-name.pnml": (
            '<pnml><net id="n1"><place id="p1"><name><text> </text></name>'
            '</place><transition id="t1"/>'
            '<arc id="a1" source="p1" target="t1"/></net></pnml>'
        ),
        "entity.pnml": (
            '<?xml version="1.0"?><!DOCTYPE pnml [<!ENTITY x "y">]>' + base
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.pnml")
    (folder / "3.pnml").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_pnml_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Producer.pnml")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Producer.pnml")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_pnml_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Producer.pnml")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Petri 网 .pnml" in usage_text("0.0.0")

    bad = tmp_path / "bad.pnml"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Petri 网里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Petri 网" in decision.stderr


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


def test_text_dialog_pnml_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Producer.pnml")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Producer.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.PNML")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
