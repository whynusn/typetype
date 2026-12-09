"""Pytest 全局隔离：避免测试写操作污染真实用户配置。

`RuntimeConfig` 未绑定 `_config_path` 时，`_save_to_file()` / `load_from_file()` /
`ensure_user_config_exists()` 回退到 `user_config_path()`（真实
`~/.config/typetype/config.json`）。测试若直接构造 `RuntimeConfig()` 并调用
`add_source_repo` / `update_*` 等写方法，会把测试数据写入真实配置（2026-08-13
实测污染：运行测试后真实 config 被写入 example.org 订阅）。

本 autouse fixture 将 `runtime_config` 模块命名空间内的
`user_config_path` / `user_config_dir` 重定向到每个测试独立的临时目录，
从根上隔离。显式断言这两个函数本身的测试（tests/test_app_paths.py）直接调用
`app_paths.user_config_path()`，不受本 fixture 影响。
"""

import importlib.util
import os
import sys
from pathlib import Path

# 无显示器的 Linux（CI / 容器）上 QGuiApplication 无 offscreen 平台会
# 直接 abort（ADR-648：CI Linux exit 134）。conftest 在收集前最先导入，
# 在此 setdefault 保证任何入口跑全量都不崩；有桌面环境时不干预，
# 显式预置 QT_QPA_PLATFORM 时尊重调用方。
if (
    sys.platform.startswith("linux")
    and not os.environ.get("DISPLAY")
    and not os.environ.get("WAYLAND_DISPLAY")
):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

# 运行时分层门禁（ADR-493）：在收集前装一次，之后整个全量都在门禁下跑。
# 守卫 finder 只判定、不接管加载（恒返回 None）；判定函数与静态门禁
# 共用 scripts/check_layering.py 的 _edge_violation_names。
# 按文件位置加载（与 tests/test_adr491 加载 check_layering.py 同款），
# 并以 "layering_runtime_guard" 之名注册进 sys.modules，供
# tests/test_adr493_layering_runtime_guard.py 直接 import 同一对象。
_GUARD_PATH = (
    Path(__file__).resolve().parents[1] / "scripts" / "layering_runtime_guard.py"
)
_GUARD_SPEC = importlib.util.spec_from_file_location(
    "layering_runtime_guard", _GUARD_PATH
)
assert _GUARD_SPEC is not None and _GUARD_SPEC.loader is not None
_guard = importlib.util.module_from_spec(_GUARD_SPEC)
sys.modules["layering_runtime_guard"] = _guard
_GUARD_SPEC.loader.exec_module(_guard)
_guard.install()  # root 默认为 "src.backend"


@pytest.fixture(autouse=True)
def _isolate_user_config(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """将所有测试中的用户配置读写重定向到临时目录。"""
    config_dir = tmp_path / "typetype-config"
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_path",
        lambda: config_dir / "config.json",
    )
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_dir",
        lambda: config_dir,
    )
