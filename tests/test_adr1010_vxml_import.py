"""VoiceXML 语音应用导入（ADR-1010）。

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
（ADR-1007）、XQuery（ADR-1008）与 SCXML
（ADR-1009），唯 VoiceXML .vxml 全路不
认——语音对话只能在文本编辑器里逐行看。
格式是 vxml 根下的 form/menu 对话、
field/block 表单项、prompt 提示、
grammar 识别语法与可执行内容。改：有界
解析抽对话与提示成单个纯文本 .txt 进同
一缓存与文本预览队列；顶层拖放/粘贴/命
令行/转发、文本对话框、文件夹内成员都
认；语法损坏/没有对话/没有可抽文字不
认，压缩包内成员不递归。测试数据手写同
形结构（含菜单/语法/转接/GBK 编码）。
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
    '<vxml version="2.1" xmlns="http://www.w3.org/2001/vxml">\n'
    '  <var name="title" expr="\'图书\'"/>\n'
    '  <form id="borrow">\n'
    "    <block>\n"
    '      <prompt>欢迎借阅<value expr="title"/>'
    '<audio src="sound/welcome.wav">欢迎</audio></prompt>\n'
    "    </block>\n"
    '    <field name="code" type="digits">\n'
    "      <prompt>请输入编号</prompt>\n"
    '      <grammar mode="dtmf" root="main">\n'
    '        <rule id="main" scope="public">\n'
    "          <one-of>\n"
    "            <item>一</item>\n"
    "            <item>二</item>\n"
    "          </one-of>\n"
    "        </rule>\n"
    "      </grammar>\n"
    "      <filled>\n"
    '        <assign name="done" expr="true"/>\n'
    '        <goto next="#finish"/>\n'
    "      </filled>\n"
    "      <noinput>\n"
    "        <prompt>没有听到，请再说一次</prompt>\n"
    "        <reprompt/>\n"
    "      </noinput>\n"
    "    </field>\n"
    '    <block name="finish">\n'
    "      <prompt>借阅完成</prompt>\n"
    '      <exit namelist="code"/>\n'
    "    </block>\n"
    "  </form>\n"
    "</vxml>\n"
)
_EXPECTED = [
    "语音应用 版本 2.1",
    "变量 title '图书'",
    "表单 borrow",
    "块",
    "提示 欢迎借阅{title}[音频 welcome.wav]欢迎",
    "字段 code digits",
    "提示 请输入编号",
    "语法 dtmf main",
    "规则 main public",
    "择一",
    "项 一",
    "项 二",
    "填好",
    "赋值 done true",
    "跳转 #finish",
    "无输入",
    "提示 没有听到，请再说一次",
    "重播提示",
    "块 finish",
    "提示 借阅完成",
    "退出 code",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_form_field_grammar_filled(tmp_path):
    path = _write_doc(tmp_path / "borrow.vxml")
    assert _lines(path) == _EXPECTED


def test_menu_choice_transfer_subdialog(tmp_path):
    document = (
        '<vxml version="2.1" xmlns="http://www.w3.org/2001/vxml">\n'
        '  <menu id="main">\n'
        "    <prompt>请选择服务</prompt>\n"
        '    <choice dtmf="1" next="#borrow">借书</choice>\n'
        '    <choice dtmf="2" event="help">帮助</choice>\n'
        "  </menu>\n"
        '  <form id="borrow">\n'
        '    <subdialog name="check" src="dialog/check.vxml">\n'
        '      <param name="code" expr="\'42\'"/>\n'
        "      <filled>\n"
        '        <log label="结果" expr="check.ok"/>\n'
        "      </filled>\n"
        "    </subdialog>\n"
        '    <transfer name="desk" dest="tel:+861012345678" bridge="true">\n'
        "      <prompt>正在转接服务台</prompt>\n"
        "    </transfer>\n"
        "    <block>\n"
        '      <submit next="cgi/save.jsp" namelist="code" method="post"/>\n'
        "    </block>\n"
        "  </form>\n"
        "</vxml>\n"
    )
    path = _write_doc(tmp_path / "main.vxml", document)
    assert _lines(path) == [
        "语音应用 版本 2.1",
        "菜单 main",
        "提示 请选择服务",
        "选项 按键 1 借书 到 #borrow",
        "选项 按键 2 帮助 事件 help",
        "表单 borrow",
        "子对话 check check.vxml",
        "参数 code '42'",
        "填好",
        "日志 结果 check.ok",
        "转接 desk 到 tel:+861012345678 true",
        "提示 正在转接服务台",
        "块",
        "提交 save.jsp code post",
    ]


def test_record_option_foreign_no_namespace(tmp_path):
    document = (
        '<vxml version="2.0" xmlns:doc="http://example.com/doc">\n'
        "  <doc:note>留言应用</doc:note>\n"
        '  <property name="timeout" value="5s"/>\n'
        "  <form>\n"
        '    <field name="level">\n'
        "      <prompt>选择等级</prompt>\n"
        '      <option dtmf="1" value="gold">金卡</option>\n'
        '      <option dtmf="2" value="silver">银卡</option>\n'
        "    </field>\n"
        '    <record name="msg" maxtime="30s">\n'
        "      <prompt>请留言</prompt>\n"
        "    </record>\n"
        "    <block>\n"
        "      <if cond=\"level == 'gold'\">\n"
        "        <prompt>金卡专线</prompt>\n"
        "        <else/>\n"
        '        <throw event="error.unsupported"/>\n'
        "      </if>\n"
        '      <foreach array="items" item="it">\n'
        '        <log expr="it"/>\n'
        "      </foreach>\n"
        "      <disconnect/>\n"
        "    </block>\n"
        "  </form>\n"
        "</vxml>\n"
    )
    path = _write_doc(tmp_path / "msg.vxml", document)
    assert _lines(path) == [
        "语音应用 版本 2.0",
        "留言应用",
        "属性 timeout 5s",
        "表单",
        "字段 level",
        "提示 选择等级",
        "选项 按键 1 金卡 = gold",
        "选项 按键 2 银卡 = silver",
        "录音 msg 30s",
        "提示 请留言",
        "块",
        "条件 level == 'gold'",
        "提示 金卡专线",
        "否则",
        "抛出事件 error.unsupported",
        "逐个 items it",
        "日志 it",
        "挂断",
    ]


def test_gbk_encoded_vxml(tmp_path):
    document = (
        '<?xml version="1.0" encoding="gbk"?>\n'
        '<vxml version="2.1" xmlns="http://www.w3.org/2001/vxml">\n'
        '  <form id="main">\n'
        "    <block>\n"
        "      <prompt>中文语音应用</prompt>\n"
        "      <exit/>\n"
        "    </block>\n"
        "  </form>\n"
        "</vxml>\n"
    )
    path = tmp_path / "demo.vxml"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "语音应用 版本 2.1",
        "表单 main",
        "块",
        "提示 中文语音应用",
        "退出",
    ]


def test_bad_shape_and_no_text_rejected(tmp_path):
    head = '<vxml version="2.1" xmlns="http://www.w3.org/2001/vxml">'
    form = "<form><block><prompt>你好</prompt></block></form>"
    cases = {
        "empty.vxml": "",
        "plain.vxml": "这不是语音应用",
        "wrong-root.vxml": "<scxml/>",
        "wrong-ns.vxml": (
            '<vxml version="2.1" xmlns="http://example.com/other">' + form + "</vxml>"
        ),
        "no-version.vxml": (
            '<vxml xmlns="http://www.w3.org/2001/vxml">' + form + "</vxml>"
        ),
        "no-dialog.vxml": head + '<var name="x"/></vxml>',
        "form-no-item.vxml": head + '<form id="a"/></vxml>',
        "menu-no-choice.vxml": (head + "<menu><prompt>请选择</prompt></menu></vxml>"),
        "field-no-name.vxml": (
            head + "<form><field><prompt>编号</prompt></field></form></vxml>"
        ),
        "choice-no-next.vxml": (head + "<menu><choice>借书</choice></menu></vxml>"),
        "goto-no-target.vxml": (head + "<form><block><goto/></block></form></vxml>"),
        "submit-no-next.vxml": (head + "<form><block><submit/></block></form></vxml>"),
        "throw-no-event.vxml": (head + "<form><block><throw/></block></form></vxml>"),
        "if-no-cond.vxml": (
            head
            + "<form><block><if><prompt>好</prompt></if></block></form>"
            + "</vxml>"
        ),
        "grammar-empty.vxml": (
            head + '<form><field name="x"><grammar/></field></form></vxml>'
        ),
        "rule-no-id.vxml": (
            head
            + '<form><field name="x"><grammar><rule>'
            + "<item>一</item></rule></grammar></field></form></vxml>"
        ),
        "property-no-value.vxml": (
            head + '<property name="timeout"/>' + form + "</vxml>"
        ),
        "unknown.vxml": head + "<frobnicate/></vxml>",
        "broken.vxml": "<vxml><form",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.vxml")
    (folder / "3.vxml").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_vxml_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.vxml")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.vxml")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_vxml_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "borrow.vxml")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "VoiceXML .vxml" in usage_text("0.0.0")

    bad = tmp_path / "bad.vxml"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "VoiceXML 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个VoiceXML" in decision.stderr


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


def test_text_dialog_vxml_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "borrow.vxml")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["borrow.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.VXML")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
