"""GUESS 图导入（ADR-974）。

盘点：图数据侧已认 GraphML
（ADR-947）、GEXF（ADR-966）、
XGMML（ADR-967）、TGF
（ADR-968）、Graphviz .gv
（ADR-969）、Pajek .net
（ADR-970）、SIF .sif
（ADR-971）、LEDA .gw/.lgr
（ADR-972）与 Tulip .tlp
（ADR-973），唯 GUESS 的 .gdf
全路不认——节点与边标签只能在
Gephi 里逐个复制。格式实为类
CSV 纯文本（nodedef>/
edgedef> 两段头声明列、逐行节
点/边，端点靠 name 互指，文字
在 label 与自定义字符串属性列
里）。改：有界解析抽节点/边成
单个纯文本 .txt 进同一缓存与文
本预览队列；顶层拖放/粘贴/命
令行/转发、文本对话框、文件
夹内成员都认；形不符/没有节
点文字不认，压缩包内成员不递
归。测试数据手写同形结构（含
绘图列/单引号/GBK 编码）。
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
    "nodedef>name VARCHAR,label VARCHAR,class VARCHAR,"
    "visible BOOLEAN,width DOUBLE,x DOUBLE,y DOUBLE,color VARCHAR\n"
    "s1,植物,生物,true,10.0,-52.1,-25.9,'114,116,177'\n"
    "s2,阳光,,true,10.0,-20.1,25.7,'219,116,251'\n"
    "s3,土壤,基质,true,10.0,8.5,-26.8,'192,208,223'\n"
    "edgedef>node1 VARCHAR,node2 VARCHAR,label VARCHAR,"
    "directed BOOLEAN,weight DOUBLE,color VARCHAR\n"
    "s1,s2,需要,true,1.5,'114,116,177'\n"
    "s3,s1,滋养,false,0.5,'192,208,223'\n"
)
_EXPECTED = [
    "植物",
    "class：生物",
    "阳光",
    "土壤",
    "class：基质",
    "植物 → 阳光：需要",
    "土壤 — 植物：滋养",
]


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_gdf_nodes_edges_and_string_columns(tmp_path):
    # 节点标签逐行、自定义字符串
    # 属性随节点/边，绘图列与数值
    # 布尔列不进正文，边按
    # directed 拼箭头/无向线。
    path = _write_graph(tmp_path / "graph.gdf")
    assert _lines(path) == _EXPECTED


def test_no_label_column_uses_name_and_uppercase_suffix(tmp_path):
    # 没有 label 列时 name 本身是
    # 节点文字（GUESS 以名字为节
    # 点）；大写后缀同口径，无
    # directed 列拼无向线。
    document = (
        "nodedef>name,state VARCHAR(32)\n"
        "Edward Norton,Massachusetts\n"
        "George Clooney,Kentucky\n"
        "edgedef>node 1,node 2\n"
        "Edward Norton,George Clooney\n"
    )
    path = _write_graph(tmp_path / "GRAPH.GDF", document)
    assert _lines(path) == [
        "Edward Norton",
        "state：Massachusetts",
        "George Clooney",
        "state：Kentucky",
        "Edward Norton — George Clooney",
    ]


def test_duplicate_node_labels_kept_and_empty_endpoint(tmp_path):
    # 同文节点是不同节点逐行出
    # 不去重；端点无标签时只出边
    # 标签。
    document = (
        "nodedef>name VARCHAR,label VARCHAR\n"
        "a,甲\n"
        "b,甲\n"
        "c,\n"
        "edgedef>node1 VARCHAR,node2 VARCHAR,label VARCHAR,directed BOOLEAN\n"
        "a,b,同名,true\n"
        "a,c,孤边,true\n"
    )
    path = _write_graph(tmp_path / "dup.gdf", document)
    assert _lines(path) == ["甲", "甲", "甲 → 甲：同名", "孤边"]


def test_default_values_fill_missing(tmp_path):
    # 列 DEFAULT 给缺值补位（无类
    # 型列与带类型列同口径）。
    document = (
        "nodedef>name VARCHAR,label VARCHAR DEFAULT 未命名,"
        "类别 VARCHAR DEFAULT 未分类\n"
        "a,甲,生物\n"
        "b,,\n"
        "edgedef>node1 VARCHAR,node2 VARCHAR,directed DEFAULT true\n"
        "a,b\n"
    )
    path = _write_graph(tmp_path / "default.gdf", document)
    assert _lines(path) == [
        "甲",
        "类别：生物",
        "未命名",
        "类别：未分类",
        "甲 → 未命名",
    ]


def test_quoted_commas_apostrophes_and_doubled_quotes(tmp_path):
    # 单引号包住带逗号的标签，标
    # 签里的撇号保留，双写引号还
    # 原一个。
    document = (
        "nodedef>name VARCHAR,label VARCHAR\n"
        "s1,'Well, this is'\n"
        "s2,'A correct 'GDF' file'\n"
        's3,"say ""hi"""\n'
        "edgedef>node1 VARCHAR,node2 VARCHAR\n"
        "s1,s2\n"
    )
    path = _write_graph(tmp_path / "quote.gdf", document)
    assert _lines(path) == [
        "Well, this is",
        "A correct 'GDF' file",
        'say "hi"',
        "Well, this is — A correct 'GDF' file",
    ]


def test_gbk_encoded_graph(tmp_path):
    # 中文图常见 GBK 编码，本地文
    # 本单点解码。
    path = tmp_path / "gbk.gdf"
    path.write_bytes(_GRAPH.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_node_text_rejected(tmp_path):
    # 缺 nodedef/列数越界/节点重
    # 名/端点越界/引号未闭合形不符
    # 整份拒绝；label 全空且无字符
    # 串属性没有节点文字不认。
    cases = {
        "no-nodedef.gdf": "s1,植物\n",
        "bad-columns.gdf": _GRAPH.replace("s2,阳光,,", "s2,阳光,,多,一,列,啊,呀,哈,"),
        "dup-node.gdf": _GRAPH.replace("s2,阳光", "s1,阳光"),
        "bad-endpoint.gdf": _GRAPH.replace("s3,s1,滋养", "s3,s9,滋养"),
        "unclosed.gdf": _GRAPH.replace("'114,116,177'", "'114,116,177"),
        "no-text.gdf": (
            "nodedef>name VARCHAR,label VARCHAR,width DOUBLE\n"
            "s1,,10.0\n"
            "s2,,10.0\n"
            "edgedef>node1 VARCHAR,node2 VARCHAR\n"
            "s1,s2\n"
        ),
        "empty.gdf": "",
    }
    for name, document in cases.items():
        path = _write_graph(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.gdf")
    (folder / "3.gdf").write_text("坏图", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_gdf_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.gdf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.gdf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_gdf_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "graph.gdf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GUESS 图 .gdf" in usage_text("0.0.0")

    bad = tmp_path / "bad.gdf"
    bad.write_text("坏图", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GUESS 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GUESS 图" in decision.stderr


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


def test_text_dialog_gdf_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "graph.gdf")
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


def test_bridge_open_import_url_accepts_gdf(tmp_path):
    path = _write_graph(tmp_path / "graph.gdf")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
