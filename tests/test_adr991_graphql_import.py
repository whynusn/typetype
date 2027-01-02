"""GraphQL 导入（ADR-991）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）与 SPARQL
（ADR-990），唯 GraphQL .graphql/.gql 全路不认——
模式与查询文件只能在文本编辑器里逐行看。格式是
类型系统定义（schema/scalar/type/interface/union/
enum/input/directive 与 extend 扩展）与可执行定义
（query/mutation/subscription/fragment）混排，描述
字符串写在定义与字段之前。改：有界解析抽类型与
字段成单个纯文本 .txt 进同一缓存与文本预览队列；
顶层拖放/粘贴/命令行/转发、文本对话框、文件夹内
成员都认；句法损坏/没有定义/没有可抽文字不认，
压缩包内成员不递归。测试数据手写同形结构（含描述/
实现/联合/枚举弃用/输入默认值/指令定义/变量/别名/
片段/内联/GBK 编码）。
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


_SCHEMA = (
    '"""订单模式\n'
    "第二行说明\n"
    '"""\n'
    "schema {\n"
    "  query: 查询根\n"
    "  mutation: 变更根\n"
    "}\n"
    '"日期时间标量"\n'
    "scalar 日期时间\n"
    "interface 节点 {\n"
    "  编号: ID!\n"
    "}\n"
    '"一笔销售订单"\n'
    "type 订单 implements 节点 {\n"
    "  编号: ID!\n"
    "  客户: 客户!\n"
    "  明细(状态: 状态 = 已付): [明细!]!\n"
    '  旧字段: String @deprecated(reason: "改用明细")\n'
    "}\n"
    "type 客户 implements 节点 {\n"
    "  编号: ID!\n"
    "  名称: String!\n"
    "}\n"
    "union 搜索结果 = 订单 | 客户\n"
    "enum 状态 {\n"
    "  待付\n"
    "  已付\n"
    "  已取消 @deprecated\n"
    "}\n"
    "input 订单筛选 {\n"
    "  状态: 状态 = 已付\n"
    "  关键词: String\n"
    "}\n"
)
_EXPECTED = [
    "订单模式",
    "第二行说明",
    "模式 query 查询根，mutation 变更根",
    "日期时间标量",
    "标量 日期时间",
    "接口 节点",
    "编号 ID!",
    "一笔销售订单",
    "类型 订单 实现 节点",
    "编号 ID!",
    "客户 客户!",
    "明细(状态: 状态 = 已付) [明细!]!",
    "旧字段 String 已弃用 改用明细",
    "类型 客户 实现 节点",
    "编号 ID!",
    "名称 String!",
    "联合 搜索结果：订单、客户",
    "枚举 状态",
    "待付",
    "已付",
    "已取消 已弃用",
    "输入 订单筛选",
    "状态: 状态 = 已付",
    "关键词: String",
]


def _write_doc(path, document=_SCHEMA):
    path.write_text(document, encoding="utf-8")
    return path


def test_schema_types_and_fields(tmp_path):
    path = _write_doc(tmp_path / "schema.graphql")
    assert _lines(path) == _EXPECTED


def test_query_variables_alias_and_fragments(tmp_path):
    document = (
        "query 订单详情($编号: ID!, $含明细: Boolean = true) {\n"
        "  订单(编号: $编号) {\n"
        "    编号\n"
        "    买家: 客户 { 名称 }\n"
        "    明细 @include(if: $含明细) { 商品 数量 }\n"
        "    ...订单字段\n"
        "    ... on 订单 { 总额 }\n"
        "  }\n"
        "}\n"
        "fragment 订单字段 on 订单 {\n"
        "  状态\n"
        "  下单时间\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "query.gql", document)
    assert _lines(path) == [
        "查询 订单详情",
        "变量 编号: ID!，含明细: Boolean = true",
        "订单(编号: 编号)",
        "编号",
        "买家 客户",
        "名称",
        "明细 包含条件(if: 含明细)",
        "商品",
        "数量",
        "片段 订单字段",
        "内联 订单",
        "总额",
        "片段 订单字段 适用于 订单",
        "状态",
        "下单时间",
    ]


def test_mutation_subscription_shorthand_and_directive(tmp_path):
    cases = {
        "mutation.graphql": (
            'mutation 取消订单 { 取消(编号: "甲", 原因: "缺货") { 状态 } }',
            ["变更 取消订单", "取消(编号: 甲，原因: 缺货)", "状态"],
        ),
        "subscription.graphql": (
            "subscription { 订单变更 { 编号 状态 } }",
            ["订阅", "订单变更", "编号", "状态"],
        ),
        "shorthand.graphql": (
            "{ 订单 { 编号 } }",
            ["查询", "订单", "编号"],
        ),
        "directive.graphql": (
            "directive @缓存(秒数: Int = 60) repeatable on FIELD_DEFINITION | OBJECT",
            ["指令 @缓存(秒数: Int = 60) 可重复 位置 FIELD_DEFINITION、OBJECT"],
        ),
        "extend.graphql": (
            "extend type 订单 { 备注: String }\nextend enum 状态 { 已退款 }",
            ["扩展类型 订单", "备注 String", "扩展枚举 状态", "已退款"],
        ),
    }
    for name, (document, expected) in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert _lines(path) == expected, name


def test_values_list_object_and_escapes(tmp_path):
    document = (
        'query { 搜索(标签: ["甲", "乙"], 范围: {最小: 1, 最大: 9.5}, '
        '词: "带\\"引号") { 编号 } }'
    )
    path = _write_doc(tmp_path / "values.graphql", document)
    assert _lines(path) == [
        "查询",
        '搜索(标签: 甲、乙，范围: 最小 1，最大 9.5，词: 带"引号)',
        "编号",
    ]


def test_gbk_encoded_schema(tmp_path):
    path = tmp_path / "schema.graphql"
    path.write_bytes(_SCHEMA.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.graphql": "",
        "comment.graphql": "# 只有注释\n",
        "plain.graphql": "这不是模式\n",
        "unclosed.graphql": "type 订单 { 编号: ID! ",
        "bad-field.graphql": "type 订单 { 编号 ID! }",
        "empty-type.graphql": "type 订单 { }",
        "empty-selection.graphql": "query { }",
        "trailing.graphql": "scalar 日期时间 多余 { }",
        "bad-string.graphql": '"未闭合\nscalar 日期时间',
        "bad-enum.graphql": "enum 状态",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.graphql")
    (folder / "3.graphql").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_graphql_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.graphql")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.graphql")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_graphql_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "schema.graphql")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GraphQL .graphql/.gql" in usage_text("0.0.0")

    bad = tmp_path / "bad.graphql"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GraphQL 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GraphQL" in decision.stderr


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


def test_text_dialog_graphql_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "schema.graphql")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["schema.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_graphql(tmp_path):
    path = _write_doc(tmp_path / "schema.gql")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_uppercase_suffix_and_comments_commas(tmp_path):
    document = "# 注释\ntype 订单 { 编号: ID!, 名称: String } # 尾注\n"
    path = _write_doc(tmp_path / "UPPER.GRAPHQL", document)
    assert _lines(path) == ["类型 订单", "编号 ID!", "名称 String"]
