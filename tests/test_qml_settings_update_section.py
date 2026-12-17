"""设置页关于与更新子系统组件化接口测试（Phase 4-part31）。

无需 Qt 的静态接口交叉检查：SettingsPage 的关于与更新区块
（当前版本卡片 + 更新状态卡片 + 三路更新信号处理 + 七项更新状态）
必须整体位于 settings/UpdateSection 内，页面只做实例化，
组件不直写页面其他区块的状态与控件。

关键语义（逐字保留原页面实现）：
- 七项状态 updateChecking / updateDownloading / updateAvailable /
  updateVersion / updateErrorText / updateProgress / updateChecked
  只在组件内定义；
- 手动检查入口：检查按钮置 checking / 清错误与版本 / 调
  appBridge.checkForUpdate()，检查中与下载中按钮禁用；
- onUpdateCheckFinished：wasManual 判定——仅手动检查落地
  「已是最新」反馈，自动检查静默；错误分支清可用态；
- onUpdateStatusChanged：error: 前缀进错误态，downloading / done
  只改下载态；
- 忽略此版本：调 appBridge.dismissUpdate() 并清可用态与版本。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_DIR = REPO_ROOT / "src/qml/settings"
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
COMPONENT = SETTINGS_DIR / "UpdateSection.qml"
QMLDIR = SETTINGS_DIR / "qmldir"

STATE_PROPERTIES = [
    "property bool updateChecking: false",
    "property bool updateDownloading: false",
    "property bool updateAvailable: false",
    'property string updateVersion: ""',
    'property string updateErrorText: ""',
    "property int updateProgress: 0",
    "property bool updateChecked: false",
]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing UpdateSection.qml"
    qmldir = _read(QMLDIR)
    assert "module settings" in qmldir
    assert re.search(
        r"^UpdateSection 254\.0 UpdateSection\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for UpdateSection"


def test_component_holds_update_state_and_cards():
    code = _code(_read(COMPONENT))
    assert "ColumnLayout {" in code
    for prop in STATE_PROPERTIES:
        assert prop in code, f"missing state property {prop}"
    assert 'text: qsTr("关于与更新")' in code
    assert 'title: qsTr("当前版本")' in code
    assert "id: updateCheckButton" in code
    assert "enabled: !updateChecking && !updateDownloading" in code
    assert "appBridge.checkForUpdate()" in code
    # ADR-808：条件文案（无结果空串）走状态播报通道
    assert 'text: visible ? qsTr("已是最新版本") : ""' in code
    assert 'qsTr("发现新版本")' in code
    assert "appBridge.downloadAndInstallUpdate(updateVersion)" in code
    assert "appBridge.dismissUpdate()" in code
    # 提示显式绑按钮自身 hovered：原页面 ambient hovered 解析到
    # FluentPage，组件根 ColumnLayout 无此属性，裸写会在冒烟报 undefined。
    assert "id: dismissButton" in code
    assert (
        "visible: (dismissButton.hovered || dismissButton.activeFocus"
        " || dismissTip.hovered) && !dismissButton.pressed" in code
    )
    assert "visible: hovered" not in code
    assert "visible: updateChecking || updateAvailable" in code


def test_component_update_signal_handlers():
    code = _code(_read(COMPONENT))
    assert "function onUpdateCheckFinished(available, version, error)" in code
    assert "var wasManual = updateChecking" in code
    # ADR-725：available 只认真 bool 且 version 须为非空 string。
    assert "var isAvailable = available === true" in code
    assert "if (wasManual && !isAvailable)" in code
    assert "updateChecked = true" in code
    assert "function onUpdateDownloadProgress(percent)" in code
    # ADR-725：进度只认有限数值并钳到 0–100。
    assert "updateProgress = Math.max(0, Math.min(100, Math.round(value)))" in code
    assert "function onUpdateStatusChanged(status)" in code
    assert 'status.indexOf("error:") === 0' in code
    # ADR-632：下载失败文案为空时兜底，旧直赋形态不在位
    assert "var downloadError = status.substring(6)" in code
    assert "downloadError.length > 0" in code
    assert "updateErrorText = status.substring(6)" not in code
    for forbidden in (
        "zitiSchemeModel",
        "zitiEnabledSwitch",
        "themeComboBox",
        "fontManagerDialog",
        "readerFontModel",
        "historyMaxSpinBox",
        "WenlaiSection",
        "AiSection",
        "KeyboardDevicesSection",
    ):
        assert forbidden not in code, f"component must not reference {forbidden}"


def test_page_only_instantiates_update_section():
    code = _code(_read(PAGE))
    assert "UpdateSection {" in code
    assert "Layout.fillWidth: true" in code
    for prop in STATE_PROPERTIES:
        assert prop not in code, f"page must not hold {prop}"
    assert "onUpdateCheckFinished" not in code
    assert "onUpdateDownloadProgress" not in code
    assert "onUpdateStatusChanged" not in code
    assert "updateCheckButton" not in code
    assert "checkForUpdate()" not in code
    assert "downloadAndInstallUpdate" not in code
    # 字提示接线已于 part34 迁入 ZitiSection，页面只做实例化
    # （不再作为页面残留守卫）。
    assert "ZitiSection {" in code
    assert "function onZitiSchemesLoaded(items)" not in code
    assert "function onZitiStateChanged()" not in code
