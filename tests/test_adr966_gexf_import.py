"""GEXF 图导入（ADR-966）。

盘点：图数据侧已认 GraphML
（ADR-947），唯 Gephi 的 GEXF
.gexf 全路不认——节点与边标签
只能在 Gephi 里逐个复制。格式
实为 XML（根 gexf 带命名空间、
graph 内 nodes/edges 靠 id 互
指、文字在 @label 与 attributes
声明的 attvalues）。改：有界解
析抽说明与节点/边成单个纯文
本 .txt 进同一缓存与文本预览
队列；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员
都认；根形不符、没有节点与边
文字不认，压缩包内成员不递
归。测试数据手写同形结构（含
命名空间/viz/属性声明）。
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


_GRAPH = """<?xml version="1.0" encoding="UTF-8"?>
<gexf xmlns="http://gexf.net/1.3"
      xmlns:viz="http://gexf.net/1.3/viz" version="1.3">
  <meta lastmodifieddate="2026-12-24">
    <creator>作者秘密</creator>
    <description>植物关系图</description>
    <keywords>秘密关键词</keywords>
  </meta>
  <graph mode="static" defaultedgetype="directed">
    <attributes class="node">
      <attribute id="0" title="分类" type="string"/>
      <attribute id="1" title="权重" type="double"/>
      <attribute id="2" title="别名" type="liststring"/>
    </attributes>
    <attributes class="edge">
      <attribute id="0" title="说明" type="string"/>
    </attributes>
    <nodes>
      <node id="1" label="植物">
        <attvalues>
          <attvalue for="0" value="生物"/>
          <attvalue for="1" value="3.14"/>
          <attvalue for="2" value="绿植|盆栽"/>
          <attvalue for="9" value="未声明秘密"/>
        </attvalues>
        <viz:color r="0" g="255" b="0"/>
        <viz:position x="1" y="2" z="0"/>
      </node>
      <node id="2" label="阳光"/>
      <node id="3" label="土壤"/>
    </nodes>
    <edges>
      <edge id="e1" source="1" target="2" label="需要" weight="9">
        <attvalues>
          <attvalue for="0" value="光合作用"/>
        </attvalues>
      </edge>
      <edge id="e2" source="3" target="1" type="undirected"/>
    </edges>
  </graph>
</gexf>
"""
_EXPECTED = [
    "植物关系图",
    "植物",
    "分类：生物",
    "别名：绿植、盆栽",
    "阳光",
    "土壤",
    "植物 → 阳光：需要",
    "说明：光合作用",
    "土壤 — 植物",
]


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_gexf_description_nodes_edges_and_attvalues(tmp_path):
    # 说明居首、节点逐行、文本型
    # attvalues 随行、边按方向拼关
    # 系；作者/关键词/数值/未声
    # 明/viz/权重不进正文。
    path = _write_graph(tmp_path / "graph.gexf")
    assert _lines(path) == _EXPECTED


def test_uppercase_suffix(tmp_path):
    path = _write_graph(tmp_path / "GRAPH.GEXF")
    assert _lines(path) == _EXPECTED


def test_mutual_and_default_undirected(tmp_path):
    # 无 defaultedgetype 时无向横
    # 线，mutual 双箭头，边标签缀
    # 后。
    document = (
        "<gexf><graph><nodes>"
        '<node id="1" label="甲"/><node id="2" label="乙"/>'
        "</nodes><edges>"
        '<edge source="1" target="2"/>'
        '<edge source="2" target="1" type="mutual" label="互通"/>'
        "</edges></graph></gexf>"
    )
    path = _write_graph(tmp_path / "mutual.gexf", document)
    assert _lines(path) == ["甲", "乙", "甲 — 乙", "乙 ↔ 甲：互通"]


def test_label_fallback_and_nested_nodes(tmp_path):
    # @label 缺失退题为 name 的文
    # 本型 attvalue 且不重复出
    # 行；嵌套 nodes 同走。
    document = (
        "<gexf><graph>"
        '<attributes class="node">'
        '<attribute id="0" title="name" type="string"/>'
        "</attributes>"
        "<nodes>"
        '<node id="1"><attvalues>'
        '<attvalue for="0" value="父节点"/>'
        "</attvalues><nodes>"
        '<node id="2" label="子节点"/>'
        "</nodes></node>"
        "</nodes></graph></gexf>"
    )
    path = _write_graph(tmp_path / "nested.gexf", document)
    assert _lines(path) == ["父节点", "子节点"]


def test_edge_to_unlabeled_endpoint_keeps_label(tmp_path):
    # 端点无标签时关系行拼不出，
    # 只出边标签。
    document = (
        "<gexf><graph><nodes>"
        '<node id="1" label="甲"/><node id="2"/>'
        "</nodes><edges>"
        '<edge source="1" target="2" label="指向无名"/>'
        "</edges></graph></gexf>"
    )
    path = _write_graph(tmp_path / "edge.gexf", document)
    assert _lines(path) == ["甲", "指向无名"]


def test_garbage_wrong_shape_rejected(tmp_path):
    bad = tmp_path / "bad.gexf"
    bad.write_text("不是图", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    wrong = _write_graph(
        tmp_path / "wrong.gexf",
        '<graphml><node id="1" label="甲"/></graphml>',
    )
    assert classify_import_urls([wrong.as_uri()]) == []

    no_graph = _write_graph(
        tmp_path / "nograph.gexf",
        "<gexf><meta><description>只有说明</description></meta></gexf>",
    )
    assert classify_import_urls([no_graph.as_uri()]) == []

    empty = tmp_path / "empty.gexf"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_no_node_or_edge_text_rejected(tmp_path):
    # 只有说明与数值属性、没有节
    # 点与边文字不认。
    document = (
        "<gexf><meta><description>说明</description></meta><graph>"
        '<attributes class="node">'
        '<attribute id="0" title="权重" type="double"/>'
        "</attributes>"
        '<nodes><node id="1"><attvalues>'
        '<attvalue for="0" value="1.5"/>'
        "</attvalues></node></nodes>"
        "</graph></gexf>"
    )
    path = _write_graph(tmp_path / "empty.gexf", document)
    assert classify_import_urls([path.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.gexf")
    (folder / "3.gexf").write_text("不是图", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_gexf_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.gexf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.gexf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_gexf_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "graph.gexf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GEXF 图 .gexf" in usage_text("0.0.0")

    bad = tmp_path / "bad.gexf"
    bad.write_text("不是图", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GEXF 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GEXF 图" in decision.stderr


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


def test_text_dialog_gexf_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "graph.gexf")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.smmx *.cxl *.gexf *.xgmml *.tgf *.gv *.net *.sif *.gw *.lgr *.tlp *.gdf *.dl *.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["graph.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_gexf(tmp_path):
    path = _write_graph(tmp_path / "graph.gexf")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
