"""“布局自己会说话”新主线 R4 第二遍（UI：删文字 + 改布局表达）+ 两下钻弹窗（ADR-441）。

沿用 ADR-440 的盘点测试文件（改名未改文件，ADR-438 同款做法）：
盘点 pin 由 before-state 翻为消项断言，状态机断言同步到第二遍后的
布局。无需 Qt 的静态契约测试，分两组断言：

1. 状态机不断言文案：两弹窗（RepoConfigDialog 订阅源配置 /
   SourceInfoDialog 源详情）的加载 / 空 / 错 / 焦点条件仍由状态
   属性驱动——删掉的说明小字由“状态词 + 按钮 / 徽章”表达，不再有
   文字锚点；拒绝态信任行只留「信任」按钮（E11），不可钉地址只剩
   状态词「跟随默认分支」+ 无钉扎入口（E27）。
2. 盘点消项 pin：ADR-440 表中 verdict 为“删”或“改布局表达”的
   10 条原文已不在代码体里（_code：去注释）；例外保留 10 条与内容 /
   状态词 / 动作按钮均未动。
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
COMP_DIR = REPO_ROOT / "src/qml/components"
REPO_CONFIG = COMP_DIR / "RepoConfigDialog.qml"
SOURCE_INFO = COMP_DIR / "SourceInfoDialog.qml"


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


def test_repo_config_states_are_driven_by_state_properties():
    code = _code(_read(REPO_CONFIG))
    for prop in (
        "property var _repo",
        "property bool _syncingSwitch",
        "property bool _trustRejected",
        "property string _pinError",
        "property string _pinFormatError",
        "property bool focusTrust",
        "property bool focusTakenDown",
    ):
        assert prop in code, f"missing {prop}"
    assert "readonly property bool _pinnable" in code
    assert "readonly property string _pinnedRef" in code
    # 信任行：徽章本身就是状态表达（E8 标签已删）；信任 / 拒绝按钮
    # 只在 pending 时成对出现，拒绝态（本次打开内刚拒绝且仍是
    # unverified）只留「信任」按钮，拒绝按钮只在 pending 时出现。
    assert 'objectName: "trustConfirmButton"' in code
    assert 'objectName: "trustRejectButton"' in code
    assert (
        '(root._trustRejected && (root._repo.trust_state || "") === "unverified")'
        in code
    )
    assert 'visible: root._repo && (root._repo.trust_state || "") === "pending"' in code
    # 已下架一节只在有下架源时出现；条数由 takenDownCount 锚定。
    assert "takenDownCount" in code
    assert "visible: root._repo && root._repo.taken_down_sources" in code
    # 钉扎：输入行只在可钉扎地址出现；格式红字 / 失败红字各挂自己的
    # 错误状态；不可钉地址不再有说明句（E27），只剩状态词
    # 「跟随默认分支」+ 无钉扎入口。
    assert "visible: root._pinnable" in code
    assert 'visible: root._pinnable && root._pinFormatError !== ""' in code
    assert 'visible: root._pinError !== ""' in code
    assert "visible: !root._pinnable" not in code
    assert "跟随默认分支" in code
    # Releases 指引：问句与说明已删（E22），链接本身做成独立行内按钮。
    assert 'objectName: "pinRefReleasesButton"' in code
    assert "pinRefReleasesHint" not in code
    assert 'qsTr("查看 Releases 里的可用版本")' in code
    assert "Qt.openUrlExternally(root._releasesUrl)" in code
    # 启用开关：摘要回写时抑制 onCheckedChanged（_syncingSwitch 守卫），
    # 用户拨动才调后端。
    assert "if (!root._syncingSwitch && appBridge && root._repo)" in code
    assert "appBridge.setRepoEnabled(root.repoUrl, checked)" in code
    # 删除：行内按钮只开确认弹窗，确认后才调后端删除并关窗；行内
    # 后果小字已删（E28），按钮右对齐。
    assert "id: removeConfirmDialog" in code
    assert "appBridge.removeRepo(root.repoUrl)" in code
    assert 'qsTr("删除订阅")' in code
    # 钉扎入口：格式先在前端拦（_pinFormatErrorFor），非法不调后端。
    assert "function _pinFormatErrorFor(ref)" in code
    assert "function _applyPin()" in code
    assert "function _clearPin()" in code


def test_source_info_states_are_driven_by_state_properties():
    code = _code(_read(SOURCE_INFO))
    for prop in (
        "property var _status",
        "property var _repo",
        "property var _overrides",
        "property string rightsLicense",
        "property string rightsProvenance",
        "property string rightsStatus",
        # ADR-465：认领人（空串 = 未认领）；状态行文案改由 _rightsStatusText
        # 只读属性派生（unmaintained 且已认领时出认领文案，否则沿用旧口径）。
        "property string claimedBy",
        "readonly property string _rightsStatusText",
    ):
        assert prop in code, f"missing {prop}"
    # 对话框根 objectName（ADR-441 新增，ui_probe / 截图锚点，
    # 与 RepoConfigDialog 的 repoConfigDialog 同款）。
    assert 'objectName: "sourceInfoDialog"' in code
    # 权利行：来源 / 状态行只在有值时出现；许可行恒在（未知兜底）。
    assert "visible: root.rightsProvenance.length > 0" in code
    assert "visible: root._rightsStatusText.length > 0" in code
    assert "Badges.claimedStatusText(root.claimedBy)" in code
    assert "text: root._rightsStatusText" in code
    # 健康行：三值均由 _status 派生，无记录时各有空值兜底。
    assert "last_checked_at" in code
    assert "last_success_at" in code
    assert "last_error" in code
    # 刷新频率：下拉框改动经 _applyOverride 落后端；同步期间守卫；
    # 频率说明句已删（F11），选项文案自明。
    assert "id: refreshModeCombo" in code
    assert "function _applyOverride(index)" in code
    assert "root._syncingOverride" in code
    # 所属订阅一节只在匹配到 repo 时出现；管理按钮只在有 repoUrl 时出现。
    assert "visible: root._repo !== null" in code
    assert "visible: root.repoUrl.length > 0" in code
    # 两个动作：立即刷新走 refreshFederatedSource；管理所属订阅经信号
    # 回到订阅管理、再进 RepoConfigDialog，弹窗本身关闭。
    assert "appBridge.refreshFederatedSource(root.authority)" in code
    assert "root.manageRepoRequested(root.repoId, root.repoUrl)" in code


# ---------------------------------------------------------------------------
# 2. 盘点消项 pin：ADR-440 表中“删 / 改布局表达”的 10 条原文
#    已不在代码体里（第二遍收口条件；注释里的历史引用不计入）。
# ---------------------------------------------------------------------------

# (盘点编号, 文件, 原文针)——针取自 ADR-440 盘点表原文。
INVENTORY_PINS = [
    ("E8", REPO_CONFIG, "信任状态"),
    (
        "E11",
        REPO_CONFIG,
        "已拒绝信任：脚本类文本不会启用，想改主意可随时点「信任」",
    ),
    (
        "E14",
        REPO_CONFIG,
        "这些源已被下架，不再提供新内容；订阅本身保留，其余源不受影响。",
    ),
    (
        "E16",
        REPO_CONFIG,
        "禁用后该源不再参与聚合（已缓存文本保留，可重新启用）。",
    ),
    ("E22", REPO_CONFIG, "不知道该填哪个 tag？"),
    ("E24", REPO_CONFIG, "清除后回到跟随订阅地址自带的分支。"),
    (
        "E25",
        REPO_CONFIG,
        "钉住后，这个订阅只用你钉住的版本的内容；对方发了新版也不会自己变，想换版再来这里改。",
    ),
    (
        "E27",
        REPO_CONFIG,
        "只有地址是 raw.githubusercontent.com 开头的订阅才能钉版本，你这个订阅的地址不是这种，所以钉不了。",
    ),
    ("E28", REPO_CONFIG, "删除订阅将同时清除该源的全部已缓存文本。"),
    (
        "F11",
        SOURCE_INFO,
        "仅手动 = 只在组头点刷新；每小时/每天/每周会在到期时后台自动检查。该设置仅对本源生效。",
    ),
]


@pytest.mark.parametrize("item_id,path,needle", INVENTORY_PINS)
def test_inventory_pin_removed(item_id, path, needle):
    """ADR-441 盘点消项 pin：原文已不在代码体（第二遍已删）。"""
    assert needle not in _code(_read(path)), (
        f"pin {item_id} 仍在 {path.name}（第二遍漏删？）"
    )


def test_inventory_pin_count_matches_adr440():
    """pin 数与 ADR-440 盘点表一致：删 8 条 + 改 2 条 = 10 条。"""
    assert len(INVENTORY_PINS) == 10
