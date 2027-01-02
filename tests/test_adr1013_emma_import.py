"""EMMA 多模态标注 .emma 导入（ADR-1013）。

盘点：建模/语义侧已认 OWL（ADR-985）、
Turtle（ADR-986）、JSON-LD（ADR-987）、
N-Triples/N-Quads（ADR-988）、TriG
（ADR-989）、SPARQL（ADR-990）、GraphQL
（ADR-991）、Protobuf（ADR-992）、Thrift
（ADR-993）、Cap'n Proto（ADR-994）、
FlatBuffers（ADR-995）、Avro（ADR-996）、
XML Schema（ADR-998）、RELAX NG XML 形
（ADR-999）、Schematron（ADR-1000）、DTD
（ADR-1001）、RELAX NG 紧凑语法（ADR-1002）、
YANG（ADR-1003）、ASN.1（ADR-1004）、WSDL
（ADR-1005）、XSLT（ADR-1006）、XProc
（ADR-1007）、XQuery（ADR-1008）、SCXML
（ADR-1009）、VoiceXML（ADR-1010）、SRGS
语法（ADR-1011）与 SSML 语音合成
（ADR-1012），唯 EMMA 多模态标注
.emma 全路不认——语音/手势解释只能在
文本编辑器里逐行看。格式是 emma 根下
的 interpretation 解释、one-of 择一、
group/sequence 分组/序列、literal 字
面、info 信息与 model 模型，应用语义
在外来命名空间。改：有界解析抽解释与
标注成单个纯文本 .txt 进同一缓存与文
本预览队列；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；语
法损坏/没有解释内容不认，压缩包内成
员不递归。测试数据手写同形结构（含择
一置信度/字面/GBK 编码）。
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
    '<emma:emma version="1.0"'
    ' xmlns:emma="http://www.w3.org/2003/04/emma"'
    ' xmlns:app="http://example.com/app">\n'
    '  <emma:interpretation emma:id="interp1"'
    ' emma:confidence="0.92" emma:mode="voice"'
    ' emma:medium="acoustic" emma:lang="zh-CN"'
    ' emma:start="1000" emma:end="2500"'
    ' emma:tokens="借 三本书">\n'
    "    <app:command>借书</app:command>\n"
    "    <app:count>3</app:count>\n"
    "  </emma:interpretation>\n"
    '  <emma:one-of emma:id="choices">\n'
    '    <emma:interpretation emma:confidence="0.6">'
    "<emma:literal>还书</emma:literal></emma:interpretation>\n"
    '    <emma:interpretation emma:confidence="0.4">'
    "<emma:literal>续借</emma:literal></emma:interpretation>\n"
    "  </emma:one-of>\n"
    "</emma:emma>\n"
)
_EXPECTED = [
    "多模态标注 版本 1.0",
    "解释 interp1 置信度 0.92 模式 voice 媒介 acoustic 语言 zh-CN 开始 1000 结束 2500 词元 借 三本书",
    "借书",
    "3",
    "择一 choices",
    "解释 置信度 0.6",
    "字面 还书",
    "解释 置信度 0.4",
    "字面 续借",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_interpretation_one_of_literal(tmp_path):
    path = _write_doc(tmp_path / "borrow.emma")
    assert _lines(path) == _EXPECTED


def test_group_sequence_info_model_no_namespace(tmp_path):
    document = (
        '<emma version="1.0" xml:lang="zh-CN">\n'
        '  <model id="m1"/>\n'
        '  <group id="g1" source="mic" process="asr">\n'
        "    <sequence>\n"
        '      <interpretation signal="audio/utt1.wav"'
        ' grammar-ref="gram/borrow.grxml">'
        "<literal>打开</literal></interpretation>\n"
        '      <interpretation ref="interp1">'
        "<literal>目录</literal></interpretation>\n"
        "    </sequence>\n"
        "  </group>\n"
        "  <info><note>图书馆终端</note></info>\n"
        "</emma>\n"
    )
    path = _write_doc(tmp_path / "open.emma", document)
    assert _lines(path) == [
        "多模态标注 版本 1.0 语言 zh-CN",
        "模型 m1",
        "分组 g1 来源 mic 处理 asr",
        "序列",
        "解释 信号 utt1.wav 语法 borrow.grxml",
        "字面 打开",
        "解释 引用 interp1",
        "字面 目录",
        "信息",
        "图书馆终端",
    ]


def test_no_input_and_direct_text(tmp_path):
    document = (
        '<emma version="1.0" xmlns="http://www.w3.org/2003/04/emma">\n'
        '  <interpretation no-input="true" confidence="0">'
        "<literal>（无输入）</literal></interpretation>\n"
        "  直接文字\n"
        "</emma>\n"
    )
    path = _write_doc(tmp_path / "silence.emma", document)
    assert _lines(path) == [
        "多模态标注 版本 1.0",
        "解释 置信度 0 无输入 true",
        "字面 （无输入）",
        "直接文字",
    ]


def test_gbk_encoded_emma(tmp_path):
    document = (
        '<?xml version="1.0" encoding="gbk"?>\n'
        '<emma version="1.0" xmlns="http://www.w3.org/2003/04/emma">\n'
        "  <interpretation><literal>中文解释</literal></interpretation>\n"
        "</emma>\n"
    )
    path = tmp_path / "demo.emma"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "多模态标注 版本 1.0",
        "解释",
        "字面 中文解释",
    ]


def test_bad_shape_and_no_content_rejected(tmp_path):
    head = '<emma version="1.0" xmlns="http://www.w3.org/2003/04/emma">'
    cases = {
        "empty.emma": "",
        "plain.emma": "这不是多模态标注",
        "wrong-root.emma": "<speak/>",
        "wrong-ns.emma": (
            '<emma version="1.0" xmlns="http://example.com/other">你好</emma>'
        ),
        "no-version.emma": ('<emma xmlns="http://www.w3.org/2003/04/emma">你好</emma>'),
        "no-content.emma": head + "</emma>",
        "model-only.emma": head + '<model id="m1"/></emma>',
        "interp-empty.emma": head + "<interpretation/></emma>",
        "one-of-empty.emma": head + "<one-of/></emma>",
        "group-empty.emma": head + "<group/></emma>",
        "info-empty.emma": head + "<info/></emma>",
        "bad-confidence.emma": (
            head
            + '<interpretation confidence="high">'
            + "<literal>借</literal></interpretation></emma>"
        ),
        "confidence-over.emma": (
            head
            + '<interpretation confidence="1.5">'
            + "<literal>借</literal></interpretation></emma>"
        ),
        "bad-medium.emma": (
            head
            + '<interpretation medium="smell">'
            + "<literal>借</literal></interpretation></emma>"
        ),
        "bad-boolean.emma": (
            head
            + '<interpretation no-input="yes">'
            + "<literal>借</literal></interpretation></emma>"
        ),
        "literal-empty.emma": (
            head + "<interpretation><literal/></interpretation></emma>"
        ),
        "literal-child.emma": (
            head
            + "<interpretation><literal><one-of/></literal>"
            + "</interpretation></emma>"
        ),
        "unknown.emma": head + "<frobnicate/>你好</emma>",
        "unknown-in-interp.emma": (
            head + "<interpretation><prompt>你好</prompt></interpretation></emma>"
        ),
        "broken.emma": "<emma><interpretation",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.emma")
    (folder / "3.emma").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_emma_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.emma")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.emma")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_emma_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "borrow.emma")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "EMMA 多模态标注 .emma" in usage_text("0.0.0")

    bad = tmp_path / "bad.emma"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "EMMA 多模态标注里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个EMMA 多模态标注" in decision.stderr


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


def test_text_dialog_emma_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "borrow.emma")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["borrow.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.EMMA")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
