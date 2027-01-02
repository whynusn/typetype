"""ADR-813：WCAG 2.2 新增准则盘点收口。

逐条结论（证据见 ADR-813）：
- 2.4.11 焦点不被遮挡（AA）：真缺口——FluentPage 的 Flickable
  不把 Tab 获焦后代滚回视口（ADR-791 只收三处局部容器，漏了
  五页共用组件），探针实证焦点 y=1352 / 视口高 359 时
  contentY 不动。修：FluentPage 焦点跟随最小滚动。通知条为
  顶部居中悬浮层（宽 <=420、可关、多数自动消失），错误行/
  暂停条等都在布局流内不悬浮，页眉在 Flickable 外。
- 2.4.13 焦点外观（AAA，非 AA，本轮按要求一并核）：真缺口——
  TextField/TextArea/SpinBox 键盘焦点只有 2px 底部主色条，
  面积远小于 2px 周长带；同族 ComboBox 早有周长焦点环。
  修：三件套对齐 ComboBox 加 FocusIndicator（仅 Tab 显示，
  frameless/增减钮不双环）。其余控件焦点环 2px 外圈对比
  >=3:1（ADR-811 已算），列表行 2px primary 周长描边。
- 2.5.7 拖拽替代（AA）：真缺口——上栏高度分隔条只有拖拽 +
  键盘步进，无单指针非拖拽替代；且下半抓取区被后置兄弟
  ScoreArea 盖住（探针实证下半点击无反应）。修：点击上/下
  半区步进（真拖动不触发）+ 分隔线 z:1 抓取区完整。
  ScrollBar 有轨道点击 + 箭头按钮；src 无 Slider；图表无
  拖选；文本选择双击选词 + 键盘（任意选区拖拽属本质操作）。
- 3.2.6 一致帮助（AA）：不适用——应用无帮助机制（src 无
  「帮助」入口），仅设置页一处「关于与更新」区块，无跨页
  顺序问题。
- 3.3.7 冗余输入（AA）：达标——添加订阅单 URL 框一次输入
  预览+确认同弹窗、目录/注册表点击直订；登录失败保留两框
  内容不清空；重命名预填现名；无「再次输入」类字段。
- 3.3.8 无障碍认证（AA）：达标——晴发文登录无验证码/认知
  测试，密码框为标准 TextField（selectByMouse + 右键菜单，
  Ctrl+V 粘贴与密码管理器填充不被拦截）；AI API Key 同款。
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIGHT_BG = (243.0, 243.0, 243.0)
DARK_BG = (32.0, 32.0, 32.0)


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _src_qml() -> list[Path]:
    return sorted((ROOT / "src/qml").rglob("*.qml"))


def _lum(rgb: tuple[float, float, float]) -> float:
    def f(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (f(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _cr(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def test_2411_fluent_page_focus_follows_into_viewport():
    page = _read("RinUI/windows/FluentPage.qml")
    # 焦点变化监听走窗口 activeFocusItem（先落页属性再给
    # Connections，避开 Connections 无 Window 附加属性的坑）
    assert "property var _focusWindow: Window.window" in page
    assert "function onActiveFocusItemChanged()" in page
    assert "fluentPage._ensureFocusVisible()" in page
    # 只滚 Flickable 子树内的焦点（弹窗/页眉附加项不触发）
    assert "ancestor !== contentFlickable" in page
    # 最小滚动 + 焦点环 4px 余量 + 两端钳制 + 项高于视口的
    # 部分可见不动（ADR-791 ensureVisibleY 同口径）
    assert "mapToItem(contentFlickable.contentItem, 0, 0).y - 4" in page
    assert "item.height + 8" in page
    assert "height >= viewport" in page
    assert "Math.max(0, Math.min(maxY, target))" in page
    # 末项焦点环下沿滚动余量；切回可见补查
    assert "headerContainer.height + 8" in page
    assert "Qt.callLater(fluentPage._ensureFocusVisible)" in page
    # 五页共用 FluentPage，一处修复全覆盖
    pages = [
        p
        for p in (ROOT / "src/qml/pages").glob("*.qml")
        if "FluentPage {" in p.read_text(encoding="utf-8")
    ]
    assert len(pages) == 5
    # 悬浮遮挡面盘点：错误行在布局流内（非 anchors 悬浮），
    # 通知管理器是唯一顶部悬浮层且可关
    notif = _read("src/qml/components/AppNotification.qml")
    assert "closable: true" in notif


def test_2413_input_family_focus_ring_perimeter():
    # 输入族四件套都有周长焦点环（ComboBox 原有，三件套补齐）
    for rel in (
        "RinUI/components/Text/TextField.qml",
        "RinUI/components/Text/TextArea.qml",
        "RinUI/components/Text/SpinBox.qml",
        "RinUI/components/BasicInput/ComboBox.qml",
    ):
        assert "FocusIndicator {" in _read(rel), rel
    # frameless 内层框关环（外层 ComboBox 承载），SpinBox 只在
    # 数值区获焦时亮（增减钮自带环，不双环）
    assert "active: !root.frameless" in _read("RinUI/components/Text/TextField.qml")
    assert "active: !root.frameless" in _read("RinUI/components/Text/TextArea.qml")
    assert "active: spinInput.activeFocus" in _read("RinUI/components/Text/SpinBox.qml")
    indicator = _read("RinUI/components/FocusIndicator.qml")
    assert "property bool active: true" in indicator
    assert "border.width: 2" in indicator  # 2px 周长带面积口径
    assert "Qt.TabFocusReason" in indicator  # 仅键盘获焦显示
    # 外圈对比 >=3:1（聚焦/未聚焦同像素差）：浅 alpha 黑、深纯白
    m = re.search(
        r'property color focusBorderOuter: Qt\.alpha\("#([0-9a-fA-F]{6})", ([\d.]+)\)',
        _read("RinUI/themes/light.qml"),
    )
    assert m
    fg = tuple(float(int(m.group(1)[i : i + 2], 16)) for i in (0, 2, 4))
    alpha = float(m.group(2))
    blended = tuple(fg[i] * alpha + LIGHT_BG[i] * (1 - alpha) for i in range(3))
    assert _cr(blended, LIGHT_BG) >= 3.0
    assert 'property color focusBorderOuter: "#ffffff"' in _read(
        "RinUI/themes/dark.qml"
    )
    assert _cr((255.0, 255.0, 255.0), DARK_BG) >= 3.0


def test_257_dragging_has_single_pointer_alternative():
    layout = _read("src/qml/typing/TypingMainLayout.qml")
    # 分隔条点击步进：上半减、下半增，真拖动（>4px）不触发
    assert "function _stepHeight(direction, modifiers)" in layout
    assert "mouse.y < resizeArea.height / 2" in layout
    assert "if (!_dragMoved)" in layout
    assert "Math.abs(pageY - dragStartPageY) > 4" in layout
    # 下半抓取区不被 ScoreArea 盖住
    idx = layout.index("id: upperPaneResizeHandle")
    assert "z: 1" in layout[idx : idx + 600]
    # ScrollBar 单指针替代：箭头按钮步进（轨道点击为
    # Templates ScrollBar 原生行为）
    scrollbar = _read("RinUI/components/ScrollBar.qml")
    assert "onClicked: scrollBar.decrease()" in scrollbar
    assert "onClicked: scrollBar.increase()" in scrollbar
    # src 无 Slider、无图表拖选（拖拽面盘点锁死，新增即红）
    for path in _src_qml():
        code = path.read_text(encoding="utf-8")
        assert "Slider {" not in code, path
        assert "DragHandler" not in code, path


def test_326_no_help_mechanism_to_be_consistent():
    # 应用无帮助入口：3.2.6 不适用（新增帮助入口时本测试
    # 会红，届时须按跨页同位置/同顺序重新盘点）
    for path in _src_qml():
        assert "帮助" not in path.read_text(encoding="utf-8"), path
    # 唯一的关于入口在设置页 UpdateSection 一处
    hits = [
        p for p in _src_qml() if 'qsTr("关于与更新")' in p.read_text(encoding="utf-8")
    ]
    assert [p.name for p in hits] == ["UpdateSection.qml"]


def test_337_no_redundant_entry():
    # 添加订阅：单个 URL 框，预览与确认同弹窗不重填
    add_repo = _read("src/qml/hub/HubAddRepoDialog.qml")
    assert add_repo.count("TextField {") == 1
    # 登录失败保留用户名/密码（不清空重填）
    wenlai = _read("src/qml/settings/WenlaiSection.qml")
    assert "wenlaiUsernameField.text = " not in wenlai
    assert "wenlaiPasswordField.text = " not in wenlai
    # 重命名预填现名，不要求凭记忆重打
    rename = _read("src/qml/hub/HubRenameArticleDialog.qml")
    assert "renameTextField.text = SrcBehav.articleTitle(" in rename
    # 无「再次输入/确认密码」类重复字段
    for path in _src_qml():
        code = path.read_text(encoding="utf-8")
        assert "再次输入" not in code, path
        assert "confirmPassword" not in code, path


def test_338_accessible_authentication():
    # 无验证码/认知功能测试
    for path in _src_qml():
        code = path.read_text(encoding="utf-8").lower()
        assert "captcha" not in code, path
        assert "验证码" not in code, path
    # 密码框是标准 TextField：粘贴不被拦截（selectByMouse +
    # 右键菜单在 RinUI TextField 本体，登录弹窗无 Keys 拦截）
    wenlai = _read("src/qml/settings/WenlaiSection.qml")
    idx = wenlai.index('objectName: "wenlaiPasswordField"')
    assert "echoMode: TextInput.Password" in wenlai[idx : idx + 400]
    text_field = _read("RinUI/components/Text/TextField.qml")
    assert "selectByMouse: true" in text_field
    assert "TextInputMenu" in text_field
    # AI API Key 同为密码框、同样可粘贴
    ai = _read("src/qml/settings/AiSection.qml")
    assert "echoMode: TextInput.Password" in ai
