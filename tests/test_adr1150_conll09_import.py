"""CoNLL-2009 .conll09 导入（ADR-1150）。

盘点：语音/标注族已认
至 CoNLL-X .conllx，唯
CoNLL-2009 语义角色标
注形 .conll09 全路不认
（与 .conllx 十列依存
区分）。严格对账单元：
制表符十四列固定列加
每谓词一列 APRED、句
内列数一致且多出列数
恰等于谓词数、ID 逐句
递增、每句恰一个
root、HEAD/PHEAD 句内
对账、PRED 与
FILLPRED 同有同无；空
格分列、列数不齐、谓
词列对不上、ID 跳号、
双根整份拒绝，标注抽
成单个纯文本 .txt 进同
一缓存与文本预览队
列，不做语义分析；顶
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
    "1\t张三\t张三\t张三\tNR\tNR\t_\t_\t4\t4\tsubj\tsubj\t_\t_\tA0\n"
    "2\t在\t在\t在\tP\tP\t_\t_\t4\t4\tprep\tprep\t_\t_\tAM-LOC\n"
    "3\t某某公司\t某某公司\t某某公司\tNN\tNN\t_\t_\t2\t2\tpobj\tpobj\t_\t_\t_\n"
    "4\t工作\t工作\t工作\tVV\tVV\t_\t_\t0\t0\troot\troot\tY\t工作.01\t_\n"
    "5\t。\t。\t。\tPU\tPU\t_\t_\t4\t4\tpunct\tpunct\t_\t_\t_\n"
    "\n"
    "1\t他\t他\t他\tPN\tPN\tperson=3|number=sg\t_\t2\t2\tsubj\tsubj\t_\t_\n"
    "2\t来了\t来\t来\tVV\tVV\t_\t_\t0\t0\tROOT\tROOT\t_\t_\n"
)
_EXPECTED = [
    "CoNLL-2009 标注 ref",
    "句子：张三 在 某某公司 工作 。",
    "标注：1/张三/张三/张三/NR/NR/_/_/4/4/subj/subj/_/_/A0 "
    "2/在/在/在/P/P/_/_/4/4/prep/prep/_/_/AM-LOC "
    "3/某某公司/某某公司/某某公司/NN/NN/_/_/2/2/pobj/pobj/_/_/_ "
    "4/工作/工作/工作/VV/VV/_/_/0/0/root/root/Y/工作.01/_ "
    "5/。/。/。/PU/PU/_/_/4/4/punct/punct/_/_/_",
    "句子：他 来了",
    "标注：1/他/他/他/PN/PN/person=3|number=sg/_/2/2/subj/subj/_/_ "
    "2/来了/来/来/VV/VV/_/_/0/0/ROOT/ROOT/_/_",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_conll09(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLL09")
    assert _lines(path) == _EXPECTED


def test_gbk_conll09(tmp_path):
    document = _DOCUMENT.replace("张三", "李四")
    path = tmp_path / "ref.conll09"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "CoNLL-2009 标注 ref"
    assert "句子：李四 在 某某公司 工作 。" in lines


def test_bad_shape_rejected(tmp_path):
    row = "1\t张三\t张三\t张三\tNR\tNR\t_\t_\t0\t0\troot\troot\t_\t_\n"
    cases = {
        "empty.conll09": "",
        "space.conll09": "1 张三 张三 张三 NR NR _ _ 0 0 root root _ _\n",
        "thirteen.conll09": "1\t张三\t张三\t张三\tNR\tNR\t_\t_\t0\t0\troot\troot\t_\n",
        "id-skip.conll09": row.replace("1\t", "2\t", 1),
        "no-root.conll09": row.replace("\t0\t0\troot", "\t1\t1\tsubj"),
        "two-roots.conll09": row
        + "2\t工作\t工作\t工作\tVV\tVV\t_\t_\t0\t0\troot\troot\t_\t_\n",
        "head-out.conll09": row.replace("\t0\t0\troot", "\t9\t9\troot"),
        "root-deprel.conll09": row.replace("\troot\troot", "\tsubj\tsubj"),
        "phead-pair.conll09": row.replace("\t0\t0\troot\troot", "\t0\t_\troot\troot"),
        "form-blank.conll09": row.replace("1\t张三", "1\t_"),
        "apred-extra.conll09": row.rstrip("\n") + "\tA0\n",
        "apred-missing.conll09": row.replace("\t_\t_\n", "\tY\t工作.01\n"),
        "pred-pair.conll09": row.replace("\t_\t_\n", "\tY\t_\t_\n"),
        "fillpred.conll09": row.replace("\t_\t_\n", "\tN\t_\n"),
        "role.conll09": row.replace("\t_\t_\n", "\tY\t工作.01\ta0\n"),
        "width-mix.conll09": row
        + "2\t工作\t工作\t工作\tVV\tVV\t_\t_\t1\t1\tdep\tdep\t_\t_\t_\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.conll09")
    (folder / "3.conll09").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_conll09_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.conll09")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.conll09")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_conll09_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.conll09")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CoNLL-2009 .conll09" in usage_text("0.0.0")

    bad = tmp_path / "bad.conll09"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CoNLL-2009 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CoNLL-2009" in decision.stderr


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


def test_text_dialog_conll09_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.conll09")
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
    path = _write_doc(tmp_path / "ref.CONLL09")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "CoNLL-2009 标注 ref"
