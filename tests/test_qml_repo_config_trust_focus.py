"""订阅源配置弹窗信任行定位接口测试（HCI H2，ADR-426，S-02）。

无需 Qt 的静态接口交叉检查：信任引导 toast 的「去确认信任」与
「我的订阅」pending 行的「去确认」都要“直接打开该订阅的
RepoConfigDialog，定位到信任行”。本弹窗没有滚动区，定位 = 打开后
信任行亮起警示边框 + 摘要到达且 pending 时键盘焦点送到「信任」
按钮；focusTrust 只对本次打开有效，关窗即清。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DIALOG = REPO_ROOT / "src/qml/components/RepoConfigDialog.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_dialog_declares_focus_trust_flag():
    code = _code(_read(DIALOG))
    assert "property bool focusTrust: false" in code


def test_trust_row_highlights_only_when_focus_trust_and_pending():
    code = _code(_read(DIALOG))
    assert 'objectName: "trustRowHighlight"' in code
    assert "root.focusTrust && root._repo" in code
    assert '(root._repo.trust_state || "") === "pending"' in code
    # 高亮只改边框与底色，不改布局尺寸（非引导打开时透明无边框）。
    # HCI H10：信任行改 ColumnLayout（行 + 拒绝小字），高亮改包整列。
    assert "border.width: _highlight ? 1 : 0" in code
    assert "Layout.preferredHeight: trustColumn.implicitHeight + 8" in code


def test_trust_confirm_button_focused_on_pending_summary():
    code = _code(_read(DIALOG))
    assert 'objectName: "trustConfirmButton"' in code
    assert "id: trustConfirmButton" in code
    # 摘要到达（onReposChanged）且 pending 时才聚焦；摘要未到不抢焦点。
    assert 'if (root.focusTrust && (repos[i].trust_state || "") === "pending")' in code
    assert "trustConfirmButton.forceActiveFocus()" in code


def test_focus_trust_resets_on_close():
    code = _code(_read(DIALOG))
    assert "onClosed: {" in code
    assert "root.focusTrust = false" in code


def test_trust_actions_unchanged():
    code = _code(_read(DIALOG))
    # 定位只改展示与焦点，不改 TOFU 写操作本身。
    assert "appBridge.confirmRepoTrust(root.repoUrl)" in code
    assert "appBridge.rejectRepoTrust(root.repoUrl)" in code
