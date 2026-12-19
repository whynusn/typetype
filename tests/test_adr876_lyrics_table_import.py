""".lrc 歌词与 .csv/.tsv 表格抽正文导入（ADR-876）。

盘点：导入线把文件夹/压缩包/单文件压缩/电子书/
办公文档/网页/RTF/PDF/字幕全认，唯独 .lrc 歌词
与 .csv/.tsv 表格全路不认；歌词改扩展名当 txt
会把时间戳与元数据标签一起打，Excel/词典导出
的生词表只能先另存 txt 且引号逗号全进正文。改：
分类单点只抽歌词/单元格为单个纯文本 .txt 进同
一缓存与文本预览队列，顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；无歌词/全空
走既有空包承接面，压缩包内成员不递归。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import unquote

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls

_LRC = (
    "[ti:歌名]\n[ar:歌手]\n[offset:+500]\n"
    "[00:10.00][00:30.00]副歌重复\n"
    "[00:05.00]第一句\n"
    "[00:20.50]第二句\n"
    "[00:25.00]\n"
    "[Chorus]\n"
    "制作：某某\n"
)

_CSV = (
    "单词,释义,例句\n"
    'apple,苹果,"I eat, daily"\n'
    "banana,,香蕉\n"
    ",,\n"
    'cherry,樱桃,"第一行\n第二行"\n'
    'say,"他说""你好""",\n'
)


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def test_lrc_metadata_skipped_and_chorus_expanded_in_time_order(tmp_path):
    doc = tmp_path / "song.lrc"
    doc.write_text(_LRC, encoding="utf-8")
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["song.txt"])]
    # 元数据/段落标记/制作散行/空歌词行不进正文；
    # 多时间戳副歌按演唱序展开两次。
    assert _read(groups[0][1][0]) == "第一句\n副歌重复\n第二句\n副歌重复\n"


def test_lrc_word_timestamps_and_colon_fraction_stripped(tmp_path):
    doc = tmp_path / "karaoke.lrc"
    doc.write_text(
        "[00:01:00]<00:01:00>逐<00:01:50>字<00:02:00>歌词\n"
        "[00:03]无小数秒\n"
        "[00:04.00]啦啦\n"
        "[00:06.00]啦啦\n",
        encoding="utf-8",
    )
    groups = classify_import_urls([doc.as_uri()])
    # 相邻重复歌词照留（重复唱是歌词本身）。
    assert _read(groups[0][1][0]) == "逐字歌词\n无小数秒\n啦啦\n啦啦\n"


def test_lrc_untimed_only_keeps_plain_lines(tmp_path):
    doc = tmp_path / "plain.lrc"
    doc.write_text("[ti:歌名]\n第一行歌词\n第二行歌词\n", encoding="utf-8")
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "第一行歌词\n第二行歌词\n"


def test_gbk_lyrics_and_table_decode(tmp_path):
    lrc = tmp_path / "gbk.lrc"
    lrc.write_bytes("[00:01.00]中文歌词\n".encode("gbk"))
    groups = classify_import_urls([lrc.as_uri()])
    assert _read(groups[0][1][0]) == "中文歌词\n"

    # Excel 中文 CSV 常见 GBK；UTF-8 BOM 不进正文。
    csv_doc = tmp_path / "gbk.csv"
    csv_doc.write_bytes("单词,释义\napple,苹果\n".encode("gbk"))
    groups = classify_import_urls([csv_doc.as_uri()])
    assert _read(groups[0][1][0]) == "单词\t释义\napple\t苹果\n"

    bom = tmp_path / "bom.csv"
    bom.write_bytes(b"\xef\xbb\xbf" + "apple,苹果\n".encode("utf-8"))
    groups = classify_import_urls([bom.as_uri()])
    assert _read(groups[0][1][0]) == "apple\t苹果\n"


def test_csv_quotes_empty_cells_and_blank_rows(tmp_path):
    doc = tmp_path / "words.csv"
    doc.write_text(_CSV, encoding="utf-8")
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["words.txt"])]
    # 引号内逗号/换行/双引号还原，中间空位保列
    # 对齐，行尾空位去掉，整行全空跳过。
    assert _read(groups[0][1][0]) == (
        "单词\t释义\t例句\n"
        "apple\t苹果\tI eat, daily\n"
        "banana\t\t香蕉\n"
        "cherry\t樱桃\t第一行 第二行\n"
        'say\t他说"你好"\n'
    )


def test_tsv_tab_delimited_quotes_are_content(tmp_path):
    doc = tmp_path / "words.tsv"
    doc.write_text('apple\t"苹果"\nbanana\t香蕉\t\n', encoding="utf-8")
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == 'apple\t"苹果"\nbanana\t香蕉\n'


def test_csv_long_cell_over_stdlib_field_limit(tmp_path):
    doc = tmp_path / "long.csv"
    long_cell = "文" * 200_000
    doc.write_text(f"标题,{long_cell}\n", encoding="utf-8")
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == f"标题\t{long_cell}\n"


def test_lyrics_and_table_in_folder_at_position_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    (folder / "b.lrc").write_text(_LRC, encoding="utf-8")
    (folder / "bad.csv").write_text(",,\n,,\n", encoding="utf-8")
    (folder / "c.csv").write_text(_CSV, encoding="utf-8")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt", "c.txt", "d.txt"])]


def test_bad_blank_and_missing_classify_empty(tmp_path):
    meta_only = tmp_path / "meta.lrc"
    meta_only.write_text("[ti:歌名]\n[ar:歌手]\n", encoding="utf-8")
    blank = tmp_path / "blank.tsv"
    blank.write_text("\t\t\n\n", encoding="utf-8")
    for doc in (meta_only, blank):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.lrc").as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.csv").as_uri()]) == []


def test_folder_plus_same_table_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = folder / "words.csv"
    doc.write_text(_CSV, encoding="utf-8")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["words.txt"])]


def test_lyrics_and_table_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("inner.lrc", _LRC)
        bundle.writestr("inner.csv", _CSV)
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_lyrics_and_table_accepted_bad_and_cap(tmp_path):
    lrc = tmp_path / "a.lrc"
    lrc.write_text(_LRC, encoding="utf-8")
    decision = evaluate_cli_args([str(lrc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(lrc),)
    assert ".lrc" in usage_text("0.0.0")
    assert ".csv" in usage_text("0.0.0")

    csv_doc = tmp_path / "a.csv"
    csv_doc.write_text(_CSV, encoding="utf-8")
    decision = evaluate_cli_args([str(csv_doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(csv_doc),)

    bad_lrc = tmp_path / "bad.lrc"
    bad_lrc.write_text("[ti:只有元数据]\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad_lrc)], "0.0.0")
    assert decision.exit_code == 2
    assert "歌词文件里没有可导入的文本" in decision.stderr

    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text(",,\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad_csv)], "0.0.0")
    assert decision.exit_code == 2
    assert "表格文件里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(lrc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个歌词文件" in decision.stderr

    decision = evaluate_cli_args([str(csv_doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个表格文件" in decision.stderr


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


def test_text_dialog_lyrics_expands_and_filter_lists_them(tmp_path):
    doc = tmp_path / "a.lrc"
    doc.write_text(_LRC, encoding="utf-8")
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.lrc" in _FakeFileDialog.filters[0]
    assert "*.csv" in _FakeFileDialog.filters[0]
    assert "*.tsv" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选歌词/表格不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []
    csv_doc = tmp_path / "a.csv"
    csv_doc.write_text(_CSV, encoding="utf-8")
    assert Bridge._dialog_import_paths([str(csv_doc)], "font") == []


def test_bridge_open_import_url_accepts_lyrics_and_table(tmp_path):
    lrc = tmp_path / "a.lrc"
    lrc.write_text(_LRC, encoding="utf-8")
    csv_doc = tmp_path / "a.tsv"
    csv_doc.write_text("apple\t苹果\n", encoding="utf-8")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(lrc)) == lrc.resolve().as_uri()
    assert bridge._open_import_url(str(csv_doc)) == csv_doc.resolve().as_uri()
