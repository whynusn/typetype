"""ADR-725 C 组：QML settings 直达面形状收口静态守卫。

探针实证：各 Daily 图表 Infinity/巨数毒化轴与坐标、hasRecord
假 bool 伪造有记录补 0、入口字符串逐字拆伪造整图、_format*
null 元素裸崩、syncing 锁崩后卡死、Number() 异形强转、巨数组
冻结、parseInt 部分解析、count 字符串拼接/id 永不匹配、原型键
返回对象、Update status 非 string 崩/percent 不钳/available
假 bool 误报。

口径：bool 只认真 bool、校验在写状态前、失败不写、合法 typed
payload 行为保留、不改可见文案、入口清洗/早退优先。QML 无单测
运行时，沿既有 QML 静态契约测试口径断言守卫形状存在、旧裸读
形状消失（运行时毒化探针另行实测，不入仓）。
"""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / "src" / "qml" / "settings"


def _read(name: str) -> str:
    return (SETTINGS / name).read_text(encoding="utf-8")


TREND = _read("DailyTrendChart.qml")
TREND_METRIC = _read("DailyTrendMetricChart.qml")
RANKING = _read("DailyRankingBarChart.qml")
DELTA = _read("DailyRangeComparisonDeltaChart.qml")
HISTORY = _read("DailyCharHistoryChart.qml")
HISTORY_METRIC = _read("DailyCharHistoryMetricChart.qml")
HISTORY_RANGE = _read("DailyCharHistoryRangeChart.qml")
HISTORY_CORRECT = _read("DailyCharHistoryCorrectCountChart.qml")
HISTORY_ERROR = _read("DailyCharHistoryErrorCountChart.qml")
HISTORY_TOTAL = _read("DailyCharHistoryTotalTimeChart.qml")
CHAR_STATS = _read("CharStatsSyncSection.qml")
AI = _read("AiSection.qml")
WENLAI = _read("WenlaiSection.qml")
ZITI = _read("ZitiSection.qml")
APPEARANCE = _read("AppearanceSection.qml")
KEYBOARD = _read("KeyboardDevicesSection.qml")
UPDATE = _read("UpdateSection.qml")
TYPING = _read("TypingSection.qml")
NETWORK = _read("NetworkSection.qml")
SCORE = _read("ScoreTextSection.qml")
FONT_DIALOG = _read("FontManagerDialog.qml")

CHARTS = [
    TREND,
    TREND_METRIC,
    RANKING,
    DELTA,
    HISTORY,
    HISTORY_METRIC,
    HISTORY_RANGE,
    HISTORY_CORRECT,
    HISTORY_ERROR,
    HISTORY_TOTAL,
]
HISTORY_CHARTS = [
    HISTORY,
    HISTORY_METRIC,
    HISTORY_RANGE,
    HISTORY_CORRECT,
    HISTORY_ERROR,
    HISTORY_TOTAL,
]

# (源码, 必须存在的守卫形状) —— 每条即一个断言点。
GUARDS = [
    # 1/2/7 统一有限数判：只认 number / 严格数字串，Inf/bool/数组/十六进制不强转
    *[(c, "return Number.isFinite(value) ? value : NaN") for c in CHARTS],
    *[(c, r"/^-?\d+(\.\d+)?([eE][+-]?\d+)?$/.test(value)") for c in CHARTS],
    *[(c, "function _boundedValue(value, minValue, maxValue)") for c in CHARTS],
    # 4/8 入口 Array.isArray 收口 + slice 上限
    (TREND, "property var displayDays: _cleanSlots(trendDays, 366)"),
    (TREND_METRIC, "property var displayDays: _cleanSlots(trendDays, 366)"),
    (RANKING, "var entries = _cleanSlots(value, 500)"),
    (DELTA, "var improved = _cleanSlots(improvedEntries, 500)"),
    (DELTA, "var worsened = _cleanSlots(worsenedEntries, 500)"),
    *[
        (c, "property var displaySeries: _cleanSlots(historySeries, 366)")
        for c in HISTORY_CHARTS
    ],
    *[(c, "Array.isArray(value)") for c in CHARTS],
    # 1/2/6 量纲 clamp + 非法点不 append（断段不补 0）
    (TREND, "_boundedValue(d.total_keystrokes, 0, 1000000000)"),
    (TREND, "if (Number.isFinite(keys)) keystrokeSeries.append(i, keys)"),
    (TREND, "if (Number.isFinite(errors)) errorSeries.append(i, errors)"),
    (TREND_METRIC, 'if (metricField === "error_rate") return 100'),
    (TREND_METRIC, 'metricField === "error_rate" ? Math.min(100,'),
    (TREND_METRIC, "if (Number.isFinite(value)) metricSeries.append(i, value)"),
    (RANKING, 'metricField === "errorRate" ? Math.min(100,'),
    (DELTA, "_boundedValue(e.deltaErrorRate, -100, 100)"),
    (DELTA, "_boundedValue(e.baseErrorRate, 0, 100)"),
    (DELTA, "property real axisMax: Math.min(115,"),
    (HISTORY, "_boundedValue(item.errorRate, 0, 100)"),
    (HISTORY_ERROR, "_boundedValue(item.errorCharCount, 0, 1000000000)"),
    (HISTORY_TOTAL, "_boundedValue(item.totalMs, 0, 1000000000000)"),
    (
        HISTORY_RANGE,
        "return _isEntry(item) ? _boundedValue(item[field], 0, 1000000000000) : NaN",
    ),
    (HISTORY_CORRECT, "return Math.max(0, total - errors)"),
    # 3 hasRecord 只认真 bool + 值合法才算有记录
    *[
        (c, "item.hasRecord === true && Number.isFinite(_pointValue(item))")
        for c in HISTORY_CHARTS
    ],
    *[(c, "if (_isRecordedPoint(series[i]))") for c in HISTORY_CHARTS],
    (HISTORY_RANGE, "if (!_isEntry(item) || item.hasRecord !== true)"),
    (CHAR_STATS, "if (d.hasRecord !== true)"),
    (CHAR_STATS, "if (fullFingerprint !== true)"),
    # 9 Ranking 标签/柱/轴共用清洗数组
    (RANKING, "function _cleanRankingEntries(value)"),
    (RANKING, "return _cleanRankingEntries(rankingEntries)"),
    (RANKING, 'typeof entries[i].ch === "string" ? entries[i].ch : ""'),
    (RANKING, "if (Number.isFinite(v)) vals.push(v)"),
    # 10 formatDayLabel 日期形状校验
    *[
        (c, r"!/^\d{4}-\d{2}-\d{2}/.test(item.day)")
        for c in [TREND, TREND_METRIC, *HISTORY_CHARTS]
    ],
    *[
        (c, 'typeof item.day !== "string"')
        for c in [TREND, TREND_METRIC, *HISTORY_CHARTS]
    ],
    # 5 CharStats：_format* 清洗 + data 入口早退 + bool 真值
    (CHAR_STATS, "function _cleanEntries(value, limit)"),
    (CHAR_STATS, "var cleaned = _cleanEntries(entries, 500)"),
    (CHAR_STATS, "var cleaned = _cleanEntries(series, 366)"),
    (CHAR_STATS, "var cleaned = _cleanEntries(entries, 1000)"),
    (CHAR_STATS, "var cleaned = _cleanEntries(days, 366)"),
    (CHAR_STATS, "if (!_isEntry(data)) return"),
    (CHAR_STATS, "data.dry_run === true"),
    (CHAR_STATS, "data.recorded === true"),
    (CHAR_STATS, "data.ledger_supported !== true"),
    (CHAR_STATS, "data.receipt_supported !== true"),
    (CHAR_STATS, "data.already_imported === true"),
    (CHAR_STATS, "data.daily_repository !== true"),
    (CHAR_STATS, "_cleanTextList(data.deleted_chars, 10000)"),
    (CHAR_STATS, "dailyTrendDays = _cleanEntries(data.days, 366)"),
    (CHAR_STATS, "dailyCharHistorySeries = _cleanEntries(data.series, 366)"),
    (CHAR_STATS, "var totals = _isEntry(data.totals) ? data.totals : {}"),
    (CHAR_STATS, "_rateDisplay(totals.error_rate)"),
    (CHAR_STATS, "_signedDisplay(delta.error_rate_pp, 100)"),
    # 5/12 Wenlai/Ziti/Appearance：先清洗、count/id 归一、锁 finally 复位
    (WENLAI, "var cleaned = _cleanEntries(items, 500)"),
    (WENLAI, "totalCount += _countValue(cleaned[i].count)"),
    (WENLAI, "idValue: _countValue(cleaned[k].id)"),
    (WENLAI, "} finally {\n            syncingWenlaiControls = false"),
    (WENLAI, "success === true"),
    (ZITI, "var count = _countValue(cleaned[i].entryCount)"),
    (ZITI, "} finally {\n            syncingZitiControls = false"),
    (ZITI, "zitiEnabledSwitch.checked = appBridge.zitiEnabled === true"),
    (APPEARANCE, "var cleaned = _cleanEntries(fonts, 500);"),
    (APPEARANCE, "var bundled = f.isBundled === true;"),
    (APPEARANCE, "if (success === true)"),
    (AI, "} finally {\n                syncingAiControls = false"),
    # 11 parseInt 全串 + 上限 + 非法回显原值
    (AI, r"var value = /^\d+$/.test(text) ? parseInt(text, 10) : NaN"),
    (AI, "value >= 50 && value <= 100000"),
    (AI, "aiMaxCharsField.text = String(appBridge.aiMaxChars)"),
    (WENLAI, r"var parsed = /^\d+$/.test(lengthText) ? parseInt(lengthText, 10) : NaN"),
    (WENLAI, "parsed <= 1000000"),
    (WENLAI, "lengthValue = _countValue(appBridge.wenlaiLength)"),
    # 13 Keyboard：原型键 / Array.isArray 清洗 / active 真 bool / 锁 finally
    (KEYBOARD, "Object.prototype.hasOwnProperty.call(labels, type)"),
    (KEYBOARD, 'if (typeof type !== "string")'),
    (
        KEYBOARD,
        "var devices = _cleanEntries(appBridge.listAvailableInputDevices(), 500)",
    ),
    (KEYBOARD, "active: devices[i].active === true"),
    (KEYBOARD, "selected: devices[i].selected === true"),
    (KEYBOARD, "} finally {\n            _populatingDeviceList = false"),
    (KEYBOARD, "property bool devActive: model.active === true"),
    # 14 Update：status string / percent clamp / available 真 bool
    (UPDATE, 'typeof status === "string" && status.indexOf("error:") === 0'),
    (UPDATE, "updateProgress = Math.max(0, Math.min(100, Math.round(value)))"),
    (UPDATE, "var isAvailable = available === true"),
    (UPDATE, 'typeof version === "string" && version.length > 0'),
    # 其余 section：bool 真值 / 模型守卫
    (TYPING, "appBridge.chordModeEnabled === true"),
    (TYPING, "appBridge.penalizedSpeedEnabled === true"),
    (NETWORK, "appBridge.scriptsEnabled === true"),
    (SCORE, "function _scoreOptions()"),
    (SCORE, "_cleanEntries(appBridge.getScoreTextOptions(), 100)"),
    (FONT_DIALOG, "property bool fontIsBundled: model.isBundled === true"),
    (FONT_DIALOG, "(!root.fontModel || root.fontModel.count === 0)"),
]

# 旧裸读形状必须消失（每条即一个断言点）。
ABSENT = [
    (TREND, "Number(d.total_keystrokes)"),
    (TREND, "d.total_keystrokes > m"),
    (TREND_METRIC, "isNaN(v) ? 0 : v"),
    (RANKING, "vals.push(isNaN(v) ? 0 : v)"),
    (RANKING, "String(entries[i].ch)"),
    (DELTA, "Number(a.deltaErrorRate) || 0"),
    (DELTA, "Number(modelData.baseErrorRate).toFixed(1)"),
    *[(c, "series[i] && series[i].hasRecord)") for c in HISTORY_CHARTS],
    *[(c, "isNaN(value) ? 0 : value") for c in HISTORY_CHARTS],
    (HISTORY_CORRECT, "return total - errors\n"),
    (CHAR_STATS, "if (!d.hasRecord)"),
    (CHAR_STATS, "if (!fullFingerprint)"),
    (CHAR_STATS, ".arg(message)"),
    (CHAR_STATS, "data.days || []"),
    (CHAR_STATS, "data.series || []"),
    (AI, "parseInt(aiMaxCharsField.text)"),
    (WENLAI, "parseInt(lengthText)"),
    (WENLAI, "items[i].count || 0"),
    (WENLAI, "idValue: items[k].id || 0"),
    (ZITI, "items[i].entryCount || 0"),
    (APPEARANCE, "for (var i = 0; i < fonts.length; i++)"),
    (KEYBOARD, "return labels[type] || type"),
    (KEYBOARD, "active: devices[i].active || false"),
    (UPDATE, "updateProgress = percent"),
    (UPDATE, "updateAvailable = available"),
    (UPDATE, 'status && status.indexOf("error:")'),
]


@pytest.mark.parametrize("source,guard", GUARDS)
def test_guard_present(source: str, guard: str) -> None:
    assert guard in source


@pytest.mark.parametrize("source,shape", ABSENT)
def test_old_shape_absent(source: str, shape: str) -> None:
    assert shape not in source


def test_assertion_points_at_least_50() -> None:
    assert len(GUARDS) + len(ABSENT) >= 50


def test_every_chart_has_finite_guard() -> None:
    for chart in CHARTS:
        assert "Array.isArray" in chart
        assert "Number.isFinite" in chart


def test_charstats_every_data_handler_guarded() -> None:
    import re

    handlers = re.findall(r"function on\w+\(data\) \{", CHAR_STATS)
    guards = CHAR_STATS.count("if (!_isEntry(data)) return")
    assert guards >= len(handlers) >= 20
