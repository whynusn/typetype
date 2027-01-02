"""D2 图导入（ADR-978）。

盘点：图表侧已认 drawio/
Excalidraw/SVG、GraphML 与
GEXF/XGMML/TGF/Graphviz/
Pajek/SIF/LEDA/Tulip/GUESS/
UCINET DL 图数据（ADR-966
至 ADR-975）、PlantUML 图
（ADR-976）、Mermaid 图
（ADR-977），唯 D2 的 .d2
全路不认——形状与连线只能
在编辑器里逐行复制。格式实
为纯文本图示源码（形状声明、
容器块、连线、块字符串，文
字全在源码里）。改：有界解
析抽形状/连线成单个纯文本
.txt 进同一缓存与文本预览
队列；顶层拖放/粘贴/命令
行/转发、文本对话框、文件
夹内成员都认；形不符/没有
可抽文字不认，压缩包内成
员不递归。测试数据手写同形
结构（含容器/sql_table/块
字符串/GBK 编码）。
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
    "direction: right\n"
    "server: 服务器 {\n"
    "  api: 接口服务\n"
    "  db: 数据库 {\n"
    "    shape: sql_table\n"
    "    id: int {constraint: primary_key}\n"
    "    name: varchar\n"
    "  }\n"
    "}\n"
    "client: 客户端\n"
    "client -> server.api: 发起请求\n"
    "server.api -> server.db: 查询\n"
    "client -- server: 保持连接\n"
    "# 注释不进正文\n"
    "classes: {\n"
    '  warn: {style.fill: "#f00"}\n'
    "}\n"
)
_EXPECTED = [
    "服务器",
    "接口服务",
    "数据库",
    "id：int",
    "name：varchar",
    "客户端",
    "客户端 → 接口服务：发起请求",
    "接口服务 → 数据库：查询",
    "客户端 — 服务器：保持连接",
]


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_container_sql_table_and_edges(tmp_path):
    # 容器/嵌套形状/sql_table
    # 字段与连线逐行出，方向、
    # 注释与样式类不进正文。
    path = _write_graph(tmp_path / "graph.d2")
    assert _lines(path) == _EXPECTED


def test_forward_declaration_chain_and_bidirectional(tmp_path):
    # 声明写在引用之后也能回
    # 指，链式连线与双向箭头
    # 拼行；大写后缀同口径。
    document = "a -> b -> c: 链\nb: 乙\na: 甲\nc <-> a\na <- c\n"
    path = _write_graph(tmp_path / "GRAPH.D2", document)
    assert _lines(path) == [
        "甲 → 乙 → c：链",
        "乙",
        "甲",
        "c ↔ 甲",
        "甲 ← c",
    ]


def test_label_tooltip_and_class_fields(tmp_path):
    # 块内 label 顶替容器名、
    # tooltip 出正文，class 字
    # 段/方法拼名与类型。
    document = (
        "x: {\n"
        "  label: 盒子\n"
        "  tooltip: 提示文字\n"
        "  shape: circle\n"
        "  style: {fill: red}\n"
        "}\n"
        "订单: {\n"
        "  shape: class\n"
        "  +编号: string\n"
        "  +提交(): void\n"
        "}\n"
    )
    path = _write_graph(tmp_path / "class.d2", document)
    assert _lines(path) == [
        "盒子",
        "提示文字",
        "订单",
        "编号：string",
        "提交()：void",
    ]


def test_block_string_and_nested_path(tmp_path):
    # |md 块字符串逐行出且标
    # 记剥净，点分嵌套路径与
    # 引号键认。
    document = (
        "note: |md\n"
        "  # 说明\n"
        "  这是 **重点** 内容\n"
        "|\n"
        "a.b.c: 深层\n"
        '"带 空格": 标签\n'
        "a.b.c -> note\n"
    )
    path = _write_graph(tmp_path / "note.d2", document)
    assert _lines(path) == [
        "说明",
        "这是 重点 内容",
        "深层",
        "标签",
        "深层 → 说明",
    ]


def test_connection_block_and_arrowhead_label(tmp_path):
    # 连线样式块不进正文，箭
    # 头 label 出正文；同行分
    # 号多语句认。
    document = (
        "a: 甲; b: 乙\n"
        "a -> b: {\n"
        "  style.stroke: red\n"
        "  source-arrowhead: {label: 起点}\n"
        "}\n"
    )
    path = _write_graph(tmp_path / "edge.d2", document)
    assert _lines(path) == ["甲", "乙", "甲 → 乙", "起点"]


def test_vars_style_and_import_skipped(tmp_path):
    # vars/样式/通配/外部
    # import 不进正文也不读外
    # 部文件。
    document = (
        "vars: {theme: dark}\n"
        "a: 甲 {\n"
        "  style.fill: red\n"
        "  icon: https://example.com/i.png\n"
        "}\n"
        "*.style.opacity: 0.5\n"
        "...@other.d2\n"
    )
    path = _write_graph(tmp_path / "style.d2", document)
    assert _lines(path) == ["甲"]


def test_gbk_encoded_graph(tmp_path):
    # 中文图常见 GBK，走本地文
    # 本单点解码。
    path = tmp_path / "graph.d2"
    path.write_bytes(_GRAPH.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 花括号块/块字符串/引号未
    # 闭合、连线缺端点、空值、
    # 只有样式没有文字形不符
    # 整份拒绝。
    cases = {
        "unclosed-block.d2": "a: {\n b: 乙\n",
        "unclosed-string.d2": "a: |md\n 未闭合\n",
        "unclosed-quote.d2": '"未闭合: 甲\n',
        "dangling-edge.d2": "a ->\n",
        "empty-value.d2": "a:\n",
        "extra-brace.d2": "a: 甲\n}\n",
        "style-only.d2": "direction: down\nvars: {x: 1}\n",
        "empty.d2": "",
    }
    for name, document in cases.items():
        path = _write_graph(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.d2")
    (folder / "3.d2").write_text("a: {\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_d2_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.d2")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.d2")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_d2_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "graph.d2")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "D2 图 .d2" in usage_text("0.0.0")

    bad = tmp_path / "bad.d2"
    bad.write_text("a: {\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "D2 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个D2 图" in decision.stderr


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


def test_text_dialog_d2_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "graph.d2")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["graph.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_d2(tmp_path):
    path = _write_graph(tmp_path / "graph.d2")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
