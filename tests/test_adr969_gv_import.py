"""Graphviz 图导入（ADR-969）。

盘点：图数据侧已认 GraphML
（ADR-947）、GEXF（ADR-966）、
XGMML（ADR-967）与 TGF
（ADR-968），唯 Graphviz 的
DOT 语言图全路不认——图题与
节点/边标签只能在图工具里逐
个复制。格式实为纯文本语句块
（graph/digraph { 语句 }，文
字在 label 属性、无 label 时
节点名本身即显示文字）。改：
有界解析抽图题/节点/边成单个
纯文本 .txt 进同一缓存与文本
预览队列；顶层拖放/粘贴/命令
行/转发、文本对话框、文件夹
内成员都认；形不符、没有节
点、没有文字不认，压缩包内成
员不递归，只认 .gv（.dot 已
是旧版 Word 模板）。测试数据
手写同形结构（含注释/子图/
HTML 标签/GBK 编码）。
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


_GRAPH = """// 植物关系图注释
digraph G {
  label="植物关系";
  plant [label="植物"];
  sun [label="阳光"];
  soil;
  plant -> sun [label="需要"];
  soil -> plant;
}
"""
_EXPECTED = [
    "植物关系",
    "植物",
    "阳光",
    "soil",
    "植物 → 阳光：需要",
    "soil → 植物",
]


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_gv_title_nodes_edges_and_comments(tmp_path):
    # 图题居首、节点逐行（无
    # label 的 soil 以节点名本身
    # 显示）、边按有向拼关系、边
    # 标签缀后；注释与图名不进正
    # 文。
    path = _write_graph(tmp_path / "graph.gv")
    assert _lines(path) == _EXPECTED


def test_uppercase_suffix(tmp_path):
    path = _write_graph(tmp_path / "GRAPH.GV")
    assert _lines(path) == _EXPECTED


def test_undirected_chain_edges(tmp_path):
    # 无向图横线、链式边逐段、边
    # 标签缀每段。
    document = 'graph { A -- B -- C [label="链"]; }'
    path = _write_graph(tmp_path / "chain.gv", document)
    assert _lines(path) == ["A", "B", "C", "A — B：链", "B — C：链"]


def test_default_attrs_apply_only_after(tmp_path):
    # node/edge 默认属性只影响其
    # 后新建对象（DOT 口径）。
    document = (
        'digraph { node [label="默认"]; A; B [label="乙"];'
        ' node [label="新默认"]; C; A -> B;'
        ' edge [label="边默认"]; B -> C; }'
    )
    path = _write_graph(tmp_path / "defaults.gv", document)
    assert _lines(path) == [
        "默认",
        "乙",
        "新默认",
        "默认 → 乙",
        "乙 → 新默认：边默认",
    ]


def test_subgraph_title_and_endpoint_expansion(tmp_path):
    # 子图题居首；子图作边端点展
    # 开为其节点集逐条拼关系。
    document = (
        'digraph { subgraph cluster_0 { label="一组"; A; B; }'
        ' {C D} -> A [label="汇"]; }'
    )
    path = _write_graph(tmp_path / "sub.gv", document)
    assert _lines(path) == ["一组", "A", "B", "C", "D", "C → A：汇", "D → A：汇"]


def test_html_label_quoted_name_and_port(tmp_path):
    # HTML 标签剥标签取文；引号
    # 节点名与端口不进正文，标签
    # 换行转义压空白。
    document = (
        "digraph { A [label=<<b>甲</b><br/>乙>];"
        ' "带 空格" [label="丙\\n丁"];'
        ' A -> "带 空格":port; }'
    )
    path = _write_graph(tmp_path / "html.gv", document)
    assert _lines(path) == ["甲乙", "丙丁", "甲乙 → 丙丁"]


def test_node_redefinition_last_label_wins(tmp_path):
    document = 'digraph { A [label="甲"]; A [label="甲改"]; B; A -> B; }'
    path = _write_graph(tmp_path / "redef.gv", document)
    assert _lines(path) == ["甲改", "B", "甲改 → B"]


def test_gbk_encoded_graph(tmp_path):
    # 中文图常见 GBK 编码，本地文
    # 本单点解码。
    path = tmp_path / "gbk.gv"
    path.write_bytes(_GRAPH.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_garbage_empty_and_title_only_rejected(tmp_path):
    bad = tmp_path / "bad.gv"
    bad.write_text("hello { A }", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    empty = tmp_path / "empty.gv"
    empty.write_text("digraph {}", encoding="utf-8")
    assert classify_import_urls([empty.as_uri()]) == []

    title = tmp_path / "title.gv"
    title.write_text('digraph { label="只有题"; }', encoding="utf-8")
    assert classify_import_urls([title.as_uri()]) == []


def test_blank_labels_without_text_rejected(tmp_path):
    # 节点标签全空、边无标签：没
    # 有文字不认。
    document = 'digraph { A [label=""]; B [label=""]; A -> B; }'
    path = _write_graph(tmp_path / "blank.gv", document)
    assert classify_import_urls([path.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.gv")
    (folder / "3.gv").write_text("digraph {}", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_gv_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.gv")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.gv")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_gv_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "graph.gv")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Graphviz 图 .gv" in usage_text("0.0.0")

    bad = tmp_path / "bad.gv"
    bad.write_text("digraph {}", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Graphviz 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Graphviz 图" in decision.stderr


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


def test_text_dialog_gv_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "graph.gv")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.xgmml *.tgf *.gv *.net *.sif *.gw *.lgr *.tlp *.gdf *.dl *.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["graph.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_gv(tmp_path):
    path = _write_graph(tmp_path / "graph.gv")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
