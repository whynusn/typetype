"""ADR-805：纯展示控件无障碍收口（不许诺假动作、裸数字补语义）。

探针实证（离屏 + QAccessible 真实无障碍树）：ScoreArea 6 个成绩
pill 是纯展示，却报 Button 角色 + checked（高亮借 checked 表达），
读屏许诺一个可勾选按钮、点了却什么都不发生；WeakCharsCharCard 的
InfoBadge 错次只报裸数字「5」，是什么无从得知，图标形态徽章更
全静默；SubscriptionsDialog 已下架徽章点按是鼠标专属入口，键盘
Enter 进管理后还要自己找已下架一节。

决策：pill 高亮改 highlighted 直给、StaticText + 名取可见文字、
NoFocus；InfoBadge 本体 StaticText（计数/ severity 词，dot 不进
树，内层计数 ignored 防重复），薄弱字卡覆盖语义名「X 错 N 次」；
订阅行 Enter 在有已下架源且非 pending 时直达已下架一节（与
pending 直达信任同口径，行点按仍是普通管理）。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_score_pills_are_static_text_not_checked_buttons():
    src = _read("src/qml/typing/ScoreArea.qml")
    assert src.count("PillButton {") == 6
    # 高亮直给，不再借 checked（checked 会进无障碍状态位）
    assert src.count("highlighted: true") == 6
    assert "checked: true" not in src
    assert src.count("Accessible.role: Accessible.StaticText") == 6
    assert src.count("Accessible.name: text") == 6
    # 纯展示不抢焦点：Tab 链外 + 鼠标点也不获焦
    assert src.count("activeFocusOnTab: false") == 6
    assert src.count("focusPolicy: Qt.NoFocus") == 6
    assert src.count("checkable: false") == 6


def test_info_badge_single_static_node():
    src = _read("RinUI/components/StatusAndInfo/InfoBadge.qml")
    assert "Accessible.role: Accessible.StaticText" in src
    # 有计数报计数，无计数报 severity 词（图标形态不再静默）
    assert 'root.text !== "" ? root.text' in src
    for word in ('qsTr("成功")', 'qsTr("警告")', 'qsTr("错误")', 'qsTr("提示")'):
        assert word in src
    # dot 纯装饰不进无障碍树
    assert "Accessible.ignored: root.dot" in src
    # 内层计数 ignored，本体名是唯一播报（防裸数字重复）
    assert src.count("Accessible.ignored: true") == 1


def test_weak_char_badge_name_carries_semantics():
    src = _read("src/qml/weakchars/WeakCharsCharCard.qml")
    assert 'Accessible.name: qsTr("%1 错 %2 次").arg(ch).arg(errorCharCount)' in src


def test_subscription_enter_reaches_taken_down_section():
    src = _read("src/qml/components/SubscriptionsDialog.qml")
    # Enter：pending 直达信任优先，其次有已下架源直达已下架一节
    assert 'var pending = (row.trust_state || "") === "pending"' in src
    assert "!pending && root._listCount(row.taken_down_sources) > 0" in src
    # 徽章鼠标入口保留（focusTakenDown=true 不丢）
    assert "root.manageRequested(typeof row.modelData.repo_id" in src
    assert "false, true)" in src
