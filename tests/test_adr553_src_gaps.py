"""ADR-553：两处近失适配器剩余单点盲区目标测试收口。

缺口来源：全量 coverage（ADR-552 轮，hidden_files/coverage_adr552_src.txt）：
- presentation/adapters/upload_text_adapter.py 63%（61 句 / 21 缺失 /
  4 分支 / 1 未走完弧）：upload 的 to_local=False 弧（42->48）、
  upload 的 except（45-47 行）、upload_from_file 整方法（59-65 行）、
  _do_upload_local_from_file 整方法（95-109 行）。
- presentation/adapters/font_adapter.py 40%（44 句 / 25 缺失 / 4 分支）：
  list_fonts（28 行）、_on_fonts_scoped（32-42 行）、loadFonts（46-50 行）、
  addFont（54-59 行）、removeFont（63-74 行）。

生产代码一字未动，QML 一字未动。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication

from src.backend.config.runtime_config import RuntimeConfig
from src.backend.models.dto.font_entry import FontEntry
from src.backend.presentation.adapters.font_adapter import FontAdapter
from src.backend.presentation.adapters.upload_text_adapter import UploadTextAdapter


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    app = QCoreApplication.instance() or QCoreApplication([])
    yield app


# ------------------------------------------------------- UploadTextAdapter


def _make_runtime_config(config_path: Path, **overrides) -> RuntimeConfig:
    """Create a RuntimeConfig backed by a temp config file for testing."""
    data = {"text_sources": {}, **overrides}
    config_path.write_text(json.dumps(data), encoding="utf-8")
    config = RuntimeConfig._from_dict(
        json.loads(config_path.read_text(encoding="utf-8"))
    )
    config._config_path = str(config_path)
    return config


def _make_upload_adapter(tmp_path: Path) -> tuple[UploadTextAdapter, Path, Path]:
    texts_dir = tmp_path / "texts"
    config_path = tmp_path / "config.json"
    config = _make_runtime_config(config_path)
    adapter = UploadTextAdapter(
        runtime_config=config,
        texts_dir=str(texts_dir),
    )
    return adapter, texts_dir, config_path


def _collect_upload_results(adapter: UploadTextAdapter) -> list[tuple]:
    results: list[tuple] = []
    adapter.uploadFinished.connect(
        lambda success, message, text_id: results.append((success, message, text_id))
    )
    return results


def test_upload_to_local_false_emits_success_without_writing(tmp_path: Path):
    """to_local=False 时直接报成功，不写文件、不改配置（42->48 弧）。"""
    adapter, texts_dir, config_path = _make_upload_adapter(tmp_path)
    results = _collect_upload_results(adapter)
    config = RuntimeConfig._from_dict(
        json.loads(config_path.read_text(encoding="utf-8"))
    )

    adapter.upload("标题", "正文", "custom", to_local=False, to_cloud=True)

    assert results == [(True, "上传成功", 0)]
    assert not texts_dir.exists()
    assert config.get_text_source("custom_标题") is None


def test_upload_to_local_true_writes_file_positive_control(tmp_path: Path):
    """to_local=True 阳性对照：写文件、更新配置、报成功（43-44 行）。"""
    adapter, texts_dir, _ = _make_upload_adapter(tmp_path)
    results = _collect_upload_results(adapter)
    updated: list[bool] = []
    adapter.configUpdated.connect(lambda: updated.append(True))

    adapter.upload("标题", "正文", "custom", to_local=True, to_cloud=False)

    assert results == [(True, "上传成功", 0)]
    assert (texts_dir / "custom_标题.txt").read_text(encoding="utf-8") == "正文"
    assert updated == [True]


def test_upload_local_failure_emits_failure_message(tmp_path: Path, monkeypatch):
    """_do_upload_local 抛错时报本地上传失败并带异常原文，不报成功（45-47 行）。"""
    adapter, texts_dir, _ = _make_upload_adapter(tmp_path)
    results = _collect_upload_results(adapter)

    def _boom(title, content, source_key):
        raise RuntimeError("磁盘满了")

    monkeypatch.setattr(adapter, "_do_upload_local", _boom)

    adapter.upload("标题", "正文", "custom", to_local=True, to_cloud=False)

    assert results == [(False, "本地上传失败: 磁盘满了", 0)]
    assert not list(texts_dir.rglob("*.txt"))


def test_upload_from_file_copies_content_and_updates_config(tmp_path: Path):
    """从文件上传：原样复制内容、更新配置、发 configUpdated、报成功（95-109 行）。"""
    adapter, texts_dir, config_path = _make_upload_adapter(tmp_path)
    source = tmp_path / "source.txt"
    source.write_text("源文件正文\n第二行", encoding="utf-8")
    results = _collect_upload_results(adapter)
    updated: list[bool] = []
    adapter.configUpdated.connect(lambda: updated.append(True))

    adapter.upload_from_file("标题", str(source), "custom", True, False)

    dest = texts_dir / "custom_标题.txt"
    assert results == [(True, "上传成功", 0)]
    assert dest.read_text(encoding="utf-8") == "源文件正文\n第二行"
    assert updated == [True]
    config = RuntimeConfig._from_dict(
        json.loads(config_path.read_text(encoding="utf-8"))
    )
    entry = config.get_text_source("custom_标题")
    assert entry is not None
    assert entry.label == "标题"
    assert entry.local_path == str(dest)


def test_upload_from_file_to_local_false_emits_success_without_copying(
    tmp_path: Path,
):
    """upload_from_file 的 to_local=False 时直接报成功，不复制（59->65 弧）。"""
    adapter, texts_dir, _ = _make_upload_adapter(tmp_path)
    source = tmp_path / "source.txt"
    source.write_text("源文件正文", encoding="utf-8")
    results = _collect_upload_results(adapter)

    adapter.upload_from_file("标题", str(source), "custom", False, True)

    assert results == [(True, "上传成功", 0)]
    assert not texts_dir.exists()


def test_upload_from_file_missing_source_emits_failure(tmp_path: Path):
    """源文件不存在时 copy2 抛错，报本地上传失败（ADR-638：不带缺失路径）。"""
    adapter, texts_dir, _ = _make_upload_adapter(tmp_path)
    missing = tmp_path / "no-such-file.txt"
    results = _collect_upload_results(adapter)

    adapter.upload_from_file("标题", str(missing), "custom", True, False)

    assert len(results) == 1
    success, message, text_id = results[0]
    assert success is False
    assert text_id == 0
    assert message.startswith("本地上传失败: ")
    assert str(missing) not in message
    assert "文件不存在" in message
    assert not list(texts_dir.rglob("*.txt"))


def test_upload_from_file_fallback_filename_when_sanitized_empty(tmp_path: Path):
    """标题与 source_key 清洗后为空时回落 untitled/custom（89 行 or fallback）。"""
    adapter, texts_dir, _ = _make_upload_adapter(tmp_path)
    source = tmp_path / "source.txt"
    source.write_text("内容", encoding="utf-8")
    results = _collect_upload_results(adapter)

    adapter.upload_from_file("///", str(source), "...", True, False)

    assert results == [(True, "上传成功", 0)]
    assert (texts_dir / "custom_untitled.txt").read_text(encoding="utf-8") == "内容"


# ------------------------------------------------------------ FontAdapter


class _StubFontGateway:
    """可控的 FontGateway 桩：记录调用，可预设返回值或异常。"""

    def __init__(self, entries=None):
        self.entries = list(entries or [])
        self.list_calls = 0
        self.add_calls: list[str] = []
        self.remove_calls: list[str] = []
        self.remove_result = True
        self.list_error: Exception | None = None
        self.add_error: Exception | None = None
        self.remove_error: Exception | None = None

    def list_fonts(self):
        self.list_calls += 1
        if self.list_error is not None:
            raise self.list_error
        return list(self.entries)

    def add_font(self, file_path: str):
        self.add_calls.append(file_path)
        if self.add_error is not None:
            raise self.add_error
        return FontEntry(
            name=Path(file_path).stem,
            file_path=file_path,
            file_name=Path(file_path).name,
            is_bundled=False,
        )

    def remove_font(self, name: str) -> bool:
        self.remove_calls.append(name)
        if self.remove_error is not None:
            raise self.remove_error
        return self.remove_result


def _make_font_adapter(entries=None) -> tuple[FontAdapter, _StubFontGateway]:
    gateway = _StubFontGateway(entries)
    return FontAdapter(gateway=gateway), gateway


def _collect_font_signals(adapter: FontAdapter) -> dict[str, list]:
    collected: dict[str, list] = {
        "loaded": [],
        "load_failed": [],
        "added": [],
        "removed": [],
    }
    adapter.fontsLoaded.connect(lambda entries: collected["loaded"].append(entries))
    adapter.fontsLoadFailed.connect(
        lambda message: collected["load_failed"].append(message)
    )
    adapter.fontAdded.connect(
        lambda ok, message: collected["added"].append((ok, message))
    )
    adapter.fontRemoved.connect(
        lambda ok, message: collected["removed"].append((ok, message))
    )
    return collected


def test_list_fonts_returns_gateway_entries():
    """list_fonts 直返网关结果（28 行）。"""
    entries = [
        FontEntry("A", "/fonts/a.ttf", "a.ttf", True),
        FontEntry("B", "/fonts/b.ttf", "b.ttf", False),
    ]
    adapter, gateway = _make_font_adapter(entries)

    assert adapter.list_fonts() == entries
    assert gateway.list_calls == 1


def test_on_fonts_scoped_maps_entries_to_qml_dicts():
    """_on_fonts_scoped 把条目映射为 QML 字典并发出（32-42 行）。"""
    adapter, _ = _make_font_adapter()
    collected = _collect_font_signals(adapter)
    entries = [
        FontEntry("文楷", "/fonts/wenkai.ttf", "wenkai.ttf", True),
        FontEntry("自定义", "/fonts/custom.ttf", "custom.ttf", False),
    ]

    adapter._on_fonts_scoped(entries)

    assert collected["loaded"] == [
        [
            {
                "name": "文楷",
                "filePath": "/fonts/wenkai.ttf",
                "fileName": "wenkai.ttf",
                "isBundled": True,
            },
            {
                "name": "自定义",
                "filePath": "/fonts/custom.ttf",
                "fileName": "custom.ttf",
                "isBundled": False,
            },
        ]
    ]


def test_load_fonts_success_emits_mapped_entries():
    """loadFonts 成功：调网关、映射并发 fontsLoaded（46-48 行）。"""
    entries = [FontEntry("A", "/fonts/a.ttf", "a.ttf", True)]
    adapter, gateway = _make_font_adapter(entries)
    collected = _collect_font_signals(adapter)

    adapter.loadFonts()

    assert gateway.list_calls == 1
    assert collected["loaded"] == [
        [
            {
                "name": "A",
                "filePath": "/fonts/a.ttf",
                "fileName": "a.ttf",
                "isBundled": True,
            }
        ]
    ]
    assert collected["load_failed"] == []


def test_load_fonts_empty_list_emits_empty():
    """loadFonts 空列表：发出空列表，不报错（空 comprehension 弧）。"""
    adapter, _ = _make_font_adapter([])
    collected = _collect_font_signals(adapter)

    adapter.loadFonts()

    assert collected["loaded"] == [[]]
    assert collected["load_failed"] == []


def test_load_fonts_failure_emits_message():
    """loadFonts 网关抛错时发 fontsLoadFailed 并带异常原文（49-50 行）。"""
    adapter, gateway = _make_font_adapter()
    gateway.list_error = RuntimeError("扫描失败")
    collected = _collect_font_signals(adapter)

    adapter.loadFonts()

    assert collected["loaded"] == []
    assert collected["load_failed"] == ["扫描失败"]


def test_add_font_success_emits_and_reloads():
    """addFont 成功：调网关、发添加成功、重载列表（54-57 行）。"""
    entries = [FontEntry("A", "/fonts/a.ttf", "a.ttf", False)]
    adapter, gateway = _make_font_adapter(entries)
    collected = _collect_font_signals(adapter)

    adapter.addFont("/fonts/new.ttf")

    assert gateway.add_calls == ["/fonts/new.ttf"]
    assert collected["added"] == [(True, "字体添加成功")]
    assert len(collected["loaded"]) == 1
    assert collected["loaded"][0][0]["name"] == "A"


def test_add_font_failure_emits_message_without_reload():
    """addFont 网关抛错时发添加失败，不重载列表（58-59 行）。"""
    adapter, gateway = _make_font_adapter()
    gateway.add_error = ValueError("不是字体文件")
    collected = _collect_font_signals(adapter)

    adapter.addFont("/fonts/bad.txt")

    assert gateway.add_calls == ["/fonts/bad.txt"]
    assert collected["added"] == [(False, "不是字体文件")]
    assert collected["loaded"] == []


def test_remove_font_empty_name_rejects_without_gateway_call():
    """removeFont 空名直接拒绝，不调网关（63-65 行）。"""
    adapter, gateway = _make_font_adapter()
    collected = _collect_font_signals(adapter)

    adapter.removeFont("")

    assert gateway.remove_calls == []
    assert collected["removed"] == [(False, "字体名称不能为空")]
    assert collected["loaded"] == []


def test_remove_font_success_emits_and_reloads():
    """removeFont 网关回 True：发已删除、重载列表（67-70 行）。"""
    entries = [FontEntry("A", "/fonts/a.ttf", "a.ttf", False)]
    adapter, gateway = _make_font_adapter(entries)
    collected = _collect_font_signals(adapter)

    adapter.removeFont("A")

    assert gateway.remove_calls == ["A"]
    assert collected["removed"] == [(True, "已删除字体: A")]
    assert len(collected["loaded"]) == 1


def test_remove_font_missing_emits_not_found_without_reload():
    """removeFont 网关回 False：发字体不存在，不重载（71-72 行）。"""
    adapter, gateway = _make_font_adapter()
    gateway.remove_result = False
    collected = _collect_font_signals(adapter)

    adapter.removeFont("不存在")

    assert gateway.remove_calls == ["不存在"]
    assert collected["removed"] == [(False, "字体不存在: 不存在")]
    assert collected["loaded"] == []


def test_remove_font_failure_emits_message():
    """removeFont 网关抛错时发删除失败（73-74 行）。"""
    adapter, gateway = _make_font_adapter()
    gateway.remove_error = RuntimeError("删除失败")
    collected = _collect_font_signals(adapter)

    adapter.removeFont("A")

    assert gateway.remove_calls == ["A"]
    assert collected["removed"] == [(False, "删除失败")]
    assert collected["loaded"] == []
