"""GEDCOM 家谱 .ged 导入（ADR-948）。

盘点：GEDCOM 是家谱交换标准格式
（HEAD 头、INDI 人物/FAM 家庭/NOTE
备注记录，行格式「层级 [@引用@] 标
签 值」，Ancestry/MyHeritage/族谱软
件都导出），全路不认——人物姓名、生
平事件与家庭关系只能在家谱软件里逐
个复制。改：行解析有界抽取（姓名去
斜杠姓氏、事件拼关系行、备注续接、
指针就地展开），抽单个纯文本 .txt
进同一缓存与文本预览队列，顶层拖放/
粘贴/命令行/转发、文本对话框、文件
夹内成员都认；首条不是 HEAD/只有题
名不认，压缩包内成员不递归。测试数
据手写 GEDCOM（与真实文件同形）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_BASIC = """0 HEAD
1 SOUR MyHeritage
1 CHAR UTF-8
0 @I1@ INDI
1 NAME 张 /三/
1 SEX M
1 BIRT
2 DATE 1 JAN 1900
2 PLAC 北京
1 OCCU 教师
1 NOTE @N1@
0 @I2@ INDI
1 NAME 李 /四/
1 BIRT
2 DATE ABT 1905
0 @I3@ INDI
1 NAME 张 /小明/
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
1 MARR
2 DATE 1925
2 PLAC 上海
0 @N1@ NOTE 张三是家中长子，
1 CONT 幼年随父迁居。
0 TRLR
"""
_BASIC_LINES = [
    "张三",
    "张三 · 出生：1 JAN 1900，北京",
    "张三 · 职业：教师",
    "张三是家中长子，",
    "幼年随父迁居。",
    "李四",
    "李四 · 出生：约1905",
    "张小明",
    "张三 与 李四",
    "子女：张小明",
    "张三 与 李四 · 结婚：1925，上海",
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


def test_people_events_family_and_pointer_note(tmp_path):
    path = tmp_path / "a.ged"
    path.write_text(_BASIC, encoding="utf-8")
    assert _lines(path) == _BASIC_LINES


def test_name_variants_and_subfields(tmp_path):
    path = tmp_path / "a.ged"
    path.write_text(
        "0 HEAD\n1 CHAR UTF-8\n"
        "0 @I1@ INDI\n1 NAME John /Smith/\n1 NAME Johnny\n"
        "0 @I2@ INDI\n1 NAME\n2 GIVN 小红\n2 SURN 王\n"
        "0 TRLR\n",
        encoding="utf-8",
    )
    assert _lines(path) == ["John Smith", "Johnny", "小红王"]


def test_inline_note_cont_conc_and_escape(tmp_path):
    path = tmp_path / "a.ged"
    path.write_text(
        "0 HEAD\n0 @I1@ INDI\n1 NAME 王 /五/\n"
        "1 NOTE 第一行@@邮箱\n2 CONT 第二行\n2 CONC 续接\n"
        "0 @N9@ NOTE 独立备注\n1 CONT 续行\n"
        "0 TRLR\n",
        encoding="utf-8",
    )
    assert _lines(path) == ["王五", "第一行@邮箱", "第二行续接", "独立备注", "续行"]


def test_events_titles_and_date_prefixes(tmp_path):
    path = tmp_path / "a.ged"
    path.write_text(
        "0 HEAD\n0 @I1@ INDI\n1 NAME 赵 /六/\n"
        "1 TITL 族长\n"
        "1 DEAT Y\n2 DATE BEF 1980\n2 PLAC 天津\n"
        "1 BURI\n2 DATE AFT 1980\n"
        "1 EVEN\n2 TYPE 迁居\n2 DATE 1950\n2 PLAC 南京\n"
        "1 CHR\n"
        "0 TRLR\n",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "赵六",
        "赵六 · 头衔：族长",
        "赵六 · 逝世：早于1980，天津",
        "赵六 · 安葬：晚于1980",
        "赵六 · 迁居：1950，南京",
    ]


def test_source_and_object_records(tmp_path):
    path = tmp_path / "a.ged"
    path.write_text(
        "0 HEAD\n"
        "0 @S1@ SOUR\n1 TITL 张氏族谱\n1 AUTH 张三 编\n"
        "1 TEXT 始祖讳大，字子明。\n2 CONT 世居北京。\n"
        "0 @O1@ OBJE\n1 TITL 全家福\n1 NOTE 摄于 1930 年\n"
        "0 TRLR\n",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "张氏族谱",
        "作者：张三编",
        "始祖讳大，字子明。",
        "世居北京。",
        "全家福",
        "摄于 1930 年",
    ]


def test_metadata_and_pointers_skipped(tmp_path):
    path = tmp_path / "a.ged"
    path.write_text(
        "0 HEAD\n1 SOUR 软件名\n1 FILE a.ged\n"
        "0 @U1@ SUBM\n1 NAME 提交者\n"
        "0 @R1@ REPO\n1 NAME 档案馆\n"
        "0 @I1@ INDI\n1 NAME 孙 /七/\n1 SEX F\n1 FAMS @F1@\n"
        "1 _UID ABC123\n"
        "0 TRLR\n",
        encoding="utf-8",
    )
    assert _lines(path) == ["孙七"]


def test_uppercase_suffix_and_gbk_fallback(tmp_path):
    path = tmp_path / "A.GED"
    path.write_bytes(
        "0 HEAD\n1 CHAR GBK\n0 @I1@ INDI\n1 NAME 周 /八/\n0 TRLR\n".encode("gbk")
    )
    assert _lines(path) == ["周八"]


def test_ansel_and_unicode_without_bom(tmp_path):
    ansel = tmp_path / "ansel.ged"
    ansel.write_bytes(
        b"0 HEAD\n1 CHAR ANSEL\n0 @I1@ INDI\n1 NAME Ren\xe2ee /Dupont/\n0 TRLR\n"
    )
    assert _lines(ansel) == ["Renee Dupont"]
    unicode_path = tmp_path / "unicode.ged"
    unicode_path.write_bytes(
        "0 HEAD\n1 CHAR UNICODE\n0 @I1@ INDI\n1 NAME 吴 /九/\n0 TRLR\n".encode(
            "utf-16-le"
        )
    )
    assert _lines(unicode_path) == ["吴九"]


def test_no_head_and_garbage_rejected(tmp_path):
    for index, payload in enumerate(
        [
            "0 @I1@ INDI\n1 NAME 张 /三/\n0 TRLR\n",
            "这不是家谱\n只是普通文本\n",
            "",
        ]
    ):
        path = tmp_path / f"bad{index}.ged"
        path.write_text(payload, encoding="utf-8")
        assert classify_import_urls([path.as_uri()]) == []


def test_title_only_and_empty_people_rejected(tmp_path):
    path = tmp_path / "a.ged"
    path.write_text(
        "0 HEAD\n0 @S1@ SOUR\n1 TITL 只有题名\n1 AUTH 佚名\n0 TRLR\n",
        encoding="utf-8",
    )
    assert classify_import_urls([path.as_uri()]) == []
    empty = tmp_path / "b.ged"
    empty.write_text("0 HEAD\n0 @I1@ INDI\n1 SEX M\n0 TRLR\n", encoding="utf-8")
    assert classify_import_urls([empty.as_uri()]) == []


def test_single_spouse_and_dangling_pointers(tmp_path):
    path = tmp_path / "a.ged"
    path.write_text(
        "0 HEAD\n"
        "0 @I1@ INDI\n1 NAME 郑 /十/\n1 NOTE @N404@\n"
        "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I404@\n"
        "1 MARR\n2 DATE 1960\n"
        "0 TRLR\n",
        encoding="utf-8",
    )
    assert _lines(path) == ["郑十", "郑十 · 结婚：1960"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    ged_path = folder / "2.ged"
    ged_path.write_text(
        "0 HEAD\n0 @I1@ INDI\n1 NAME 夹 /内人/\n0 TRLR\n", encoding="utf-8"
    )
    (folder / "3.ged").write_text("不是家谱", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), ged_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_gedcom_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.ged", _BASIC)
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    people = "".join(f"0 @I{i}@ INDI\n1 NAME 人物{i}\n" for i in range(120_000))
    path = tmp_path / "big.ged"
    path.write_text(f"0 HEAD\n{people}0 TRLR\n", encoding="utf-8")
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "人物0"
    assert lines[-1] == "人物99999"


def test_cli_gedcom_accepted_bad_and_cap(tmp_path):
    path = tmp_path / "a.ged"
    path.write_text(_BASIC, encoding="utf-8")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GEDCOM 家谱 .ged" in usage_text("0.0.0")

    bad = tmp_path / "bad.ged"
    bad.write_text("不是家谱", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GEDCOM 家谱里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GEDCOM 家谱" in decision.stderr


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


def test_text_dialog_gedcom_expands_and_filter_lists_it(tmp_path):
    path = tmp_path / "a.ged"
    path.write_text(_BASIC, encoding="utf-8")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.dbk *.abw *.zabw *.graphml *.ged" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_gedcom(tmp_path):
    path = tmp_path / "a.ged"
    path.write_text(_BASIC, encoding="utf-8")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_cjk_spaces_and_duplicate_names_kept(tmp_path):
    path = tmp_path / "a.ged"
    path.write_text(
        "0 HEAD\n"
        "0 @I1@ INDI\n1 NAME 同 名\n1 NOTE 汉字 折行 与 English 空格\n"
        "0 @I2@ INDI\n1 NAME 同 名\n"
        "0 TRLR\n",
        encoding="utf-8",
    )
    assert _lines(path) == ["同名", "汉字折行与 English 空格", "同名"]
