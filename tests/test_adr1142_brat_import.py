"""brat .ann 导入（ADR-1142）。

盘点：语音/标注族已认
GRXML/JSGF/FSG/ARPA/
MLF/CTM/STM/RTTM/UEM/
TRN/TextGrid/EAF/EXB/
CHA/TRS/ANVIL/LAB/
TIMIT 对齐/FLExText/
LIFT/SFM/CoNLL-U，唯
brat 离线标注 .ann 全
路不认。严格对账单
元：编号全文唯一、引
用目标存在且种类对、
跨度递增不重叠且与文
本长度对账、角色不重
复；形不符整份拒绝，
标注抽成单个纯文本
.txt 进同一缓存与文
本预览队列，不做标注
分析；顶层拖放/粘贴/
命令行/转发、文本对
话框、文件夹内成员都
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
    "T1\tPerson 0 2\t张三\n"
    "T2\tOrganization 4 8\t某某公司\n"
    "T3\tDeath-Trigger 9 11\t去世\n"
    "T4\tPerson 13 14;15 16\t他 人\n"
    "R1\tWorksFor Arg1:T1 Arg2:T2\n"
    "E1\tDeath:T3 Victim:T4\n"
    "A1\tNegation E1\n"
    "A2\tConfidence T1 high\n"
    "N1\tReference T2 Wikipedia:12345\n"
    "#1\tAnnotatorNotes T1\t待复核\n"
    "*\tEquiv T1 T4\n"
)
_EXPECTED = [
    "brat 标注 ref",
    "[T1] Person 0-2 「张三」",
    "[T2] Organization 4-8 「某某公司」",
    "[T3] Death-Trigger 9-11 「去世」",
    "[T4] Person 13-14;15-16 「他 人」",
    "[R1] WorksFor Arg1=T1「张三」 Arg2=T2「某某公司」",
    "[E1] Death 触发=T3「去世」 Victim=T4「他 人」",
    "[A1] Negation E1「去世」",
    "[A2] Confidence T1「张三」 = high",
    "[N1] Reference T2「某某公司」 Wikipedia:12345",
    "[#1] AnnotatorNotes T1「张三」 待复核",
    "[*] Equiv T1「张三」 T4「他 人」",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_brat(tmp_path):
    path = _write_doc(tmp_path / "ref.ANN")
    assert _lines(path) == _EXPECTED


def test_gbk_brat(tmp_path):
    document = _DOCUMENT.replace("张三", "李四")
    path = tmp_path / "ref.ann"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "brat 标注 ref"
    assert "[T1] Person 0-2 「李四」" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.ann": "",
        "plain.ann": "hello world\n",
        "dup-id.ann": _DOCUMENT + "T1\tPerson 20 22\t王五\n",
        "span-length.ann": _DOCUMENT.replace("Person 0 2", "Person 0 3"),
        "span-overlap.ann": _DOCUMENT.replace("13 14;15 16", "13 15;14 16"),
        "unknown-ref.ann": _DOCUMENT.replace("Arg2:T2", "Arg2:T9"),
        "relation-one-arg.ann": _DOCUMENT.replace(" Arg2:T2", ""),
        "event-trigger.ann": _DOCUMENT.replace("Death:T3", "Death:R1"),
        "attribute-target.ann": _DOCUMENT.replace("Negation E1", "Negation E9"),
        "normalization.ann": _DOCUMENT.replace("Reference T2", "Ref T2"),
        "note-no-text.ann": _DOCUMENT.replace("\t待复核\n", "\n"),
        "no-text-bound.ann": "R1\tWorksFor Arg1:T1 Arg2:T2\n",
        "unknown-prefix.ann": _DOCUMENT.replace("T1\t", "X1\t", 1),
        "extra-field.ann": _DOCUMENT.replace("张三\n", "张三\t多余\n", 1),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.ann")
    (folder / "3.ann").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_brat_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.ann")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.ann")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_brat_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.ann")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "brat .ann" in usage_text("0.0.0")

    bad = tmp_path / "bad.ann"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "brat 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个brat" in decision.stderr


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


def test_text_dialog_brat_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.ann")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.ANN")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "brat 标注 ref"
