"""ADR-794：输入控件无障碍名收口（Accessible.name 取可见标签）。

探针实证（QAccessible 激活后查 Name）：TextField/TextArea 的
placeholder 只进 Description、Name 为空；SpinBox Name/Value
全空；ComboBox Name 只有当前选项值、无字段标签；ProgressBar
Name 为空。src 共 96 个输入控件，此前只有 6 个开关（ADR-450）
与 4 个带 text 的 CheckBox 有读屏名。本 ADR 给其余 87 处补
Accessible.name（取相邻可见标签，起止日期/同名卡片带前缀
区分，列表行开关带所属名），两个同名「开启」CheckBox 覆盖
为所属功能名；RinUI SpinBox 增减钮、TextField 清除钮同补
（LOCAL_MODIFICATIONS 14）。唯一例外：ScoreTextSection 锁定
开启的 disabled 开关沿 ADR-450 决定不命名（Tab 跳过）。
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/qml"
CTRL = re.compile(
    r"^(\s*)(?:QQC\.)?"
    r"(TextField|TextArea|SpinBox|ComboBox|CheckBox|Switch|Slider|ProgressBar)"
    r"\s*\{\s*$"
)
# ADR-450 既定例外：锁定开启、disabled、Tab 跳过的开关
EXCEPTIONS = {("src/qml/settings/ScoreTextSection.qml", "Switch")}


def _blocks(path: Path):
    lines = path.read_text(encoding="utf-8").split("\n")
    for i, line in enumerate(lines):
        m = CTRL.match(line)
        if not m:
            continue
        depth = 0
        body = []
        for j in range(i, len(lines)):
            depth += lines[j].count("{") - lines[j].count("}")
            body.append(lines[j])
            if j > i and depth <= 0:
                break
        yield m.group(2), i + 1, "\n".join(body)


def test_every_src_input_control_has_accessible_name():
    total = named = 0
    unnamed = []
    for path in sorted(SRC.rglob("*.qml")):
        rel = path.relative_to(ROOT).as_posix()
        for kind, lineno, body in _blocks(path):
            total += 1
            has_name = "Accessible.name:" in body
            # 带 text 的 CheckBox/Switch 读屏名自动取 text（探针实证）
            has_text_label = kind in ("CheckBox", "Switch") and re.search(
                r"^\s*text:\s*\S", body, re.M
            )
            if has_name or has_text_label:
                named += 1
            elif (rel, kind) in EXCEPTIONS and "enabled: false" in body:
                pass
            else:
                unnamed.append(f"{rel}:{lineno} {kind}")
    # ADR-803 新增「减少动态效果」开关（带 Accessible.name）：96→97
    # ADR-815 新增「界面文字大小」下拉（带 Accessible.name）：97→98
    assert total == 98, total
    assert named == 97, named
    assert unnamed == [], unnamed


def test_dynamic_names_distinguish_instances():
    # 列表行/多实例控件的名字带所属对象，读屏下可区分
    subs = (SRC / "components/SubscriptionsDialog.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("启用订阅 %1")' in subs
    card = (SRC / "weakchars/WeakCharsCharCard.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("%1 错误率").arg(ch)' in card
    panel = (SRC / "typing/TextSourceListPanel.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("搜索%1").arg(root.title)' in panel
    devices = (SRC / "settings/KeyboardDevicesSection.qml").read_text(encoding="utf-8")
    assert "Accessible.name: devDlgDelegate.devName" in devices


def test_same_named_checkboxes_disambiguated():
    # 两个 text 同为「开启」的 CheckBox 覆盖为所属功能名
    criteria = (SRC / "typing/SliceCriteriaPanel.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("自动推进")' in criteria
    settings = (SRC / "typing/SliceSettingsPanel.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("分片设置")' in settings


def test_rinui_spinbox_and_textfield_buttons_named():
    spin = (ROOT / "RinUI/components/Text/SpinBox.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("增加")' in spin
    assert 'Accessible.name: qsTr("减少")' in spin
    field = (ROOT / "RinUI/components/Text/TextField.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("清除")' in field
