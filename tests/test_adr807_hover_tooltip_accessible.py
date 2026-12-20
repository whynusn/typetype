"""ADR-807：悬停专属解释补键盘/读屏等价（行 description）。

盘点实证：src 27 处 ToolTip 中 15 处只有鼠标悬停可见。其中解释类
（组头刷新失败全文、缓存上限、条目新鲜度解释、发现页「很久没更新」
解释）不在行名（ADR-797）里，键盘/读屏用户拿不到；组头信任/权利
徽章与条目分段徽章的状态同样不在行名里。截断全文类（源名/URL/
条目标题/状态文案）读屏名本就是全文，不重复报。

决策：解释文案抽单一事实源 helper，悬停提示与行
Accessible.description 共用同一句；徽章状态进组头/条目行
description；按钮提示统一补 activeFocus 可见条件。
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_repo_entries_explanations_single_source():
    panel = _read("src/qml/components/RepoEntriesPanel.qml")
    # 解释文案只在 helper 里出现一次，悬停与 description 共用
    assert panel.count('qsTr("当前缓存 %1 条，仓库声明上限 %2 条")') == 1
    assert panel.count('qsTr("每次返回随机内容，可在源组头点刷新抽新")') == 1
    assert panel.count('qsTr("内容已过期，可在源组头点刷新获取最新")') == 1
    assert "text: root._cacheExplanation(parent.cnt, parent.maxN)" in panel
    assert "text: root._freshnessExplanation(parent.fr)" in panel
    # 空新鲜度不报假信息
    assert 'if (typeof fr === "string" && fr !== "")' in panel


def test_repo_entries_row_descriptions():
    panel = _read("src/qml/components/RepoEntriesPanel.qml")
    assert 'Accessible.description: model.kind === "header"' in panel
    assert "root._headerRowDescription(" in panel
    assert "root._entryRowDescription(model.entry)" in panel
    # 组头：副行 + 信任/权利徽章（出现条件与徽章 visible 同口径）
    # + 失败全文 + 缓存上限
    assert 'trustState === "pending" || trustState === "failed"' in panel
    assert "Badges.trustLabel(trustState)" in panel
    assert "Badges.claimedBadgeLabel()" in panel
    assert "Badges.rightsStatusLabel(rightsStatus)" in panel
    assert "root._plainSourceStatusMessage(" in panel
    assert "root._cacheExplanation(count, maxEntries)" in panel
    # 条目：分段徽章 + 新鲜度解释；毒化 entry 不崩、回空串
    assert 'entry.content_mode === "segmented"' in panel
    assert 'if (!root._isObject(entry)) return ""' in panel


def test_discovery_status_explanation_single_source():
    dialog = _read("src/qml/hub/HubRegistryDiscoveryDialog.qml")
    assert dialog.count('qsTr("内容还能用，但可能过时")') == 1
    assert "function _statusExplanation(status)" in dialog
    assert "Accessible.description: root._statusExplanation(modelData.status)" in dialog
    assert "text: root._statusExplanation(modelData.status)" in dialog


def test_button_tooltips_focus_visible():
    panel = _read("src/qml/components/RepoEntriesPanel.qml")
    # 清除搜索钮提示与全仓按钮提示同式（hover 或焦点、按下隐藏）
    assert (
        'ToolTip { id: clearSearchTip; text: qsTr("清除搜索"); delay: 600; '
        "visible: (parent.hovered || parent.activeFocus"
        " || clearSearchTip.hovered) && !parent.pressed }" in panel
    )
    font = _read("src/qml/settings/FontManagerDialog.qml")
    # ADR-812：裸 hovered 在 ToolTip 作用域解析不到（探针
    # ReferenceError），改与全仓同款 parent. 形式
    assert (
        "visible: (parent.hovered || parent.activeFocus"
        " || deleteFontTip.hovered) && !parent.pressed" in font
    )


def test_hover_only_tooltips_are_truncated_full_text_only():
    """剩余悬停专属提示只许是截断全文类（读屏名已是全文）。

    新增解释类悬停提示必须同时进 Accessible.description，
    否则本盘点报红。
    """
    hover_only = []
    for path in sorted((ROOT / "src/qml").rglob("*.qml")):
        src = path.read_text(encoding="utf-8")
        for match in re.finditer(r"ToolTip\s*\{", src):
            seg = src[match.start() : match.start() + 700]
            depth = 0
            end = 0
            for i, ch in enumerate(seg):
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        end = i
                        break
            body = seg[:end]
            visible = re.search(r"visible:\s*([^\n;]+)", body)
            if not visible or "activeFocus" in visible.group(1):
                continue
            text = re.search(r"text:\s*([^\n;]+)", body)
            hover_only.append(
                (
                    path.relative_to(ROOT).as_posix(),
                    text.group(1).strip() if text else "",
                )
            )
    # 截断全文类：源名/URL/条目标题/状态文案/禁用原因（状态区同文可见）
    allowed_fragments = (
        "root._repo",
        "root.repoUrl",
        "model.name",
        "model.subtitle",
        "root._plainSourceStatusMessage",
        "root._cacheExplanation",
        "rowRoot.entry.title",
        "root._freshnessExplanation",
        "root.sourceLabel",
        "root.authority",
        "statusText.text",
        "root.loadHint",
        "root._statusExplanation",
    )
    for rel, text in hover_only:
        assert any(frag in text for frag in allowed_fragments), (rel, text)
    assert len(hover_only) == 13
