"""EXB .exb 导入（ADR-1132）。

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
（ADR-1130）与 EAF .eaf
（ADR-1131），唯
EXMARaLDA 基础转写
.exb 全路不认。严格对
账单元：basic-
transcription 根、head
头（元信息/说话人
表）、basic-body 体
（common-timeline 时
间线 + tier 层事
件），id 唯一与引用逐
项核对，空事件跳过但
结构照验；形不符整份
拒绝，事件抽成单个纯
文本 .txt 进同一缓存与
文本预览队列，不做媒
体播放；顶层拖放/粘
贴/命令行/转发、文本
对话框、文件夹内成员
都认；压缩包内成员不
递归。测试数据手写同
形结构（含 GBK）。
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
    "<basic-transcription>\n"
    "<head>\n"
    "<meta-information>\n"
    "<project-name>demo</project-name>\n"
    "<transcription-name>ref</transcription-name>\n"
    '<referenced-file url="ref.wav"/>\n'
    "<comment></comment>\n"
    "</meta-information>\n"
    "<speakertable>\n"
    '<speaker id="SPK0">\n'
    "<abbreviation>SPK</abbreviation>\n"
    '<sex value="f"/>\n'
    '<languages-used><language lang="eng"/></languages-used>\n'
    "</speaker>\n"
    "</speakertable>\n"
    "</head>\n"
    "<basic-body>\n"
    "<common-timeline>\n"
    '<tli id="T0" time="0.0"/>\n'
    '<tli id="T1" time="0.5"/>\n'
    '<tli id="T2" time="1.25"/>\n'
    '<tli id="T3" time="2.5"/>\n'
    "</common-timeline>\n"
    '<tier id="TIE0" speaker="SPK0" category="v" type="t" '
    'display-name="SPK [v]">\n'
    '<event start="T0" end="T1"></event>\n'
    '<event start="T1" end="T2">hello world</event>\n'
    '<event start="T2" end="T3">thank you</event>\n'
    "</tier>\n"
    '<tier id="TIE1" category="note" type="a" display-name="notes">\n'
    '<event start="T1" end="T2">greeting</event>\n'
    "</tier>\n"
    "</basic-body>\n"
    "</basic-transcription>\n"
)
_EXPECTED = [
    "EXMARaLDA EXB 标注 ref",
    "层 SPK [v]（SPK）：",
    "区间 0.500–1.250：hello world",
    "区间 1.250–2.500：thank you",
    "层 notes：",
    "区间 0.500–1.250：greeting",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_transcription(tmp_path):
    path = _write_doc(tmp_path / "ref.EXB")
    assert _lines(path) == _EXPECTED


def test_minimal_untimed_points(tmp_path):
    document = (
        "<basic-transcription><head/>"
        "<basic-body>"
        "<common-timeline>"
        '<tli id="T0"/><tli id="T1"/>'
        "</common-timeline>"
        '<tier id="TIE0" type="t">'
        '<event start="T0" end="T1">one</event>'
        "</tier>"
        "</basic-body></basic-transcription>"
    )
    path = _write_doc(tmp_path / "bare.exb", document)
    assert _lines(path) == [
        "EXMARaLDA EXB 标注 bare",
        "层 TIE0：",
        "区间 T0–T1：one",
    ]


def test_gbk_exb(tmp_path):
    document = _DOCUMENT.replace("hello world", "你好 世界")
    path = tmp_path / "ref.exb"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "EXMARaLDA EXB 标注 ref"
    assert "区间 0.500–1.250：你好 世界" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.exb": "",
        "not-xml.exb": "hello\n",
        "bad-root.exb": _DOCUMENT.replace("basic-transcription", "transcription"),
        "entity.exb": _DOCUMENT.replace(
            "<basic-transcription>",
            '<!DOCTYPE x [<!ENTITY e "boom">]>\n<basic-transcription>',
        ),
        "dup-tli.exb": _DOCUMENT.replace('id="T3"', 'id="T2"'),
        "time-order.exb": _DOCUMENT.replace('time="2.5"', 'time="0.1"'),
        "bad-time.exb": _DOCUMENT.replace('time="2.5"', 'time="nan"'),
        "bad-event-ref.exb": _DOCUMENT.replace('end="T3"', 'end="T9"'),
        "event-range.exb": _DOCUMENT.replace(
            '<event start="T2" end="T3">', '<event start="T3" end="T2">'
        ),
        "dup-tier.exb": _DOCUMENT.replace('id="TIE1"', 'id="TIE0"'),
        "bad-speaker-ref.exb": _DOCUMENT.replace('speaker="SPK0"', 'speaker="SPK9"'),
        "bad-tier-type.exb": _DOCUMENT.replace('type="a"', 'type="x"'),
        "dup-speaker.exb": _DOCUMENT.replace(
            "</speakertable>",
            '<speaker id="SPK0"><abbreviation>X</abbreviation></speaker>'
            "</speakertable>",
        ),
        "unknown-child.exb": _DOCUMENT.replace(
            "</basic-transcription>", "<widget/></basic-transcription>"
        ),
        "all-empty.exb": _DOCUMENT.replace("hello world", "")
        .replace("thank you", "")
        .replace("greeting", ""),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.exb")
    (folder / "3.exb").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_exb_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.exb")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.exb")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_exb_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.exb")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "EXB .exb" in usage_text("0.0.0")

    bad = tmp_path / "bad.exb"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "EXB里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个EXB" in decision.stderr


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


def test_text_dialog_exb_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.exb")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.EXB")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
