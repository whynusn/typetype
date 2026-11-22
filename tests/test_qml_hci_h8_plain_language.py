"""HCI H8（ADR-432）：开源文库文案大白话——术语对照表契约。

设计文档 S-08 对照表定稿：用户可见文案不得含行话黑名单；
后端错误信号原文保持不动，只在 QML 展示层转述成人话。
本文件是静态契约测试（不启动 Qt），按 §6.2 S-08 验收：
“grep 断言 QML 用户可见文案不含术语表黑名单”。

注意：黑名单只扫 qsTr("...") 字面量（用户可见文案的约定写法），
不扫注释与代码标识——后端信号原文以字符串常量形式出现在
_plainRegistryError / _plainSourceStatusMessage 的映射分支里是
有意的（展示层转述的源串），由 test_backend_signals_unchanged 另行锁死。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
QML_ROOT = REPO_ROOT / "src/qml"

# S-08 覆盖的开源文库交互面（设计文档 §1.1 审计文件表）。
SCOPE_FILES = [
    QML_ROOT / "hub/HubRegistryDiscoveryDialog.qml",
    QML_ROOT / "hub/HubAddRepoDialog.qml",
    QML_ROOT / "components/SubscriptionsDialog.qml",
    QML_ROOT / "components/RepoConfigDialog.qml",
    QML_ROOT / "components/RepoEntriesPanel.qml",
    QML_ROOT / "components/SourceInfoDialog.qml",
    QML_ROOT / "pages/TextLoadHubPage.qml",
    QML_ROOT / "helpers/SourceBadges.js",
]

# 用户可见文案黑名单：对照表左列（术语）+ 同族行话。出现即失败。
BLACKLIST = (
    "TOFU",
    "manifest",
    "ott-instance",
    "ott-rule",
    "ott-bridge",
    "ott-script",
    "待确认信任",
    "L0 静态实例",
    "L1 声明式规则",
    "L2 桥接",
    "L3 签名脚本",
    "跟随来源声明",
    "注册表索引加载失败",
    "载文超时",
    "刷新失败 · 显示缓存",
    "上次刷新失败",
    "缓存快照",
    "未维护",
    "背书",
)

_QSTR_RE = re.compile(r'qsTr\("((?:[^"\\]|\\.)*)"\)')


def _visible_strings(path: Path) -> list[str]:
    """抽取一个文件里全部 qsTr("...") 字面量（用户可见文案）。"""
    return _QSTR_RE.findall(path.read_text(encoding="utf-8"))


def test_no_blacklisted_term_in_visible_copy():
    """黑名单逐项过：任一用户可见文案含行话即失败。"""
    offenders = []
    for path in SCOPE_FILES:
        assert path.is_file(), f"missing {path}"
        for text in _visible_strings(path):
            for term in BLACKLIST:
                if term in text:
                    offenders.append(f"{path.name}: {term!r} in {text!r}")
    assert not offenders, "用户可见文案仍含行话：\n" + "\n".join(offenders)


def test_plain_language_replacements_present():
    """对照表右列（人话）逐项在位。"""
    code = {p.name: p.read_text(encoding="utf-8") for p in SCOPE_FILES}
    # H2 已落地（本阶段确认不重复改）：待确认信任 → 长句；ADR-438
    # （R4 第二遍，B2）又把长句缩短为状态短句，引导靠行内「去确认」
    # 按钮，不靠文字。
    assert 'qsTr("还没确认信任")' in code["SubscriptionsDialog.qml"]
    assert (
        "还没确认信任：这个订阅里的脚本类文本暂时打不开，确认后就能用"
        not in code["SubscriptionsDialog.qml"]
    )
    # 仅 raw 地址可钉扎 → ADR-441（E27）已删 H8 人话说明句：状态词
    # 「跟随默认分支」+ 无钉扎入口即说明不可钉，截图复核。
    assert (
        "只有地址是 raw.githubusercontent.com 开头的订阅才能钉版本，"
        "你这个订阅的地址不是这种，所以钉不了。"
    ) not in code["RepoConfigDialog.qml"]
    assert 'qsTr("跟随默认分支")' in code["RepoConfigDialog.qml"]
    # L0–L3 → 静态文本 / 规则抓取 / 在线接口 / 脚本（需签名）。
    badges = code["SourceBadges.js"]
    for plain in ("静态文本", "规则抓取", "在线接口", "脚本（需签名）"):
        assert f'qsTr("{plain}")' in badges, f"tierLabel 缺 {plain}"
    # 跟随来源声明 → 按这个源自己定的频率。
    assert 'qsTr("按这个源自己定的频率")' in code["SourceInfoDialog.qml"]
    # 注册表索引加载失败 → 展示层转述（函数 + 文案）。
    discovery = code["HubRegistryDiscoveryDialog.qml"]
    assert "_plainRegistryError" in discovery
    assert (
        "注册表打不开。先检查网络；网络没问题就点「刷新」再试一次；反复失败可能是注册表本身有问题，稍后再试"
        in discovery
    )
    # 载文超时 → 讲清等了多久、可能原因、现在状态、下一步。
    # HCI H10（ADR-434）：组头刷新改名「只刷新这个源」，超时文案
    # 同步改名，否则指着一个不存在的按钮名。
    assert (
        'qsTr("载入超过 45 秒没回来，可能是网络慢或源没响应。'
        '已回到列表，你可以点组头「只刷新这个源」再试")'
    ) in code["TextLoadHubPage.qml"]
    # 刷新失败 · 显示缓存 → chip 短句 + 悬停完整解释。
    panel = code["RepoEntriesPanel.qml"]
    assert 'qsTr("这次没刷到新内容")' in panel
    assert 'qsTr("这次没刷到新内容，下面是上次缓存的旧内容")' in panel
    assert "_plainSourceStatusMessage" in panel
    # 未维护 → 短句 + 悬停解释；背书 → 推荐。
    assert 'qsTr("很久没更新")' in discovery
    assert 'qsTr("内容还能用，但可能过时")' in discovery
    assert 'qsTr("被 %1 个 Hub 推荐")' in discovery
    assert 'qsTr("推荐最多")' in discovery
    assert 'qsTr("由 %1 推荐")' in discovery
    assert 'qsTr("%1 条推荐未通过验证，已忽略")' in discovery


def test_backend_signals_unchanged():
    """后端信号原文不动（S-08 约束）：只改 QML 展示层转述。

    锁死 registry_adapter.py 的两条后端原文；另有测试断言它们
    （test_registry_adapter.py:392/454 的“缓存快照”断言）。
    """
    adapter = (
        REPO_ROOT / "src/backend/presentation/adapters/registry_adapter.py"
    ).read_text(encoding="utf-8")
    assert "注册表索引加载失败（网络不可达、索引无效或签名不通过）" in adapter
    assert "刷新失败（网络不可达或源不可用），当前显示的是缓存快照" in adapter
    # QML 展示层必须以映射函数转述上述原文，而不是改后端。
    discovery = (QML_ROOT / "hub/HubRegistryDiscoveryDialog.qml").read_text(
        encoding="utf-8"
    )
    assert "注册表索引加载失败（网络不可达、索引无效或签名不通过）" in discovery
    assert "root._error = root._plainRegistryError(message)" in discovery
    # 生产路径的消息带 BaseWorker 的 error_prefix 前缀
    # （“加载注册表索引失败：<原文>”），映射必须按子串匹配；全等匹配
    # 在生产路径上永远命中不了（2026-11-16 真机截图实测发现）。
    assert (
        '.indexOf("注册表索引加载失败（网络不可达、索引无效或签名不通过）")'
        in discovery
    )
    panel = (QML_ROOT / "components/RepoEntriesPanel.qml").read_text(encoding="utf-8")
    assert "刷新失败（网络不可达或源不可用），当前显示的是缓存快照" in panel
    assert "root._plainSourceStatusMessage(" in panel
    assert '.indexOf("刷新失败（网络不可达或源不可用），当前显示的是缓存快照")' in panel
