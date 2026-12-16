"""ADR-738：远端 head 合并整合守卫。

PR #55 远端 head ``8d1a345``（用户 2026-12-12 推送的 4 个 CI
修复提交）与本地 dev/overhaul 自 ``75e2d28`` 分叉：本地 99 个
提交待推、远端 4 个提交不在本地，推送非快进。本轮把远端 head
合并进本地使后续推送可快进。远端三处修复的意图本地均已以更优
口径覆盖，合并取本地语义：

- 三平台 offscreen：本地 workflow 已有（ADR-648）且 annotate
  插件已钉版，远端未钉版写法不回退。
- conftest 整文件平台跳过 + Windows 注入假 fcntl 模块：不保留。
  假 fcntl 会让 ``file_lock`` 的 ``fcntl is not None`` 为真、
  ``flock`` 属性缺失被降级吞掉，msvcrt 路径永不达——Windows
  文件锁静默失效。本地口径是测试去顶层 fcntl 导入、沙箱测试
  钉平台/可用性（ADR-648/650），整文件跳过反而丢覆盖。
- ui_probe 场景等 delegate 渲染再点选：本地已有同一步骤，
  与远端逐字一致，合并无差异。

本文件锁死上述等价性，防止日后合并/回退把假 fcntl 或未钉版
写法带回来。
"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows" / "multi-platform-tests.yml"
CONFTEST = ROOT / "tests" / "conftest.py"
FILE_LOCK = ROOT / "src" / "backend" / "utils" / "file_lock.py"
SCENARIO = ROOT / "tools" / "ui_probe" / "scenarios" / "app_load_text_chain.yaml"


def test_three_platform_jobs_offscreen_and_annotate_pinned() -> None:
    text = WF.read_text(encoding="utf-8")
    assert text.count("QT_QPA_PLATFORM: 'offscreen'") == 3
    assert text.count("pytest-github-actions-annotate-failures==0.4.3") == 3
    # 未钉版写法不得回潮（远端合并前的旧形态）
    assert "pytest-github-actions-annotate-failures pytest" not in text


def test_conftest_no_fake_fcntl_no_whole_file_platform_skip() -> None:
    text = CONFTEST.read_text(encoding="utf-8")
    assert 'sys.modules.setdefault("fcntl"' not in text
    assert "_WIN32_FCNTL_TESTS" not in text
    assert "_LINUX_ONLY_SANDBOX_TESTS" not in text
    assert "pytest_collection_modifyitems" not in text


def test_conftest_offscreen_fallback_kept() -> None:
    text = CONFTEST.read_text(encoding="utf-8")
    assert 'os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")' in text


def test_file_lock_dual_path_order_intact() -> None:
    """fcntl 缺失（None）时必须能落到 msvcrt，假模块会截断此路。"""
    text = FILE_LOCK.read_text(encoding="utf-8")
    assert "fcntl = None" in text
    assert text.index("if fcntl is not None:") < text.index("elif msvcrt is not None:")


def test_scenario_waits_for_delegate_before_click() -> None:
    doc = yaml.safe_load(SCENARIO.read_text(encoding="utf-8"))
    steps = doc["steps"]
    names = [step["name"] for step in steps]
    wait_at = names.index("等待本地文库篇目完成渲染")
    click_at = names.index("选中一篇文章（本地文库默认篇目）")
    assert wait_at < click_at
    wait = steps[wait_at]
    assert wait["action"] == "wait"
    assert wait["until"]["find"] == {"text": "打词必备单字", "index": 0}
    assert wait["until"]["expect"] == {"visible": True}
