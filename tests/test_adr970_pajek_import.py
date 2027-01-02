"""Pajek 图导入（ADR-970）。

盘点：图数据侧已认 GraphML
（ADR-947）、GEXF（ADR-966）、
XGMML（ADR-967）、TGF
（ADR-968）与 Graphviz .gv
（ADR-969），唯 Pajek 网络分析
的 .net 全路不认——网络题与节
点/边标签只能在图工具里逐个复
制。格式实为纯文本分段表
（*Network 题、*Vertices 节
点表、*Arcs/*Edges 边表，文
字在节点引号标签与边 l 标
签）。改：有界解析抽网络题/节
点/边成单个纯文本 .txt 进同一
缓存与文本预览队列；顶层拖放/
粘贴/命令行/转发、文本对话
框、文件夹内成员都认；后缀泛
用，须有 *Vertices 段、形不
符/没有节点/没有文字不认，压
缩包内成员不递归。测试数据手
写同形结构（含注释/坐标参数/
邻接表/矩阵/GBK 编码）。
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


_GRAPH = """% 植物关系图注释
*Network "植物关系"
*Vertices 3
1 "植物" 0.5 0.5 0.0 ic Green
2 "阳光" 0.1 0.9
3 "土壤"
*Arcs
1 2 1.0 l "需要"
3 1 2.0
"""
_EXPECTED = [
    "植物关系",
    "植物",
    "阳光",
    "土壤",
    "植物 → 阳光：需要",
    "土壤 → 植物",
]


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_pajek_title_nodes_arcs_and_comments(tmp_path):
    # 网络题居首、节点逐行、有向
    # 边拼关系且 l 标签缀后；注释/
    # 坐标/权重/颜色不进正文。
    path = _write_graph(tmp_path / "graph.net")
    assert _lines(path) == _EXPECTED


def test_uppercase_suffix(tmp_path):
    path = _write_graph(tmp_path / "GRAPH.NET")
    assert _lines(path) == _EXPECTED


def test_undirected_edges_and_relation_section_name(tmp_path):
    # 无向边横线；多关系段名作该
    # 段边标签，边自有标签优先。
    document = (
        '*Vertices 3\n1 "甲"\n2 "乙"\n3 "丙"\n*Edges :1 "朋友"\n1 2 1\n2 3 1 l "同事"\n'
    )
    path = _write_graph(tmp_path / "edges.net", document)
    assert _lines(path) == ["甲", "乙", "丙", "甲 — 乙：朋友", "乙 — 丙：同事"]


def test_arcslist_and_edgeslist(tmp_path):
    document = (
        '*Vertices 3\n1 "甲"\n2 "乙"\n3 "丙"\n*Arcslist\n1 2 3\n*Edgeslist\n2 3\n'
    )
    path = _write_graph(tmp_path / "list.net", document)
    assert _lines(path) == ["甲", "乙", "丙", "甲 → 乙", "甲 → 丙", "乙 — 丙"]


def test_matrix_form(tmp_path):
    # 邻接矩阵非零格按行列拼有向
    # 关系，零格不拼。
    document = '*Vertices 3\n1 "甲"\n2 "乙"\n3 "丙"\n*Matrix\n0 1 0\n0 0 2.5\n1 0 0\n'
    path = _write_graph(tmp_path / "matrix.net", document)
    assert _lines(path) == ["甲", "乙", "丙", "甲 → 乙", "乙 → 丙", "丙 → 甲"]


def test_bare_label_unlabeled_and_redefinition(tmp_path):
    # 裸标签认；无标签节点（只有
    # 坐标）id 不进正文，边端点无
    # 标签只出边标签；重定义取末
    # 个标签。
    document = (
        "*Vertices 3\n"
        "1 Alpha 0.5 0.5\n"
        "2 0.1 0.2\n"
        '3 "丙"\n3 "丙改"\n'
        "*Arcs\n"
        '1 2 1 l "指向无名"\n'
        "1 3 1\n"
    )
    path = _write_graph(tmp_path / "bare.net", document)
    assert _lines(path) == ["Alpha", "丙改", "指向无名", "Alpha → 丙改"]


def test_unknown_section_skipped(tmp_path):
    # partition 等未知段整段跳过，
    # 其数值行不误作节点/边。
    document = '*Vertices 2\n1 "甲"\n2 "乙"\n*Partition 分组\n1\n2\n*Edges\n1 2 1\n'
    path = _write_graph(tmp_path / "part.net", document)
    assert _lines(path) == ["甲", "乙", "甲 — 乙"]


def test_gbk_encoded_graph(tmp_path):
    # 中文图常见 GBK 编码，本地文
    # 本单点解码。
    path = tmp_path / "gbk.net"
    path.write_bytes(_GRAPH.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_garbage_no_vertices_and_empty_rejected(tmp_path):
    bad = tmp_path / "bad.net"
    bad.write_text("hello\n1 甲\n", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    no_vertices = tmp_path / "novert.net"
    no_vertices.write_text('*Network "只有题"\n*Arcs\n1 2 1\n', encoding="utf-8")
    assert classify_import_urls([no_vertices.as_uri()]) == []

    empty = tmp_path / "empty.net"
    empty.write_text("*Vertices 0\n", encoding="utf-8")
    assert classify_import_urls([empty.as_uri()]) == []


def test_blank_labels_without_text_rejected(tmp_path):
    # 节点全无标签、边无标签：没
    # 有文字不认。
    document = "*Vertices 2\n1 0.5 0.5\n2 0.1 0.2\n*Arcs\n1 2 1\n"
    path = _write_graph(tmp_path / "blank.net", document)
    assert classify_import_urls([path.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.net")
    (folder / "3.net").write_text("*Vertices 0\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_pajek_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.net")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.net")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_pajek_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "graph.net")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Pajek 图 .net" in usage_text("0.0.0")

    bad = tmp_path / "bad.net"
    bad.write_text("*Vertices 0\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Pajek 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Pajek 图" in decision.stderr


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


def test_text_dialog_pajek_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "graph.net")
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


def test_bridge_open_import_url_accepts_pajek(tmp_path):
    path = _write_graph(tmp_path / "graph.net")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
