"""MathML 数学公式 .mml 导入（ADR-1015）。

盘点：W3C 侧已认 SCXML 状态图
（ADR-1009）、VoiceXML 语音应用
（ADR-1010）、SRGS 语法（ADR-1011）、
SSML 语音合成（ADR-1012）、EMMA
多模态标注（ADR-1013）与 SMIL
多媒体演示（ADR-1014），唯 MathML
数学公式 .mml 全路不认——公式只能
在文本编辑器里逐行看标签。格式是
math 根下 mi/mn/mo 记号、mrow
分组、mfrac/msqrt 分式根式、
msub/msup 上下标与 mtable 表格。
改：有界解析把公式线性化成单个纯
文本 .txt 进同一缓存与文本预览队
列；顶层拖放/粘贴/命令行/转发、文
本对话框、文件夹内成员都认；语法
损坏/没有公式内容不认，压缩包内
成员不递归。测试数据手写同形结构
（含 alttext/表格/标注/GBK 编码）。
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


_DOCUMENT = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<math xmlns="http://www.w3.org/1998/Math/MathML"'
    ' display="block" alttext="求根公式">\n'
    "  <mrow>\n"
    "    <mi>x</mi><mo>=</mo>\n"
    "    <mfrac>\n"
    "      <mrow><mo>-</mo><mi>b</mi><mo>±</mo>"
    "<msqrt><msup><mi>b</mi><mn>2</mn></msup>"
    "<mo>-</mo><mn>4</mn><mi>a</mi><mi>c</mi></msqrt></mrow>\n"
    "      <mrow><mn>2</mn><mi>a</mi></mrow>\n"
    "    </mfrac>\n"
    "  </mrow>\n"
    "</math>\n"
)
_EXPECTED = [
    "数学公式 求根公式 显示 block",
    "x = (- b ± √(b^(2) - 4 a c))/(2 a)",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_fraction_sqrt_sup_and_alttext(tmp_path):
    path = _write_doc(tmp_path / "quadratic.mml")
    assert _lines(path) == _EXPECTED


def test_table_semantics_fenced_no_namespace(tmp_path):
    document = (
        "<math>\n"
        "  <semantics>\n"
        '    <mfenced open="[" close="]" separators=";">'
        "<mi>a</mi><mi>b</mi></mfenced>\n"
        '    <annotation encoding="application/x-tex">'
        "[a;b]</annotation>\n"
        "  </semantics>\n"
        "  <mtable>\n"
        "    <mtr><mtd><mi>x</mi></mtd><mtd><mn>1</mn></mtd></mtr>\n"
        "    <mtr><mtd><mi>y</mi></mtd><mtd><mn>2</mn></mtd></mtr>\n"
        "  </mtable>\n"
        "</math>\n"
    )
    path = _write_doc(tmp_path / "open.mml", document)
    assert _lines(path) == [
        "数学公式",
        "[a; b]",
        "标注 application/x-tex [a;b]",
        "x | 1",
        "y | 2",
    ]


def test_scripts_root_under_over(tmp_path):
    document = (
        '<math xmlns="http://www.w3.org/1998/Math/MathML">\n'
        "  <msubsup><mi>a</mi><mi>i</mi><mn>2</mn></msubsup>\n"
        "  <mroot><mi>x</mi><mn>3</mn></mroot>\n"
        "  <munderover><mo>∑</mo><mrow><mi>i</mi><mo>=</mo>"
        "<mn>1</mn></mrow><mi>n</mi></munderover>\n"
        "  <mtext>其中 n 为项数</mtext>\n"
        "</math>\n"
    )
    path = _write_doc(tmp_path / "sum.mml", document)
    assert _lines(path) == [
        "数学公式",
        "a_(i)^(2)",
        "root[3](x)",
        "∑_(i = 1)^(n)",
        "其中 n 为项数",
    ]


def test_gbk_encoded_mathml(tmp_path):
    document = (
        '<?xml version="1.0" encoding="gbk"?>\n'
        '<math xmlns="http://www.w3.org/1998/Math/MathML"'
        ' alttext="中文公式">\n'
        "  <mrow><mi>速度</mi><mo>=</mo>"
        "<mfrac><mi>路程</mi><mi>时间</mi></mfrac></mrow>\n"
        "</math>\n"
    )
    path = tmp_path / "demo.mml"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "数学公式 中文公式",
        "速度 = (路程)/(时间)",
    ]


def test_bad_shape_and_no_content_rejected(tmp_path):
    head = '<math xmlns="http://www.w3.org/1998/Math/MathML">'
    cases = {
        "empty.mml": "",
        "plain.mml": "这不是数学公式",
        "wrong-root.mml": "<smil/>",
        "wrong-ns.mml": ('<math xmlns="http://example.com/other"><mi>x</mi></math>'),
        "no-content.mml": head + "</math>",
        "bad-display.mml": ('<math display="floating"><mi>x</mi></math>'),
        "frac-one.mml": head + "<mfrac><mi>x</mi></mfrac></math>",
        "frac-three.mml": (
            head + "<mfrac><mi>x</mi><mi>y</mi><mi>z</mi></mfrac></math>"
        ),
        "root-one.mml": head + "<mroot><mi>x</mi></mroot></math>",
        "subsup-two.mml": (head + "<msubsup><mi>a</mi><mi>i</mi></msubsup></math>"),
        "sqrt-empty.mml": head + "<msqrt/></math>",
        "token-empty.mml": head + "<mi/></math>",
        "table-bad-row.mml": (head + "<mtable><mi>x</mi></mtable></math>"),
        "table-empty-cell.mml": (head + "<mtable><mtr><mtd/></mtr></mtable></math>"),
        "semantics-empty.mml": head + "<semantics/></math>",
        "unknown.mml": head + "<frobnicate/></math>",
        "broken.mml": "<math><mi",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.mml")
    (folder / "3.mml").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_mathml_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.mml")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.mml")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_mathml_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "quadratic.mml")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "MathML 数学公式 .mml" in usage_text("0.0.0")

    bad = tmp_path / "bad.mml"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "MathML 数学公式里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个MathML 数学公式" in decision.stderr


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


def test_text_dialog_mathml_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "quadratic.mml")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["quadratic.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.MML")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
