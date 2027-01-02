"""Cap'n Proto 导入（ADR-994）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）与 Thrift（ADR-993），唯 Cap'n Proto
.capnp 全路不认——模式定义文件只能在文本编辑器里
逐行看。格式是文件 ID 与 $注解、using 导入与
struct/interface/enum/annotation/const 定义混排，
字段带 @编号 与类型，union/group 嵌套，注释写在
定义与字段之前。改：有界解析抽结构体与字段成单个
纯文本 .txt 进同一缓存与文本预览队列；顶层拖放/
粘贴/命令行/转发、文本对话框、文件夹内成员都认；
句法损坏/没有定义/没有可抽文字不认，压缩包内成员
不递归。测试数据手写同形结构（含注释/文件 ID/
注解/导入/嵌套/联合体/组/泛型/默认值/枚举/接口/
GBK 编码）。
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
    "# 订单模式\n"
    "@0x85150b117366d14b;\n"
    'using Cxx = import "/capnp/c++.capnp";\n'
    '$Cxx.namespace("订单.服务");\n'
    "# 一笔销售订单\n"
    "struct 订单 {\n"
    "  编号 @0 :Text;\n"
    "  买家 @1 :客户.买家;\n"
    "  明细列表 @2 :List(明细);\n"
    "  struct 明细 {\n"
    "    商品 @0 :Text;\n"
    "    数量 @1 :Int32 = 1;\n"
    "  }\n"
    "}\n"
)
_EXPECTED = [
    "订单模式",
    "导入 Cxx /capnp/c++.capnp",
    "订单.服务",
    "一笔销售订单",
    "结构体 订单",
    "编号 Text 0",
    "买家 客户.买家 1",
    "明细列表 List(明细) 2",
    "结构体 明细",
    "商品 Text 0",
    "数量 Int32 1 默认 1",
]


def _write_doc(path, document=_SCHEMA):
    path.write_text(document, encoding="utf-8")
    return path


def test_struct_and_fields(tmp_path):
    path = _write_doc(tmp_path / "order.capnp")
    assert _lines(path) == _EXPECTED


def test_enum_and_interface(tmp_path):
    document = (
        "enum 状态 {\n"
        "  待付 @0;\n"
        "  已付 @1;\n"
        "}\n"
        "interface 订单服务 {\n"
        "  查询 @0 (编号 :Text) -> (订单 :订单);\n"
        "  通知 @1 (消息 :Text);\n"
        "}\n"
        "interface 扩展服务 extends(订单服务) {\n"
        "  计数 @0 () -> (总数 :Int64);\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "svc.capnp", document)
    assert _lines(path) == [
        "枚举 状态",
        "待付 0",
        "已付 1",
        "接口 订单服务",
        "方法 查询 0 编号 Text 返回 订单 订单",
        "方法 通知 1 消息 Text",
        "接口 扩展服务 继承 订单服务",
        "方法 计数 0 返回 总数 Int64",
    ]


def test_union_and_group(tmp_path):
    document = (
        "struct 支付 {\n"
        "  union {\n"
        "    银行卡 @0 :Text;\n"
        "    钱包 @1 :Text;\n"
        "  }\n"
        "  方式 @2 :union {\n"
        "    现金 @3 :Void;\n"
        "    转账 @4 :Text;\n"
        "  }\n"
        "  地址 @5 :group {\n"
        '    城市 @6 :Text = "北京";\n'
        "    邮编 @7 :Text;\n"
        "  }\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "pay.capnp", document)
    assert _lines(path) == [
        "结构体 支付",
        "联合体",
        "银行卡 Text 0",
        "钱包 Text 1",
        "联合体 方式 2",
        "现金 Void 3",
        "转账 Text 4",
        "组 地址 5",
        "城市 Text 6 默认 北京",
        "邮编 Text 7",
    ]


def test_generics_and_defaults(tmp_path):
    document = (
        "struct 映射表(键, 值) {\n"
        "  条目 @0 :List(条目项);\n"
        "  struct 条目项 {\n"
        "    键名 @0 :键;\n"
        "    值名 @1 :值;\n"
        "  }\n"
        "}\n"
        "struct 配置 {\n"
        '  标签 @0 :List(Text) = ["甲", "乙"];\n'
        "  比例 @1 :Float64 = -1.5;\n"
        "  启用 @2 :Bool = true;\n"
        "  配额 @3 :映射表(Text, Int32);\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "cfg.capnp", document)
    assert _lines(path) == [
        "结构体 映射表 键 值",
        "条目 List(条目项) 0",
        "结构体 条目项",
        "键名 键 0",
        "值名 值 1",
        "结构体 配置",
        "标签 List(Text) 0 默认 甲、乙",
        "比例 Float64 1 默认 -1.5",
        "启用 Bool 2 默认 true",
        "配额 映射表(Text, Int32) 3",
    ]


def test_const_annotation_and_using(tmp_path):
    document = (
        "annotation 备注(field, struct) :Text;\n"
        "const 页大小 :UInt32 = 20;\n"
        'const 默认城市 :Text = "北京";\n'
        'using 客户 = import "客户.capnp";\n'
        "using 买家别名 = 客户.买家;\n"
        "struct 甲 {\n"
        '  名称 @0 :Text $备注("显示名");\n'
        "}\n"
    )
    path = _write_doc(tmp_path / "const.capnp", document)
    assert _lines(path) == [
        "注解 备注 field、struct Text",
        "常量 页大小 UInt32 20",
        "常量 默认城市 Text 北京",
        "导入 客户 客户.capnp",
        "别名 买家别名 客户.买家",
        "结构体 甲",
        "名称 Text 0 显示名",
    ]


def test_gbk_encoded_schema(tmp_path):
    path = tmp_path / "order.capnp"
    path.write_bytes(_SCHEMA.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.capnp": "",
        "comment.capnp": "# 只有注释\n",
        "plain.capnp": "这不是模式\n",
        "id-only.capnp": '@0x85150b117366d14b;\nusing 甲 = import "甲.capnp";\n',
        "annotation-only.capnp": '$Cxx.namespace("甲");\n',
        "unclosed.capnp": "struct 订单 { 编号 @0 :Text;",
        "bad-field.capnp": "struct 订单 { 编号 :Text; }",
        "bad-method.capnp": "interface 甲 { 乙 丙 }",
        "trailing.capnp": "struct 甲 {} 多余",
        "bad-string.capnp": 'const 甲 :Text = "未闭合',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.capnp")
    (folder / "3.capnp").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_capnp_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.capnp")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.capnp")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_capnp_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "order.capnp")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Cap'n Proto .capnp" in usage_text("0.0.0")

    bad = tmp_path / "bad.capnp"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Cap'n Proto 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Cap'n Proto" in decision.stderr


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


def test_text_dialog_capnp_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "order.capnp")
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
    path = _write_doc(tmp_path / "UPPER.CAPNP")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
