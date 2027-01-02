"""Avro 导入（ADR-996）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）、Cap'n Proto
（ADR-994）与 FlatBuffers（ADR-995），唯 Avro
.avsc/.avpr 全路不认——模式与协议定义文件只能在
文本编辑器里逐行看。格式是 JSON 形 record/enum/
fixed 命名类型与 array/map/union 复合类型，字段
带 doc/default/order/aliases，协议形带 types 与
messages。
改：有界解析抽记录与字段成单个纯文本 .txt 进同
一缓存与文本预览队列；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；JSON 损坏/没
有命名定义/没有可抽文字不认，压缩包内成员不递
归。测试数据手写同形结构（含 doc/命名空间/嵌套
记录/枚举/定长/协议/默认值/GBK 编码）。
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
    "{\n"
    '  "type": "record",\n'
    '  "name": "订单",\n'
    '  "namespace": "订单.服务",\n'
    '  "doc": "一笔销售订单",\n'
    '  "fields": [\n'
    '    {"name": "编号", "type": "long"},\n'
    '    {"name": "买家", "type": "客户.买家"},\n'
    '    {"name": "明细列表", "type": {"type": "array", "items": "明细"}},\n'
    '    {"name": "总额", "type": "double", "default": 0.0}\n'
    "  ]\n"
    "}\n"
)
_EXPECTED = [
    "一笔销售订单",
    "记录 订单 命名空间 订单.服务",
    "编号 long",
    "买家 客户.买家",
    "明细列表 array<明细>",
    "总额 double 默认 0.0",
]


def _write_doc(path, document=_SCHEMA):
    path.write_text(document, encoding="utf-8")
    return path


def test_record_and_fields(tmp_path):
    path = _write_doc(tmp_path / "order.avsc")
    assert _lines(path) == _EXPECTED


def test_nested_named_and_compound_types(tmp_path):
    document = (
        '{"type": "record", "name": "轨迹", "fields": ['
        '{"name": "坐标", "type": {"type": "record", "name": "点",'
        ' "fields": [{"name": "x", "type": "float"},'
        ' {"name": "y", "type": "float"}]}},'
        '{"name": "标签", "type": {"type": "map", "values": "string"}},'
        '{"name": "备注", "type": ["null", "string"], "default": null}'
        "]}"
    )
    path = _write_doc(tmp_path / "track.avsc", document)
    assert _lines(path) == [
        "记录 轨迹",
        "坐标 点",
        "记录 点",
        "x float",
        "y float",
        "标签 map<string>",
        "备注 null | string 默认 null",
    ]


def test_enum_and_fixed(tmp_path):
    document = (
        '[{"type": "enum", "name": "状态", "doc": "订单状态",'
        ' "symbols": ["待付", "已付", "已取消"], "default": "待付"},'
        ' {"type": "fixed", "name": "摘要", "size": 16,'
        ' "aliases": ["旧摘要"]}]'
    )
    path = _write_doc(tmp_path / "state.avsc", document)
    assert _lines(path) == [
        "订单状态",
        "枚举 状态 默认 待付",
        "待付",
        "已付",
        "已取消",
        "定长 摘要 大小 16 别名 旧摘要",
    ]


def test_protocol_messages(tmp_path):
    document = (
        '{"protocol": "订单服务", "namespace": "订单.服务",'
        ' "doc": "订单查询协议",'
        ' "types": [{"type": "record", "name": "订单",'
        '   "fields": [{"name": "编号", "type": "long"}]}],'
        ' "messages": {'
        '  "查询": {"doc": "按编号查",'
        '    "request": [{"name": "编号", "type": "long"}],'
        '    "response": "订单"},'
        '  "订阅": {"request": [{"name": "编号", "type": "long"}],'
        '    "response": "null", "one-way": true}'
        " }}"
    )
    path = _write_doc(tmp_path / "svc.avpr", document)
    assert _lines(path) == [
        "订单查询协议",
        "协议 订单服务 命名空间 订单.服务",
        "记录 订单",
        "编号 long",
        "按编号查",
        "消息 查询 编号 long 返回 订单",
        "消息 订阅 编号 long 返回 null 单向",
    ]


def test_defaults_logical_type_and_order(tmp_path):
    document = (
        '{"type": "record", "name": "配置", "aliases": ["旧配置"],'
        ' "fields": ['
        '{"name": "页大小", "type": "int", "default": 20},'
        '{"name": "启用", "type": "boolean", "default": true},'
        '{"name": "创建时间", "type": {"type": "long",'
        ' "logicalType": "timestamp-millis"}},'
        '{"name": "权重", "type": "double", "order": "descending",'
        ' "aliases": ["旧权重"]}'
        "]}"
    )
    path = _write_doc(tmp_path / "cfg.avsc", document)
    assert _lines(path) == [
        "记录 配置 别名 旧配置",
        "页大小 int 默认 20",
        "启用 boolean 默认 true",
        "创建时间 long timestamp-millis",
        "权重 double 别名 旧权重 顺序 descending",
    ]


def test_gbk_encoded_schema(tmp_path):
    path = tmp_path / "order.avsc"
    path.write_bytes(_SCHEMA.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.avsc": "",
        "plain.avsc": "这不是模式",
        "primitive.avsc": '"string"',
        "array-only.avsc": '{"type": "array", "items": "string"}',
        "protocol-only.avpr": '{"protocol": "空协议"}',
        "no-fields.avsc": '{"type": "record", "name": "订单"}',
        "bad-field.avsc": (
            '{"type": "record", "name": "订单", "fields": [{"name": "编号"}]}'
        ),
        "empty-enum.avsc": '{"type": "enum", "name": "状态", "symbols": []}',
        "bad-fixed.avsc": '{"type": "fixed", "name": "摘要", "size": 0}',
        "bad-order.avsc": (
            '{"type": "record", "name": "甲", "fields": ['
            '{"name": "乙", "type": "int", "order": "sideways"}]}'
        ),
        "trailing.avsc": _SCHEMA + "多余",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.avsc")
    (folder / "3.avsc").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_avro_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.avsc")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.avsc")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_avro_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "order.avsc")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Avro .avsc/.avpr" in usage_text("0.0.0")

    bad = tmp_path / "bad.avsc"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Avro 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Avro" in decision.stderr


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


def test_text_dialog_avro_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "order.avsc")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.AVSC")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
