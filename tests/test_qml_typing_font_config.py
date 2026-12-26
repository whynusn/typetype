"""跟打页字体配置组件化接口测试（Phase 4-part4）。

无需 Qt 的静态接口交叉检查：TypingFontConfig 组件声明的属性，必须与
TypingPage.qml 的实例绑定及各 Pane 引用一一对应；组件不得直引
appBridge（接口契约：用户字体路径由调用方以 readerFontPath 供给，
见 ADR-072/073/074 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
COMPONENT = TYPING_DIR / "TypingFontConfig.qml"
QMLDIR = TYPING_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing TypingFontConfig.qml"
    qmldir = _read(QMLDIR)
    assert re.search(r"^TypingFontConfig 254\.0 TypingFontConfig\.qml$", qmldir, re.M)


def test_component_declares_expected_interface():
    source = _read(COMPONENT)
    assert re.search(r"^    property string readerFontPath", source, re.M)
    assert re.search(r"^    property int sharedFontSize: 40$", source, re.M)
    assert re.search(r"^    readonly property string fontFamily", source, re.M)
    assert re.search(r"^    readonly property real lineHeight", source, re.M)
    # 两个 FontLoader + 一个 FontMetrics 整体迁入
    assert source.count("FontLoader {") == 2
    assert source.count("FontMetrics {") == 1
    assert 'source: resourceBaseUrl + "fonts/LXGWWenKai-Regular-subset.ttf"' in source
    # 用户字体回退链与原页面逐字一致：用户就绪 > 内置就绪 > monospace
    assert "userFontLoader.status === FontLoader.Ready" in source
    assert "defaultFontLoader.status === FontLoader.Ready" in source
    assert "systemFixedFontFamily" in source
    # Windows 路径转 file:/// 处理保留在组件内（操作对象改为传入属性）；
    # ADR-743：路径段逐段 encodeURIComponent 后再拼前缀，裸拼会让
    # #/%/? 路径被 URL 解析截断或误解码、字体静默加载失败
    assert 'root.readerFontPath.replace(/\\\\/g, "/")' in source
    assert "encodeURIComponent(seg)" in source
    assert "return prefix + encoded;" in source
    # FontMetrics 绑定到组件自有属性，不再自引页面 id
    assert "font.family: root.fontFamily" in source
    assert "font.pointSize: root.sharedFontSize" in source
    assert "lineHeight: fontMetrics.height" in source


def test_component_does_not_touch_app_bridge():
    code = "\n".join(_code_lines(_read(COMPONENT)))
    assert "appBridge" not in code, "TypingFontConfig must not reference appBridge"
    assert "fontMetricsText" not in code


def test_page_instances_and_binds_reader_font_path():
    page = _read(PAGE)
    block = re.search(r"TypingFontConfig \{(.*?)\n    \}", page, re.S)
    assert block, "page has no TypingFontConfig instance"
    assert "readerFontPath: appBridge ? appBridge.readerFontPath" in block.group(1)


def test_page_routes_all_font_references_through_component():
    page = _read(PAGE)
    # 缩放钳制（上限 72 / 下限 8，步进 2）仍在调用方
    assert "Math.min(72, typingFontConfig.sharedFontSize + 2)" in page
    assert "Math.max(8, typingFontConfig.sharedFontSize - 2)" in page
    # Phase 4-part41 起上下两个 Pane 迁入主布局：页面只以布局输入
    # 供给一次字号 / 字体族 / 行高，布局内再以根属性乘出行高倍数。
    assert page.count("fontSize: typingFontConfig.sharedFontSize") == 1
    assert page.count("fontFamily: typingFontConfig.fontFamily") == 1
    assert "lineHeight: typingFontConfig.lineHeight" in page
    layout = (REPO_ROOT / "src/qml/typing/TypingMainLayout.qml").read_text(
        encoding="utf-8"
    )
    assert "root.lineHeight * 4" in layout
    assert "root.lineHeight * 3" in layout
    assert layout.count("root.lineHeight * 2") == 2


def test_page_has_no_leftover_font_blocks():
    page = _read(PAGE)
    assert "FontLoader {" not in page
    assert "FontMetrics {" not in page
    assert "fontMetricsText" not in page
    assert "defaultFontLoader" not in page
    assert "userFontLoader" not in page
    assert "LXGWWenKai-Regular.ttf" not in page
