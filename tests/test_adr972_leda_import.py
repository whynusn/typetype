"""LEDA 图导入（ADR-972）。

盘点：图数据侧已认 GraphML
（ADR-947）、GEXF（ADR-966）、
XGMML（ADR-967）、TGF
（ADR-968）、Graphviz .gv
（ADR-969）、Pajek .net
（ADR-970）与 SIF .sif
（ADR-971），唯 LEDA/
GraphWin 的 .gw 与 LEDA 原生
.lgr 全路不认——节点与边标签
只能在图工具里逐个复制。格式
实为纯文本（*.GRAPH 头、类
型行、-1 有向/-2 无向、节点/
边数据在 |{ }| 里，.gw 尾部
GraphWin 布局段带用户标
签）。改：有界解析抽节点/边
成单个纯文本 .txt 进同一缓存
与文本预览队列；顶层拖放/粘
贴/命令行/转发、文本对话
框、文件夹内成员都认；形不
符/没有节点文字不认，压缩包
内成员不递归。测试数据手写同
形结构（含布局用户标签/GBK
编码）。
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


_GRAPH = (
    "#header section\n"
    "LEDA.GRAPH\n"
    "string\n"
    "string\n"
    "-1\n"
    "#nodes section\n"
    "3\n"
    "|{植物}|\n"
    "|{阳光}|\n"
    "|{土壤}|\n"
    "#edges section\n"
    "2\n"
    "1 2 0 |{需要}|\n"
    "3 1 0 |{滋养}|\n"
)
_EXPECTED = ["植物", "阳光", "土壤", "植物 → 阳光：需要", "土壤 → 植物：滋养"]

_LAYOUT = (
    "GraphWin 1.32\n"
    "1.0 -10.0 -5.0 499.0 517.0\n"
    "0 12\n"
    "0 12\n"
    "%d\n"
    "%d\n"
    "4.0\n"
    "189.0 260.0 0 1 0.5 12.0 12.0 16 1 -1 4 甲节点\n"
    "341.0 276.0 0 1 0.5 12.0 12.0 16 1 -1 4 乙节点\n"
    "0.5 4 0 0 1 1 1 4 (0,0) (0,0) 2 (202.0,262.0) (328.0,274.0) 认识 关系\n"
)


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_leda_directed_nodes_and_edges(tmp_path):
    # 有向边拼箭头行、边标签缀
    # 后，注释行不进正文。
    path = _write_graph(tmp_path / "graph.gw")
    assert _lines(path) == _EXPECTED


def test_undirected_lgr_and_uppercase_suffix(tmp_path):
    document = _GRAPH.replace("-1\n", "-2\n")
    path = _write_graph(tmp_path / "GRAPH.LGR", document)
    assert _lines(path) == [
        "植物",
        "阳光",
        "土壤",
        "植物 — 阳光：需要",
        "土壤 — 植物：滋养",
    ]


def test_duplicate_node_labels_kept_and_empty_endpoint(tmp_path):
    # 同文节点是不同节点逐行出
    # 不去重；端点无标签时只出边
    # 标签。
    document = (
        "LEDA.GRAPH\nstring\nstring\n-2\n3\n"
        "|{甲}|\n|{甲}|\n|{}|\n2\n"
        "1 2 0 |{同名}|\n1 3 0 |{孤边}|\n"
    )
    path = _write_graph(tmp_path / "dup.gw", document)
    assert _lines(path) == ["甲", "甲", "甲 — 甲：同名", "孤边"]


def test_graphwin_layout_user_labels_fill_void_data(tmp_path):
    # void 数据的文字只在布局用
    # 户标签里，节点/边都补位。
    document = "LEDA.GRAPH\nvoid\nvoid\n-1\n2\n|{}|\n|{}|\n1\n1 2 0 |{}|\n" + _LAYOUT
    path = _write_graph(tmp_path / "layout.gw", document)
    assert _lines(path) == ["甲节点", "乙节点", "甲节点 → 乙节点：认识关系"]


def test_data_label_wins_and_bad_layout_drops_only_labels(tmp_path):
    # 数据与用户标签都在以数据为
    # 准；布局段形不符只丢布局标
    # 签，图段正文照出。
    document = (
        "LEDA.GRAPH\nstring\nstring\n-1\n2\n|{甲}|\n|{}|\n1\n1 2 0 |{边}|\n" + _LAYOUT
    )
    path = _write_graph(tmp_path / "wins.gw", document)
    assert _lines(path) == ["甲", "乙节点", "甲 → 乙节点：边"]

    broken = _GRAPH + "GraphWin 1.32\n只有一行\n"
    path = _write_graph(tmp_path / "broken-layout.gw", broken)
    assert _lines(path) == _EXPECTED


def test_missing_direction_line_variant(tmp_path):
    # GraphWin 旧例可省方向行，
    # 按无向承接。
    document = _GRAPH.replace("-1\n", "")
    path = _write_graph(tmp_path / "nodir.gw", document)
    assert _lines(path)[3] == "植物 — 阳光：需要"


def test_gbk_encoded_graph(tmp_path):
    # 中文图常见 GBK 编码，本地文
    # 本单点解码。
    path = tmp_path / "gbk.gw"
    path.write_bytes(_GRAPH.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_node_text_rejected(tmp_path):
    # 坏头/计数不符/端点越界/尾
    # 巴杂行形不符整份拒绝；void
    # 数据且无布局标签没有节点文
    # 字不认。
    cases = {
        "bad-head.gw": _GRAPH.replace("LEDA.GRAPH", "NOTAGRAPH"),
        "bad-count.gw": _GRAPH.replace("\n3\n", "\n4\n"),
        "bad-endpoint.gw": _GRAPH.replace("1 2 0", "1 9 0"),
        "bad-tail.gw": _GRAPH + "杂行\n",
        "void.gw": "LEDA.GRAPH\nvoid\nvoid\n-1\n2\n|{}|\n|{}|\n1\n1 2 0 |{边}|\n",
        "empty.gw": "",
    }
    for name, document in cases.items():
        path = _write_graph(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.gw")
    (folder / "3.gw").write_text("坏图", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_leda_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.gw")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.gw")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_leda_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "graph.gw")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "LEDA 图 .gw/.lgr" in usage_text("0.0.0")

    bad = tmp_path / "bad.lgr"
    bad.write_text("坏图", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "LEDA 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个LEDA 图" in decision.stderr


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


def test_text_dialog_leda_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "graph.gw")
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


def test_bridge_open_import_url_accepts_leda(tmp_path):
    path = _write_graph(tmp_path / "graph.lgr")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
