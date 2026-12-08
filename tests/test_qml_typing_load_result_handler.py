"""载文结果处理子系统组件化接口测试（Phase 4-part8）。

无需 Qt 的静态接口交叉检查：TypingLoadResultHandler 组件声明的信号与
handleLoaded / handleLoadFailed / handleAiPartial 分发，必须与
TypingPage.qml 的实例接线与载文 Connections 转发一一对应；组件不得
直引 appBridge / upperPane / lowerPane / typingPage / typingNotifier
（接口契约：分发输入由调用方传入，动作由信号接线执行，见
ADR-072 至 078 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
COMPONENT = TYPING_DIR / "TypingLoadResultHandler.qml"
SIGNAL_CONNECTIONS = TYPING_DIR / "TypingSignalConnections.qml"
QMLDIR = TYPING_DIR / "qmldir"

# 失败 kind -> 组件内必须出现的标题（子串断言）
EXPECTED_TITLES = {
    "text": "载文失败",
    "wenlai": "晴发文加载失败",
    "ai": "AI 文本生成失败",
    "local": "本地文章加载失败",
}

# 载文 Connections 信号 -> 页面必须出现的组件转发调用
EXPECTED_FORWARDS = {
    "onTextLoaded": "typingLoadResultHandler.handleLoaded(text, textId, sourceLabel)",
    "onTextLoadFailed": 'typingLoadResultHandler.handleLoadFailed("text", message)',
    "onWenlaiLoadFailed": 'typingLoadResultHandler.handleLoadFailed("wenlai", message)',
    "onAiTextPartial": "typingLoadResultHandler.handleAiPartial(text, appBridge ? appBridge.aiTextLoading : false)",
    "onAiTextFailed": 'typingLoadResultHandler.handleLoadFailed("ai", message)',
    "onLocalArticleSegmentLoadFailed": 'typingLoadResultHandler.handleLoadFailed("local", message)',
}

# ADR-466：页面接线已改写为 function(形参) 形式（Qt 6 废弃隐式参数注入）；
# 断言按新形式逐字匹配，形参与转发调用一一对应。
EXPECTED_FORWARD_PARAMS = {
    "onTextLoaded": "text, textId, sourceLabel",
    "onTextLoadFailed": "message",
    "onWenlaiLoadFailed": "message",
    "onAiTextPartial": "text",
    "onAiTextFailed": "message",
    "onLocalArticleSegmentLoadFailed": "message",
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing TypingLoadResultHandler.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^TypingLoadResultHandler 254\.0 TypingLoadResultHandler\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_declares_signals_functions_and_title_mapping():
    source = _read(COMPONENT)
    # 多参信号必须带类型（qmllint 语法要求；loaded 参数类型与
    # Bridge textLoaded(str, int, str) 一致）
    assert "signal loaded(string text, int textId, string sourceLabel)" in source
    # ADR-451 I10：failed 信号多带 kind，供页面重试分发。
    assert "signal failed(string title, string message, string kind)" in source
    assert "signal aiPartial(string text)" in source
    assert "function handleLoaded(text, textId, sourceLabel)" in source
    assert "function handleLoadFailed(kind, message)" in source
    assert "function handleAiPartial(text, aiTextLoading)" in source
    assert "root.loaded(text, textId, sourceLabel);" in source
    assert "root.failed(title, message, kind);" in source
    assert "root.aiPartial(text);" in source
    # 四类失败标题映射齐全，AI 局部文本只在加载中转发
    for kind, title in EXPECTED_TITLES.items():
        assert f'kind === "{kind}"' in source or kind == "text", (
            f"missing kind branch {kind}"
        )
        assert f'qsTr("{title}")' in source, f"missing title {title}"
    assert "if (aiTextLoading)" in source
    # 分发组件不碰业务对象：只发信号，动作由调用方执行
    code = "\n".join(_code_lines(source))
    for forbidden in (
        "appBridge",
        "upperPane",
        "lowerPane",
        "typingPage",
        "typingNotifier",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_wires_signals_and_forwards_all_six_handlers():
    page = _read(PAGE)
    assert "TypingLoadResultHandler {" in page
    assert "id: typingLoadResultHandler" in page
    block = re.search(r"TypingLoadResultHandler \{(.*?)\n    \}", page, re.DOTALL)
    assert block, "page has no TypingLoadResultHandler instance"
    body = block.group(1)
    # 成功接线：原四步动作逐一对应，条件回写守卫齐全
    assert "onLoaded:" in body
    assert "typingPaneTextHandler.applyLoadedText(text)" in body
    assert "typingZitiHint.refresh(" in body
    assert "if (appBridge && textId > 0) appBridge.setTextId(textId)" in body
    assert "if (appBridge && sourceLabel) appBridge.setTextTitle(sourceLabel)" in body
    # 失败接线只一路：原四处逐字相同的三行动作收敛于此
    assert "onFailed:" in body
    assert "typingPage.loadErrorMessage = message" in body
    assert "if (appBridge) appBridge.handleTextLoadFailed()" in body
    assert "typingNotifier.notifyError(title, message)" in body
    # AI 局部接线
    assert "onAiPartial:" in body
    assert "typingPaneTextHandler.setUpperTextSafe(text)" in body
    # 载文接线六路只做转发，不再直写处理分支：桥接处理器函数在
    # TypingSignalConnections 内（Phase 4-part40），页面只剩信号接线。
    signal_component = _read(SIGNAL_CONNECTIONS)
    for handler, forward in EXPECTED_FORWARDS.items():
        assert f"function {handler}" in signal_component, f"missing forward {handler}"
        # 接线组件信号名与桥接信号名仅本地文章一路不同（桥接
        # localArticleSegmentLoadFailed -> 组件 localSegmentLoadFailed）。
        wiring = (
            "onLocalSegmentLoadFailed"
            if handler == "onLocalArticleSegmentLoadFailed"
            else handler
        )
        assert (
            f"{wiring}: function({EXPECTED_FORWARD_PARAMS[handler]}) {{ {forward} }}"
            in page
        ), f"missing forward call for {handler}"
        assert f"function {handler}" not in page, f"residual {handler} in page"
    assert page.count("typingLoadResultHandler.handleLoadFailed(") == 4
    # 页面不再残留四类失败的逐字标题直写（标题判定已入组件）
    assert 'notifyError(qsTr("载文失败")' not in page
    assert 'notifyError(qsTr("晴发文加载失败")' not in page
    assert 'notifyError(qsTr("AI 文本生成失败")' not in page
    assert 'notifyError(qsTr("本地文章加载失败")' not in page
