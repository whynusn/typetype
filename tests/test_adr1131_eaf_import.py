"""EAF .eaf 导入（ADR-1131）。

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
TRN .trn（ADR-1128）与
TextGrid .textgrid
（ADR-1130），唯 ELAN
标注 .eaf 全路不认。严
格对账单元：ANNOTATION
_DOCUMENT 根、HEADER
头、TIME_ORDER 时间
槽、TIER 层（对齐/引
用标注）、LINGUISTIC
_TYPE 类型声明，id 唯
一与引用逐项核对，空
标注跳过但结构照验；
形不符整份拒绝，标注
抽成单个纯文本 .txt 进
同一缓存与文本预览队
列，不做媒体播放；顶
层拖放/粘贴/命令行/
转发、文本对话框、文
件夹内成员都认；压缩
包内成员不递归。测试
数据手写同形结构（含
GBK）。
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
    '<ANNOTATION_DOCUMENT AUTHOR="" DATE="2026-12-31T08:44:00+08:00" '
    'FORMAT="3.0" VERSION="3.0" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    'xsi:noNamespaceSchemaLocation="http://www.mpi.nl/tools/elan/EAFv3.0.xsd">\n'
    '<HEADER MEDIA_FILE="" TIME_UNITS="milliseconds">\n'
    '<MEDIA_DESCRIPTOR MEDIA_URL="file:///ref.wav" MIME_TYPE="audio/x-wav" '
    'RELATIVE_MEDIA_URL="./ref.wav"/>\n'
    '<PROPERTY NAME="URN">urn:nl-mpi-tools-elan-eaf:ref</PROPERTY>\n'
    "</HEADER>\n"
    "<TIME_ORDER>\n"
    '<TIME_SLOT TIME_SLOT_ID="ts1" TIME_VALUE="0"/>\n'
    '<TIME_SLOT TIME_SLOT_ID="ts2" TIME_VALUE="500"/>\n'
    '<TIME_SLOT TIME_SLOT_ID="ts3" TIME_VALUE="1250"/>\n'
    '<TIME_SLOT TIME_SLOT_ID="ts4" TIME_VALUE="2500"/>\n'
    "</TIME_ORDER>\n"
    '<TIER LINGUISTIC_TYPE_REF="default-lt" PARTICIPANT="spk" TIER_ID="words">\n'
    "<ANNOTATION>\n"
    '<ALIGNABLE_ANNOTATION ANNOTATION_ID="a1" TIME_SLOT_REF1="ts1" '
    'TIME_SLOT_REF2="ts2">\n'
    "<ANNOTATION_VALUE></ANNOTATION_VALUE>\n"
    "</ALIGNABLE_ANNOTATION>\n"
    "</ANNOTATION>\n"
    "<ANNOTATION>\n"
    '<ALIGNABLE_ANNOTATION ANNOTATION_ID="a2" TIME_SLOT_REF1="ts2" '
    'TIME_SLOT_REF2="ts3">\n'
    "<ANNOTATION_VALUE>hello world</ANNOTATION_VALUE>\n"
    "</ALIGNABLE_ANNOTATION>\n"
    "</ANNOTATION>\n"
    "<ANNOTATION>\n"
    '<ALIGNABLE_ANNOTATION ANNOTATION_ID="a3" TIME_SLOT_REF1="ts3" '
    'TIME_SLOT_REF2="ts4">\n'
    "<ANNOTATION_VALUE>thank you</ANNOTATION_VALUE>\n"
    "</ALIGNABLE_ANNOTATION>\n"
    "</ANNOTATION>\n"
    "</TIER>\n"
    '<TIER LINGUISTIC_TYPE_REF="note-lt" PARENT_REF="words" TIER_ID="notes">\n'
    "<ANNOTATION>\n"
    '<REF_ANNOTATION ANNOTATION_ID="a4" ANNOTATION_REF="a2">\n'
    "<ANNOTATION_VALUE>greeting</ANNOTATION_VALUE>\n"
    "</REF_ANNOTATION>\n"
    "</ANNOTATION>\n"
    "</TIER>\n"
    '<LINGUISTIC_TYPE GRAPHIC_REFERENCES="false" '
    'LINGUISTIC_TYPE_ID="default-lt" TIME_ALIGNABLE="true"/>\n'
    '<LINGUISTIC_TYPE CONSTRAINTS="Symbolic_Association" '
    'GRAPHIC_REFERENCES="false" LINGUISTIC_TYPE_ID="note-lt" '
    'TIME_ALIGNABLE="false"/>\n'
    '<LOCALE LANGUAGE_CODE="en"/>\n'
    '<CONSTRAINT DESCRIPTION="1-1 association with a parent annotation" '
    'STEREOTYPE="Symbolic_Association"/>\n'
    "</ANNOTATION_DOCUMENT>\n"
)
_EXPECTED = [
    "ELAN EAF 标注 ref",
    "层 words（spk）：",
    "区间 0.500–1.250：hello world",
    "区间 1.250–2.500：thank you",
    "层 notes：",
    "引用 a2：greeting",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_annotation(tmp_path):
    path = _write_doc(tmp_path / "ref.EAF")
    assert _lines(path) == _EXPECTED


def test_minimal_unanchored_slot(tmp_path):
    document = (
        '<ANNOTATION_DOCUMENT FORMAT="2.8" VERSION="2.8">'
        "<HEADER/>"
        "<TIME_ORDER>"
        '<TIME_SLOT TIME_SLOT_ID="ts1"/>'
        '<TIME_SLOT TIME_SLOT_ID="ts2"/>'
        "</TIME_ORDER>"
        '<TIER LINGUISTIC_TYPE_REF="lt" TIER_ID="a">'
        "<ANNOTATION>"
        '<ALIGNABLE_ANNOTATION ANNOTATION_ID="a1" TIME_SLOT_REF1="ts1" '
        'TIME_SLOT_REF2="ts2">'
        "<ANNOTATION_VALUE>one</ANNOTATION_VALUE>"
        "</ALIGNABLE_ANNOTATION>"
        "</ANNOTATION>"
        "</TIER>"
        '<LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="lt" TIME_ALIGNABLE="true"/>'
        "</ANNOTATION_DOCUMENT>"
    )
    path = _write_doc(tmp_path / "bare.eaf", document)
    assert _lines(path) == [
        "ELAN EAF 标注 bare",
        "层 a：",
        "区间 ts1–ts2：one",
    ]


def test_gbk_eaf(tmp_path):
    document = _DOCUMENT.replace("hello world", "你好 世界")
    path = tmp_path / "ref.eaf"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "ELAN EAF 标注 ref"
    assert "区间 0.500–1.250：你好 世界" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.eaf": "",
        "not-xml.eaf": "hello\n",
        "bad-root.eaf": _DOCUMENT.replace("ANNOTATION_DOCUMENT", "DOCUMENT"),
        "bad-format.eaf": _DOCUMENT.replace('FORMAT="3.0"', 'FORMAT="9.9"'),
        "version-mismatch.eaf": _DOCUMENT.replace('VERSION="3.0"', 'VERSION="2.8"'),
        "entity.eaf": _DOCUMENT.replace(
            "<ANNOTATION_DOCUMENT",
            '<!DOCTYPE x [<!ENTITY e "boom">]>\n<ANNOTATION_DOCUMENT',
        ),
        "dup-slot.eaf": _DOCUMENT.replace('TIME_SLOT_ID="ts4"', 'TIME_SLOT_ID="ts3"'),
        "slot-order.eaf": _DOCUMENT.replace('TIME_VALUE="2500"', 'TIME_VALUE="100"'),
        "bad-slot-ref.eaf": _DOCUMENT.replace(
            'TIME_SLOT_REF2="ts4"', 'TIME_SLOT_REF2="ts9"'
        ),
        "dup-annotation.eaf": _DOCUMENT.replace(
            'ANNOTATION_ID="a3"', 'ANNOTATION_ID="a2"'
        ),
        "bad-annotation-ref.eaf": _DOCUMENT.replace(
            'ANNOTATION_REF="a2"', 'ANNOTATION_REF="a9"'
        ),
        "bad-type-ref.eaf": _DOCUMENT.replace(
            'LINGUISTIC_TYPE_REF="note-lt"', 'LINGUISTIC_TYPE_REF="no-lt"'
        ),
        "alignable-on-ref-type.eaf": _DOCUMENT.replace(
            'LINGUISTIC_TYPE_ID="default-lt" TIME_ALIGNABLE="true"',
            'LINGUISTIC_TYPE_ID="default-lt" TIME_ALIGNABLE="false"',
        ),
        "unknown-child.eaf": _DOCUMENT.replace(
            "</ANNOTATION_DOCUMENT>", "<WIDGET/></ANNOTATION_DOCUMENT>"
        ),
        "all-empty.eaf": _DOCUMENT.replace(
            "<ANNOTATION_VALUE>hello world</ANNOTATION_VALUE>",
            "<ANNOTATION_VALUE></ANNOTATION_VALUE>",
        )
        .replace(
            "<ANNOTATION_VALUE>thank you</ANNOTATION_VALUE>",
            "<ANNOTATION_VALUE></ANNOTATION_VALUE>",
        )
        .replace(
            "<ANNOTATION_VALUE>greeting</ANNOTATION_VALUE>",
            "<ANNOTATION_VALUE></ANNOTATION_VALUE>",
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.eaf")
    (folder / "3.eaf").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_eaf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.eaf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.eaf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_eaf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.eaf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "EAF .eaf" in usage_text("0.0.0")

    bad = tmp_path / "bad.eaf"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "EAF里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个EAF" in decision.stderr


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


def test_text_dialog_eaf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.eaf")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.EAF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
