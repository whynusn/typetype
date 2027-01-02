"""Thrift 导入（ADR-993）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）与 Protobuf
（ADR-992），唯 Apache Thrift .thrift 全路不认——
接口定义文件只能在文本编辑器里逐行看。格式是
include/namespace 与 typedef/const/enum/struct/
union/exception/service 定义混排，字段带编号与
必填/可选，注释写在定义与字段之前。改：有界解析
抽结构体与字段成单个纯文本 .txt 进同一缓存与文本
预览队列；顶层拖放/粘贴/命令行/转发、文本对话框、
文件夹内成员都认；句法损坏/没有定义/没有可抽文字
不认，压缩包内成员不递归。测试数据手写同形结构
（含注释/包含/命名空间/容器/默认值/枚举/服务/
异常/GBK 编码）。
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
    "# 订单接口\n"
    'include "客户.thrift"\n'
    "namespace py 订单.服务\n"
    "/* 一笔销售订单\n"
    " * 第二行说明 */\n"
    "struct 订单 {\n"
    "  1: required string 编号,\n"
    "  2: optional 客户.买家 买家;\n"
    "  3: list<明细> 明细列表\n"
    "}\n"
    "struct 明细 {\n"
    "  1: string 商品,\n"
    "  2: i32 数量 = 1,\n"
    "}\n"
)
_EXPECTED = [
    "订单接口",
    "包含 客户.thrift",
    "命名空间 py 订单.服务",
    "一笔销售订单",
    "第二行说明",
    "结构体 订单",
    "编号 必填 string 1",
    "买家 可选 客户.买家 2",
    "明细列表 list<明细> 3",
    "结构体 明细",
    "商品 string 1",
    "数量 i32 2 默认 1",
]


def _write_doc(path, document=_SCHEMA):
    path.write_text(document, encoding="utf-8")
    return path


def test_struct_and_fields(tmp_path):
    path = _write_doc(tmp_path / "order.thrift")
    assert _lines(path) == _EXPECTED


def test_enum_and_service(tmp_path):
    document = (
        "enum 状态 {\n"
        "  待付,\n"
        "  已付 = 2,\n"
        "  已取消,\n"
        "}\n"
        "exception 订单异常 {\n"
        "  1: string 原因,\n"
        "}\n"
        "service 订单服务 {\n"
        "  订单 查询(1: string 编号) throws (1: 订单异常 异常),\n"
        "  oneway void 通知(1: string 消息);\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "svc.thrift", document)
    assert _lines(path) == [
        "枚举 状态",
        "待付 0",
        "已付 2",
        "已取消 3",
        "异常 订单异常",
        "原因 string 1",
        "服务 订单服务",
        "方法 查询 编号 string 1 返回 订单 抛出 异常 订单异常 1",
        "单向方法 通知 消息 string 1 返回 void",
    ]


def test_containers_and_defaults(tmp_path):
    document = (
        "struct 支付 {\n"
        "  1: map<string, i32> 属性,\n"
        "  2: set<string> 标签 = ['甲', '乙'],\n"
        "  3: optional list<map<string, string>> 备注列,\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "pay.thrift", document)
    assert _lines(path) == [
        "结构体 支付",
        "属性 map<string, i32> 1",
        "标签 set<string> 2 默认 甲、乙",
        "备注列 可选 list<map<string, string>> 3",
    ]


def test_union_extends_and_annotations(tmp_path):
    document = (
        "union 方式 {\n"
        "  1: string 银行卡,\n"
        "  2: string 钱包,\n"
        "} (thrift.uri = '订单方式')\n"
        "service 基础服务 {\n"
        "  void 心跳()\n"
        "}\n"
        "service 订单服务 extends 基础服务 {\n"
        "  i64 计数() (api.get = '/计数')\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "union.thrift", document)
    assert _lines(path) == [
        "联合体 方式",
        "银行卡 string 1",
        "钱包 string 2",
        "订单方式",
        "服务 基础服务",
        "方法 心跳 返回 void",
        "服务 订单服务 继承 基础服务",
        "方法 计数 返回 i64 /计数",
    ]


def test_typedef_and_const(tmp_path):
    document = (
        "typedef list<string> 名称列\n"
        "const i32 页大小 = 20\n"
        "const string 默认城市 = '北京';\n"
        "const map<string, i32> 配额 = {'甲': 1, '乙': 2}\n"
        "senum 颜色 { '红', '绿' }\n"
    )
    path = _write_doc(tmp_path / "const.thrift", document)
    assert _lines(path) == [
        "类型别名 名称列 list<string>",
        "常量 页大小 i32 20",
        "常量 默认城市 string 北京",
        "常量 配额 map<string, i32> 甲 1、乙 2",
        "字符串枚举 颜色",
        "红",
        "绿",
    ]


def test_gbk_encoded_schema(tmp_path):
    path = tmp_path / "order.thrift"
    path.write_bytes(_SCHEMA.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.thrift": "",
        "comment.thrift": "# 只有注释\n",
        "plain.thrift": "这不是接口\n",
        "include-only.thrift": 'include "甲.thrift"\nnamespace py 甲\n',
        "unclosed.thrift": "struct 订单 { 1: string 编号,",
        "bad-field.thrift": "struct 订单 { string 编号 }",
        "bad-service.thrift": "service 甲 { 乙 丙 }",
        "trailing.thrift": "struct 甲 {} 多余",
        "bad-string.thrift": "const string 甲 = '未闭合",
        "bad-comment.thrift": "/* 未闭合\nstruct 甲 {}",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.thrift")
    (folder / "3.thrift").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_thrift_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.thrift")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.thrift")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_thrift_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "order.thrift")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Thrift .thrift" in usage_text("0.0.0")

    bad = tmp_path / "bad.thrift"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Thrift 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Thrift" in decision.stderr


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


def test_text_dialog_thrift_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "order.thrift")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.THRIFT")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
