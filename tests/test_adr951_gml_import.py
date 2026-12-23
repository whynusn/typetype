"""GML 地理标记导入（ADR-951）。

盘点：.gml 是 OGC 地理标记交换格
式（gml/wfs/ogr FeatureCollection
以 featureMember/featureMembers/
member 包要素，要素以 gml:name/
gml:description 与应用 schema
属性元素载地名说明、几何元素载坐
标，QGIS/GDAL/开放数据门户都导
出），全路不认——地名与说明只能
在 GIS 软件里逐个复制。改：XML
解析抽取（集合/要素名称先行、说
明随后、人读属性写「名：值」，几
何/机器 id/样式元数据/纯 URL/纯
数值不进），抽单个纯文本 .txt
进同一缓存与文本预览队列，顶层拖
放/粘贴/命令行/转发、文本对话
框、文件夹内成员都认；根不符/只
有几何/只有集合题名不认，压缩包
内成员不递归。测试数据手写 GML
（与真实文件同形）。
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
<ogr:FeatureCollection xmlns:ogr="http://ogr.maptools.org/"
 xmlns:gml="http://www.opengis.net/gml">
<gml:name>北京地标</gml:name>
<gml:boundedBy><gml:Envelope>
<gml:lowerCorner>39 116</gml:lowerCorner>
<gml:upperCorner>40 117</gml:upperCorner>
</gml:Envelope></gml:boundedBy>
<gml:featureMember><ogr:places fid="places.1">
<ogr:geom><gml:Point>
<gml:coordinates>116.4,39.9</gml:coordinates>
</gml:Point></ogr:geom>
<gml:name>天坛</gml:name>
<gml:description>明清祭天场所</gml:description>
<ogr:city>北京</ogr:city>
<ogr:area>2730000</ogr:area>
</ogr:places></gml:featureMember>
<gml:featureMember><ogr:places fid="places.2">
<ogr:name>景山</ogr:name>
<ogr:NAME_EN>Prospect Hill</ogr:NAME_EN>
</ogr:places></gml:featureMember>
</ogr:FeatureCollection>
"""
_BASIC_LINES = [
    "北京地标",
    "天坛",
    "明清祭天场所",
    "city：北京",
    "景山",
    "Prospect Hill",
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


def test_collection_heading_and_feature_order(tmp_path):
    path = _write(tmp_path / "a.gml", _BASIC)
    assert _lines(path) == _BASIC_LINES


def test_wfs_member_geometry_id_and_html_description(tmp_path):
    path = _write(
        tmp_path / "a.gml",
        """<wfs:FeatureCollection
 xmlns:wfs="http://www.opengis.net/wfs/2.0"
 xmlns:gml="http://www.opengis.net/gml/3.2"
 xmlns:ms="http://mapserver.gis.umn.edu/mapserver">
<wfs:member><ms:parks gml:id="parks.1">
<gml:boundedBy><gml:Envelope>
<gml:lowerCorner>1 2</gml:lowerCorner>
</gml:Envelope></gml:boundedBy>
<ms:geom><gml:Polygon><gml:exterior><gml:LinearRing>
<gml:posList>1 2 3 4</gml:posList>
</gml:LinearRing></gml:exterior></gml:Polygon></ms:geom>
<gml:identifier>urn:ogc:def:parks.1</gml:identifier>
<gml:name>北海公园</gml:name>
<ms:description>&lt;p&gt;皇家&lt;b&gt;园林&lt;/b&gt;
&lt;a href="https://example.com"&gt;详情&lt;/a&gt;&lt;/p&gt;</ms:description>
<ms:operator>北京市公园管理中心</ms:operator>
<ms:type>park</ms:type>
<ms:website>https://example.com</ms:website>
<ms:password>不应出现</ms:password>
<ms:fid>7</ms:fid>
<ms:score>4.5</ms:score>
</ms:parks></wfs:member></wfs:FeatureCollection>""",
    )
    assert _lines(path) == [
        "北海公园",
        "皇家园林详情",
        "operator：北京市公园管理中心",
    ]


def test_name_variants_notes_and_human_attributes(tmp_path):
    path = _write(
        tmp_path / "a.gml",
        """<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml">
<gml:featureMember><p>
<title>题名地标</title>
<name>主名</name>
<official_name>官方名</official_name>
<name_en>Main Name</name_en>
<park_name>公园名</park_name>
<label>标签名</label>
<note>周一闭馆</note>
<remark>备注文字</remark>
<city>Beijing</city>
<brand>Starbucks</brand>
<category>park</category>
<homepage>https://example.com</homepage>
<height>123.5</height>
<built>2020-01-01</built>
<identifier>祈年殿</identifier>
</p></gml:featureMember></gml:FeatureCollection>""",
    )
    assert _lines(path) == [
        "主名",
        "题名地标",
        "官方名",
        "Main Name",
        "公园名",
        "标签名",
        "周一闭馆",
        "备注文字",
        "city：Beijing",
        "brand：Starbucks",
        "identifier：祈年殿",
    ]


def test_feature_members_plural_and_direct_features(tmp_path):
    path = _write(
        tmp_path / "a.gml",
        """<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml/3.2"
 xmlns:a="http://example.com/app">
<gml:featureMembers>
<a:p gml:id="p.1"><gml:name>甲地标</gml:name></a:p>
<a:p gml:id="p.2"><gml:name>乙地标</gml:name></a:p>
</gml:featureMembers>
<a:p gml:id="p.3"><gml:name>丙地标</gml:name></a:p>
</gml:FeatureCollection>""",
    )
    assert _lines(path) == ["甲地标", "乙地标", "丙地标"]


def test_single_feature_root(tmp_path):
    path = _write(
        tmp_path / "a.gml",
        """<ogr:places xmlns:ogr="http://ogr.maptools.org/"
 xmlns:gml="http://www.opengis.net/gml" fid="places.1">
<gml:name>西湖</gml:name>
<ogr:geom><gml:Point><gml:pos>30 120</gml:pos>
</gml:Point></ogr:geom>
</ogr:places>""",
    )
    assert _lines(path) == ["西湖"]
    path = _write(
        tmp_path / "b.gml",
        """<a:p xmlns:a="http://example.com/app"
 xmlns:gml="http://www.opengis.net/gml/3.2" gml:id="p.1">
<a:name>太湖</a:name>
<a:geom><gml:Point><gml:pos>31 120</gml:pos>
</gml:Point></a:geom>
</a:p>""",
    )
    assert _lines(path) == ["太湖"]


def test_nested_attributes_and_geometry_wrappers(tmp_path):
    path = _write(
        tmp_path / "a.gml",
        """<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml">
<gml:featureMember><p>
<gml:name>故宫</gml:name>
<address><city>北京</city><street>景山前街</street>
<postcode>100009</postcode></address>
<shape><gml:Polygon><gml:exterior><gml:LinearRing>
<gml:posList>1 2 3 4</gml:posList>
</gml:LinearRing></gml:exterior></gml:Polygon></shape>
<location><gml:Point><gml:pos>39 116</gml:pos>
</gml:Point></location>
<meta><password>不应出现</password><city>上海</city></meta>
</p></gml:featureMember></gml:FeatureCollection>""",
    )
    assert _lines(path) == [
        "故宫",
        "address.city：北京",
        "address.street：景山前街",
        "meta.city：上海",
    ]


def test_uppercase_suffix_and_gbk_fallback(tmp_path):
    path = tmp_path / "A.GML"
    path.write_bytes(
        (
            '<?xml version="1.0" encoding="gbk"?>'
            '<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml">'
            "<gml:featureMember><p><gml:name>西湖</gml:name></p>"
            "</gml:featureMember></gml:FeatureCollection>"
        ).encode("gbk")
    )
    assert _lines(path) == ["西湖"]


def test_wrong_root_garbage_and_entity_rejected(tmp_path):
    for index, payload in enumerate(
        [
            "这不是地理标记",
            "",
            "<root><name>天坛</name><description>说明</description></root>",
            "<osm><node id='1'><tag k='name' v='天坛'/></node></osm>",
            "<gml:FeatureCollection><gml:featureMember>",
            '<!DOCTYPE gml [<!ENTITY x "膨胀">]>'
            '<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml">'
            "<gml:featureMember><p><gml:name>&x;</gml:name></p>"
            "</gml:featureMember></gml:FeatureCollection>",
        ]
    ):
        path = tmp_path / f"bad{index}.gml"
        path.write_text(payload, encoding="utf-8")
        assert classify_import_urls([path.as_uri()]) == []


def test_geometry_only_and_heading_only_rejected(tmp_path):
    for index, payload in enumerate(
        [
            """<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml">
<gml:name>集合题名</gml:name>
<gml:featureMember><p><geom><gml:Point>
<gml:pos>1 2</gml:pos></gml:Point></geom>
<identifier>places.1</identifier><fid>7</fid>
</p></gml:featureMember></gml:FeatureCollection>""",
            """<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml">
<gml:name>集合题名</gml:name>
<gml:description>集合说明</gml:description>
</gml:FeatureCollection>""",
        ]
    ):
        path = tmp_path / f"empty{index}.gml"
        path.write_text(payload, encoding="utf-8")
        assert classify_import_urls([path.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    gml_path = _write(
        folder / "2.gml",
        '<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml">'
        "<gml:featureMember><p><gml:name>夹内地标</gml:name></p>"
        "</gml:featureMember></gml:FeatureCollection>",
    )
    (folder / "3.gml").write_text("不是地理标记", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), gml_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_gml_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.gml", _BASIC)
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    features = "".join(f"<p><name>地标{i}</name></p>" for i in range(120_000))
    path = _write(
        tmp_path / "big.gml",
        '<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml">'
        f"<gml:featureMembers>{features}</gml:featureMembers>"
        "</gml:FeatureCollection>",
    )
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "地标0"
    assert lines[-1] == "地标99999"


def test_cli_gml_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "a.gml", _BASIC)
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GML 地理标记 .gml" in usage_text("0.0.0")

    bad = tmp_path / "bad.gml"
    bad.write_text("不是地理标记", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GML 地理标记里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GML 地理标记" in decision.stderr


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


def test_text_dialog_gml_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "a.gml", _BASIC)
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.geojson *.topojson *.osm *.gml" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_gml(tmp_path):
    path = _write(tmp_path / "a.gml", _BASIC)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_cjk_spaces_and_duplicate_names_kept(tmp_path):
    path = _write(
        tmp_path / "a.gml",
        """<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml">
<gml:featureMember><p><gml:name>同 名</gml:name>
<gml:description>汉字 折行 与 English 空格</gml:description>
</p></gml:featureMember>
<gml:featureMember><p><gml:name>同 名</gml:name>
</p></gml:featureMember></gml:FeatureCollection>""",
    )
    assert _lines(path) == ["同名", "汉字折行与 English 空格", "同名"]
