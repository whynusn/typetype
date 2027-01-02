"""ASN.1 抽象语法记法导入（ADR-1004）。

盘点：建模/语义侧已认 OWL（ADR-985）、
Turtle（ADR-986）、JSON-LD（ADR-987）、
N-Triples/N-Quads（ADR-988）、TriG
（ADR-989）、SPARQL（ADR-990）、GraphQL
（ADR-991）、Protobuf（ADR-992）、Thrift
（ADR-993）、Cap'n Proto（ADR-994）、
FlatBuffers（ADR-995）、Avro（ADR-996）、
XML Schema（ADR-998）、RELAX NG XML 形
（ADR-999）、Schematron（ADR-1000）、DTD
（ADR-1001）、RELAX NG 紧凑语法（ADR-1002）
与 YANG（ADR-1003），唯 ASN.1 .asn/.asn1
全路不认——协议模块定义只能在文本编辑器里
逐行看。格式是模块头与 OID、IMPORTS/
EXPORTS、类型/值/对象类赋值，SEQUENCE/
SET/CHOICE 成员、ENUMERATED 枚举与 --
注释是人写的说明。
改：有界解析抽模块与定义成单个纯文本 .txt
进同一缓存与文本预览队列；顶层拖放/粘贴/
命令行/转发、文本对话框、文件夹内成员都
认；语法损坏/没有赋值/没有可抽文字不认，
压缩包内成员不递归。测试数据手写同形结构
（含导入导出/枚举/选择/对象类/GBK 编码）。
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
    "-- 订单模块说明\n"
    "OrderModule { iso(1) member-body(2) 840 }\n"
    "DEFINITIONS AUTOMATIC TAGS ::= BEGIN\n"
    "EXPORTS Order, Status;\n"
    "IMPORTS Currency FROM MoneyModule { iso(1) 2 }\n"
    "        Date FROM TimeModule;\n"
    "Status ::= ENUMERATED { pending(0), paid(1), shipped(2) }\n"
    "Order ::= SEQUENCE {\n"
    "  id UTF8String,\n"
    "  amount INTEGER,\n"
    "  status Status DEFAULT pending,\n"
    "  note UTF8String OPTIONAL,\n"
    "  ...\n"
    "}\n"
    "END\n"
)
_EXPECTED = [
    "订单模块说明",
    "模块 OrderModule",
    "对象标识 iso 1 member-body 2 840",
    "标签方式 AUTOMATIC",
    "导出 Order Status",
    "导入 Currency（来自 MoneyModule）",
    "导入 Date（来自 TimeModule）",
    "类型定义 Status ENUMERATED",
    "枚举 pending 0",
    "枚举 paid 1",
    "枚举 shipped 2",
    "类型定义 Order SEQUENCE",
    "成员 id UTF8String",
    "成员 amount INTEGER",
    "成员 status Status 默认 pending",
    "成员 note UTF8String 可选",
    "扩展标记",
]


def _write_doc(path, document=_MODULE):
    path.write_text(document, encoding="utf-8")
    return path


def test_module_sequence_and_enum(tmp_path):
    path = _write_doc(tmp_path / "order.asn")
    assert _lines(path) == _EXPECTED


def test_asn1_suffix_set_and_choice(tmp_path):
    document = (
        "Demo DEFINITIONS ::= BEGIN\n"
        "Pick ::= CHOICE { byId UTF8String, byCode INTEGER }\n"
        "Bag ::= SET { name UTF8String, count INTEGER OPTIONAL }\n"
        "END\n"
    )
    path = _write_doc(tmp_path / "demo.asn1", document)
    assert _lines(path) == [
        "模块 Demo",
        "类型定义 Pick CHOICE",
        "备选 byId UTF8String",
        "备选 byCode INTEGER",
        "类型定义 Bag SET",
        "成员 name UTF8String",
        "成员 count INTEGER 可选",
    ]


def test_sequence_of_alias_and_nested(tmp_path):
    document = (
        "Demo DEFINITIONS EXPLICIT TAGS ::= BEGIN\n"
        "Item ::= SEQUENCE { name UTF8String, qty INTEGER DEFAULT 1 }\n"
        "Items ::= SEQUENCE OF Item\n"
        "Alias ::= Item\n"
        "Wrap ::= SEQUENCE { inner SEQUENCE { x INTEGER }, y BOOLEAN }\n"
        "END\n"
    )
    path = _write_doc(tmp_path / "demo.asn", document)
    assert _lines(path) == [
        "模块 Demo",
        "标签方式 EXPLICIT",
        "类型定义 Item SEQUENCE",
        "成员 name UTF8String",
        "成员 qty INTEGER 默认 1",
        "类型定义 Items SEQUENCE OF Item",
        "类型定义 Alias Item",
        "类型定义 Wrap SEQUENCE",
        "成员 inner SEQUENCE",
        "成员 x INTEGER",
        "成员 y BOOLEAN",
    ]


def test_value_oid_and_object_class(tmp_path):
    document = (
        "Demo DEFINITIONS ::= BEGIN\n"
        "maxAmount INTEGER ::= 100\n"
        'greeting UTF8String ::= "你好"\n'
        "enabled BOOLEAN ::= TRUE\n"
        "orderOid OBJECT IDENTIFIER ::= { iso(1) 2 3 }\n"
        "ERROR-CLASS OBJECT CLASS ::= { &code INTEGER UNIQUE, &message UTF8String }\n"
        "END\n"
    )
    path = _write_doc(tmp_path / "demo.asn", document)
    assert _lines(path) == [
        "模块 Demo",
        "值 maxAmount INTEGER 100",
        "值 greeting UTF8String 你好",
        "值 enabled BOOLEAN TRUE",
        "对象标识 orderOid iso 1 2 3",
        "对象类 ERROR-CLASS",
        "字段 &code INTEGER UNIQUE",
        "字段 &message UTF8String",
    ]


def test_named_integer_and_components_of(tmp_path):
    document = (
        "Demo DEFINITIONS ::= BEGIN\n"
        "Level ::= INTEGER { low(0), high(10) }\n"
        "Base ::= SEQUENCE { id UTF8String }\n"
        "Ext ::= SEQUENCE { COMPONENTS OF Base, extra INTEGER }\n"
        "END\n"
    )
    path = _write_doc(tmp_path / "demo.asn", document)
    assert _lines(path) == [
        "模块 Demo",
        "类型定义 Level INTEGER",
        "命名值 low 0",
        "命名值 high 10",
        "类型定义 Base SEQUENCE",
        "成员 id UTF8String",
        "类型定义 Ext SEQUENCE",
        "包含组件 Base",
        "成员 extra INTEGER",
    ]


def test_extensibility_and_exports_all(tmp_path):
    document = (
        "Demo DEFINITIONS IMPLICIT TAGS EXTENSIBILITY IMPLIED ::= BEGIN\n"
        "EXPORTS ALL;\n"
        "Name ::= UTF8String\n"
        "END\n"
    )
    path = _write_doc(tmp_path / "demo.asn", document)
    assert _lines(path) == [
        "模块 Demo",
        "标签方式 IMPLICIT",
        "扩展性 隐含",
        "导出 全部",
        "类型定义 Name UTF8String",
    ]


def test_comments_and_string_escapes(tmp_path):
    document = (
        "Demo DEFINITIONS ::= BEGIN -- 头部注释 --\n"
        "-- 独立说明\n"
        'label UTF8String ::= "他说""好"""\n'
        "Name ::= UTF8String -- 尾注\n"
        "END\n"
    )
    path = _write_doc(tmp_path / "demo.asn", document)
    lines = _lines(path)
    assert "头部注释" in lines
    assert "独立说明" in lines
    assert '值 label UTF8String 他说"好"' in lines
    assert "尾注" in lines


def test_gbk_encoded_asn1(tmp_path):
    document = (
        "-- 订单说明\n"
        "Demo DEFINITIONS ::= BEGIN\n"
        'label UTF8String ::= "中文标签"\n'
        "END\n"
    )
    path = tmp_path / "demo.asn"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == ["订单说明", "模块 Demo", "值 label UTF8String 中文标签"]


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.asn": "",
        "plain.asn": "这不是模式",
        "comment-only.asn": "-- 只有说明\n",
        "header-only.asn": "Demo DEFINITIONS ::= BEGIN END\n",
        "no-definitions.asn": "Demo ::= BEGIN Name ::= UTF8String END\n",
        "no-begin.asn": "Demo DEFINITIONS ::= Name ::= UTF8String END\n",
        "no-end.asn": "Demo DEFINITIONS ::= BEGIN Name ::= UTF8String\n",
        "unbalanced.asn": (
            "Demo DEFINITIONS ::= BEGIN Order ::= SEQUENCE { id UTF8String END\n"
        ),
        "unterminated-string.asn": (
            'Demo DEFINITIONS ::= BEGIN label UTF8String ::= "未结束 END\n'
        ),
        "trailing.asn": _MODULE + "多余\n",
        "imports-no-from.asn": (
            "Demo DEFINITIONS ::= BEGIN IMPORTS Currency; Name ::= UTF8String END\n"
        ),
        "junk-statement.asn": (
            "Demo DEFINITIONS ::= BEGIN 这不是赋值 Name ::= UTF8String END\n"
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.asn")
    (folder / "3.asn").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_asn1_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.asn")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.asn")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_asn1_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "order.asn")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "ASN.1 .asn/.asn1" in usage_text("0.0.0")

    bad = tmp_path / "bad.asn1"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "ASN.1 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个ASN.1" in decision.stderr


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


def test_text_dialog_asn1_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "order.asn")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.ASN1")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
