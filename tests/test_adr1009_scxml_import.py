"""SCXML 状态图导入（ADR-1009）。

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
（ADR-1007）与 XQuery（ADR-1008），唯
SCXML .scxml 全路不认——状态图只能在文
本编辑器里逐行看。格式是 scxml 根下的
state/parallel/final 状态、transition
转换、datamodel 数据与可执行内容。改：
有界解析抽状态与转换成单个纯文本 .txt
进同一缓存与文本预览队列；顶层拖放/粘
贴/命令行/转发、文本对话框、文件夹内成
员都认；语法损坏/没有状态/没有可抽文字
不认，压缩包内成员不递归。测试数据手写
同形结构（含并行/历史/调用/GBK 编码）。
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
    '<scxml version="1.0" name="catalog" datamodel="ecmascript"'
    ' initial="idle" xmlns="http://www.w3.org/2005/07/scxml">\n'
    "  <datamodel>\n"
    '    <data id="title" expr="\'图书\'"/>\n'
    '    <data id="count">0</data>\n'
    "  </datamodel>\n"
    '  <state id="idle">\n'
    "    <onentry>\n"
    '      <log label="进入" expr="title"/>\n'
    "    </onentry>\n"
    '    <transition event="open" target="reading">\n'
    '      <assign location="count" expr="count + 1"/>\n'
    "    </transition>\n"
    "  </state>\n"
    '  <state id="reading" initial="page">\n'
    '    <state id="page">\n'
    '      <transition event="close" cond="count &gt; 0" target="done"/>\n'
    "    </state>\n"
    '    <history id="last" type="deep">\n'
    '      <transition target="page"/>\n'
    "    </history>\n"
    "  </state>\n"
    '  <final id="done">\n'
    "    <donedata>\n"
    '      <param name="total" expr="count"/>\n'
    "    </donedata>\n"
    "  </final>\n"
    "</scxml>\n"
)
_EXPECTED = [
    "状态图 catalog 版本 1.0 数据模型 ecmascript 初始 idle",
    "数据模型",
    "数据 title '图书'",
    "数据 count",
    "0",
    "状态 idle",
    "进入",
    "日志 进入 title",
    "转换 open 到 reading",
    "赋值 count count + 1",
    "状态 reading 初始 page",
    "状态 page",
    "转换 close count > 0 到 done",
    "历史 last deep",
    "转换 到 page",
    "终态 done",
    "完成数据",
    "参数 total count",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_states_transitions_datamodel(tmp_path):
    path = _write_doc(tmp_path / "catalog.scxml")
    assert _lines(path) == _EXPECTED


def test_parallel_invoke_executable(tmp_path):
    document = (
        '<scxml version="1.0" xmlns="http://www.w3.org/2005/07/scxml">\n'
        '  <parallel id="both">\n'
        '    <state id="left">\n'
        '      <invoke type="scxml" src="child/voice.scxml" id="voice">\n'
        '        <param name="mode" expr="\'fast\'"/>\n'
        "        <finalize>\n"
        '          <assign location="done" expr="true"/>\n'
        "        </finalize>\n"
        "      </invoke>\n"
        '      <transition event="error.execution" target="failed"/>\n'
        "    </state>\n"
        '    <state id="right">\n'
        "      <onexit>\n"
        '        <send event="bye" target="#_parent" delay="1s"/>\n'
        '        <raise event="saved"/>\n'
        "      </onexit>\n"
        '      <transition event="stop" target="failed">\n'
        '        <if cond="ready">\n'
        "          <log expr=\"'就绪'\"/>\n"
        "          <else/>\n"
        '          <cancel sendid="timer"/>\n'
        "        </if>\n"
        '        <foreach array="items" item="it" index="i">\n'
        '          <log expr="it"/>\n'
        "        </foreach>\n"
        "      </transition>\n"
        "    </state>\n"
        "  </parallel>\n"
        '  <final id="failed"/>\n'
        "</scxml>\n"
    )
    path = _write_doc(tmp_path / "both.scxml", document)
    assert _lines(path) == [
        "状态图 版本 1.0",
        "并行状态 both",
        "状态 left",
        "调用 scxml voice.scxml voice",
        "参数 mode 'fast'",
        "定稿",
        "赋值 done true",
        "转换 error.execution 到 failed",
        "状态 right",
        "退出",
        "发送事件 bye #_parent 1s",
        "抛出事件 saved",
        "转换 stop 到 failed",
        "条件 ready",
        "日志 '就绪'",
        "否则",
        "取消发送 timer",
        "逐个 items it i",
        "日志 it",
        "终态 failed",
    ]


def test_initial_script_foreign_no_namespace(tmp_path):
    document = (
        '<scxml version="1.0" xmlns:doc="http://example.com/doc">\n'
        "  <doc:note>借阅状态图</doc:note>\n"
        '  <script src="lib/setup.js"/>\n'
        '  <state id="main">\n'
        "    <initial>\n"
        '      <transition target="idle"/>\n'
        "    </initial>\n"
        '    <state id="idle"/>\n'
        "  </state>\n"
        "</scxml>\n"
    )
    path = _write_doc(tmp_path / "main.scxml", document)
    assert _lines(path) == [
        "状态图 版本 1.0",
        "借阅状态图",
        "脚本 setup.js",
        "状态 main",
        "初始",
        "转换 到 idle",
        "状态 idle",
    ]


def test_gbk_encoded_scxml(tmp_path):
    document = (
        '<?xml version="1.0" encoding="gbk"?>\n'
        '<scxml version="1.0" name="中文状态图"'
        ' xmlns="http://www.w3.org/2005/07/scxml">\n'
        '  <state id="idle">\n'
        '    <transition event="open" target="done"/>\n'
        "  </state>\n"
        '  <final id="done"/>\n'
        "</scxml>\n"
    )
    path = tmp_path / "demo.scxml"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "状态图 中文状态图 版本 1.0",
        "状态 idle",
        "转换 open 到 done",
        "终态 done",
    ]


def test_bad_shape_and_no_text_rejected(tmp_path):
    head = '<scxml version="1.0" xmlns="http://www.w3.org/2005/07/scxml">'
    state = '<state id="a"><transition event="go" target="b"/></state>'
    cases = {
        "empty.scxml": "",
        "plain.scxml": "这不是状态图",
        "wrong-root.scxml": "<schema/>",
        "wrong-ns.scxml": (
            '<scxml version="1.0" xmlns="http://example.com/other">'
            + state
            + "</scxml>"
        ),
        "no-version.scxml": (
            '<scxml xmlns="http://www.w3.org/2005/07/scxml">' + state + "</scxml>"
        ),
        "no-state.scxml": head + '<datamodel><data id="x"/></datamodel></scxml>',
        "empty-transition.scxml": (
            head + '<state id="a"><transition/></state></scxml>'
        ),
        "root-transition.scxml": head + '<transition target="a"/></scxml>',
        "data-no-id.scxml": (
            head + "<datamodel><data/></datamodel>" + state + "</scxml>"
        ),
        "param-no-name.scxml": (
            head
            + '<state id="a"><invoke type="scxml">'
            + '<param expr="1"/></invoke></state></scxml>'
        ),
        "assign-no-location.scxml": (
            head
            + '<state id="a"><onentry><assign expr="1"/></onentry></state>'
            + "</scxml>"
        ),
        "send-no-event.scxml": (
            head
            + '<state id="a"><onentry><send target="#_parent"/></onentry>'
            + "</state></scxml>"
        ),
        "if-no-cond.scxml": (
            head
            + '<state id="a"><transition event="go"><if>'
            + '<log expr="1"/></if></transition></state></scxml>'
        ),
        "foreach-no-item.scxml": (
            head
            + '<state id="a"><transition event="go">'
            + '<foreach array="items"><log expr="1"/></foreach>'
            + "</transition></state></scxml>"
        ),
        "history-no-id.scxml": (head + '<state id="a"><history/></state></scxml>'),
        "unknown.scxml": head + "<frobnicate/></scxml>",
        "broken.scxml": "<scxml><state",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.scxml")
    (folder / "3.scxml").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_scxml_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.scxml")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.scxml")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_scxml_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "catalog.scxml")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SCXML .scxml" in usage_text("0.0.0")

    bad = tmp_path / "bad.scxml"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SCXML 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SCXML" in decision.stderr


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


def test_text_dialog_scxml_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "catalog.scxml")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["catalog.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.SCXML")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
