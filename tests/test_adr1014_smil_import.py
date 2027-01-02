"""SMIL 多媒体演示 .smil 导入（ADR-1014）。

盘点：W3C 侧已认 SCXML 状态图
（ADR-1009）、VoiceXML 语音应用
（ADR-1010）、SRGS 语法（ADR-1011）、
SSML 语音合成（ADR-1012）与 EMMA
多模态标注（ADR-1013），唯 SMIL
多媒体演示 .smil 全路不认——时序
编排的媒体清单只能在文本编辑器里
逐行看。格式是 smil 根下 head 的
meta/layout/transition 与 body 的
par/seq/excl/switch 时序容器和
audio/video/img/text 等媒体。改：
有界解析抽媒体与时序成单个纯文本
.txt 进同一缓存与文本预览队列；顶
层拖放/粘贴/命令行/转发、文本对话
框、文件夹内成员都认；语法损坏/没
有媒体内容不认，压缩包内成员不递
归。测试数据手写同形结构（含题名/
区域/转场/GBK 编码）。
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
    '<smil xmlns="http://www.w3.org/ns/SMIL" version="3.0">\n'
    "  <head>\n"
    '    <meta name="title" content="借书演示"/>\n'
    '    <meta name="author" content="图书馆"/>\n'
    "    <layout>\n"
    '      <root-layout width="800" height="600"/>\n'
    '      <region id="main" width="640" height="480" left="0" top="0"/>\n'
    "    </layout>\n"
    '    <transition id="fade" type="fade" subtype="crossfade" dur="1s"/>\n'
    "  </head>\n"
    "  <body>\n"
    '    <par id="show" dur="30s">\n'
    '      <seq id="steps">\n'
    '        <audio src="media/intro.mp3" dur="5s" alt="开场白"/>\n'
    '        <img src="media/card.png" region="main" dur="4s" alt="借书卡"/>\n'
    '        <text src="media/note.txt" begin="9s" dur="6s"/>\n'
    "      </seq>\n"
    '      <video src="media/demo.mp4" begin="2s" fill="freeze"/>\n'
    "    </par>\n"
    "  </body>\n"
    "</smil>\n"
)
_EXPECTED = [
    "多媒体演示 借书演示 版本 3.0",
    "元数据 author 图书馆",
    "区域 宽 800 高 600",
    "区域 main 宽 640 高 480 左 0 上 0",
    "转场 fade 类型 fade 子型 crossfade 时长 1s",
    "并行 show 时长 30s",
    "顺序 steps",
    "音频 intro.mp3 时长 5s 开场白",
    "图片 card.png 时长 4s 区域 main 借书卡",
    "文本 note.txt 开始 9s 时长 6s",
    "视频 demo.mp4 开始 2s 填充 freeze",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_par_seq_media_and_head(tmp_path):
    path = _write_doc(tmp_path / "borrow.smil")
    assert _lines(path) == _EXPECTED


def test_switch_excl_link_brush_no_namespace(tmp_path):
    document = (
        "<smil>\n"
        "  <body>\n"
        "    <switch>\n"
        '      <audio src="zh.mp3" systemLanguage="zh"/>\n'
        '      <audio src="en.mp3" systemLanguage="en"/>\n'
        "    </switch>\n"
        "    <excl>\n"
        '      <priorityClass id="main">\n'
        '        <a href="pages/help.html">'
        "<text>帮助文字</text></a>\n"
        '        <brush color="white" dur="2s"/>\n'
        "      </priorityClass>\n"
        "    </excl>\n"
        "  </body>\n"
        "</smil>\n"
    )
    path = _write_doc(tmp_path / "open.smil", document)
    assert _lines(path) == [
        "多媒体演示",
        "切换",
        "音频 zh.mp3 语言 zh",
        "音频 en.mp3 语言 en",
        "互斥",
        "优先组 main",
        "链接 help.html",
        "文本 帮助文字",
        "画刷 颜色 white 时长 2s",
    ]


def test_animate_and_event_clock(tmp_path):
    document = (
        '<smil xmlns="http://www.w3.org/2001/SMIL20/Language">\n'
        "  <body>\n"
        '    <par id="p1">\n'
        '      <img id="pic" src="a.png" dur="indefinite"/>\n'
        '      <animate attributeName="opacity" from="0" to="1"'
        ' begin="pic.begin+1s" dur="2s" fill="freeze"/>\n'
        "    </par>\n"
        "  </body>\n"
        "</smil>\n"
    )
    path = _write_doc(tmp_path / "fade.smil", document)
    assert _lines(path) == [
        "多媒体演示",
        "并行 p1",
        "图片 pic a.png 时长 indefinite",
        "动画 属性 opacity 从 0 到 1 开始 pic.begin+1s 时长 2s 填充 freeze",
    ]


def test_gbk_encoded_smil(tmp_path):
    document = (
        '<?xml version="1.0" encoding="gbk"?>\n'
        '<smil xmlns="http://www.w3.org/ns/SMIL">\n'
        '  <head><meta name="title" content="中文演示"/></head>\n'
        "  <body><text>中文文字</text></body>\n"
        "</smil>\n"
    )
    path = tmp_path / "demo.smil"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "多媒体演示 中文演示",
        "文本 中文文字",
    ]


def test_bad_shape_and_no_content_rejected(tmp_path):
    head = '<smil xmlns="http://www.w3.org/ns/SMIL">'
    cases = {
        "empty.smil": "",
        "plain.smil": "这不是多媒体演示",
        "wrong-root.smil": "<speak/>",
        "wrong-ns.smil": (
            '<smil xmlns="http://example.com/other">'
            "<body><text>你好</text></body></smil>"
        ),
        "no-body.smil": head + "<head/></smil>",
        "two-body.smil": (
            head + "<body><text>甲</text></body><body><text>乙</text></body></smil>"
        ),
        "no-content.smil": head + "<body/></smil>",
        "par-empty.smil": head + "<body><par/></body></smil>",
        "switch-empty.smil": head + "<body><switch/></body></smil>",
        "audio-no-src.smil": head + "<body><audio/></body></smil>",
        "text-empty.smil": head + "<body><text/></body></smil>",
        "brush-no-color.smil": head + "<body><brush/></body></smil>",
        "link-no-href.smil": (head + "<body><a><text>甲</text></a></body></smil>"),
        "bad-clock.smil": (
            head + '<body><audio src="a.mp3" dur="soon"/></body></smil>'
        ),
        "bad-fill.smil": (
            head + '<body><audio src="a.mp3" fill="stay"/></body></smil>'
        ),
        "bad-restart.smil": (
            head + '<body><par restart="sometimes"><text>甲</text></par></body></smil>'
        ),
        "unknown.smil": head + "<body><frobnicate/></body></smil>",
        "unknown-head.smil": (
            head + "<head><frobnicate/></head><body><text>甲</text></body></smil>"
        ),
        "broken.smil": "<smil><body",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.smil")
    (folder / "3.smil").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_smil_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.smil")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.smil")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_smil_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "borrow.smil")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SMIL 多媒体演示 .smil" in usage_text("0.0.0")

    bad = tmp_path / "bad.smil"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SMIL 多媒体演示里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SMIL 多媒体演示" in decision.stderr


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


def test_text_dialog_smil_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "borrow.smil")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["borrow.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.SMIL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
