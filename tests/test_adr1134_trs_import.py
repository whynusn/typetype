"""TRS .trs 导入（ADR-1134）。

盘点：语音族已认 GRXML
.grxml（ADR-1011）、
JSGF .jsgf（ADR-1119）、
FSG .fsg（ADR-1120）、
ARPA .arpa（ADR-1121）、
MLF .mlf（ADR-1122）、
CTM .ctm（ADR-1123）、
STM .stm（ADR-1124）、
RTTM .rttm（ADR-1126）、
UEM .uem（ADR-1127）、
TRN .trn（ADR-1128）、
TextGrid .textgrid
（ADR-1130）、EAF .eaf
（ADR-1131）、EXB .exb
（ADR-1132）与 CHA .cha
（ADR-1133），唯
Transcriber 的转写 .trs
全路不认。严格对账单
元：Trans 根、说话人
表、主题表、段/轮层
级、轮内同步点/事件/
注/重叠切换/背景，
id 唯一与引用逐项核
对，段轮时间不重叠；
形不符整份拒绝，话语
抽成单个纯文本 .txt
进同一缓存与文本预览
队列，不做媒体播放；
顶层拖放/粘贴/命令
行/转发、文本对话
框、文件夹内成员都
认；压缩包内成员不递
归。测试数据手写同形
结构（含 GBK）。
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
    '<!DOCTYPE Trans SYSTEM "trans-14.dtd">\n'
    '<Trans scribe="demo" audio_filename="ref" version="1">\n'
    "<Speakers>\n"
    '<Speaker id="spk1" name="Alice" check="yes" dialect="native" scope="global"/>\n'
    '<Speaker id="spk2" name="Bob" check="no" dialect="non-native"/>\n'
    "</Speakers>\n"
    "<Topics>\n"
    '<Topic id="to1" desc="greeting"/>\n'
    "</Topics>\n"
    "<Episode>\n"
    '<Section type="report" startTime="0" endTime="10" topic="to1">\n'
    '<Turn startTime="0" endTime="5" speaker="spk1">\n'
    '<Sync time="0"/>hello world\n'
    '<Event desc="laugh" type="noise" extent="instantaneous"/>\n'
    '<Sync time="2.5"/>thank you\n'
    "</Turn>\n"
    '<Turn startTime="5" endTime="10" speaker="spk2 spk1">\n'
    '<Who nb="1"/>hi there\n'
    '<Who nb="2"/>you too\n'
    '<Comment desc="overlap"/>\n'
    '<Background time="9" type="music" level="low"/>\n'
    "</Turn>\n"
    "</Section>\n"
    "</Episode>\n"
    "</Trans>\n"
)
_EXPECTED = [
    "Transcriber TRS 转写 ref",
    "说话人 spk1 Alice、spk2 Bob",
    "主题 to1：greeting",
    "段 report 0.000–10.000（主题 greeting）：",
    "Alice（spk1）[0.000]：hello world",
    "  事件 noise/instantaneous：laugh",
    "Alice（spk1）[2.500]：thank you",
    "Bob（spk2）[5.000–10.000]：hi there",
    "Alice（spk1）[5.000–10.000]：you too",
    "  注：overlap",
    "  背景 music（low）[9.000]",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_transcription(tmp_path):
    path = _write_doc(tmp_path / "ref.TRS")
    assert _lines(path) == _EXPECTED


def test_minimal_no_speakers(tmp_path):
    document = (
        "<Trans><Episode>"
        '<Section type="report" startTime="0" endTime="3">'
        '<Turn startTime="0" endTime="3">one</Turn>'
        "</Section></Episode></Trans>"
    )
    path = _write_doc(tmp_path / "bare.trs", document)
    assert _lines(path) == [
        "Transcriber TRS 转写 bare",
        "段 report 0.000–3.000：",
        "无说话人[0.000–3.000]：one",
    ]


def test_gbk_trs(tmp_path):
    document = _DOCUMENT.replace("hello world", "你好 世界")
    path = tmp_path / "ref.trs"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Transcriber TRS 转写 ref"
    assert "Alice（spk1）[0.000]：你好 世界" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.trs": "",
        "not-trs.trs": "hello\n",
        "wrong-root.trs": _DOCUMENT.replace("<Trans ", "<Transcript ").replace(
            "</Trans>", "</Transcript>"
        ),
        "dup-speaker.trs": _DOCUMENT.replace('id="spk2"', 'id="spk1"'),
        "unknown-speaker.trs": _DOCUMENT.replace('speaker="spk1"', 'speaker="spk9"'),
        "dup-turn-speaker.trs": _DOCUMENT.replace(
            'speaker="spk2 spk1"', 'speaker="spk2 spk2"'
        ),
        "unknown-topic.trs": _DOCUMENT.replace('topic="to1"', 'topic="to9"'),
        "bad-section-type.trs": _DOCUMENT.replace('type="report"', 'type="news"'),
        "turn-outside.trs": _DOCUMENT.replace('endTime="5"', 'endTime="15"'),
        "turn-overlap.trs": _DOCUMENT.replace(
            '<Turn startTime="5"', '<Turn startTime="4"'
        ),
        "sync-outside.trs": _DOCUMENT.replace('<Sync time="2.5"/>', '<Sync time="9"/>'),
        "sync-reversed.trs": _DOCUMENT.replace(
            '<Sync time="0"/>hello world', '<Sync time="3"/>hello world'
        ),
        "who-out-of-range.trs": _DOCUMENT.replace('<Who nb="2"/>', '<Who nb="3"/>'),
        "who-without-text.trs": _DOCUMENT.replace(
            '<Who nb="2"/>you too', '<Who nb="2"/>'
        ),
        "bad-event-type.trs": _DOCUMENT.replace('type="noise"', 'type="sneeze"'),
        "bad-background.trs": _DOCUMENT.replace('level="low"', 'level="loud"'),
        "unknown-child.trs": _DOCUMENT.replace("</Episode>", "<Widget/></Episode>"),
        "entity.trs": _DOCUMENT.replace(
            '<!DOCTYPE Trans SYSTEM "trans-14.dtd">',
            '<!DOCTYPE Trans [<!ENTITY x "y">]>',
        ),
        "no-speech.trs": _DOCUMENT.replace("hello world", "")
        .replace("thank you", "")
        .replace("hi there", "")
        .replace("you too", ""),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.trs")
    (folder / "3.trs").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_trs_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.trs")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.trs")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_trs_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.trs")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TRS .trs" in usage_text("0.0.0")

    bad = tmp_path / "bad.trs"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TRS里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TRS" in decision.stderr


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


def test_text_dialog_trs_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.trs")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.TRS")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
