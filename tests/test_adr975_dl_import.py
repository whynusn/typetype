"""UCINET DL 图导入（ADR-975）。

盘点：图数据侧已认 GraphML
（ADR-947）、GEXF（ADR-966）、
XGMML（ADR-967）、TGF
（ADR-968）、Graphviz .gv
（ADR-969）、Pajek .net
（ADR-970）、SIF .sif
（ADR-971）、LEDA .gw/.lgr
（ADR-972）、Tulip .tlp
（ADR-973）与 GUESS .gdf
（ADR-974），唯 UCINET 的 .dl
全路不认——标签只能在 UCINET
里逐个复制。格式实为 Data
Language 纯文本（dl 头声明维
度/布局/标签，data: 后是矩阵
值或边/节点表，文字全在标签
里）。改：有界解析抽标签/关系
成单个纯文本 .txt 进同一缓存
与文本预览队列；顶层拖放/粘
贴/命令行/转发、文本对话框、
文件夹内成员都认；形不符/没
有标签文字不认，压缩包内成员
不递归。测试数据手写同形结构
（含埋入标签/二模/GBK 编码）。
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
    "dl n=4 format=edgelist1\n"
    "labels: 植物,阳光,土壤,雨水\n"
    "data:\n"
    "1 2 1\n"
    "3 1\n"
    "4 1 0\n"
    "2 4 0.5\n"
)
_EXPECTED = [
    "植物",
    "阳光",
    "土壤",
    "雨水",
    "植物 → 阳光",
    "土壤 → 植物",
    "阳光 → 雨水",
]


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_dl_edgelist_labels_and_zero_value_skipped(tmp_path):
    # 标签逐行、编号边拼箭头，值
    # 为 0 的关系不存在不拼行。
    path = _write_graph(tmp_path / "graph.dl")
    assert _lines(path) == _EXPECTED


def test_fullmatrix_labels_embedded_and_uppercase_suffix(tmp_path):
    # labels embedded：首行列标
    # 签、逐行行标签（大小写可不
    # 同），非零格拼有向关系；大
    # 写后缀同口径。
    document = (
        "dl n=3\n"
        "format = fullmatrix\n"
        "labels embedded\n"
        "data: Larry David Lin\n"
        "larry 0 1 0\n"
        "David 0 0 2\n"
        "LIN 1 0 0\n"
    )
    path = _write_graph(tmp_path / "GRAPH.DL", document)
    assert _lines(path) == [
        "Larry",
        "David",
        "Lin",
        "Larry → David",
        "David → Lin",
        "Lin → Larry",
    ]


def test_nodelist_embedded_target_only_node_kept(tmp_path):
    # nodelist1 埋入标签：只作目
    # 标出现的节点也进节点行，孤
    # 立节点只有名字一行。
    document = (
        "dl n=6 format=nodelist1\n"
        "labels embedded:\n"
        "data: Mark Gene Silvia Sarah\n"
        "Gene Tim, Silvia Tim Sarah\n"
        "Sarah Tim\n"
        "Tim Sarah\n"
        "孤岛\n"
    )
    path = _write_graph(tmp_path / "graph.dl", document)
    assert _lines(path) == [
        "Mark",
        "Gene",
        "Silvia",
        "Sarah",
        "Tim",
        "孤岛",
        "Mark → Gene",
        "Mark → Silvia",
        "Mark → Sarah",
        "Gene → Tim",
        "Silvia → Tim",
        "Silvia → Sarah",
        "Sarah → Tim",
        "Tim → Sarah",
    ]


def test_nodelist2_rectangular_row_column_embedded(tmp_path):
    # 二模 nodelist2：行列标签分
    # 开埋入，节点行先行后列，关
    # 系行→列。
    document = (
        "dl nr=3 nc=3 format=nodelist2\n"
        "row labels embedded\n"
        "column labels embedded\n"
        "data: Mark 讲座 音乐会\n"
        "Gene 讲座\n"
        "Silvia 音乐会 读书会\n"
    )
    path = _write_graph(tmp_path / "graph.dl", document)
    assert _lines(path) == [
        "Mark",
        "Gene",
        "Silvia",
        "讲座",
        "音乐会",
        "读书会",
        "Mark → 讲座",
        "Mark → 音乐会",
        "Gene → 讲座",
        "Silvia → 音乐会",
        "Silvia → 读书会",
    ]


def test_multiple_matrices_with_matrix_labels(tmp_path):
    # nm=2 多矩阵以 | 分隔，matrix
    # labels 作标题行随各自关系。
    document = (
        "dl nm=2 n=3 format=edgelist1\n"
        "labels: 甲,乙,丙\n"
        "matrix labels: 朋友,同事\n"
        "data: 1 2, 2 3\n"
        "|\n"
        "3 1\n"
    )
    path = _write_graph(tmp_path / "graph.dl", document)
    assert _lines(path) == [
        "甲",
        "乙",
        "丙",
        "朋友",
        "甲 → 乙",
        "乙 → 丙",
        "同事",
        "丙 → 甲",
    ]


def test_diagonal_absent_and_upperhalf(tmp_path):
    # diagonal=absent 全矩阵逐行
    # 省对角；upperhalf 对称矩阵
    # 拼无向线。
    document = "dl n=3 diagonal=absent\nlabels: 甲 乙 丙\ndata: 1 0\n0 1\n1 0\n"
    path = _write_graph(tmp_path / "graph.dl", document)
    assert _lines(path) == ["甲", "乙", "丙", "甲 → 乙", "乙 → 丙", "丙 → 甲"]

    document = (
        "dl n=3 format=upperhalf diagonal=absent\nlabels: 甲,乙,丙\ndata: 1 0 1\n"
    )
    path = _write_graph(tmp_path / "half.dl", document)
    assert _lines(path) == ["甲", "乙", "丙", "甲 — 乙", "乙 — 丙"]


def test_gbk_encoded_graph(tmp_path):
    # 中文图常见 GBK，走本地文本
    # 单点解码。
    path = tmp_path / "graph.dl"
    path.write_bytes(_GRAPH.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_label_text_rejected(tmp_path):
    # 缺 dl/data:、未知布局、标签
    # 数对不上、编号越界、埋入标
    # 签不在表、数值个数对不上、
    # 纯数字无标签、外部 datafile
    # 形不符整份拒绝。
    cases = {
        "no-dl.dl": "n=2 labels: 甲,乙 data: 0 1 1 0\n",
        "no-data.dl": "dl n=2 labels: 甲,乙\n",
        "bad-format.dl": "dl n=2 format=edgearray labels: 甲,乙 data: 1 2\n",
        "label-count.dl": "dl n=3 labels: 甲,乙 data: 1 2\n",
        "bad-index.dl": _GRAPH.replace("2 4 0.5", "2 9 0.5"),
        "unknown-embedded.dl": (
            "dl n=2 format=edgelist1 labels: 甲,乙 labels embedded data: 甲 丙\n"
        ),
        "matrix-count.dl": "dl n=2 labels: 甲,乙 data: 0 1 1\n",
        "no-labels.dl": "dl n=2 format=edgelist1 data: 1 2\n",
        "dup-labels.dl": "dl n=2 labels: 甲,甲 data: 0 1 1 0\n",
        "datafile.dl": "dl n=2 labels: 甲,乙 datafile other.txt\n",
        "empty.dl": "",
    }
    for name, document in cases.items():
        path = _write_graph(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.dl")
    (folder / "3.dl").write_text("坏图", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_dl_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.dl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.dl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_dl_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "graph.dl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "UCINET DL 图 .dl" in usage_text("0.0.0")

    bad = tmp_path / "bad.dl"
    bad.write_text("坏图", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "UCINET DL 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个UCINET DL 图" in decision.stderr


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


def test_text_dialog_dl_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "graph.dl")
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


def test_bridge_open_import_url_accepts_dl(tmp_path):
    path = _write_graph(tmp_path / "graph.dl")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
