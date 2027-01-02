"""SSML 语音合成 .ssml 导入（ADR-1012）。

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
（ADR-1009）、VoiceXML（ADR-1010）与 SRGS
语法（ADR-1011），唯 SSML 语音合成标记
.ssml 全路不认——朗读稿只能在文本编辑
器里逐行看。格式是 speak 根下的 p/s
段落句子、voice 声音、prosody 韵律、
emphasis 强调、say-as 读法、phoneme
发音、sub 替代、break 停顿、audio 音
频、mark 标记与 lexicon 发音词典。改：
有界解析抽朗读文字与标注成单个纯文本
.txt 进同一缓存与文本预览队列；顶层拖
放/粘贴/命令行/转发、文本对话框、文件
夹内成员都认；语法损坏/没有朗读文字不
认，压缩包内成员不递归。测试数据手写
同形结构（含声音韵律/音频说明/GBK 编
码）。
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
    '<speak version="1.1" xml:lang="zh-CN"'
    ' xmlns="http://www.w3.org/2001/10/synthesis">\n'
    '  <meta name="author" content="图书馆"/>\n'
    '  <lexicon uri="dict/pron.pls" type="application/pls+xml"/>\n'
    "  <p>\n"
    "    <s>欢迎来到图书馆</s>\n"
    '    <s>今天是<say-as interpret-as="date" format="ymd">2026-12-26</say-as></s>\n'
    "  </p>\n"
    '  <voice name="Xiaoxiao" gender="female">\n'
    '    <prosody rate="slow" pitch="+10%">请<emphasis level="strong">保持安静</emphasis></prosody>\n'
    '    <break time="500ms"/>\n'
    '    <phoneme alphabet="ipa" ph="tɕjɛ˥˩">借</phoneme>书处在二楼\n'
    "  </voice>\n"
    '  <mark name="end"/>\n'
    "</speak>\n"
)
_EXPECTED = [
    "语音合成 版本 1.1 语言 zh-CN",
    "元信息 author 图书馆",
    "词典 pron.pls application/pls+xml",
    "段落",
    "句子",
    "欢迎来到图书馆",
    "句子",
    "今天是",
    "读法 date ymd",
    "2026-12-26",
    "声音 Xiaoxiao female",
    "韵律 语速 slow 音高 +10%",
    "请",
    "强调 strong",
    "保持安静",
    "停顿 500ms",
    "发音 tɕjɛ˥˩ ipa",
    "借",
    "书处在二楼",
    "标记 end",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_paragraph_voice_prosody_say_as(tmp_path):
    path = _write_doc(tmp_path / "welcome.ssml")
    assert _lines(path) == _EXPECTED


def test_audio_sub_lang_foreign_no_namespace(tmp_path):
    document = (
        '<speak version="1.0" xmlns:doc="http://example.com/doc">\n'
        "  <metadata><doc:note>朗读稿</doc:note></metadata>\n"
        '  <audio src="sound/chime.wav"><desc>提示音</desc>叮咚</audio>\n'
        '  <sub alias="世界卫生组织">WHO</sub>发布报告\n'
        '  <lang xml:lang="en-US"><w>hello</w> world</lang>\n'
        '  <break strength="x-strong"/>\n'
        '  <lookup ref="dict"><token>借书</token></lookup>\n'
        "</speak>\n"
    )
    path = _write_doc(tmp_path / "news.ssml", document)
    assert _lines(path) == [
        "语音合成 版本 1.0",
        "朗读稿",
        "音频 chime.wav",
        "说明 提示音",
        "叮咚",
        "替代 世界卫生组织",
        "WHO",
        "发布报告",
        "语言切换 en-US",
        "词 hello",
        "world",
        "停顿 x-strong",
        "查词 dict",
        "词 借书",
    ]


def test_base_emphasis_default_cardinal(tmp_path):
    document = (
        '<speak version="1.1" base="res/base.ssml"'
        ' xmlns="http://www.w3.org/2001/10/synthesis">\n'
        "  共<emphasis>三</emphasis>本书，"
        '<say-as interpret-as="cardinal">3</say-as>本\n'
        "</speak>\n"
    )
    path = _write_doc(tmp_path / "count.ssml", document)
    assert _lines(path) == [
        "语音合成 版本 1.1 基址 base.ssml",
        "共",
        "强调 moderate",
        "三",
        "本书，",
        "读法 cardinal",
        "3",
        "本",
    ]


def test_gbk_encoded_ssml(tmp_path):
    document = (
        '<?xml version="1.0" encoding="gbk"?>\n'
        '<speak version="1.1" xml:lang="zh-CN"'
        ' xmlns="http://www.w3.org/2001/10/synthesis">\n'
        "  中文朗读稿\n"
        "</speak>\n"
    )
    path = tmp_path / "demo.ssml"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "语音合成 版本 1.1 语言 zh-CN",
        "中文朗读稿",
    ]


def test_bad_shape_and_no_text_rejected(tmp_path):
    head = '<speak version="1.1" xmlns="http://www.w3.org/2001/10/synthesis">'
    cases = {
        "empty.ssml": "",
        "plain.ssml": "这不是语音合成",
        "wrong-root.ssml": "<grammar/>",
        "wrong-ns.ssml": (
            '<speak version="1.1" xmlns="http://example.com/other">你好</speak>'
        ),
        "no-version.ssml": (
            '<speak xmlns="http://www.w3.org/2001/10/synthesis">你好</speak>'
        ),
        "no-text.ssml": head + '<meta name="a" content="b"/></speak>',
        "audio-only.ssml": head + '<audio src="a.wav"/></speak>',
        "p-empty.ssml": head + "<p/></speak>",
        "voice-empty.ssml": head + '<voice name="x"/></speak>',
        "bad-gender.ssml": head + '<voice gender="robot">你好</voice></speak>',
        "bad-emphasis.ssml": (head + '<emphasis level="loud">你好</emphasis></speak>'),
        "bad-break.ssml": head + '你好<break strength="huge"/></speak>',
        "say-as-no-type.ssml": head + "<say-as>3</say-as></speak>",
        "say-as-empty.ssml": (head + '<say-as interpret-as="cardinal"/></speak>'),
        "phoneme-no-ph.ssml": head + "<phoneme>借</phoneme></speak>",
        "sub-no-alias.ssml": head + "<sub>WHO</sub></speak>",
        "audio-no-src.ssml": head + "你好<audio>叮咚</audio></speak>",
        "mark-no-name.ssml": head + "你好<mark/></speak>",
        "lexicon-no-uri.ssml": head + "<lexicon/>你好</speak>",
        "lang-no-lang.ssml": head + "<lang>hello</lang></speak>",
        "lookup-no-ref.ssml": head + "<lookup><token>借</token></lookup></speak>",
        "meta-no-content.ssml": head + '<meta name="author"/>你好</speak>',
        "token-empty.ssml": head + "<token/></speak>",
        "token-child.ssml": head + "<token><emphasis>借</emphasis></token></speak>",
        "break-text.ssml": head + "你好<break>停</break></speak>",
        "unknown.ssml": head + "<frobnicate/>你好</speak>",
        "unknown-in-p.ssml": head + "<p><prompt>你好</prompt></p></speak>",
        "broken.ssml": "<speak><p",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.ssml")
    (folder / "3.ssml").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_ssml_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.ssml")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.ssml")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_ssml_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "welcome.ssml")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SSML 语音合成 .ssml" in usage_text("0.0.0")

    bad = tmp_path / "bad.ssml"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SSML 语音合成里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SSML 语音合成" in decision.stderr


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


def test_text_dialog_ssml_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "welcome.ssml")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["welcome.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.SSML")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
