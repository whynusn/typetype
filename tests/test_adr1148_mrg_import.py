"""MRG .mrg 导入（ADR-1148）。

盘点：语音/标注族已认
至 CoNLL .conll，唯
Penn Treebank 括号树
标注形 .mrg 全路不认。
严格对账单元：括号配
平、节点须有子节点、
无标签包裹层只包一棵
树、树外无散词、每棵
树至少一个实词叶
（-NONE- 空范畴叶不进
句子）；形态不对整份
拒绝，标注抽成单个纯
文本 .txt 进同一缓存
与文本预览队列，不做
句法分析；顶层拖放/
粘贴/命令行/转发、文
本对话框、文件夹内成
员都认；压缩包内成员
不递归。测试数据手写
同形结构（含 GBK）。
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
    "( (S (NP-SBJ (NNP 张三)) (VP (VV 在) (NP (NN 某某公司)) "
    "(VP (VV 工作))) (PU 。)) )\n"
    "( (IP (NP (PN 他)) (VP (VV 来了) (NP (-NONE- *T*-1)))) )\n"
)
_EXPECTED = [
    "MRG 标注 ref",
    "句子：张三 在 某某公司 工作 。",
    "树：( (S (NP-SBJ (NNP 张三)) (VP (VV 在) (NP (NN 某某公司)) (VP (VV 工作))) (PU 。)))",
    "句子：他 来了",
    "树：( (IP (NP (PN 他)) (VP (VV 来了) (NP (-NONE- *T*-1)))))",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_mrg(tmp_path):
    path = _write_doc(tmp_path / "ref.MRG")
    assert _lines(path) == _EXPECTED


def test_gbk_mrg(tmp_path):
    document = _DOCUMENT.replace("张三", "李四")
    path = tmp_path / "ref.mrg"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "MRG 标注 ref"
    assert "句子：李四 在 某某公司 工作 。" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.mrg": "",
        "plain.mrg": "张三 在 公司 工作\n",
        "unbalanced.mrg": "( (S (NP (NNP 张三)) )\n",
        "extra-close.mrg": "( (S (NNP 张三)) ) )\n",
        "empty-node.mrg": "( (S (NP) (VP (VV 工作))) )\n",
        "stray.mrg": "( (S (NNP 张三)) ) 散词\n",
        "wrapper-two.mrg": "( (S (NNP 张三)) (S (NNP 李四)) )\n",
        "none-only.mrg": "( (S (NP (-NONE- *T*-1))) )\n",
        "label-only.mrg": "( S )\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.mrg")
    (folder / "3.mrg").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_mrg_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.mrg")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.mrg")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_mrg_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.mrg")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "MRG .mrg" in usage_text("0.0.0")

    bad = tmp_path / "bad.mrg"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "MRG 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个MRG" in decision.stderr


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


def test_text_dialog_mrg_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.mrg")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.MRG")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "MRG 标注 ref"
