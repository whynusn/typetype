"""CoNLL-X .conllx 导入（ADR-1149）。

盘点：语音/标注族已认
至 MRG .mrg，唯 CoNLL-X
依存标注形 .conllx 全路
不认（与 .conll/.conllu
区分）。严格对账单元：
制表符恰十列、ID 逐句
递增、每句恰一个 root、
HEAD/PHEAD 句内对账；
空格分列、列数不齐、
ID 跳号、双根整份拒
绝，标注抽成单个纯文
本 .txt 进同一缓存与
文本预览队列，不做句
法分析；顶层拖放/粘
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
    "1\t张三\t张三\tNR\tNR\t_\t4\tsubj\t_\t_\n"
    "2\t在\t在\tP\tP\t_\t4\tprep\t_\t_\n"
    "3\t某某公司\t某某公司\tNN\tNN\t_\t2\tpobj\t_\t_\n"
    "4\t工作\t工作\tVV\tVV\t_\t0\troot\t0\troot\n"
    "5\t。\t。\tPU\tPU\t_\t4\tpunct\t_\t_\n"
    "\n"
    "1\t他\t他\tPN\tPN\tperson=3|number=sg\t2\tsubj\t_\t_\n"
    "2\t来了\t来\tVV\tVV\t_\t0\tROOT\t_\t_\n"
)
_EXPECTED = [
    "CoNLL-X 标注 ref",
    "句子：张三 在 某某公司 工作 。",
    "标注：1/张三/张三/NR/NR/_/4/subj 2/在/在/P/P/_/4/prep "
    "3/某某公司/某某公司/NN/NN/_/2/pobj 4/工作/工作/VV/VV/_/0/root/0/root "
    "5/。/。/PU/PU/_/4/punct",
    "句子：他 来了",
    "标注：1/他/他/PN/PN/person=3|number=sg/2/subj 2/来了/来/VV/VV/_/0/ROOT",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_conllx(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLLX")
    assert _lines(path) == _EXPECTED


def test_gbk_conllx(tmp_path):
    document = _DOCUMENT.replace("张三", "李四")
    path = tmp_path / "ref.conllx"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "CoNLL-X 标注 ref"
    assert "句子：李四 在 某某公司 工作 。" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.conllx": "",
        "space.conllx": "1 张三 张三 NR NR _ 0 root _ _\n",
        "nine.conllx": "1\t张三\t张三\tNR\tNR\t_\t0\troot\t_\n",
        "id-skip.conllx": "2\t张三\t张三\tNR\tNR\t_\t0\troot\t_\t_\n",
        "no-root.conllx": "1\t张三\t张三\tNR\tNR\t_\t1\tsubj\t_\t_\n",
        "two-roots.conllx": (
            "1\t张三\t张三\tNR\tNR\t_\t0\troot\t_\t_\n"
            "2\t工作\t工作\tVV\tVV\t_\t0\troot\t_\t_\n"
        ),
        "head-out.conllx": "1\t张三\t张三\tNR\tNR\t_\t9\troot\t_\t_\n",
        "root-deprel.conllx": "1\t张三\t张三\tNR\tNR\t_\t0\tsubj\t_\t_\n",
        "phead-pair.conllx": "1\t张三\t张三\tNR\tNR\t_\t0\troot\t0\t_\n",
        "form-blank.conllx": "1\t_\t_\tNR\tNR\t_\t0\troot\t_\t_\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.conllx")
    (folder / "3.conllx").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_conllx_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.conllx")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.conllx")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_conllx_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.conllx")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CoNLL-X .conllx" in usage_text("0.0.0")

    bad = tmp_path / "bad.conllx"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CoNLL-X 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CoNLL-X" in decision.stderr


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


def test_text_dialog_conllx_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.conllx")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLLX")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "CoNLL-X 标注 ref"
