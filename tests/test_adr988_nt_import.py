"""N-Triples/N-Quads 导入（ADR-988）。

盘点：建模/语义侧已认 PlantUML/Mermaid/D2 图（ADR-976
至 ADR-978）、OMG 三件套 BPMN/DMN/CMMN（ADR-979 至
ADR-981）、ArchiMate 架构模型（ADR-982）、UML XMI
模型（ADR-983）、EMF Ecore 元模型（ADR-984）、OWL
本体（ADR-985）、Turtle RDF（ADR-986）与 JSON-LD
（ADR-987），唯 W3C N-Triples .nt / N-Quads .nq
全路不认——RDF 数据集转储/交换的逐行形只能在文本
编辑器里逐行看。格式逐行一条主谓宾三元组（.nq 多
一列图名），词元只有 <IRI>、_:空白节点、"字面量"
（可带语言/类型）。改：有界解析抽主体与关系成单
个纯文本 .txt 进同一缓存与文本预览队列；顶层拖放/
粘贴/命令行/转发、文本对话框、文件夹内成员都认；
句法损坏/没有三元组/没有可抽文字不认，压缩包内
成员不递归。测试数据手写同形结构（含限制/集合链/
等价/不交/逆属性/个体断言/图分段/GBK 编码）。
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


_EX = "http://example/order#"
_RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
_RDFS = "http://www.w3.org/2000/01/rdf-schema#"
_OWL = "http://www.w3.org/2002/07/owl#"
_MODEL = (
    "# 订单本体转储\n"
    f"<http://example/order> <{_RDF}type> <{_OWL}Ontology> .\n"
    f'<http://example/order> <{_RDFS}label> "订单本体"@zh .\n'
    f"<http://example/order> <{_OWL}imports> <http://example/base> .\n"
    f"<{_EX}订单> <{_RDF}type> <{_OWL}Class> .\n"
    f'<{_EX}订单> <{_RDFS}label> "销售订单"@zh .\n'
    f'<{_EX}订单> <{_RDFS}comment> "客户下单后\\n生成" .\n'
    f"<{_EX}订单> <{_RDFS}subClassOf> <{_EX}命名元素> .\n"
    f"<{_EX}订单> <{_RDFS}subClassOf> _:r1 .\n"
    f"_:r1 <{_RDF}type> <{_OWL}Restriction> .\n"
    f"_:r1 <{_OWL}onProperty> <{_EX}明细> .\n"
    f"_:r1 <{_OWL}someValuesFrom> <{_EX}订单明细> .\n"
    f"<{_EX}订单> <{_OWL}equivalentClass> <{_EX}采购单> .\n"
    f"<{_EX}订单> <{_OWL}disjointWith> <{_EX}退货单> .\n"
    f"<{_EX}明细> <{_RDF}type> <{_OWL}ObjectProperty> .\n"
    f"<{_EX}明细> <{_RDFS}domain> <{_EX}订单> .\n"
    f"<{_EX}明细> <{_RDFS}range> <{_EX}订单明细> .\n"
    f"<{_EX}明细> <{_OWL}inverseOf> <{_EX}所属订单> .\n"
    f"<{_EX}状态集合> <{_OWL}unionOf> _:l1 .\n"
    f"_:l1 <{_RDF}first> <{_EX}待支付> .\n"
    f"_:l1 <{_RDF}rest> _:l2 .\n"
    f"_:l2 <{_RDF}first> <{_EX}已完成> .\n"
    f"_:l2 <{_RDF}rest> <{_RDF}nil> .\n"
    f"<{_EX}订单一> <{_RDF}type> <{_EX}订单> .\n"
    f'<{_EX}订单一> <{_EX}金额> "99.5"^^'
    "<http://www.w3.org/2001/XMLSchema#decimal> .\n"
    f'<{_EX}订单一> <{_EX}已支付> "true"^^'
    "<http://www.w3.org/2001/XMLSchema#boolean> .\n"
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


def test_nt_subjects_and_relations(tmp_path):
    # 本体头/导入/类/标签/注释
    # /父类/限制/等价/不交/属
    # 性定义域值域/逆属性/集合
    # 链/个体与断言逐行出，被
    # 引用的空白节点不另占行。
    path = _write_model(tmp_path / "order.nt")
    assert _lines(path) == _EXPECTED


def test_nq_graph_segments(tmp_path):
    # .nq 按图分段：图名行后
    # 是该图主体，默认图主体
    # 不带段头，同主体跨图各
    # 出一段。
    document = (
        f'<{_EX}订单一> <{_EX}金额> "10" <{_EX}账本甲> .\n'
        f'<{_EX}订单一> <{_EX}金额> "20" <{_EX}账本乙> .\n'
        f'<{_EX}订单二> <{_EX}金额> "30" .\n'
    )
    path = _write_model(tmp_path / "ledger.nq", document)
    assert _lines(path) == [
        "账本甲",
        "订单一",
        "订单一 金额 10",
        "账本乙",
        "订单一",
        "订单一 金额 20",
        "订单二",
        "订单二 金额 30",
    ]


def test_percent_encoded_and_cardinality_restriction(tmp_path):
    # IRI 百分号编码解回中文名，
    # 基数限制出「至少 N」，
    # 字面量 \\u 转义还原。
    document = (
        f"<{_EX}%E8%AE%A2%E5%8D%95> <{_RDFS}subClassOf> _:r1 .\n"
        f"_:r1 <{_OWL}onProperty> <{_EX}明细> .\n"
        f'_:r1 <{_OWL}minCardinality> "1"^^'
        "<http://www.w3.org/2001/XMLSchema#nonNegativeInteger> .\n"
        f'<{_EX}订单> <{_RDFS}label> "\\u8ba2\\u5355\\u672c" .\n'
    )
    path = _write_model(tmp_path / "enc.nt", document)
    assert _lines(path) == ["订单", "订单 → 明细（至少 1）", "订单", "订单本"]


def test_gbk_encoded_model(tmp_path):
    # 中文工具常见 GBK 编码，
    # 走 decode_local_text 单点。
    path = tmp_path / "order.nt"
    path.write_bytes(_MODEL.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 只有注释、句法损坏（缺句
    # 点/谓词非 IRI/字面量作主
    # 体/.nt 带图名/.nq 五词元/
    # 未闭合字面量）、无名空白
    # 节点无文字整份拒绝。
    cases = {
        "comment-only.nt": "# 只有注释\n\n",
        "no-dot.nt": f"<{_EX}甲> <{_EX}乙> <{_EX}丙>\n",
        "bad-predicate.nt": f"<{_EX}甲> _:p <{_EX}丙> .\n",
        "literal-subject.nt": f'"甲" <{_EX}乙> <{_EX}丙> .\n',
        "graph-in-nt.nt": f"<{_EX}甲> <{_EX}乙> <{_EX}丙> <{_EX}图> .\n",
        "five-terms.nq": (f"<{_EX}甲> <{_EX}乙> <{_EX}丙> <{_EX}图> <{_EX}余> .\n"),
        "unclosed.nt": f'<{_EX}甲> <{_RDFS}label> "未闭合 .\n',
        "no-text.nt": f"_:b1 <{_EX}乙> _:b2 .\n",
        "empty.nt": "",
        "plain.nt": "这不是三元组\n",
    }
    for name, document in cases.items():
        path = _write_model(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_model(folder / "2.nt")
    (folder / "3.nt").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_nt_inside_archive_not_recursive(tmp_path):
    inner = _write_model(tmp_path / "a.nt")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.nt")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_nt_accepted_bad_and_cap(tmp_path):
    path = _write_model(tmp_path / "order.nt")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "N-Triples/N-Quads .nt/.nq" in usage_text("0.0.0")

    bad = tmp_path / "bad.nq"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "N-Triples/N-Quads 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个N-Triples/N-Quads" in decision.stderr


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


def test_text_dialog_nt_expands_and_filter_lists_it(tmp_path):
    path = _write_model(tmp_path / "order.nq", _MODEL)
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_nt(tmp_path):
    path = _write_model(tmp_path / "order.nt")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_uppercase_suffix_and_blank_subject(tmp_path):
    # 后缀大小写不敏感；未被引
    # 用的空白节点主体出标签与
    # 关系行。
    document = f'_:b1 <{_RDFS}label> "张三丰" .\n_:b1 <{_EX}师父> <{_EX}郭襄> .\n'
    path = _write_model(tmp_path / "UPPER.NT", document)
    assert _lines(path) == ["张三丰", "师父 郭襄"]


def test_same_subject_merged(tmp_path):
    # 同主体多行合并：主体名
    # 只出一行，关系按行序。
    document = (
        f"<{_EX}父亲> <{_RDFS}subPropertyOf> <{_EX}父母> .\n"
        f"<{_EX}父亲> <{_OWL}sameAs> <{_EX}爸爸> .\n"
    )
    path = _write_model(tmp_path / "family.nt", document)
    assert _lines(path) == ["父亲", "父亲 → 父母", "父亲 = 爸爸"]


def test_list_cycle_and_dangling_blank(tmp_path):
    # 集合链成环不挂死、悬空
    # 空白节点宾语不出假关系。
    document = (
        f"<{_EX}集合> <{_OWL}oneOf> _:l1 .\n"
        f"_:l1 <{_RDF}first> <{_EX}甲> .\n"
        f"_:l1 <{_RDF}rest> _:l1 .\n"
        f"<{_EX}订单> <{_EX}明细> _:missing .\n"
    )
    path = _write_model(tmp_path / "cycle.nt", document)
    assert _lines(path) == ["集合", "集合 = 甲", "订单"]
