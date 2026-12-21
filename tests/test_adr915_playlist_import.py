"""播放列表曲目文字导入（ADR-915）。

盘点：地理标注认 .kml/.kmz/.gpx、歌词认
.lrc、MIDI 认歌词事件，唯播放列表
.m3u/.m3u8/.pls/.cue/.xspf/.asx 全路不
认，歌单与整轨分轨表里的曲名/艺人/专辑
只能在播放器里逐条复制。改：曲目文字抽
单个纯文本 .txt 进同一缓存与文本预览队
列，顶层拖放/粘贴/命令行/转发、文本对
话框、文件夹内成员都认；无曲目文字走既
有空包承接面，压缩包内成员不递归，路径
/链接/时长从不进正文、远程地址从不抓取。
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


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def _write(tmp_path, name, content):
    path = tmp_path / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def test_m3u_playlist_group_extinf_and_stem_fallback(tmp_path):
    body = (
        "#EXTM3U\n#PLAYLIST:我的歌单\n#EXTGRP:华语\n"
        "#EXTINF:213,周杰伦 - 青花瓷\n#EXTALB:叶惠美\n"
        "music/qing.mp3\n"
        "#EXTINF:180,稻香\nmusic/dao.flac\n"
        "music/01.简单爱.flac\n"
    )
    doc = _write(tmp_path, "songs.m3u", body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == (
        "我的歌单\n\n华语\n\n周杰伦 - 青花瓷\n叶惠美\n\n稻香\n\n01.简单爱\n"
    )


def test_m3u_iptv_attributes_group_and_title_commas(tmp_path):
    body = (
        "#EXTM3U\n"
        '#EXTINF:-1 tvg-name="新闻" group-title="电视,综合",'
        "CCTV-1, 综合频道\nhttps://example.com/live\n"
        '#EXTINF:-1 tvg-name="新闻" group-title="电视,综合",\n'
        "https://example.com/other\n"
    )
    doc = _write(tmp_path, "tv.m3u8", body)
    groups = classify_import_urls([doc.as_uri()])
    # 标题取引号外首个逗号之后（标题内逗号
    # 照留）；无标题时 tvg-name 顶上；同组
    # 段首只出一次，链接地址不进正文。
    assert _read(groups[0][1][0]) == "电视,综合\n\nCCTV-1, 综合频道\n\n新闻\n"


def test_m3u_hls_segments_do_not_impersonate_tracks(tmp_path):
    body = (
        "#EXTM3U\n#EXT-X-VERSION:3\n"
        '#EXT-X-MEDIA:TYPE=AUDIO,NAME="中文音轨",URI="a.m3u8"\n'
        "#EXTINF:10,no desc\nseg001.ts\n"
        "#EXTINF:10,第一章\nseg002.ts\n"
        "#EXT-X-ENDLIST\n"
    )
    doc = _write(tmp_path, "stream.m3u8", body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "中文音轨\n\n第一章\n"


def test_m3u_gbk_encoding_and_windows_paths(tmp_path):
    body = "#EXTM3U\r\n#EXTINF:200,青花瓷\r\nC:\\音乐\\青花瓷.mp3\r\n"
    doc = _write(tmp_path, "gbk.m3u", body.encode("gbk"))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "青花瓷\n"


def test_m3u_nested_playlist_entry_not_recursive(tmp_path):
    body = "#EXTM3U\n#EXTINF:-1,子歌单\nother.m3u\n#EXTINF:-1,真曲目\na.mp3\n"
    doc = _write(tmp_path, "a.m3u", body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "真曲目\n"


def test_pls_entries_in_number_order_with_stem_fallback(tmp_path):
    body = (
        "[playlist]\nFile2=music/%E7%A8%BB%E9%A6%99.flac\n"
        "Length2=223\nFile1=a.mp3\nTitle1=青花瓷\n"
        "NumberOfEntries=2\nVersion=2\n"
    )
    doc = _write(tmp_path, "a.pls", body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "青花瓷\n\n稻香\n"


def test_cue_album_header_tracks_and_performer_dedupe(tmp_path):
    body = (
        'REM GENRE "流行"\nREM DATE 2007\n'
        'PERFORMER "周杰伦"\nTITLE "我很忙"\n'
        'FILE "disc.flac" WAVE\n'
        "  TRACK 01 AUDIO\n"
        '    TITLE "牛仔很忙"\n    PERFORMER "周杰伦"\n'
        "    INDEX 01 00:00:00\n"
        "  TRACK 02 AUDIO\n"
        '    TITLE "彩虹"\n    SONGWRITER "周杰伦"\n'
        '    REM COMMENT "慢歌"\n'
        "  TRACK 03 DATA\n"
        '    TITLE "数据轨"\n'
    )
    doc = _write(tmp_path, "disc.cue", body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == (
        "我很忙\n周杰伦\n流行\n2007\n\n牛仔很忙\n\n彩虹\n周杰伦\n慢歌\n"
    )


def test_cue_gbk_encoding(tmp_path):
    body = (
        'PERFORMER "周杰伦"\nTITLE "叶惠美"\n'
        'FILE "disc.wav" WAVE\n  TRACK 01 AUDIO\n'
        '    TITLE "以父之名"\n'
    )
    doc = _write(tmp_path, "disc.cue", body.encode("gbk"))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "叶惠美\n周杰伦\n\n以父之名\n"


def test_xspf_header_tracks_and_links_skipped(tmp_path):
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<playlist xmlns="http://xspf.org/ns/0/" version="1">'
        "<title>我的歌单</title><creator>阿明</creator>"
        "<trackList><track><title>青花瓷</title>"
        "<creator>周杰伦</creator><album>叶惠美</album>"
        "<annotation>天青色等烟雨</annotation>"
        "<location>file:///music/qing.mp3</location></track>"
        "<track><location>https://example.com/x.mp3</location>"
        "</track></trackList></playlist>"
    )
    doc = _write(tmp_path, "a.xspf", body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == (
        "我的歌单\n阿明\n\n青花瓷\n周杰伦\n叶惠美\n天青色等烟雨\n"
    )


def test_asx_header_entries_in_repeat_and_refs_skipped(tmp_path):
    body = (
        '<ASX version="3.0"><Title>电台精选</Title>'
        "<Author>电台</Author><Copyright>版权所有</Copyright>"
        "<Repeat><Entry><Title>节目一</Title>"
        "<Author>主播甲</Author><Abstract>本期主题</Abstract>"
        '<Ref href="https://example.com/one"/></Entry>'
        "<Entry><Title>节目二</Title>"
        '<Ref href="https://example.com/two"/></Entry>'
        "</Repeat></ASX>"
    )
    doc = _write(tmp_path, "radio.asx", body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == (
        "电台精选\n电台\n\n节目一\n主播甲\n本期主题\n\n节目二\n"
    )


def test_playlist_track_count_cap(tmp_path):
    body = "#EXTM3U\n" + "".join(
        f"#EXTINF:1,曲目{i}\n{i}.mp3\n" for i in range(100_005)
    )
    doc = _write(tmp_path, "many.m3u", body)
    groups = classify_import_urls([doc.as_uri()])
    lines = [line for line in _read(groups[0][1][0]).splitlines() if line]
    assert len(lines) == 100_000
    assert lines[0] == "曲目0"
    assert lines[-1] == "曲目99999"


def test_playlist_bad_empty_missing_return_empty(tmp_path):
    only_header = _write(tmp_path, "a.m3u", "#EXTM3U\n#PLAYLIST:只有名字\n")
    plain_text = _write(tmp_path, "b.m3u", "这不是播放列表\n只是几行字\n")
    only_links = _write(tmp_path, "c.m3u8", "#EXTM3U\nhttps://example.com/stream\n")
    ini_not_pls = _write(tmp_path, "d.pls", "[other]\nTitle1=甲\n")
    cue_no_tracks = _write(tmp_path, "e.cue", 'TITLE "只有专辑名"\n')
    cue_no_titles = _write(
        tmp_path,
        "f.cue",
        'FILE "a.flac" WAVE\n  TRACK 01 AUDIO\n    INDEX 01 00:00:00\n',
    )
    wrong_root_xspf = _write(tmp_path, "g.xspf", "<html><body>网页</body></html>")
    xspf_header_only = _write(
        tmp_path,
        "h.xspf",
        '<playlist xmlns="http://xspf.org/ns/0/">'
        "<title>只有标题</title><trackList/></playlist>",
    )
    wrong_root_asx = _write(tmp_path, "i.asx", "<playlist><title>甲</title></playlist>")
    for doc in (
        only_header,
        plain_text,
        only_links,
        ini_not_pls,
        cue_no_tracks,
        cue_no_titles,
        wrong_root_xspf,
        xspf_header_only,
        wrong_root_asx,
    ):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.m3u").as_uri()]) == []


def test_playlist_uppercase_suffix(tmp_path):
    doc = _write(tmp_path, "SONGS.M3U", "#EXTM3U\n#EXTINF:1,大写后缀\na.mp3\n")
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "大写后缀\n"


def test_playlist_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    _write(folder, "02-songs.m3u", "#EXTM3U\n#EXTINF:1,曲目\na.mp3\n")
    (folder / "03-bad.cue").write_bytes(b"not cue")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["01-序.txt", "02-songs.txt", "04-尾.txt"])]


def test_folder_plus_same_playlist_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "songs.m3u", "#EXTM3U\n#EXTINF:1,曲目\na.mp3\n")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["songs.txt"])]


def test_playlist_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path, "inner.m3u", "#EXTM3U\n#EXTINF:1,曲目\na.mp3\n")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.m3u")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_playlist_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.m3u", "#EXTM3U\n#EXTINF:1,曲目\na.mp3\n")
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".m3u/.m3u8/.pls/.cue/.xspf/.asx" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.cue", "not cue")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "播放列表里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个播放列表文件" in decision.stderr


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


def test_text_dialog_playlist_expands_and_filter_lists_it(tmp_path):
    doc = _write(
        tmp_path, "a.cue", 'FILE "a.flac" WAVE\n  TRACK 01 AUDIO\n    TITLE "曲目"\n'
    )
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.m3u" in _FakeFileDialog.filters[0]
    assert "*.cue" in _FakeFileDialog.filters[0]
    assert "*.xspf" in _FakeFileDialog.filters[0]
    assert "*.asx" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_playlist(tmp_path):
    doc = _write(tmp_path, "a.m3u", "#EXTM3U\n#EXTINF:1,曲目\na.mp3\n")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
