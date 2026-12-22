"""XDXF 词典 .xdxf/.xdxf.dz 导入（ADR-940）。

盘点：XDXF 电子词典（XML 词典交换格
式、GoldenDict 同样以此分发词典，
lexicon 装 ar 词条、k 词头、def 释
义，visual/logical 两形）全路不认
——词条与释义只能在词典软件里逐条复
制。改：ElementTree 有界解析
（full_name 作卷首、description 与缩
略语全称表不进正文、结构标签分行、行
内标记剥掉留文字），词条与释义抽单个
纯文本 .txt 进同一缓存与文本预览队
列，顶层拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；根不是
xdxf/只有词头没有释义不认，压缩包内
成员不递归。测试数据手写 XDXF（与真
实文件同形）。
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

_BASIC = """<?xml version="1.0" encoding="UTF-8"?>
<xdxf lang_from="ENG" lang_to="CHI" format="visual">
<full_name>测试词典</full_name>
<description>词典说明不进正文</description>
<abbreviations><abr_def><k>n.</k><v>noun</v></abr_def></abbreviations>
<lexicon>
<ar><k>apple</k><def><tr>[ˈæpl]</tr> <gr>n.</gr> 一种水果<br/>第二行释义<ex>eat an apple 吃苹果</ex>参见 <kref>banana</kref> 与 <iref href="https://example.invalid">外链</iref></def></ar>
<ar><k>cat</k><k>kitty</k><def><dtrn>猫</dtrn><ex><ex_orig>a cat</ex_orig><ex_transl>一只猫</ex_transl></ex><sr><kref>dog</kref></sr></def></ar>
<ar><k>apple</k><def>苹果公司</def></ar>
<ar><k>lonely</k></ar>
</lexicon>
</xdxf>
"""
_BASIC_LINES = [
    "测试词典",
    "apple",
    "[ˈæpl] n. 一种水果",
    "第二行释义",
    "eat an apple 吃苹果",
    "参见 banana 与 外链",
    "cat",
    "kitty",
    "猫",
    "a cat",
    "一只猫",
    "dog",
    "apple",
    "苹果公司",
]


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


def test_visual_logical_full_name_and_duplicate_headwords(tmp_path):
    path = tmp_path / "a.xdxf"
    path.write_text(_BASIC, encoding="utf-8")
    assert _lines(path) == _BASIC_LINES


def test_dictzip_gbk_and_uppercase_suffix(tmp_path):
    xml = (
        '<?xml version="1.0" encoding="GBK"?>'
        "<xdxf><lexicon>"
        "<ar><k>苹果</k><def>一种水果</def></ar>"
        "<ar><k>香蕉</k><def>黄色水果</def></ar>"
        "</lexicon></xdxf>"
    )
    path = tmp_path / "A.XDXF.DZ"
    path.write_bytes(gzip.compress(xml.encode("gbk")))
    assert _lines(path) == ["苹果", "一种水果", "香蕉", "黄色水果"]


def test_wrong_root_bad_xml_and_entity_rejected(tmp_path):
    wrong = tmp_path / "a.xdxf"
    wrong.write_text(
        "<dictionary><lexicon><ar><k>词</k><def>释义</def></ar></lexicon></dictionary>",
        encoding="utf-8",
    )
    assert classify_import_urls([wrong.as_uri()]) == []

    bad = tmp_path / "b.xdxf"
    bad.write_text("<xdxf><lexicon><ar><k>词</k>", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    entity = tmp_path / "c.xdxf"
    entity.write_text(
        '<?xml version="1.0"?><!DOCTYPE xdxf [<!ENTITY x "释义">]>'
        "<xdxf><lexicon><ar><k>词</k><def>&x;</def></ar></lexicon></xdxf>",
        encoding="utf-8",
    )
    assert classify_import_urls([entity.as_uri()]) == []


def test_headword_only_metadata_only_empty_and_bad_dz_rejected(tmp_path):
    headword_only = tmp_path / "a.xdxf"
    headword_only.write_text(
        "<xdxf><lexicon><ar><k>apple</k></ar></lexicon></xdxf>",
        encoding="utf-8",
    )
    assert classify_import_urls([headword_only.as_uri()]) == []

    metadata_only = tmp_path / "b.xdxf"
    metadata_only.write_text(
        "<xdxf><full_name>空词典</full_name><lexicon></lexicon></xdxf>",
        encoding="utf-8",
    )
    assert classify_import_urls([metadata_only.as_uri()]) == []

    empty = tmp_path / "c.xdxf"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []

    bad_dz = tmp_path / "d.xdxf.dz"
    bad_dz.write_bytes(b"not gzip at all")
    assert classify_import_urls([bad_dz.as_uri()]) == []


def test_empty_def_and_missing_headword_skipped_others_kept(tmp_path):
    path = tmp_path / "a.xdxf"
    path.write_text(
        "<xdxf><lexicon>"
        "<ar><k>empty</k><def>  </def></ar>"
        "<ar><def>无词头释义</def></ar>"
        "<ar><k>apple</k><def>一种水果</def></ar>"
        "</lexicon></xdxf>",
        encoding="utf-8",
    )
    assert _lines(path) == ["apple", "一种水果"]

    direct = tmp_path / "b.xdxf"
    direct.write_text(
        "<xdxf><ar><k>词</k><def>无 lexicon 包裹的释义</def></ar></xdxf>",
        encoding="utf-8",
    )
    assert _lines(direct) == ["词", "无 lexicon 包裹的释义"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    xdxf_path = folder / "2.xdxf"
    xdxf_path.write_text(
        "<xdxf><lexicon><ar><k>词</k><def>夹内释义</def></ar></lexicon></xdxf>",
        encoding="utf-8",
    )
    (folder / "3.xdxf").write_text("<xdxf><lexicon>", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), xdxf_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_xdxf_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(
            "a.xdxf",
            "<xdxf><lexicon><ar><k>词</k><def>包内释义</def></ar></lexicon></xdxf>",
        )
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    articles = "".join(
        f"<ar><k>词{i}</k><def>释义{i}</def></ar>" for i in range(60_000)
    )
    path = tmp_path / "big.xdxf"
    path.write_text(f"<xdxf><lexicon>{articles}</lexicon></xdxf>", encoding="utf-8")
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[:2] == ["词0", "释义0"]
    assert lines[-2:] == ["词49999", "释义49999"]


def test_cli_xdxf_accepted_bad_and_cap(tmp_path):
    path = tmp_path / "a.xdxf"
    path.write_text(
        "<xdxf><lexicon><ar><k>词</k><def>释义</def></ar></lexicon></xdxf>",
        encoding="utf-8",
    )
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "XDXF 词典 .xdxf/.xdxf.dz" in usage_text("0.0.0")

    bad = tmp_path / "bad.xdxf"
    bad.write_text("<xdxf><lexicon>", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "XDXF 词典里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个XDXF 词典" in decision.stderr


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


def test_text_dialog_xdxf_expands_and_filter_lists_it(tmp_path):
    path = tmp_path / "a.xdxf"
    path.write_text(
        "<xdxf><lexicon><ar><k>词</k><def>释义</def></ar></lexicon></xdxf>",
        encoding="utf-8",
    )
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.index *.xdxf *.xdxf.dz" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_xdxf(tmp_path):
    path = tmp_path / "a.xdxf.dz"
    path.write_bytes(
        gzip.compress(
            "<xdxf><lexicon><ar><k>词</k><def>释义</def></ar></lexicon></xdxf>".encode()
        )
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
