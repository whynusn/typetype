"""联邦注册表发现页对话框组件化接口测试（D1-part2）。

无需 Qt 的静态接口交叉检查：HubRegistryDiscoveryDialog 必须是只读
展示组件——打开时经 bridge 拉取注册表索引、按 hub 列出名称/状态/
描述/标签/背书数/背书人/无效背书提示，订阅只把 manifest_url 交给既有 bridge.addRepo
（仍走 manifest 验签 + TOFU + 显式确认），不自动订阅、不调任何
写操作（removeRepo / setRepoEnabled / confirmRepoTrust）；入口为
HubAddRepoDialog 的「浏览注册表」按钮信号，页面只做实例化与接线。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
ADD_REPO_DIALOG = HUB_DIR / "HubAddRepoDialog.qml"
COMPONENT = HUB_DIR / "HubRegistryDiscoveryDialog.qml"
QMLDIR = HUB_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing HubRegistryDiscoveryDialog.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubRegistryDiscoveryDialog 254\.0 HubRegistryDiscoveryDialog\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_is_read_only_dialog_with_own_state_and_bridge():
    code = _code(_read(COMPONENT))
    assert re.search(r"^Dialog \{", code, re.MULTILINE)
    for prop in (
        "property var _hubs",
        "property string _signatureStatus",
        "property bool _loading",
        "property string _error",
        "property var bridge",
    ):
        assert prop in code, f"missing {prop}"
    # 打开即拉取索引（缓存优先），失败/成功两路回写自身状态。
    assert "refreshRegistryIndex(false)" in code
    assert "onRegistryIndexLoaded" in code
    assert "onRegistryIndexFailed" in code
    # 只读：不得调用任何订阅写操作；订阅只交 URL 给既有 addRepo 流程。
    for forbidden in (
        "removeRepo(",
        "setRepoEnabled(",
        "confirmRepoTrust(",
        "rejectRepoTrust(",
    ):
        assert forbidden not in code, f"discovery dialog must not call {forbidden}"
    assert "root.bridge.addRepo(modelData.manifest_url)" in code
    # 发现不是信任：页内必须明示，且展示签名状态与背书数。
    assert "只做发现" in code
    assert "signed-valid" in code and "unsigned" in code
    assert "背书" in code
    # D3-part2：背书人明细与无效背书提示（只读展示，不新增写操作）。
    assert "modelData.endorsed_by" in code
    assert "modelData.endorsements_invalid" in code
    assert "由 %1 背书" in code
    assert "未通过验证，已忽略" in code


def test_add_repo_dialog_offers_discovery_entry():
    code = _code(_read(ADD_REPO_DIALOG))
    assert "signal discoveryRequested()" in code
    assert "浏览注册表" in code
    assert "root.discoveryRequested()" in code


def test_page_instantiates_dialog_and_wires_discovery_signal():
    code = _code(_read(PAGE))
    assert re.search(
        r"HubRegistryDiscoveryDialog \{\s+id: registryDiscoveryDialog\s+bridge: appBridge",
        code,
    )
    assert "onDiscoveryRequested: registryDiscoveryDialog.open()" in code
