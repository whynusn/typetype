"""ADR-808：内联状态/错误文案出现时读屏播报（WCAG 4.1.3）。

盘点实证：ADR-796 收了全局通知、ADR-798 让静态文字进无障碍树，
但操作后新出现的内联错误行/状态行（38 处单例状态区）焦点不
转移、读屏无从得知——只能浏览到，不能被告知。

决策：RinUI Text 加 opt-in announceOnChange（默认关，普通动态
文字不播防刷屏）+ announcePriority（错误 Assertive、状态/成功
Polite）；500ms 防抖合并连续变化；初始文案不播；清空后重置、
同文再现仍播；只认文案变化不认 visible 变化（visible 是有效
可见性，祖先显隐同样触发，切页/开弹窗旧状态会抢话，探针实证）；
到期查有效可见性，隐藏期间的文案不播也不补播。
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_text_announce_mechanism():
    text = _read("RinUI/components/Text/Text.qml")
    # opt-in 默认关、默认 Polite
    assert "property bool announceOnChange: false" in text
    assert "property int announcePriority: Accessible.Polite" in text
    # 只认文案变化（visible 变化不调度，防祖先显隐抢话）
    assert "onTextChanged: label._scheduleAnnounce()" in text
    assert "onVisibleChanged" not in text
    # 防抖 + 到期查有效可见性 + 已播去重 + 清空重置
    assert "interval: 500" in text
    assert "label._effectivelyVisible()" in text
    assert "label.text === label._announcedText" in text
    assert 'label._announcedText = ""' in text
    assert "label.Accessible.announce(label.text, label.announcePriority)" in text
    # 初始已可见文案记为已播，不在创建时播报
    assert "label._announceReady = true" in text


# 单例状态区清单：文件 -> (announceOnChange 处数, Assertive 处数)
EXPECTED = {
    "src/qml/components/InstantSourcePanel.qml": (1, 1),
    "src/qml/components/RepoConfigDialog.qml": (3, 3),
    "src/qml/components/RepoEntriesPanel.qml": (1, 1),
    "src/qml/components/SourceInfoDialog.qml": (1, 1),
    "src/qml/components/SubscriptionsDialog.qml": (1, 1),
    "src/qml/hub/HubActionBar.qml": (1, 0),  # 优先级动态绑 errorMessage
    "src/qml/hub/HubAddRepoDialog.qml": (1, 1),
    "src/qml/hub/HubRegistryDiscoveryDialog.qml": (1, 1),
    "src/qml/settings/AiSection.qml": (2, 1),
    "src/qml/settings/AppearanceSection.qml": (1, 1),
    "src/qml/settings/CharStatsSyncSection.qml": (15, 0),  # ADR-861 快照三卡各一
    "src/qml/settings/FontManagerDialog.qml": (1, 1),
    "src/qml/settings/KeyboardDevicesSection.qml": (1, 1),
    "src/qml/settings/UpdateSection.qml": (3, 1),
    "src/qml/settings/WenlaiSection.qml": (3, 3),  # ADR-812 补登录错误行
    "src/qml/settings/ZitiSection.qml": (1, 1),
    "src/qml/typing/TextSourceListPanel.qml": (1, 1),
    "src/qml/typing/TypingLoadErrorBar.qml": (1, 1),
    "src/qml/weakchars/WeakCharsLoadStatus.qml": (1, 1),
    "src/qml/weakchars/WeakPracticeGenerator.qml": (1, 1),
}


def test_status_sites_marked():
    total = 0
    for rel, (announce_count, assertive_count) in EXPECTED.items():
        code = _read(rel)
        assert code.count("announceOnChange: true") == announce_count, rel
        assert (
            code.count("announcePriority: Accessible.Assertive") == assertive_count
        ), rel
        total += announce_count
    assert total == 41  # ADR-812：38 + 晴发文登录错误行；ADR-861：+2（快照一拆三）


def test_no_unmarked_status_sites():
    """盘点锁死：src 里 announceOnChange 只许出现在清单文件内。

    新增单例状态/错误文案须评估播报并登记清单；行内/委托状态
    （订阅行、发现页行、目录子错误）不标记——模型刷新会批量
    触发刷屏，行名已承载状态（ADR-797）。
    """
    marked = set()
    for path in sorted((ROOT / "src/qml").rglob("*.qml")):
        if "announceOnChange: true" in path.read_text(encoding="utf-8"):
            marked.add(path.relative_to(ROOT).as_posix())
    assert marked == set(EXPECTED)


def test_hub_action_bar_dynamic_priority():
    code = _read("src/qml/hub/HubActionBar.qml")
    # 错误 Assertive、校验/状态 Polite，与 ADR-796 通知同口径
    assert "announcePriority: root.errorMessage.length > 0" in code
    assert "? Accessible.Assertive : Accessible.Polite" in code


def test_constant_text_success_uses_conditional_text():
    # 「已是最新版本」文案恒定、只靠 visible 出现——文案绑条件式
    # 走文案变化通道（visible 变化不调度，见机制测试）
    code = _read("src/qml/settings/UpdateSection.qml")
    assert 'text: visible ? qsTr("已是最新版本") : ""' in code


def test_delegate_status_not_marked():
    # 行内状态不标记：订阅行 statusText、发现页行状态、子错误
    for rel, anchor in [
        ("src/qml/components/SubscriptionsDialog.qml", "text: row.statusText"),
        (
            "src/qml/hub/HubRegistryDiscoveryDialog.qml",
            "text: root._subError(modelData.manifest_url)",
        ),
        ("src/qml/hub/HubAddRepoDialog.qml", "text: root._dirSubError(modelData.url)"),
    ]:
        code = _read(rel)
        idx = code.index(anchor)
        window = code[max(0, idx - 300) : idx]
        assert "announceOnChange" not in window, rel
    # SliceCriteriaPanel 校验文案与 HubActionBar loadHint 同文，
    # 只在操作区播一次，不双播
    assert "announceOnChange" not in _read("src/qml/typing/SliceCriteriaPanel.qml")
    # 下载进度百分比逐值变化不播（ProgressBar value 已承载）
    assert not re.search(
        r"announceOnChange: true\s*\n\s*text: updateProgress",
        _read("src/qml/settings/UpdateSection.qml"),
    )
