"""上传页整页组件化接口测试（Phase 4-part38，part43 续）。

无需 Qt 的静态接口交叉检查：UploadTextPage 的标题卡片 / 内容卡片 /
内容显示区 / 按钮行四组必须整体位于 upload/ 新组件内，页面只持有
上传状态、表单清空、通知与信号接线；提交校验与桥接回流见
test_qml_upload_submit_sync.py（Phase 4-part43）。

关键语义（逐字保留原页面实现，仅一处等价改动）：
- 标题卡片：标题 SettingCard + 宽 260 的标题输入框整体迁入，
  标题文本以别名转发，页面以别名读写与清空；
- 内容卡片：内容 SettingCard + 文件导入按钮整体迁入，字数上限由
  页面传入，按钮点击只发 importRequested，页面负责调文件对话框；
- 内容显示区：文件导入提示 + 文件预览（只读、高 200）+ 手动输入区
  （字数截断 + 字数统计）整体迁入；文件路径与字数上限由页面传入，
  手动输入与预览文本以别名转发，截断时只发 limitReached，页面负责
  弹字数限制提示（截断后光标取 min(原光标, 上限）不变）；
- 按钮行：取消 / 导入按钮行整体迁入，上传中状态由页面传入（导入
  按钮禁用与上传中绑定），点击只发信号，页面负责清空与提交；
- 页面保留：uploading/filePath/maxContentLength 状态与信号接线
  （提交走 UploadSubmitHandler、回流走 UploadBridgeSync，表单清空
  改为三处调用点直写，见 test_qml_pages_named_functions.py）；
  通知与上传进度见 test_qml_upload_notifier_progress.py（Phase 4-part44：
  showInfo 与进度条 / 填充整体迁入 upload/ 新组件，页面只留实例与
  状态供给；Phase 4-part46 起页面具名函数清零）。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
UPLOAD_DIR = REPO_ROOT / "src/qml/upload"
PAGE = REPO_ROOT / "src/qml/pages/UploadTextPage.qml"
TITLE_CARD = UPLOAD_DIR / "UploadTitleCard.qml"
CONTENT_CARD = UPLOAD_DIR / "UploadContentCard.qml"
CONTENT_AREA = UPLOAD_DIR / "UploadContentArea.qml"
ACTION_BAR = UPLOAD_DIR / "UploadActionBar.qml"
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
    for component in (TITLE_CARD, CONTENT_CARD, CONTENT_AREA, ACTION_BAR):
        assert component.is_file(), f"missing {component.name}"
    qmldir = _read(QMLDIR)
    assert "module upload" in qmldir
    for name in (
        "UploadTitleCard",
        "UploadContentCard",
        "UploadContentArea",
        "UploadActionBar",
    ):
        assert re.search(
            rf"^{name} 254\.0 {name}\.qml$",
            qmldir,
            re.MULTILINE,
        ), f"missing qmldir registration for {name}"


def test_title_card_forwards_title_text():
    code = _code(_read(TITLE_CARD))
    assert "SettingCard {" in code
    assert "property alias titleText: titleField.text" in code
    assert "id: titleField" in code
    assert "Layout.preferredWidth: 260" in code
    # U1/U2（ADR-454 已删）：卡片标题「标题」+ 标题输入框自明，
    # description 与 placeholder 均已去掉。
    assert 'title: qsTr("标题")' in code
    assert "description:" not in code
    assert "placeholderText" not in code
    assert 'icon.name: "ic_fluent_text_font_20_regular"' in code
    for forbidden in ("appBridge", "uploadText", "contentArea", "previewArea"):
        assert forbidden not in code, f"title card must not reference {forbidden}"


def test_content_card_emits_import_request():
    code = _code(_read(CONTENT_CARD))
    assert "SettingCard {" in code
    # ADR-458：本卡自始不使用 maxContentLength（上限由内容显示区与提交
    # 校验持有），属性已删、页面不再传入；只剩注释里一句权属说明。
    assert "property int maxContentLength" not in code
    assert "signal importRequested()" in code
    assert 'title: qsTr("内容")' in code
    assert 'icon.name: "ic_fluent_document_text_20_regular"' in code
    # U3（ADR-454 已删）：内容卡 description 整体去掉，上限由计数行表达。
    assert "description:" not in code
    assert "onClicked: importRequested()" in code
    assert 'icon.name: "ic_fluent_folder_open_20_regular"' in code
    for forbidden in ("appBridge", "openTextFileDialog", "TextArea"):
        assert forbidden not in code, f"content card must not reference {forbidden}"


def test_content_area_holds_preview_and_manual_input():
    code = _code(_read(CONTENT_AREA))
    assert "ColumnLayout {" in code
    assert 'property string filePath: ""' in code
    assert "property int maxContentLength: 10000" in code
    assert "property alias contentText: contentArea.text" in code
    assert "property alias previewText: previewArea.text" in code
    assert "signal limitReached()" in code
    assert 'visible: filePath !== ""' in code
    assert 'visible: filePath === ""' in code
    assert "id: previewArea" in code
    assert "readOnly: true" in code
    assert "id: contentArea" in code
    # U6（ADR-454 已删）：手动输入 placeholder 去掉，卡片标题「内容」+
    # 大文本区自明。
    assert "placeholderText" not in code
    # U5（ADR-454 改布局表达）：文件提示行改只放文件名（basename）。
    assert "filePath.split(/[/\\\\]/).pop()" in code
    assert "CodePointText.truncateToCodePoints(" in code  # ADR-690
    assert "cursorPosition = Math.min(cursorPos, text.length)" in code
    assert "limitReached()" in code
    assert (
        'text: CodePointText.codePointCount(contentArea.text) + "/" + maxContentLength'
        in code
    )
    assert (
        "CodePointText.codePointCount(contentArea.text) >= maxContentLength * 0.9"
        in code
    )
    assert code.count("Layout.preferredHeight: 200") == 2
    for forbidden in ("appBridge", "uploadText", "showInfo"):
        assert forbidden not in code, f"content area must not reference {forbidden}"


def test_action_bar_holds_cancel_and_upload_buttons():
    code = _code(_read(ACTION_BAR))
    assert "RowLayout {" in code
    assert "property bool uploading: false" in code
    assert "signal cancelRequested()" in code
    assert "signal uploadRequested()" in code
    assert "onClicked: cancelRequested()" in code
    assert "onClicked: uploadRequested()" in code
    assert "enabled: !uploading" in code
    assert "highlighted: true" in code
    assert 'text: qsTr("取消")' in code
    assert 'text: qsTr("导入")' in code
    for forbidden in ("appBridge", "uploadText", "showInfo", "clearForm"):
        assert forbidden not in code, f"action bar must not reference {forbidden}"


def test_page_only_orchestrates():
    code = _code(_read(PAGE))
    assert "UploadTitleCard {" in code
    assert "UploadContentCard {" in code
    assert "UploadContentArea {" in code
    assert "UploadActionBar {" in code
    assert "id: titleCard" in code
    assert "id: contentArea" in code
    assert "filePath: uploadPage.filePath" in code
    assert "maxContentLength: uploadPage.maxContentLength" in code
    assert "uploading: uploadPage.uploading" in code
    assert "onImportRequested:" in code
    assert "appBridge.openTextFileDialog()" in code
    assert "onLimitReached:" in code
    assert "onCancelRequested: {" in code
    assert "onUploadRequested: uploadSubmitHandler.submit()" in code
    for forbidden in (
        "TextField {",
        "TextArea {",
        'placeholderText: qsTr("请输入文本标题")',
        'placeholderText: qsTr("请输入文本内容")',
        "ic_fluent_folder_open_20_regular",
        "Layout.preferredWidth: 260",
        "Layout.preferredHeight: 200",
        'text: qsTr("取消")',
        'text: qsTr("导入")',
        "substring(0, maxContentLength)",
    ):
        assert forbidden not in code, f"page must not hold {forbidden}"


def test_page_keeps_state_clear_and_signal_wiring():
    code = _code(_read(PAGE))
    assert "property bool uploading: false" in code
    assert 'property string filePath: ""' in code
    assert "property int maxContentLength: 10000" in code
    # Phase 4-part46：clearForm 已删除，三处调用点各直写三赋值。
    assert "function clearForm()" not in code
    assert "clearForm(" not in code
    assert code.count('titleCard.titleText = ""') == 3
    assert code.count('contentArea.contentText = ""') == 3
    assert code.count('uploadPage.filePath = ""') == 3
    assert "UploadNotifier {" in code
    assert "id: uploadNotifier" in code
    assert "UploadProgressSection {" in code
    assert "Layout.fillWidth: true" in code
    assert "Layout.fillHeight: true" in code
    assert "uploading: uploadPage.uploading" in code
    # 提交与回流本体已迁入 upload/ 新组件（见
    # test_qml_upload_submit_sync.py）：页面只留信号接线，桥接调用
    # 仍在页面接线里（有文件走 uploadTextFromFile、否则走 uploadText，
    # 目标恒为本地）。
    assert "UploadSubmitHandler {" in code
    assert "id: uploadSubmitHandler" in code
    assert "UploadBridgeSync {" in code
    assert "id: uploadBridgeSync" in code
    assert (
        'appBridge.uploadTextFromFile(title, filePath, "custom", true, false)' in code
    )
    assert 'appBridge.uploadText(title, text, "custom", true, false)' in code
    assert "uploadNotifier.show(Severity.Warning" in code
    assert "onUploadResultReceived:" in code
    assert "contentArea.previewText = preview" in code
    assert "onTextFilePathLoadedReceived:" in code
    assert "uploadPage.filePath = path" in code
    for forbidden in (
        "function submitUpload()",
        "function showInfo(",
        "ProgressBar {",
        "Connections {",
        "function onUploadResult(",
        "function onTextFileLoaded(",
        "function onTextFilePathLoaded(",
    ):
        assert forbidden not in code, f"page must not hold {forbidden}"
