"""TriG 导入（ADR-989）。

盘点：建模/语义侧已认 PlantUML/Mermaid/D2 图（ADR-976
至 ADR-978）、OMG 三件套 BPMN/DMN/CMMN（ADR-979 至
ADR-981）、ArchiMate 架构模型（ADR-982）、UML XMI
模型（ADR-983）、EMF Ecore 元模型（ADR-984）、OWL
本体（ADR-985）、Turtle RDF（ADR-986）、JSON-LD
（ADR-987）与 N-Triples/N-Quads（ADR-988），唯 W3C
TriG .trig 全路不认——RDF 数据集的命名图块形只能在
文本编辑器里逐行看。格式是 Turtle 超集：顶层三元组
之外多图块三形（GRAPH 图名 { … }、图名 { … }、裸
{ … } 默认图），块内仍是 Turtle 三元组。改：复用
Turtle 解析机器有界抽主体与关系、按图分段成单个纯
文本 .txt 进同一缓存与文本预览队列；顶层拖放/粘贴/
命令行/转发、文本对话框、文件夹内成员都认；句法损
坏/没有三元组/没有可抽文字不认，压缩包内成员不递
归。测试数据手写同形结构（含图块三形/限制/集合/
等价/不交/逆属性/GBK 编码）。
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


_PREFIXES = (
    "@prefix ex: <http://example/order#> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
)
_MODEL = (
    _PREFIXES + "<> a owl:Ontology ;\n"
    '  rdfs:label "订单本体" ;\n'
    "  owl:imports <http://example/base> .\n"
    "GRAPH ex:账本 {\n"
    "  ex:订单 a owl:Class ;\n"
    '    rdfs:label "销售订单"@zh ;\n'
    '    rdfs:comment """客户下单后\n生成""" ;\n'
    '    owl:versionInfo "1.0" ;\n'
    "    rdfs:subClassOf ex:命名元素,\n"
    "      [ a owl:Restriction ;\n"
    "        owl:onProperty ex:明细 ;\n"
    "        owl:someValuesFrom ex:订单明细 ] ;\n"
    "    owl:equivalentClass ex:采购单 ;\n"
    "    owl:disjointWith ex:退货单 .\n"
    "  ex:明细 a owl:ObjectProperty ;\n"
    "    rdfs:domain ex:订单 ;\n"
    "    rdfs:range ex:订单明细 ;\n"
    "    owl:inverseOf ex:所属订单 .\n"
    "  ex:状态集合 owl:unionOf ( ex:待支付 ex:已完成 ) .\n"
    "  ex:订单一 a ex:订单 ;\n"
    "    ex:金额 99.5 ;\n"
    "    ex:已支付 true .\n"
    "}\n"
)
_EXPECTED = [
    "订单本体",
    "导入 base",
    "账本",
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


def test_trig_subjects_and_relations(tmp_path):
    # 本体头/导入在默认图，类
    # /标签/注释/父类/限制/等
    # 价/不交/属性定义域值域/
    # 逆属性/集合/个体断言在命
    # 名图内逐行出，图名作段
    # 头，版本字段不进正文。
    path = _write_model(tmp_path / "order.trig")
    assert _lines(path) == _EXPECTED


def test_graph_forms_and_default_segments(tmp_path):
    # 图块三形（GRAPH 图名、
    # 图名、裸块默认图）+ 顶层
    # 三元组：命名图出图名行，
    # 默认图与空白节点图名不
    # 带段头，同主体跨图各出
    # 一段。
    document = (
        _PREFIXES + "ex:订单一 ex:金额 10 .\n"
        "GRAPH ex:账本甲 { ex:订单一 ex:金额 20 . ex:订单二 ex:金额 30 . }\n"
        "ex:账本乙 { ex:订单一 ex:金额 40 . }\n"
        "{ ex:订单三 ex:金额 50 . }\n"
        "_:g1 { ex:订单四 ex:金额 60 . }\n"
        "GRAPH <http://example/order#账本丙> { ex:订单五 ex:金额 70 . }\n"
        "GRAPH _:g2 { ex:订单六 ex:金额 80 . }\n"
    )
    path = _write_model(tmp_path / "ledger.trig", document)
    assert _lines(path) == [
        "订单一",
        "订单一 金额 10",
        "账本甲",
        "订单一",
        "订单一 金额 20",
        "订单二",
        "订单二 金额 30",
        "账本乙",
        "订单一",
        "订单一 金额 40",
        "订单三",
        "订单三 金额 50",
        "订单四",
        "订单四 金额 60",
        "账本丙",
        "订单五",
        "订单五 金额 70",
        "订单六",
        "订单六 金额 80",
    ]


def test_graph_keyword_case_and_optional_dots(tmp_path):
    # GRAPH 大小写宽容；块内
    # 末句可省句点、块后句点
    # 可有可无；空图块合法但
    # 不出段头；同图同主体跨
    # 块合并。
    document = (
        _PREFIXES + "graph ex:账本 { ex:甲 ex:乙 ex:丙 }\n"
        "GrApH ex:账本 { ex:甲 ex:丁 ex:戊 . }.\n"
        "ex:空图 {}\n"
        "{ ex:己 ex:庚 ex:辛 }\n"
    )
    path = _write_model(tmp_path / "case.trig", document)
    assert _lines(path) == [
        "账本",
        "甲",
        "甲 乙 丙",
        "甲 丁 戊",
        "己",
        "己 庚 辛",
    ]


def test_gbk_encoded_model(tmp_path):
    # 中文工具常见 GBK 编码，
    # 走 decode_local_text 单点。
    path = tmp_path / "order.trig"
    path.write_bytes(_MODEL.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 只有前缀/空图块、图块未
    # 闭合、GRAPH 缺图名/缺
    # {、块内坏三元组/指令、
    # 顶层多余 }、没有可抽文
    # 字整份拒绝。
    cases = {
        "prefix-only.trig": _PREFIXES,
        "empty-graph.trig": _PREFIXES + "ex:账本 {}\n",
        "unclosed.trig": _PREFIXES + "ex:账本 { ex:甲 ex:乙 ex:丙 .\n",
        "graph-no-label.trig": _PREFIXES + "GRAPH { ex:甲 ex:乙 ex:丙 . }\n",
        "graph-no-brace.trig": _PREFIXES + "GRAPH ex:账本 ex:甲 ex:乙 ex:丙 .\n",
        "bad-in-block.trig": _PREFIXES + "ex:账本 { ex:甲 ex:乙 }\n",
        "directive-in-block.trig": (
            _PREFIXES + "ex:账本 { @prefix ex: <http://example/> . }\n"
        ),
        "extra-close.trig": _PREFIXES + "ex:甲 ex:乙 ex:丙 . }\n",
        "nested-block.trig": (
            _PREFIXES + "ex:账本 { ex:内图 { ex:甲 ex:乙 ex:丙 . } }\n"
        ),
        "no-text.trig": _PREFIXES + "ex:账本 { _:b1 _:b2 _:b3 . }\n",
        "empty.trig": "",
        "plain.trig": "这不是三元组\n",
    }
    for name, document in cases.items():
        path = _write_model(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_ttl_graph_block_rejected(tmp_path):
    # .ttl 里出现图块三形任一
    # 都整份拒绝，不按 TriG
    # 冒认。
    cases = {
        "graph.ttl": _PREFIXES + "GRAPH ex:账本 { ex:甲 ex:乙 ex:丙 . }\n",
        "label.ttl": _PREFIXES + "ex:账本 { ex:甲 ex:乙 ex:丙 . }\n",
        "bare.ttl": _PREFIXES + "{ ex:甲 ex:乙 ex:丙 . }\n",
    }
    for name, document in cases.items():
        path = _write_model(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_model(folder / "2.trig")
    (folder / "3.trig").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_trig_inside_archive_not_recursive(tmp_path):
    inner = _write_model(tmp_path / "a.trig")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.trig")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_trig_accepted_bad_and_cap(tmp_path):
    path = _write_model(tmp_path / "order.trig")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TriG .trig" in usage_text("0.0.0")

    bad = tmp_path / "bad.trig"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TriG 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TriG" in decision.stderr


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


def test_text_dialog_trig_expands_and_filter_lists_it(tmp_path):
    path = _write_model(tmp_path / "order.trig")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_trig(tmp_path):
    path = _write_model(tmp_path / "order.trig")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_uppercase_suffix_and_blank_subject(tmp_path):
    # 后缀大小写不敏感；图块
    # 内空白节点主体出标签与
    # 关系行。
    document = _PREFIXES + 'ex:账本 { [ rdfs:label "张三丰" ; ex:师父 ex:郭襄 ] }\n'
    path = _write_model(tmp_path / "UPPER.TRIG", document)
    assert _lines(path) == ["账本", "张三丰", "师父 郭襄"]


def test_same_subject_merged_within_graph(tmp_path):
    # 同图同主体多句合并：主
    # 体名只出一行，父属性箭
    # 头与 sameAs 等号行按序。
    document = (
        "@prefix ex: <http://example/family#> .\n"
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
        "ex:家谱 { ex:父亲 rdfs:subPropertyOf ex:父母 . }\n"
        "ex:家谱 { ex:父亲 owl:sameAs ex:爸爸 . }\n"
    )
    path = _write_model(tmp_path / "family.trig", document)
    assert _lines(path) == ["家谱", "父亲", "父亲 → 父母", "父亲 = 爸爸"]
