""".ics/.ical/.vcf/.vcard 日历与名片抽文字导入（ADR-885）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook/网页存档/笔记本/大纲/翻译文件/文
献库全认，唯独日历与名片全路不认；改扩展名
当 txt 会把时间、UID、邮箱、电话与折行转义一
起打。改：分类单点只抽标题/参与人/地点/说
明/分类与姓名/机构/职务/备注为单个纯文本
.txt 进同一缓存与文本预览队列，顶层拖放/粘
贴/命令行/转发、文本对话框、文件夹内成员都
认；无条目文字走既有空包承接面，压缩包内成
员不递归。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import unquote

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls


def _write(tmp_path, name, text):
    doc = tmp_path / name
    doc.write_text(text, encoding="utf-8")
    return doc


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def _only_text(groups):
    assert len(groups) == 1
    kind, urls = groups[0]
    assert kind == "text"
    assert len(urls) == 1
    return _read(urls[0])


def test_ics_event_fields_and_identifiers_excluded(tmp_path):
    doc = _write(
        tmp_path,
        "cal.ics",
        "BEGIN:VCALENDAR\r\n"
        "X-WR-CALNAME:工作日历\r\n"
        "BEGIN:VEVENT\r\n"
        "UID:abc-123@example.com\r\n"
        "DTSTART:20261220T140000\r\n"
        "SUMMARY:季度复盘会议\r\n"
        "ORGANIZER;CN=张三:mailto:zhang@example.com\r\n"
        "ATTENDEE;CN=李四:mailto:li@example.com\r\n"
        "LOCATION:三楼会议室\r\n"
        "DESCRIPTION:带上季度报告。\\n提前十分钟到。\r\n"
        "CATEGORIES:工作,复盘\r\n"
        "URL:https://example.com/meet\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "工作日历\n"
        "季度复盘会议\n"
        "张三、李四\n"
        "三楼会议室\n"
        "带上季度报告。\n"
        "提前十分钟到。\n"
        "工作, 复盘\n"
    )


def test_ics_folding_escapes_and_alarm_timezone_skipped(tmp_path):
    doc = _write(
        tmp_path,
        "cal.ical",
        "BEGIN:VCALENDAR\n"
        "BEGIN:VTIMEZONE\n"
        "TZID:Asia/Shanghai\n"
        "BEGIN:STANDARD\n"
        "SUMMARY:时区规则不进\n"
        "END:STANDARD\n"
        "END:VTIMEZONE\n"
        "BEGIN:VEVENT\n"
        "SUMMARY:长标题折行继\n"
        " 续部分\\, 带逗号\n"
        "DESCRIPTION:说明\\; 分号\n"
        "BEGIN:VALARM\n"
        "DESCRIPTION:提醒文案不进\n"
        "END:VALARM\n"
        "END:VEVENT\n"
        "BEGIN:VTODO\n"
        "SUMMARY:待办事项\n"
        "END:VTODO\n"
        "END:VCALENDAR\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "长标题折行继续部分, 带逗号\n说明; 分号\n待办事项\n"
    )


def test_ics_quoted_cn_param_with_comma(tmp_path):
    doc = _write(
        tmp_path,
        "cal.ics",
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:Review\n"
        'ORGANIZER;CN="Doe, Jane":mailto:jane@example.com\n'
        "END:VEVENT\nEND:VCALENDAR\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "Review\nDoe, Jane\n"


def test_vcf_card_fields_and_contacts_excluded(tmp_path):
    doc = _write(
        tmp_path,
        "cards.vcf",
        "BEGIN:VCARD\n"
        "VERSION:3.0\n"
        "FN:王五\n"
        "NICKNAME:老王\n"
        "ORG:示例科技;研发部\n"
        "TITLE:高级工程师\n"
        "ROLE:架构\n"
        "EMAIL:wang@example.com\n"
        "TEL:+86-138-0000-0000\n"
        "ADR:;;幸福路一号;北京;;100000;中国\n"
        "NOTE:喜欢打字练习。\n"
        "CATEGORIES:同事,朋友\n"
        "END:VCARD\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "王五\n老王\n示例科技 研发部\n高级工程师\n架构\n喜欢打字练习。\n同事, 朋友\n"
    )


def test_vcf_name_from_structured_n(tmp_path):
    doc = _write(
        tmp_path,
        "cards.vcard",
        "BEGIN:VCARD\nVERSION:4.0\nN:赵;六;;;\nEND:VCARD\n"
        "BEGIN:VCARD\nVERSION:4.0\nN:Doe;Jane;;Dr.;\nEND:VCARD\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "赵六\nDr. Jane Doe\n"


def test_vcf_quoted_printable_charset(tmp_path):
    doc = _write(
        tmp_path,
        "old.vcf",
        "BEGIN:VCARD\n"
        "VERSION:2.1\n"
        "FN;ENCODING=QUOTED-PRINTABLE;CHARSET=UTF-8:"
        "=E5=BC=A0=E4=B8=89\n"
        "NOTE;ENCODING=QUOTED-PRINTABLE;CHARSET=UTF-8:"
        "=E5=96=9C=E6=AC=A2=E6=89=93=E5=AD=97\n"
        "END:VCARD\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "张三\n喜欢打字\n"


def test_vcf_group_prefix_and_repeated_org_deduped(tmp_path):
    card = (
        "BEGIN:VCARD\nFN:{name}\nORG:同一公司\n"
        "item1.EMAIL:a@example.com\nitem1.X-ABLabel:工作\nEND:VCARD\n"
    )
    doc = _write(
        tmp_path,
        "cards.vcf",
        card.format(name="甲") + card.format(name="乙"),
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "甲\n同一公司\n乙\n"


def test_ics_gbk_bytes(tmp_path):
    doc = tmp_path / "cal.ics"
    doc.write_bytes(
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:中文会议\n"
        "LOCATION:会议室\nEND:VEVENT\nEND:VCALENDAR\n".encode("gbk")
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "中文会议\n会议室\n"


def test_not_calendar_card_returns_empty(tmp_path):
    plain_ics = _write(tmp_path, "plain.ics", "只是普通文本\n没有条目\n")
    time_only = _write(
        tmp_path,
        "time.ics",
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:x\nDTSTART:20261220T140000\n"
        "END:VEVENT\nEND:VCALENDAR\n",
    )
    contact_only = _write(
        tmp_path,
        "contact.vcf",
        "BEGIN:VCARD\nEMAIL:a@example.com\nTEL:123\nEND:VCARD\n",
    )
    for doc in (plain_ics, time_only, contact_only):
        assert classify_import_urls([doc.as_uri()]) == []


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write(
        folder,
        "b.ics",
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:乙\nEND:VEVENT\nEND:VCALENDAR\n",
    )
    (folder / "c.vcf").write_text("不是名片", encoding="utf-8")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_bad_empty_missing_return_empty(tmp_path):
    empty = _write(tmp_path, "empty.ics", "")
    assert classify_import_urls([empty.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.vcf").as_uri()]) == []


def test_folder_plus_same_ics_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(
        folder,
        "cal.ics",
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:正文\nEND:VEVENT\nEND:VCALENDAR\n",
    )
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["cal.txt"])]


def test_ics_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr(
            "inner.ics",
            "BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:正文\nEND:VEVENT\nEND:VCALENDAR\n",
        )
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_ics_accepted_bad_and_cap(tmp_path):
    doc = _write(
        tmp_path,
        "a.ics",
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:正文\nEND:VEVENT\nEND:VCALENDAR\n",
    )
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".ics/.ical/.vcf/.vcard" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.vcf", "不是名片")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "日历/名片里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个日历/名片文件" in decision.stderr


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


def test_text_dialog_ics_expands_and_filter_lists_it(tmp_path):
    doc = _write(
        tmp_path,
        "a.ics",
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:正文\nEND:VEVENT\nEND:VCALENDAR\n",
    )
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.ics *.ical *.vcf *.vcard" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选日历不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_vcf(tmp_path):
    doc = _write(tmp_path, "a.vcf", "BEGIN:VCARD\nFN:正文\nEND:VCARD\n")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
