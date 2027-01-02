"""FlatBuffers 导入（ADR-995）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）与 Cap'n Proto
（ADR-994），唯 FlatBuffers .fbs 全路不认——模式
定义文件只能在文本编辑器里逐行看。格式是 include/
namespace 与 table/struct/enum/union/rpc_service
定义混排，字段带类型/默认值/括号属性，root_type
与文件扩展名/标识收尾，注释写在定义与字段之前。
改：有界解析抽表与字段成单个纯文本 .txt 进同一
缓存与文本预览队列；顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都认；句法损坏/没有
定义/没有可抽文字不认，压缩包内成员不递归。
测试数据手写同形结构（含注释/导入/命名空间/
结构体/枚举/联合体/服务/默认值/属性/GBK 编码）。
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
    'include "客户.fbs";\n'
    "namespace 订单.服务;\n"
    "/// 一笔销售订单\n"
    "table 订单 {\n"
    "  编号:long;\n"
    "  买家:客户.买家;\n"
    "  明细列表:[明细];\n"
    "  总额:double = 0.0;\n"
    "}\n"
    "root_type 订单;\n"
)
_EXPECTED = [
    "订单模式",
    "导入 客户.fbs",
    "命名空间 订单.服务",
    "一笔销售订单",
    "表 订单",
    "编号 long",
    "买家 客户.买家",
    "明细列表 [明细]",
    "总额 double 默认 0.0",
    "根类型 订单",
]


def _write_doc(path, document=_SCHEMA):
    path.write_text(document, encoding="utf-8")
    return path


def test_table_and_fields(tmp_path):
    path = _write_doc(tmp_path / "order.fbs")
    assert _lines(path) == _EXPECTED


def test_struct_and_fixed_array(tmp_path):
    document = (
        "struct 坐标 {\n"
        "  x:float;\n"
        "  y:float;\n"
        "  采样:[ubyte:4];\n"
        "}\n"
        "table 轨迹 {\n"
        "  点集:[坐标];\n"
        "  名称:string (required);\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "pos.fbs", document)
    assert _lines(path) == [
        "结构体 坐标",
        "x float",
        "y float",
        "采样 [ubyte:4]",
        "表 轨迹",
        "点集 [坐标]",
        "名称 string required",
    ]


def test_enum_and_union(tmp_path):
    document = (
        "enum 状态:byte {\n"
        "  待付 = 0,\n"
        "  已付 = 1,\n"
        "  已取消,\n"
        "}\n"
        "union 装备 {\n"
        "  武器,\n"
        "  防具:护甲,\n"
        "}\n"
        "table 角色 {\n"
        "  状态值:状态 = 已付;\n"
        "  持有:装备;\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "role.fbs", document)
    assert _lines(path) == [
        "枚举 状态 byte",
        "待付 0",
        "已付 1",
        "已取消",
        "联合体 装备",
        "武器",
        "防具 护甲",
        "表 角色",
        "状态值 状态 默认 已付",
        "持有 装备",
    ]


def test_service_and_file_marks(tmp_path):
    document = (
        'attribute "priority";\n'
        "table 订单 {\n"
        "  编号:long (id: 0, key);\n"
        "  备注:string (deprecated);\n"
        "}\n"
        "rpc_service 订单服务 {\n"
        "  查询(订单):订单;\n"
        '  订阅(订单):订单 (streaming: "none");\n'
        "}\n"
        "root_type 订单;\n"
        'file_extension "ord";\n'
        'file_identifier "ORDR";\n'
    )
    path = _write_doc(tmp_path / "svc.fbs", document)
    assert _lines(path) == [
        "属性 priority",
        "表 订单",
        "编号 long id 0 key",
        "备注 string deprecated",
        "服务 订单服务",
        "方法 查询 订单 返回 订单",
        "方法 订阅 订单 返回 订单 streaming none",
        "根类型 订单",
        "文件扩展名 ord",
        "文件标识 ORDR",
    ]


def test_defaults_and_header_attributes(tmp_path):
    document = (
        'table 配置 (original_flatbuffer_type: "旧配置") {\n'
        "  页大小:int = 20;\n"
        "  比例:float = -1.5;\n"
        "  启用:bool = true;\n"
        "  标签:[string];\n"
        "}\n"
        "enum 权限:uint (bit_flags) {\n"
        "  读 = 1,\n"
        "  写 = 2,\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "cfg.fbs", document)
    assert _lines(path) == [
        "表 配置 original_flatbuffer_type 旧配置",
        "页大小 int 默认 20",
        "比例 float 默认 -1.5",
        "启用 bool 默认 true",
        "标签 [string]",
        "枚举 权限 uint bit_flags",
        "读 1",
        "写 2",
    ]


def test_gbk_encoded_schema(tmp_path):
    path = tmp_path / "order.fbs"
    path.write_bytes(_SCHEMA.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.fbs": "",
        "comment.fbs": "// 只有注释\n",
        "plain.fbs": "这不是模式\n",
        "include-only.fbs": 'include "甲.fbs";\nnamespace 甲;\n',
        "root-only.fbs": "root_type 订单;\n",
        "unclosed.fbs": "table 订单 { 编号:long;",
        "bad-field.fbs": "table 订单 { 编号 long; }",
        "empty-enum.fbs": "enum 状态 { }",
        "bad-method.fbs": "rpc_service 甲 { 乙 丙 }",
        "trailing.fbs": "table 甲 {} 多余",
        "bad-string.fbs": 'include "未闭合',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.fbs")
    (folder / "3.fbs").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_fbs_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.fbs")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.fbs")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_fbs_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "order.fbs")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "FlatBuffers .fbs" in usage_text("0.0.0")

    bad = tmp_path / "bad.fbs"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "FlatBuffers 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个FlatBuffers" in decision.stderr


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


def test_text_dialog_fbs_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "order.fbs")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.FBS")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
