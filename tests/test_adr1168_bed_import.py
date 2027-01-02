"""BED .bed 导入（ADR-1168）。

盘点：序列族已认至
GFF3，唯 BED 区间
.bed 全路不认。严格
对账单元：可选
browser/track 头行与
注释、其后 3-12 列
记录（列数一致、厚
段/块列组完整）；抽
成单个纯文本 .txt 进
同一缓存与文本预览
队列，不做坐标换
算；顶层拖放/粘贴/
命令行/转发、文本对
话框、文件夹内成员
都认；压缩包内成员
不递归。测试数据手
写同形结构（含 GBK）。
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
    "browser position chr1:101-900\n"
    'track name="genes" description="基因区间" visibility=pack '
    "color=255,0,0 itemRgb=on\n"
    "# 区间标注 sample\n"
    "chr1\t100\t900\tgene1\t1000\t+\t200\t800\t255,0,0\t2\t100,200,\t0,600,\n"
    "chr1\t1000\t1200\tgene2\t0\t-\t1000\t1200\t0\t1\t200\t0\n"
)
_EXPECTED = [
    "BED 区间句 genes",
    "browser position chr1:101-900",
    'track name="genes" description="基因区间" visibility=pack '
    "color=255,0,0 itemRgb=on",
    "# 区间标注 sample",
    "chr1:100-900 +",
    "gene1 1000",
    "thick 200-800 255,0,0",
    "blocks 2 100,200, 0,600,",
    "chr1:1000-1200 -",
    "gene2 0",
    "thick 1000-1200 0",
    "blocks 1 200 0",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_bed(tmp_path):
    path = _write_doc(tmp_path / "genes.BED")
    assert _lines(path) == _EXPECTED


def test_minimal_bed3(tmp_path):
    path = _write_doc(tmp_path / "genes.bed", "chr2\t0\t9\nchr2\t20\t30\n")
    assert _lines(path)[1:] == ["chr2:0-9", "chr2:20-30"]


def test_gbk_bed(tmp_path):
    document = "# 蛋白区间\nchr1\t0\t9\t基因一\n"
    path = tmp_path / "genes.bed"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path)[1:] == ["# 蛋白区间", "chr1:0-9", "基因一"]


def test_gff3_shape_rejected(tmp_path):
    path = _write_doc(
        tmp_path / "genes.bed",
        "##gff-version 3\nchr1\t.\tgene\t101\t900\t.\t+\t.\tID=gene1\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = "chr1\t100\t900\tgene1\t500\t+\t200\t800\t0\t1\t800\t0\n"
    cases = {
        "empty.bed": "",
        "header-only.bed": 'track name="genes"\n',
        "blank-line.bed": good + "\n",
        "space-separated.bed": "chr1 100 900\n",
        "two-fields.bed": "chr1\t100\n",
        "thirteen-fields.bed": good.rstrip("\n") + "\textra\n",
        "empty-field.bed": "chr1\t\t900\n",
        "start-after-end.bed": "chr1\t900\t100\n",
        "start-equals-end.bed": "chr1\t100\t100\n",
        "start-leading-zero.bed": "chr1\t0100\t900\n",
        "score-too-big.bed": "chr1\t100\t900\tgene1\t1001\n",
        "score-float.bed": "chr1\t100\t900\tgene1\t12.5\n",
        "strand-bad.bed": "chr1\t100\t900\tgene1\t500\t?\n",
        "thick-only.bed": "chr1\t100\t900\tgene1\t500\t+\t200\n",
        "thick-outside.bed": "chr1\t100\t900\tgene1\t500\t+\t50\t800\n",
        "thick-reversed.bed": "chr1\t100\t900\tgene1\t500\t+\t800\t200\n",
        "rgb-bad.bed": "chr1\t100\t900\tgene1\t500\t+\t200\t800\t255,0\n",
        "rgb-too-big.bed": "chr1\t100\t900\tgene1\t500\t+\t200\t800\t256,0,0\n",
        "block-count-only.bed": "chr1\t100\t900\tgene1\t500\t+\t200\t800\t0\t1\n",
        "block-sizes-only.bed": (
            "chr1\t100\t900\tgene1\t500\t+\t200\t800\t0\t1\t800\n"
        ),
        "block-count-mismatch.bed": (
            "chr1\t100\t900\tgene1\t500\t+\t200\t800\t0\t2\t800\t0\n"
        ),
        "block-first-not-zero.bed": (
            "chr1\t100\t900\tgene1\t500\t+\t200\t800\t0\t1\t700\t100\n"
        ),
        "block-overlap.bed": (
            "chr1\t100\t900\tgene1\t500\t+\t200\t800\t0\t2\t500,300\t0,400\n"
        ),
        "block-short-tail.bed": (
            "chr1\t100\t900\tgene1\t500\t+\t200\t800\t0\t1\t700\t0\n"
        ),
        "column-drift.bed": good + "chr1\t1000\t1200\n",
        "track-no-name.bed": "track visibility=pack\n" + good,
        "track-unknown-key.bed": 'track name="g" bogus=1\n' + good,
        "track-dup-key.bed": 'track name="g" name="h"\n' + good,
        "track-bad-visibility.bed": 'track name="g" visibility=wide\n' + good,
        "track-after-record.bed": good + 'track name="g"\n',
        "browser-bad.bed": "browser position chr1\n" + good,
        "browser-after-record.bed": good + "browser hide all\n",
        "second-bad.bed": good + good.replace("\t500\t", "\t5000\t"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.bed")
    (folder / "3.bed").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_bed_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "genes.bed")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "genes.bed")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_bed_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "genes.bed")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "BED .bed" in usage_text("0.0.0")

    bad = tmp_path / "bad.bed"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "BED 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个BED" in decision.stderr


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


def test_text_dialog_bed_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "genes.bed")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["genes.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "genes.BED", "chr2\t0\t9\n")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "BED 区间句 genes"
