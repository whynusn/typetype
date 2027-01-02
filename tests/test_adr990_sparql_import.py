"""SPARQL 导入（ADR-990）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）与 TriG（ADR-989），唯 W3C
SPARQL 查询/更新 .rq/.sparql 全路不认——查询文件
只能在文本编辑器里逐行看。格式是 PREFIX 声明 +
SELECT/ASK/CONSTRUCT/DESCRIBE 查询或 INSERT/
DELETE 更新，WHERE 块里是三元组模式。改：有界
解析抽变量与三元组模式成单个纯文本 .txt 进同一
缓存与文本预览队列；顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都认；句法损坏/没有三元
组模式/没有可抽文字不认，压缩包内成员不递归。
测试数据手写同形结构（含可选/并集/图/筛选/绑定/
取值/分组排序/属性路径/GBK 编码）。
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


_PREFIXES = (
    "PREFIX ex: <http://example/order#>\n"
    "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
)
_QUERY = (
    _PREFIXES + "SELECT DISTINCT ?订单 ?客户名 (SUM(?金额) AS ?总额) WHERE {\n"
    "  ?订单 a ex:销售订单 ;\n"
    "        ex:客户 ?客户 ;\n"
    "        ex:金额 ?金额 .\n"
    "  ?客户 rdfs:label ?客户名 .\n"
    "  OPTIONAL { ?订单 ex:备注 ?备注 }\n"
    '  FILTER(?金额 > 100 && lang(?客户名) = "zh")\n'
    "  BIND(?金额 * 2 AS ?双倍)\n"
    "} GROUP BY ?订单 ?客户名 HAVING(SUM(?金额) > 200)\n"
    "ORDER BY DESC(?总额) LIMIT 20 OFFSET 5\n"
)
_EXPECTED = [
    "查询 订单 客户名 总额",
    "订单 是 销售订单",
    "订单 客户 客户",
    "订单 金额 金额",
    "客户 label 客户名",
    "可选",
    "订单 备注 备注",
    "筛选 金额 > 100 && lang(客户名) = zh",
    "绑定 双倍 = 金额 * 2",
    "分组 订单 客户名",
    "分组筛选 SUM(金额) > 200",
    "排序 总额 降序",
    "上限 20",
    "偏移 5",
]


def _write_query(path, document=_QUERY):
    path.write_text(document, encoding="utf-8")
    return path


def test_select_variables_and_patterns(tmp_path):
    # 查询变量（含表达式别名）
    # 作首行，三元组模式逐行、
    # a 出「是」、可选作段头，
    # 筛选/绑定/分组/排序/上
    # 限/偏移逐行。
    path = _write_query(tmp_path / "orders.rq")
    assert _lines(path) == _EXPECTED


def test_union_graph_values_and_minus(tmp_path):
    document = (
        _PREFIXES + "SELECT * WHERE {\n"
        "  { ?s ex:甲 ?o } UNION { ?s ex:乙 ?o }\n"
        "  GRAPH ex:账本 { ?s ex:丙 ?o }\n"
        "  MINUS { ?s ex:丁 ?o }\n"
        "  VALUES ?o { ex:戊 ex:己 }\n"
        "}\n"
    )
    path = _write_query(tmp_path / "union.sparql", document)
    assert _lines(path) == [
        "查询 全部",
        "s 甲 o",
        "或",
        "s 乙 o",
        "图 账本",
        "s 丙 o",
        "排除",
        "s 丁 o",
        "取值 o：戊、己",
    ]


def test_ask_construct_describe_and_update(tmp_path):
    cases = {
        "ask.rq": (
            _PREFIXES + "ASK { ex:甲 ex:乙 ex:丙 }",
            ["是否存在", "甲 乙 丙"],
        ),
        "construct.rq": (
            _PREFIXES + "CONSTRUCT { ?s ex:新 ?o } WHERE { ?s ex:旧 ?o }",
            ["构造", "s 新 o", "条件", "s 旧 o"],
        ),
        "describe.rq": (
            _PREFIXES + "DESCRIBE ex:订单 ?客户 WHERE { ?客户 ex:下单 ex:订单 }",
            ["描述 订单 客户", "条件", "客户 下单 订单"],
        ),
        "insert.rq": (
            _PREFIXES + 'INSERT DATA { ex:甲 ex:乙 "丙"@zh }',
            ["插入", "甲 乙 丙"],
        ),
        "delete.rq": (
            _PREFIXES + "DELETE { ?s ex:旧 ?o } WHERE { ?s ex:旧 ?o }",
            ["删除", "s 旧 o", "条件", "s 旧 o"],
        ),
    }
    for name, (document, expected) in cases.items():
        path = _write_query(tmp_path / name, document)
        assert _lines(path) == expected, name


def test_property_paths_blank_and_collection(tmp_path):
    document = (
        _PREFIXES + "SELECT ?x WHERE {\n"
        "  ?x ex:父+/ex:名 ?y .\n"
        "  ?x ^ex:子 ?z .\n"
        '  ?x ex:标签 [ rdfs:label "张三" ] .\n'
        "  ?x ex:成员 ( ex:甲 ex:乙 ) .\n"
        "}\n"
    )
    path = _write_query(tmp_path / "path.rq", document)
    assert _lines(path) == [
        "查询 x",
        "x 父+ / 名 y",
        "x 逆子 z",
        "x 标签 label 张三",
        "x 成员 甲、乙",
    ]


def test_subquery_and_exists_filter(tmp_path):
    document = (
        _PREFIXES + "SELECT ?订单 WHERE {\n"
        "  { SELECT ?订单 WHERE { ?订单 ex:金额 ?金额 } LIMIT 3 }\n"
        "  FILTER NOT EXISTS { ?订单 ex:已取消 true }\n"
        "}\n"
    )
    path = _write_query(tmp_path / "sub.rq", document)
    assert _lines(path) == [
        "查询 订单",
        "查询 订单",
        "订单 金额 金额",
        "上限 3",
        "不存在",
        "订单 已取消 true",
    ]


def test_gbk_encoded_query(tmp_path):
    # 中文工具常见 GBK 编码，
    # 走 decode_local_text 单点。
    path = tmp_path / "orders.rq"
    path.write_bytes(_QUERY.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "prefix-only.rq": _PREFIXES,
        "empty-where.rq": _PREFIXES + "SELECT ?x WHERE { }",
        "unclosed.rq": _PREFIXES + "SELECT ?x WHERE { ?x ex:甲 ?y ",
        "bad-triple.rq": _PREFIXES + "SELECT ?x WHERE { ?x ?y }",
        "no-select-vars.rq": _PREFIXES + "SELECT WHERE { ?x ex:甲 ?y }",
        "trailing.rq": _PREFIXES + "ASK { ex:甲 ex:乙 ex:丙 } 多余",
        "empty.rq": "",
        "plain.rq": "这不是查询\n",
    }
    for name, document in cases.items():
        path = _write_query(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_query(folder / "2.rq")
    (folder / "3.rq").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_sparql_inside_archive_not_recursive(tmp_path):
    inner = _write_query(tmp_path / "a.rq")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.rq")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_sparql_accepted_bad_and_cap(tmp_path):
    path = _write_query(tmp_path / "orders.rq")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SPARQL .rq/.sparql" in usage_text("0.0.0")

    bad = tmp_path / "bad.rq"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SPARQL 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SPARQL" in decision.stderr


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


def test_text_dialog_sparql_expands_and_filter_lists_it(tmp_path):
    path = _write_query(tmp_path / "orders.rq")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["orders.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_sparql(tmp_path):
    path = _write_query(tmp_path / "orders.sparql")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_uppercase_suffix_and_dollar_variable(tmp_path):
    document = _PREFIXES + "select $订单 where { $订单 ex:金额 10 }"
    path = _write_query(tmp_path / "UPPER.RQ", document)
    assert _lines(path) == ["查询 订单", "订单 金额 10"]
