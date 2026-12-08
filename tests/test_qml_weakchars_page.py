"""薄弱字页整页组件化接口测试（Phase 4-part37）。

无需 Qt 的静态接口交叉检查：WeakCharsPage 的排序条 / 权重面板 /
单字卡片三组必须整体位于 weakchars/ 新组件内，页面只持有排序
状态、薄弱字模型与桥接接线。

关键语义（逐字保留原页面实现，仅两处等价改动）：
- 排序条：排序模型（按错误率 / 按错误次数 / 加权评分）与
  sortBy 默认值 error_rate 不变；下拉索引由 sortBy 派生
  （error_count→1、weighted→2，其余→0），切换且与当前值不同时
  只发 sortChanged，页面负责改值与重载；
- 权重面板：三组权重下拉模型 0~1 步进 0.1、初始索引 6/2/2、
  字段赋值（error_rate/total_count/error_count）不变；任一权重
  变化只发 weightChanged，页面负责重载；面板可见性由页面按
  sortBy === "weighted" 绑定，等价于原页面仅在排序切换分支内改
  visible（初始 sortBy 为 error_rate 时均不可见）；
- 单字卡片：原 Repeater 委托 Frame 整体迁入，六个模型角色改为
  同名组件属性由页面委托按 model.<角色> 供给；字色 / 徽章
  severity / 进度条色的错误率阈值（>20 严重、>10 注意）与尺寸
  （高 72、字宽 48）不变；
- 页面保留：sortBy/sortWeights 状态、WeakCharsReloader 实例与四处
  调用点（重载本体取前 10 条、weighted 时传权重对象否则传空对象，
  见 test_qml_pages_named_functions.py）、weakCharsModel、
  weakestCharsLoaded 追加、onTypingEnded 与 onActiveChanged 重载、
  无记录 EmptyState 文案不变。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
WEAK_DIR = REPO_ROOT / "src/qml/weakchars"
PAGE = REPO_ROOT / "src/qml/pages/WeakCharsPage.qml"
SORT_BAR = WEAK_DIR / "WeakCharsSortBar.qml"
WEIGHT_PANEL = WEAK_DIR / "WeakCharsWeightPanel.qml"
CHAR_CARD = WEAK_DIR / "WeakCharsCharCard.qml"
QMLDIR = WEAK_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_components_and_qmldir_registration_exist():
    for component in (SORT_BAR, WEIGHT_PANEL, CHAR_CARD):
        assert component.is_file(), f"missing {component.name}"
    qmldir = _read(QMLDIR)
    assert "module weakchars" in qmldir
    for name in (
        "WeakCharsSortBar",
        "WeakCharsWeightPanel",
        "WeakCharsCharCard",
    ):
        assert re.search(
            rf"^{name} 254\.0 {name}\.qml$",
            qmldir,
            re.MULTILINE,
        ), f"missing qmldir registration for {name}"


def test_sort_bar_holds_sort_model():
    code = _code(_read(SORT_BAR))
    assert "RowLayout {" in code
    assert "property string sortBy" in code
    assert "signal sortChanged(string newSort)" in code
    assert "id: sortModeModel" in code
    assert 'text: "按错误率"; value: "error_rate"' in code
    assert 'text: "按错误次数"; value: "error_count"' in code
    assert 'text: "加权评分"; value: "weighted"' in code
    assert 'text: qsTr("排序方式")' in code
    assert "Layout.preferredWidth: 140" in code
    assert 'sortBy === "error_count" ? 1 : sortBy === "weighted" ? 2 : 0' in code
    assert "if (newSort !== sortBy)" in code
    for forbidden in ("loadWeakChars", "weakCharsModel", "errorRateWeight"):
        assert forbidden not in code, f"sort bar must not reference {forbidden}"


def test_weight_panel_holds_three_weight_combos():
    code = _code(_read(WEIGHT_PANEL))
    assert "RowLayout {" in code
    assert "property var sortWeights" in code
    assert "signal weightChanged()" in code
    assert "id: errorRateWeight" in code
    assert "id: totalCountWeight" in code
    assert "id: errorCountWeight" in code
    assert "sortWeights.error_rate = parseFloat" in code
    assert "sortWeights.total_count = parseFloat" in code
    assert "sortWeights.error_count = parseFloat" in code
    assert code.count("Layout.preferredWidth: 56") == 3
    assert 'text: qsTr("错误率")' in code
    assert 'text: qsTr("出现频率")' in code
    assert 'text: qsTr("错误次数")' in code
    for forbidden in ("loadWeakChars", "weakCharsModel", "sortModeModel"):
        assert forbidden not in code, f"weight panel must not reference {forbidden}"


def test_char_card_holds_delegate_frame():
    code = _code(_read(CHAR_CARD))
    assert "Frame {" in code
    assert "radius: 8" in code
    assert "height: 72" in code
    assert "Layout.preferredWidth: 48" in code
    for prop in (
        "property string ch",
        "property int errorCharCount",
        "property int charCount",
        "property int avgMs",
        "property real errorRate",
        "property string lastSeen",
    ):
        assert prop in code
    assert "errorRate > 20" in code
    assert "errorRate > 10" in code
    assert "Severity.Error" in code
    assert "Severity.Warning" in code
    assert "Severity.Success" in code
    assert 'text: qsTr("已打 %1 次").arg(charCount)' in code
    assert 'text: qsTr("平均 %1 ms").arg(avgMs)' in code
    assert 'text: qsTr("错误率: %1%").arg(errorRate)' in code
    assert "from: 0" in code
    assert "to: 100" in code
    assert "value: errorRate" in code
    assert "visible: lastSeen.length > 0" in code
    for forbidden in ("loadWeakChars", "weakCharsModel", "sortModeModel"):
        assert forbidden not in code, f"char card must not reference {forbidden}"


def test_page_only_orchestrates():
    code = _code(_read(PAGE))
    assert "WeakCharsSortBar {" in code
    assert "WeakCharsWeightPanel {" in code
    assert "WeakCharsCharCard {" in code
    assert "sortBy: weakCharsPage.sortBy" in code
    assert 'visible: weakCharsPage.sortBy === "weighted"' in code
    assert "sortWeights: weakCharsPage.sortWeights" in code
    assert "ch: model.ch" in code
    assert "errorRate: model.errorRate" in code
    assert "lastSeen: model.lastSeen" in code
    for forbidden in (
        "sortModeModel",
        "errorRateWeight",
        "totalCountWeight",
        "errorCountWeight",
        "按错误率",
        "出现频率",
        "已打 %1 次",
        "平均 %1 ms",
        "错误率: %1%",
        "InfoBadge",
        "ProgressBar",
        "Frame {",
    ):
        assert forbidden not in code, f"page must not hold {forbidden}"


def test_page_keeps_state_and_bridge_wiring():
    code = _code(_read(PAGE))
    assert 'property string sortBy: "error_rate"' in code
    assert '"error_rate": 0.6' in code
    assert '"total_count": 0.2' in code
    assert '"error_count": 0.2' in code
    # Phase 4-part46：重载本体已迁入 WeakCharsReloader，页面只留
    # 实例、输入供给与四处调用点。
    assert "WeakCharsReloader {" in code
    assert "id: weakCharsReloader" in code
    assert "bridge: appBridge" in code
    assert "sortBy: weakCharsPage.sortBy" in code
    assert "sortWeights: weakCharsPage.sortWeights" in code
    assert code.count("weakCharsReloader.reload()") == 4
    assert "function reloadWeakChars()" not in code
    assert "loadWeakChars(10" not in code
    assert "id: weakCharsModel" in code
    assert "function onWeakestCharsLoaded(data)" in code
    assert "weakCharsModel.append(data[i])" in code
    assert "function onTypingEnded()" in code
    # W1（ADR-454）：空态后半句指令删，只留前半句状态词。
    assert 'text: qsTr("暂无薄弱字记录")' in code
    # ADR-629：空态只认“成功回包且为空”，旧判据（模型为空即空态）
    # 会让未回包与失败都冒充无记录，已拆三态。
    assert "visible: weakCharsLoadStatus.showEmptyState" in code
    assert "modelCount: weakCharsModel.count" in code
    assert "visible: weakCharsModel.count === 0" not in code
