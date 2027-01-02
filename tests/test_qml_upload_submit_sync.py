"""上传页提交校验与桥接回流组件化接口测试（Phase 4-part43）。

无需 Qt 的静态接口交叉检查：UploadTextPage 原 submitUpload() 与
原 AppBridge Connections 三路处理器必须整体位于 upload/ 新组件内，
页面只做实例化、输入供给与信号接线，不再持有提交校验本体与
Connections 处理体。

关键语义（逐字保留原页面实现）：
- 提交校验（UploadSubmitHandler）：三段校验顺序不可调换——标题空
  / 无文件且无内容 / 无文件且手动输入超限（长度取未 trim 原文本，
  trim 只用于判空与上传文本）；通过后按有无文件二选一分发，绝不
  双发；校验失败只发 validationFailed，页面接线弹验证提示
  （Severity.Error，5000ms 规则见 UploadNotifier.qml，Phase 4-part44）；
- 桥接调用仍在页面接线里：分发时先置 uploading 再判 appBridge
  非空（即使桥接为空 uploading 也会置 true，与原 submitUpload()
  一致）；有文件走 uploadTextFromFile、否则走 uploadText，目标恒
  为本地（"custom"/true/false 兼容参数保留在页面调用处）；
- 桥接回流（UploadBridgeSync）：Connections 开关仍为 bridge 非空
  （原 enabled: appBridge !== null 的等价条件，不可误加 active
  守卫——原块本就没有 active 开关）；上传结果先清 uploading 再按
  成败分支；文件内容按有无分支；原 onUploadResult 第三参 textId
  从未使用，组件边界处丢弃，不向页面透传。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
UPLOAD_DIR = REPO_ROOT / "src/qml/upload"
PAGE = REPO_ROOT / "src/qml/pages/UploadTextPage.qml"
SUBMIT_HANDLER = UPLOAD_DIR / "UploadSubmitHandler.qml"
BRIDGE_SYNC = UPLOAD_DIR / "UploadBridgeSync.qml"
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
    for component in (SUBMIT_HANDLER, BRIDGE_SYNC):
        assert component.is_file(), f"missing {component.name}"
    qmldir = _read(QMLDIR)
    assert "module upload" in qmldir
    for name in ("UploadSubmitHandler", "UploadBridgeSync"):
        assert re.search(
            rf"^{name} 254\.0 {name}\.qml$",
            qmldir,
            re.MULTILINE,
        ), f"missing qmldir registration for {name}"


def test_submit_handler_holds_validation_and_dispatch():
    code = _code(_read(SUBMIT_HANDLER))
    assert "Item {" in code
    assert "id: root" in code
    for prop in (
        'property string titleText: ""',
        'property string contentText: ""',
        'property string filePath: ""',
        "property int maxContentLength: 10000",
    ):
        assert prop in code, f"missing input {prop}"
    for signal in (
        "signal validationFailed(string title, string text)",
        "signal uploadFromFileRequested(string title, string filePath)",
        "signal uploadFromTextRequested(string title, string text)",
    ):
        assert signal in code, f"missing signal {signal}"
    assert "function submit() {" in code
    # 三段校验顺序：标题空 → 无内容 → 手动输入超限。
    title_pos = code.index('qsTr("请输入标题")')
    empty_pos = code.index('qsTr("请选择文件或输入内容")')
    limit_pos = code.index('qsTr("内容超出字数限制，请精简内容或使用文件导入")')
    assert title_pos < empty_pos < limit_pos
    assert "var title = titleText.trim();" in code
    assert 'var hasFile = filePath !== "";' in code
    assert 'var hasContent = contentText.trim() !== "";' in code
    assert (
        "CodePointText.codePointCount(contentText) > maxContentLength" in code
    )  # ADR-690 码点口径
    assert "uploadFromFileRequested(title, filePath);" in code
    assert "uploadFromTextRequested(title, contentText.trim());" in code
    for forbidden in (
        "appBridge",
        "uploadText(",
        "showInfo",
        "clearForm",
        "openTextFileDialog",
    ):
        assert forbidden not in code, f"submit handler must not reference {forbidden}"


def test_bridge_sync_holds_three_handlers():
    code = _code(_read(BRIDGE_SYNC))
    assert "Item {" in code
    assert "id: root" in code
    assert "property var bridge: null" in code
    for signal in (
        "signal uploadResultReceived(bool success, string message)",
        "signal textFileLoadedReceived(var preview)",
        "signal textFilePathLoadedReceived(string path)",
    ):
        assert signal in code, f"missing signal {signal}"
    assert "Connections {" in code
    assert "target: root.bridge" in code
    assert "enabled: root.bridge !== null" in code
    assert "function onUploadResult(success, message, textId) {" in code
    assert "root.uploadResultReceived(success, message);" in code
    assert "function onTextFileLoaded(preview) {" in code
    assert "root.textFileLoadedReceived(preview);" in code
    assert "function onTextFilePathLoaded(path) {" in code
    assert "root.textFilePathLoadedReceived(path);" in code
    # textId 在组件边界处丢弃，不透传给页面。
    assert code.count("textId") == 1
    for forbidden in (
        "appBridge",
        "showInfo",
        "clearForm",
        "contentArea",
        "uploadPage",
    ):
        assert forbidden not in code, f"bridge sync must not reference {forbidden}"


def test_page_only_instantiates_and_wires():
    page = _code(_read(PAGE))
    assert "UploadSubmitHandler {" in page
    assert "id: uploadSubmitHandler" in page
    for binding in (
        "titleText: titleCard.titleText",
        "contentText: contentArea.contentText",
        "filePath: uploadPage.filePath",
        "maxContentLength: uploadPage.maxContentLength",
    ):
        assert binding in page, f"missing submit input {binding}"
    assert (
        "onValidationFailed: function(title, text) { uploadNotifier.show(Severity.Error, title, text) }"
        in page
    )
    assert "onUploadFromFileRequested: function(title, filePath) {" in page
    assert "uploadPage.uploading = true;" in page
    assert (
        'appBridge.uploadTextFromFile(title, filePath, "custom", true, false)' in page
    )
    assert "onUploadFromTextRequested: function(title, text) {" in page
    assert 'appBridge.uploadText(title, text, "custom", true, false)' in page
    assert "onUploadRequested: uploadSubmitHandler.submit()" in page
    assert "UploadBridgeSync {" in page
    assert "id: uploadBridgeSync" in page
    assert "bridge: appBridge" in page
    assert "onUploadResultReceived: function(success, message) {" in page
    assert "uploadPage.uploading = false;" in page
    # Phase 4-part46：上传成功分支直写三赋值，不再经 clearForm。
    assert 'titleCard.titleText = ""' in page
    assert 'contentArea.contentText = ""' in page
    assert 'uploadPage.filePath = ""' in page
    assert "clearForm(" not in page
    assert (
        'uploadNotifier.show(Severity.Success, qsTr("导入成功"), message || qsTr("文本已成功导入"));'
        in page
    )
    assert 'uploadNotifier.show(Severity.Error, qsTr("导入失败"), message);' in page
    assert "onTextFileLoadedReceived: function(preview) {" in page
    assert "contentArea.previewText = preview;" in page
    # U12（ADR-454 已删正文）：通知只留标题「文件已导入」，正文为空串。
    assert 'uploadNotifier.show(Severity.Info, qsTr("文件已导入"), "");' in page
    assert (
        'uploadNotifier.show(Severity.Error, qsTr("导入失败"), qsTr("无法读取文件内容"));'
        in page
    )
    assert "onTextFilePathLoadedReceived: function(path) {" in page
    assert "uploadPage.filePath = path;" in page
    # 提交本体与 Connections 处理体已迁出页面。
    for forbidden in (
        "function submitUpload()",
        "Connections {",
        "function onUploadResult(",
        "function onTextFileLoaded(",
        "function onTextFilePathLoaded(",
    ):
        assert forbidden not in page, f"page must not hold {forbidden}"
