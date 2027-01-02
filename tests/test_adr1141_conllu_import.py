"""CoNLL-U .conllu 导入（ADR-1141）。

盘点：语音/标注族已认
GRXML/JSGF/FSG/ARPA/
MLF/CTM/STM/RTTM/UEM/
TRN/TextGrid/EAF/EXB/
CHA/TRS/ANVIL/LAB/
TIMIT 对齐/FLExText/
LIFT/SFM，唯通用依存
标注句 .conllu 全路不
认。严格对账单元：空
行分句、# sent_id/
text 注释、词行十列、
编号连续、多词区间与
空节点、词性走 UD 白
名单、每句恰一个根、
中心词在句内；形不符
整份拒绝，标注句抽成
单个纯文本 .txt 进同
一缓存与文本预览队
列，不做句法分析；顶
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
    "# sent_id = s1\n"
    "# text = 她 吃 了 一个 苹果 。\n"
    "1\t她\t她\tPRON\t_\t_\t2\tnsubj\t_\t_\n"
    "2\t吃\t吃\tVERB\t_\t_\t0\troot\t_\t_\n"
    "3\t了\t了\tPART\t_\t_\t2\tmark\t_\t_\n"
    "4-5\t一个\t_\t_\t_\t_\t_\t_\t_\t_\n"
    "4\t一\t一\tNUM\t_\tNumType=Card\t6\tnummod\t_\t_\n"
    "5\t个\t个\tNOUN\t_\t_\t6\tclf\t_\t_\n"
    "6\t苹果\t苹果\tNOUN\t_\t_\t2\tobj\t_\tSpaceAfter=No\n"
    "7\t。\t。\tPUNCT\t_\t_\t2\tpunct\t_\t_\n"
    "\n"
    "# sent_id = s2\n"
    "1\tCats\tcat\tNOUN\tNNS\tNumber=Plur\t2\tnsubj\t_\t_\n"
    "2\tsleep\tsleep\tVERB\tVBP\t_\t0\troot\t_\t_\n"
)
_EXPECTED = [
    "CoNLL-U 标注句 ref",
    "[s1] 她 吃 了 一个 苹果 。",
    "  她 / PRON / nsubj→2",
    "  吃 / VERB / root→0",
    "  了 / PART / mark→2",
    "  一 / NUM / nummod→6",
    "  个 / NOUN / clf→6",
    "  苹果 / NOUN / obj→2",
    "  。 / PUNCT / punct→2",
    "[s2] Cats sleep",
    "  Cats / 原形 cat / NOUN / nsubj→2",
    "  sleep / VERB / root→0",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_conllu(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLLU")
    assert _lines(path) == _EXPECTED


def test_gbk_conllu(tmp_path):
    document = _DOCUMENT.replace("苹果", "果子")
    path = tmp_path / "ref.conllu"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "CoNLL-U 标注句 ref"
    assert "  果子 / NOUN / obj→2" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.conllu": "",
        "plain.conllu": "hello world\n",
        "nine-fields.conllu": _DOCUMENT.replace("\t_\n", "\n", 1),
        "id-skip.conllu": _DOCUMENT.replace("3\t了", "9\t了"),
        "unknown-upos.conllu": _DOCUMENT.replace("PRON", "ZZZ"),
        "two-roots.conllu": _DOCUMENT.replace("2\tnsubj", "0\troot"),
        "head-out.conllu": _DOCUMENT.replace("2\tnsubj", "99\tnsubj"),
        "head-self.conllu": _DOCUMENT.replace("2\tnsubj", "1\tnsubj"),
        "comment-after.conllu": _DOCUMENT.replace("7\t。", "# text = 迟到\n7\t。"),
        "dup-sent.conllu": _DOCUMENT.replace("sent_id = s2", "sent_id = s1"),
        "range-beyond.conllu": _DOCUMENT.replace("4-5\t一个", "4-9\t一个"),
        "comment-only.conllu": "# sent_id = s1\n# text = 只有注释\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.conllu")
    (folder / "3.conllu").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_conllu_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.conllu")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.conllu")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_conllu_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.conllu")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CoNLL-U .conllu" in usage_text("0.0.0")

    bad = tmp_path / "bad.conllu"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CoNLL-U 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CoNLL-U" in decision.stderr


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


def test_text_dialog_conllu_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.conllu")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLLU")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "CoNLL-U 标注句 ref"
