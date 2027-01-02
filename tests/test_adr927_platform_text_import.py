"""平台条目文字导入（ADR-927）。

盘点：各平台自家条目容器全路不认——
.plist/.properties/.desktop/.directory/
.reg/.inf/.service 里的名称/说明/文案
只能逐字段复制。改：只抽人写的字符串
值（键名/路径/数值/二进制、敏感与元
数据键、纯 URL/UUID 不进正文）为单个
纯文本 .txt 进同一缓存与文本预览队
列，顶层拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；无文字走既
有空包承接面，压缩包内成员不递归。
"""

import plistlib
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


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return _read(groups[0][1][0]).splitlines()


def test_plist_xml_strings_and_skips(tmp_path):
    doc = _write(
        tmp_path,
        "a.plist",
        plistlib.dumps(
            {
                "Title": "标题甲",
                "Note": "说明一句话",
                "password": "口令值",
                "count": 3,
                "enabled": True,
                "items": ["条目一", "https://example.com/a", "条目一"],
                "nested": {"api_token": "令牌值", "text": "嵌套正文"},
            },
            sort_keys=False,
        ),
    )
    assert _lines(doc) == ["标题甲", "说明一句话", "条目一", "嵌套正文"]


def test_plist_binary_and_entity_rejected(tmp_path):
    doc = _write(
        tmp_path,
        "b.plist",
        plistlib.dumps({"Title": "二进制标题"}, fmt=plistlib.FMT_BINARY),
    )
    assert _lines(doc) == ["二进制标题"]

    bad = _write(
        tmp_path,
        "bad.plist",
        '<?xml version="1.0"?><!DOCTYPE plist [<!ENTITY x "展开文字">]>'
        '<plist version="1.0"><string>&x;</string></plist>',
    )
    assert classify_import_urls([bad.as_uri()]) == []


def test_properties_escapes_continuation_and_skips(tmp_path):
    doc = _write(
        tmp_path,
        "a.properties",
        "# 注释\n"
        "! 注释二\n"
        "greeting=你好世界这是一句话\n"
        "app.title: 标题甲\n"
        "esc=\\u4e2d\\u6587转义文字\n"
        "cont=续行前半\\\n"
        "  后半文字\n"
        "app.password=口令值\n"
        "server.url=https://example.com/a\n"
        "count=42\n"
        "enabled=true\n"
        "onlykey\n",
    )
    assert _lines(doc) == [
        "你好世界这是一句话",
        "标题甲",
        "中文转义文字",
        "续行前半后半文字",
    ]


def test_desktop_and_directory_whitelist(tmp_path):
    doc = _write(
        tmp_path,
        "a.desktop",
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=示例应用\n"
        "Name[zh_CN]=中文示例\n"
        "GenericName=打字练习工具\n"
        "Comment=这是一个示例说明\n"
        "Keywords=打字;练习;\n"
        "Exec=/usr/bin/demo\n"
        "Icon=demo\n"
        "Categories=Education;\n"
        "[Desktop Action new]\n"
        "Name=新建窗口\n"
        "Exec=/usr/bin/demo --new\n",
    )
    assert _lines(doc) == [
        "示例应用",
        "中文示例",
        "打字练习工具",
        "这是一个示例说明",
        "打字",
        "练习",
        "新建窗口",
    ]

    folder = _write(
        tmp_path,
        "a.directory",
        "[Desktop Entry]\nName=示例目录\nComment=目录说明文字\nIcon=folder\n",
    )
    assert _lines(folder) == ["示例目录", "目录说明文字"]


def test_service_description_only(tmp_path):
    doc = _write(
        tmp_path,
        "a.service",
        "[Unit]\n"
        "Description=示例服务说明文字\n"
        "Documentation=https://example.com/docs\n"
        "After=network.target\n"
        "[Service]\n"
        "ExecStart=/usr/bin/demo\n",
    )
    assert _lines(doc) == ["示例服务说明文字"]


def test_reg_strings_and_skips(tmp_path):
    doc = _write(
        tmp_path,
        "a.reg",
        (
            "Windows Registry Editor Version 5.00\n"
            "\n"
            "[HKEY_CURRENT_USER\\Software\\Demo]\n"
            '"Title"="注册表里的中文标题"\n'
            '@="默认文字"\n'
            '"Quote"="他说\\"你好\\"这句话"\n'
            '"Count"=dword:0000002a\n'
            '"Blob"=hex:01,02,03\n'
            '"Password"="口令值"\n'
            '"Gone"=-\n'
            "\n"
            "[HKEY_CURRENT_USER\\Software\\Demo\\Passwords]\n"
            '"Note"="秘密备注"\n'
            "\n"
            "[-HKEY_CURRENT_USER\\Software\\Old]\n"
            '"Title"="已删除的标题"\n'
        ).encode("utf-16"),
    )
    assert _lines(doc) == [
        "注册表里的中文标题",
        "默认文字",
        '他说"你好"这句话',
    ]


def test_reg_without_header_rejected(tmp_path):
    doc = _write(tmp_path, "bad.reg", '"Title"="无头文字"\n')
    assert classify_import_urls([doc.as_uri()]) == []


def test_inf_strings_section_only(tmp_path):
    doc = _write(
        tmp_path,
        "a.inf",
        "[Version]\n"
        "Provider=%ProviderName%\n"
        "[Strings]\n"
        'ProviderName="示例厂商中文名"\n'
        'Desc="驱动说明中文标题 ; 含分号"\n'
        "Plain=未引号的说明文字 ; 行尾注释\n"
        "PathOnly=%SystemRoot%\\drivers\n"
        'WithVar="%AppName% 设置向导"\n'
        "count=42\n"
        "[SourceDisksNames]\n"
        '1="安装盘"\n',
    )
    assert _lines(doc) == [
        "示例厂商中文名",
        "驱动说明中文标题 ; 含分号",
        "未引号的说明文字",
        "设置向导",
    ]


def test_keys_only_and_bad_return_empty(tmp_path):
    for name, content in (
        ("a.plist", plistlib.dumps({"count": 3})),
        ("b.properties", "count=42\nonlykey\n"),
        ("c.desktop", "[Desktop Entry]\nExec=/usr/bin/demo\nIcon=demo\n"),
        ("d.service", "[Service]\nExecStart=/usr/bin/demo\n"),
        ("e.inf", "[Version]\nProvider=%X%\n"),
        ("f.plist", "不是 plist"),
        ("g.properties", ""),
    ):
        doc = _write(tmp_path, name, content)
        assert classify_import_urls([doc.as_uri()]) == [], name


def test_uppercase_suffix(tmp_path):
    doc = _write(tmp_path, "A.DESKTOP", "[Desktop Entry]\nName=大写后缀正文\n")
    assert _lines(doc) == ["大写后缀正文"]


def test_platform_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    _write(folder, "2.desktop", "[Desktop Entry]\nName=夹内标题\n")
    _write(folder, "3.service", "[Service]\nExecStart=/usr/bin/demo\n")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_folder_plus_same_platform_dedupes(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    doc = _write(folder, "a.properties", "title=夹内正文\n")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["a.txt"])]


def test_platform_inside_archive_not_recursive(tmp_path):
    doc = _write(tmp_path, "a.desktop", "[Desktop Entry]\nName=包内标题\n")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(doc, "a.desktop")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_platform_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.desktop", "[Desktop Entry]\nName=标题甲\n")
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert "平台条目" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.desktop", "[Desktop Entry]\nExec=/bin/x\n")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "平台条目里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个平台条目文件" in decision.stderr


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


def test_text_dialog_platform_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.properties", "title=标题甲\n")
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for suffix in (
        "*.plist",
        "*.properties",
        "*.desktop",
        "*.directory",
        "*.reg",
        "*.inf",
        "*.service",
    ):
        assert suffix in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_platform(tmp_path):
    doc = _write(tmp_path, "a.service", "[Unit]\nDescription=正文\n")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
