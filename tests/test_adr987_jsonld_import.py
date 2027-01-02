"""JSON-LD 导入（ADR-987）。

盘点：建模/语义侧已认 PlantUML/Mermaid/D2 图（ADR-976
至 ADR-978）、OMG 三件套 BPMN/DMN/CMMN（ADR-979 至
ADR-981）、ArchiMate 架构模型（ADR-982）、UML XMI
模型（ADR-983）、EMF Ecore 元模型（ADR-984）、OWL
本体（ADR-985）与 Turtle RDF（ADR-986），唯 W3C
JSON-LD .jsonld 全路不认——链接数据/本体词表的
JSON 形只能在文本编辑器里逐行看。格式是 JSON：
@context 词条定义 + @id/@type 节点、@graph 图、
嵌套节点、@list/@set、@value 值对象、@reverse
反向关系。改：有界解析抽主体与关系成单个纯文本
.txt 进同一缓存与文本预览队列；顶层拖放/粘贴/命
令行/转发、文本对话框、文件夹内成员都认；不是
JSON/没有 JSON-LD 标记/没有可抽文字不认，远程
@context 永不联网拉取，压缩包内成员不递归。测
试数据手写同形结构（含限制/@list/等价/不交/逆
属性/个体断言/schema.org 形/反向关系/GBK 编码）。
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


_MODEL = (
    "{\n"
    '  "@context": {\n'
    '    "ex": "http://example/order#",\n'
    '    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",\n'
    '    "owl": "http://www.w3.org/2002/07/owl#",\n'
    '    "label": {"@id": "rdfs:label"}\n'
    "  },\n"
    '  "@graph": [\n'
    '    {"@id": "http://example/order", "@type": "owl:Ontology",\n'
    '     "label": "订单本体",\n'
    '     "owl:imports": {"@id": "http://example/base"}},\n'
    '    {"@id": "ex:订单", "@type": "owl:Class",\n'
    '     "rdfs:label": {"@value": "销售订单", "@language": "zh"},\n'
    '     "rdfs:comment": "客户下单后\\n生成",\n'
    '     "rdfs:subClassOf": [{"@id": "ex:命名元素"},\n'
    '       {"@type": "owl:Restriction",\n'
    '        "owl:onProperty": {"@id": "ex:明细"},\n'
    '        "owl:someValuesFrom": {"@id": "ex:订单明细"}}],\n'
    '     "owl:equivalentClass": {"@id": "ex:采购单"},\n'
    '     "owl:disjointWith": {"@id": "ex:退货单"}},\n'
    '    {"@id": "ex:明细", "@type": "owl:ObjectProperty",\n'
    '     "rdfs:domain": {"@id": "ex:订单"},\n'
    '     "rdfs:range": {"@id": "ex:订单明细"},\n'
    '     "owl:inverseOf": {"@id": "ex:所属订单"}},\n'
    '    {"@id": "ex:状态集合",\n'
    '     "owl:unionOf": {"@list": [{"@id": "ex:待支付"},\n'
    '                               {"@id": "ex:已完成"}]}},\n'
    '    {"@id": "ex:订单一", "@type": "ex:订单",\n'
    '     "ex:金额": 99.5, "ex:已支付": true}\n'
    "  ]\n"
    "}\n"
)
_EXPECTED = [
    "order",
    "订单本体",
    "order → Ontology",
    "导入 base",
    "订单",
    "销售订单",
    "客户下单后",
    "生成",
    "订单 → Class",
    "订单 → 命名元素",
    "订单 → 明细（存在 订单明细）",
    "订单 = 采购单",
    "订单 ≠ 退货单",
    "明细",
    "明细 → ObjectProperty",
    "明细 定义域 订单",
    "明细 值域 订单明细",
    "明细 ↔ 所属订单",
    "状态集合",
    "状态集合 = 待支付、已完成",
    "订单一",
    "订单一 → 订单",
    "订单一 金额 99.5",
    "订单一 已支付 true",
]


def _write_model(path, document=_MODEL):
    path.write_text(document, encoding="utf-8")
    return path


def test_jsonld_subjects_and_relations(tmp_path):
    # 本体头/导入/类/标签/注释
    # /父类/限制/等价/不交/属
    # 性定义域值域/逆属性/@list
    # 集合/个体与断言逐行出。
    path = _write_model(tmp_path / "order.jsonld")
    assert _lines(path) == _EXPECTED


def test_schema_org_remote_context_not_fetched(tmp_path):
    # schema.org 形：远程
    # @context 只作标记、永不
    # 联网拉取，name/description
    # 与嵌套空白节点照常抽。
    document = (
        '{"@context": "https://schema.org", "@type": "Person",'
        ' "name": "张三丰", "description": "武当派创始人",'
        ' "knows": {"@type": "Person", "name": "郭襄"}}'
    )
    path = _write_model(tmp_path / "person.jsonld", document)
    assert _lines(path) == ["张三丰", "武当派创始人", "knows 郭襄"]


def test_reverse_relation(tmp_path):
    # @reverse 反向关系翻回
    # 正向主体行。
    document = (
        '{"@context": {"ex": "http://example/family#",'
        ' "rdfs": "http://www.w3.org/2000/01/rdf-schema#"},'
        ' "@id": "ex:郭襄", "rdfs:label": "郭襄",'
        ' "@reverse": {"ex:师父": [{"@id": "ex:张三丰",'
        ' "rdfs:label": "张三丰"}]}}'
    )
    path = _write_model(tmp_path / "family.jsonld", document)
    assert _lines(path) == ["郭襄", "张三丰", "张三丰 师父 郭襄"]


def test_percent_encoded_and_cardinality_restriction(tmp_path):
    # IRI 百分号编码解回中文名，
    # 基数限制出「至少 N」。
    document = (
        '{"@context": {"ex": "http://example/order#",'
        ' "owl": "http://www.w3.org/2002/07/owl#",'
        ' "rdfs": "http://www.w3.org/2000/01/rdf-schema#"},'
        ' "@id": "http://example/order#%E8%AE%A2%E5%8D%95",'
        ' "rdfs:subClassOf": {"owl:onProperty": {"@id": "ex:明细"},'
        ' "owl:minCardinality": 1}}'
    )
    path = _write_model(tmp_path / "enc.jsonld", document)
    assert _lines(path) == ["订单", "订单 → 明细（至少 1）"]


def test_gbk_encoded_model(tmp_path):
    # 中文工具常见 GBK 编码，
    # 走 decode_local_text 单点。
    path = tmp_path / "order.jsonld"
    path.write_bytes(_MODEL.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 普通 JSON 无标记、只有
    # @context、JSON 损坏、空
    # 白节点无文字、标量列、
    # 只有类型整份拒绝。
    cases = {
        "plain.jsonld": '{"name": "张三丰"}',
        "context-only.jsonld": '{"@context": {"ex": "http://example/"}}',
        "broken.jsonld": "{not json",
        "no-text.jsonld": (
            '{"@context": {"ex": "http://example/"},'
            ' "@id": "_:b1", "ex:乙": {"@id": "_:b2"}}'
        ),
        "scalars.jsonld": "[1, 2, 3]",
        "type-only.jsonld": '{"@type": "owl:Ontology"}',
        "empty.jsonld": "",
    }
    for name, document in cases.items():
        path = _write_model(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_model(folder / "2.jsonld")
    (folder / "3.jsonld").write_text("{bad", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_jsonld_inside_archive_not_recursive(tmp_path):
    inner = _write_model(tmp_path / "a.jsonld")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.jsonld")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_jsonld_accepted_bad_and_cap(tmp_path):
    path = _write_model(tmp_path / "order.jsonld")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "JSON-LD .jsonld" in usage_text("0.0.0")

    bad = tmp_path / "bad.jsonld"
    bad.write_text("{bad", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "JSON-LD 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个JSON-LD" in decision.stderr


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


def test_text_dialog_jsonld_expands_and_filter_lists_it(tmp_path):
    path = _write_model(tmp_path / "order.jsonld")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_jsonld(tmp_path):
    path = _write_model(tmp_path / "order.jsonld")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_uppercase_suffix_and_blank_subject(tmp_path):
    # 后缀大小写不敏感；无
    # @id 主体出标签与关系行。
    document = (
        '{"@context": {"ex": "http://example/family#",'
        ' "rdfs": "http://www.w3.org/2000/01/rdf-schema#"},'
        ' "rdfs:label": "张三丰", "ex:师父": {"@id": "ex:郭襄"}}'
    )
    path = _write_model(tmp_path / "UPPER.JSONLD", document)
    assert _lines(path) == ["张三丰", "师父 郭襄"]


def test_same_id_merged_and_set(tmp_path):
    # 同 @id 多处合并：主体名
    # 只出一行；@set 同列值。
    document = (
        '{"@context": {"ex": "http://example/family#",'
        ' "rdfs": "http://www.w3.org/2000/01/rdf-schema#",'
        ' "owl": "http://www.w3.org/2002/07/owl#"},'
        ' "@graph": [{"@id": "ex:父亲",'
        '   "rdfs:subPropertyOf": {"@id": "ex:父母"}},'
        '  {"@id": "ex:父亲",'
        '   "owl:sameAs": {"@set": [{"@id": "ex:爸爸"}]}}]}'
    )
    path = _write_model(tmp_path / "family.jsonld", document)
    assert _lines(path) == ["父亲", "父亲 → 父母", "父亲 = 爸爸"]
