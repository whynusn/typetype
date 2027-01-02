"""DSL 词典 .dsl/.dsl.dz 导入（ADR-938）。

盘点：DSL 电子词典（ABBYY Lingvo /
GoldenDict 的词典源文本，顶格词头 +
tab 缩进释义、[m1]/[b] 等标记，.dsl.dz
为 dictzip 压缩形）全路不认——词条与释
义只能在词典软件里逐条复制。改：手写
有界解析（UTF-16 带 BOM/UTF-8/GB18030
解码、#NAME 卷首、多同义词词头共用释
义体、标记剥掉留文字、[s] 资源与注释
整段跳过、~ 还原首词头），词条与释义
抽单个纯文本 .txt 进同一缓存与文本预
览队列，顶层拖放/粘贴/命令行/转发、文
本对话框、文件夹内成员都认；只有词头
没有释义不认，压缩包内成员不递归。测
试数据手写 DSL 文本（与真实文件同形）。
"""

import gzip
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


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return _read(groups[0][1][0]).splitlines()


_BASIC = (
    '#NAME "测试词典"\n'
    '#INDEX_LANGUAGE "Chinese"\n'
    '#INCLUDE "other.dsl"\n'
    "\n"
    "苹果\n"
    "红富士\n"
    "\t[m1][b]~[/b] [t]píng guǒ[/t] 一种水果[/m]\n"
    "\t[s]apple.wav[/s][ex]吃~[/ex] {{注释}} [*]隐藏[/*] [ref]香蕉[/ref]\n"
    "\n"
    "香蕉\n"
    "\t黄色水果\n"
)
_BASIC_LINES = [
    "测试词典",
    "苹果",
    "红富士",
    "苹果 píng guǒ 一种水果",
    "吃苹果 香蕉",
    "香蕉",
    "黄色水果",
]


def test_utf16_name_synonyms_and_markup(tmp_path):
    # Lingvo 形 UTF-16LE 带 BOM；多词头共用释义体、序保真。
    path = tmp_path / "a.dsl"
    path.write_bytes(_BASIC.encode("utf-16"))
    assert _lines(path) == _BASIC_LINES


def test_utf8_braces_escapes_space_indent_and_unknown_tags(tmp_path):
    path = tmp_path / "a.dsl"
    path.write_text(
        "look{ing} up\n"
        "  [p]动词[/p] [trn]查找[/trn] [foo]未知标记[/foo] "
        "[c red]红色[/c] \\[注\\] \\{字\\} a[']pple\n"
        "\n"
        "跨行注释词\n"
        "\t释义前 {{注释开始\n"
        "\t注释结束}} 释义后 [*]隐藏开始\n"
        "\t隐藏结束[/*] 尾巴\n",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "looking up",
        "动词 查找 未知标记 红色 [注] {字} apple",
        "跨行注释词",
        "释义前",
        "释义后",
        "尾巴",
    ]


def test_gb18030_without_bom(tmp_path):
    path = tmp_path / "a.dsl"
    path.write_bytes(_BASIC.encode("gb18030"))
    assert _lines(path) == _BASIC_LINES


def test_dictzip_and_uppercase_suffix(tmp_path):
    path = tmp_path / "a.DSL.DZ"
    path.write_bytes(gzip.compress(_BASIC.encode("utf-8")))
    assert _lines(path) == _BASIC_LINES


def test_headword_only_resource_only_and_empty_rejected(tmp_path):
    headword_only = tmp_path / "a.dsl"
    headword_only.write_text('#NAME "空词典"\n\n苹果\n香蕉\n', encoding="utf-8")
    assert classify_import_urls([headword_only.as_uri()]) == []
    resource_only = tmp_path / "b.dsl"
    resource_only.write_text("苹果\n\t[s]apple.wav[/s]\n", encoding="utf-8")
    assert classify_import_urls([resource_only.as_uri()]) == []
    empty = tmp_path / "c.dsl"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []
    bad_dz = tmp_path / "d.dsl.dz"
    bad_dz.write_bytes(b"not gzip at all")
    assert classify_import_urls([bad_dz.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    dsl = folder / "2.dsl"
    dsl.write_text("词\n\t夹内释义\n", encoding="utf-8")
    (folder / "3.dsl").write_text("只有词头\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), dsl.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_dsl_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.dsl", "词\n\t包内释义\n")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    path = tmp_path / "big.dsl"
    path.write_text(
        "".join(f"词{i}\n\t释义{i}\n\n" for i in range(60_000)),
        encoding="utf-8",
    )
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[:2] == ["词0", "释义0"]
    assert lines[-2:] == ["词49999", "释义49999"]


def test_cli_dsl_accepted_bad_and_cap(tmp_path):
    path = tmp_path / "a.dsl"
    path.write_text("词\n\t释义\n", encoding="utf-8")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "DSL 词典 .dsl/.dsl.dz" in usage_text("0.0.0")

    bad = tmp_path / "bad.dsl"
    bad.write_text("只有词头\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "DSL 词典里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个DSL 词典" in decision.stderr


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


def test_text_dialog_dsl_expands_and_filter_lists_it(tmp_path):
    path = tmp_path / "a.dsl"
    path.write_text("词\n\t释义\n", encoding="utf-8")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.dsl *.dsl.dz" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_dsl(tmp_path):
    path = tmp_path / "a.dsl.dz"
    path.write_bytes(gzip.compress("词\n\t释义\n".encode()))
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
