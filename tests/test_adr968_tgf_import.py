"""TGF 图导入（ADR-968）。

盘点：图数据侧已认 GraphML
（ADR-947）、GEXF（ADR-966）与
XGMML（ADR-967），唯 Trivial
Graph Format 的 .tgf 全路不认
——节点与边标签只能在图工具
里逐个复制。格式实为纯文本两
段式（单独一行的 # 分隔节点
表与边表，节点行「id 标签」、
边行「源id 目标id 标签」，靠
id 互指）。改：有界解析抽节点
/边成单个纯文本 .txt 进同一缓
存与文本预览队列；顶层拖放/
粘贴/命令行/转发、文本对话
框、文件夹内成员都认；没有节
点行、没有节点与边文字不认，
压缩包内成员不递归。测试数据
手写同形结构（含注释/引号标
签/GBK 编码）。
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


_GRAPH = """# 植物关系图注释
1 植物
2 阳光
3 土壤
#
1 2 需要
3 1
"""
_EXPECTED = [
    "植物",
    "阳光",
    "土壤",
    "植物 — 阳光：需要",
    "土壤 — 植物",
]


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_tgf_nodes_edges_and_comments(tmp_path):
    # 节点逐行、边按无向拼关系、
    # 边标签缀后；注释行与 id 本
    # 身不进正文。
    path = _write_graph(tmp_path / "graph.tgf")
    assert _lines(path) == _EXPECTED


def test_uppercase_suffix(tmp_path):
    path = _write_graph(tmp_path / "GRAPH.TGF")
    assert _lines(path) == _EXPECTED


def test_no_separator_and_quoted_labels(tmp_path):
    # 缺分隔行整份按节点表；标签
    # 可含空格、成对双引号剥掉
    # （汉字间折行空格同 DocBook
    # 口径去掉）。
    document = '1 "甲 乙"\n2 丙 丁\n'
    path = _write_graph(tmp_path / "nodes.tgf", document)
    assert _lines(path) == ["甲乙", "丙丁"]


def test_duplicate_id_first_label_wins_for_edges(tmp_path):
    # 同 id 重复定义逐行出，边互
    # 指取首个标签。
    document = "1 甲\n1 甲别名\n2 乙\n#\n1 2 相连\n"
    path = _write_graph(tmp_path / "dup.tgf", document)
    assert _lines(path) == ["甲", "甲别名", "乙", "甲 — 乙：相连"]


def test_edge_to_unlabeled_or_undefined_endpoint_keeps_label(tmp_path):
    # 端点无标签或未定义时关系行
    # 拼不出，只出边标签。
    document = "1 甲\n2\n#\n1 2 指向无名\n1 9 指向未定义\n"
    path = _write_graph(tmp_path / "edge.tgf", document)
    assert _lines(path) == ["甲", "指向无名", "指向未定义"]


def test_gbk_encoded_graph(tmp_path):
    # 中文图常见 GBK 编码，本地文
    # 本单点解码。
    path = tmp_path / "gbk.tgf"
    path.write_bytes(_GRAPH.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_garbage_no_nodes_rejected(tmp_path):
    bad = tmp_path / "bad.tgf"
    bad.write_text("#\n1 2 只有边\n", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    empty = tmp_path / "empty.tgf"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_ids_without_text_rejected(tmp_path):
    # 只有 id、没有节点与边文字
    # 不认。
    path = _write_graph(tmp_path / "ids.tgf", "1\n2\n#\n1 2\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.tgf")
    (folder / "3.tgf").write_text("1\n2\n#\n1 2\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_tgf_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.tgf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.tgf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_tgf_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "graph.tgf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TGF 图 .tgf" in usage_text("0.0.0")

    bad = tmp_path / "bad.tgf"
    bad.write_text("1\n2\n#\n1 2\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TGF 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TGF 图" in decision.stderr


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


def test_text_dialog_tgf_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "graph.tgf")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.gexf *.xgmml *.tgf *.gv *.net *.sif *.gw *.lgr *.tlp *.gdf *.dl *.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["graph.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_tgf(tmp_path):
    path = _write_graph(tmp_path / "graph.tgf")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
