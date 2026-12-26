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

# ADR-746：文件系统编码非 UTF-8（LC_ALL=C + PYTHONUTF8=0 等）时
# 中文名文件全线 UnicodeEncodeError，全量 44 红 3 error，且与真实
# 客户端同款——产品入口靠 ensure_utf8_filesystem 原地重启收口，
# 测试入口同理但不能原地 exec：pytest 已把 fd 1/2 换成捕获文件，
# exec 后新进程的汇总会写进失效的捕获文件（exit code 还在、输出
# 全丢，实测）。改子进程重启：带 PYTHONUTF8=1 跑一份子 pytest，
# 父进程以其 exit code 退出。编码已是 UTF-8 时 no-op。
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
from src.backend.utils.utf8_runtime import (  # noqa: E402
    REEXEC_MARKER,
    filesystem_is_utf8,
)

if not filesystem_is_utf8() and os.environ.get(REEXEC_MARKER) != "1":
    import subprocess

    # 子进程直通原始 fd：走父进程捕获文件的话，父进程收尾时
    # 要把捕获输出写回 ascii 的 sys.stdout，中文一出现即崩、
    # exit code 被污染（实测全量汇总含中文时 exit=1）。
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    _env = dict(os.environ, PYTHONUTF8="1", **{REEXEC_MARKER: "1"})
    raise SystemExit(
        subprocess.run(
            [sys.executable, "-m", "pytest", *sys.argv[1:]],
            env=_env,
            stdout=sys.__stdout__,
            stderr=sys.__stderr__,
        ).returncode
    )

import pytest  # noqa: E402  # 守卫重启须在收集与 pytest 导入之前完成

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


def pytest_make_parametrize_id(config, val, argname):
    """超长参数值短化 id（ADR-892）。

    参数化把整份 QML 源码/十万字毒串当参数时，默认 id 即参数
    原文，nodeid 可达数万字符：pytest 在 setup/teardown 把
    nodeid 写进 PYTEST_CURRENT_TEST 环境变量，Windows 环境
    变量上限 32767 字符，超限即 ValueError 让整例 ERROR
    （2026-12-20 Windows CI 实测 103 例 setup/teardown
    ERROR），失败摘要也因此膨胀到把 job 拖过 90 分钟超时。
    长字符串/bytes 参数改用「参数名-长度-内容指纹」短 id，
    唯一性由指纹保证，短参数保持默认 id 不动。
    """
    if isinstance(val, (str, bytes)) and len(val) > 64:
        import hashlib

        raw = val.encode("utf-8", "surrogatepass") if isinstance(val, str) else val
        return f"{argname}-{len(val)}-{hashlib.sha1(raw).hexdigest()[:8]}"
    return None
