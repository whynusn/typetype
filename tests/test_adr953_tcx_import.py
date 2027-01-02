"""TCX 运动记录导入（ADR-953）。

盘点：.tcx 是 Garmin Training
Center 运动记录交换格式（Garmin/
Strava/佳明手表与运动应用都导
出），全路不认——活动备注、课程
名称与航点、训练步骤名只能在运
动应用里逐个复制。改：XML 解析
抽取（Activity 名称/备注/Lap 备
注、Course 名称/备注/CoursePoint
名称备注、Workout 名称/备注/步骤
名，HTML 备注走网页抽取器，同活
动内重复备注不重复；轨迹点数值/
运动分类代码/设备与作者元数据/
厂商扩展不进），抽单个纯文本
.txt 进同一缓存与文本预览队列，
顶层拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；根不
合形/只有轨迹数值不认，压缩包内
成员不递归。测试数据手写 TCX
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

_NS = 'xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2"'
_BASIC = f"""<?xml version="1.0" encoding="UTF-8"?>
<TrainingCenterDatabase {_NS}>
<Activities>
<Activity Sport="Running">
<Id>2026-12-23T06:00:00Z</Id>
<Name>晨跑天坛</Name>
<Notes>绕祈年殿两圈
配速放轻松</Notes>
<Lap StartTime="2026-12-23T06:00:00Z">
<TotalTimeSeconds>1800</TotalTimeSeconds>
<DistanceMeters>5000</DistanceMeters>
<Notes>第一圈热身</Notes>
<Track><Trackpoint><Time>2026-12-23T06:00:01Z</Time>
<Position><LatitudeDegrees>39.88</LatitudeDegrees>
<LongitudeDegrees>116.41</LongitudeDegrees></Position>
<HeartRateBpm><Value>140</Value></HeartRateBpm>
</Trackpoint></Track>
</Lap>
<Lap StartTime="2026-12-23T06:30:00Z">
<Notes>第二圈加速</Notes>
</Lap>
<Creator><Name>Garmin Forerunner 955</Name>
<UnitId>1234567890</UnitId></Creator>
<Extensions><ActivityExtension><Speed>3.2</Speed>
</ActivityExtension></Extensions>
</Activity>
</Activities>
<Author><Name>Garmin Connect</Name><LangID>zh</LangID></Author>
</TrainingCenterDatabase>
""".encode()
_BASIC_LINES = ["晨跑天坛", "绕祈年殿两圈", "配速放轻松", "第一圈热身", "第二圈加速"]


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _write(path, data):
    path.write_bytes(data)
    return path


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return (
        Path(file_url_to_path(groups[0][1][0])).read_text(encoding="utf-8").splitlines()
    )


def test_activity_name_notes_and_lap_notes(tmp_path):
    path = _write(tmp_path / "a.tcx", _BASIC)
    assert _lines(path) == _BASIC_LINES


def test_course_and_course_points(tmp_path):
    data = f"""<TrainingCenterDatabase {_NS}><Courses><Course>
<Name>西湖环线</Name><Notes>逆时针环湖</Notes>
<Lap><TotalTimeSeconds>3600</TotalTimeSeconds></Lap>
<Track><Trackpoint><Time>2026-01-01T00:00:00Z</Time></Trackpoint></Track>
<CoursePoint><Name>断桥</Name><Time>2026-01-01T00:10:00Z</Time>
<PointType>Summit</PointType><Notes>残雪未消</Notes></CoursePoint>
<CoursePoint><Name>苏堤</Name><PointType>Valley</PointType></CoursePoint>
<Creator><Name>Garmin Edge 540</Name></Creator>
</Course></Courses></TrainingCenterDatabase>""".encode()
    path = _write(tmp_path / "a.tcx", data)
    assert _lines(path) == [
        "西湖环线",
        "逆时针环湖",
        "",
        "断桥",
        "残雪未消",
        "",
        "苏堤",
    ]


def test_workout_steps_nested_and_repeated(tmp_path):
    data = f"""<TrainingCenterDatabase {_NS}><Workouts>
<Workout Sport="Running"><Name>间歇课</Name>
<Step><Name>热身跑</Name><Duration><TimeSeconds>600</TimeSeconds></Duration>
<Intensity>Active</Intensity></Step>
<Step><Name>重复组</Name><Child><Step><Name>快跑</Name></Step>
<Step><Name>慢跑恢复</Name></Step></Child></Step>
<Step><Name>快跑</Name></Step>
<Notes>周三完成</Notes><ScheduledOn>2026-12-23</ScheduledOn>
<Creator><Name>Garmin Connect</Name></Creator>
</Workout></Workouts></TrainingCenterDatabase>""".encode()
    path = _write(tmp_path / "a.tcx", data)
    assert _lines(path) == [
        "间歇课",
        "周三完成",
        "热身跑",
        "重复组",
        "快跑",
        "慢跑恢复",
        "快跑",
    ]


def test_multisport_nested_activities(tmp_path):
    data = f"""<TrainingCenterDatabase {_NS}><Activities>
<MultiSportSession><Id>2026-01-01T00:00:00Z</Id>
<FirstSport><Activity Sport="Biking"><Notes>骑行段</Notes></Activity></FirstSport>
<NextSport><Activity Sport="Running"><Notes>跑步段</Notes></Activity></NextSport>
</MultiSportSession></Activities></TrainingCenterDatabase>""".encode()
    path = _write(tmp_path / "a.tcx", data)
    assert _lines(path) == ["骑行段", "", "跑步段"]


def test_html_notes_and_duplicate_lap_note(tmp_path):
    data = f"""<TrainingCenterDatabase {_NS}><Activities>
<Activity Sport="Running">
<Notes>&lt;p&gt;皇家&lt;b&gt;园林&lt;/b&gt;晨跑&lt;/p&gt;</Notes>
<Lap><Notes>&lt;p&gt;皇家园林晨跑&lt;/p&gt;</Notes></Lap>
<Lap><Notes>收操拉伸</Notes></Lap>
</Activity></Activities></TrainingCenterDatabase>""".encode()
    path = _write(tmp_path / "a.tcx", data)
    assert _lines(path) == ["皇家园林晨跑", "收操拉伸"]


def test_name_only_course_accepted(tmp_path):
    data = f"""<TrainingCenterDatabase {_NS}><Courses><Course>
<Name>只有名字的课程</Name></Course></Courses>
</TrainingCenterDatabase>""".encode()
    path = _write(tmp_path / "a.tcx", data)
    assert _lines(path) == ["只有名字的课程"]


def test_uppercase_suffix_and_gbk_declaration(tmp_path):
    text = (
        '<?xml version="1.0" encoding="gbk"?>'
        "<TrainingCenterDatabase><Activities>"
        '<Activity Sport="Running"><Notes>太湖晨跑</Notes></Activity>'
        "</Activities></TrainingCenterDatabase>"
    )
    path = _write(tmp_path / "A.TCX", text.encode("gbk"))
    assert _lines(path) == ["太湖晨跑"]


def test_garbage_wrong_root_and_entity_rejected(tmp_path):
    for index, payload in enumerate(
        [
            "这不是运动记录".encode(),
            b"",
            "<gpx><wpt><name>天坛</name></wpt></gpx>".encode(),
            b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "boom">]>'
            b"<TrainingCenterDatabase><Activities>"
            b"<Activity><Notes>&e;</Notes></Activity>"
            b"</Activities></TrainingCenterDatabase>",
            _BASIC[:120],
        ]
    ):
        path = tmp_path / f"bad{index}.tcx"
        path.write_bytes(payload)
        assert classify_import_urls([path.as_uri()]) == []


def test_trackpoints_and_metadata_only_rejected(tmp_path):
    data = f"""<TrainingCenterDatabase {_NS}><Activities>
<Activity Sport="Running"><Id>2026-01-01T00:00:00Z</Id>
<Lap><TotalTimeSeconds>60</TotalTimeSeconds><Track>
<Trackpoint><Time>2026-01-01T00:00:01Z</Time>
<AltitudeMeters>50</AltitudeMeters></Trackpoint></Track></Lap>
<Creator><Name>Garmin Forerunner 955</Name></Creator>
</Activity></Activities>
<Author><Name>Garmin Connect</Name></Author>
</TrainingCenterDatabase>""".encode()
    path = _write(tmp_path / "a.tcx", data)
    assert classify_import_urls([path.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    tcx_path = _write(folder / "2.tcx", _BASIC)
    (folder / "3.tcx").write_text("不是运动记录", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), tcx_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_tcx_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.tcx", _BASIC)
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    steps = "".join(f"<Step><Name>步骤{i}</Name></Step>" for i in range(120_000))
    data = (
        f"<TrainingCenterDatabase {_NS}><Workouts>"
        f'<Workout Sport="Running"><Name>大课表</Name>{steps}</Workout>'
        "</Workouts></TrainingCenterDatabase>"
    ).encode()
    path = _write(tmp_path / "big.tcx", data)
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "大课表"
    assert lines[-1] == "步骤99998"


def test_cli_tcx_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "a.tcx", _BASIC)
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TCX 运动记录 .tcx" in usage_text("0.0.0")

    bad = tmp_path / "bad.tcx"
    bad.write_text("不是运动记录", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TCX 运动记录里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TCX 运动记录" in decision.stderr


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


def test_text_dialog_tcx_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "a.tcx", _BASIC)
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.geojson *.topojson *.osm *.gml *.dbf *.tcx" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_tcx(tmp_path):
    path = _write(tmp_path / "a.tcx", _BASIC)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
