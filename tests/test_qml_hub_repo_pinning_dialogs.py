"""订阅 tag 钉扎 UI 控件接口测试（D2-part2，D2 收口）。

无需 Qt 的静态接口交叉检查：Bridge 必须把 ``setRepoPinnedRef`` 槽位
暴露给 QML（D2-part1 只落了 RegistryAdapter 槽位，QML 调不到）；
RepoConfigDialog 是钉扎的唯一写入口——展示当前钉扎值、输入新 tag、
“更新到新 tag”/清除钉扎、失败文案、不可钉扎地址只提示不给输入框；
SubscriptionsDialog 每行展示 pinned_ref 徽章（改钉仍走「管理」弹窗）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖，file:// 订阅的不可钉扎提示由场景
app-open-library-subscriptions 在真机上断言。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/registry_adapter.py"
REPO_CONFIG = REPO_ROOT / "src/qml/components/RepoConfigDialog.qml"
SUBSCRIPTIONS = REPO_ROOT / "src/qml/components/SubscriptionsDialog.qml"
SCENARIO = REPO_ROOT / "tools/ui_probe/scenarios/app_open_library_subscriptions.yaml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_bridge_exposes_set_repo_pinned_ref_slot():
    code = _read(BRIDGE)
    assert re.search(
        r"@Slot\(str, str\)\s+def setRepoPinnedRef\(self, url: str, ref: str\)",
        code,
    ), "Bridge 缺少 setRepoPinnedRef(str, str) 槽位"
    assert "self._registry_adapter.setRepoPinnedRef(url, ref)" in code
    # 适配器侧槽位仍在（D2-part1），Bridge 只是薄转发，不另立逻辑。
    assert "def setRepoPinnedRef(self, url: str, ref: str)" in _read(ADAPTER)


def test_repo_config_dialog_has_pinning_controls():
    code = _code(_read(REPO_CONFIG))
    # 当前钉扎值展示 + 可钉扎判定（仅 raw.githubusercontent.com）。
    assert "pinned_ref" in code
    assert "raw.githubusercontent.com" in code
    assert "已钉扎 @" in code and "跟随默认分支" in code
    # 输入框 + 钉扎/更新按钮 + 清除钉扎按钮（objectName 供场景断言）。
    assert 'objectName: "pinRefField"' in code
    assert 'objectName: "pinRefApplyButton"' in code
    assert 'objectName: "pinRefClearButton"' in code
    assert "钉扎到该 tag" in code and "更新到该 tag" in code
    assert "清除钉扎" in code
    # 写入口唯一：经 Bridge.setRepoPinnedRef，空 ref = 清除。
    assert "appBridge.setRepoPinnedRef(root.repoUrl, ref)" in code
    assert 'appBridge.setRepoPinnedRef(root.repoUrl, "")' in code
    # 失败文案：非法 ref / 地址不支持钉扎经 reposLoadFailed 回写展示，
    # 成功刷新摘要后清除；空输入本地拦截，不调后端。
    assert "onReposLoadFailed" in code
    assert "_pinError" in code
    assert "请输入要钉扎的 tag" in code
    # 输入框与摘要回写互不打断：用户正在输入时不覆盖。
    assert "!pinRefInput.activeFocus" in code
    # 不可钉扎地址只提示，不给输入框。
    assert "不支持 tag 钉扎" in code
    assert "visible: root._pinnable" in code
    assert "visible: !root._pinnable" in code


def test_subscriptions_dialog_shows_pinned_ref_badge():
    code = _code(_read(SUBSCRIPTIONS))
    # 行属性透传摘要 pinned_ref（ui-probe 可按行断言）。
    assert 'readonly property string pinnedRef: modelData.pinned_ref || ""' in code
    # 钉扎徽章：有钉扎才显示，文案带 @ref；无钉扎的行不占位。
    assert 'objectName: "subscriptionPinBadge"' in code
    assert "钉扎 @%1" in code
    assert "visible: row.pinnedRef" in code
    # 列表只展示：改钉仍走「管理」弹窗，不在此调写操作。
    assert "setRepoPinnedRef(" not in code
    # 既有状态文案单一事实源不动（场景按 statusText 断言）。
    assert "readonly property string statusText: root.statusText(modelData)" in code


def test_scenario_covers_unpinnable_subscription():
    scenario = _read(SCENARIO)
    # 真机场景：打开 file:// 订阅的管理弹窗，断言不可钉扎提示出现，
    # Escape 关闭后继续跑原有“无新增 QML 噪声”断言。
    assert "subscriptionManageButton" in scenario
    assert "不支持 tag 钉扎" in scenario
    assert "key: Escape" in scenario
