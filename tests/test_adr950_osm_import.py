"""OSM 地图数据导入（ADR-950）。

盘点：.osm 是 OpenStreetMap 地图数
据交换格式（node/way/relation 以
tag 键值对载地名与说明、lat/lon
与 nd/member 载几何引用，JOSM/
iD/Overpass 都导出），全路不认——
地名与说明只能在地图编辑器里逐个
复制。改：XML 解析抽取（名称/说
明/人读标签，坐标/引用/分类代码/
编辑元数据不进），抽单个纯文本
.txt 进同一缓存与文本预览队列，
顶层拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；根不符/
只有坐标分类不认，压缩包内成员不
递归。测试数据手写 OSM（与真实文
件同形）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_BASIC = """<?xml version="1.0" encoding="UTF-8"?>
<osm version="0.6" generator="test">
<bounds minlat="39" minlon="116" maxlat="40" maxlon="117"/>
<node id="1" lat="39.9" lon="116.4">
<tag k="amenity" v="place_of_worship"/>
<tag k="name" v="天坛"/>
<tag k="name:en" v="Temple of Heaven"/>
<tag k="name:zh" v="天坛"/>
<tag k="description" v="明清祭天场所"/>
<tag k="addr:street" v="天坛东路"/>
<tag k="website" v="https://example.com"/>
<tag k="source" v="survey"/>
</node>
<way id="2"><nd ref="1"/><nd ref="5"/>
<tag k="highway" v="residential"/>
<tag k="name" v="景山前街"/>
</way>
<relation id="3"><member type="way" ref="2" role="outer"/>
<tag k="type" v="route"/>
<tag k="name" v="一号线"/>
<tag k="network" v="北京地铁"/>
</relation>
<node id="4" lat="0" lon="0"/>
</osm>
"""
_BASIC_LINES = [
    "天坛",
    "Temple of Heaven",
    "明清祭天场所",
    "addr:street：天坛东路",
    "景山前街",
    "一号线",
    "network：北京地铁",
]


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return (
        Path(file_url_to_path(groups[0][1][0])).read_text(encoding="utf-8").splitlines()
    )


def test_nodes_ways_relations_names_and_tags(tmp_path):
    path = _write(tmp_path / "a.osm", _BASIC)
    assert _lines(path) == _BASIC_LINES


def test_name_variants_description_and_note(tmp_path):
    path = _write(
        tmp_path / "a.osm",
        """<osm><node id="1" lat="1" lon="2">
<tag k="official_name" v="故宫博物院"/>
<tag k="name" v="故宫"/>
<tag k="alt_name" v="紫禁城"/>
<tag k="description:en" v="Imperial palace"/>
<tag k="note" v="周一闭馆"/>
<tag k="inscription" v="正大光明"/>
<tag k="operator" v="故宫博物院"/>
</node></osm>""",
    )
    assert _lines(path) == [
        "故宫",
        "故宫博物院",
        "紫禁城",
        "Imperial palace",
        "周一闭馆",
        "正大光明",
        "operator：故宫博物院",
    ]


def test_human_tags_kept_codes_and_metadata_skipped(tmp_path):
    path = _write(
        tmp_path / "a.osm",
        """<osm><node id="1" lat="1" lon="2">
<tag k="name" v="川菜馆"/>
<tag k="cuisine" v="sichuan"/>
<tag k="amenity" v="restaurant"/>
<tag k="opening_hours" v="Mo-Su 09:00-21:00"/>
<tag k="phone" v="+86 10 1234 5678"/>
<tag k="ref" v="A123"/>
<tag k="wikidata" v="Q12345"/>
<tag k="password" v="不应出现"/>
<tag k="addr:city" v="Beijing"/>
<tag k="addr:postcode" v="100000"/>
<tag k="brand" v="Starbucks"/>
</node></osm>""",
    )
    assert _lines(path) == [
        "川菜馆",
        "cuisine：sichuan",
        "addr:city：Beijing",
        "brand：Starbucks",
    ]


def test_osmchange_create_modify_only(tmp_path):
    path = _write(
        tmp_path / "a.osm",
        """<osmChange version="0.6">
<create><node id="-1" lat="1" lon="2">
<tag k="name" v="新建地标"/></node></create>
<modify><way id="2"><nd ref="-1"/>
<tag k="name" v="改名街道"/></way></modify>
<delete><node id="3" lat="1" lon="2">
<tag k="name" v="已删地标"/></node></delete>
</osmChange>""",
    )
    assert _lines(path) == ["新建地标", "改名街道"]


def test_invisible_and_deleted_elements_skipped(tmp_path):
    path = _write(
        tmp_path / "a.osm",
        """<osm>
<node id="1" lat="1" lon="2" visible="false">
<tag k="name" v="隐藏地标"/></node>
<node id="2" lat="1" lon="2" action="delete">
<tag k="name" v="待删地标"/></node>
<node id="3" lat="1" lon="2">
<tag k="name" v="可见地标"/></node>
</osm>""",
    )
    assert _lines(path) == ["可见地标"]


def test_uppercase_suffix_and_gbk_fallback(tmp_path):
    path = tmp_path / "A.OSM"
    path.write_bytes(
        (
            '<?xml version="1.0" encoding="gbk"?>'
            '<osm><node id="1" lat="1" lon="2">'
            '<tag k="name" v="西湖"/></node></osm>'
        ).encode("gbk")
    )
    assert _lines(path) == ["西湖"]


def test_wrong_root_garbage_and_entity_rejected(tmp_path):
    for index, payload in enumerate(
        [
            "这不是地图数据",
            "",
            "<gpx><wpt lat='1' lon='2'/></gpx>",
            "<osm><node",
            '<!DOCTYPE osm [<!ENTITY x "膨胀">]>'
            '<osm><node id="1"><tag k="name" v="&x;"/></node></osm>',
        ]
    ):
        path = tmp_path / f"bad{index}.osm"
        path.write_text(payload, encoding="utf-8")
        assert classify_import_urls([path.as_uri()]) == []


def test_coordinates_and_codes_only_rejected(tmp_path):
    path = _write(
        tmp_path / "a.osm",
        """<osm><bounds minlat="1" minlon="2" maxlat="3" maxlon="4"/>
<node id="1" lat="1" lon="2">
<tag k="amenity" v="cafe"/><tag k="source" v="gps"/></node>
<way id="2"><nd ref="1"/>
<tag k="highway" v="primary"/></way>
<changeset id="3"><tag k="comment" v="编辑说明"/></changeset>
</osm>""",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    osm_path = _write(
        folder / "2.osm",
        '<osm><node id="1"><tag k="name" v="夹内地标"/></node></osm>',
    )
    (folder / "3.osm").write_text("不是地图数据", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), osm_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_osm_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.osm", _BASIC)
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    nodes = "".join(
        f'<node id="{i}" lat="1" lon="2"><tag k="name" v="地标{i}"/></node>'
        for i in range(120_000)
    )
    path = _write(tmp_path / "big.osm", f"<osm>{nodes}</osm>")
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "地标0"
    assert lines[-1] == "地标99999"


def test_cli_osm_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "a.osm", _BASIC)
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "OSM 地图数据 .osm" in usage_text("0.0.0")

    bad = tmp_path / "bad.osm"
    bad.write_text("不是地图数据", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "OSM 地图数据里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个OSM 地图数据" in decision.stderr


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


def test_text_dialog_osm_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "a.osm", _BASIC)
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.geojson *.topojson *.osm" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_osm(tmp_path):
    path = _write(tmp_path / "a.osm", _BASIC)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_cjk_spaces_and_duplicate_names_kept(tmp_path):
    path = _write(
        tmp_path / "a.osm",
        """<osm>
<node id="1"><tag k="name" v="同 名"/>
<tag k="description" v="汉字 折行 与 English 空格"/></node>
<node id="2"><tag k="name" v="同 名"/></node>
</osm>""",
    )
    assert _lines(path) == ["同名", "汉字折行与 English 空格", "同名"]
