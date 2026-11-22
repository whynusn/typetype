"""开源文库空态「浏览注册表」直达接口测试（HCI H6，ADR-430）。

无需 Qt 的静态接口交叉检查：空态三按钮（添加订阅 / 浏览注册表 /
我的订阅）与发现页打开的信号链——RepoEntriesPanel.discoveryRequested
→ HubSourceStack.reposDiscoveryRequested → HubMainLayout 同名转发
→ TextLoadHubPage 打开 HubRegistryDiscoveryDialog；空态副文案按
S-06 线框改写。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖，空态三按钮的可见性与点击由
component-open-library-empty-discovery 场景覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPONENT = REPO_ROOT / "src/qml/components/RepoEntriesPanel.qml"
STACK = REPO_ROOT / "src/qml/hub/HubSourceStack.qml"
LAYOUT = REPO_ROOT / "src/qml/hub/HubMainLayout.qml"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_empty_state_has_three_buttons_with_discovery():
    """HCI H6：空态三个按钮并排——添加订阅 / 浏览注册表 / 我的订阅，
    各有 objectName 供场景定位；「浏览注册表」发 discoveryRequested。"""
    code = _code(_read(COMPONENT))
    assert "signal discoveryRequested()" in code
    empty_at = code.index('text: qsTr("暂无可用条目")')
    empty_body = code[empty_at:]
    for name, text in (
        ('objectName: "emptyAddRepoButton"', '"添加订阅"'),
        ('objectName: "emptyBrowseRegistryButton"', '"浏览注册表"'),
        ('objectName: "emptySubscriptionsButton"', '"我的订阅"'),
    ):
        assert name in empty_body, f"missing empty button {name}"
        assert f"text: qsTr({text})" in empty_body, f"missing text {text}"
    # 三按钮顺序：添加订阅 → 浏览注册表 → 我的订阅。
    order = [
        empty_body.index('objectName: "emptyAddRepoButton"'),
        empty_body.index('objectName: "emptyBrowseRegistryButton"'),
        empty_body.index('objectName: "emptySubscriptionsButton"'),
    ]
    assert order == sorted(order), "empty buttons out of order"
    # 「浏览注册表」点下发信号，不直调对话框（面板不知道页面）。
    browse_at = empty_body.index('objectName: "emptyBrowseRegistryButton"')
    browse_body = empty_body[browse_at : browse_at + 300]
    assert "onClicked: root.discoveryRequested()" in browse_body
    assert "registryDiscoveryDialog" not in code


def test_empty_state_subtitle_removed_buttons_carry_the_way():
    """HCI H6 空态：副文案已删（ADR-438 R4 第二遍，B17）——不知道订
    什么就去注册表看看，改由三按钮本身说明去向（添加订阅 / 浏览注册表
    / 我的订阅）；标题「暂无可用条目」是状态锚点，保留。"""
    code = _code(_read(COMPONENT))
    assert "还没有订阅，不知道订什么？先去注册表里看看大家推荐的 Hub" not in code
    assert 'qsTr("可在「添加订阅」中加入源仓库")' not in code
    assert 'text: qsTr("暂无可用条目")' in code


def test_discovery_signal_chain_to_page():
    """HCI H6：发现信号链完整——面板 → 来源栈 → 主布局 → 页面
    打开发现页对话框；中间两层只转发，不执行页面动作。"""
    stack = _code(_read(STACK))
    assert "signal reposDiscoveryRequested()" in stack
    assert "onDiscoveryRequested: root.reposDiscoveryRequested()" in stack
    layout = _code(_read(LAYOUT))
    assert "signal reposDiscoveryRequested()" in layout
    assert "onReposDiscoveryRequested: hubLayout.reposDiscoveryRequested()" in layout
    page = _code(_read(PAGE))
    assert "onReposDiscoveryRequested: registryDiscoveryDialog.open()" in page
    # 页面只打开对话框，不在此处调订阅/信任（那是发现页自己的事）。
    assert "onReposDiscoveryRequested: registryDiscoveryDialog.open()" in page
