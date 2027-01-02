"""趋势图 hasData 语义测试（ADR-628）。

ADR-627 的已知局限：网关四路趋势（hour/day/week/month）恒返回定长
零填列表（无记录的桶 sessions 为 0），旧的
`hasData: displayData && displayData.length > 0` 在真实数据路径下
恒真，EmptyState「暂无趋势数据」永不出现。本轮把 hasData 改为
“区间内有场次”（任一桶 sessions > 0），让空态在无历史时真正出现。

本文件只做静态契约断言（QML 源码级）：新定义必须逐桶检查 sessions，
旧的长度判据必须消失，图表区与空态的可见绑定必须仍挂 hasData 上。
行为侧由两处覆盖：网关零填契约见
tests/test_typing_history_gateway.py（空历史四路全桶 sessions 为 0、
有记录的桶 sessions > 0）；端到端见 ui_probe 场景
app_profile_trend_empty_state（新鲜沙箱空态可见、打满一段后空态消失）。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPONENT = REPO_ROOT / "src/qml/profile/ProfileTrendChart.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_has_data_checks_sessions_not_list_length():
    code = _code(_read(COMPONENT))
    assert "property bool hasData" in code
    # 旧判据必须消失：列表非空不等于有数据。
    assert "hasData: displayData && displayData.length > 0" not in code
    # 新判据：逐桶检查 sessions，任一桶有场次即有数据。
    assert "if (data[i] && Number(data[i].sessions) > 0)" in code
    assert "return true" in code
    assert "return false" in code


def test_empty_state_and_chart_still_bind_to_has_data():
    code = _code(_read(COMPONENT))
    # 图表区与横轴标签只在有数据时可见。
    assert code.count("visible: trendChart.hasData") == 2
    # 空态只在无数据时可见；文案仍是 ADR-627 收口后的短句。
    assert "visible: !parent.hasData" in code
    assert 'qsTr("暂无趋势数据")' in code
    assert "暂无趋势数据，多打几局后自动生成" not in code


def test_has_data_survives_missing_or_invalid_sessions():
    # sessions 缺失 / 非法时 Number() 得 NaN，> 0 为假，按无数据处理——
    # 断言守卫形态在位：先判桶存在、再 Number() 转换，不直接读数值比较。
    code = _code(_read(COMPONENT))
    assert "data[i] && Number(data[i].sessions) > 0" in code
    assert "displayData || []" in code
