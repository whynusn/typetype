"""ANVIL .anvil 导入（ADR-1135）。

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
（ADR-1132）、CHA .cha
（ADR-1133）与 TRS .trs
（ADR-1134），唯 ANVIL
的多模态标注 .anvil 全
路不认。严格对账单元：
annotation 根、head
规格/媒体/信息、body
轨道/元素/属性，轨道
名与元素 index 唯一、
轨道类型与元素时间逐
项对账；形不符整份拒
绝，标注抽成单个纯文
本 .txt 进同一缓存与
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
    "<annotation>\n"
    "<head>\n"
    '<specification src="scheme.xml"/>\n'
    '<video src="ref.avi"/>\n'
    '<info key="coder" type="String">Example</info>\n'
    "</head>\n"
    "<body>\n"
    '<track name="speech" type="primary">\n'
    '<el index="1" start="2.5" end="5">'
    '<attribute name="transcription">thank you</attribute></el>\n'
    '<el index="0" start="0" end="2.5">'
    '<attribute name="transcription">hello world</attribute>'
    '<attribute name="speaker">Alice</attribute></el>\n'
    "</track>\n"
    '<track name="gesture" type="span">\n'
    '<el index="0" start="1" end="3">'
    '<attribute name="phase">stroke</attribute></el>\n'
    "</track>\n"
    "</body>\n"
    "</annotation>\n"
)
_EXPECTED = [
    "ANVIL 标注 ref",
    "规格：scheme.xml",
    "视频：ref.avi",
    "信息 coder（String）：Example",
    "轨道 speech（primary）：",
    "  #0 [0.000–2.500] transcription=hello world；speaker=Alice",
    "  #1 [2.500–5.000] transcription=thank you",
    "轨道 gesture（span）：",
    "  #0 [1.000–3.000] phase=stroke",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_annotation(tmp_path):
    path = _write_doc(tmp_path / "ref.ANVIL")
    assert _lines(path) == _EXPECTED


def test_minimal_no_head_info(tmp_path):
    document = (
        "<annotation><head/><body>"
        '<track name="words"><el index="0" start="0" end="1">'
        '<attribute name="token">one</attribute></el></track>'
        "</body></annotation>"
    )
    path = _write_doc(tmp_path / "bare.anvil", document)
    assert _lines(path) == [
        "ANVIL 标注 bare",
        "轨道 words（primary）：",
        "  #0 [0.000–1.000] token=one",
    ]


def test_gbk_anvil(tmp_path):
    document = _DOCUMENT.replace("hello world", "你好 世界")
    path = tmp_path / "ref.anvil"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "ANVIL 标注 ref"
    assert "  #0 [0.000–2.500] transcription=你好 世界；speaker=Alice" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.anvil": "",
        "not-anvil.anvil": "hello\n",
        "wrong-root.anvil": _DOCUMENT.replace("<annotation>", "<notes>").replace(
            "</annotation>", "</notes>"
        ),
        "dup-track.anvil": _DOCUMENT.replace('name="gesture"', 'name="speech"'),
        "bad-track-type.anvil": _DOCUMENT.replace('type="span"', 'type="tier"'),
        "dup-index.anvil": _DOCUMENT.replace('index="1"', 'index="0"'),
        "bad-index.anvil": _DOCUMENT.replace('index="1"', 'index="x"'),
        "reversed-time.anvil": _DOCUMENT.replace('end="5"', 'end="2"'),
        "negative-time.anvil": _DOCUMENT.replace('start="2.5"', 'start="-1"'),
        "dup-attribute.anvil": _DOCUMENT.replace(
            'name="speaker"', 'name="transcription"'
        ),
        "empty-attribute.anvil": _DOCUMENT.replace(">stroke<", "><"),
        "empty-el.anvil": _DOCUMENT.replace(
            '<attribute name="phase">stroke</attribute>', ""
        ),
        "dup-info.anvil": _DOCUMENT.replace(
            "</head>",
            '<info key="coder" type="String">Other</info></head>',
        ),
        "bad-info-type.anvil": _DOCUMENT.replace('type="String"', 'type="Date"'),
        "dup-spec.anvil": _DOCUMENT.replace(
            '<video src="ref.avi"/>', '<specification src="other.xml"/>'
        ),
        "singleton-two.anvil": _DOCUMENT.replace(
            'type="span"', 'type="singleton"'
        ).replace(
            "</track>\n</body>",
            '<el index="1" start="3" end="4">'
            '<attribute name="phase">retract</attribute></el>'
            "</track>\n</body>",
        ),
        "point-range.anvil": _DOCUMENT.replace('type="span"', 'type="point"'),
        "unknown-child.anvil": _DOCUMENT.replace("</body>", "<widget/></body>"),
        "entity.anvil": _DOCUMENT.replace(
            "<annotation>",
            '<!DOCTYPE annotation [<!ENTITY x "y">]><annotation>',
        ),
        "no-values.anvil": _DOCUMENT.replace("hello world", "")
        .replace("thank you", "")
        .replace("stroke", ""),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.anvil")
    (folder / "3.anvil").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_anvil_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.anvil")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.anvil")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_anvil_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.anvil")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "ANVIL .anvil" in usage_text("0.0.0")

    bad = tmp_path / "bad.anvil"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "ANVIL里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个ANVIL" in decision.stderr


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


def test_text_dialog_anvil_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.anvil")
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
    path = _write_doc(tmp_path / "ref.ANVIL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
