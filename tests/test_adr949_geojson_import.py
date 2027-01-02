"""GeoJSON/TopoJSON 地理数据导入（ADR-949）。

盘点：.geojson 是地理数据交换标准
格式（FeatureCollection/Feature 的
properties 载地名与说明、geometry
载坐标，QGIS/地图平台/开放数据门
户都导出），.topojson 是其拓扑压
缩形（Topology 的 objects 图层以
properties 载名称），全路不认——地
名与说明只能在 GIS 软件里逐个复
制。改：有界 JSON 解析抽取（名称/
说明/其余字符串属性，坐标/样式/
机器 id 不进），抽单个纯文本 .txt
进同一缓存与文本预览队列，顶层拖
放/粘贴/命令行/转发、文本对话
框、文件夹内成员都认；后缀与内容
形不符/只有坐标不认，压缩包内成
员不递归。测试数据手写 GeoJSON/
TopoJSON（与真实文件同形）。
"""

import json
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_BASIC = {
    "type": "FeatureCollection",
    "name": "北京地标",
    "features": [
        {
            "type": "Feature",
            "id": 1,
            "properties": {
                "name": "天安门",
                "description": "<p>位于<b>北京</b>中心</p>",
                "category": "广场",
                "marker-color": "#ff0000",
                "height": 34.7,
                "tags": ["地标", "历史"],
                "website": "https://example.com/tiananmen",
            },
            "geometry": {"type": "Point", "coordinates": [116.397, 39.908]},
        },
        {
            "type": "Feature",
            "properties": {
                "Name": "故宫",
                "desc": "明清皇宫\n现为博物院",
                "区": "东城",
            },
            "geometry": None,
        },
        {
            "type": "Feature",
            "properties": {},
            "geometry": {"type": "Point", "coordinates": [0, 0]},
        },
    ],
}
_BASIC_LINES = [
    "北京地标",
    "天安门",
    "位于北京中心",
    "category：广场",
    "tags：地标、历史",
    "故宫",
    "明清皇宫",
    "现为博物院",
    "区：东城",
]


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _write(path, document):
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return path


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return (
        Path(file_url_to_path(groups[0][1][0])).read_text(encoding="utf-8").splitlines()
    )


def test_collection_name_features_and_html_description(tmp_path):
    path = _write(tmp_path / "a.geojson", _BASIC)
    assert _lines(path) == _BASIC_LINES


def test_single_feature_and_foreign_members(tmp_path):
    path = _write(
        tmp_path / "a.geojson",
        {
            "type": "Feature",
            "name": "外来名称",
            "description": "外来说明",
            "properties": {"category": "公园"},
            "geometry": {"type": "Point", "coordinates": [1, 2]},
        },
    )
    assert _lines(path) == ["外来名称", "category：公园", "外来说明"]
    titled = _write(
        tmp_path / "b.geojson",
        {
            "type": "Feature",
            "properties": {"title": "题名地标", "label": "标签", "note": "备注一行"},
            "geometry": None,
        },
    )
    assert _lines(titled) == ["题名地标", "标签", "备注一行"]


def test_nested_properties_and_sensitive_keys_skipped(tmp_path):
    path = _write(
        tmp_path / "a.geojson",
        {
            "type": "Feature",
            "properties": {
                "name": "博物馆",
                "info": {"开放": "周二至周日", "票价": 60, "fill": "#00f"},
                "stops": [{"站名": "东门"}, {"站名": "西门"}],
                "password": "不应出现",
                "stroke": "#000",
                "uid": "123e4567-e89b-12d3-a456-426614174000",
            },
            "geometry": None,
        },
    )
    assert _lines(path) == [
        "博物馆",
        "info.开放：周二至周日",
        "stops.站名：东门",
        "stops.站名：西门",
    ]


def test_topojson_layers_and_id_fallback(tmp_path):
    path = _write(
        tmp_path / "a.topojson",
        {
            "type": "Topology",
            "objects": {
                "countries": {
                    "type": "GeometryCollection",
                    "geometries": [
                        {
                            "type": "Polygon",
                            "id": "156",
                            "properties": {"name": "中国"},
                            "arcs": [[0]],
                        },
                        {
                            "type": "Polygon",
                            "id": "Atlantis",
                            "properties": {},
                            "arcs": [[1]],
                        },
                        {
                            "type": "Polygon",
                            "id": "840",
                            "properties": {},
                            "arcs": [[2]],
                        },
                    ],
                },
                "empty": {"type": "GeometryCollection", "geometries": []},
            },
            "arcs": [[[0, 0], [1, 1]]],
            "transform": {"scale": [1, 1], "translate": [0, 0]},
        },
    )
    assert _lines(path) == ["countries", "中国", "Atlantis"]


def test_geometry_collection_foreign_names(tmp_path):
    path = _write(
        tmp_path / "a.geojson",
        {
            "type": "GeometryCollection",
            "geometries": [
                {
                    "type": "Point",
                    "name": "观景台",
                    "coordinates": [1, 2],
                },
                {"type": "Point", "coordinates": [3, 4]},
            ],
        },
    )
    assert _lines(path) == ["观景台"]


def test_uppercase_suffix_and_gbk_fallback(tmp_path):
    path = tmp_path / "A.GEOJSON"
    path.write_bytes(
        json.dumps(
            {
                "type": "Feature",
                "properties": {"name": "西湖"},
                "geometry": None,
            },
            ensure_ascii=False,
        ).encode("gbk")
    )
    assert _lines(path) == ["西湖"]


def test_suffix_shape_mismatch_and_garbage_rejected(tmp_path):
    topo_in_geojson = _write(
        tmp_path / "a.geojson",
        {"type": "Topology", "objects": {}, "arcs": []},
    )
    assert classify_import_urls([topo_in_geojson.as_uri()]) == []
    feature_in_topojson = _write(tmp_path / "b.topojson", _BASIC)
    assert classify_import_urls([feature_in_topojson.as_uri()]) == []
    for index, payload in enumerate(
        ["这不是地理数据", "", "[1, 2]", '{"type": "Nope"}']
    ):
        path = tmp_path / f"bad{index}.geojson"
        path.write_text(payload, encoding="utf-8")
        assert classify_import_urls([path.as_uri()]) == []


def test_coordinates_only_and_heading_only_rejected(tmp_path):
    coords = _write(
        tmp_path / "a.geojson",
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"height": 10, "marker-color": "#f00"},
                    "geometry": {"type": "Point", "coordinates": [1, 2]},
                }
            ],
        },
    )
    assert classify_import_urls([coords.as_uri()]) == []
    heading = _write(
        tmp_path / "b.geojson",
        {"type": "FeatureCollection", "name": "只有集合名", "features": []},
    )
    assert classify_import_urls([heading.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    geo_path = _write(
        folder / "2.geojson",
        {
            "type": "Feature",
            "properties": {"name": "夹内地标"},
            "geometry": None,
        },
    )
    (folder / "3.geojson").write_text("不是地理数据", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), geo_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_geojson_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.geojson", json.dumps(_BASIC, ensure_ascii=False))
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    document = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"name": f"地标{i}"},
                "geometry": None,
            }
            for i in range(120_000)
        ],
    }
    path = _write(tmp_path / "big.geojson", document)
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "地标0"
    assert lines[-1] == "地标99999"


def test_cli_geojson_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "a.geojson", _BASIC)
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GeoJSON/TopoJSON 地理数据 .geojson/.topojson" in usage_text("0.0.0")

    bad = tmp_path / "bad.geojson"
    bad.write_text("不是地理数据", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GeoJSON 地理数据里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GeoJSON 地理数据" in decision.stderr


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


def test_text_dialog_geojson_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "a.geojson", _BASIC)
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.ged *.geojson *.topojson" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_geojson(tmp_path):
    path = _write(tmp_path / "a.geojson", _BASIC)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_cjk_spaces_and_duplicate_names_kept(tmp_path):
    path = _write(
        tmp_path / "a.geojson",
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "name": "同 名",
                        "description": "汉字 折行 与 English 空格",
                    },
                    "geometry": None,
                },
                {
                    "type": "Feature",
                    "properties": {"name": "同 名"},
                    "geometry": None,
                },
            ],
        },
    )
    assert _lines(path) == ["同名", "汉字折行与 English 空格", "同名"]
