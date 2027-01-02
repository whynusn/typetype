"""InkML 数字墨迹 .inkml 导入（ADR-1016）。

盘点：W3C 侧已认 SCXML 状态图
（ADR-1009）、VoiceXML 语音应用
（ADR-1010）、SRGS 语法（ADR-1011）、
SSML 语音合成（ADR-1012）、EMMA
多模态标注（ADR-1013）、SMIL
多媒体演示（ADR-1014）与 MathML
数学公式（ADR-1015），唯 InkML
数字墨迹 .inkml 全路不认——手写
标注只能在文本编辑器里逐行看标
签。格式是 ink 根下 definitions
通道定义、trace 笔迹点串、
traceGroup 笔迹组与 annotation
标注。改：有界解析把标注与笔迹
摘要抽成单个纯文本 .txt 进同一
缓存与文本预览队列；顶层拖放/
粘贴/命令行/转发、文本对话框、
文件夹内成员都认；语法损坏/没
有笔迹不认，压缩包内成员不递
归。测试数据手写同形结构（含
通道/笔迹组/标注/GBK 编码）。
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
    '<ink xmlns="http://www.w3.org/2003/InkML">\n'
    '  <annotation type="title">会议手写</annotation>\n'
    "  <definitions>\n"
    '    <context id="ctx1">\n'
    '      <inkSource manufacturer="Wacom" model="Intuos"/>\n'
    '      <traceFormat id="tf1">\n'
    '        <channel name="X" type="decimal" units="mm"/>\n'
    '        <channel name="Y" type="decimal" units="mm"/>\n'
    '        <channel name="F" type="decimal" min="0" max="1"/>\n'
    "      </traceFormat>\n"
    "    </context>\n"
    "  </definitions>\n"
    '  <traceGroup id="word1">\n'
    '    <annotation type="recognition">你好</annotation>\n'
    '    <trace id="t1" type="penDown" duration="120">'
    "10 20 0.5, 12 24 0.8, 15 30 0.2</trace>\n"
    '    <trace id="t2" type="penUp">15 30 0</trace>\n'
    "  </traceGroup>\n"
    "</ink>\n"
)
_EXPECTED = [
    "数字墨迹",
    "标注 title 会议手写",
    "墨源 Wacom Intuos",
    "笔迹格式 tf1",
    "通道 X decimal units=mm",
    "通道 Y decimal units=mm",
    "通道 F decimal min=0 max=1",
    "笔迹组 word1",
    "标注 recognition 你好",
    "笔迹 t1 pendown 时长 120 点数 3 起 (10, 20, 0.5) 止 (15, 30, 0.2)",
    "笔迹 t2 penup 点数 1 起 (15, 30, 0) 止 (15, 30, 0)",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_annotation_channels_and_trace_group(tmp_path):
    path = _write_doc(tmp_path / "notes.inkml")
    assert _lines(path) == _EXPECTED


def test_brush_annotation_xml_no_namespace(tmp_path):
    document = (
        "<ink>\n"
        "  <definitions>\n"
        '    <brush id="pen">\n'
        '      <brushProperty name="width" value="2"/>\n'
        '      <brushProperty name="color" value="black"/>\n'
        "    </brush>\n"
        "  </definitions>\n"
        '  <annotationXML type="recognition">'
        "<word>世界</word></annotationXML>\n"
        "  <trace>0 0, 1 1</trace>\n"
        "</ink>\n"
    )
    path = _write_doc(tmp_path / "open.inkml", document)
    assert _lines(path) == [
        "数字墨迹",
        "画笔 pen",
        "画笔属性 width=2",
        "画笔属性 color=black",
        "标注 recognition 世界",
        "笔迹 点数 2 起 (0, 0) 止 (1, 1)",
    ]


def test_nested_group_and_boolean_channel(tmp_path):
    document = (
        '<ink xmlns="http://www.w3.org/2003/InkML">\n'
        "  <definitions><traceFormat>\n"
        '    <channel name="X" type="integer"/>\n'
        "    <intermittentChannels>"
        '<channel name="S" type="boolean"/>'
        "</intermittentChannels>\n"
        "  </traceFormat></definitions>\n"
        "  <traceGroup><traceGroup>\n"
        "    <annotation>内层</annotation>\n"
        "    <trace>!1 true, 2 false</trace>\n"
        "  </traceGroup></traceGroup>\n"
        "</ink>\n"
    )
    path = _write_doc(tmp_path / "nested.inkml", document)
    assert _lines(path) == [
        "数字墨迹",
        "通道 X integer",
        "通道 S boolean",
        "笔迹组",
        "笔迹组",
        "标注 内层",
        "笔迹 点数 2 起 (1, true) 止 (2, false)",
    ]


def test_gbk_encoded_inkml(tmp_path):
    document = (
        '<?xml version="1.0" encoding="gbk"?>\n'
        '<ink xmlns="http://www.w3.org/2003/InkML">\n'
        '  <annotation type="recognition">中文手写</annotation>\n'
        "  <trace>0 0, 3 4</trace>\n"
        "</ink>\n"
    )
    path = tmp_path / "demo.inkml"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "数字墨迹",
        "标注 recognition 中文手写",
        "笔迹 点数 2 起 (0, 0) 止 (3, 4)",
    ]


def test_bad_shape_and_no_trace_rejected(tmp_path):
    head = '<ink xmlns="http://www.w3.org/2003/InkML">'
    cases = {
        "empty.inkml": "",
        "plain.inkml": "这不是数字墨迹",
        "wrong-root.inkml": "<math/>",
        "wrong-ns.inkml": (
            '<ink xmlns="http://example.com/other"><trace>0 0</trace></ink>'
        ),
        "no-content.inkml": head + "</ink>",
        "annotation-only.inkml": head + "<annotation>只有标注</annotation></ink>",
        "trace-empty.inkml": head + "<trace/></ink>",
        "trace-bad-type.inkml": head + '<trace type="hover">0 0</trace></ink>',
        "trace-bad-duration.inkml": (head + '<trace duration="-1">0 0</trace></ink>'),
        "point-not-number.inkml": head + "<trace>0 x</trace></ink>",
        "point-arity.inkml": head + "<trace>0 0, 1</trace></ink>",
        "channel-no-name.inkml": (
            head
            + "<definitions><traceFormat><channel/></traceFormat></definitions>"
            + "<trace>0 0</trace></ink>"
        ),
        "channel-bad-type.inkml": (
            head
            + '<definitions><traceFormat><channel name="X" type="text"/>'
            + "</traceFormat></definitions><trace>0 0</trace></ink>"
        ),
        "annotation-empty.inkml": (head + "<annotation/><trace>0 0</trace></ink>"),
        "group-empty.inkml": head + "<traceGroup/></ink>",
        "unknown.inkml": head + "<frobnicate/><trace>0 0</trace></ink>",
        "broken.inkml": "<ink><trace",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.inkml")
    (folder / "3.inkml").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_inkml_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.inkml")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.inkml")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_inkml_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "notes.inkml")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "InkML 数字墨迹 .inkml" in usage_text("0.0.0")

    bad = tmp_path / "bad.inkml"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "InkML 数字墨迹里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个InkML 数字墨迹" in decision.stderr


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


def test_text_dialog_inkml_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "notes.inkml")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["notes.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.INKML")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
