"""地理标注名称与说明导入（ADR-914）。

盘点：CAD 图纸认 .dxf、图表认 draw.io/
Excalidraw/SVG，唯地理标注 .kml/.kmz/.gpx
全路不认，地标收藏与骑行航点只能先在地图
软件里逐个点开复制。改：名称与说明抽单个
纯文本 .txt 进同一缓存与文本预览队列，顶
层拖放/粘贴/命令行/转发、文本对话框、文
件夹内成员都认；无名称说明走既有空包承接
面，压缩包内成员不递归，坐标/样式/网络
链接从不读、不抓取。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_KML_HEAD = (
    '<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2">'
)


def _kml(body):
    return _KML_HEAD + body + "</kml>"


def _placemark(name, extra=""):
    return f"<Placemark><name>{name}</name>{extra}</Placemark>"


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


def test_kml_document_folder_placemarks_in_order(tmp_path):
    body = (
        "<Document><name>北京地标</name><description>收藏</description>"
        "<Folder><name>中轴线</name>"
        + _placemark(
            "故宫",
            "<Point><coordinates>116.39,39.91,0</coordinates></Point>",
        )
        + _placemark("天坛")
        + "</Folder></Document>"
    )
    doc = _write(tmp_path, "places.kml", _kml(body))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == ("北京地标\n收藏\n\n中轴线\n\n故宫\n\n天坛\n")


def test_kml_html_description_address_and_extended_data(tmp_path):
    body = (
        "<Document>"
        "<Placemark><name>故宫</name>"
        "<address>东城区景山前街4号</address>"
        "<description><![CDATA[<p>明清两代的<b>皇家宫殿</b></p>"
        '<p><a href="https://example.com">开放时间</a>见官网</p>'
        "]]></description>"
        "<ExtendedData>"
        '<Data name="level"><displayName>级别</displayName>'
        "<value>5A</value></Data>"
        '<SchemaData schemaUrl="#s">'
        '<SimpleData name="票价">60元</SimpleData></SchemaData>'
        "</ExtendedData></Placemark></Document>"
    )
    doc = _write(tmp_path, "a.kml", _kml(body))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == (
        "故宫\n东城区景山前街4号\n明清两代的皇家宫殿\n"
        "开放时间见官网\n级别：5A\n票价：60元\n"
    )


def test_kml_snippet_only_without_description(tmp_path):
    body = (
        "<Document>"
        + _placemark("甲", "<snippet>摘要甲</snippet>")
        + _placemark("乙", "<snippet>摘要乙</snippet><description>说明乙</description>")
        + "</Document>"
    )
    doc = _write(tmp_path, "a.kml", _kml(body))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "甲\n摘要甲\n\n乙\n说明乙\n"


def test_kml_hidden_and_style_networklink_not_fetched(tmp_path):
    body = (
        "<Document>"
        "<Style id='s'><BalloonStyle><text>模板文字</text>"
        "</BalloonStyle></Style>"
        "<Folder><visibility>0</visibility><name>隐藏夹</name>"
        + _placemark("隐藏点")
        + "</Folder>"
        + _placemark("可见点")
        + "<Placemark><visibility>0</visibility><name>隐形点</name>"
        "</Placemark>"
        "<NetworkLink><name>远程图层</name>"
        "<Link><href>https://example.com/x.kml</href></Link>"
        "</NetworkLink>"
        "</Document>"
    )
    doc = _write(tmp_path, "a.kml", _kml(body))
    groups = classify_import_urls([doc.as_uri()])
    # 隐藏整棵不进、样式模板不进；NetworkLink
    # 只进本地名称，href 不抓取也不进正文。
    assert _read(groups[0][1][0]) == "可见点\n\n远程图层\n"


def test_kmz_doc_kml_preferred_and_images_ignored(tmp_path):
    outer = tmp_path / "places.kmz"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("other.kml", _kml(_placemark("次要")))
        bundle.writestr("doc.kml", _kml(_placemark("主文档地标")))
        bundle.writestr("images/photo.jpg", b"\xff\xd8\xff")
    groups = classify_import_urls([outer.as_uri()])
    assert _read(groups[0][1][0]) == "主文档地标\n"


def test_kmz_without_doc_kml_takes_first_kml(tmp_path):
    outer = tmp_path / "places.kmz"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("b.kml", _kml(_placemark("乙")))
        bundle.writestr("a.kml", _kml(_placemark("甲")))
    groups = classify_import_urls([outer.as_uri()])
    assert _read(groups[0][1][0]) == "甲\n"


def test_gpx_metadata_waypoints_route_and_track(tmp_path):
    body = (
        '<?xml version="1.0"?>'
        '<gpx version="1.1" creator="x" '
        'xmlns="http://www.topografix.com/GPX/1/1">'
        "<metadata><name>周末骑行</name><desc>环湖一圈</desc></metadata>"
        '<wpt lat="30.1" lon="120.1"><name>起点</name>'
        "<cmt>集合点</cmt><desc>湖滨公园门口</desc>"
        '<link href="https://example.com"><text>活动页</text></link>'
        "</wpt>"
        "<rte><name>去程</name>"
        '<rtept lat="1" lon="2"><name>桥头</name></rtept></rte>'
        "<trk><name>环湖线</name><trkseg>"
        '<trkpt lat="1" lon="2"><ele>10</ele><time>2026-01-01T00:00:00Z'
        "</time></trkpt>"
        '<trkpt lat="3" lon="4"><name>补给站</name></trkpt>'
        "</trkseg></trk></gpx>"
    )
    doc = _write(tmp_path, "ride.gpx", body)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == (
        "周末骑行\n环湖一圈\n\n起点\n集合点\n湖滨公园门口\n活动页\n\n"
        "去程\n\n桥头\n\n环湖线\n\n补给站\n"
    )


def test_geo_feature_count_cap(tmp_path):
    body = (
        "<Document>"
        + "".join(_placemark(f"地标{i}") for i in range(100_005))
        + "</Document>"
    )
    doc = _write(tmp_path, "many.kml", _kml(body))
    groups = classify_import_urls([doc.as_uri()])
    lines = [line for line in _read(groups[0][1][0]).splitlines() if line]
    assert len(lines) == 100_000
    assert lines[0] == "地标0"
    assert lines[-1] == "地标99999"


def test_geo_bad_empty_missing_return_empty(tmp_path):
    renamed = _write(tmp_path, "renamed.kml", "<html><body>网页</body></html>")
    only_title = _write(
        tmp_path, "title.kml", _kml("<Document><name>只有标题</name></Document>")
    )
    only_coords = _write(
        tmp_path,
        "coords.kml",
        _kml(
            "<Document><Placemark><Point><coordinates>1,2,0"
            "</coordinates></Point></Placemark></Document>"
        ),
    )
    only_metadata = _write(
        tmp_path,
        "meta.gpx",
        '<gpx xmlns="http://www.topografix.com/GPX/1/1">'
        "<metadata><name>只有元数据</name></metadata></gpx>",
    )
    wrong_root = _write(tmp_path, "wrong.gpx", _kml(_placemark("地标")))
    bad_kmz = _write(tmp_path, "bad.kmz", b"not a zip")
    empty_kmz = tmp_path / "empty.kmz"
    with zipfile.ZipFile(empty_kmz, "w") as bundle:
        bundle.writestr("images/photo.jpg", b"\xff\xd8\xff")
    for doc in (
        renamed,
        only_title,
        only_coords,
        only_metadata,
        wrong_root,
        bad_kmz,
        empty_kmz,
    ):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.kml").as_uri()]) == []


def test_geo_uppercase_suffix(tmp_path):
    doc = _write(tmp_path, "PLACES.KML", _kml(_placemark("大写后缀")))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "大写后缀\n"


def test_geo_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    _write(folder, "02-places.kml", _kml(_placemark("地标")))
    (folder / "03-bad.gpx").write_bytes(b"not gpx")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    # 抽出文本占原文件在夹内排序中的位置，
    # 坏标注静默跳过不拖垮同夹。
    assert _names(groups) == [("text", ["01-序.txt", "02-places.txt", "04-尾.txt"])]


def test_folder_plus_same_geo_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "places.kml", _kml(_placemark("地标")))
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["places.txt"])]


def test_geo_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path, "inner.kml", _kml(_placemark("地标")))
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.kml")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_geo_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.kml", _kml(_placemark("地标")))
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".kml/.kmz/.gpx" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.gpx", "not gpx")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "地理标注里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个地理标注文件" in decision.stderr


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


def test_text_dialog_geo_expands_and_filter_lists_it(tmp_path):
    doc = _write(
        tmp_path, "a.gpx", '<gpx><wpt lat="1" lon="2"><name>山顶</name></wpt></gpx>'
    )
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.kml" in _FakeFileDialog.filters[0]
    assert "*.kmz" in _FakeFileDialog.filters[0]
    assert "*.gpx" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    # 字体对话框选地理标注不串上下文：只取
    # 本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_geo(tmp_path):
    doc = _write(tmp_path, "a.kml", _kml(_placemark("地标")))
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
