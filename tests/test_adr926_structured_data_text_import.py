"""结构化数据文字导入（ADR-926）。

盘点：通用结构化数据文件本身全路不认——
应用导出/数据集/聊天记录/配置说明里的文
字只能逐字段复制。改：只抽人写的字符串
值（键名/数值/布尔、敏感与元数据键、纯
URL/UUID 不进正文，INI 节名作小节行）为
单个纯文本 .txt 进同一缓存与文本预览队
列，顶层拖放/粘贴/命令行/转发、文本对话
框、文件夹内成员都认；无文字走既有空包
承接面，压缩包内成员不递归。
"""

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
    path.write_text(content, encoding="utf-8")
    return path


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return _read(groups[0][1][0]).splitlines()


def test_xml_text_attrs_and_skips(tmp_path):
    doc = _write(
        tmp_path,
        "a.xml",
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<root><title>标题甲</title>"
        '<item name="条目乙" id="x1" href="https://e.com">'
        "正文一句话<script>脚本文字</script>尾巴文字</item>"
        "<style>.a{color:red}</style>"
        "<password>口令值</password><role>user</role>"
        "<link>https://example.com/a</link>"
        "<uid>123e4567-e89b-12d3-a456-426614174000</uid></root>",
    )
    assert _lines(doc) == ["标题甲", "条目乙", "正文一句话", "尾巴文字"]


def test_xml_entity_declaration_rejected(tmp_path):
    doc = _write(
        tmp_path,
        "bad.xml",
        '<!DOCTYPE r [<!ENTITY x "展开文字">]><r>&x;</r>',
    )
    assert classify_import_urls([doc.as_uri()]) == []


def test_jsonl_nested_bad_line_and_dedupe(tmp_path):
    doc = _write(
        tmp_path,
        "chat.jsonl",
        '{"role":"user","content":"第一句","api_token":"tok",'
        '"author":"佚名","n":3}\n'
        "坏行\n"
        '{"content":["第二句","第一句"],"url":"https://e.com"}\n'
        '"第三句"\n',
    )
    assert _lines(doc) == ["第一句", "佚名", "第二句", "第三句"]


def test_ndjson_uppercase_suffix(tmp_path):
    doc = _write(tmp_path, "A.NDJSON", '{"text":"大写后缀正文"}\n')
    assert _lines(doc) == ["大写后缀正文"]


def test_yaml_scalars_block_list_flow_and_skips(tmp_path):
    doc = _write(
        tmp_path,
        "a.yaml",
        "title: 标题甲\n"
        "body: 正文一句话 # 注释\n"
        "count: 42\n"
        "enabled: true\n"
        "password: 口令值\n"
        "nested:\n"
        "  secret_note: 嵌套秘密\n"
        "  text: 嵌套正文\n"
        "items:\n"
        "  - 列表一\n"
        "  - name: 条目乙\n"
        "    desc: '单引号文字'\n"
        "block: |\n"
        "  块标量一行\n"
        "  块标量二行\n"
        "flow: [流式一, 流式二]\n"
        "link: https://example.com/a\n",
    )
    assert _lines(doc) == [
        "标题甲",
        "正文一句话",
        "嵌套正文",
        "列表一",
        "条目乙",
        "单引号文字",
        "块标量一行",
        "块标量二行",
        "流式一",
        "流式二",
    ]


def test_yaml_sensitive_block_skipped(tmp_path):
    doc = _write(
        tmp_path,
        "a.yml",
        "credentials:\n  user: 秘密用户\n  note: 秘密备注\ntitle: 标题甲\n",
    )
    assert _lines(doc) == ["标题甲"]


def test_toml_tables_and_strings(tmp_path):
    doc = _write(
        tmp_path,
        "a.toml",
        'title = "标题甲"\ncount = 3\n'
        '[owner]\nname = "小明"\napi_key = "key值"\n'
        '[notes]\nbody = "正文一句话"\ntags = ["读书", "打字"]\n',
    )
    assert _lines(doc) == ["标题甲", "小明", "正文一句话", "读书", "打字"]


def test_ini_sections_continuation_and_empty_section(tmp_path):
    doc = _write(
        tmp_path,
        "a.ini",
        "; 注释\n[读书]\ntitle=标题甲\nbody=正文一句话\n"
        "  续行文字\ncount=42\npassword=口令值\n"
        "[空节]\nonly=42\n[链接]\nlink=https://example.com/a\n",
    )
    assert _lines(doc) == ["读书", "标题甲", "正文一句话", "续行文字"]


def test_cfg_suffix(tmp_path):
    doc = _write(tmp_path, "a.cfg", "[节]\ntitle=配置标题\n")
    assert _lines(doc) == ["节", "配置标题"]


def test_keys_only_and_bad_return_empty(tmp_path):
    for name, content in (
        ("a.yaml", "title:\nbody:\n"),
        ("b.toml", "count = 3\n"),
        ("c.ini", "[只有节名]\nonly=42\n"),
        ("d.xml", "<root><id>x1</id></root>"),
        ("e.jsonl", "坏行\n另一坏行\n"),
        ("f.toml", "title = 未闭合\n"),
        ("g.xml", "<root><title>未闭合"),
        ("h.yaml", ""),
    ):
        doc = _write(tmp_path, name, content)
        assert classify_import_urls([doc.as_uri()]) == [], name


def test_structured_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    _write(folder, "2.yaml", "title: 夹内标题\n")
    _write(folder, "3.xml", "<root><id>x</id></root>")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_folder_plus_same_structured_dedupes(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    doc = _write(folder, "a.jsonl", '{"text":"夹内正文"}\n')
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["a.txt"])]


def test_structured_inside_archive_not_recursive(tmp_path):
    doc = _write(tmp_path, "a.yaml", "title: 包内标题\n")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(doc, "a.yaml")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_structured_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.yaml", "title: 标题甲\n")
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert "结构化数据" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.yaml", "title:\n")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "结构化数据里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个结构化数据文件" in decision.stderr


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


def test_text_dialog_structured_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.toml", 'title = "标题甲"\n')
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for suffix in (
        "*.xml",
        "*.jsonl",
        "*.ndjson",
        "*.yaml",
        "*.yml",
        "*.toml",
        "*.ini",
        "*.cfg",
    ):
        assert suffix in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_structured(tmp_path):
    doc = _write(tmp_path, "a.jsonl", '{"text":"正文"}\n')
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
