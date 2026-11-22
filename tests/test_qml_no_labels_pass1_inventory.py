"""“布局自己会说话”新主线 R4 第一遍（功能确认）+ 盘点 pin（ADR-437）。

无需 Qt 的静态契约测试，分两组断言：

1. 状态机不断言文案：四页（发现页 / 订阅管理 / 添加订阅弹窗 /
   目录预览）的加载 / 空 / 错三种状态由状态属性驱动，可见性条件
   挂在状态上——第二遍删文字时这些条件必须原样保留。
2. 盘点 pin（before-state）：ADR-437 盘点表中 verdict 为“删”或
   “改布局表达”的每条原文当前仍在文件里。第二遍每删一条，就在
   此表里消一项（删 pin）；pin 全部消完即第二遍收口。不许静默漏删
   或误删——删文字必须经过这张表。
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
COMP_DIR = REPO_ROOT / "src/qml/components"
DISCOVERY = HUB_DIR / "HubRegistryDiscoveryDialog.qml"
ADD_REPO = HUB_DIR / "HubAddRepoDialog.qml"
SUBSCRIPTIONS = COMP_DIR / "SubscriptionsDialog.qml"
PANEL = COMP_DIR / "RepoEntriesPanel.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


# ---------------------------------------------------------------------------
# 1. 状态机：加载 / 空 / 错由状态属性驱动（断言状态，不断言文案）
# ---------------------------------------------------------------------------


def test_discovery_states_are_driven_by_state_properties():
    code = _code(_read(DISCOVERY))
    for prop in (
        "property bool _loading",
        "property string _error",
        "property var _hubs",
        "property var _visibleHubs",
        "property string _signatureStatus",
    ):
        assert prop in code, f"missing {prop}"
    # 加载骨架只在加载态出现；空态只在“不加载、无错、零 hub”时出现；
    # 无匹配态只在“有 hub 但可见为零”时出现；错误行只在有错时出现。
    assert "visible: root._loading" in code
    assert (
        "visible: !root._loading && root._error.length === 0 && root._hubs.length === 0"
        in code
    )
    assert "root._visibleHubs.length === 0" in code
    assert "visible: text.length > 0" in code
    # 订阅状态机三态：subscribing / subscribed / failed，失败行挂状态。
    assert 'visible: root._subState(modelData.manifest_url) === "failed"' in code


def test_add_repo_states_are_driven_by_state_properties():
    code = _code(_read(ADD_REPO))
    for prop in (
        "property string _error",
        "property bool _awaitingAdd",
        "property var _preview",
        "property var _directoryRepos",
    ):
        assert prop in code, f"missing {prop}"
    # 目录预览区只在有目录结果时出现；错误行只在有错时出现；
    # 预览名/描述行只在有预览结果时出现。
    assert "visible: root._directoryRepos.length > 0" in code
    assert "visible: text.length > 0" in code
    assert "visible: root._preview !== null" in code
    # URL 校验是纯函数：空与格式非法在提交前拦住（H3），提交入口唯一。
    assert "function _urlValidationError(u)" in code
    assert "function _submitUrl()" in code


def test_subscriptions_states_are_driven_by_state_properties():
    code = _code(_read(SUBSCRIPTIONS))
    assert "property var _repos" in code
    assert "function statusText(repo)" in code
    assert "function statusLevel(repo)" in code
    # 空态只在零订阅时出现；pending 行引导与「去确认」按钮挂信任态。
    assert "visible: repoList.count === 0" in code
    assert "visible: row.isPending" in code
    assert (
        'readonly property bool isPending: (modelData.trust_state || "") === "pending"'
        in code
    )


def test_panel_states_are_driven_by_state_properties():
    code = _code(_read(PANEL))
    for prop in ("loading", "errorText", "entries"):
        assert re.search(rf"property \w+ {prop}\b", code), f"missing {prop}"
    # 加载 / 错误 / 空 / 无匹配四态的可见性条件各挂自己的状态。
    assert "visible: root.loading" in code
    assert "visible: !root.loading && root.errorText.length > 0" in code
    assert "visible: !root.loading && root.errorText.length === 0" in code
    assert "groupList.count === 0 && root.entries.length > 0" in code


# ---------------------------------------------------------------------------
# 2. 盘点 pin：ADR-437 表中“删 / 改布局表达”的原文当前仍在位
#    （第二遍每删一条即消一项 pin；pin 全部消完 = 第二遍收口）
# ---------------------------------------------------------------------------

# (盘点编号, 文件, 原文针)——针取自 ADR-437 盘点表原文。
INVENTORY_PINS = [
    ("A1", DISCOVERY, "注册表只做发现，不做信任"),
    ("A2", DISCOVERY, "注册表签名："),
    ("A3", DISCOVERY, "正在加载注册表…"),
    ("A4", DISCOVERY, "搜索名字、标签或维护者…"),
    ("A7", DISCOVERY, "注册表里暂无可展示的 Hub。"),
    ("A8", DISCOVERY, "没有找到符合条件的 Hub，换个关键词或清除筛选再试。"),
    (
        "B2",
        SUBSCRIPTIONS,
        "还没确认信任：这个订阅里的脚本类文本暂时打不开，确认后就能用",
    ),
    ("B3", SUBSCRIPTIONS, "脚本源暂不启用，点「管理」→「信任」后启用"),
    ("B5", SUBSCRIPTIONS, "还没有订阅，点「添加订阅」加入源仓库"),
    ("B8", PANEL, "搜索标题或预览"),
    ("B9", PANEL, "来源筛选"),
    ("B13", PANEL, "双击直接载入跟打"),
    ("B15", PANEL, "正在聚合开源文本..."),
    ("B17", PANEL, "还没有订阅，不知道订什么？先去注册表里看看大家推荐的 Hub"),
    ("C1", ADD_REPO, "粘贴源仓库订阅地址"),
    ("C4", ADD_REPO, "该地址是一个目录，选择要添加的仓库："),
]


@pytest.mark.parametrize("item_id,path,needle", INVENTORY_PINS)
def test_inventory_pin_still_present(item_id, path, needle):
    """ADR-437 盘点 pin：原文仍在位；第二遍删文时逐条消 pin。"""
    assert needle in _read(path), (
        f"pin {item_id} 已不在 {path.name}（是否已删却未消 pin？）"
    )


def test_inventory_pin_count_matches_adr437():
    """pin 数与 ADR-437 盘点表一致：删 13 条 + 改 3 条 = 16 条。"""
    assert len(INVENTORY_PINS) == 16
