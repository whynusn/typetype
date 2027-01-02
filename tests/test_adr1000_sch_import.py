"""Schematron 导入（ADR-1000）。

盘点：建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）、Cap'n Proto
（ADR-994）、FlatBuffers（ADR-995）、Avro
（ADR-996）、XML Schema（ADR-998）与 RELAX NG
（ADR-999），唯 Schematron .sch 全路不认——校验
规则文件只能在文本编辑器里逐行看。格式是 XML 形
schema/pattern/rule 校验规则、assert/report 条件
与提示消息，title/p 是人写的说明。
改：有界解析抽规则与断言成单个纯文本 .txt 进同
一缓存与文本预览队列；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；XML 损坏/根
不是 schema/没有规则/没有可抽文字不认，压缩包
内成员不递归。测试数据手写同形结构（含说明/命
名空间/断言占位/阶段/诊断/GBK 编码声明）。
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
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<schema xmlns="http://purl.oclc.org/dsdl/schematron">\n'
    "  <title>订单校验</title>\n"
    '  <ns prefix="ord" uri="订单.服务"/>\n'
    '  <pattern name="金额规则">\n'
    '    <rule context="ord:订单">\n'
    '      <assert test="ord:金额 &gt; 0">金额必须为正，当前 '
    '<value-of select="ord:金额"/></assert>\n'
    '      <assert test="ord:币种">币种必填</assert>\n'
    "    </rule>\n"
    "  </pattern>\n"
    "</schema>\n"
)
_EXPECTED = [
    "订单校验",
    "命名空间 ord 订单.服务",
    "模式 金额规则",
    "规则 ord:订单",
    "断言 ord:金额 > 0 金额必须为正，当前 {ord:金额}",
    "断言 ord:币种 币种必填",
]


def _write_doc(path, document=_SCHEMA):
    path.write_text(document, encoding="utf-8")
    return path


def test_pattern_rule_and_assert(tmp_path):
    path = _write_doc(tmp_path / "order.sch")
    assert _lines(path) == _EXPECTED


def test_report_let_and_extends(tmp_path):
    document = (
        '<schema xmlns="http://purl.oclc.org/dsdl/schematron">'
        "<p>明细校验说明</p>"
        '<let name="上限" value="100"/>'
        '<pattern id="明细"><rule context="明细">'
        '<extends rule="通用"/>'
        '<report test="数量 &gt; $上限">数量超上限</report>'
        "</rule>"
        '<rule id="通用" abstract="true">'
        '<assert test="编号">编号必填</assert>'
        "</rule></pattern></schema>"
    )
    path = _write_doc(tmp_path / "detail.sch", document)
    assert _lines(path) == [
        "明细校验说明",
        "变量 上限 100",
        "模式 明细",
        "规则 明细",
        "扩展 通用",
        "报告 数量 > $上限 数量超上限",
        "规则 通用 抽象",
        "断言 编号 编号必填",
    ]


def test_phase_diagnostics_and_include(tmp_path):
    document = (
        '<schema xmlns="http://purl.oclc.org/dsdl/schematron">'
        '<include href="common.sch"/>'
        '<phase id="提交"><active pattern="金额规则"/></phase>'
        '<pattern name="金额规则"><rule context="订单">'
        '<assert test="金额" diagnostics="金额诊断">金额必填</assert>'
        "</rule></pattern>"
        "<diagnostics>"
        '<diagnostic id="金额诊断">金额缺失时提示补填</diagnostic>'
        "</diagnostics></schema>"
    )
    path = _write_doc(tmp_path / "svc.sch", document)
    assert _lines(path) == [
        "包含 common.sch",
        "阶段 提交",
        "启用 金额规则",
        "模式 金额规则",
        "规则 订单",
        "断言 金额 诊断 金额诊断 金额必填",
        "诊断 金额诊断 金额缺失时提示补填",
    ]


def test_abstract_pattern_and_param(tmp_path):
    document = (
        '<schema xmlns="http://purl.oclc.org/dsdl/schematron">'
        '<pattern id="必填模板" abstract="true">'
        '<param name="字段"/>'
        '<rule context="$字段"><assert test=".">'
        "<name/> 不得为空</assert></rule></pattern>"
        '<pattern is-a="必填模板"><param name="字段" value="编号"/></pattern>'
        '<pattern name="落地"><rule context="订单">'
        '<assert test="编号">编号必填</assert></rule></pattern>'
        "</schema>"
    )
    path = _write_doc(tmp_path / "tpl.sch", document)
    assert _lines(path) == [
        "模式 必填模板 抽象",
        "参数 字段",
        "规则 $字段",
        "断言 . {name} 不得为空",
        "模式 实例化 必填模板",
        "参数 字段 编号",
        "模式 落地",
        "规则 订单",
        "断言 编号 编号必填",
    ]


def test_gbk_declared_schema(tmp_path):
    document = _SCHEMA.replace('encoding="UTF-8"', 'encoding="GBK"')
    path = tmp_path / "order.sch"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.sch": "",
        "plain.sch": "这不是模式",
        "wrong-root.sch": "<html><body>正文</body></html>",
        "no-rules.sch": (
            '<schema xmlns="http://purl.oclc.org/dsdl/schematron">'
            "<title>只有说明</title></schema>"
        ),
        "include-only.sch": (
            '<schema xmlns="http://purl.oclc.org/dsdl/schematron">'
            '<include href="common.sch"/></schema>'
        ),
        "contextless-rule.sch": (
            '<schema xmlns="http://purl.oclc.org/dsdl/schematron">'
            '<pattern name="甲"><rule>'
            '<assert test="乙">乙必填</assert></rule></pattern></schema>'
        ),
        "testless-assert.sch": (
            '<schema xmlns="http://purl.oclc.org/dsdl/schematron">'
            '<pattern name="甲"><rule context="乙">'
            "<assert>乙必填</assert></rule></pattern></schema>"
        ),
        "nameless-ns.sch": (
            '<schema xmlns="http://purl.oclc.org/dsdl/schematron">'
            '<ns uri="订单.服务"/>'
            '<pattern name="甲"><rule context="乙">'
            '<assert test="丙">丙必填</assert></rule></pattern></schema>'
        ),
        "unknown-child.sch": (
            '<schema xmlns="http://purl.oclc.org/dsdl/schematron"><whatever/></schema>'
        ),
        "entity.sch": (
            '<!DOCTYPE schema [<!ENTITY x "膨胀">]>'
            '<schema xmlns="http://purl.oclc.org/dsdl/schematron">'
            '<pattern name="甲"><rule context="乙">'
            '<assert test="丙">丙必填</assert></rule></pattern></schema>'
        ),
        "trailing.sch": _SCHEMA + "多余",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.sch")
    (folder / "3.sch").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_sch_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.sch")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.sch")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_sch_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "order.sch")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Schematron .sch" in usage_text("0.0.0")

    bad = tmp_path / "bad.sch"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Schematron 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Schematron" in decision.stderr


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


def test_text_dialog_sch_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "order.sch")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["order.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.SCH")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED


def test_adr_index_handles_four_digit_numbers():
    # ADR-1000：编号跨四位数，索引脚本须按数值排序（字典序会把
    # 1000 排到 100 之后、连续性断言误报）。
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, "scripts/regen_adr_index.py", "--check"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    # 上限随 ADR 续号增长，只断言已跨四位数（ADR-1001 起不再钉死）。
    head = proc.stdout.splitlines()[0]
    parsed = int(head.split(":", 1)[1].split("(", 1)[0])
    assert parsed >= 1000
    assert f"(001..{parsed})" in head
