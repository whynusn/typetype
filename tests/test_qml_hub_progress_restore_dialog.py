"""载文中心进度恢复对话框组件化接口测试（Phase 4-part21）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 的进度恢复对话框
本体与两路恢复编排必须整体位于 HubProgressRestoreDialog 内，
页面只做实例化、输入供给与信号接线，打开入口收敛为
continueLastProgress 里的 openRestore() 一次调用。

关键语义（逐字保留原内联实现）：
- 打开：openRestore(source, restoreId, restoreTitle, progressInfo)
  把 _source / _restoreId / _restoreTitle / progressInfo 一次写好
  再 open()，与原两分支的赋值 + open() 顺序一致；
- 接受恢复：_source === "" 视为自定义（与原守卫相同）；custom
  分支 applySliceProgressRestore("custom_text" key, true, label)
  后发 launchCustomRequested(rp)，rp 原样透传不做 JSON 解析；
  其余分支 prepareSliceProgressRestore(key, title) 后取
  getRestoredSliceSettings() 解析并发 startFromRequestRequested；
- 重新开始：custom 分支 applySliceProgressRestore(key, false,
  label) 后发无参 launchCustomRequested()（与原 launchCustom()
  一致）；其余分支 applySliceProgressRestore(key, false, title)
  后发 launchRequested()。
- 恢复应用调用是对话框本职操作，走组件内 bridge 属性；启动分发
  走信号（页面接线调 hubLaunchHandler），组件内不得直引
  appBridge / hubLaunchHandler / textLoadPanel / 页面属性。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubProgressRestoreDialog.qml"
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
    assert COMPONENT.is_file(), "missing HubProgressRestoreDialog.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubProgressRestoreDialog 254\.0 HubProgressRestoreDialog\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for HubProgressRestoreDialog"


def test_component_root_props_and_open_restore():
    code = _code(_read(COMPONENT))
    assert 'import "../typing"' in code
    assert "SliceProgressRestoreDialog {" in code
    assert "id: root" in code
    assert "property var bridge: null" in code
    assert 'property string customText: ""' in code
    assert 'property string customSourceLabel: ""' in code
    assert 'property string progressKeyType: ""' in code
    assert 'property string _source: ""' in code
    assert 'property string _restoreId: ""' in code
    assert 'property string _restoreTitle: ""' in code
    assert "signal launchCustomRequested(var rp)" in code
    assert "signal startFromRequestRequested(var settings)" in code
    assert "signal launchRequested()" in code
    # 打开入口：四项一次写好再 open()。
    at = code.index("function openRestore(")
    body = code[at : code.index("\n    }", at)]
    assert "root._source = source" in body
    assert "root._restoreId = restoreId" in body
    assert "root._restoreTitle = restoreTitle" in body
    assert "root.progressInfo = progressInfo" in body
    assert "root.open()" in body


def test_restore_accepted_branches():
    code = _code(_read(COMPONENT))
    body = code[code.index("onRestoreAccepted:") : code.index("onStartFresh:")]
    # _source === "" 视为自定义，与原守卫相同。
    assert 'if (root._source === "" || root._source === "custom")' in body
    custom_at = body.index('root._source === "custom"')
    custom_body = body[custom_at : body.index("prepareSliceProgressRestore")]
    assert 'root.bridge.getProgressKey("custom_text", root.customText)' in custom_body
    assert "true, root.customSourceLabel" in custom_body
    assert "root.launchCustomRequested(rp)" in custom_body
    # rp 原样透传：接受分支不做 JSON 解析。
    assert "JSON.parse" not in custom_body
    # 其余分支：准备恢复 → 取设置解析 → 发信号。
    assert "root.bridge.prepareSliceProgressRestore(" in body
    assert "root.bridge.getProgressKey(root.progressKeyType, root._restoreId)" in body
    assert "root._restoreTitle" in body
    assert "JSON.parse(root.bridge.getRestoredSliceSettings())" in body
    assert "root.startFromRequestRequested(settings)" in body


def test_start_fresh_branches():
    code = _code(_read(COMPONENT))
    body = code[code.index("onStartFresh:") :]
    assert 'if (root._source === "" || root._source === "custom")' in body
    # custom 分支：false + 无参信号（与原 launchCustom() 一致）。
    custom_body = body[: body.index("root.launchRequested()")]
    assert "false, root.customSourceLabel" in custom_body
    assert "root.launchCustomRequested()" in custom_body
    # 其余分支：false + 发 launch 信号。
    assert "false, root._restoreTitle" in body
    assert "root.launchRequested()" in body
    # 启动分发走信号，组件内不直引页面启动器与页面桥接 / 面板。
    assert "appBridge" not in code
    assert "hubLaunchHandler" not in code
    assert "textLoadPanel" not in code
    assert "statusMessage" not in code
    assert "errorMessage" not in code


def test_page_only_instantiates_wires_and_opens():
    page = _code(_read(PAGE))
    assert "HubProgressRestoreDialog {" in page
    at = page.index("id: progressRestoreDialog")
    body = page[at : page.index("\n    }", at)]
    assert "bridge: appBridge" in body
    assert "customText: hubSourceStack.customContentText" in body
    assert "customSourceLabel: hubSourceStack.customSelectedSourceLabel" in body
    assert "progressKeyType: hubSelection.progressKey()" in body
    assert (
        "onLaunchCustomRequested: function(rp) { hubLaunchHandler.launchCustom(rp) }"
        in body
    )
    assert (
        "onStartFromRequestRequested: function(settings) { hubLaunchHandler.startTypingFromRequest"
        "(hubLaunchHandler.buildLaunchRequest(), settings) }" in body
    )
    assert "onLaunchRequested: hubLaunchHandler.launch()" in body
    # 打开入口收敛为一处 openRestore 调用：继续上次进度的两分支
    # （custom 与非 custom）已随 Phase 4-part27 迁入 HubSelectionHandler，
    # 页面只在继续信号接线里调一次 openRestore。
    assert page.count("progressRestoreDialog.openRestore(") == 1
    # ADR-725：三参只认真字符串、progressInfo 只认普通对象，校验后才打开。
    assert (
        "onContinueRestoreRequested: function(source, restoreId, restoreTitle, progressInfo) {"
        in page
    )
    assert 'typeof source !== "string" || typeof restoreId !== "string"' in page
    assert "root._shape.isPlainObject(progressInfo)) return" in page
    assert (
        "progressRestoreDialog.openRestore(source, restoreId, restoreTitle, progressInfo)"
        in page
    )
    assert (
        "progressRestoreDialog.openRestore(currentSource, text, "
        'hubSourceStack.customSelectedSourceLabel || "", JSON.parse(infoJson))'
        not in page
    )
    assert (
        "progressRestoreDialog.openRestore(currentSource, id, title, "
        "JSON.parse(infoJson))" not in page
    )
    # 内联对话框本体与恢复编排已迁出页面。
    assert "SliceProgressRestoreDialog {" not in page
    assert "applySliceProgressRestore" not in page
    assert "prepareSliceProgressRestore" not in page
    assert "getRestoredSliceSettings" not in page
    assert "progressRestoreDialog._source" not in page
    assert "progressRestoreDialog._restoreId" not in page
    assert "progressRestoreDialog._restoreTitle" not in page
    assert "progressRestoreDialog.progressInfo" not in page
