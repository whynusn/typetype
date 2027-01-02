"""ADR-712：遗留本地状态形状收口。

探针：font_config.json 顶层非 dict 让 v1 迁移 .get 裸崩、
reader_font_path 十万字原样驻留；QSettings 手动设备路径
非 str 让 _resolve_stable_path 裸崩（in/unhashable/bytes）、
海量条目逐个打开；regex_worker 顶层非 dict payload .get
裸崩 rc=1 无 JSON 输出。
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.backend.config.runtime_config import RuntimeConfig, clean_local_path
from src.backend.integration import global_key_listener as gkl
from src.backend.integration.global_key_listener import (
    GlobalKeyListener,
    clean_device_paths,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKER = REPO_ROOT / "src/backend/integration/regex_worker.py"
HUGE = "x" * 200_000


# --- clean_local_path 单点 --------------------------------------------


@pytest.mark.parametrize(
    "bad", [123, 1.5, True, None, ["/f.ttf"], {"p": 1}, b"/f.ttf", "", HUGE]
)
def test_clean_local_path_rejects_poison(bad):
    assert clean_local_path(bad) == ""


def test_clean_local_path_keeps_valid_verbatim():
    assert clean_local_path("/fonts/旧.ttf") == "/fonts/旧.ttf"
    assert clean_local_path("x" * 4096) == "x" * 4096
    assert clean_local_path("x" * 4097) == ""  # 超界拒绝，不截断


# --- font_config.json 折叠 --------------------------------------------


def _merge(monkeypatch, tmp_path: Path, payload: str, data: dict) -> dict:
    (tmp_path / "font_config.json").write_text(payload, encoding="utf-8")
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_dir", lambda: tmp_path
    )
    RuntimeConfig._merge_font_config(data)
    return data


@pytest.mark.parametrize("payload", ["[1,2]", '"hello"', "123", "true", "null"])
def test_font_config_non_dict_is_noop(monkeypatch, tmp_path, payload):
    assert _merge(monkeypatch, tmp_path, payload, {}) == {}


@pytest.mark.parametrize("value", [123, ["/f.ttf"], {"p": 1}, "", HUGE])
def test_font_config_poison_path_is_noop(monkeypatch, tmp_path, value):
    payload = json.dumps({"reader_font_path": value})
    assert _merge(monkeypatch, tmp_path, payload, {}) == {}


def test_font_config_valid_path_merges(monkeypatch, tmp_path):
    payload = json.dumps({"reader_font_path": "/fonts/old.ttf"})
    data = _merge(monkeypatch, tmp_path, payload, {})
    assert data["ui"]["reader_font_path"] == "/fonts/old.ttf"


def test_font_config_does_not_override_valid_existing(monkeypatch, tmp_path):
    payload = json.dumps({"reader_font_path": "/fonts/old.ttf"})
    data = {"ui": {"reader_font_path": "/fonts/new.ttf"}}
    _merge(monkeypatch, tmp_path, payload, data)
    assert data["ui"]["reader_font_path"] == "/fonts/new.ttf"


def test_font_config_heals_poison_existing(monkeypatch, tmp_path):
    payload = json.dumps({"reader_font_path": "/fonts/old.ttf"})
    data = {"ui": {"reader_font_path": ["/fonts/evil.ttf"]}}
    _merge(monkeypatch, tmp_path, payload, data)
    assert data["ui"]["reader_font_path"] == "/fonts/old.ttf"


# --- config ui.reader_font_path 读回/写入 -------------------------------


def test_from_dict_drops_poison_reader_font_path_keeps_other_ui():
    cfg = RuntimeConfig._from_dict(
        {"ui": {"reader_font_path": ["/f.ttf"], "custom": "keep"}}
    )
    assert "reader_font_path" not in cfg.ui
    assert cfg.ui["custom"] == "keep"


def test_from_dict_keeps_valid_reader_font_path():
    cfg = RuntimeConfig._from_dict({"ui": {"reader_font_path": "/f.ttf"}})
    assert cfg.ui["reader_font_path"] == "/f.ttf"


def test_update_ui_config_cleans_poison_reader_font_path(tmp_path):
    cfg = RuntimeConfig._fresh_with_builtin()
    cfg._config_path = str(tmp_path / "config.json")
    cfg.update_ui_config(reader_font_path=HUGE)
    assert cfg.ui["reader_font_path"] == ""
    cfg.update_ui_config(reader_font_path="/fonts/a.ttf")
    assert cfg.ui["reader_font_path"] == "/fonts/a.ttf"


# --- 设备路径清洗单点 ---------------------------------------------------


def test_clean_device_paths_filters_dedupes_caps():
    raw = [
        "/dev/input/by-id/a",
        123,
        None,
        ["/dev/input/event0"],
        b"/dev/input/event0",
        "",
        HUGE,
        "/dev/input/by-id/a",  # 重复
        "/dev/input/by-id/b",
    ]
    assert clean_device_paths(raw) == ["/dev/input/by-id/a", "/dev/input/by-id/b"]
    many = [f"/dev/input/by-id/k{i}" for i in range(500)]
    assert len(clean_device_paths(many)) == gkl.MAX_SELECTED_DEVICES
    assert clean_device_paths("not-a-list") == []
    assert clean_device_paths(None) == []


@pytest.mark.parametrize(
    "bad", [123, 1.5, True, None, ["/x"], {"a": 1}, b"/x", "", HUGE]
)
def test_resolve_stable_path_poison_returns_empty(bad):
    assert GlobalKeyListener._resolve_stable_path(bad) == ""


def test_resolve_cache_is_capped(monkeypatch):
    monkeypatch.setattr(gkl.os.path, "isdir", lambda p: False)
    GlobalKeyListener._resolve_cache.clear()
    for i in range(gkl._MAX_RESOLVE_CACHE + 50):
        GlobalKeyListener._resolve_stable_path(f"/dev/input/by-id/k{i}")
    assert len(GlobalKeyListener._resolve_cache) <= gkl._MAX_RESOLVE_CACHE
    GlobalKeyListener._resolve_cache.clear()


class _FakeSettings:
    store: dict[str, list] = {}

    def __init__(self):
        self._key = ""
        self._index = 0

    def beginReadArray(self, key):
        self._key = key
        return len(self.store.get(key, []))

    def setArrayIndex(self, i):
        self._index = i

    def value(self, name, default=""):
        vals = self.store.get(self._key, [])
        return vals[self._index] if self._index < len(vals) else default

    def beginWriteArray(self, key):
        self._key = key
        self.store[key] = []

    def setValue(self, name, value):
        vals = self.store[self._key]
        while len(vals) <= self._index:
            vals.append("")
        vals[self._index] = value

    def endArray(self):
        return None

    def sync(self):
        return None

    def remove(self, name):
        self.store.pop(self._key, None)


@pytest.fixture
def listener(monkeypatch):
    _FakeSettings.store = {}
    monkeypatch.setattr(gkl, "QSettings", _FakeSettings)
    obj = GlobalKeyListener.__new__(GlobalKeyListener)
    obj.devices = []
    return obj


def test_get_selected_skips_poison_and_self_heals(listener):
    _FakeSettings.store[GlobalKeyListener.SETTINGS_KEY] = [
        123,
        "/dev/input/by-id/a",
        ["/dev/input/event0"],
        HUGE,
        "/dev/input/by-id/a",
    ]
    assert listener.get_selected_device_paths() == ["/dev/input/by-id/a"]
    # 毒化/重复条目已写回清洗，不再驻留
    assert _FakeSettings.store[GlobalKeyListener.SETTINGS_KEY] == ["/dev/input/by-id/a"]


def test_set_selected_writes_only_clean(listener):
    listener.set_selected_device_paths(
        ["/dev/input/by-id/a", 123, HUGE, "/dev/input/by-id/a"]  # type: ignore[list-item]
    )
    assert _FakeSettings.store[GlobalKeyListener.SETTINGS_KEY] == ["/dev/input/by-id/a"]


def test_open_selected_skips_poison(listener):
    opened = []
    listener.InputDevice = lambda p: (
        opened.append(p) or SimpleNamespace(name="kb", path=p)
    )
    devices = listener._open_selected_devices(
        [123, "/dev/input/by-id/a", HUGE]  # type: ignore[list-item]
    )
    assert opened == ["/dev/input/by-id/a"]
    assert len(devices) == 1


def test_get_active_filters_poison_device_path(listener):
    listener.devices = [
        SimpleNamespace(path="/dev/input/by-id/a"),
        SimpleNamespace(path=123),
        SimpleNamespace(path=HUGE),
        SimpleNamespace(),
    ]
    assert listener.get_active_device_paths() == ["/dev/input/by-id/a"]


# --- regex_worker 载荷 --------------------------------------------------


@pytest.mark.parametrize("payload", ["[1,2]", '"hi"', "123", "null", "true"])
def test_regex_worker_non_dict_payload_is_bad_input(payload):
    result = subprocess.run(
        [sys.executable, str(WORKER)],
        input=payload,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
    )
    assert result.returncode == 0
    assert json.loads(result.stdout) == {"ok": False, "error": "bad_input"}


def test_regex_worker_valid_payload_unchanged():
    result = subprocess.run(
        [sys.executable, str(WORKER)],
        input=json.dumps({"pattern": "(a+)", "text": "baa"}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
    )
    assert result.returncode == 0
    assert json.loads(result.stdout) == {"ok": True, "content": "aa"}
