"""DTD 导入（ADR-1001）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）、Cap'n Proto
（ADR-994）、FlatBuffers（ADR-995）、Avro
（ADR-996）、XML Schema（ADR-998）、RELAX NG
（ADR-999）与 Schematron（ADR-1000），唯 DTD
.dtd 全路不认——元素与属性定义只能在文本编辑器
里逐行看。格式是 ELEMENT 内容模型、ATTLIST 属
性类型与默认值、ENTITY 实体、NOTATION 记法，
注释是人写的说明。
改：有界解析抽元素与属性成单个纯文本 .txt 进同
一缓存与文本预览队列；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；声明损坏/未
知声明/没有声明/没有可抽文字不认，压缩包内成
员不递归。测试数据手写同形结构（含注释/枚举/
外部实体/条件段/GBK 编码）。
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


_DTD = (
    "<!-- 订单文档类型 -->\n"
    "<!ELEMENT 订单 (编号, 金额, 备注?)>\n"
    "<!ELEMENT 编号 (#PCDATA)>\n"
    "<!ELEMENT 金额 (#PCDATA)>\n"
    "<!ELEMENT 备注 (#PCDATA)>\n"
    '<!ATTLIST 订单 币种 CDATA #REQUIRED 状态 (草稿|提交) "草稿">\n'
)
_EXPECTED = [
    "订单文档类型",
    "元素 订单 (编号, 金额, 备注?)",
    "元素 编号 (#PCDATA)",
    "元素 金额 (#PCDATA)",
    "元素 备注 (#PCDATA)",
    "属性 订单.币种 CDATA #REQUIRED",
    '属性 订单.状态 (草稿|提交) "草稿"',
]


def _write_doc(path, document=_DTD):
    path.write_text(document, encoding="utf-8")
    return path


def test_element_and_attlist(tmp_path):
    path = _write_doc(tmp_path / "order.dtd")
    assert _lines(path) == _EXPECTED


def test_entity_parameter_and_notation(tmp_path):
    document = (
        '<!ENTITY 版权 "© 2026 示例公司">\n'
        '<!ENTITY % 内容模型 "(#PCDATA)">\n'
        '<!ENTITY 章节 SYSTEM "chapters/one.xml">\n'
        '<!ENTITY 标志 SYSTEM "logo.png" NDATA png>\n'
        '<!NOTATION png SYSTEM "image/png">\n'
        "<!ELEMENT 说明 %内容模型;>\n"
    )
    path = _write_doc(tmp_path / "defs.dtd", document)
    assert _lines(path) == [
        "实体 版权 © 2026 示例公司",
        "参数实体 内容模型 (#PCDATA)",
        "外部实体 章节 SYSTEM one.xml",
        "外部实体 标志 SYSTEM logo.png NDATA png",
        "记法 png SYSTEM image/png",
        "元素 说明 %内容模型;",
    ]


def test_public_id_and_attlist_kinds(tmp_path):
    document = (
        '<!ENTITY 公共 PUBLIC "-//示例//ENTITIES 通用//ZH" "common.ent">\n'
        "<!ELEMENT 图 EMPTY>\n"
        "<!ELEMENT 任意 ANY>\n"
        "<!ATTLIST 图 格式 NOTATION (png|jpg) #IMPLIED"
        " 编号 ID #REQUIRED 引用 IDREFS #IMPLIED"
        ' 版本 CDATA #FIXED "1.0">\n'
    )
    path = _write_doc(tmp_path / "pub.dtd", document)
    assert _lines(path) == [
        "外部实体 公共 PUBLIC -//示例//ENTITIES 通用//ZH common.ent",
        "元素 图 EMPTY",
        "元素 任意 ANY",
        "属性 图.格式 NOTATION (png|jpg) #IMPLIED",
        "属性 图.编号 ID #REQUIRED",
        "属性 图.引用 IDREFS #IMPLIED",
        '属性 图.版本 CDATA #FIXED "1.0"',
    ]


def test_conditional_pi_and_pe_reference(tmp_path):
    document = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "%通用;\n"
        "<![INCLUDE[\n"
        "<!ELEMENT 附录 (#PCDATA)>\n"
        "]]>\n"
        "<![IGNORE[\n"
        "<!ELEMENT 旧附录 (#PCDATA)>\n"
        "]]>\n"
        "<!ELEMENT 正文 (附录*)>\n"
    )
    path = _write_doc(tmp_path / "cond.dtd", document)
    assert _lines(path) == [
        "引用 %通用;",
        "元素 附录 (#PCDATA)",
        "元素 正文 (附录*)",
    ]


def test_gbk_encoded_dtd(tmp_path):
    path = tmp_path / "order.dtd"
    path.write_bytes(_DTD.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.dtd": "",
        "plain.dtd": "这不是定义",
        "comment-only.dtd": "<!-- 只有说明 -->\n",
        "unknown-decl.dtd": "<!DOCTYPE 订单>\n",
        "nameless-element.dtd": "<!ELEMENT (#PCDATA)>\n",
        "model-less.dtd": "<!ELEMENT 订单>\n",
        "unbalanced.dtd": "<!ELEMENT 订单 (编号, 金额>\n",
        "bad-model-token.dtd": "<!ELEMENT 订单 (编号 & 金额)>\n",
        "bad-attr-type.dtd": "<!ATTLIST 订单 币种 货币 #REQUIRED>\n",
        "bad-attr-default.dtd": "<!ATTLIST 订单 币种 CDATA 必填>\n",
        "unterminated-entity.dtd": '<!ENTITY 版权 "示例>\n',
        "unterminated-comment.dtd": "<!-- 说明\n<!ELEMENT 订单 ANY>\n",
        "unterminated-include.dtd": "<![INCLUDE[<!ELEMENT 订单 ANY>\n",
        "trailing.dtd": _DTD + "多余",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.dtd")
    (folder / "3.dtd").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_dtd_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.dtd")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.dtd")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_dtd_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "order.dtd")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "DTD .dtd" in usage_text("0.0.0")

    bad = tmp_path / "bad.dtd"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "DTD 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个DTD" in decision.stderr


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


def test_text_dialog_dtd_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "order.dtd")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.DTD")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
