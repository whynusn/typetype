"""Tulip 图导入（ADR-973）。

盘点：图数据侧已认 GraphML
（ADR-947）、GEXF（ADR-966）、
XGMML（ADR-967）、TGF
（ADR-968）、Graphviz .gv
（ADR-969）、Pajek .net
（ADR-970）、SIF .sif
（ADR-971）与 LEDA .gw/.lgr
（ADR-972），唯 Tulip 的 .tlp
全路不认——节点与边标签只能在
Tulip 里逐个复制。格式实为 S
表达式纯文本（(tlp "2.0" …)
包裹或裸形，nodes/edge 靠 id
互指，文字在 string 型
property 的 viewLabel 与自定
义字符串属性里）。改：有界解
析抽说明/子图名/节点/边成单
个纯文本 .txt 进同一缓存与文
本预览队列；顶层拖放/粘贴/命
令行/转发、文本对话框、文件
夹内成员都认；形不符/没有节
点文字不认，压缩包内成员不递
归。测试数据手写同形结构（含
子图/绘图属性/GBK 编码）。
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
    '(tlp "2.0"\n'
    '(author "某人")\n'
    '(comments "植物生长图")\n'
    "(nb_nodes 3)\n"
    "(nb_edges 2)\n"
    "(nodes 0 1 2)\n"
    "(edge 0 0 1)\n"
    "(edge 1 2 0)\n"
    '(property 0 string "viewLabel"\n'
    '  (default "" "")\n'
    '  (node 0 "植物")\n'
    '  (node 1 "阳光")\n'
    '  (node 2 "土壤")\n'
    '  (edge 0 "需要")\n'
    '  (edge 1 "滋养"))\n'
    '(property 0 string "类别"\n'
    '  (default "" "")\n'
    '  (node 0 "生物")\n'
    '  (edge 0 "依赖"))\n'
    '(property 0 string "viewFont"\n'
    '  (default "font.ttf" "font.ttf")\n'
    '  (node 0 "other.ttf"))\n'
    '(property 0 layout "viewLayout"\n'
    '  (default "(0,0,0)" "()")\n'
    '  (node 0 "(1,2,0)"))\n'
    '(cluster 1 "光合组" (nodes 0 1) (edges 0))\n'
    ")\n"
)
_EXPECTED = [
    "植物生长图",
    "光合组",
    "植物",
    "类别：生物",
    "阳光",
    "土壤",
    "植物 → 阳光：需要",
    "类别：依赖",
    "土壤 → 植物：滋养",
]


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_tulip_nodes_edges_and_string_properties(tmp_path):
    # 说明/子图名居首、节点标签
    # 逐行、自定义字符串属性随节
    # 点/边，绘图属性与布局不进
    # 正文，边拼有向箭头行。
    path = _write_graph(tmp_path / "graph.tlp")
    assert _lines(path) == _EXPECTED


def test_bare_form_and_uppercase_suffix(tmp_path):
    # 旧例裸形（无 tlp 包裹）与
    # 大写后缀同口径。
    document = (
        "(nodes 0 1)\n"
        "(edge 0 0 1)\n"
        '(property 0 string "viewLabel" (default "" "")'
        ' (node 0 "甲") (node 1 "乙") (edge 0 "连"))\n'
    )
    path = _write_graph(tmp_path / "GRAPH.TLP", document)
    assert _lines(path) == ["甲", "乙", "甲 → 乙：连"]


def test_duplicate_node_labels_kept_and_empty_endpoint(tmp_path):
    # 同文节点是不同节点逐行出
    # 不去重；端点无标签时只出边
    # 标签。
    document = (
        '(tlp "2.0" (nodes 0 1 2) (edge 0 0 1) (edge 1 0 2)'
        ' (property 0 string "viewLabel" (default "" "")'
        ' (node 0 "甲") (node 1 "甲")'
        ' (edge 0 "同名") (edge 1 "孤边")))'
    )
    path = _write_graph(tmp_path / "dup.tlp", document)
    assert _lines(path) == ["甲", "甲", "甲 → 甲：同名", "孤边"]


def test_default_values_fill_missing(tmp_path):
    # 未逐个赋值的节点/边取
    # property 的 default 缺省。
    document = (
        '(tlp "2.0" (nodes 0 1) (edge 0 0 1)'
        ' (property 0 string "viewLabel" (default "未命名" "关系")'
        ' (node 0 "甲")))'
    )
    path = _write_graph(tmp_path / "default.tlp", document)
    assert _lines(path) == ["甲", "未命名", "甲 → 未命名：关系"]


def test_string_escapes_and_semicolon_comment(tmp_path):
    # 字符串反斜杠转义还原，分号
    # 注释不进正文。
    document = (
        "; 头注释\n"
        '(tlp "2.0" (nodes 0) ; 行尾注释\n'
        ' (property 0 string "viewLabel" (default "" "")'
        ' (node 0 "甲\\"乙\\\\丙")))'
    )
    path = _write_graph(tmp_path / "escape.tlp", document)
    assert _lines(path) == ['甲"乙\\丙']


def test_gbk_encoded_graph(tmp_path):
    # 中文图常见 GBK 编码，本地文
    # 本单点解码。
    path = tmp_path / "gbk.tlp"
    path.write_bytes(_GRAPH.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_node_text_rejected(tmp_path):
    # 括号不配平/计数不符/端点
    # 与属性 id 越界/重复 id 形不
    # 符整份拒绝；只有说明与数值
    # 属性没有节点文字不认。
    cases = {
        "unbalanced.tlp": _GRAPH[:-2],
        "bad-count.tlp": _GRAPH.replace("(nb_nodes 3)", "(nb_nodes 4)"),
        "bad-endpoint.tlp": _GRAPH.replace("(edge 0 0 1)", "(edge 0 0 9)"),
        "bad-property-id.tlp": _GRAPH.replace('(node 2 "土壤")', '(node 9 "土壤")'),
        "dup-node.tlp": _GRAPH.replace("(nodes 0 1 2)", "(nodes 0 1 1)"),
        "no-text.tlp": (
            '(tlp "2.0" (comments "只有说明") (nodes 0 1) (edge 0 0 1)'
            ' (property 0 double "viewMetric" (default "0" "0")'
            ' (node 0 "1.5")))'
        ),
        "empty.tlp": "",
    }
    for name, document in cases.items():
        path = _write_graph(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.tlp")
    (folder / "3.tlp").write_text("坏图", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_tulip_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.tlp")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.tlp")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_tulip_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "graph.tlp")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Tulip 图 .tlp" in usage_text("0.0.0")

    bad = tmp_path / "bad.tlp"
    bad.write_text("坏图", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Tulip 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Tulip 图" in decision.stderr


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


def test_text_dialog_tulip_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "graph.tlp")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.tgf *.gv *.net *.sif *.gw *.lgr *.tlp *.gdf *.dl *.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["graph.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_tulip(tmp_path):
    path = _write_graph(tmp_path / "graph.tlp")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
