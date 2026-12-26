"""「我的订阅」信任确认引导接口测试（HCI H2，ADR-426，S-02）。

无需 Qt 的静态接口交叉检查：pending 订阅此前只有一行术语状态
「待确认信任（脚本源暂不启用）」，用户不知道去哪确认、确认后
有什么变化。H2 三处可见变化：
  1. 状态文案改大白话（S-02 文案拆开讲）；
  2. pending 行在状态行下方加引导小字，告诉用户去「管理」→「信任」；
  3. 「管理」旁加「去确认」快捷按钮，直达该订阅的信任行。

ADR-438（R4 第二遍，B2/B3）：状态长句缩短为短句「还没确认信任」，
引导小字删了——“去哪确认”由行内「去确认」按钮表达；行高随之
统一回 56（pending 行不再加高）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖，pending 行渲染由场景
component-subscriptions-trust-guide 断言。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DIALOG = REPO_ROOT / "src/qml/components/SubscriptionsDialog.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_pending_status_text_is_plain_language():
    code = _code(_read(DIALOG))
    # 状态短句（ADR-438 B2）：只讲状态本身，不讲“打不开、确认后能用”——
    # 去向由行内「去确认」按钮表达。
    assert 'qsTr("还没确认信任")' in code
    assert "还没确认信任：这个订阅里的脚本类文本暂时打不开，确认后就能用" not in code
    assert "待确认信任（脚本源暂不启用）" not in code


def test_pending_row_has_no_guide_line_and_uniform_height():
    code = _code(_read(DIALOG))
    assert (
        'readonly property bool isPending: (modelData.trust_state || "") === "pending"'
        in code
    )
    # ADR-438（R4 第二遍，B2/B3）：引导小字删了，pending 行不再加高；
    # 状态短句单行截断，全行统一 56 px。
    assert 'objectName: "subscriptionTrustGuideText"' not in code
    assert "脚本源暂不启用" not in code
    assert "height: 56" in code
    assert "height: row.isPending ? 96 : 56" not in code
    assert "maximumLineCount: row.isPending ? 2 : 1" not in code


def test_pending_row_has_confirm_shortcut_next_to_manage():
    code = _code(_read(DIALOG))
    assert 'objectName: "subscriptionConfirmTrustButton"' in code
    assert 'text: qsTr("去确认")' in code
    # 「去确认」与「管理」走同一信号，前者带 focusTrust=true 直达信任行。
    # ADR-442 J6：四路发射点均为 4 参（补齐 focusTakenDown，见
    # test_qml_no_labels_pass3_interaction_dialogs.py 的四参锁死）。
    # ADR-725：repo_id 只认 string，异形回落空串。
    assert (
        'root.manageRequested(typeof row.modelData.repo_id === "string" ? row.modelData.repo_id : "", row.url, true, false)'
        in code
    )
    assert (
        'root.manageRequested(typeof row.modelData.repo_id === "string" ? row.modelData.repo_id : "", row.url, false, false)'
        in code
    )


def test_manage_signal_carries_focus_trust_flag():
    code = _code(_read(DIALOG))
    # HCI H10（ADR-434）：信号加第四参 focusTakenDown（已下架徽章
    # 直达「已下架的源」清单）；ADR-442 J6：三参调用并不合法——QML 报
    # "Insufficient arguments"、信号根本不发，全部发射点须为 4 参。
    assert (
        "signal manageRequested(string repoId, string url, bool focusTrust, bool focusTakenDown)"
        in code
    )


def test_dialog_root_has_object_name_for_scenarios():
    code = _code(_read(DIALOG))
    assert 'objectName: "subscriptionsDialog"' in code
