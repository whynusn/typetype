"""上传页通知与上传进度组件化接口测试（Phase 4-part44）。

无需 Qt 的静态接口交叉检查：UploadTextPage 原 showInfo() 辅助函数与
原内联不确定进度条 / 撑满填充必须整体位于 upload/ 新组件内，页面
只做实例化、状态供给与信号接线，具名函数清零（Phase 4-part46：
表单清空改为三处调用点直写）。

关键语义（逐字保留原页面实现，仅调用点改道）：
- 通知（UploadNotifier）：show(severity, title, text) 在 Item 作用域内
  解析 Window.window（与 TypingNotifier 惯例一致），无窗口或无通知
  管理器时静默丢弃；时长规则收敛于此一处——错误常驻 -1（ADR-814）、
  其余 2500ms；组件不碰 appBridge，不弹页面属性；
- 上传进度区（UploadProgressSection）：根为 Item、内层 ColumnLayout
  撑满父项（与 HubMainLayout / TypingMainLayout 同构）；进度条仍为
  不确定模式、可见性仍绑定 uploading（隐藏时布局中不占位）；填充
  仍为 Layout.fillHeight 的空 Item，始终把其后的按钮行顶到底部；
  上传中状态只由页面传入，组件不碰 appBridge 与页面属性；
- 页面：六处通知调用点（字数限制 / 校验失败 / 导入成功 / 导入失败 /
  文件已导入 / 无法读取文件内容）一律改调 uploadNotifier.show，
  文案与级别逐字不变；进度区实例以 Layout.fillWidth / fillHeight
  参与外层列布局并供给 uploading；页面不再持有 showInfo 本体、
  ProgressBar 本体与填充本体。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
UPLOAD_DIR = REPO_ROOT / "src/qml/upload"
PAGE = REPO_ROOT / "src/qml/pages/UploadTextPage.qml"
NOTIFIER = UPLOAD_DIR / "UploadNotifier.qml"
PROGRESS = UPLOAD_DIR / "UploadProgressSection.qml"
QMLDIR = UPLOAD_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_components_and_qmldir_registration_exist():
    for component in (NOTIFIER, PROGRESS):
        assert component.is_file(), f"missing {component.name}"
    qmldir = _read(QMLDIR)
    assert "module upload" in qmldir
    for name in ("UploadNotifier", "UploadProgressSection"):
        assert re.search(
            rf"^{name} 254\.0 {name}\.qml$",
            qmldir,
            re.MULTILINE,
        ), f"missing qmldir registration for {name}"


def test_notifier_holds_show_with_duration_rule():
    code = _code(_read(NOTIFIER))
    assert "Item {" in code
    assert "id: root" in code
    assert "function show(severity, title, text) {" in code
    assert "Window.window && Window.window.appNotificationManager" in code
    assert "severity === Severity.Error ? -1 : 2500" in code
    assert "appNotificationManager.show(severity, title, text, duration)" in code
    for forbidden in (
        "appBridge",
        "uploadText",
        "uploadPage",
        "titleCard",
        "contentArea",
        "ProgressBar",
        "clearForm",
    ):
        assert forbidden not in code, f"notifier must not reference {forbidden}"


def test_progress_section_holds_bar_and_filler():
    code = _code(_read(PROGRESS))
    assert "Item {" in code
    assert "id: root" in code
    assert "property bool uploading: false" in code
    assert "ColumnLayout {" in code
    assert "anchors.fill: parent" in code
    assert "ProgressBar {" in code
    assert "Layout.fillWidth: true" in code
    assert "visible: root.uploading" in code
    assert "indeterminate: true" in code
    # 撑满填充：布局内唯一的 Layout.fillHeight 空 Item。
    assert "Layout.fillHeight: true" in code
    for forbidden in (
        "appBridge",
        "uploadText",
        "uploadPage",
        "showInfo",
        "Severity",
        "clearForm",
    ):
        assert forbidden not in code, f"progress section must not reference {forbidden}"


def test_page_only_instantiates_notifier_and_progress():
    page = _code(_read(PAGE))
    assert "UploadNotifier {" in page
    assert "id: uploadNotifier" in page
    assert "UploadProgressSection {" in page
    assert "Layout.fillWidth: true" in page
    assert "Layout.fillHeight: true" in page
    assert "uploading: uploadPage.uploading" in page
    # 六处通知调用点一律改道，文案与级别逐字不变。
    for call in (
        'uploadNotifier.show(Severity.Warning, qsTr("字数限制")',
        "uploadNotifier.show(Severity.Error, title, text)",
        'uploadNotifier.show(Severity.Success, qsTr("导入成功")',
        'uploadNotifier.show(Severity.Error, qsTr("导入失败"), message);',
        'uploadNotifier.show(Severity.Info, qsTr("文件已导入")',
        'uploadNotifier.show(Severity.Error, qsTr("导入失败"), qsTr("无法读取文件内容"));',
    ):
        assert call in page, f"missing notifier call {call}"
    assert page.count("uploadNotifier.show(") == 6
    # 页面具名函数清零（Phase 4-part46）；通知与进度本体已迁出。
    assert "function clearForm()" not in page
    assert "clearForm(" not in page
    for forbidden in (
        "function showInfo(",
        "ProgressBar {",
        "indeterminate: true",
    ):
        assert forbidden not in page, f"page must not hold {forbidden}"
