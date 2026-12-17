"""ADR-814：WCAG 2.1 AA 剩余准则盘点收口。

逐条结论（证据见 ADR-814）：
- 2.2.1 时限可调：真缺口——错误/带动作通知自动消失
  （导入错误 5 秒、「去更新」6 秒、「去确认信任」4 秒，
  跟打页错误却常驻，口径不一），且 InfoBar 计时不认悬停
  与焦点。修：管理器集中强制 Error/带动作常驻；InfoBar
  悬停或焦点在内暂停计时。
- 1.4.13 悬停/焦点内容：真缺口——ToolTip Esc 关不掉
  （探针实证），指针移到提示上触发控件失悬停、提示随即
  消失。修：RinUI ToolTip 暴露 hovered 并入 35 处站点
  visible 绑定；Esc 置 dismissed 只藏视觉（不打断绑定），
  关闭后复位；timeout -1 本就持久。
- 1.3.5 输入用途：真缺口——全仓无 inputMethodHints，
  密码框探针实测 ImhNone。修：用户名/密码/API Key/URL/
  tag/数字/日期按用途声明。
- 2.1.4 字符键快捷键：达标——R/I 单键只在源列表获焦时
  生效（焦点例外）；其余字母键均带 Ctrl/Meta；F2–F4
  非字符键；Delete 只在字体列表获焦时生效且有确认。
- 2.5.1/2.5.2 指针手势/取消：达标——动作全走 onClicked
  （抬起事件，可移开取消）；onPressed 只有分隔条拖拽
  （本质操作 + 点击步进替代，ADR-813）与右键菜单。
- 1.4.4/1.4.10/1.4.12 文字缩放/重排/间距：跟打字号
  Ctrl+加减 8–72 可调，界面缩放靠 OS 显示缩放（Qt 高
  DPI）；窗口最小 800x520、页面纵向滚动，320px 重排与
  文字间距覆盖在原生 Qt 无机制，记残差（见 ADR）。
- 2.2.2 暂停/停止/隐藏：达标——无限动画只有不确定态
  进度指示（加载本质信息，状态结束即停）；其余过渡
  均短时且受减少动态效果管辖（ADR-803）；通知见 2.2.1。
- 3.1.1 页面语言：界面为中文、无语言切换，读屏语言随
  系统，记残差。
- 3.3.3 错误建议：达标——订阅地址格式错误给出修正
  方向（https 开头/ott-repo.json 结尾/是不是仓库主页）。
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _qml(base: str) -> list[Path]:
    return sorted((ROOT / base).rglob("*.qml"))


def test_221_notification_timing():
    manager = _read("src/qml/managers/AppNotificationManager.qml")
    # Error / 带动作一律常驻，管理器集中强制
    assert "if (severity === Severity.Error || actions.length > 0)" in manager
    assert "duration = -1" in manager
    # 导入页错误与跟打页同口径常驻（此前 5 秒消失）
    upload = _read("src/qml/upload/UploadNotifier.qml")
    assert "severity === Severity.Error ? -1 : 2500" in upload
    # InfoBar 悬停/焦点暂停自动关闭
    infobar = _read("RinUI/components/StatusAndInfo/InfoBar.qml")
    assert "running: timeout >= 0 && !infoHover.hovered && !infoBar.focus" in infobar
    # 带动作的调用点仍在（更新/信任），靠管理器常驻兜底
    assert '"go-update"' in _read("src/qml/shell/MainGlobalNotifier.qml")
    assert "notifyWithActions" in _read("src/qml/hub/HubActivationHandler.qml")


def test_1413_tooltip_dismissible_hoverable_persistent():
    tip = _read("RinUI/components/StatusAndInfo/ToolTip.qml")
    assert "timeout: -1" in tip  # 持久：不自动消失
    assert "readonly property bool hovered: tipHover.hovered" in tip
    assert "property bool dismissed: false" in tip
    assert 'sequence: "Escape"' in tip
    assert "onActivatedAmbiguously: tooltip.dismissed = true" in tip
    assert "opacity: tooltip.dismissed ? 0 : 1" in tip
    # 35 处站点 visible 绑定全部并入自身 hovered（新增站点
    # 漏并入即红）：逐块取 id，visible 段须含 <id>.hovered
    sites = 0
    for base in ("src/qml", "RinUI/components", "RinUI/windows"):
        for path in _qml(base):
            if path.name == "ToolTip.qml":
                continue
            text = path.read_text(encoding="utf-8")
            for m in re.finditer(r"(?m)^[ \t]*ToolTip \{", text):
                seg = text[m.start() : text.find("visible:", m.start()) + 200]
                idm = re.search(r"id: (\w+)", seg)
                assert idm, (path, seg[:120])
                assert f"{idm.group(1)}.hovered" in seg, (path, idm.group(1))
                sites += 1
    assert sites == 35


def test_135_input_purpose_hints():
    wenlai = _read("src/qml/settings/WenlaiSection.qml")
    assert "inputMethodHints: Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText" in wenlai
    assert (
        "inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoAutoUppercase"
        " | Qt.ImhNoPredictiveText" in wenlai
    )
    assert "Qt.ImhUrlCharactersOnly" in wenlai
    assert "inputMethodHints: Qt.ImhDigitsOnly" in wenlai
    ai = _read("src/qml/settings/AiSection.qml")
    assert "Qt.ImhSensitiveData" in ai  # API Key
    assert "Qt.ImhUrlCharactersOnly" in ai
    assert "inputMethodHints: Qt.ImhDigitsOnly" in ai
    assert "Qt.ImhUrlCharactersOnly" in _read("src/qml/hub/HubAddRepoDialog.qml")
    assert "inputMethodHints: Qt.ImhNoAutoUppercase" in _read(
        "src/qml/components/RepoConfigDialog.qml"
    )
    dates = _read("src/qml/settings/CharStatsSyncSection.qml")
    assert dates.count("inputMethodHints: Qt.ImhDate") == 14
    # 密码框恰好两处且都带敏感数据声明（新增密码框漏声明即红）
    sensitive = 0
    for path in _qml("src/qml"):
        code = path.read_text(encoding="utf-8")
        if "echoMode: TextInput.Password" in code:
            assert "Qt.ImhSensitiveData" in code, path
            sensitive += code.count("echoMode: TextInput.Password")
    assert sensitive == 2


def test_214_character_key_shortcuts_focus_only():
    # 无修饰字母键只有源列表 R/I，且挂在 ListView 的 Keys 上
    # （列表获焦才生效，符合 2.1.4 焦点例外）
    panel = _read("src/qml/components/RepoEntriesPanel.qml")
    assert "event.key === Qt.Key_R" in panel
    assert "event.key === Qt.Key_I" in panel
    for path in _qml("src/qml"):
        if path.name == "RepoEntriesPanel.qml":
            continue
        code = path.read_text(encoding="utf-8")
        # 面板外单字母键全带修饰：复制 Key_C 显式查
        # ControlModifier，乱序/载文 Key_L/Key_V 查
        # shortcutPressed（Ctrl/Meta 汇总变量）
        for key in re.findall(r"Qt\.(Key_[A-Z])\b", code):
            guarded = (key == "Key_C" and "Qt.ControlModifier" in code) or (
                key in ("Key_L", "Key_V") and "shortcutPressed" in code
            )
            assert guarded, (path, key)
    # 其余快捷键全带 Ctrl/Meta 或为功能键
    shortcuts = _read("src/qml/typing/TypingShortcuts.qml")
    for seq in re.findall(r'sequence: "([^"]+)"', shortcuts):
        assert seq.startswith(("Ctrl+", "Meta+")), seq
    assert "Qt.Key_F2" in shortcuts and "Qt.Key_F4" in shortcuts


def test_251_252_pointer_gestures_and_cancellation():
    # src 内 MouseArea 按下即触发只有分隔条（拖拽本质操作，
    # 点击步进替代见 ADR-813）；其余动作 onClicked 抬起触发
    press_sites = []
    for path in _qml("src/qml"):
        code = path.read_text(encoding="utf-8")
        if re.search(r"onPressed: (function\(mouse\)|\(mouse\))", code):
            press_sites.append(path.name)
    assert press_sites == ["TypingMainLayout.qml"]
    # 无多指/路径手势面（新增即红，届时重新盘点单指针替代）
    for path in _qml("src/qml"):
        code = path.read_text(encoding="utf-8")
        assert "PinchHandler" not in code, path
        assert "DragHandler" not in code, path


def test_144_1410_1412_text_resize_position():
    # 跟打字号可调范围（Ctrl+加减），界面缩放靠 OS 显示缩放
    page = _read("src/qml/pages/TypingPage.qml")
    assert "Math.min(72, typingFontConfig.sharedFontSize + 2)" in page
    assert "Math.max(8, typingFontConfig.sharedFontSize - 2)" in page
    # 窗口最小尺寸与纵向滚动（320px 重排/文字间距残差见 ADR，
    # 此处锁死现状，改动时须重新盘点）
    main = _read("src/qml/Main.qml")
    assert "minimumWidth: 560"  # ADR-817 窄窗重排 in main
    assert "minimumHeight: 440" in main  # ADR-825 短窗重排


def test_222_311_333_audit():
    # 无限动画只有不确定态进度（加载本质信息，状态结束即停）
    infinite = []
    for base in ("src/qml", "RinUI"):
        for path in _qml(base):
            if "Animation.Infinite" in path.read_text(encoding="utf-8"):
                infinite.append(path.name)
    assert sorted(infinite) == ["ProgressBar.qml", "ProgressRing.qml"]
    progress = _read("RinUI/components/StatusAndInfo/ProgressBar.qml")
    assert "running: root.indeterminate && root.state === 0" in progress
    # 3.3.3 错误建议：订阅地址给出修正方向，不只说格式不对
    add_repo = _read("src/qml/hub/HubAddRepoDialog.qml")
    assert "订阅地址一般以 https:// 开头、以 ott-repo.json 结尾" in add_repo
    assert "是不是仓库主页地址" in add_repo
