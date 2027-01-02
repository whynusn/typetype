"""YANG 数据建模导入（ADR-1003）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）、Cap'n Proto
（ADR-994）、FlatBuffers（ADR-995）、Avro
（ADR-996）、XML Schema（ADR-998）、RELAX NG
XML 形（ADR-999）、Schematron（ADR-1000）、
DTD（ADR-1001）与 RELAX NG 紧凑语法
（ADR-1002），唯 YANG 数据建模 .yang 全路不
认——模块定义文件只能在文本编辑器里逐行看。格
式是 module/submodule 头、namespace/prefix、
import/include 与 container/list/leaf/
typedef/rpc 等定义语句，description 与注释是
人写的说明。
改：有界解析抽模块与叶成单个纯文本 .txt 进同一
缓存与文本预览队列；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；语法损坏/只
有头部元数据/没有可抽文字不认，压缩包内成员不
递归。测试数据手写同形结构（含注释/字符串拼
接/扩展语句/子模块/GBK 编码）。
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


_MODULE = (
    "module 订单 {\n"
    "  yang-version 1.1;\n"
    '  namespace "订单.服务";\n'
    "  prefix ord;\n"
    '  organization "订单组";\n'
    '  contact "ord@example.com";\n'
    '  description "订单模块";\n'
    '  revision 2026-12-25 { description "首版"; }\n'
    "  container 订单 {\n"
    '    description "一张订单";\n'
    "    leaf 编号 { type string; mandatory true; }\n"
    "    leaf 金额 {\n"
    "      type decimal64 { fraction-digits 2; }\n"
    '      units "元";\n'
    '      default "0.00";\n'
    "    }\n"
    "  }\n"
    "}\n"
)
_EXPECTED = [
    "模块 订单",
    "YANG版本 1.1",
    "命名空间 订单.服务",
    "前缀 ord",
    "组织 订单组",
    "联系 ord@example.com",
    "说明 订单模块",
    "修订 2026-12-25",
    "说明 首版",
    "容器 订单",
    "说明 一张订单",
    "叶 编号",
    "类型 string",
    "必填 true",
    "叶 金额",
    "类型 decimal64",
    "小数位 2",
    "单位 元",
    "默认 0.00",
]


def _write_doc(path, document=_MODULE):
    path.write_text(document, encoding="utf-8")
    return path


def test_module_container_and_leaf(tmp_path):
    path = _write_doc(tmp_path / "order.yang")
    assert _lines(path) == _EXPECTED


def test_typedef_enum_bit_identity_and_feature(tmp_path):
    document = (
        "module 状态 {\n"
        '  namespace "urn:state";\n'
        "  prefix st;\n"
        "  typedef 状态值 {\n"
        "    type enumeration {\n"
        "      enum 待付 { value 1; }\n"
        "      enum 已付 { value 2; }\n"
        "    }\n"
        "  }\n"
        "  typedef 标志 {\n"
        "    type bits {\n"
        "      bit 加急 { position 0; }\n"
        "      bit 礼品 { position 1; }\n"
        "    }\n"
        "  }\n"
        "  identity 支付方式;\n"
        "  identity 银行卡 { base 支付方式; }\n"
        "  feature 优惠券;\n"
        "  leaf 状态 { type 状态值; }\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "state.yang", document)
    assert _lines(path) == [
        "模块 状态",
        "命名空间 urn:state",
        "前缀 st",
        "类型定义 状态值",
        "类型 enumeration",
        "枚举 待付",
        "值 1",
        "枚举 已付",
        "值 2",
        "类型定义 标志",
        "类型 bits",
        "位 加急",
        "位置 0",
        "位 礼品",
        "位置 1",
        "身份 支付方式",
        "身份 银行卡",
        "基 支付方式",
        "功能 优惠券",
        "叶 状态",
        "类型 状态值",
    ]


def test_list_key_choice_case_and_leaf_list(tmp_path):
    document = (
        "module 购物车 {\n"
        '  namespace "urn:cart";\n'
        "  prefix cart;\n"
        "  list 条目 {\n"
        '    key "编号";\n'
        '    unique "名称";\n'
        "    ordered-by user;\n"
        "    leaf 编号 { type uint32; }\n"
        "    leaf 名称 { type string; }\n"
        "    choice 配送 {\n"
        "      case 自提 { leaf 门店 { type string; } }\n"
        "      case 快递 { leaf 地址 { type string; } }\n"
        "    }\n"
        "    leaf-list 标签 { type string; max-elements 5; }\n"
        "  }\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "cart.yang", document)
    assert _lines(path) == [
        "模块 购物车",
        "命名空间 urn:cart",
        "前缀 cart",
        "列表 条目",
        "键 编号",
        "唯一 名称",
        "排序 user",
        "叶 编号",
        "类型 uint32",
        "叶 名称",
        "类型 string",
        "选择 配送",
        "情形 自提",
        "叶 门店",
        "类型 string",
        "情形 快递",
        "叶 地址",
        "类型 string",
        "叶列表 标签",
        "类型 string",
        "最大元素数 5",
    ]


def test_rpc_input_output_notification_and_action(tmp_path):
    document = (
        "module 服务 {\n"
        '  namespace "urn:svc";\n'
        "  prefix svc;\n"
        "  rpc 查询 {\n"
        "    input { leaf 编号 { type string; } }\n"
        "    output { leaf 状态 { type string; } }\n"
        "  }\n"
        "  notification 变更 { leaf 编号 { type string; } }\n"
        "  container 任务 {\n"
        "    action 重试 { input { leaf 次数 { type uint8; } } }\n"
        "  }\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "svc.yang", document)
    assert _lines(path) == [
        "模块 服务",
        "命名空间 urn:svc",
        "前缀 svc",
        "远程过程 查询",
        "输入",
        "叶 编号",
        "类型 string",
        "输出",
        "叶 状态",
        "类型 string",
        "通知 变更",
        "叶 编号",
        "类型 string",
        "容器 任务",
        "动作 重试",
        "输入",
        "叶 次数",
        "类型 uint8",
    ]


def test_import_grouping_augment_deviation_and_extension(tmp_path):
    document = (
        "module 扩展模块 {\n"
        '  namespace "urn:ext";\n'
        "  prefix ext;\n"
        "  import 基础 { prefix base; revision-date 2026-01-01; }\n"
        "  include 子模块;\n"
        "  extension 备注 { argument 文本; }\n"
        "  grouping 通用 { leaf 名称 { type string; } }\n"
        "  container 根 {\n"
        "    uses 通用 { refine 名称 { mandatory true; } }\n"
        "  }\n"
        '  augment "/根" {\n'
        "    when \"enabled = 'true'\";\n"
        "    leaf 附加 {\n"
        "      type string;\n"
        '      must "count(../名称) > 0" { error-message "名称必填"; }\n'
        "    }\n"
        "  }\n"
        '  deviation "/根/名称" { deviate not-supported; }\n'
        '  ext:备注 "人工说明";\n'
        "}\n"
    )
    path = _write_doc(tmp_path / "ext.yang", document)
    assert _lines(path) == [
        "模块 扩展模块",
        "命名空间 urn:ext",
        "前缀 ext",
        "导入 基础",
        "前缀 base",
        "修订日期 2026-01-01",
        "包含 子模块",
        "扩展 备注",
        "参数 文本",
        "分组 通用",
        "叶 名称",
        "类型 string",
        "容器 根",
        "使用 通用",
        "精化 名称",
        "必填 true",
        "扩充 /根",
        "当 enabled = 'true'",
        "叶 附加",
        "类型 string",
        "必须 count(../名称) > 0",
        "错误消息 名称必填",
        "偏离 /根/名称",
        "偏离方式 not-supported",
        "ext:备注 人工说明",
    ]


def test_submodule_belongs_to(tmp_path):
    document = (
        "submodule 订单子 {\n"
        "  belongs-to 订单 { prefix ord; }\n"
        "  container 明细 { leaf 数量 { type uint32; } }\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "sub.yang", document)
    assert _lines(path) == [
        "子模块 订单子",
        "所属 订单",
        "前缀 ord",
        "容器 明细",
        "叶 数量",
        "类型 uint32",
    ]


def test_string_concat_escapes_and_comments(tmp_path):
    document = (
        "// 订单说明\n"
        "/* 多行\n"
        " * 注释行 */\n"
        "module 订单 {\n"
        '  namespace "订单" + ".服务";\n'
        "  prefix ord;\n"
        "  description '单' + \"引号\" + '拼接';\n"
        "  container 订单 {\n"
        "    leaf 备注 {\n"
        "      type string;\n"
        '      description "带\\"转义\\"说明";\n'
        "    }\n"
        "  }\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "note.yang", document)
    assert _lines(path) == [
        "订单说明",
        "多行",
        "注释行",
        "模块 订单",
        "命名空间 订单.服务",
        "前缀 ord",
        "说明 单引号拼接",
        "容器 订单",
        "叶 备注",
        "类型 string",
        '说明 带"转义"说明',
    ]


def test_gbk_encoded_yang(tmp_path):
    path = tmp_path / "order.yang"
    path.write_bytes(_MODULE.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.yang": "",
        "plain.yang": "这不是模式",
        "comment-only.yang": "// 只有说明\n",
        "header-only.yang": (
            'module 甲 { namespace "urn:x"; prefix x; description "只有头部"; }\n'
        ),
        "no-namespace.yang": (
            "module 甲 { prefix x; container 乙 { leaf 丙 { type string; } } }\n"
        ),
        "no-prefix.yang": (
            'module 甲 { namespace "urn:x";'
            " container 乙 { leaf 丙 { type string; } } }\n"
        ),
        "sub-no-belongs.yang": (
            "submodule 甲 { container 乙 { leaf 丙 { type string; } } }\n"
        ),
        "unknown-keyword.yang": (
            'module 甲 { namespace "urn:x"; prefix x; bogus 乙;'
            " container 丙 { leaf 丁 { type string; } } }\n"
        ),
        "unbalanced.yang": (
            'module 甲 { namespace "urn:x"; prefix x;'
            " container 乙 { leaf 丙 { type string; } }\n"
        ),
        "missing-semicolon.yang": (
            'module 甲 { namespace "urn:x"; prefix x;'
            " container 乙 { leaf 丙 { type string } } }\n"
        ),
        "unterminated-string.yang": (
            'module 甲 { namespace "urn:x; prefix x;'
            " container 乙 { leaf 丙 { type string; } } }\n"
        ),
        "unterminated-comment.yang": "/* 未结束\n" + _MODULE,
        "nested-module.yang": (
            'module 甲 { namespace "urn:x"; prefix x;'
            " container 乙 { module 丙 { } } }\n"
        ),
        "input-with-argument.yang": (
            'module 甲 { namespace "urn:x"; prefix x;'
            " rpc 乙 { input 丙 { leaf 丁 { type string; } } } }\n"
        ),
        "leaf-no-argument.yang": (
            'module 甲 { namespace "urn:x"; prefix x; container 乙 { leaf; } }\n'
        ),
        "trailing.yang": _MODULE + "多余\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.yang")
    (folder / "3.yang").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_yang_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.yang")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.yang")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_yang_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "order.yang")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "YANG .yang" in usage_text("0.0.0")

    bad = tmp_path / "bad.yang"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "YANG 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个YANG" in decision.stderr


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


def test_text_dialog_yang_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "order.yang")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.YANG")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
