"""ADR-472：已知局限收口——ruff 全仓清零 + 测试 httpx.Client 代理 +
趋势图分组行纵向成本决议。

静态契约测试（不启动 Qt）：收口三处遗留——
- ADR-458 注：全仓 `ruff check` 4 处 E402 + `ruff format` 漂移
  （本轮起全仓清零：两处中段导入上移顶层、一处示例脚本加 noqa、
  两文件按 ruff format 归一）；
- ADR-460 遗留：测试文件里 5 处裸 `httpx.Client()`（与生产侧同款
  `trust_env=False`，畸形代理环境不再杀死 Client 构造）；
- ADR-469 遗留：趋势图分组行多占约 40px 纵向高度（实测：分组行
  32px + 间距 8px；卡片总高 292 = 16×2 padding + 标题行 32 +
  间距 8 + 分组行 32 + 间距 8 + 图表 180；1024px 与 1280px 同高）。

决议（写进 ADR-472，探针实测为准）：
- 分组行保留：五组一眼可见（R1），改下拉违背 R1（ADR-469 已否决）；
  图表 180px 是内容本身，缩它等于拿内容换 chrome（违背 R3）；
  40px 是 ADR-469 方案 A 已接受的代价，不再追。
- 图表高 180 与 ColumnLayout 间距 __sm（8）由本文件锁死：改任一
  数值即改卡片总高，须另开 ADR 重新决议，不得静默漂移。

契约：
- ott_federation_provider.py：`from ..ott_sdk.federation import`
  只出现一次，且在第一个 `class` 定义之前（顶层导入块内）；
- ott_rule_interpreter.py：`from .ott_dsl import` 与
  `from .regex_worker import` 都在 `_json_depth_exceeds = ` 赋值之前
  （顶层导入块内，不再是中段导入）；
- docs/examples/ott-sdk-mini-client/main.py：hub_client 导入行带
  `# noqa: E402`（sys.path 须先插 REPO_ROOT，无法上移）；
- tests/test_builtin_default_source.py（3 处）与
  tests/test_ott_rule_interpreter.py（2 处）的每个 `httpx.Client(`
  调用都带 `trust_env=False`，全仓测试内不再有裸 Client；
- ProfileTrendChart.qml：趋势图 `Layout.preferredHeight: 180`，
  ColumnLayout `spacing: __sm`（分组行结构本身仍由 test_adr469 锁死）。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

FEDERATION_PROVIDER = REPO_ROOT / "src/backend/integration/ott_federation_provider.py"
RULE_INTERPRETER = REPO_ROOT / "src/backend/integration/ott_rule_interpreter.py"
MINI_CLIENT = REPO_ROOT / "docs/examples/ott-sdk-mini-client/main.py"
BUILTIN_TEST = REPO_ROOT / "tests/test_builtin_default_source.py"
RULE_TEST = REPO_ROOT / "tests/test_ott_rule_interpreter.py"
TREND_CHART = REPO_ROOT / "src/qml/profile/ProfileTrendChart.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _line_no(source: str, needle: str) -> int:
    return source[: source.index(needle)].count("\n") + 1


def test_federation_import_at_top() -> None:
    source = _read(FEDERATION_PROVIDER)
    first_class = re.search(r"^class ", source, flags=re.MULTILINE)
    assert first_class is not None
    class_line = source[: first_class.start()].count("\n") + 1
    occurrences = [
        m.start() for m in re.finditer(r"from \.\.ott_sdk\.federation import", source)
    ]
    assert len(occurrences) >= 1, "federation 导入应至少出现一次"
    for start in occurrences:
        import_line = source[:start].count("\n") + 1
        assert import_line < class_line, (
            f"federation 导入须在顶层导入块内（行 {import_line}，首个 class 在行 {class_line}）"
        )
    # 本轮上移的那一组（脚本声明提取薄转发）须在顶层，不在中段。
    moved_start = source.index("declared_refresh_policy")
    import_start = source.rfind("from ..ott_sdk.federation import", 0, moved_start)
    assert import_start != -1
    moved_line = source[:import_start].count("\n") + 1
    assert moved_line < class_line, (
        f"declared_* 薄转发导入须在顶层导入块内（行 {moved_line}，首个 class 在行 {class_line}）"
    )


def test_rule_interpreter_imports_at_top() -> None:
    source = _read(RULE_INTERPRETER)
    alias_line = _line_no(source, "_json_depth_exceeds = json_depth_exceeds")
    for needle in ("from .ott_dsl import", "from .regex_worker import"):
        assert source.count(needle) == 1, f"{needle} 应只出现一次"
        assert _line_no(source, needle) < alias_line, (
            f"{needle} 须在顶层导入块内（兼容别名赋值在行 {alias_line}）"
        )


def test_mini_client_import_has_noqa() -> None:
    source = _read(MINI_CLIENT)
    assert source.count("from src.backend.ott_sdk.hub_client import") == 1
    line = next(
        line
        for line in source.splitlines()
        if "from src.backend.ott_sdk.hub_client import" in line
    )
    assert "# noqa: E402" in line, (
        "示例脚本导入须带 noqa: E402（sys.path 须先插 REPO_ROOT）"
    )


def _client_calls_with_trust_env(path: Path, expected: int) -> None:
    source = _read(path)
    calls = re.findall(r"httpx\.Client\((.*?)\)", source, flags=re.DOTALL)
    assert len(calls) == expected, (
        f"{path.name} 应有 {expected} 处 httpx.Client 调用，实测 {len(calls)}"
    )
    for call in calls:
        assert "trust_env=False" in call, (
            f"{path.name} 有裸 httpx.Client 调用：{call!r}"
        )


def test_builtin_test_clients_ignore_env_proxy() -> None:
    _client_calls_with_trust_env(BUILTIN_TEST, 3)


def test_rule_interpreter_test_clients_ignore_env_proxy() -> None:
    _client_calls_with_trust_env(RULE_TEST, 2)


def test_trend_chart_accepted_geometry() -> None:
    source = _read(TREND_CHART)
    assert "Layout.preferredHeight: 180" in source, (
        "趋势图高须为 180（ADR-472 已接受几何：改它即改卡片总高，须另开 ADR）"
    )
    column = source[source.index("ColumnLayout {") :]
    assert "spacing: __sm" in column.split("RowLayout {", 1)[0], (
        "ColumnLayout 间距须为 __sm（8；ADR-472 已接受几何）"
    )
