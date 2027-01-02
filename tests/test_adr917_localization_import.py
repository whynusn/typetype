"""本地化翻译文案导入（ADR-917）。

盘点：翻译文件认 .po/.pot 与 XLIFF/TMX，
唯 .resx/.strings/.arb/.ftl/.mo 全路不认，
界面文案与译文只能在原工具里逐条复制。
改：文案抽单个纯文本 .txt 进同一缓存与
文本预览队列，顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；无文
案走既有空包承接面，压缩包内成员不递
归，键名/元数据/二进制资源从不进正文。
"""

import plistlib
import struct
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


_RESX = """<?xml version="1.0" encoding="utf-8"?>
<root>
 <resheader name="version"><value>2.0</value></resheader>
 <data name="Hello" xml:space="preserve">
  <value>你好世界</value><comment>问候语</comment>
 </data>
 <data name="Welcome" xml:space="preserve">
  <value>欢迎 {0} 来到{1}</value>
 </data>
 <data name="Icon" type="System.Drawing.Icon, System.Drawing">
  <value>AAABAAEA</value>
 </data>
 <data name="&gt;&gt;Hello.Name"><value>Hello</value></data>
 <metadata name="Hello.TrayLocation" type="System.Drawing.Point">
  <value>17, 17</value>
 </metadata>
</root>
"""

_STRINGS = """/* 本地化文案 */
"Hello world" = "你好世界";
"Hello world" = "你好世界";
app_title = "我的应用";
// 退出按钮
"Quit" = "退出 \\U2014 确认";
bare_key = bare_value;
"""

_ARB = """{
 "@@locale": "zh",
 "hello": "你好 {name}",
 "@hello": {"description": "问候", "placeholders": {"name": {"type": "String"}}},
 "welcome": "欢迎来到这里",
 "count": 3
}
"""

_FTL = """# 界面文案
hello = 你好 { $name }
    .title = 标题文字
-brand = 星野
about = 关于 { -brand }
apples = 你有 { $count ->
    [one] 一个苹果
   *[other] { $count } 个苹果
} 在篮子里
literal = { "字面文字" } 照留
"""


def _mo_bytes(pairs, endian="<"):
    n = len(pairs)
    header = 28
    orig_offset = header
    trans_offset = orig_offset + n * 8
    data_offset = trans_offset + n * 8
    out = struct.pack(
        endian + "IIIIIII", 0x950412DE, 0, n, orig_offset, trans_offset, 0, 0
    )
    position = data_offset
    entries = []
    for original, _translation in pairs:
        entries.append((len(original), position))
        position += len(original) + 1
    for size, pos in entries:
        out += struct.pack(endian + "II", size, pos)
    entries = []
    for _original, translation in pairs:
        entries.append((len(translation), position))
        position += len(translation) + 1
    for size, pos in entries:
        out += struct.pack(endian + "II", size, pos)
    for original, _translation in pairs:
        out += original + b"\x00"
    for _original, translation in pairs:
        out += translation + b"\x00"
    return out


_MO_PAIRS = [
    (b"", "Content-Type: text/plain; charset=UTF-8\n".encode()),
    ("Hello".encode(), "你好".encode()),
    (b"menu\x04File", "文件".encode()),
    ("one apple\x00many apples".encode(), "一个苹果\x00许多苹果".encode()),
    ("Untranslated".encode(), b""),
]


def test_resx_values_only(tmp_path):
    doc = _write(tmp_path, "Strings.resx", _RESX)
    groups = classify_import_urls([doc.as_uri()])
    # 只取 data value：resheader/注释/二进
    # 制资源/设计器元数据/metadata 不进。
    assert _names(groups) == [("text", ["Strings.txt"])]
    assert _read(groups[0][1][0]) == "你好世界\n欢迎 {0} 来到{1}\n"


def test_strings_pairs_and_ident_keys(tmp_path):
    doc = _write(tmp_path, "Localizable.strings", _STRINGS)
    groups = classify_import_urls([doc.as_uri()])
    # 键是原文句与译文成对进（重复只出
    # 一份），标识符键不进、值照进，转义
    # 还原，裸词值照进。
    assert _read(groups[0][1][0]) == (
        "Hello world\n你好世界\n我的应用\nQuit\n退出 — 确认\nbare_value\n"
    )


def test_strings_plist_forms(tmp_path):
    binary = _write(
        tmp_path,
        "a.strings",
        plistlib.dumps(
            {"Hello world": "你好世界", "app_title": "我的应用", "n": 3},
            fmt=plistlib.FMT_BINARY,
        ),
    )
    xml = _write(
        tmp_path,
        "b.strings",
        plistlib.dumps({"Save": "保存"}, fmt=plistlib.FMT_XML),
    )
    utf16 = _write(tmp_path, "c.strings", '"Open" = "打开";'.encode("utf-16"))
    assert _read(classify_import_urls([binary.as_uri()])[0][1][0]) == (
        "Hello world\n你好世界\n我的应用\n"
    )
    assert _read(classify_import_urls([xml.as_uri()])[0][1][0]) == "Save\n保存\n"
    assert _read(classify_import_urls([utf16.as_uri()])[0][1][0]) == "Open\n打开\n"


def test_arb_values_and_metadata(tmp_path):
    doc = _write(tmp_path, "app_zh.arb", _ARB)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "你好 {name}\n欢迎来到这里\n"


def test_ftl_messages_attributes_and_select(tmp_path):
    doc = _write(tmp_path, "main.ftl", _FTL)
    groups = classify_import_urls([doc.as_uri()])
    # placeable 不进、属性与术语照进、
    # select 逐变体与前后文拼完整句、字
    # 面量 placeable 留字面。
    assert _read(groups[0][1][0]) == (
        "你好\n标题文字\n星野\n关于\n"
        "你有 一个苹果 在篮子里\n你有 个苹果 在篮子里\n字面文字 照留\n"
    )


def test_mo_pairs_context_and_plural(tmp_path):
    doc = _write(tmp_path, "messages.mo", _mo_bytes(_MO_PAIRS))
    groups = classify_import_urls([doc.as_uri()])
    # 文件头条目不进、上下文剥掉、复数逐
    # 形进、未译只进原文。
    assert _read(groups[0][1][0]) == (
        "Hello\n你好\nFile\n文件\none apple\nmany apples\n"
        "一个苹果\n许多苹果\nUntranslated\n"
    )


def test_mo_big_endian_and_charset(tmp_path):
    pairs = [
        (b"", b"Content-Type: text/plain; charset=GBK\n"),
        (b"Hello", "你好".encode("gbk")),
    ]
    doc = _write(tmp_path, "be.mo", _mo_bytes(pairs, endian=">"))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "Hello\n你好\n"


def test_localization_entry_cap(tmp_path):
    body = "".join(f'"key{i}" = "文案{i}";\n' for i in range(100_005))
    doc = _write(tmp_path, "many.strings", body)
    groups = classify_import_urls([doc.as_uri()])
    lines = _read(groups[0][1][0]).splitlines()
    assert lines[0] == "文案0"
    assert lines[-1] == "文案99999"
    assert len(lines) == 100_000


def test_localization_bad_empty_missing_return_empty(tmp_path):
    wrong_root = _write(tmp_path, "a.resx", "<html><body>网页</body></html>")
    entity = _write(
        tmp_path,
        "b.resx",
        '<?xml version="1.0"?><!DOCTYPE root [<!ENTITY x "膨胀">]>'
        '<root><data name="k"><value>&x;</value></data></root>',
    )
    plain_strings = _write(tmp_path, "c.strings", "这不是本地化文件\n只是几行字\n")
    plain_json = _write(tmp_path, "d.arb", '{"hello": "你好"}')
    plain_ftl = _write(tmp_path, "e.ftl", "这不是 Fluent\n只是几行字\n")
    bad_mo = _write(tmp_path, "f.mo", b"not a mo file at all........")
    header_only_mo = _write(tmp_path, "g.mo", _mo_bytes([(b"", b"charset=UTF-8\n")]))
    for doc in (
        wrong_root,
        entity,
        plain_strings,
        plain_json,
        plain_ftl,
        bad_mo,
        header_only_mo,
    ):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.mo").as_uri()]) == []


def test_localization_uppercase_suffix(tmp_path):
    doc = _write(tmp_path, "STRINGS.RESX", _RESX)
    groups = classify_import_urls([doc.as_uri()])
    assert "你好世界" in _read(groups[0][1][0])


def test_localization_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    _write(folder, "02-main.ftl", _FTL)
    (folder / "03-bad.mo").write_bytes(b"not a mo")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["01-序.txt", "02-main.txt", "04-尾.txt"])]


def test_folder_plus_same_localization_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "app.arb", _ARB)
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["app.txt"])]


def test_localization_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path, "inner.resx", _RESX)
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.resx")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_localization_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.ftl", _FTL)
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".resx/.strings/.arb/.ftl/.mo" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.mo", b"not a mo file at all........")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "本地化翻译里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个本地化翻译文件" in decision.stderr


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


def test_text_dialog_localization_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.arb", _ARB)
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for suffix in ("*.resx", "*.strings", "*.arb", "*.ftl", "*.mo"):
        assert suffix in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_localization(tmp_path):
    doc = _write(tmp_path, "a.resx", _RESX)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
