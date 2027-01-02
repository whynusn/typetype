"""SIF 图导入（ADR-971）。

盘点：图数据侧已认 GraphML
（ADR-947）、GEXF（ADR-966）、
XGMML（ADR-967）、TGF
（ADR-968）、Graphviz .gv
（ADR-969）与 Pajek .net
（ADR-970），唯 Cytoscape 的
简单交互格式 .sif 全路不认——
节点与关系只能在图工具里逐个
复制。格式实为纯文本行表（每
行「源 关系 目标…」，孤立节
点单独一行，制表符分隔时节点
名可含空格）。改：有界解析抽
节点/关系成单个纯文本 .txt 进
同一缓存与文本预览队列；顶层
拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；两
字段行形不符/没有节点文字不
认，压缩包内成员不递归。测试
数据手写同形结构（含制表符含
空格名/一源多目标/GBK 编
码）。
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


_GRAPH = "植物\t需要\t阳光\n土壤 滋养 植物\n孤立节点\n"
_EXPECTED = [
    "植物",
    "阳光",
    "土壤",
    "孤立节点",
    "植物 — 阳光：需要",
    "土壤 — 植物：滋养",
]


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_sif_nodes_relations_and_isolated(tmp_path):
    # 节点按首现序逐行（边里反复
    # 出现不重复出），关系拼行且
    # 类型缀后，孤立节点同出口径。
    path = _write_graph(tmp_path / "graph.sif")
    assert _lines(path) == _EXPECTED


def test_uppercase_suffix(tmp_path):
    path = _write_graph(tmp_path / "GRAPH.SIF")
    assert _lines(path) == _EXPECTED


def test_one_source_many_targets(tmp_path):
    # 一行多目标逐个展开关系，节
    # 点仍按首现序。
    document = "甲 认识 乙 丙 丁\n"
    path = _write_graph(tmp_path / "many.sif", document)
    assert _lines(path) == [
        "甲",
        "乙",
        "丙",
        "丁",
        "甲 — 乙：认识",
        "甲 — 丙：认识",
        "甲 — 丁：认识",
    ]


def test_tab_separated_names_with_spaces(tmp_path):
    # 制表符分隔时节点名可含空
    # 格，不被拆成多字段。
    document = "Alpha Beta\tbinds\tGamma Delta\n"
    path = _write_graph(tmp_path / "spaces.sif", document)
    assert _lines(path) == [
        "Alpha Beta",
        "Gamma Delta",
        "Alpha Beta — Gamma Delta：binds",
    ]


def test_duplicate_relation_kept(tmp_path):
    # 同文关系是正文不去重（与节
    # 点首现去重口径不同）。
    document = "甲 认识 乙\n甲 认识 乙\n"
    path = _write_graph(tmp_path / "dup.sif", document)
    assert _lines(path) == ["甲", "乙", "甲 — 乙：认识", "甲 — 乙：认识"]


def test_blank_lines_and_extra_whitespace(tmp_path):
    document = "\n  甲   认识   乙  \n\n"
    path = _write_graph(tmp_path / "blank.sif", document)
    assert _lines(path) == ["甲", "乙", "甲 — 乙：认识"]


def test_gbk_encoded_graph(tmp_path):
    # 中文图常见 GBK 编码，本地文
    # 本单点解码。
    path = tmp_path / "gbk.sif"
    path.write_bytes(_GRAPH.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_two_field_and_empty_rejected(tmp_path):
    # 两字段行形不符（缺关系或缺
    # 目标）整份拒绝，不按后缀猜；
    # 空文件/只有空白不认。
    bad = tmp_path / "bad.sif"
    bad.write_text("甲 乙\n", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    mixed = tmp_path / "mixed.sif"
    mixed.write_text("甲 认识 乙\n丙 丁\n", encoding="utf-8")
    assert classify_import_urls([mixed.as_uri()]) == []

    empty = tmp_path / "empty.sif"
    empty.write_text("\n  \n", encoding="utf-8")
    assert classify_import_urls([empty.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.sif")
    (folder / "3.sif").write_text("甲 乙\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_sif_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.sif")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.sif")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_sif_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "graph.sif")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SIF 图 .sif" in usage_text("0.0.0")

    bad = tmp_path / "bad.sif"
    bad.write_text("甲 乙\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SIF 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SIF 图" in decision.stderr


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


def test_text_dialog_sif_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "graph.sif")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.tgf *.gv *.net *.sif *.gw *.lgr *.tlp *.gdf *.dl *.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["graph.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_sif(tmp_path):
    path = _write_graph(tmp_path / "graph.sif")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
