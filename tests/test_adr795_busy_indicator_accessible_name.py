"""ADR-795：BusyIndicator 无障碍名收口（加载态读屏可达）。

探针实证（QAccessible 激活后查接口与树遍历）：RinUI
BusyIndicator 是 QQC.ProgressBar 的 indeterminate 形态，
role=ProgressBar、Name 为空、无 busy 状态位；相邻 Text
根本不在无障碍树里（无 accessible interface），按钮只报
disabled 不报「正在做事」；visible: running 的转圈停转后
带 invisible 状态留在树里。ADR-438/447 按 R1 删掉的
「正在聚合开源文本...」等加载小字，读屏侧此前无任何信号。

src 共 34 个 BusyIndicator：31 个补 Accessible.name（名称
说明正在进行什么，多实例带所属对象），3 个标
Accessible.ignored——信息已由相邻控件名或同页已命名的
转圈完整承载，命名只会重复播报（探针实证 ignored 从
父级子节点遍历中消失）。Accessible.announce 本轮不用：
多数操作是近即时的本地导出或自动刷新，逐个播报会刷屏，
完成由内容变化与按钮恢复承载。
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/qml"
BUSY = re.compile(r"^(\s*)BusyIndicator\s*\{\s*$")

# ignored 的三处：(文件, running 表达式) —— 理由见 ADR-795
IGNORED = {
    # 页眉转圈与居中转圈同绑 root.loading 同现，居中已命名
    ("src/qml/components/RepoEntriesPanel.qml", "running: root.loading"),
    # 目录订阅按钮文案本身变为「label（正在订阅…）」
    (
        "src/qml/hub/HubAddRepoDialog.qml",
        'running: root._dirSubState(modelData.url) === "subscribing"',
    ),
    # 与已命名的 AiLoadingBar 同页同绑 aiTextLoading 同现
    ("src/qml/typing/ToolLine.qml", "running: root.aiTextLoading"),
}


def _blocks(path: Path):
    lines = path.read_text(encoding="utf-8").split("\n")
    for i, line in enumerate(lines):
        if not BUSY.match(line):
            continue
        depth = 0
        body = []
        for j in range(i, len(lines)):
            depth += lines[j].count("{") - lines[j].count("}")
            body.append(lines[j])
            if j > i and depth <= 0:
                break
        yield i + 1, "\n".join(body)


def test_every_busy_indicator_named_or_ignored():
    total = named = ignored = 0
    bare = []
    for path in sorted(SRC.rglob("*.qml")):
        rel = path.relative_to(ROOT).as_posix()
        for lineno, body in _blocks(path):
            total += 1
            has_name = "Accessible.name:" in body
            has_ignored = "Accessible.ignored: true" in body
            assert not (has_name and has_ignored), f"{rel}:{lineno}"
            if has_name:
                named += 1
            elif has_ignored:
                ignored += 1
                run = re.search(r"running:.*", body).group(0)
                assert (rel, run) in IGNORED, f"{rel}:{lineno} {run}"
            else:
                bare.append(f"{rel}:{lineno}")
    assert total == 34, total
    assert named == 31, named
    assert ignored == 3, ignored
    assert bare == [], bare


def test_dynamic_names_carry_owner():
    # 多实例转圈的名字带所属对象，读屏下可区分在等什么
    panel = (SRC / "components/RepoEntriesPanel.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("正在刷新%1…").arg(model.name)' in panel
    assert 'Accessible.name: qsTr("正在聚合开源文本…")' in panel
    discovery = (SRC / "hub/HubRegistryDiscoveryDialog.qml").read_text(encoding="utf-8")
    assert (
        'Accessible.name: qsTr("正在订阅%1…").arg(modelData.name || modelData.repo_id)'
    ) in discovery
    instant = (SRC / "components/InstantSourcePanel.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("正在载入%1…").arg(root.title)' in instant
    listing = (SRC / "typing/TextSourceListPanel.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("正在载入%1…").arg(root.title)' in listing


def test_standalone_loading_states_named():
    # 无相邻文字的独立加载态（R1 删字后只剩转圈）必须有名
    bar = (SRC / "typing/AiLoadingBar.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("AI 正在生成文本…")' in bar
    update = (SRC / "settings/UpdateSection.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("正在检查更新…")' in update
    weak = (SRC / "weakchars/WeakCharsLoadStatus.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("正在加载薄弱字…")' in weak
