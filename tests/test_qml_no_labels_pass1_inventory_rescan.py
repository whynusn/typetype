"""“布局自己会说话”重扫盘点 + R4 第一遍（ADR-626）与第二遍（ADR-627）。

无需 Qt 的静态契约测试，分三组断言：

1. 状态机不断言文案：重扫三块（hub/ 处理器 toast、打字页遗漏组件、
   趋势图空态）的加载 / 空 / 错 / 焦点条件仍由状态属性驱动——第二遍
   删文字后这些条件原样保留。
2. 盘点消项 pin（ADR-627 已翻面）：盘点表中 verdict 为“删 / 删后半句”
   的 4 条原文（Z1–Z4）已不在代码体；Z1/Z4 只剩前半句在位。
3. 保留 pin：verdict 为“例外保留 / 保留”的 13 条原文此刻在位；
   第二遍不得误删，例外保留只改表达方式。
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
SETTINGS_DIR = REPO_ROOT / "src/qml/settings"

ACTIVATION = HUB_DIR / "HubActivationHandler.qml"
LAUNCH = HUB_DIR / "HubLaunchHandler.qml"
SELECTION = HUB_DIR / "HubSelectionHandler.qml"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
INFO_CARD = TYPING_DIR / "TextInfoCard.qml"
LOWER_PANE = TYPING_DIR / "LowerPane.qml"
PAUSED_BAR = TYPING_DIR / "PausedBar.qml"
UPPER_PANE = TYPING_DIR / "UpperPane.qml"
RANKING_CHART = SETTINGS_DIR / "DailyRankingBarChart.qml"
TREND_CHART = SETTINGS_DIR / "DailyTrendChart.qml"
METRIC_CHART = SETTINGS_DIR / "DailyTrendMetricChart.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


# ---------------------------------------------------------------------------
# 1. 状态机：加载 / 空 / 错 / 焦点由状态属性驱动（断言状态，不断言文案）
# ---------------------------------------------------------------------------


def test_trend_chart_empty_state_driven_by_has_data():
    code = _code(_read(TREND))
    # 无数据占位只在无数据时出现；空态文案经 EmptyState 的 text 传入。
    assert "EmptyState {" in code
    assert "visible: !parent.hasData" in code
    # ADR-627：后半句已删，只剩前半句「暂无趋势数据」。
    assert 'text: qsTr("暂无趋势数据")' in code
    assert "多打几局后自动生成" not in code


def test_text_info_card_expand_affordance_is_layout_not_text():
    code = _code(_read(INFO_CARD))
    # 展开 affordance 三重布局表达：chevron 图标（折叠下箭头 / 展开上箭头）
    # + 整卡 MouseArea（PointingHandCursor）+ 键盘 Enter/Space 翻页。
    assert '"ic_fluent_chevron_down_20_regular"' in code
    assert '"ic_fluent_chevron_up_20_regular"' in code
    assert "cursorShape: Qt.PointingHandCursor" in code
    assert "Keys.onReturnPressed" in code
    assert "Keys.onSpacePressed" in code
    assert "function _toggleExpanded()" in code
    # chevron 只在有内容时出现；ADR-627：折叠提示整项已删（Z2），
    # 展开 affordance 只剩 chevron + 整卡可点 + 键盘翻页。
    assert "visible: root.content.length > 0" in code
    assert "点击展开查看全文" not in code


def test_lower_pane_input_is_the_typing_area():
    code = _code(_read(LOWER_PANE))
    assert 'objectName: "typingInput"' in code
    # ADR-627：占位提示已删（Z3），连同无意义的占位色一并去掉；
    # 输入区只读态绑桥接（有文可打才可编辑）。
    assert "请输入内容..." not in code
    assert "placeholderText" not in code
    assert "readOnly: appBridge ? (appBridge.textReadOnly" in code


def test_activation_trust_toast_has_two_actions():
    code = _code(_read(ACTIVATION))
    # pending 时改发信任引导 toast：Warning 级、4 秒、两动作；
    # 非 pending 回落普通成功通知，不阻塞订阅成功反馈。
    assert (
        "function notifySubscriptionAdded(url, name, plainMessage, plainDuration)"
        in code
    )
    assert "root.notifyWithActions(" in code
    assert "Severity.Warning," in code
    assert "4000," in code
    assert '"confirm-trust"' in code
    assert '"view-subscriptions"' in code
    assert "root.notifySuccess(plainMessage, plainDuration)" in code
    # 两动作各有接线信号：立即确认开配置弹窗、稍后打开「我的订阅」。
    assert "signal confirmTrustRequested(string repoId, string url)" in code
    assert "signal viewSubscriptionsRequested()" in code
    # ADR-627：信任引导 toast 只剩前半句「已订阅%1。」（Z4 后半句已删），
    # 两动作按钮仍在，信任去向与缓办入口由按钮表达。
    assert 'qsTr("已订阅%1。")' in code
    assert "脚本类文本源需你确认信任后才启用。" not in code


def test_launch_errors_go_through_launch_error_signal():
    code = _code(_read(LAUNCH))
    assert "signal launchError(string message)" in code
    # 八处校验失败全走同一信号（ADR-725 新增分段/联邦启动两处形状守卫），不直接写页面属性。
    assert code.count("root.launchError(") == 8


def test_selection_status_and_error_signals():
    code = _code(_read(SELECTION))
    assert (
        "signal selectionApplied(string source, var selected, string statusMessage,"
        in code
    )
    assert "signal continueError(string message)" in code
    assert 'root.continueError(qsTr("请先选择一个项目"))' in code
    # 选择反馈经信号带出，不直接写页面属性。
    assert code.count("root.selectionApplied(") == 1


def test_paused_bar_is_pure_state_display():
    code = _code(_read(PAUSED_BAR))
    # 纯展示：无属性、无信号；可见性与外层布局由调用方控制。
    assert "property " not in code
    assert "signal " not in code
    assert 'text: qsTr("已暂停")' in code


# ---------------------------------------------------------------------------
# 2. 盘点消项 pin（ADR-627 已翻面）：Z1–Z4 的原文已不在代码体；
#    Z1/Z4 只剩前半句（见上面状态机测试），Z2/Z3 整句已删。
# ---------------------------------------------------------------------------

# (盘点编号, 文件, 已删原文针)——针取自 ADR-626 盘点表原文。
REMOVED_PINS = [
    ("Z1", TREND, "暂无趋势数据，多打几局后自动生成"),
    ("Z2", INFO_CARD, "点击展开查看全文"),
    ("Z3", LOWER_PANE, "请输入内容..."),
    ("Z4", ACTIVATION, "脚本类文本源需你确认信任后才启用。"),
]


@pytest.mark.parametrize("item_id,path,needle", REMOVED_PINS)
def test_inventory_pin_removed(item_id, path, needle):
    """ADR-627 盘点消项 pin：原文已不在代码体（第二遍删完翻面）。"""
    assert needle not in _code(_read(path)), (
        f"pin {item_id} 仍在 {path.name}（第二遍漏删？）"
    )


def test_inventory_removed_pin_count_matches_adr626():
    assert len(REMOVED_PINS) == 4


# ---------------------------------------------------------------------------
# 3. 保留 pin：Z5–Z13 此刻在位；第二遍不得误删，例外保留只改表达方式。
# ---------------------------------------------------------------------------

# (盘点编号, 文件, 原文针)——针取自 ADR-626 盘点表原文。
RETAINED_PINS = [
    ("Z5", LAUNCH, "请输入文本"),
    ("Z6", LAUNCH, "请选择一个项目"),
    ("Z7a", LAUNCH, "文章缺少 ID"),
    ("Z7b", LAUNCH, "词库缺少 ID"),
    ("Z7c", LAUNCH, "条目缺少 authority 或 entry_id"),
    ("Z7d", LAUNCH, "不支持的载文方式"),
    ("Z8", SELECTION, "请先选择一个项目"),
    ("Z9", SELECTION, "已选择：%1"),
    ("Z10", PAUSED_BAR, "已暂停"),
    ("Z11", UPPER_PANE, "你好，世界。"),
    ("Z12", RANKING_CHART, "暂无达标字"),
    ("Z13a", TREND_CHART, "该区间内暂无日记录"),
    ("Z13b", METRIC_CHART, "该区间内暂无日记录"),
]


@pytest.mark.parametrize("item_id,path,needle", RETAINED_PINS)
def test_inventory_pin_retained(item_id, path, needle):
    """ADR-626 保留 pin：例外保留 / 保留的原文在位，不得误删。"""
    assert needle in _code(_read(path)), (
        f"pin {item_id} 不在 {path.name}（误删？例外保留只改表达方式）"
    )


def test_inventory_retained_pin_count_matches_adr626():
    assert len(RETAINED_PINS) == 13
