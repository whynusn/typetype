"""TextGrid .textgrid 导入（ADR-1130）。

盘点：语音族已认 GRXML
.grxml（ADR-1011）、
JSGF .jsgf（ADR-1119）、
FSG .fsg（ADR-1120）、
ARPA .arpa（ADR-1121）、
MLF .mlf（ADR-1122）、
CTM .ctm（ADR-1123）、
STM .stm（ADR-1124）、
RTTM .rttm（ADR-1126）、
UEM .uem（ADR-1127）与
TRN .trn（ADR-1128），
唯 Praat 标注
.textgrid 全路不认。严
格对账单元：ooTextFile
长格式头、全局范围、
size 个 item 层，区间
层/点层计数、序号、时
间范围与区间不重叠逐
项核对，空标注跳过但
结构照验；形不符整份
拒绝，标注抽成单个纯
文本 .txt 进同一缓存与
文本预览队列，不做声
学分析；顶层拖放/粘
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
    'File type = "ooTextFile"\n'
    'Object class = "TextGrid"\n'
    "\n"
    "xmin = 0\n"
    "xmax = 2.5\n"
    "tiers? <exists>\n"
    "size = 2\n"
    "item []:\n"
    "    item [1]:\n"
    '        class = "IntervalTier"\n'
    '        name = "words"\n'
    "        xmin = 0\n"
    "        xmax = 2.5\n"
    "        intervals: size = 3\n"
    "        intervals [1]:\n"
    "            xmin = 0\n"
    "            xmax = 0.5\n"
    '            text = ""\n'
    "        intervals [2]:\n"
    "            xmin = 0.5\n"
    "            xmax = 1.25\n"
    '            text = "hello world"\n'
    "        intervals [3]:\n"
    "            xmin = 1.25\n"
    "            xmax = 2.5\n"
    '            text = "thank ""you"""\n'
    "    item [2]:\n"
    '        class = "TextTier"\n'
    '        name = "tones"\n'
    "        xmin = 0\n"
    "        xmax = 2.5\n"
    "        points: size = 2\n"
    "        points [1]:\n"
    "            number = 0.75\n"
    '            mark = "H"\n'
    "        points [2]:\n"
    "            number = 2\n"
    '            mark = "L%"\n'
)
_EXPECTED = [
    "Praat TextGrid 标注 ref",
    "层 words：",
    "区间 0.500–1.250：hello world",
    '区间 1.250–2.500：thank "you"',
    "层 tones：",
    "点 0.750：H",
    "点 2.000：L%",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_annotation(tmp_path):
    path = _write_doc(tmp_path / "ref.TextGrid")
    assert _lines(path) == _EXPECTED


def test_minimal_single_interval(tmp_path):
    document = (
        'File type = "ooTextFile"\n'
        'Object class = "TextGrid"\n'
        "xmin = 0\n"
        "xmax = 1\n"
        "tiers? <exists>\n"
        "size = 1\n"
        "item []:\n"
        "item [1]:\n"
        'class = "IntervalTier"\n'
        'name = "a"\n'
        "xmin = 0\n"
        "xmax = 1\n"
        "intervals: size = 1\n"
        "intervals [1]:\n"
        "xmin = 0\n"
        "xmax = 1\n"
        'text = "one"\n'
    )
    path = _write_doc(tmp_path / "bare.textgrid", document)
    assert _lines(path) == [
        "Praat TextGrid 标注 bare",
        "层 a：",
        "区间 0.000–1.000：one",
    ]


def test_gbk_textgrid(tmp_path):
    document = _DOCUMENT.replace("hello world", "你好 世界")
    path = tmp_path / "ref.textgrid"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Praat TextGrid 标注 ref"
    assert "区间 0.500–1.250：你好 世界" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.textgrid": "",
        "short.textgrid": '"ooTextFile"\n"TextGrid"\n0\n1\n<exists>\n1\n',
        "bad-header.textgrid": _DOCUMENT.replace("ooTextFile", "ooText"),
        "absent.textgrid": _DOCUMENT.replace("<exists>", "<absent>"),
        "tier-count.textgrid": _DOCUMENT.replace("size = 2", "size = 3", 1),
        "item-index.textgrid": _DOCUMENT.replace("item [2]:", "item [3]:"),
        "bad-class.textgrid": _DOCUMENT.replace("TextTier", "OtherTier"),
        "empty-name.textgrid": _DOCUMENT.replace('name = "tones"', 'name = ""'),
        "overlap.textgrid": _DOCUMENT.replace(
            "xmin = 1.25\n            xmax = 2.5",
            "xmin = 1.0\n            xmax = 2.5",
        ),
        "out-of-range.textgrid": _DOCUMENT.replace("number = 2\n", "number = 9\n"),
        "point-order.textgrid": _DOCUMENT.replace("number = 2\n", "number = 0.5\n"),
        "lone-quote.textgrid": _DOCUMENT.replace(
            'text = "hello world"', 'text = "hel"lo"'
        ),
        "all-empty.textgrid": _DOCUMENT.replace('text = "hello world"', 'text = ""')
        .replace('text = "thank ""you"""', 'text = ""')
        .replace('mark = "H"', 'mark = ""')
        .replace('mark = "L%"', 'mark = ""'),
        "trailing.textgrid": _DOCUMENT + "junk\n",
        "nan.textgrid": _DOCUMENT.replace("xmax = 2.5", "xmax = nan", 1),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.textgrid")
    (folder / "3.textgrid").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_textgrid_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.textgrid")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.textgrid")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_textgrid_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.textgrid")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TextGrid .textgrid" in usage_text("0.0.0")

    bad = tmp_path / "bad.textgrid"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TextGrid里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TextGrid" in decision.stderr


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


def test_text_dialog_textgrid_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.textgrid")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.TEXTGRID")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
