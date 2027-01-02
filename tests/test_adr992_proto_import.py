"""Protobuf 导入（ADR-992）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）与 GraphQL（ADR-991），唯 Protocol
Buffers .proto 全路不认——模式定义文件只能在文本
编辑器里逐行看。格式是 syntax/package/import/
option 与 message/enum/service/extend 定义混排，
注释写在定义与字段之前。改：有界解析抽消息与
字段成单个纯文本 .txt 进同一缓存与文本预览队列；
顶层拖放/粘贴/命令行/转发、文本对话框、文件夹内
成员都认；句法损坏/没有定义/没有可抽文字不认，
压缩包内成员不递归。测试数据手写同形结构（含注释/
包/导入/选项/嵌套/枚举/服务/单选/映射/保留/扩展/
组/GBK 编码）。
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
    "// 订单模式\n"
    'syntax = "proto3";\n'
    "package 订单.服务;\n"
    'import public "客户.proto";\n'
    'option java_package = "com.example.订单";\n'
    "/* 一笔销售订单\n"
    " * 第二行说明 */\n"
    "message 订单 {\n"
    "  string 编号 = 1;\n"
    "  客户 买家 = 2;\n"
    "  repeated 明细 明细列表 = 3;\n"
    "  string 旧备注 = 4 [deprecated = true];\n"
    "  reserved 5, 8 to 10;\n"
    '  reserved "旧字段";\n'
    "}\n"
    "message 明细 {\n"
    "  string 商品 = 1;\n"
    "  int32 数量 = 2;\n"
    "}\n"
)
_EXPECTED = [
    "订单模式",
    "语法 proto3",
    "包 订单.服务",
    "公开导入 客户.proto",
    "选项 java_package com.example.订单",
    "一笔销售订单",
    "第二行说明",
    "消息 订单",
    "编号 string 1",
    "买家 客户 2",
    "明细列表 重复 明细 3",
    "旧备注 string 4 已弃用",
    "保留 5、8 至 10",
    "保留 旧字段",
    "消息 明细",
    "商品 string 1",
    "数量 int32 2",
]


def _write_doc(path, document=_SCHEMA):
    path.write_text(document, encoding="utf-8")
    return path


def test_message_and_fields(tmp_path):
    path = _write_doc(tmp_path / "order.proto")
    assert _lines(path) == _EXPECTED


def test_enum_and_service(tmp_path):
    document = (
        "enum 状态 {\n"
        "  待付 = 0;\n"
        "  已付 = 1;\n"
        "  已取消 = 2 [deprecated = true];\n"
        "}\n"
        "service 订单服务 {\n"
        "  rpc 查询(查询请求) returns (订单) {}\n"
        "  rpc 订阅(stream 查询请求) returns (stream 订单);\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "svc.proto", document)
    assert _lines(path) == [
        "枚举 状态",
        "待付 0",
        "已付 1",
        "已取消 2 已弃用",
        "服务 订单服务",
        "方法 查询 查询请求 返回 订单",
        "方法 订阅 流式 查询请求 返回 流式 订单",
    ]


def test_oneof_map_and_reserved(tmp_path):
    document = (
        "message 支付 {\n"
        "  map<string, int32> 属性 = 1;\n"
        "  oneof 方式 {\n"
        "    string 银行卡 = 2;\n"
        "    string 钱包 = 3;\n"
        "  }\n"
        "  optional string 备注 = 4;\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "pay.proto", document)
    assert _lines(path) == [
        "消息 支付",
        "属性 map<string, int32> 1",
        "单选 方式",
        "银行卡 string 2",
        "钱包 string 3",
        "备注 可选 string 4",
    ]


def test_nested_extend_and_group(tmp_path):
    document = (
        "message 外层 {\n"
        "  message 内层 { string 名称 = 1; }\n"
        "  enum 种类 { 未知 = 0; }\n"
        "  extensions 100 to max;\n"
        "}\n"
        "extend 外层 {\n"
        "  string 扩展字段 = 100;\n"
        "}\n"
        "message 旧式 {\n"
        "  optional group 地址 = 1 {\n"
        "    optional string 城市 = 2;\n"
        "  }\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "nested.proto", document)
    assert _lines(path) == [
        "消息 外层",
        "消息 内层",
        "名称 string 1",
        "枚举 种类",
        "未知 0",
        "扩展范围 100 至 最大",
        "扩展 外层",
        "扩展字段 string 100",
        "消息 旧式",
        "组 地址 可选 1",
        "城市 可选 string 2",
    ]


def test_proto2_labels_and_defaults(tmp_path):
    document = (
        'syntax = "proto2";\n'
        "message 请求 {\n"
        '  required string 编号 = 1 [default = "甲"];\n'
        "  optional int32 页码 = 2 [default = 1];\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "v2.proto", document)
    assert _lines(path) == [
        "语法 proto2",
        "消息 请求",
        "编号 必填 string 1 默认 甲",
        "页码 可选 int32 2 默认 1",
    ]


def test_gbk_encoded_schema(tmp_path):
    path = tmp_path / "order.proto"
    path.write_bytes(_SCHEMA.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.proto": "",
        "comment.proto": "// 只有注释\n",
        "plain.proto": "这不是模式\n",
        "syntax-only.proto": 'syntax = "proto3";\npackage 甲;\n',
        "unclosed.proto": "message 订单 { string 编号 = 1;",
        "bad-field.proto": "message 订单 { string 编号; }",
        "bad-rpc.proto": "service 甲 { rpc 乙(请求) 订单; }",
        "trailing.proto": "message 甲 {} 多余",
        "bad-string.proto": 'message 甲 { string 乙 = 1 [default = "未闭合]; }',
        "bad-comment.proto": "/* 未闭合\nmessage 甲 {}",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.proto")
    (folder / "3.proto").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_proto_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.proto")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.proto")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_proto_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "order.proto")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Protobuf .proto" in usage_text("0.0.0")

    bad = tmp_path / "bad.proto"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Protobuf 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Protobuf" in decision.stderr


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


def test_text_dialog_proto_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "order.proto")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.PROTO")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
