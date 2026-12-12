"""「我的订阅」已下架源展示接口测试（D6 后续，ADR-424）。

无需 Qt 的静态接口交叉检查：订阅摘要的 taken_down_sources
（repo_summary 透传，见 tests/test_ott_sdk_federation_repo_summary.py）
在 SubscriptionsDialog 里落成两处可见提示——行内「已下架」红徽章
（多个时带个数）与状态行文案（部分 / 全部下架）；只读展示，
不改订阅/载入流程，不引入写操作。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DIALOG = REPO_ROOT / "src/qml/components/SubscriptionsDialog.qml"
BADGES = REPO_ROOT / "src/qml/helpers/SourceBadges.js"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_taken_down_badge_uses_shared_rights_label_and_color():
    code = _code(_read(DIALOG))
    assert 'objectName: "subscriptionTakenDownBadge"' in code
    assert "row.takenDownCount > 0" in code
    assert 'Badges.rightsStatusLabel("taken-down")' in code
    assert 'Badges.rightsStatusColor("taken-down"' in code
    # 1 个只显示「已下架」，多个显示个数。
    assert 'qsTr("已下架 ×%1").arg(row.takenDownCount)' in code
    # 行内计数只读属性：摘要缺 taken_down_sources 时按 0 计（旧缓存兼容）。
    assert "readonly property int takenDownCount:" in code
    # ADR-725：计数只认真数组（_listCount），缺失/异形按 0 计。
    assert "root._listCount(modelData.taken_down_sources)" in code


def test_status_text_reports_taken_down_counts():
    code = _code(_read(DIALOG))
    # ADR-725：同上，状态文案计数走 _listCount。
    assert "var td = root._listCount(repo.taken_down_sources)" in code
    assert "var n = root._listCount(repo.authorities)" in code
    assert 'qsTr("全部 %1 个源已下架").arg(n)' in code
    assert 'qsTr("%1 个源 · %2 个已下架").arg(n).arg(td)' in code


def test_status_level_escalates_taken_down():
    code = _code(_read(DIALOG))
    # 全部下架 → critical；部分下架 → caution；无下架 → ok 不变。
    # ADR-725：分母改用 _listCount 清洗后的 n，全部/部分判定不变。
    assert 'return td >= n ? "critical" : "caution"' in code


def test_badges_taken_down_label_is_shared_source():
    code = _code(_read(BADGES))
    assert 'if (status === "taken-down") return qsTr("已下架")' in code
