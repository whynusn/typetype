"""全部页面根级具名函数清零（Phase 4-part46）。

无需 Qt 的静态接口交叉检查：Phase 4-part45 让载文中心页具名函数
清零后，全仓仅剩上传页 clearForm 与薄弱字页 reloadWeakChars 两个
根级具名函数；本轮二者一并收口，全部页面（含 Main.qml）根级具名
函数清零，Phase 4 的页面层组件化至此全部收口。

口径（与 part45 一致）：「根级具名函数」指直接挂在页面根下的
`    function <name>(`（4 空格缩进）；Connections 内的信号处理器
（如薄弱字页的 `function onTypingEnded()`，8 空格缩进）与匿名回调
（如跟打页 `Keys.onPressed: function (event)`）是信号接线，不是页面
函数，不计入。

关键语义（逐字保留原页面实现）：
- 上传页：clearForm 只是标题 / 内容 / 文件路径三赋值、无分支，
  清表单组件若写兄弟卡片别名与页面属性会违反「组件不直写页面
  属性」约定（见 ADR-116 同类取舍），故删除薄转发、三处调用点
  （激活 / 取消 / 上传成功）直写三赋值，接受重复；
- 薄弱字页：reloadWeakChars 有权重选择与桥接守卫的真实逻辑，
  整体迁入 weakchars/WeakCharsReloader.qml，页面只做实例化、
  输入供给（桥接 / 排序方式 / 权重对象均以绑定供给，调用时现取）
  与四处调用点改调组件方法；
- 分发瘦身（Nuitka 打包体积）与本轮无关，留待后轮（见 ADR-117
  后续）。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖（本轮新增 1 个组件文件，冒烟目标数
95 → 96）。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PAGES_DIR = REPO_ROOT / "src/qml/pages"
MAIN = REPO_ROOT / "src/qml/Main.qml"
WEAK_DIR = REPO_ROOT / "src/qml/weakchars"
UPLOAD_PAGE = PAGES_DIR / "UploadTextPage.qml"
WEAK_PAGE = PAGES_DIR / "WeakCharsPage.qml"
RELOADER = WEAK_DIR / "WeakCharsReloader.qml"
QMLDIR = WEAK_DIR / "qmldir"

PAGE_FILES = sorted(PAGES_DIR.glob("*.qml")) + [MAIN]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _root_named_functions(code: str) -> list[str]:
    """直接挂在页面根下的具名函数声明行（4 空格缩进）。"""
    return [
        line.strip()
        for line in code.splitlines()
        if re.match(r"^    function [A-Za-z_]", line)
    ]


def test_all_pages_and_main_have_no_root_named_functions():
    for page in PAGE_FILES:
        assert _root_named_functions(_code(_read(page))) == [], (
            f"{page.name} still defines root-level named functions: "
            f"{_root_named_functions(_code(_read(page)))}"
        )


def test_upload_page_clears_inline_at_three_sites():
    code = _code(_read(UPLOAD_PAGE))
    assert "function clearForm()" not in code
    assert "clearForm(" not in code
    # 三处调用点（激活 / 取消 / 上传成功）各直写三赋值。
    assert code.count('titleCard.titleText = ""') == 3
    assert code.count('contentArea.contentText = ""') == 3
    assert code.count('uploadPage.filePath = ""') == 3


def test_weakchars_reloader_holds_reload_body():
    code = _code(_read(RELOADER))
    assert "Item {" in code
    assert "id: root" in code
    assert "property var bridge: null" in code
    assert 'property string sortBy: "error_rate"' in code
    assert "property var sortWeights" in code
    assert "function reload() {" in code
    # ADR-725：桥接方法须为 function、sortBy 只认三档、权重只认对象。
    assert 'if (bridge && typeof bridge.loadWeakChars === "function") {' in code
    assert 'var w = cleanSortBy === "weighted"' in code
    assert "bridge.loadWeakChars(10, cleanSortBy, w);" in code
    qmldir = _read(QMLDIR)
    assert "module weakchars" in qmldir
    assert re.search(
        r"^WeakCharsReloader 254\.0 WeakCharsReloader\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for WeakCharsReloader"


def test_weakchars_page_only_wires_reloader():
    code = _code(_read(WEAK_PAGE))
    assert "WeakCharsReloader {" in code
    assert "id: weakCharsReloader" in code
    assert "bridge: appBridge" in code
    assert "sortBy: weakCharsPage.sortBy" in code
    assert "sortWeights: weakCharsPage.sortWeights" in code
    # 四处调用点：排序切换 / 权重变化 / 打字结束 / 页面激活。
    assert code.count("weakCharsReloader.reload()") == 4
    assert "function reloadWeakChars()" not in code
    assert "loadWeakChars(10" not in code


def test_reloader_does_not_touch_page_objects():
    code = _code(_read(RELOADER))
    for forbidden in (
        "appBridge",
        "weakCharsPage",
        "weakCharsModel",
        "sortModeModel",
        "errorRateWeight",
        "titleCard",
        "contentArea",
    ):
        assert forbidden not in code, f"reloader must not reference {forbidden}"
