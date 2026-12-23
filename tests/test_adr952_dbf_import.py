"""DBF 属性表导入（ADR-952）。

盘点：.dbf 是 dBASE 表格、也是
Shapefile 的属性表（同名 .shp
几何旁的 .dbf 以定宽字段记录载
地名说明，QGIS/GDAL/开放数据门
户都导出），全路不认——地名与
说明只能在 GIS 软件里逐个复制。
改：定宽记录解析抽取（NAME 先
行、其余名称/说明随后、人读字
段写「名：值」，数值/日期/逻
辑/备注指针/机器 id/编码字段/
纯 URL/纯数值不进，编码认同名
.cpg 与语言驱动号、无标记
UTF-8 优先 GB18030 回落），抽
单个纯文本 .txt 进同一缓存与文
本预览队列，顶层拖放/粘贴/命
令行/转发、文本对话框、文件夹
内成员都认；表头不合形/只有数
值分类不认，压缩包内成员不递
归，备注伴随文件不跟随。测试
数据手写 DBF（与真实文件同
形）。
"""

import struct
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


def _dbf(fields, rows, *, version=0x03, ldid=0, encoding="utf-8", backlink=0):
    """手写 DBF 字节：fields=(名,类型,宽[,小数位])，rows=值行。

    行首元素可为删除标记字节（b"*" 已
    删记录），其余值按字段序给：字符
    字段左对齐空格填充、数值右对齐。
    字符字段小数位非零时按长度扩展形
    （宽 = 低字节 + 小数位×256）写记
    录，表头长度含 backlink 填充。
    """
    widths = []
    for field in fields:
        width = field[2]
        if field[1] == "C" and len(field) > 3 and field[3]:
            width = field[2] + field[3] * 256
        widths.append(width)
    header_len = 32 + 32 * len(fields) + 1 + backlink
    record_len = 1 + sum(widths)
    header = bytearray(32)
    header[0] = version
    header[1:4] = bytes([126, 12, 23])
    struct.pack_into("<IHH", header, 4, len(rows), header_len, record_len)
    header[29] = ldid
    out = bytearray(header)
    for field in fields:
        desc = bytearray(32)
        name = field[0].encode("ascii")
        desc[: len(name)] = name
        desc[11] = ord(field[1])
        desc[16] = field[2]
        desc[17] = field[3] if len(field) > 3 else 0
        out += desc
    out += b"\x0d" + b"\x00" * backlink
    for row in rows:
        flag = b" "
        values = row
        if isinstance(row[0], bytes) and len(row[0]) == 1 and row[0] in b" *":
            flag, values = row[0], row[1:]
        out += flag
        for field, width, value in zip(fields, widths, values, strict=True):
            raw = value if isinstance(value, bytes) else str(value).encode(encoding)
            assert len(raw) <= width, (field, value)
            if field[1] in "NF":
                out += raw.rjust(width, b" ")
            else:
                out += raw.ljust(width, b" ")
    out += b"\x1a"
    return bytes(out)


_BASIC_FIELDS = [
    ("CITY", "C", 20),
    ("NAME", "C", 30),
    ("DESCRIPTIO", "C", 60),
    ("NAME_EN", "C", 40),
    ("AREA", "N", 12),
    ("TYPE", "C", 20),
]
_BASIC = _dbf(
    _BASIC_FIELDS,
    [
        ["北京", "天坛", "明清祭天场所", "Temple of Heaven", "2730000", "park"],
        ["北京", "景山", "", "Prospect Hill", "230000", "park"],
    ],
)
_BASIC_LINES = [
    "天坛",
    "Temple of Heaven",
    "明清祭天场所",
    "CITY：北京",
    "景山",
    "Prospect Hill",
    "CITY：北京",
]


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


def test_record_order_and_field_buckets(tmp_path):
    path = _write(tmp_path / "a.dbf", _BASIC)
    assert _lines(path) == _BASIC_LINES


def test_deleted_numeric_date_memo_id_and_html(tmp_path):
    fields = [
        ("FID", "N", 6),
        ("NAME", "C", 30),
        ("DESCRIPTIO", "C", 120),
        ("OPERATOR", "C", 40),
        ("ADDRESS", "C", 40),
        ("WEBSITE", "C", 40),
        ("PASSWORD", "C", 20),
        ("CODE", "C", 12),
        ("OPEN_DATE", "D", 8),
        ("IS_OPEN", "L", 1),
        ("MEMO_PTR", "M", 10),
    ]
    path = _write(
        tmp_path / "a.dbf",
        _dbf(
            fields,
            [
                [
                    "1",
                    "北海公园",
                    '<p>皇家<b>园林</b><a href="https://example.com">详情</a></p>',
                    "北京市公园管理中心",
                    "文津街1号",
                    "https://example.com",
                    "不应出现",
                    "110102",
                    "19250101",
                    "T",
                    "1",
                ],
                [
                    b"*",
                    "2",
                    "已删地标",
                    "删除记录说明",
                    "某单位",
                    "某街",
                    "",
                    "",
                    "",
                    "",
                    "F",
                    "2",
                ],
            ],
        ),
    )
    assert _lines(path) == [
        "北海公园",
        "皇家园林详情",
        "OPERATOR：北京市公园管理中心",
        "ADDRESS：文津街1号",
    ]


def test_name_variants_notes_and_human_fields(tmp_path):
    fields = [
        ("TITLE", "C", 30),
        ("NAME", "C", 30),
        ("OFFICIAL_N", "C", 30),
        ("NAME_ZH", "C", 30),
        ("PARK_NAME", "C", 30),
        ("LABEL", "C", 30),
        ("NOTE", "C", 30),
        ("REMARK", "C", 30),
        ("CITY", "C", 30),
        ("BRAND", "C", 30),
        ("CATEGORY", "C", 30),
        ("HOMEPAGE", "C", 40),
        ("HEIGHT", "C", 12),
        ("BUILT", "C", 12),
        ("SECRET_NAM", "C", 30),
    ]
    path = _write(
        tmp_path / "a.dbf",
        _dbf(
            fields,
            [
                [
                    "题名地标",
                    "主名",
                    "官方名",
                    "中文名",
                    "公园名",
                    "标签名",
                    "周一闭馆",
                    "备注文字",
                    "Beijing",
                    "Starbucks",
                    "park",
                    "https://example.com",
                    "123.5",
                    "2020-01-01",
                    "不应出现",
                ]
            ],
        ),
    )
    assert _lines(path) == [
        "主名",
        "题名地标",
        "官方名",
        "中文名",
        "公园名",
        "标签名",
        "周一闭馆",
        "备注文字",
        "CITY：Beijing",
        "BRAND：Starbucks",
    ]


def test_cpg_gbk_and_uppercase_suffix(tmp_path):
    fields = [("NAME", "C", 30), ("DESCRIPTIO", "C", 60)]
    path = _write(
        tmp_path / "A.DBF",
        _dbf(fields, [["西湖", "杭州名胜"]], encoding="gbk"),
    )
    (tmp_path / "A.CPG").write_text("936", encoding="ascii")
    assert _lines(path) == ["西湖", "杭州名胜"]


def test_ldid_gbk_and_utf8_preferred_over_ansi(tmp_path):
    fields = [("NAME", "C", 30)]
    path = _write(
        tmp_path / "a.dbf",
        _dbf(fields, [["太湖"]], ldid=0x7A, encoding="gbk"),
    )
    assert _lines(path) == ["太湖"]
    path = _write(
        tmp_path / "b.dbf",
        _dbf(fields, [["太湖"]], ldid=0x57, encoding="utf-8"),
    )
    assert _lines(path) == ["太湖"]


def test_unmarked_gbk_fallback(tmp_path):
    fields = [("NAME", "C", 30), ("DESCRIPTIO", "C", 60)]
    path = _write(
        tmp_path / "a.dbf",
        _dbf(fields, [["天坛", "明清祭天场所"]], encoding="gbk"),
    )
    assert _lines(path) == ["天坛", "明清祭天场所"]


def test_vfp_backlink_and_extended_char_length(tmp_path):
    fields = [("NAME", "C", 30)]
    path = _write(
        tmp_path / "a.dbf",
        _dbf(fields, [["西湖"]], version=0x30, backlink=263),
    )
    assert _lines(path) == ["西湖"]

    long_desc = "说明" * 40
    fields = [("NAME", "C", 20), ("DESCRIPTIO", "C", 10, 1), ("CITY", "C", 20)]
    path = _write(
        tmp_path / "b.dbf",
        _dbf(fields, [["天坛", long_desc, "北京"]]),
    )
    assert _lines(path) == ["天坛", long_desc, "CITY：北京"]


def test_garbage_wrong_version_and_bad_header_rejected(tmp_path):
    fields = [("NAME", "C", 30)]
    good = _dbf(fields, [["天坛"]])
    bad_version = bytearray(good)
    bad_version[0] = 0xFF
    bad_type = bytearray(good)
    bad_type[32 + 11] = ord("Z")
    bad_record_len = bytearray(good)
    struct.pack_into("<H", bad_record_len, 10, 5)
    no_char = _dbf([("AREA", "N", 12)], [["123"]])
    for index, payload in enumerate(
        [
            "这不是属性表".encode(),
            b"",
            bytes(bad_version),
            bytes(bad_type),
            bytes(bad_record_len),
            no_char,
            good[:40],
        ]
    ):
        path = tmp_path / f"bad{index}.dbf"
        path.write_bytes(payload)
        assert classify_import_urls([path.as_uri()]) == []


def test_numeric_and_classification_only_rejected(tmp_path):
    fields = [("TYPE", "C", 20), ("AREA", "N", 12), ("CODE", "C", 12)]
    path = _write(tmp_path / "a.dbf", _dbf(fields, [["park", "100", "110101"]]))
    assert classify_import_urls([path.as_uri()]) == []
    fields = [("NAME", "C", 30), ("TYPE", "C", 20)]
    path = _write(tmp_path / "b.dbf", _dbf(fields, [["", "park"]]))
    assert classify_import_urls([path.as_uri()]) == []


def test_truncated_tail_record_ignored(tmp_path):
    fields = [("NAME", "C", 30)]
    data = _dbf(fields, [["天坛"], ["景山"]])
    path = _write(tmp_path / "a.dbf", data[:-10])
    assert _lines(path) == ["天坛"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    dbf_path = _write(folder / "2.dbf", _BASIC)
    (folder / "3.dbf").write_text("不是属性表", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), dbf_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_dbf_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.dbf", _BASIC)
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    fields = [("NAME", "C", 16)]
    rows = [[f"地标{i}"] for i in range(120_000)]
    path = _write(tmp_path / "big.dbf", _dbf(fields, rows))
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "地标0"
    assert lines[-1] == "地标99999"


def test_cli_dbf_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "a.dbf", _BASIC)
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "DBF 属性表 .dbf" in usage_text("0.0.0")

    bad = tmp_path / "bad.dbf"
    bad.write_text("不是属性表", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "DBF 属性表里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个DBF 属性表" in decision.stderr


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


def test_text_dialog_dbf_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "a.dbf", _BASIC)
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.geojson *.topojson *.osm *.gml *.dbf" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_dbf(tmp_path):
    path = _write(tmp_path / "a.dbf", _BASIC)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_cjk_spaces_and_duplicate_names_kept(tmp_path):
    fields = [("NAME", "C", 30), ("DESCRIPTIO", "C", 60)]
    path = _write(
        tmp_path / "a.dbf",
        _dbf(
            fields,
            [
                ["同 名", "汉字 折行 与 English 空格"],
                ["同 名", ""],
            ],
        ),
    )
    assert _lines(path) == ["同名", "汉字折行与 English 空格", "同名"]
