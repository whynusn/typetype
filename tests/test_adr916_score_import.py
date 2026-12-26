"""乐谱歌词与谱面文字导入（ADR-916）。

盘点：歌词认 .lrc、MIDI 认歌词事件、播
放列表认曲目文字，唯乐谱 .musicxml/.mxl/
.mscz/.mscx 全路不认，歌词与谱面文字只能
在打谱软件里逐音节复制。改：标题/作者/
谱面文字/歌词抽单个纯文本 .txt 进同一缓
存与文本预览队列，顶层拖放/粘贴/命令行/
转发、文本对话框、文件夹内成员都认；无
歌词文字走既有空包承接面，压缩包内成员
不递归，音高/时值/排版/和弦符号从不进
正文。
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


_MUSICXML = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN"
 "http://www.musicxml.org/dtds/partwise.dtd">
<score-partwise version="4.0">
 <work><work-title>青花瓷</work-title></work>
 <identification>
  <creator type="composer">周杰伦</creator>
  <creator type="lyricist">方文山</creator>
 </identification>
 <credit page="1"><credit-words>青花瓷</credit-words></credit>
 <credit page="1"><credit-words>1</credit-words></credit>
 <part-list>
  <score-part id="P1"><part-name>人声</part-name></score-part>
 </part-list>
 <part id="P1">
  <measure number="1">
   <direction><direction-type><words>Moderately</words></direction-type></direction>
   <harmony><root><root-step>C</root-step></root><kind>major</kind></harmony>
   <note><lyric number="1"><syllabic>single</syllabic><text>素</text></lyric>
         <lyric number="2"><syllabic>single</syllabic><text>天</text></lyric></note>
   <note><lyric number="1"><syllabic>single</syllabic><text>胚</text></lyric>
         <lyric number="2"><syllabic>single</syllabic><text>青</text></lyric></note>
   <note><lyric number="1"><syllabic>begin</syllabic><text>勾</text></lyric></note>
   <note><lyric number="1"><syllabic>end</syllabic><text>勒</text></lyric></note>
  </measure>
  <measure number="2">
   <note><lyric number="1"><syllabic>begin</syllabic><text>hel</text></lyric></note>
   <note><lyric number="1"><syllabic>end</syllabic><text>lo</text></lyric></note>
   <note><lyric number="1"><syllabic>single</syllabic><text>world</text></lyric></note>
   <note><lyric number="2"><syllabic>single</syllabic><text>等</text></lyric></note>
   <note><lyric number="2"><syllabic>single</syllabic><text>烟</text></lyric></note>
  </measure>
 </part>
</score-partwise>
"""

_MSCX = """<?xml version="1.0" encoding="UTF-8"?>
<museScore version="4.20"><Score>
 <metaTag name="workTitle">稻香</metaTag>
 <metaTag name="composer">周杰伦</metaTag>
 <metaTag name="copyright">版权所有</metaTag>
 <Part>
  <Staff id="0"><StaffType group="pitched"><name>stdNormal</name></StaffType></Staff>
  <trackName>Voice</trackName><longName>人声</longName>
 </Part>
 <Staff id="0">
  <VBox>
   <Text><style>Title</style><text>稻香</text></Text>
   <Text><style>Composer</style><text>周杰伦 曲</text></Text>
  </VBox>
  <Measure><voice>
   <Tempo><text>♩ = 88</text></Tempo>
   <Chord><Lyrics><syllabic>single</syllabic><text>对</text></Lyrics>
          <Lyrics><verse>1</verse><syllabic>single</syllabic><text>还</text></Lyrics></Chord>
   <Chord><Lyrics><syllabic>single</syllabic><text>这</text></Lyrics>
          <Lyrics><verse>1</verse><syllabic>single</syllabic><text>记</text></Lyrics></Chord>
   <Harmony><root>1</root><text>C</text></Harmony>
   <Dynamic><text>mf</text></Dynamic>
  </voice></Measure>
  <Measure><voice>
   <Chord><Lyrics><syllabic>begin</syllabic><text>世</text></Lyrics></Chord>
   <Chord><Lyrics><syllabic>end</syllabic><text>界</text></Lyrics></Chord>
  </voice></Measure>
 </Staff>
 <lastMeasure><Measure><voice>
  <Chord><Lyrics><text>尾</text></Lyrics></Chord>
 </voice></Measure></lastMeasure>
</Score>
<Excerpt><Score><Staff id="0"><Measure><voice>
 <Chord><Lyrics><text>副</text></Lyrics></Chord>
</voice></Measure></Staff></Score></Excerpt>
</museScore>
"""


def test_musicxml_header_words_and_verses(tmp_path):
    doc = _write(tmp_path, "song.musicxml", _MUSICXML)
    groups = classify_import_urls([doc.as_uri()])
    # 段首曲名/作者（credit 重复标题与页码
    # 不进），direction 文字成块，歌词按段
    # 分块一小节一行：中文连写、Latin 词界
    # 补空格、begin/end 连写不加连字符，
    # 和弦符号不进。
    assert _read(groups[0][1][0]) == (
        "青花瓷\n周杰伦\n方文山\n\nModerately\n\n素胚勾勒\nhello world\n\n天青\n等烟\n"
    )


def test_musicxml_elision_and_melisma_placeholder(tmp_path):
    body = (
        '<score-partwise><part id="P1"><measure>'
        "<note><lyric><syllabic>begin</syllabic><text>l</text>"
        "<elision>'</elision><syllabic>end</syllabic>"
        "<text>amour</text></lyric></note>"
        "<note><lyric><syllabic>single</syllabic><text>___</text></lyric></note>"
        "<note><lyric><syllabic>single</syllabic><text>oui</text></lyric></note>"
        "</measure></part></score-partwise>"
    )
    doc = _write(tmp_path, "fr.musicxml", body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "l'amour oui\n"


def test_musicxml_timewise_and_multi_part_names(tmp_path):
    body = (
        "<score-timewise>"
        "<part-list>"
        '<score-part id="P1"><part-name>女高音</part-name></score-part>'
        '<score-part id="P2"><part-name>男低音</part-name></score-part>'
        "</part-list>"
        '<measure number="1">'
        '<part id="P1"><note><lyric><text>高</text></lyric></note></part>'
        '<part id="P2"><note><lyric><text>低</text></lyric></note></part>'
        "</measure></score-timewise>"
    )
    doc = _write(tmp_path, "choir.musicxml", body)
    groups = classify_import_urls([doc.as_uri()])
    # 多声部有歌词时声部名作段首。
    assert _read(groups[0][1][0]) == "女高音\n高\n\n男低音\n低\n"


def test_musicxml_rehearsal_and_words_dedupe(tmp_path):
    measure = (
        "<measure><direction><direction-type>"
        "<rehearsal>副歌</rehearsal></direction-type></direction>"
        "<note><lyric><text>唱</text></lyric></note></measure>"
    )
    body = (
        '<score-partwise><part id="P1">'
        + measure
        + measure
        + "</part></score-partwise>"
    )
    doc = _write(tmp_path, "a.musicxml", body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "副歌\n\n唱\n唱\n"


def test_mxl_container_rootfile(tmp_path):
    doc = tmp_path / "song.mxl"
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?><container><rootfiles>'
            '<rootfile full-path="score.musicxml"/></rootfiles></container>',
        )
        bundle.writestr("score.musicxml", _MUSICXML)
        bundle.writestr("thumbnail.png", b"not an image")
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["song.txt"])]
    assert "素胚勾勒" in _read(groups[0][1][0])


def test_mxl_without_container_falls_back_to_member(tmp_path):
    doc = tmp_path / "song.mxl"
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr("META-INF/container.xml", "<container/>")
        bundle.writestr("main.musicxml", _MUSICXML)
    groups = classify_import_urls([doc.as_uri()])
    assert "素胚勾勒" in _read(groups[0][1][0])


def test_musescore_header_words_and_verses(tmp_path):
    doc = _write(tmp_path, "dao.mscx", _MSCX)
    groups = classify_import_urls([doc.as_uri()])
    # metaTag 段首（版权不进），VBox 标题与
    # 段首重复不进、作曲署名与速度文字成
    # 块，歌词按段分块；和弦/力度/last-
    # Measure/Excerpt 分谱副本不进。
    assert _read(groups[0][1][0]) == (
        "稻香\n周杰伦\n\n周杰伦 曲\n♩ = 88\n\n对这\n世界\n\n还记\n"
    )


def test_musescore_html_text_and_staff_text(tmp_path):
    body = (
        '<museScore><Score><Staff id="0"><Measure><voice>'
        "<StaffText><text>&lt;b&gt;渐强&lt;/b&gt;后&lt;br/&gt;回到原速</text></StaffText>"
        "<RehearsalMark><text>A</text></RehearsalMark>"
        "<Chord><Lyrics><text>唱</text></Lyrics></Chord>"
        "</voice></Measure></Staff></Score></museScore>"
    )
    doc = _write(tmp_path, "a.mscx", body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "渐强后\n回到原速\nA\n\n唱\n"


def test_musescore_multi_staff_part_names(tmp_path):
    body = (
        "<museScore><Score>"
        '<Part><Staff id="0"/><longName>女高音</longName></Part>'
        '<Part><Staff id="1"/><longName>男低音</longName></Part>'
        '<Staff id="0"><Measure><voice>'
        "<Chord><Lyrics><text>高</text></Lyrics></Chord>"
        "</voice></Measure></Staff>"
        '<Staff id="1"><Measure><voice>'
        "<Chord><Lyrics><text>低</text></Lyrics></Chord>"
        "</voice></Measure></Staff>"
        "</Score></museScore>"
    )
    doc = _write(tmp_path, "choir.mscx", body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "女高音\n高\n\n男低音\n低\n"


def test_mscz_container_rootfile(tmp_path):
    doc = tmp_path / "dao.mscz"
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?><container><rootfiles>'
            '<rootfile full-path="dao.mscx"/></rootfiles></container>',
        )
        bundle.writestr("dao.mscx", _MSCX)
        bundle.writestr(".audiosettings.json", "{}")
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["dao.txt"])]
    assert "对这" in _read(groups[0][1][0])


def test_score_item_count_cap(tmp_path):
    notes = "".join(
        f"<note><lyric><text>字{i}</text></lyric></note>" for i in range(100_005)
    )
    body = (
        '<score-partwise><part id="P1"><measure>'
        + notes
        + "</measure></part></score-partwise>"
    )
    doc = _write(tmp_path, "many.musicxml", body)
    groups = classify_import_urls([doc.as_uri()])
    line = _read(groups[0][1][0]).strip()
    assert line.startswith("字0字1")
    assert line.endswith("字99999")
    assert "字100000" not in line


def test_score_bad_empty_missing_return_empty(tmp_path):
    header_only = _write(
        tmp_path,
        "a.musicxml",
        "<score-partwise><work><work-title>只有标题</work-title></work>"
        '<part id="P1"><measure><note/></measure></part></score-partwise>',
    )
    wrong_root = _write(tmp_path, "b.musicxml", "<html><body>网页</body></html>")
    plain_text = _write(tmp_path, "c.mscx", "这不是乐谱\n只是几行字\n")
    musescore_header_only = _write(
        tmp_path,
        "d.mscx",
        '<museScore><Score><metaTag name="workTitle">只有标题</metaTag>'
        "</Score></museScore>",
    )
    entity = _write(
        tmp_path,
        "e.musicxml",
        '<?xml version="1.0"?><!DOCTYPE score-partwise [<!ENTITY x "膨胀">]>'
        '<score-partwise><part id="P1"><measure>'
        "<note><lyric><text>&x;</text></lyric></note>"
        "</measure></part></score-partwise>",
    )
    bad_zip = _write(tmp_path, "f.mxl", b"not a zip")
    empty_zip = tmp_path / "g.mscz"
    with zipfile.ZipFile(empty_zip, "w") as bundle:
        bundle.writestr("readme.txt", "没有乐谱成员")
    for doc in (
        header_only,
        wrong_root,
        plain_text,
        musescore_header_only,
        entity,
        bad_zip,
        empty_zip,
    ):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.mscz").as_uri()]) == []


def test_score_uppercase_suffix(tmp_path):
    doc = _write(tmp_path, "SONG.MUSICXML", _MUSICXML)
    groups = classify_import_urls([doc.as_uri()])
    assert "素胚勾勒" in _read(groups[0][1][0])


def test_score_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    _write(folder, "02-song.musicxml", _MUSICXML)
    (folder / "03-bad.mscx").write_bytes(b"not a score")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["01-序.txt", "02-song.txt", "04-尾.txt"])]


def test_folder_plus_same_score_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "song.musicxml", _MUSICXML)
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["song.txt"])]


def test_score_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path, "inner.musicxml", _MUSICXML)
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.musicxml")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_score_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.musicxml", _MUSICXML)
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".musicxml/.mxl/.mscz/.mscx" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.mscx", "not a score")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "乐谱里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个乐谱文件" in decision.stderr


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


def test_text_dialog_score_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.mscx", _MSCX)
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.musicxml" in _FakeFileDialog.filters[0]
    assert "*.mxl" in _FakeFileDialog.filters[0]
    assert "*.mscz" in _FakeFileDialog.filters[0]
    assert "*.mscx" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_score(tmp_path):
    doc = _write(tmp_path, "a.musicxml", _MUSICXML)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
