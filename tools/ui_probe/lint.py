"""QML 静态规则：补 qmllint 抓不到的那一类缺陷（ADR-015 背景 2）。

`qmllint` 只做类型解析，抓不到**语义正确但作用域错**的写法。已实测的三类：

1. RinaUI 模块外的未解析类型（`ItemDelegate is not a type`）——由运行时冒烟兜住。
2. **在 ``Connections`` 的信号处理器里引用 ``Window.window``**：Connections
   不是 Item，附加属性无从解析，Qt 会在**每次信号分发**时报一次警告。
   静态看完全合法，只有真机跑一轮交互才显形（实测一轮打字刷 900+ 条）。

   本模块做第 2 类的静态拦截——便宜、确定、能在提交前就拦下。
3. **信号处理函数里引用未声明的信号参数**：Qt 6 废弃了处理函数里的隐式
   参数注入（`Parameter "x" is not declared. Injection of parameters into
   signal handlers is deprecated`），运行时每次信号分发报一次警告，场景
   噪声门禁因此长期飘红。正确写法是 `onX: function(p1, p2) { ... }`
   或 `onX: (p1, p2) => { ... }`（ADR-466 收口，48 处 + 1 处 undefined
   赋 bool）。`Connections` 块内已统一用 `function onX(p) {}` 方法定义，
   不受此规则影响。
"""

from __future__ import annotations

import re
from pathlib import Path

# 块头：`Connections {` / `QQC.Connections {` / `Rin.Connections {`
_BLOCK_HEAD = re.compile(r"^\s*([A-Za-z_][\w.]*)\s*\{")
# 块头：`Connections {` 后接属性（`Connections { target: x }`）
_IDENTIFIER = re.compile(r"[\w.]+")

# 只有 Item 派生的类型才能解析 Window.* 附加属性
_ITEM_ONLY_ATTACHED = ("Window.window", "Window.active", "Window.visibility")

# 这些类型不是 Item，其内部作用域取不到 Window 附加属性
_NON_ITEM_SCOPES = ("Connections",)


def _strip_comment(line: str) -> str:
    """去掉行注释（QML 无多行注释参与的块结构，够用）。"""
    index = line.find("//")
    return line[:index] if index >= 0 else line


def scan_window_attached_in_connections(path: Path) -> list[dict]:
    """返回 Connections 块内引用 Item 附加属性的位置。"""
    text = Path(path).read_text(encoding="utf-8")
    findings: list[dict] = []
    stack: list[str] = []  # 块类型名（按花括号深度）

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = _strip_comment(raw)
        head = _BLOCK_HEAD.match(line)
        # 逐字符维护作用域栈：同一行可能开多个块（内联处理器）
        for char in line:
            if char == "{":
                stack.append(head.group(1) if head else "")
                head = None  # 行首块头只作用于本行第一个块
            elif char == "}" and stack:
                stack.pop()

        # 栈状态取本行**处理之后**：这样 `Connections { onX: ...Window.window }`
        # 这种单行写法也能被抓到
        in_non_item_scope = any(
            scope.rsplit(".", 1)[-1] in _NON_ITEM_SCOPES for scope in stack
        )
        if not in_non_item_scope:
            continue
        for attached in _ITEM_ONLY_ATTACHED:
            if attached in line:
                findings.append(
                    {
                        "file": str(path),
                        "line": lineno,
                        "rule": "window-attached-in-connections",
                        "attached": attached,
                        "message": (
                            f"Connections 内引用 {attached}：Connections 不是 Item，"
                            f"附加属性无从解析，运行时每次信号分发都会报一次警告"
                        ),
                        "snippet": raw.strip()[:120],
                    }
                )

    return findings


def scan_tree(root: Path) -> list[dict]:
    """扫描仓库内全部 QML。"""
    findings: list[dict] = []
    for path in sorted(Path(root).glob("src/**/*.qml")):
        findings.extend(scan_window_attached_in_connections(path))
    return findings


# ---- 规则 3：信号处理函数引用未声明的信号参数（ADR-466）----

# 信号定义：`signal name(type p1, type p2, ...)`
_SIGNAL_DEF = re.compile(r"^\s*signal\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)")
# 处理函数赋值：`onXxx: { ... }` / `onXxx: expr`
_HANDLER = re.compile(r"^\s*on([A-Z][A-Za-z0-9_]*)\s*:\s*(.*)$")
# 实例块头：`TypeName {`（单行内联 `Type { onX: ... }` 仓内不存在，见 ADR-466）
_TYPE_HEAD = re.compile(r"^\s*([A-Z][A-Za-z0-9_]*)\s*\{\s*(?://.*)?$")
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# Qt 内置信号 -> 参数（只收保守的常用项；NOTIFY 型信号如 textChanged
# 本无参数，体内同名引用走的是属性，不在此表）
_QT_SIGNAL_PARAMS = {
    "Clicked": ["mouse"],
    "Pressed": ["mouse"],
    "Released": ["mouse"],
    "DoubleClicked": ["mouse"],
    "PressAndHold": ["mouse"],
    "PositionChanged": ["mouse"],
    "Wheel": ["wheel"],
    "Activated": ["index"],
    "Highlighted": ["index"],
}


def _parse_signal_defs(path: Path) -> dict[str, list[str]]:
    """文件根组件的 signal 定义：信号名 -> 参数名列表（声明顺序）。"""
    sigs: dict[str, list[str]] = {}
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        m = _SIGNAL_DEF.match(line)
        if m:
            params = []
            for part in m.group(2).split(","):
                part = part.strip()
                if part:
                    params.append(part.split()[-1])
            sigs[m.group(1)] = params
    return sigs


def _strip_block_comments(text: str) -> str:
    """去掉 /* */ 注释，内容置空格保行号。"""

    def _blank(m: re.Match) -> str:
        return "".join("\n" if c == "\n" else " " for c in m.group(0))

    return re.sub(r"/\*.*?\*/", _blank, text, flags=re.S)


def _body_words(body: str) -> set[str]:
    """处理函数体内的词（注释已剔除，避免注释提及参数名造成误报）。"""
    body = _strip_block_comments(body)
    body = "\n".join(_strip_comment(line) for line in body.splitlines())
    return set(_WORD.findall(body))


def scan_undeclared_signal_params(path: Path, type_signals: dict) -> list[dict]:
    """返回一处文件内引用了未声明信号参数的处理函数。

    type_signals：类型名 -> 该类型的 signal 定义（由调用方一次解析全树）。
    只判 `onXxx:` 属性赋值形式；已是 `function(p)` / `(p) =>` 形式的跳过；
    `Connections` 块内的方法定义（`function onXxx(p) {}`）不在此列。
    """
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    findings: list[dict] = []
    stack: list[tuple[str, int]] = []  # (类型名, 开块前深度)
    depth = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        head = _TYPE_HEAD.match(line)
        opens = line.count("{")
        closes = line.count("}")
        if head and opens:
            stack.append((head.group(1), depth))
        hm = _HANDLER.match(line)
        if hm and stack:
            sig = hm.group(1)
            rest = hm.group(2)
            declared = bool(
                re.match(r"^\s*\(.*\)\s*=>", rest)
                or re.match(r"^\s*function\s*\(", rest)
            )
            if not declared:
                if rest.strip().startswith("{"):
                    body_lines = [rest]
                    bal = rest.count("{") - rest.count("}")
                    j = i + 1
                    while bal > 0 and j < len(lines):
                        body_lines.append(lines[j])
                        bal += lines[j].count("{") - lines[j].count("}")
                        j += 1
                    body = "\n".join(body_lines)
                else:
                    body = rest
                typ = stack[-1][0]
                params = None
                if typ in type_signals:
                    params = type_signals[typ].get(sig[0].lower() + sig[1:])
                if params is None:
                    params = _QT_SIGNAL_PARAMS.get(sig, [])
                if params:
                    used = [p for p in params if p in _body_words(body)]
                    if used:
                        findings.append(
                            {
                                "file": str(path),
                                "line": i + 1,
                                "rule": "undeclared-signal-param",
                                "signal": f"on{sig}",
                                "params": used,
                                "message": (
                                    f"on{sig} 引用了未声明的信号参数 {used}："
                                    "Qt 6 已废弃隐式参数注入，改写为 "
                                    f"on{sig}: function({', '.join(used)}) {{ ... }}"
                                ),
                                "snippet": line.strip()[:120],
                            }
                        )
        depth += opens - closes
        while stack and depth <= stack[-1][1]:
            stack.pop()
        i += 1
    return findings


def scan_undeclared_signal_params_tree(root: Path) -> list[dict]:
    """扫描仓库内全部 QML 的未声明信号参数（ADR-466 静态门禁）。"""
    qml_files = sorted(Path(root).glob("src/**/*.qml"))
    type_signals = {p.stem: _parse_signal_defs(p) for p in qml_files}
    findings: list[dict] = []
    for path in qml_files:
        findings.extend(scan_undeclared_signal_params(path, type_signals))
    return findings


def count_qml_files(root: Path) -> int:
    """lint 实际扫描的 QML 文件数：0 = 没扫到东西，不能算通过（ADR-729）。"""
    return len(list(Path(root).glob("src/**/*.qml")))
