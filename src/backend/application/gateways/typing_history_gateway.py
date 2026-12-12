"""打字历史记录业务网关。"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from typing import Any

from ...ports.typing_history_store import TypingHistoryStore
from ...utils.logger import log_warning
from ...utils.safe_numbers import (
    clamp_count,
    clamp_integral,
    clamp_metric,
    finite_float,
)


_FLOAT_RECORD_KEYS = frozenset(
    {
        "speed",
        "keyStroke",
        "codeLength",
        "accuracy",
        "correctionRate",
        "backspaceRate",
        "keyAccuracy",
        "effectiveSpeed",
        "wordTypingRate",
        "biaoDingRate",
        "slowestCharTime",
        "slowCharTotalTime",
        "firstCharTime",
        "fastestCharTime",
        "avgCorrectStreak",
        "avgWrongStreak",
        "time",
        "peakSpeed",
        "peakKeyStroke",
        "peakCodeLength",
    }
)
_INT_RECORD_KEYS = frozenset(
    {
        "wrongNum",
        "correctionCount",
        "backspaceCount",
        "biaoDingCount",
        "slowCharCount",
        "longestCorrectStreak",
        "longestWrongStreak",
        "penalizedCharCount",
        "charNum",
        "keyStrokeCount",
    }
)
_TEXT_RECORD_LIMITS = {"date": 64, "segmentNo": 64, "scoreText": 4096, "sourceKey": 512}
_KNOWN_RECORD_KEYS = frozenset(
    {
        "speed",
        "keyStroke",
        "codeLength",
        "accuracy",
        "wrongNum",
        "correctionCount",
        "correctionRate",
        "backspaceCount",
        "backspaceRate",
        "keyAccuracy",
        "effectiveSpeed",
        "wordTypingRate",
        "biaoDingCount",
        "biaoDingRate",
        "slowestCharTime",
        "slowCharCount",
        "slowCharTotalTime",
        "firstCharTime",
        "fastestCharTime",
        "longestCorrectStreak",
        "longestWrongStreak",
        "avgCorrectStreak",
        "avgWrongStreak",
        "penalizedCharCount",
        "charNum",
        "keyStrokeCount",
        "time",
        "date",
        "segmentNo",
        "scoreText",
        "sourceKey",
        "peakSpeed",
        "peakKeyStroke",
        "peakCodeLength",
        "slowChars",
    }
)


# ADR-719：保留上限与 config 值域对齐封顶（100000），毒化巨数
# 不驻留；下限 0 保留（测试/清空语义），非法回默认 2000。
_MAX_RECORDS_CAP = 100_000
_MAX_TREND_DAYS = 3660


class TypingHistoryGateway:
    """维护本地持久化的打字历史记录，并提供聚合统计。"""

    def __init__(
        self,
        store: TypingHistoryStore,
        max_records: int = 2000,
        today_provider: Callable[[], date] = date.today,
    ) -> None:
        self._store = store
        self._max_records = clamp_integral(max_records, 0, _MAX_RECORDS_CAP, 2000)
        self._today_provider = today_provider
        # ADR-682：落盘失败（磁盘满/只读目录）的记录暂存内存，
        # 读路径照常可见，下一次 append/flush 重试，不抛穿 Qt 槽、
        # 不与 totals 一边成功一边丢失。原子写失败时目标文件保持
        # 原样（ADR-656），重试不会重复落盘。
        self._pending_records: list[dict[str, Any]] = []

    def _today(self) -> date:
        # ADR-719：today_provider 回包非 date 不裸崩趋势聚合。
        today = self._today_provider()
        return today if isinstance(today, date) else date.today()

    def append_record(self, record: dict[str, Any]) -> bool:
        """追加一条历史记录；落盘失败暂存待重试并返回 False。"""
        if not isinstance(record, dict):
            return False
        clean = self._normalize_record(record)
        self._pending_records = [clean, *self._pending_records][: self._max_records]
        return self.flush_pending()

    def flush_pending(self) -> bool:
        """重试暂存记录落盘；无暂存或落盘成功返回 True。"""
        if not self._pending_records:
            return True
        data = self._load_normalized()
        try:
            self._store.save(data)
        except OSError as e:
            log_warning(f"打字历史记录落盘失败，暂存内存待重试: {e}")
            return False
        self._pending_records = []
        return True

    def set_max_records(self, max_records: int) -> bool:
        """更新保留上限并立即截断；落盘失败返回 False（读路径已裁）。"""
        # ADR-719：非法上限整动作拒绝，不先写状态后崩。
        clean_max = clamp_integral(max_records, 0, _MAX_RECORDS_CAP, -1)
        if clean_max < 0:
            return False
        self._max_records = clean_max
        self._pending_records = self._pending_records[: self._max_records]
        data = self._load_normalized()
        if not self._pending_records and len(data["records"]) < self._max_records:
            # 未超限且无暂存：磁盘可能仍有超限旧记录需截断落盘，
            # 以磁盘条数为准判断，不能只看读路径裁后长度。
            raw = self._store.load()
            raw_records = raw.get("records")
            if not isinstance(raw_records, list) or len(raw_records) <= max(
                self._max_records, 0
            ):
                return True
        try:
            self._store.save(data)
        except OSError as e:
            log_warning(f"打字历史截断落盘失败，下次写入时重试: {e}")
            return False
        self._pending_records = []
        return True

    def get_records(self, limit: int = 50) -> list[dict[str, Any]]:
        """返回最近 N 条历史记录。"""
        data = self._load_normalized()
        # ADR-681：负 limit 切片会返回近乎全表，钳制到 [0, 上限]。
        # ADR-719：非整数 limit 回默认 50，bool/字符串不冒充。
        bounded = clamp_integral(
            limit, 0, self._max_records, min(50, self._max_records)
        )
        return list(data["records"][:bounded])

    def get_count(self) -> int:
        return len(self._load_normalized()["records"])

    def get_summary(self) -> dict[str, float | int]:
        """返回历史记录聚合摘要。"""
        records = self._load_normalized()["records"]
        total = len(records)
        if total == 0:
            return {
                "total_sessions": 0,
                "average_speed": 0.0,
                "max_speed": 0.0,
                "average_key_accuracy": 0.0,
                "total_chars": 0,
                "total_time_seconds": 0.0,
                "total_error_chars": 0,
                "total_correct_chars": 0,
                "max_peak_speed": 0.0,
                "average_accuracy": 0.0,
                "average_peak_speed": 0.0,
            }

        speeds: list[float] = []
        key_accuracies: list[float] = []
        peak_speeds: list[float] = []
        accuracies: list[float] = []
        total_chars = 0
        total_time_seconds = 0.0
        total_error_chars = 0
        total_correct_chars = 0
        for r in records:
            speed = r.get("speed")
            if isinstance(speed, (int, float)) and speed >= 0:
                speeds.append(float(speed))
            ka = r.get("keyAccuracy")
            if isinstance(ka, (int, float)) and ka >= 0:
                key_accuracies.append(float(ka))
            chars = self._safe_int(r.get("charNum"))
            errors = self._safe_int(r.get("wrongNum"))
            total_chars += chars
            # 单场耗时 time（秒）原值加总，1 位小数，不由平均速度反推：
            # 同均速不同总投入的两库在总耗时上不再同高（Phase 50-part1）。
            t = r.get("time")
            if isinstance(t, (int, float)) and t >= 0:
                total_time_seconds += float(t)
            # 单场错误字数 wrongNum 原值相加（int；缺失 / 非法 / 负值由
            # _safe_int 钳制为 0，不由字数或平均速度反推，与逐周期
            # errorChars 同款口径，见 Phase 53-part1）。
            total_error_chars += errors
            # 单场正确字数：已归一的单场字数减错误字数，下限钳制为 0
            # （防脏数据 wrongNum 大于 charNum；int，不由字数或平均
            # 速度反推，与逐周期 correctChars 同款派生口径，
            # 见 Phase 54-part1）。
            total_correct_chars += max(chars - errors, 0)
            # Phase 66-part1：各场 peakSpeed 原值收集（字/分，单场内的
            # 峰值速度 ctx.peaks.speed；缺失 / 非法 / 负值不计入，与
            # 速度同款守卫、与逐周期 peakSpeed 同款收集口径，见
            # ADR-275）；最大值在出项时取整 1 位小数。
            peak_speed = r.get("peakSpeed")
            if isinstance(peak_speed, (int, float)) and peak_speed >= 0:
                peak_speeds.append(float(peak_speed))
            # Phase 67-part1：各场正确率收集——单场正确字数 / 单场字数
            # × 100，正确字数即已归一的单场字数减错误字数（下限钳制为
            # 0，与逐周期 accuracy 同款派生口径，见 ADR-257）；字数为 0
            # 的场不计入，与速度 / 键准同款“只收有效值、均值在出项时
            # 取整”口径；均值在出项时取整 2 位小数（与 average_speed /
            # average_key_accuracy 同款）。
            if chars > 0:
                accuracies.append(100.0 * max(chars - errors, 0) / chars)

        return {
            "total_sessions": total,
            "average_speed": round(sum(speeds) / len(speeds), 2) if speeds else 0.0,
            "max_speed": round(max(speeds), 2) if speeds else 0.0,
            "average_key_accuracy": round(sum(key_accuracies) / len(key_accuracies), 2)
            if key_accuracies
            else 0.0,
            "total_chars": total_chars,
            "total_time_seconds": round(total_time_seconds, 1),
            "total_error_chars": total_error_chars,
            "total_correct_chars": total_correct_chars,
            # Phase 66-part1：最高峰值速度——各场 peakSpeed 原值的
            # 最大值，取整 1 位小数；无有效峰值的库为 0.0，不由字数
            # 或总耗时反推，不是最高速度 maxSpeed（各场 speed 原值
            # 的最大值，见 ADR-271）——peakSpeed 是单场内的峰值速度，
            # 与逐周期 peakSpeed 同款取最大口径（见 ADR-275），仅
            # 聚合粒度不同：趋势是逐周期内取最大，本摘要是全库取最大。
            "max_peak_speed": round(max(peak_speeds), 1) if peak_speeds else 0.0,
            # Phase 67-part1：平均正确率——各场正确率原值的均值，取整
            # 2 位小数；无有效场（空库或全部场字数为 0）的库为 0.0，
            # 不由总正确字数 / 总字数反推（全库比值是另一统计量，不是
            # 本键；见 ADR-281），不是平均键准 average_key_accuracy
            # （键准是击键准确率，正确率是字符正确字数占比，见
            # ADR-273）——与逐周期 accuracy 同款“正确字数 / 字数”
            # 定义，仅聚合粒度不同：趋势是周期内汇总比值，本摘要是
            # 各场正确率取均值。
            "average_accuracy": round(sum(accuracies) / len(accuracies), 2)
            if accuracies
            else 0.0,
            # Phase 70-part1：平均峰值速度——各场 peakSpeed 原值的
            # 均值，取整 1 位小数；无有效峰值的库为 0.0，不由字数
            # 或总耗时反推，不是最高峰值速度 max_peak_speed（各场
            # peakSpeed 原值的最大值，见 ADR-279）——与逐周期
            # avgPeakSpeed 同款“各场峰值取均值”口径（见 ADR-285），
            # 仅聚合粒度不同：趋势是周期内取均值，本摘要是全库取均值；
            # 复用 Phase 66 已收集的 peak_speeds 列表，不新增遍历。
            "average_peak_speed": round(sum(peak_speeds) / len(peak_speeds), 1)
            if peak_speeds
            else 0.0,
        }

    def get_trend(self, period: str = "day") -> list[dict[str, Any]]:
        """返回指定粒度的趋势（字数 / 总耗时 / 错误字数 / 正确字数 / 正确率 / 速度 / 最高速度 / 场次 / 平均键准 / 场内峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错误字数 / 峰值错误字数 / 平均修正次数 / 峰值修正次数 / 平均退格次数 / 峰值退格次数 / 平均标顶次数 / 峰值标顶次数 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对 / 平均最长连错 / 峰值最长连对，按时间升序）。"""
        if period == "hour":
            return self._get_hourly_trend()
        if period == "week":
            return self._get_weekly_trend()
        if period == "month":
            return self._get_monthly_trend()
        return self.get_daily_trend()

    def get_daily_trend(self, days: int = 30) -> list[dict[str, Any]]:
        """返回最近 days 天每日字数列表（按日期升序）。"""
        # ADR-719：days 只认整数并封顶 3660（与 daily 键上限同
        # 口径），巨数不再造无界零填列表，非法回默认 30。
        days = clamp_integral(days, 0, _MAX_TREND_DAYS, 30)
        records = self._load_normalized()["records"]
        daily: dict[str, int] = defaultdict(int)
        daily_time: dict[str, float] = defaultdict(float)
        daily_errors: dict[str, int] = defaultdict(int)
        # Phase 89-part1：逐周期平均错误字数——落入该周期的各场 wrongNum
        # 原值（次，单场错误字数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 errorChars 同款守卫，见 ADR-253；0.0 计入均值——wrongNum
        # 记 0 是落库值本身，与平均击键同款，见 ADR-311）；均值在出项时
        # 取整 1 位小数。
        daily_error_counts: dict[str, list[float]] = defaultdict(list)
        daily_speeds: dict[str, list[float]] = defaultdict(list)
        # Phase 63-part1：逐周期平均键准——落入该周期的各场 keyAccuracy
        # 原值（%，与 get_summary() 的 average_key_accuracy 同口径；
        # 缺失 / 非法 / 负值不计入，与速度同款守卫）。
        daily_key_accuracies: dict[str, list[float]] = defaultdict(list)
        # Phase 64-part1：逐周期场内峰值速度——落入该周期的各场 peakSpeed
        # 原值（字/分，单场内的峰值速度 ctx.peaks.speed；缺失 / 非法 / 负值
        # 不计入，与速度同款守卫）。
        daily_peak_speeds: dict[str, list[float]] = defaultdict(list)
        # Phase 71-part1：逐周期平均正确率——落入该周期的各场正确率原值
        # （%，单场正确字数 / 单场字数 × 100，正确字数即已归一的单场字数
        # 减错误字数、下限钳制为 0，与 get_summary() 的 average_accuracy
        # 同口径，见 ADR-281；字数为 0 的场不计入，与速度同款守卫）。
        # 历史记录自 Phase 116-part1 起落库 accuracy（注册表 history_key
        # 为 accuracy，见 metrics.py；网关 _normalize_record 以 _safe_float
        # 归一），但趋势仍由 charNum / wrongNum 派生——Phase 116 前落库的
        # 旧记录无此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期均值
        # （与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；
        # 字数为 0 的场不计入——落库 accuracy 对无字场记 100.0
        # （SessionStat 定义），趋势口径不收该约定，见 ADR-379。
        daily_accuracies: dict[str, list[float]] = defaultdict(list)
        # Phase 72-part1：逐周期总击键数——落入该周期的各场 keyStroke
        # 原值（次，单场击键总数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数或平均速度反推。
        daily_key_strokes: dict[str, int] = defaultdict(int)
        # Phase 73-part1：逐周期总修正次数——落入该周期的各场 correctionCount
        # 原值（次，单场回改次数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数、总击键数或平均速度反推。
        daily_corrections: dict[str, int] = defaultdict(int)
        # Phase 91-part1：逐周期平均修正次数——落入该周期的各场 correctionCount
        # 原值（次，单场回改次数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 corrections 不同——总量用 isinstance ≥ 0 守卫跳过非法场，
        # 均值用 _safe_int 钳制为 0 计入分母，见 ADR-329；0.0 计入均值——
        # correctionCount 记 0 是落库值本身，与平均错字同款，见 ADR-325）；
        # 均值在出项时取整 1 位小数。
        daily_correction_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 74-part1：逐周期总退格次数——落入该周期的各场 backspaceCount
        # 原值（次，单场退格次数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数、总击键数、总修正次数或平均速度反推。
        daily_backspaces: dict[str, int] = defaultdict(int)
        # Phase 93-part1：逐周期平均退格次数——落入该周期的各场 backspaceCount
        # 原值（次，单场退格次数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 backspaces 不同——总量用 isinstance ≥ 0 守卫跳过非法场，
        # 均值用 _safe_int 钳制为 0 计入分母，见 ADR-333；0.0 计入均值——
        # backspaceCount 记 0 是落库值本身，与平均错字同款，见 ADR-325）；
        # 均值在出项时取整 1 位小数。
        daily_backspace_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 75-part1：逐周期总标顶次数——落入该周期的各场 biaoDingCount
        # 原值（次，单场标顶次数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数、总击键数、总修正次数、总退格次数或平均速度反推。
        daily_biao_dings: dict[str, int] = defaultdict(int)
        # Phase 95-part1：逐周期平均标顶次数——落入该周期的各场 biaoDingCount
        # 原值（次，单场标顶次数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 biaoDings 不同——总量用 isinstance ≥ 0 守卫跳过非法场，
        # 均值用 _safe_int 钳制为 0 计入分母，见 ADR-337；0.0 计入均值——
        # biaoDingCount 记 0 是落库值本身，与平均错字同款，见 ADR-325）；
        # 均值在出项时取整 1 位小数。
        daily_biao_ding_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 97-part1：逐周期平均耗时——落入该周期的各场 time
        # 原值（秒，单场耗时；缺失 / 非法 / 负值由 _safe_time_seconds 钳制
        # 为 0.0，与逐周期 timeSeconds 同款守卫，见 ADR-251；0.0 计入均值——
        # time 记 0 是落库值本身，与总耗时同款，见 ADR-251）；均值在出项时
        # 取整 1 位小数。
        daily_times: dict[str, list[float]] = defaultdict(list)
        # Phase 99-part1：逐周期平均字数——落入该周期的各场 charNum
        # 原值（字，单场字数；缺失 / 非法 / 负值由 _safe_int 钳制
        # 为 0，与逐周期 chars 同款守卫，见 ADR-253；0 计入均值——
        # charNum 记 0 是落库值本身，与总量同款，见 ADR-253）；均值在出项时
        # 取整 1 位小数。
        daily_char_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 101-part1：逐周期平均正确字数——落入该周期的各场正确字数
        # 原值（字，单场正确字数 = max(charNum - wrongNum, 0)，与逐周期
        # correctChars 同款派生口径，见 ADR-257；缺失 / 非法 / 负值由
        # _safe_int 钳制为 0，与逐周期 chars 同款守卫，见 ADR-253；0 计入均值——
        # 正确字数记 0 是派生值本身（单场全错或无字），与总量同款，见 ADR-257）；
        # 均值在出项时取整 1 位小数。
        daily_correct_char_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 103-part1：逐周期平均单场击键总数——落入该周期的各场 keyStrokeCount
        # 原值（次，单场击键总数，见 metrics.py「键数」，Phase 103 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0，与逐周期 chars 同款守卫，见 ADR-253；
        # 0 计入均值——keyStrokeCount 记 0 是落库值本身（无击键场）与旧记录缺失的归一值，
        # 与平均修正次数同款口径，见 ADR-329；旧记录（Phase 103 前落库）无此键，归一为 0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-353；均值在出项时取整 1 位小数。
        daily_key_stroke_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 127-part1：逐周期平均最慢字耗时——落入该周期的各场 slowestCharTime
        # 原值（秒，单场最慢字耗时，见 metrics.py「最慢字耗时」，Phase 121 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0，与逐周期 avgTime 同款守卫，见 ADR-341；
        # 0.0 计入均值——slowestCharTime 记 0.0 是落库值本身（无慢字场）与旧记录缺失的归一值，
        # 与平均耗时同款口径，见 ADR-341；旧记录（Phase 121 前落库）无此键，归一为 0.0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-401；均值在出项时取整 1 位小数。
        daily_slowest_char_times: dict[str, list[float]] = defaultdict(list)
        # Phase 132-part1：逐周期平均最长连错——落入该周期的各场 longestWrongStreak
        # 原值（字，单场最长连错，见 metrics.py「最长连错」，Phase 128 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与逐周期 avgCorrectChars 同款守卫，见 ADR-257；
        # 0 计入均值——longestWrongStreak 记 0 是落库值本身（全错场）与旧记录缺失的归一值，
        # 与平均击键总数同款口径，见 ADR-353；旧记录（Phase 128 前落库）无此键，归一为 0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-411；均值在出项时取整 1 位小数。
        daily_longest_wrong_streaks: dict[str, list[float]] = defaultdict(list)
        # Phase 131-part1：逐周期平均最长连对——落入该周期的各场 longestCorrectStreak
        # 原值（字，单场最长连对，见 metrics.py「最长连对」，Phase 126 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与逐周期 avgCorrectChars 同款守卫，见 ADR-257；
        # 0 计入均值——longestCorrectStreak 记 0 是落库值本身（全错场）与旧记录缺失的归一值，
        # 与平均击键总数同款口径，见 ADR-353；旧记录（Phase 126 前落库）无此键，归一为 0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-409；均值在出项时取整 1 位小数。
        daily_longest_correct_streaks: dict[str, list[float]] = defaultdict(list)
        # Phase 76-part1：逐周期平均码长——落入该周期的各场 codeLength
        # 原值（键/字，单场击键总数 / 单场字数，见 metrics.py「码长」；
        # 缺失 / 非法 / 负值不计入，与速度同款守卫；字数为 0 的场不计入，
        # 与平均正确率同款守卫，见 ADR-289）；均值在出项时取整 2 位小数。
        daily_code_lengths: dict[str, list[float]] = defaultdict(list)
        # Phase 77-part1：逐周期平均打词率——落入该周期的各场 wordTypingRate
        # 原值（%，词组字符数 / 总已输入字符数 × 100，见 typing_service
        # _compute_word_typing_rate；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫；字数为 0 的场不计入——无字场无已输入字符，打词率无定义，
        # 与平均正确率同款守卫，见 ADR-289）；均值在出项时取整 1 位小数。
        daily_word_typing_rates: dict[str, list[float]] = defaultdict(list)
        # Phase 78-part1：逐周期峰值码长——落入该周期的各场 peakCodeLength
        # 原值（键/字，单场内历次码长的最小值，即最佳码长，码长越低越好，
        # 见 typing_events PeaksUpdated；缺失 / 非法 / 负值不计入，与速度
        # 同款守卫；0.0 为“无峰值”哨兵（未出现时记 0.0，见 metrics
        # _peak_code_length），不进最小值；字数为 0 的场不计入，与平均正确率
        # 同款守卫，见 ADR-289）；最小值在出项时取整 2 位小数。
        daily_peak_code_lengths: dict[str, list[float]] = defaultdict(list)
        # Phase 80-part1：逐周期峰值击键——落入该周期的各场 peakKeyStroke
        # 原值（键/秒，单场内峰值击键速率，见 typing_events PeaksUpdated：
        # state.peak_key_stroke = max(state.peak_key_stroke, s.keyStroke)，
        # 1 秒峰值守卫；缺失 / 非法 / 负值不计入，与峰值速度同款守卫）。
        daily_peak_key_strokes: dict[str, list[float]] = defaultdict(list)
        # Phase 82-part1：逐周期平均击键——落入该周期的各场 keyStroke
        # 原值（键/秒，单场平均击键速率，见 SessionStat.keyStroke：
        # key_stroke_count / time，time 为 0 时记 0.0；缺失 / 非法 /
        # 负值不计入，与速度同款守卫；0.0 计入均值——time 为 0 的场
        # keyStroke 记 0.0 是落库值本身，与速度同款，见 ADR-259）。
        daily_key_stroke_rates: dict[str, list[float]] = defaultdict(list)
        # Phase 84-part1：逐周期平均有效速度——落入该周期的各场有效速度
        # 派生值（字/分，单场 speed × 单场正确率 / 100，正确率同 Phase 71
        # 派生口径：单场正确字数 / 单场字数 × 100，正确字数即已归一的单场
        # 字数减错误字数、下限钳制为 0；见 SessionStat.effectiveSpeed：
        # speed * (accuracy / 100)；历史记录自 Phase 115-part1 起落库
        # effectiveSpeed（注册表 history_key 为 effectiveSpeed，见
        # metrics.py；网关 _normalize_record 以 _safe_float 归一），但
        # 趋势仍由 speed 与 charNum / wrongNum 派生——Phase 115 前落库
        # 的旧记录无此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期
        # 均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353），
        # 不由逐周期 speed 或 avgAccuracy 反推；
        # 缺失 / 非法 / 负值 speed 不计入，与速度同款守卫；字数为 0 的场
        # 不计入——无字场正确率无定义，与平均正确率同款守卫，见 ADR-289；
        # 0.0 计入均值——speed 为 0 的场有效速度记 0.0 是派生值本身，
        # 与速度同款，见 ADR-259）。
        daily_effective_speeds: dict[str, list[float]] = defaultdict(list)
        # Phase 61-part1：逐周期场次——落入该周期的记录条数（int，
        # 与 get_summary() 的 total_sessions 同口径；日期无法解析
        # 的记录不计入，与字数 / 耗时等聚合口径一致）。
        daily_sessions: dict[str, int] = defaultdict(int)
        for r in records:
            date_key = self._extract_date_key(r.get("date"))
            if date_key:
                daily[date_key] += self._safe_int(r.get("charNum"))
                # Phase 99-part1：逐周期平均字数——各场 charNum 原值
                # 收集（字，单场字数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 chars 同款守卫，见 ADR-253；
                # 0.0 计入均值——charNum 记 0 是落库值本身，与总量同款，
                # 见 ADR-253）；均值在出项时取整 1 位小数。
                daily_char_counts[date_key].append(
                    finite_float(self._safe_int(r.get("charNum")))
                )
                # Phase 101-part1：逐周期平均正确字数——各场正确字数原值
                # 收集（字，单场正确字数 = max(charNum - wrongNum, 0)，与逐周期
                # correctChars 同款派生口径，见 ADR-257；缺失 / 非法 / 负值由
                # _safe_int 钳制为 0，与逐周期 chars 同款守卫，见 ADR-253；
                # 0.0 计入均值——正确字数记 0 是派生值本身，与总量同款，
                # 见 ADR-257）；均值在出项时取整 1 位小数。
                daily_correct_char_counts[date_key].append(
                    finite_float(
                        max(
                            self._safe_int(r.get("charNum"))
                            - self._safe_int(r.get("wrongNum")),
                            0,
                        )
                    )
                )
                # Phase 103-part1：逐周期平均单场击键总数——各场 keyStrokeCount 原值
                # 收集（次，单场击键总数；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，
                # 与平均修正次数同款守卫，见 ADR-329；0 计入均值——keyStrokeCount 记 0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                daily_key_stroke_counts[date_key].append(
                    finite_float(self._safe_int(r.get("keyStrokeCount")))
                )
                # Phase 127-part1：逐周期平均最慢字耗时——各场 slowestCharTime 原值
                # 收集（秒，单场最慢字耗时；缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0 计入均值，
                # 与平均耗时同款守卫，见 ADR-341；0.0 计入均值——slowestCharTime 记 0.0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                daily_slowest_char_times[date_key].append(
                    self._safe_time_seconds(r.get("slowestCharTime"))
                )
                # Phase 132-part1：逐周期平均最长连错——各场 longestWrongStreak 原值
                # 收集（字，单场最长连错；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，
                # 与平均正确字数同款守卫，见 ADR-257；0 计入均值——longestWrongStreak 记 0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                daily_longest_wrong_streaks[date_key].append(
                    finite_float(self._safe_int(r.get("longestWrongStreak")))
                )
                # Phase 131-part1：逐周期平均最长连对——各场 longestCorrectStreak 原值
                # 收集（字，单场最长连对；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，
                # 与平均正确字数同款守卫，见 ADR-257；0 计入均值——longestCorrectStreak 记 0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                daily_longest_correct_streaks[date_key].append(
                    finite_float(self._safe_int(r.get("longestCorrectStreak")))
                )
                daily_sessions[date_key] += 1
                daily_time[date_key] += self._safe_time_seconds(r.get("time"))
                # Phase 97-part1：逐周期平均耗时——各场 time 原值
                # 收集（秒，单场耗时；缺失 / 非法 / 负值由 _safe_time_seconds
                # 钳制为 0.0，与逐周期 timeSeconds 同款守卫，见 ADR-251；
                # 0.0 计入均值——time 记 0 是落库值本身，与总耗时同款，
                # 见 ADR-251）；均值在出项时取整 1 位小数。
                daily_times[date_key].append(self._safe_time_seconds(r.get("time")))
                # Phase 53-part1：逐周期错误字数——各记录 wrongNum
                # 原值相加（int，无需取整；缺失 / 非法 / 负值由
                # _safe_int 钳制为 0，不由字数或平均速度反推）。
                daily_errors[date_key] += self._safe_int(r.get("wrongNum"))
                # Phase 89-part1：逐周期平均错误字数——各场 wrongNum 原值
                # 收集（次，单场错误字数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 errorChars 同款守卫，见 ADR-253；0.0 计入
                # 均值——wrongNum 记 0 是落库值本身，与平均击键同款，见 ADR-311）；
                # 均值在出项时取整 1 位小数。
                daily_error_counts[date_key].append(
                    finite_float(self._safe_int(r.get("wrongNum")))
                )
                # Phase 56-part1：逐周期速度——各场 speed（字/分）原值
                # 收集，缺失 / 非法 / 负值不计入（与 get_summary()
                # 的 average_speed 同口径）；均值在出项时取整 1 位小数。
                speed = r.get("speed")
                if isinstance(speed, (int, float)) and speed >= 0:
                    daily_speeds[date_key].append(float(speed))
                # Phase 63-part1：逐周期平均键准——各场 keyAccuracy 原值
                # 收集，缺失 / 非法 / 负值不计入（与 get_summary() 的
                # average_key_accuracy 同口径）；均值在出项时取整 1 位小数。
                key_accuracy = r.get("keyAccuracy")
                if isinstance(key_accuracy, (int, float)) and key_accuracy >= 0:
                    daily_key_accuracies[date_key].append(float(key_accuracy))
                # Phase 64-part1：逐周期场内峰值速度——各场 peakSpeed 原值
                # 收集，缺失 / 非法 / 负值不计入（与速度同款守卫）；最大值
                # 在出项时取整 1 位小数。
                peak_speed = r.get("peakSpeed")
                if isinstance(peak_speed, (int, float)) and peak_speed >= 0:
                    daily_peak_speeds[date_key].append(float(peak_speed))
                # Phase 71-part1：逐周期平均正确率——各场正确率原值收集
                # （单场正确字数 / 单场字数 × 100，正确字数即已归一的
                # 单场字数减错误字数、下限钳制为 0，与 get_summary() 的
                # average_accuracy 同口径，见 ADR-281；字数为 0 的场
                # 不计入）；均值在出项时取整 1 位小数。
                chars = self._safe_int(r.get("charNum"))
                errors = self._safe_int(r.get("wrongNum"))
                if chars > 0:
                    daily_accuracies[date_key].append(
                        100.0 * max(chars - errors, 0) / chars
                    )
                # Phase 72-part1：逐周期总击键数——各场 keyStroke 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                key_strokes = r.get("keyStroke")
                if isinstance(key_strokes, (int, float)) and key_strokes >= 0:
                    daily_key_strokes[date_key] += int(key_strokes)
                # Phase 73-part1：逐周期总修正次数——各场 correctionCount 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                corrections = r.get("correctionCount")
                if isinstance(corrections, (int, float)) and corrections >= 0:
                    daily_corrections[date_key] += int(corrections)
                # Phase 91-part1：逐周期平均修正次数——各场 correctionCount 原值
                # 收集（次，单场回改次数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 corrections 不同——总量用 isinstance ≥ 0 守卫
                # 跳过非法场，均值用 _safe_int 钳制为 0 计入分母，见 ADR-329；
                # 0.0 计入均值——correctionCount 记 0 是落库值本身，与平均错字
                # 同款，见 ADR-325）；均值在出项时取整 1 位小数。
                daily_correction_counts[date_key].append(
                    finite_float(self._safe_int(r.get("correctionCount")))
                )
                # Phase 74-part1：逐周期总退格次数——各场 backspaceCount 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                backspaces = r.get("backspaceCount")
                if isinstance(backspaces, (int, float)) and backspaces >= 0:
                    daily_backspaces[date_key] += int(backspaces)
                # Phase 93-part1：逐周期平均退格次数——各场 backspaceCount 原值
                # 收集（次，单场退格次数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 backspaces 不同——总量用 isinstance ≥ 0 守卫
                # 跳过非法场，均值用 _safe_int 钳制为 0 计入分母，见 ADR-333；
                # 0.0 计入均值——backspaceCount 记 0 是落库值本身，与平均错字
                # 同款，见 ADR-325）；均值在出项时取整 1 位小数。
                daily_backspace_counts[date_key].append(
                    finite_float(self._safe_int(r.get("backspaceCount")))
                )
                # Phase 75-part1：逐周期总标顶次数——各场 biaoDingCount 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                biao_dings = r.get("biaoDingCount")
                if isinstance(biao_dings, (int, float)) and biao_dings >= 0:
                    daily_biao_dings[date_key] += int(biao_dings)
                # Phase 95-part1：逐周期平均标顶次数——各场 biaoDingCount 原值
                # 收集（次，单场标顶次数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 biaoDings 不同——总量用 isinstance ≥ 0 守卫
                # 跳过非法场，均值用 _safe_int 钳制为 0 计入分母，见 ADR-337；
                # 0.0 计入均值——biaoDingCount 记 0 是落库值本身，与平均错字
                # 同款，见 ADR-325）；均值在出项时取整 1 位小数。
                daily_biao_ding_counts[date_key].append(
                    finite_float(self._safe_int(r.get("biaoDingCount")))
                )
                # Phase 76-part1：逐周期平均码长——各场 codeLength 原值
                # 收集（键/字，单场击键总数 / 单场字数；缺失 / 非法 / 负值
                # 不计入，与速度同款守卫；字数为 0 的场不计入——码长在
                # 无字场上无定义，SessionStat.codeLength 此时为哨兵 0.0，
                # 与平均正确率同款守卫，见 ADR-289）；均值在出项时取整
                # 2 位小数。
                code_length = r.get("codeLength")
                if (
                    chars > 0
                    and isinstance(code_length, (int, float))
                    and code_length >= 0
                ):
                    daily_code_lengths[date_key].append(float(code_length))
                # Phase 77-part1：逐周期平均打词率——各场 wordTypingRate 原值
                # 收集（%，词组字符数 / 总已输入字符数 × 100；缺失 / 非法 /
                # 负值不计入，与速度同款守卫；字数为 0 的场不计入——无字场
                # 无已输入字符，打词率无定义，与平均正确率同款守卫，见 ADR-289）；
                # 均值在出项时取整 1 位小数。
                word_typing_rate = r.get("wordTypingRate")
                if (
                    chars > 0
                    and isinstance(word_typing_rate, (int, float))
                    and word_typing_rate >= 0
                ):
                    daily_word_typing_rates[date_key].append(float(word_typing_rate))
                # Phase 78-part1：逐周期峰值码长——各场 peakCodeLength 原值
                # 收集（键/字，单场内历次码长的最小值；缺失 / 非法 / 负值
                # 不计入，与速度同款守卫；0.0 为“无峰值”哨兵，不进最小值；
                # 字数为 0 的场不计入——无字场峰值无定义，与平均正确率
                # 同款守卫，见 ADR-289）；最小值在出项时取整 2 位小数。
                peak_code_length = r.get("peakCodeLength")
                if (
                    chars > 0
                    and isinstance(peak_code_length, (int, float))
                    and peak_code_length > 0
                ):
                    daily_peak_code_lengths[date_key].append(float(peak_code_length))
                # Phase 80-part1：逐周期峰值击键——各场 peakKeyStroke 原值
                # 收集（键/秒，单场内峰值击键速率，见 typing_events
                # PeaksUpdated；缺失 / 非法 / 负值不计入，与峰值速度同款
                # 守卫）；最大值在出项时取整 1 位小数。
                peak_key_stroke = r.get("peakKeyStroke")
                if isinstance(peak_key_stroke, (int, float)) and peak_key_stroke >= 0:
                    daily_peak_key_strokes[date_key].append(float(peak_key_stroke))
                # Phase 82-part1：逐周期平均击键——各场 keyStroke 原值
                # 收集（键/秒，单场平均击键速率，见 SessionStat.keyStroke；
                # 缺失 / 非法 / 负值不计入，与速度同款守卫；0.0 计入均值）；
                # 均值在出项时取整 1 位小数。
                key_stroke = r.get("keyStroke")
                if isinstance(key_stroke, (int, float)) and key_stroke >= 0:
                    daily_key_stroke_rates[date_key].append(float(key_stroke))
                # Phase 84-part1：逐周期平均有效速度——各场有效速度派生值
                # 收集（字/分，单场 speed × 单场正确率 / 100，正确率同
                # Phase 71 派生口径；speed 缺失 / 非法 / 负值不计入，与
                # 速度同款守卫；字数为 0 的场不计入，与平均正确率同款守卫，
                # 见 ADR-289；0.0 计入均值）；均值在出项时取整 1 位小数。
                if chars > 0 and isinstance(speed, (int, float)) and speed >= 0:
                    daily_effective_speeds[date_key].append(
                        float(speed) * max(chars - errors, 0) / chars
                    )

        today = self._today()

        result = []
        for i in range(days - 1, -1, -1):
            day = today - timedelta(days=i)
            key = day.isoformat()
            result.append(
                {
                    "date": key,
                    "period": "day",
                    "chars": daily.get(key, 0),
                    "timeSeconds": round(daily_time.get(key, 0.0), 1),
                    "errorChars": daily_errors.get(key, 0),
                    # Phase 54-part1：逐周期正确字数——已归一的逐周期
                    # 字数减错误字数，下限钳制为 0（防脏数据 wrongNum
                    # 大于 charNum）；不由平均速度反推，与 Phase 35
                    # 正确字数折线图同款派生口径（charCount − errorCharCount）。
                    "correctChars": max(
                        0, daily.get(key, 0) - daily_errors.get(key, 0)
                    ),
                    # Phase 55-part1：逐周期正确率（%）——已归一的正确字数 /
                    # 字数，取整 1 位小数；无字周期为 0.0，不由字数或平均
                    # 速度反推，与设置页按日趋势错误率分图同款百分比口径。
                    "accuracy": self._accuracy(
                        daily.get(key, 0), daily_errors.get(key, 0)
                    ),
                    # Phase 56-part1：逐周期速度（字/分）——周期内各场
                    # speed 原值的均值，取整 1 位小数；无有效速度的周期
                    # 为 0.0，不由字数或总耗时反推。
                    "speed": self._mean_speed(daily_speeds.get(key, [])),
                    # Phase 62-part1：逐周期最高速度（字/分）——周期内各场
                    # speed 原值的最大值，取整 1 位小数；无有效速度的周期
                    # 为 0.0，不由字数或总耗时反推，与 get_summary() 的
                    # max_speed 同口径（各场 speed 原值取最大；不是记录
                    # peakSpeed 场内峰值，见 ADR-271）。
                    "maxSpeed": self._max_speed(daily_speeds.get(key, [])),
                    # Phase 63-part1：逐周期平均键准（%）——周期内各场
                    # keyAccuracy 原值的均值，取整 1 位小数；无有效键准
                    # 的周期为 0.0，不由字数或正确率反推，与 get_summary()
                    # 的 average_key_accuracy 同口径（各场 keyAccuracy
                    # 原值取均值；不是字符正确率 accuracy——键准是击键
                    # 准确率，正确率是字符正确字数占比，见 ADR-273）。
                    "keyAccuracy": self._mean_key_accuracy(
                        daily_key_accuracies.get(key, [])
                    ),
                    # Phase 64-part1：逐周期场内峰值速度（字/分）——周期内各场
                    # peakSpeed 原值的最大值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数或总耗时反推，不是最高速度 maxSpeed
                    # （各场 speed 原值的最大值，见 ADR-271）——peakSpeed 是
                    # 单场内的峰值速度（ctx.peaks.speed），maxSpeed 是单场
                    # 整体速度 speed 的周期最大值，见 ADR-275。
                    "peakSpeed": self._max_peak_speed(daily_peak_speeds.get(key, [])),
                    # Phase 69-part1：逐周期平均峰值速度（字/分）——周期内各场
                    # peakSpeed 原值的均值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数或总耗时反推，不是场内峰值速度
                    # peakSpeed（周期内各场 peakSpeed 原值的最大值，见
                    # ADR-275）——peakSpeed 是单场内的峰值速度
                    # （ctx.peaks.speed），平均峰值速度是各场峰值的典型
                    # 爆发水平；与逐周期 speed 同款均值口径（见 ADR-259）。
                    "avgPeakSpeed": self._mean_peak_speed(
                        daily_peak_speeds.get(key, [])
                    ),
                    # Phase 71-part1：逐周期平均正确率（%）——周期内各场
                    # 正确率原值的均值，取整 1 位小数；无有效正确率的周期
                    # 为 0.0，不由字数或总耗时反推，不是逐周期正确率
                    # accuracy（周期内正确字数 / 字数，见 ADR-257）——
                    # accuracy 是周期汇总比值，avgAccuracy 是各场正确率
                    # 取均值；与逐周期 keyAccuracy 同款均值口径（见
                    # ADR-273），仅字段不同。
                    "avgAccuracy": self._mean_accuracy(daily_accuracies.get(key, [])),
                    # Phase 72-part1：逐周期总击键数（次）——周期内各场
                    # keyStroke 原值的和，int；无有效击键的周期为 0，
                    # 不由字数或平均速度反推，不是逐周期字数 chars
                    # （各场 charNum 原值的和）——字数计字符，击键数计
                    # 按键（含退格等修正键）。
                    "keyStrokes": daily_key_strokes.get(key, 0),
                    # Phase 73-part1：逐周期总修正次数（次）——周期内各场
                    # correctionCount 原值的和，int；无有效修正的周期为 0，
                    # 不由字数、总击键数或平均速度反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和）——击键数计按键
                    # （含退格等修正键），修正次数只计回改动作。
                    "corrections": daily_corrections.get(key, 0),
                    # Phase 91-part1：逐周期平均修正次数（次）——周期内各场
                    # correctionCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数或总修正次数反推，不是逐周期总修正次数
                    # corrections（各场 correctionCount 原值的和，int，见 ADR-293）——
                    # corrections 是周期修正总量，avgCorrections 是各场修正次数的
                    # 典型水平；与逐周期 avgErrorChars 同款均值口径（见 ADR-325），仅字段不同；
                    # 新增各粒度 correction_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 corrections 的 isinstance ≥ 0 守卫不同，
                    # 见 ADR-329）。
                    "avgCorrections": self._mean_corrections(
                        daily_correction_counts.get(key, [])
                    ),
                    # Phase 92-part1：逐周期峰值修正次数（次）——周期内各场
                    # correctionCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数或平均修正次数反推，不是逐周期总修正次数
                    # corrections（各场 correctionCount 原值的和，int，见 ADR-293）——
                    # corrections 是周期修正总量，avgCorrections 是各场修正次数的
                    # 典型水平，peakCorrections 是周期内单场修正次数的最坏水平；与逐周期
                    # peakErrorChars 同款峰值口径（见 ADR-327），仅字段不同；复用 Phase 91
                    # 已收集的各粒度 correction_counts 列表，不新增收集。
                    "peakCorrections": self._max_corrections(
                        daily_correction_counts.get(key, [])
                    ),
                    # Phase 74-part1：逐周期总退格次数（次）——周期内各场
                    # backspaceCount 原值的和，int；无有效退格的周期为 0，
                    # 不由字数、总击键数、总修正次数或平均速度反推，不是逐周期总修正次数
                    # corrections（各场 correctionCount 原值的和）——修正次数只计回改动作，
                    # 退格次数只计退格键。
                    "backspaces": daily_backspaces.get(key, 0),
                    # Phase 93-part1：逐周期平均退格次数（次）——周期内各场
                    # backspaceCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数或总退格次数反推，不是逐周期总退格次数
                    # backspaces（各场 backspaceCount 原值的和，int，见 ADR-295）——
                    # backspaces 是周期退格总量，avgBackspaces 是各场退格次数的
                    # 典型水平；与逐周期 avgCorrections 同款均值口径（见 ADR-329），仅字段不同；
                    # 新增各粒度 backspace_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 backspaces 的 isinstance ≥ 0 守卫不同，
                    # 见 ADR-333）。
                    "avgBackspaces": self._mean_backspaces(
                        daily_backspace_counts.get(key, [])
                    ),
                    # Phase 94-part1：逐周期峰值退格次数（次）——周期内各场
                    # backspaceCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数或平均退格次数反推，不是逐周期总退格次数
                    # backspaces（各场 backspaceCount 原值的和，int，见 ADR-295）——
                    # backspaces 是周期退格总量，avgBackspaces 是各场退格次数的
                    # 典型水平，peakBackspaces 是周期内单场退格次数的最坏水平；与逐周期
                    # peakCorrections 同款峰值口径（见 ADR-331），仅字段不同；复用 Phase 93
                    # 已收集的各粒度 backspace_counts 列表，不新增收集。
                    "peakBackspaces": self._max_backspaces(
                        daily_backspace_counts.get(key, [])
                    ),
                    # Phase 75-part1：逐周期总标顶次数（次）——周期内各场
                    # biaoDingCount 原值的和，int；无有效标顶的周期为 0，
                    # 不由字数、总击键数、总修正次数、总退格次数或平均速度反推，不是逐周期总退格次数
                    # backspaces（各场 backspaceCount 原值的和）——退格次数只计退格键，
                    # 标顶次数只计标点顶字上屏。
                    "biaoDings": daily_biao_dings.get(key, 0),
                    # Phase 95-part1：逐周期平均标顶次数（次）——周期内各场
                    # biaoDingCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数或总标顶次数反推，不是逐周期总标顶次数
                    # biaoDings（各场 biaoDingCount 原值的和，int，见 ADR-295）——
                    # biaoDings 是周期标顶总量，avgBiaoDings 是各场标顶次数的
                    # 典型水平；与逐周期 avgCorrections 同款均值口径（见 ADR-329），仅字段不同；
                    # 新增各粒度 biao_ding_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 biaoDings 的 isinstance ≥ 0 守卫不同，
                    # 见 ADR-337）。
                    "avgBiaoDings": self._mean_biao_dings(
                        daily_biao_ding_counts.get(key, [])
                    ),
                    # Phase 96-part1：逐周期峰值标顶次数（次）——周期内各场
                    # biaoDingCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总标顶次数
                    # biaoDings（各场 biaoDingCount 原值的和，int，见 ADR-295）——
                    # biaoDings 是周期标顶总量，avgBiaoDings 是各场标顶次数的
                    # 典型水平，peakBiaoDings 是周期内单场标顶次数的最坏水平；与逐周期
                    # peakBackspaces 同款峰值口径（见 ADR-335），仅字段不同；复用 Phase 95
                    # 已收集的各粒度 biao_ding_counts 列表，不新增收集。
                    "peakBiaoDings": self._max_biao_dings(
                        daily_biao_ding_counts.get(key, [])
                    ),
                    # Phase 97-part1：逐周期平均耗时（秒）——周期内各场
                    # time 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总耗时
                    # timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgTime 是各场耗时的
                    # 典型水平；与逐周期 avgBiaoDings 同款均值口径（见 ADR-337），仅字段不同；新增各粒度
                    # times 收集列表（缺失 / 非法 / 负值由 _safe_time_seconds
                    # 钳制为 0.0 计入分母，与总量 timeSeconds 的守卫相同——
                    # 总量亦用 _safe_time_seconds 累加，见 ADR-251，均值 × 场次恒等于总耗时）。
                    "avgTime": self._mean_time(daily_times.get(key, [])),
                    # Phase 98-part1：逐周期峰值耗时（秒）——周期内各场
                    # time 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总耗时
                    # timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，peakTime 是周期内单场耗时的
                    # 最坏水平；与逐周期 peakBiaoDings 同款峰值口径（见 ADR-339），仅字段不同；复用 Phase 97
                    # 已收集的各粒度 times 列表，不新增收集（缺失 / 非法 / 负值由 _safe_time_seconds
                    # 钳制为 0.0 计入峰值，与总量 timeSeconds 的守卫相同——
                    # 总量亦用 _safe_time_seconds 累加，见 ADR-251；0.0 不影响最大值）。
                    "peakTime": self._max_time(daily_times.get(key, [])),
                    # Phase 99-part1：逐周期平均字数（字）——周期内各场
                    # charNum 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数
                    # chars（各场 charNum 原值的和，int）——
                    # chars 是周期字数总量，avgChars 是各场字数的
                    # 典型水平；与逐周期 avgTime 同款均值口径（见 ADR-341），仅字段不同；新增各粒度
                    # char_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253，均值 × 场次恒等于总字数）。
                    "avgChars": self._mean_chars(daily_char_counts.get(key, [])),
                    # Phase 100-part1：逐周期峰值字数（字）——周期内各场
                    # charNum 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数
                    # chars（各场 charNum 原值的和，int）——
                    # chars 是周期字数总量，peakChars 是周期内单场字数的
                    # 最高水平；与逐周期 peakTime 同款峰值口径（见 ADR-343），仅字段不同；复用 Phase 99
                    # 已收集的各粒度 char_counts 列表，不新增收集（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入峰值，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253；0.0 不影响最大值）。
                    "peakChars": self._max_chars(daily_char_counts.get(key, [])),
                    # Phase 101-part1：逐周期平均正确字数（字）——周期内各场
                    # 正确字数原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
                    # correctChars（各场正确字数原值的和，int）——
                    # correctChars 是周期正确字数总量，avgCorrectChars 是各场正确字数的
                    # 典型水平；与逐周期 avgChars 同款均值口径（见 ADR-345），仅字段不同；新增各粒度
                    # correct_char_counts 收集列表（单场正确字数 = max(charNum -
                    # wrongNum, 0)，与总量 correctChars 同款派生口径，见 ADR-257；缺失 /
                    # 非法 / 负值由 _safe_int 钳制为 0 计入分母，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253，均值 × 场次恒等于总正确字数）。
                    "avgCorrectChars": self._mean_correct_chars(
                        daily_correct_char_counts.get(key, [])
                    ),
                    # Phase 102-part1：逐周期峰值正确字数（字）——周期内各场
                    # 正确字数原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
                    # correctChars（各场正确字数原值的和，int）——
                    # correctChars 是周期正确字数总量，peakCorrectChars 是各场正确字数的
                    # 最高水平；与逐周期 peakChars 同款峰值口径（见 ADR-347），仅字段不同；复用 Phase 101
                    # 已收集的各粒度 correct_char_counts 列表，不新增收集（单场正确字数 = max(charNum -
                    # wrongNum, 0)，与总量 correctChars 同款派生口径，见 ADR-257；缺失 /
                    # 非法 / 负值由 _safe_int 钳制为 0 计入峰值，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253；0.0 不影响最大值）。
                    "peakCorrectChars": self._max_correct_chars(
                        daily_correct_char_counts.get(key, [])
                    ),
                    # Phase 103-part1：逐周期平均单场击键总数（次）——周期内各场
                    # keyStrokeCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # keyStrokes（各场 keyStroke 速率原值的和，int，见 ADR-283）——
                    # keyStrokes 是周期击键速率总量，avgKeyStrokeCount 是各场击键总数的
                    # 典型水平；与逐周期 avgCorrectChars 同款均值口径（见 ADR-349），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均修正次数同款守卫，见 ADR-329；
                    # 均值 × 场次恒等于总击键总数（取整 1 位小数后至多差 0.05 × 场次，见 ADR-353）。
                    "avgKeyStrokeCount": self._mean_key_stroke_count(
                        daily_key_stroke_counts.get(key, [])
                    ),
                    # Phase 104-part1：逐周期峰值单场击键总数（次）——周期内各场
                    # keyStrokeCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # keyStrokes（各场 keyStroke 速率原值的和，int，见 ADR-283）——
                    # keyStrokes 是周期击键速率总量，peakKeyStrokeCount 是各场击键总数的
                    # 最高水平；与逐周期 peakCorrectChars 同款峰值口径（见 ADR-351），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入峰值，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加（见 ADR-253），0.0 不影响最大值；复用 Phase 103
                    # 已收集的各粒度 key_stroke_counts 列表，不新增收集；
                    # 峰值恒 ≥ 平均击键总数、恒 ≤ 周期击键总数之和（见 ADR-355）。
                    "peakKeyStrokeCount": self._max_key_stroke_count(
                        daily_key_stroke_counts.get(key, [])
                    ),
                    # Phase 105-part1：逐周期总击键总数（次）——周期内各场
                    # keyStrokeCount 原值之和，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # keyStrokes（各场 keyStroke 速率原值的和，int，见 ADR-283）——
                    # keyStrokes 是周期击键速率总量，totalKeyStrokeCount 是各场击键总数的
                    # 总量；与逐周期 correctChars 同款总量口径（见 ADR-257），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入总量，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加（见 ADR-253）；复用 Phase 103
                    # 已收集的各粒度 key_stroke_counts 列表，不新增收集；
                    # 总量恒 = 平均击键总数 × 场次（取整 1 位小数后至多差 0.05 × 场次，见 ADR-357）、恒 ≥ 峰值击键总数。
                    "totalKeyStrokeCount": self._total_key_stroke_count(
                        daily_key_stroke_counts.get(key, [])
                    ),
                    # Phase 127-part1：逐周期平均最慢字耗时（秒）——周期内各场
                    # slowestCharTime 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgSlowestCharTime 是各场最慢字耗时的
                    # 典型水平；与逐周期 avgTime 同款均值口径（见 ADR-341），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0 计入均值，与平均耗时同款守卫，见 ADR-341；
                    # 均值 × 场次恒等于单场最慢字耗时之和（取整 1 位小数后至多差 0.05 × 场次，见 ADR-401）。
                    "avgSlowestCharTime": self._mean_slowest_char_time(
                        daily_slowest_char_times.get(key, [])
                    ),
                    # Phase 132-part1：逐周期平均最长连错（字）——周期内各场
                    # longestWrongStreak 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgLongestWrongStreak 是各场最长连错的
                    # 典型水平；与逐周期 avgCorrectChars 同款均值口径（见 ADR-257），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均正确字数同款守卫，见 ADR-257；
                    # 均值 × 场次恒等于单场最长连错之和（取整 1 位小数后至多差 0.05 × 场次，见 ADR-411）。
                    "avgLongestWrongStreak": self._mean_longest_wrong_streak(
                        daily_longest_wrong_streaks.get(key, [])
                    ),
                    # Phase 131-part1：逐周期平均最长连对（字）——周期内各场
                    # longestCorrectStreak 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgLongestCorrectStreak 是各场最长连对的
                    # 典型水平；与逐周期 avgCorrectChars 同款均值口径（见 ADR-257），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均正确字数同款守卫，见 ADR-257；
                    # 均值 × 场次恒等于单场最长连对之和（取整 1 位小数后至多差 0.05 × 场次，见 ADR-409）。
                    "avgLongestCorrectStreak": self._mean_longest_correct_streak(
                        daily_longest_correct_streaks.get(key, [])
                    ),
                    # Phase 133-part1：逐周期峰值最长连对（字）——周期内各场
                    # longestCorrectStreak 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，peakLongestCorrectStreak 是各场最长连对的
                    # 最高水平；与逐周期 peakCorrectChars 同款峰值口径（见 ADR-351），仅字段不同；复用 Phase 131
                    # 已收集的各粒度 longest_correct_streaks 列表，不新增收集（单场最长连对 =
                    # r.get("longestCorrectStreak")，缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0，不影响最大值，与平均正确字数同款守卫，见 ADR-257；旧记录无此键亦归一为 0，不影响最大值，见 ADR-413）；
                    # 峰值恒 ≥ 同周期平均最长连对、恒 ≤ 单场最长连对之和（见 ADR-413）。
                    "peakLongestCorrectStreak": self._max_longest_correct_streak(
                        daily_longest_correct_streaks.get(key, [])
                    ),
                    # Phase 76-part1：逐周期平均码长（键/字）——周期内各场
                    # codeLength 原值的均值，取整 2 位小数；无有效码长的周期
                    # 为 0.0，不由字数或总击键数反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和）——击键数计按键
                    # 总数，码长是每字的平均击键数；与逐周期 avgAccuracy
                    # 同款均值口径（见 ADR-289），仅字段与取整位数不同。
                    "avgCodeLength": self._mean_code_length(
                        daily_code_lengths.get(key, [])
                    ),
                    # Phase 77-part1：逐周期平均打词率（%）——周期内各场
                    # wordTypingRate 原值的均值，取整 1 位小数；无有效打词率的周期
                    # 为 0.0，不由字数、总击键数或平均码长反推，不是逐周期平均码长
                    # avgCodeLength（周期内各场 codeLength 原值的均值）——码长是每字
                    # 的平均击键数，打词率是词组字符占总已输入字符的比率；与逐周期
                    # avgAccuracy 同款均值口径（见 ADR-289），仅字段不同。
                    "avgWordTypingRate": self._mean_word_typing_rate(
                        daily_word_typing_rates.get(key, [])
                    ),
                    # Phase 78-part1：逐周期峰值码长（键/字）——周期内各场
                    # peakCodeLength 原值的最小值，取整 2 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均码长反推，不是逐周期平均码长
                    # avgCodeLength（周期内各场 codeLength 原值的均值）——平均码长是
                    # 各场整场码长的典型水平，峰值码长是周期内单场最佳码长（码长越低
                    # 越好，见 typing_events PeaksUpdated）；与逐周期 peakSpeed
                    # 同款峰值口径（见 ADR-275），仅聚合方向不同（速度取最大、
                    # 码长取最小）。
                    "peakCodeLength": self._min_peak_code_length(
                        daily_peak_code_lengths.get(key, [])
                    ),
                    # Phase 79-part1：逐周期平均峰值码长（键/字）——周期内各场
                    # peakCodeLength 原值的均值，取整 2 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均码长反推，不是逐周期峰值码长
                    # peakCodeLength（周期内各场 peakCodeLength 原值的最小值）——峰值码长是
                    # 周期内单场最佳码长，平均峰值码长是各场峰值的典型水平（码长越低
                    # 越好，见 typing_events PeaksUpdated）；与逐周期 avgPeakSpeed
                    # 同款均值口径（见 ADR-285），仅字段不同。
                    "avgPeakCodeLength": self._mean_peak_code_length(
                        daily_peak_code_lengths.get(key, [])
                    ),
                    # Phase 80-part1：逐周期峰值击键（键/秒）——周期内各场
                    # peakKeyStroke 原值的最大值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均速度反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和，int）——总击键数计各场
                    # 击键速率原值之和，峰值击键是周期内单场峰值击键速率的最大值；
                    # 也不是逐周期峰值速度 peakSpeed（各场 peakSpeed 原值的最大值）
                    # ——峰值速度是单场内峰值速度（字/分），峰值击键是单场内峰值
                    # 击键速率（键/秒）；与逐周期 peakSpeed 同款峰值口径（见
                    # ADR-275），仅字段不同。
                    "peakKeyStroke": self._max_peak_key_stroke(
                        daily_peak_key_strokes.get(key, [])
                    ),
                    # Phase 81-part1：逐周期平均峰值击键（键/秒）——周期内各场
                    # peakKeyStroke 原值的均值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均速度反推，不是逐周期峰值击键
                    # peakKeyStroke（周期内各场 peakKeyStroke 原值的最大值）——峰值击键是
                    # 周期内单场峰值击键速率的最大值，平均峰值击键是各场峰值的典型水平；
                    # 也不是逐周期总击键数 keyStrokes（各场 keyStroke 原值的和，int）——
                    # 总击键数计各场击键速率原值之和，平均峰值击键是各场峰值击键速率的均值；
                    # 与逐周期 avgPeakSpeed 同款均值口径（见 ADR-285），仅字段不同；
                    # 复用 Phase 80 已收集的各粒度 peak_key_strokes 列表，不新增遍历。
                    "avgPeakKeyStroke": self._mean_peak_key_stroke(
                        daily_peak_key_strokes.get(key, [])
                    ),
                    # Phase 82-part1：逐周期平均击键（键/秒）——周期内各场
                    # keyStroke 原值的均值，取整 1 位小数；无有效击键速率的周期
                    # 为 0.0，不由字数、总击键数或平均速度反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和，int）——总击键数计各场
                    # 击键速率原值之和，平均击键是各场击键速率的均值；也不是逐周期
                    # 峰值击键 peakKeyStroke（各场 peakKeyStroke 原值的最大值）——
                    # 峰值击键是单场内峰值击键速率的最大值，平均击键是各场整场击键速率
                    # 的典型水平；与逐周期 speed 同款均值口径（见 ADR-259），仅字段不同。
                    "avgKeyStroke": self._mean_key_stroke(
                        daily_key_stroke_rates.get(key, [])
                    ),
                    # Phase 84-part1：逐周期平均有效速度（字/分）——周期内各场
                    # 有效速度派生值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总耗时或平均速度反推，不是逐周期速度
                    # speed（周期内各场 speed 原值的均值）——速度是整场速度的
                    # 典型水平，有效速度是扣错后的有效速度；也不是逐周期平均
                    # 正确率 avgAccuracy（周期内各场正确率原值的均值）——正确率
                    # 是字符正确字数占比，有效速度是速度与正确率的乘积；与逐周期
                    # speed 同款均值口径（见 ADR-259），仅字段不同。
                    "avgEffectiveSpeed": self._mean_effective_speed(
                        daily_effective_speeds.get(key, [])
                    ),
                    # Phase 85-part1：逐周期峰值有效速度（字/分）——周期内各场
                    # 有效速度派生值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总耗时或平均速度反推，不是逐周期平均
                    # 有效速度 avgEffectiveSpeed（周期内各场有效速度派生值的
                    # 均值）——平均有效速度是各场有效速度的典型水平，峰值有效
                    # 速度是周期内单场最佳有效速度；也不是逐周期最高速度
                    # maxSpeed（各场 speed 原值的最大值）——最高速度是整场速度
                    # 的最大值，峰值有效速度是扣错后有效速度的最大值；与逐周期
                    # peakSpeed 同款峰值口径（见 ADR-275），仅字段不同；复用
                    # Phase 84 已收集的各粒度 effective_speeds 列表，不新增遍历。
                    "peakEffectiveSpeed": self._max_effective_speed(
                        daily_effective_speeds.get(key, [])
                    ),
                    # Phase 86-part1：逐周期峰值正确率（%）——周期内各场
                    # 正确率原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数或总耗时反推，不是逐周期正确率
                    # accuracy（周期内正确字数 / 字数）——accuracy 是周期
                    # 汇总比值，峰值正确率是各场正确率的最大值；也不是逐周期
                    # 平均正确率 avgAccuracy（周期内各场正确率原值的均值）——
                    # 平均正确率是各场正确率的典型水平，峰值正确率是周期内单场
                    # 最佳正确率；与逐周期 peakSpeed 同款峰值口径（见 ADR-275），
                    # 仅字段不同；复用 Phase 71 已收集的各粒度 accuracies 列表，
                    # 不新增遍历。
                    "peakAccuracy": self._max_accuracy(daily_accuracies.get(key, [])),
                    # Phase 87-part1：逐周期峰值打词率（%）——周期内各场
                    # wordTypingRate 原值的最大值，取整 1 位小数；无有效打词率的周期
                    # 为 0.0，不由字数或总击键数反推，不是逐周期平均打词率
                    # avgWordTypingRate（周期内各场 wordTypingRate 原值的均值）——
                    # 平均打词率是各场打词率的典型水平，峰值打词率是周期内单场
                    # 最佳打词率；与逐周期 peakSpeed 同款峰值口径（见 ADR-275），
                    # 仅字段不同；复用 Phase 77 已收集的各粒度 word_typing_rates 列表，
                    # 不新增遍历。
                    "peakWordTypingRate": self._max_word_typing_rate(
                        daily_word_typing_rates.get(key, [])
                    ),
                    # Phase 88-part1：逐周期峰值键准（%）——周期内各场
                    # keyAccuracy 原值的最大值，取整 1 位小数；无有效键准的周期
                    # 为 0.0，不由字数或正确率反推，不是逐周期平均键准
                    # keyAccuracy（周期内各场 keyAccuracy 原值的均值）——
                    # 平均键准是各场键准的典型水平，峰值键准是周期内单场
                    # 最佳键准；与逐周期 peakSpeed 同款峰值口径（见 ADR-275），
                    # 仅字段不同；复用 Phase 63 已收集的各粒度 key_accuracies 列表，
                    # 不新增遍历。
                    "peakKeyAccuracy": self._max_key_accuracy(
                        daily_key_accuracies.get(key, [])
                    ),
                    # Phase 89-part1：逐周期平均错误字数（次）——周期内各场
                    # wrongNum 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数或总错误字数反推，不是逐周期错误字
                    # errorChars（周期内各场 wrongNum 原值的和，int，见 ADR-253）——
                    # errorChars 是周期错误总量，avgErrorChars 是各场错误字数的
                    # 典型水平；与逐周期 avgKeyStroke 同款均值口径（见 ADR-311），仅字段不同。
                    "avgErrorChars": self._mean_error_chars(
                        daily_error_counts.get(key, [])
                    ),
                    # Phase 90-part1：逐周期峰值错误字数（次）——周期内各场
                    # wrongNum 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总错误字数或平均错误字数反推，不是逐周期错误字
                    # errorChars（周期内各场 wrongNum 原值的和，int，见 ADR-253）——
                    # errorChars 是周期错误总量，avgErrorChars 是各场错误字数的
                    # 典型水平，peakErrorChars 是周期内单场错误字数的最坏水平；与逐周期
                    # peakKeyStroke 同款峰值口径（见 ADR-307），仅字段不同；复用 Phase 89
                    # 已收集的各粒度 error_counts 列表，不新增收集。
                    "peakErrorChars": self._max_error_chars(
                        daily_error_counts.get(key, [])
                    ),
                    # Phase 61-part1：逐周期场次——落入该周期的记录条数，
                    # int，无记录的周期为 0，不由字数或总耗时反推。
                    "sessions": daily_sessions.get(key, 0),
                }
            )
        return result

    def _get_hourly_trend(self) -> list[dict[str, Any]]:
        records = self._load_normalized()["records"]
        hourly: dict[str, int] = defaultdict(int)
        hourly_time: dict[str, float] = defaultdict(float)
        hourly_errors: dict[str, int] = defaultdict(int)
        # Phase 89-part1：逐周期平均错误字数——落入该周期的各场 wrongNum
        # 原值（次，单场错误字数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 errorChars 同款守卫，见 ADR-253；0.0 计入均值——wrongNum
        # 记 0 是落库值本身，与平均击键同款，见 ADR-311）；均值在出项时
        # 取整 1 位小数。
        hourly_error_counts: dict[str, list[float]] = defaultdict(list)
        hourly_speeds: dict[str, list[float]] = defaultdict(list)
        # Phase 63-part1：逐周期平均键准——落入该周期的各场 keyAccuracy
        # 原值（%，与 get_summary() 的 average_key_accuracy 同口径；
        # 缺失 / 非法 / 负值不计入，与速度同款守卫）。
        hourly_key_accuracies: dict[str, list[float]] = defaultdict(list)
        # Phase 64-part1：逐周期场内峰值速度——落入该周期的各场 peakSpeed
        # 原值（字/分，单场内的峰值速度 ctx.peaks.speed；缺失 / 非法 / 负值
        # 不计入，与速度同款守卫）。
        hourly_peak_speeds: dict[str, list[float]] = defaultdict(list)
        # Phase 71-part1：逐周期平均正确率——落入该周期的各场正确率原值
        # （%，单场正确字数 / 单场字数 × 100，正确字数即已归一的单场字数
        # 减错误字数、下限钳制为 0，与 get_summary() 的 average_accuracy
        # 同口径，见 ADR-281；字数为 0 的场不计入，与速度同款守卫）。
        # 历史记录自 Phase 116-part1 起落库 accuracy（注册表 history_key
        # 为 accuracy，见 metrics.py；网关 _normalize_record 以 _safe_float
        # 归一），但趋势仍由 charNum / wrongNum 派生——Phase 116 前落库的
        # 旧记录无此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期均值
        # （与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；
        # 字数为 0 的场不计入——落库 accuracy 对无字场记 100.0
        # （SessionStat 定义），趋势口径不收该约定，见 ADR-379。
        hourly_accuracies: dict[str, list[float]] = defaultdict(list)
        # Phase 72-part1：逐周期总击键数——落入该周期的各场 keyStroke
        # 原值（次，单场击键总数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数或平均速度反推。
        hourly_key_strokes: dict[str, int] = defaultdict(int)
        # Phase 73-part1：逐周期总修正次数——落入该周期的各场 correctionCount
        # 原值（次，单场回改次数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数、总击键数或平均速度反推。
        hourly_corrections: dict[str, int] = defaultdict(int)
        # Phase 91-part1：逐周期平均修正次数——落入该周期的各场 correctionCount
        # 原值（次，单场回改次数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 corrections 不同——总量用 isinstance ≥ 0 守卫跳过非法场，
        # 均值用 _safe_int 钳制为 0 计入分母，见 ADR-329；0.0 计入均值——
        # correctionCount 记 0 是落库值本身，与平均错字同款，见 ADR-325）；
        # 均值在出项时取整 1 位小数。
        hourly_correction_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 74-part1：逐周期总退格次数——落入该周期的各场 backspaceCount
        # 原值（次，单场退格次数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数、总击键数、总修正次数或平均速度反推。
        hourly_backspaces: dict[str, int] = defaultdict(int)
        # Phase 93-part1：逐周期平均退格次数——落入该周期的各场 backspaceCount
        # 原值（次，单场退格次数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 backspaces 不同——总量用 isinstance ≥ 0 守卫跳过非法场，
        # 均值用 _safe_int 钳制为 0 计入分母，见 ADR-333；0.0 计入均值——
        # backspaceCount 记 0 是落库值本身，与平均错字同款，见 ADR-325）；
        # 均值在出项时取整 1 位小数。
        hourly_backspace_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 75-part1：逐周期总标顶次数——落入该周期的各场 biaoDingCount
        # 原值（次，单场标顶次数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数、总击键数、总修正次数、总退格次数或平均速度反推。
        hourly_biao_dings: dict[str, int] = defaultdict(int)
        # Phase 95-part1：逐周期平均标顶次数——落入该周期的各场 biaoDingCount
        # 原值（次，单场标顶次数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 biaoDings 不同——总量用 isinstance ≥ 0 守卫跳过非法场，
        # 均值用 _safe_int 钳制为 0 计入分母，见 ADR-337；0.0 计入均值——
        # biaoDingCount 记 0 是落库值本身，与平均错字同款，见 ADR-325）；
        # 均值在出项时取整 1 位小数。
        hourly_biao_ding_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 97-part1：逐周期平均耗时——落入该周期的各场 time
        # 原值（秒，单场耗时；缺失 / 非法 / 负值由 _safe_time_seconds 钳制
        # 为 0.0，与逐周期 timeSeconds 同款守卫，见 ADR-251；0.0 计入均值——
        # time 记 0 是落库值本身，与总耗时同款，见 ADR-251）；均值在出项时
        # 取整 1 位小数。
        hourly_times: dict[str, list[float]] = defaultdict(list)
        # Phase 99-part1：逐周期平均字数——落入该周期的各场 charNum
        # 原值（字，单场字数；缺失 / 非法 / 负值由 _safe_int 钳制
        # 为 0，与逐周期 chars 同款守卫，见 ADR-253；0 计入均值——
        # charNum 记 0 是落库值本身，与总量同款，见 ADR-253）；均值在出项时
        # 取整 1 位小数。
        hourly_char_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 101-part1：逐周期平均正确字数——落入该周期的各场正确字数
        # 原值（字，单场正确字数 = max(charNum - wrongNum, 0)，与逐周期
        # correctChars 同款派生口径，见 ADR-257；缺失 / 非法 / 负值由
        # _safe_int 钳制为 0，与逐周期 chars 同款守卫，见 ADR-253；0 计入均值——
        # 正确字数记 0 是派生值本身（单场全错或无字），与总量同款，见 ADR-257）；
        # 均值在出项时取整 1 位小数。
        hourly_correct_char_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 103-part1：逐周期平均单场击键总数——落入该周期的各场 keyStrokeCount
        # 原值（次，单场击键总数，见 metrics.py「键数」，Phase 103 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0，与逐周期 chars 同款守卫，见 ADR-253；
        # 0 计入均值——keyStrokeCount 记 0 是落库值本身（无击键场）与旧记录缺失的归一值，
        # 与平均修正次数同款口径，见 ADR-329；旧记录（Phase 103 前落库）无此键，归一为 0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-353；均值在出项时取整 1 位小数。
        hourly_key_stroke_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 127-part1：逐周期平均最慢字耗时——落入该周期的各场 slowestCharTime
        # 原值（秒，单场最慢字耗时，见 metrics.py「最慢字耗时」，Phase 121 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0，与逐周期 avgTime 同款守卫，见 ADR-341；
        # 0.0 计入均值——slowestCharTime 记 0.0 是落库值本身（无慢字场）与旧记录缺失的归一值，
        # 与平均耗时同款口径，见 ADR-341；旧记录（Phase 121 前落库）无此键，归一为 0.0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-401；均值在出项时取整 1 位小数。
        hourly_slowest_char_times: dict[str, list[float]] = defaultdict(list)
        # Phase 132-part1：逐周期平均最长连错——落入该周期的各场 longestWrongStreak
        # 原值（字，单场最长连错，见 metrics.py「最长连错」，Phase 128 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与逐周期 avgCorrectChars 同款守卫，见 ADR-257；
        # 0 计入均值——longestWrongStreak 记 0 是落库值本身（全错场）与旧记录缺失的归一值，
        # 与平均击键总数同款口径，见 ADR-353；旧记录（Phase 128 前落库）无此键，归一为 0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-411；均值在出项时取整 1 位小数。
        hourly_longest_wrong_streaks: dict[str, list[float]] = defaultdict(list)
        # Phase 131-part1：逐周期平均最长连对——落入该周期的各场 longestCorrectStreak
        # 原值（字，单场最长连对，见 metrics.py「最长连对」，Phase 126 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与逐周期 avgCorrectChars 同款守卫，见 ADR-257；
        # 0 计入均值——longestCorrectStreak 记 0 是落库值本身（全错场）与旧记录缺失的归一值，
        # 与平均击键总数同款口径，见 ADR-353；旧记录（Phase 126 前落库）无此键，归一为 0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-409；均值在出项时取整 1 位小数。
        hourly_longest_correct_streaks: dict[str, list[float]] = defaultdict(list)
        # Phase 76-part1：逐周期平均码长——落入该周期的各场 codeLength
        # 原值（键/字，单场击键总数 / 单场字数，见 metrics.py「码长」；
        # 缺失 / 非法 / 负值不计入，与速度同款守卫；字数为 0 的场不计入，
        # 与平均正确率同款守卫，见 ADR-289）；均值在出项时取整 2 位小数。
        hourly_code_lengths: dict[str, list[float]] = defaultdict(list)
        # Phase 77-part1：逐周期平均打词率——落入该周期的各场 wordTypingRate
        # 原值（%，词组字符数 / 总已输入字符数 × 100，见 typing_service
        # _compute_word_typing_rate；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫；字数为 0 的场不计入——无字场无已输入字符，打词率无定义，
        # 与平均正确率同款守卫，见 ADR-289）；均值在出项时取整 1 位小数。
        hourly_word_typing_rates: dict[str, list[float]] = defaultdict(list)
        # Phase 78-part1：逐周期峰值码长——落入该周期的各场 peakCodeLength
        # 原值（键/字，单场内历次码长的最小值，即最佳码长，码长越低越好，
        # 见 typing_events PeaksUpdated；缺失 / 非法 / 负值不计入，与速度
        # 同款守卫；0.0 为“无峰值”哨兵（未出现时记 0.0，见 metrics
        # _peak_code_length），不进最小值；字数为 0 的场不计入，与平均正确率
        # 同款守卫，见 ADR-289）；最小值在出项时取整 2 位小数。
        hourly_peak_code_lengths: dict[str, list[float]] = defaultdict(list)
        # Phase 80-part1：逐周期峰值击键——落入该周期的各场 peakKeyStroke
        # 原值（键/秒，单场内峰值击键速率，见 typing_events PeaksUpdated：
        # state.peak_key_stroke = max(state.peak_key_stroke, s.keyStroke)，
        # 1 秒峰值守卫；缺失 / 非法 / 负值不计入，与峰值速度同款守卫）。
        hourly_peak_key_strokes: dict[str, list[float]] = defaultdict(list)
        # Phase 82-part1：逐周期平均击键——落入该周期的各场 keyStroke
        # 原值（键/秒，单场平均击键速率，见 SessionStat.keyStroke：
        # key_stroke_count / time，time 为 0 时记 0.0；缺失 / 非法 /
        # 负值不计入，与速度同款守卫；0.0 计入均值——time 为 0 的场
        # keyStroke 记 0.0 是落库值本身，与速度同款，见 ADR-259）。
        hourly_key_stroke_rates: dict[str, list[float]] = defaultdict(list)
        # Phase 84-part1：逐周期平均有效速度——落入该周期的各场有效速度
        # 派生值（字/分，单场 speed × 单场正确率 / 100，正确率同 Phase 71
        # 派生口径：单场正确字数 / 单场字数 × 100，正确字数即已归一的单场
        # 字数减错误字数、下限钳制为 0；见 SessionStat.effectiveSpeed：
        # speed * (accuracy / 100)；历史记录自 Phase 115-part1 起落库
        # effectiveSpeed（注册表 history_key 为 effectiveSpeed，见
        # metrics.py；网关 _normalize_record 以 _safe_float 归一），但
        # 趋势仍由 speed 与 charNum / wrongNum 派生——Phase 115 前落库
        # 的旧记录无此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期
        # 均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353），
        # 不由逐周期 speed 或 avgAccuracy 反推；
        # 缺失 / 非法 / 负值 speed 不计入，与速度同款守卫；字数为 0 的场
        # 不计入——无字场正确率无定义，与平均正确率同款守卫，见 ADR-289；
        # 0.0 计入均值——speed 为 0 的场有效速度记 0.0 是派生值本身，
        # 与速度同款，见 ADR-259）。
        hourly_effective_speeds: dict[str, list[float]] = defaultdict(list)
        hourly_sessions: dict[str, int] = defaultdict(int)
        for r in records:
            dt = self._parse_record_datetime(r.get("date"))
            if dt:
                key = dt.strftime("%Y-%m-%d %H:00")
                hourly[key] += self._safe_int(r.get("charNum"))
                # Phase 99-part1：逐周期平均字数——各场 charNum 原值
                # 收集（字，单场字数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 chars 同款守卫，见 ADR-253；
                # 0.0 计入均值——charNum 记 0 是落库值本身，与总量同款，
                # 见 ADR-253）；均值在出项时取整 1 位小数。
                hourly_char_counts[key].append(
                    finite_float(self._safe_int(r.get("charNum")))
                )
                # Phase 101-part1：逐周期平均正确字数——各场正确字数原值
                # 收集（字，单场正确字数 = max(charNum - wrongNum, 0)，与逐周期
                # correctChars 同款派生口径，见 ADR-257；缺失 / 非法 / 负值由
                # _safe_int 钳制为 0，与逐周期 chars 同款守卫，见 ADR-253；
                # 0.0 计入均值——正确字数记 0 是派生值本身，与总量同款，
                # 见 ADR-257）；均值在出项时取整 1 位小数。
                hourly_correct_char_counts[key].append(
                    finite_float(
                        max(
                            self._safe_int(r.get("charNum"))
                            - self._safe_int(r.get("wrongNum")),
                            0,
                        )
                    )
                )
                # Phase 103-part1：逐周期平均单场击键总数——各场 keyStrokeCount 原值
                # 收集（次，单场击键总数；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，
                # 与平均修正次数同款守卫，见 ADR-329；0 计入均值——keyStrokeCount 记 0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                hourly_key_stroke_counts[key].append(
                    finite_float(self._safe_int(r.get("keyStrokeCount")))
                )
                # Phase 127-part1：逐周期平均最慢字耗时——各场 slowestCharTime 原值
                # 收集（秒，单场最慢字耗时；缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0 计入均值，
                # 与平均耗时同款守卫，见 ADR-341；0.0 计入均值——slowestCharTime 记 0.0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                hourly_slowest_char_times[key].append(
                    self._safe_time_seconds(r.get("slowestCharTime"))
                )
                # Phase 132-part1：逐周期平均最长连错——各场 longestWrongStreak 原值
                # 收集（字，单场最长连错；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，
                # 与平均正确字数同款守卫，见 ADR-257；0 计入均值——longestWrongStreak 记 0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                hourly_longest_wrong_streaks[key].append(
                    finite_float(self._safe_int(r.get("longestWrongStreak")))
                )
                # Phase 131-part1：逐周期平均最长连对——各场 longestCorrectStreak 原值
                # 收集（字，单场最长连对；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，
                # 与平均正确字数同款守卫，见 ADR-257；0 计入均值——longestCorrectStreak 记 0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                hourly_longest_correct_streaks[key].append(
                    finite_float(self._safe_int(r.get("longestCorrectStreak")))
                )
                hourly_sessions[key] += 1
                hourly_time[key] += self._safe_time_seconds(r.get("time"))
                # Phase 97-part1：逐周期平均耗时——各场 time 原值
                # 收集（秒，单场耗时；缺失 / 非法 / 负值由 _safe_time_seconds
                # 钳制为 0.0，与逐周期 timeSeconds 同款守卫，见 ADR-251；
                # 0.0 计入均值——time 记 0 是落库值本身，与总耗时同款，
                # 见 ADR-251）；均值在出项时取整 1 位小数。
                hourly_times[key].append(self._safe_time_seconds(r.get("time")))
                hourly_errors[key] += self._safe_int(r.get("wrongNum"))
                # Phase 89-part1：逐周期平均错误字数——各场 wrongNum 原值
                # 收集（次，单场错误字数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 errorChars 同款守卫，见 ADR-253；0.0 计入
                # 均值——wrongNum 记 0 是落库值本身，与平均击键同款，见 ADR-311）；
                # 均值在出项时取整 1 位小数。
                hourly_error_counts[key].append(
                    finite_float(self._safe_int(r.get("wrongNum")))
                )
                speed = r.get("speed")
                if isinstance(speed, (int, float)) and speed >= 0:
                    hourly_speeds[key].append(float(speed))
                # Phase 63-part1：逐周期平均键准——各场 keyAccuracy 原值
                # 收集，缺失 / 非法 / 负值不计入（与 get_summary() 的
                # average_key_accuracy 同口径）；均值在出项时取整 1 位小数。
                key_accuracy = r.get("keyAccuracy")
                if isinstance(key_accuracy, (int, float)) and key_accuracy >= 0:
                    hourly_key_accuracies[key].append(float(key_accuracy))
                # Phase 64-part1：逐周期场内峰值速度——各场 peakSpeed 原值
                # 收集，缺失 / 非法 / 负值不计入（与速度同款守卫）；最大值
                # 在出项时取整 1 位小数。
                peak_speed = r.get("peakSpeed")
                if isinstance(peak_speed, (int, float)) and peak_speed >= 0:
                    hourly_peak_speeds[key].append(float(peak_speed))
                # Phase 71-part1：逐周期平均正确率——各场正确率原值收集
                # （单场正确字数 / 单场字数 × 100，正确字数即已归一的
                # 单场字数减错误字数、下限钳制为 0，与 get_summary() 的
                # average_accuracy 同口径，见 ADR-281；字数为 0 的场
                # 不计入）；均值在出项时取整 1 位小数。
                chars = self._safe_int(r.get("charNum"))
                errors = self._safe_int(r.get("wrongNum"))
                if chars > 0:
                    hourly_accuracies[key].append(
                        100.0 * max(chars - errors, 0) / chars
                    )
                # Phase 72-part1：逐周期总击键数——各场 keyStroke 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                key_strokes = r.get("keyStroke")
                if isinstance(key_strokes, (int, float)) and key_strokes >= 0:
                    hourly_key_strokes[key] += int(key_strokes)
                # Phase 73-part1：逐周期总修正次数——各场 correctionCount 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                corrections = r.get("correctionCount")
                if isinstance(corrections, (int, float)) and corrections >= 0:
                    hourly_corrections[key] += int(corrections)
                # Phase 91-part1：逐周期平均修正次数——各场 correctionCount 原值
                # 收集（次，单场回改次数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 corrections 不同——总量用 isinstance ≥ 0 守卫
                # 跳过非法场，均值用 _safe_int 钳制为 0 计入分母，见 ADR-329；
                # 0.0 计入均值——correctionCount 记 0 是落库值本身，与平均错字
                # 同款，见 ADR-325）；均值在出项时取整 1 位小数。
                hourly_correction_counts[key].append(
                    finite_float(self._safe_int(r.get("correctionCount")))
                )
                # Phase 74-part1：逐周期总退格次数——各场 backspaceCount 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                backspaces = r.get("backspaceCount")
                if isinstance(backspaces, (int, float)) and backspaces >= 0:
                    hourly_backspaces[key] += int(backspaces)
                # Phase 93-part1：逐周期平均退格次数——各场 backspaceCount 原值
                # 收集（次，单场退格次数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 backspaces 不同——总量用 isinstance ≥ 0 守卫
                # 跳过非法场，均值用 _safe_int 钳制为 0 计入分母，见 ADR-333；
                # 0.0 计入均值——backspaceCount 记 0 是落库值本身，与平均错字
                # 同款，见 ADR-325）；均值在出项时取整 1 位小数。
                hourly_backspace_counts[key].append(
                    finite_float(self._safe_int(r.get("backspaceCount")))
                )
                # Phase 75-part1：逐周期总标顶次数——各场 biaoDingCount 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                biao_dings = r.get("biaoDingCount")
                if isinstance(biao_dings, (int, float)) and biao_dings >= 0:
                    hourly_biao_dings[key] += int(biao_dings)
                # Phase 95-part1：逐周期平均标顶次数——各场 biaoDingCount 原值
                # 收集（次，单场标顶次数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 biaoDings 不同——总量用 isinstance ≥ 0 守卫
                # 跳过非法场，均值用 _safe_int 钳制为 0 计入分母，见 ADR-337；
                # 0.0 计入均值——biaoDingCount 记 0 是落库值本身，与平均错字
                # 同款，见 ADR-325）；均值在出项时取整 1 位小数。
                hourly_biao_ding_counts[key].append(
                    finite_float(self._safe_int(r.get("biaoDingCount")))
                )
                # Phase 76-part1：逐周期平均码长——各场 codeLength 原值
                # 收集（键/字，单场击键总数 / 单场字数；缺失 / 非法 / 负值
                # 不计入，与速度同款守卫；字数为 0 的场不计入——码长在
                # 无字场上无定义，SessionStat.codeLength 此时为哨兵 0.0，
                # 与平均正确率同款守卫，见 ADR-289）；均值在出项时取整
                # 2 位小数。
                code_length = r.get("codeLength")
                if (
                    chars > 0
                    and isinstance(code_length, (int, float))
                    and code_length >= 0
                ):
                    hourly_code_lengths[key].append(float(code_length))
                # Phase 77-part1：逐周期平均打词率——各场 wordTypingRate 原值
                # 收集（%，词组字符数 / 总已输入字符数 × 100；缺失 / 非法 /
                # 负值不计入，与速度同款守卫；字数为 0 的场不计入——无字场
                # 无已输入字符，打词率无定义，与平均正确率同款守卫，见 ADR-289）；
                # 均值在出项时取整 1 位小数。
                word_typing_rate = r.get("wordTypingRate")
                if (
                    chars > 0
                    and isinstance(word_typing_rate, (int, float))
                    and word_typing_rate >= 0
                ):
                    hourly_word_typing_rates[key].append(float(word_typing_rate))
                # Phase 78-part1：逐周期峰值码长——各场 peakCodeLength 原值
                # 收集（键/字，单场内历次码长的最小值；缺失 / 非法 / 负值
                # 不计入，与速度同款守卫；0.0 为“无峰值”哨兵，不进最小值；
                # 字数为 0 的场不计入——无字场峰值无定义，与平均正确率
                # 同款守卫，见 ADR-289）；最小值在出项时取整 2 位小数。
                peak_code_length = r.get("peakCodeLength")
                if (
                    chars > 0
                    and isinstance(peak_code_length, (int, float))
                    and peak_code_length > 0
                ):
                    hourly_peak_code_lengths[key].append(float(peak_code_length))
                # Phase 80-part1：逐周期峰值击键——各场 peakKeyStroke 原值
                # 收集（键/秒，单场内峰值击键速率，见 typing_events
                # PeaksUpdated；缺失 / 非法 / 负值不计入，与峰值速度同款
                # 守卫）；最大值在出项时取整 1 位小数。
                peak_key_stroke = r.get("peakKeyStroke")
                if isinstance(peak_key_stroke, (int, float)) and peak_key_stroke >= 0:
                    hourly_peak_key_strokes[key].append(float(peak_key_stroke))
                # Phase 82-part1：逐周期平均击键——各场 keyStroke 原值
                # 收集（键/秒，单场平均击键速率，见 SessionStat.keyStroke；
                # 缺失 / 非法 / 负值不计入，与速度同款守卫；0.0 计入均值）；
                # 均值在出项时取整 1 位小数。
                key_stroke = r.get("keyStroke")
                if isinstance(key_stroke, (int, float)) and key_stroke >= 0:
                    hourly_key_stroke_rates[key].append(float(key_stroke))
                # Phase 84-part1：逐周期平均有效速度——各场有效速度派生值
                # 收集（字/分，单场 speed × 单场正确率 / 100，正确率同
                # Phase 71 派生口径；speed 缺失 / 非法 / 负值不计入，与
                # 速度同款守卫；字数为 0 的场不计入，与平均正确率同款守卫，
                # 见 ADR-289；0.0 计入均值）；均值在出项时取整 1 位小数。
                if chars > 0 and isinstance(speed, (int, float)) and speed >= 0:
                    hourly_effective_speeds[key].append(
                        float(speed) * max(chars - errors, 0) / chars
                    )

        today_start = datetime.combine(self._today(), time.min)
        result = []
        for i in range(24):
            hour = today_start + timedelta(hours=i)
            key = hour.strftime("%Y-%m-%d %H:00")
            result.append(
                {
                    "date": key,
                    "period": "hour",
                    "chars": hourly.get(key, 0),
                    "timeSeconds": round(hourly_time.get(key, 0.0), 1),
                    "errorChars": hourly_errors.get(key, 0),
                    "correctChars": max(
                        0, hourly.get(key, 0) - hourly_errors.get(key, 0)
                    ),
                    # Phase 55-part1：逐周期正确率（%）——已归一的正确字数 /
                    # 字数，取整 1 位小数；无字周期为 0.0，不由字数或平均
                    # 速度反推，与设置页按日趋势错误率分图同款百分比口径。
                    "accuracy": self._accuracy(
                        hourly.get(key, 0), hourly_errors.get(key, 0)
                    ),
                    # Phase 56-part1：逐周期速度（字/分）——周期内各场
                    # speed 原值的均值，取整 1 位小数；无有效速度的周期
                    # 为 0.0，不由字数或总耗时反推。
                    "speed": self._mean_speed(hourly_speeds.get(key, [])),
                    # Phase 62-part1：逐周期最高速度（字/分）——周期内各场
                    # speed 原值的最大值，取整 1 位小数；无有效速度的周期
                    # 为 0.0，与 get_summary() 的 max_speed 同口径。
                    "maxSpeed": self._max_speed(hourly_speeds.get(key, [])),
                    # Phase 63-part1：逐周期平均键准（%）——周期内各场
                    # keyAccuracy 原值的均值，取整 1 位小数；无有效键准
                    # 的周期为 0.0，不由字数或正确率反推，与 get_summary()
                    # 的 average_key_accuracy 同口径（各场 keyAccuracy
                    # 原值取均值；不是字符正确率 accuracy——键准是击键
                    # 准确率，正确率是字符正确字数占比，见 ADR-273）。
                    "keyAccuracy": self._mean_key_accuracy(
                        hourly_key_accuracies.get(key, [])
                    ),
                    # Phase 64-part1：逐周期场内峰值速度（字/分）——周期内各场
                    # peakSpeed 原值的最大值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数或总耗时反推，不是最高速度 maxSpeed
                    # （各场 speed 原值的最大值，见 ADR-271）——peakSpeed 是
                    # 单场内的峰值速度（ctx.peaks.speed），maxSpeed 是单场
                    # 整体速度 speed 的周期最大值，见 ADR-275。
                    "peakSpeed": self._max_peak_speed(hourly_peak_speeds.get(key, [])),
                    # Phase 69-part1：逐周期平均峰值速度（字/分）——周期内各场
                    # peakSpeed 原值的均值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数或总耗时反推，不是场内峰值速度
                    # peakSpeed（周期内各场 peakSpeed 原值的最大值）。
                    "avgPeakSpeed": self._mean_peak_speed(
                        hourly_peak_speeds.get(key, [])
                    ),
                    # Phase 71-part1：逐周期平均正确率（%）——周期内各场
                    # 正确率原值的均值，取整 1 位小数；无有效正确率的周期
                    # 为 0.0，不由字数或总耗时反推，不是逐周期正确率
                    # accuracy（周期内正确字数 / 字数，见 ADR-257）——
                    # accuracy 是周期汇总比值，avgAccuracy 是各场正确率
                    # 取均值；与逐周期 keyAccuracy 同款均值口径（见
                    # ADR-273），仅字段不同。
                    "avgAccuracy": self._mean_accuracy(hourly_accuracies.get(key, [])),
                    # Phase 72-part1：逐周期总击键数（次）——周期内各场
                    # keyStroke 原值的和，int；无有效击键的周期为 0，
                    # 不由字数或平均速度反推，不是逐周期字数 chars
                    # （各场 charNum 原值的和）——字数计字符，击键数计
                    # 按键（含退格等修正键）。
                    "keyStrokes": hourly_key_strokes.get(key, 0),
                    # Phase 73-part1：逐周期总修正次数（次）——周期内各场
                    # correctionCount 原值的和，int；无有效修正的周期为 0，
                    # 不由字数、总击键数或平均速度反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和）——击键数计按键
                    # （含退格等修正键），修正次数只计回改动作。
                    "corrections": hourly_corrections.get(key, 0),
                    # Phase 91-part1：逐周期平均修正次数（次）——周期内各场
                    # correctionCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数或总修正次数反推，不是逐周期总修正次数
                    # corrections（各场 correctionCount 原值的和，int，见 ADR-293）——
                    # corrections 是周期修正总量，avgCorrections 是各场修正次数的
                    # 典型水平；与逐周期 avgErrorChars 同款均值口径（见 ADR-325），仅字段不同；
                    # 新增各粒度 correction_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 corrections 的 isinstance ≥ 0 守卫不同，
                    # 见 ADR-329）。
                    "avgCorrections": self._mean_corrections(
                        hourly_correction_counts.get(key, [])
                    ),
                    # Phase 92-part1：逐周期峰值修正次数（次）——周期内各场
                    # correctionCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数或平均修正次数反推，不是逐周期总修正次数
                    # corrections（各场 correctionCount 原值的和，int，见 ADR-293）——
                    # corrections 是周期修正总量，avgCorrections 是各场修正次数的
                    # 典型水平，peakCorrections 是周期内单场修正次数的最坏水平；与逐周期
                    # peakErrorChars 同款峰值口径（见 ADR-327），仅字段不同；复用 Phase 91
                    # 已收集的各粒度 correction_counts 列表，不新增收集。
                    "peakCorrections": self._max_corrections(
                        hourly_correction_counts.get(key, [])
                    ),
                    # Phase 74-part1：逐周期总退格次数（次）——周期内各场
                    # backspaceCount 原值的和，int；无有效退格的周期为 0，
                    # 不由字数、总击键数、总修正次数或平均速度反推，不是逐周期总修正次数
                    # corrections（各场 correctionCount 原值的和）——修正次数只计回改动作，
                    # 退格次数只计退格键。
                    "backspaces": hourly_backspaces.get(key, 0),
                    # Phase 93-part1：逐周期平均退格次数（次）——周期内各场
                    # backspaceCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数或总退格次数反推，不是逐周期总退格次数
                    # backspaces（各场 backspaceCount 原值的和，int，见 ADR-295）——
                    # backspaces 是周期退格总量，avgBackspaces 是各场退格次数的
                    # 典型水平；与逐周期 avgCorrections 同款均值口径（见 ADR-329），仅字段不同；
                    # 新增各粒度 backspace_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 backspaces 的 isinstance ≥ 0 守卫不同，
                    # 见 ADR-333）。
                    "avgBackspaces": self._mean_backspaces(
                        hourly_backspace_counts.get(key, [])
                    ),
                    # Phase 94-part1：逐周期峰值退格次数（次）——周期内各场
                    # backspaceCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数或平均退格次数反推，不是逐周期总退格次数
                    # backspaces（各场 backspaceCount 原值的和，int，见 ADR-295）——
                    # backspaces 是周期退格总量，avgBackspaces 是各场退格次数的
                    # 典型水平，peakBackspaces 是周期内单场退格次数的最坏水平；与逐周期
                    # peakCorrections 同款峰值口径（见 ADR-331），仅字段不同；复用 Phase 93
                    # 已收集的各粒度 backspace_counts 列表，不新增收集。
                    "peakBackspaces": self._max_backspaces(
                        hourly_backspace_counts.get(key, [])
                    ),
                    # Phase 75-part1：逐周期总标顶次数（次）——周期内各场
                    # biaoDingCount 原值的和，int；无有效标顶的周期为 0，
                    # 不由字数、总击键数、总修正次数、总退格次数或平均速度反推，不是逐周期总退格次数
                    # backspaces（各场 backspaceCount 原值的和）——退格次数只计退格键，
                    # 标顶次数只计标点顶字上屏。
                    "biaoDings": hourly_biao_dings.get(key, 0),
                    # Phase 95-part1：逐周期平均标顶次数（次）——周期内各场
                    # biaoDingCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数或总标顶次数反推，不是逐周期总标顶次数
                    # biaoDings（各场 biaoDingCount 原值的和，int，见 ADR-295）——
                    # biaoDings 是周期标顶总量，avgBiaoDings 是各场标顶次数的
                    # 典型水平；与逐周期 avgCorrections 同款均值口径（见 ADR-329），仅字段不同；
                    # 新增各粒度 biao_ding_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 biaoDings 的 isinstance ≥ 0 守卫不同，
                    # 见 ADR-337）。
                    "avgBiaoDings": self._mean_biao_dings(
                        hourly_biao_ding_counts.get(key, [])
                    ),
                    # Phase 96-part1：逐周期峰值标顶次数（次）——周期内各场
                    # biaoDingCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总标顶次数
                    # biaoDings（各场 biaoDingCount 原值的和，int，见 ADR-295）——
                    # biaoDings 是周期标顶总量，avgBiaoDings 是各场标顶次数的
                    # 典型水平，peakBiaoDings 是周期内单场标顶次数的最坏水平；与逐周期
                    # peakBackspaces 同款峰值口径（见 ADR-335），仅字段不同；复用 Phase 95
                    # 已收集的各粒度 biao_ding_counts 列表，不新增收集。
                    "peakBiaoDings": self._max_biao_dings(
                        hourly_biao_ding_counts.get(key, [])
                    ),
                    # Phase 97-part1：逐周期平均耗时（秒）——周期内各场
                    # time 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总耗时
                    # timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgTime 是各场耗时的
                    # 典型水平；与逐周期 avgBiaoDings 同款均值口径（见 ADR-337），仅字段不同；新增各粒度
                    # times 收集列表（缺失 / 非法 / 负值由 _safe_time_seconds
                    # 钳制为 0.0 计入分母，与总量 timeSeconds 的守卫相同——
                    # 总量亦用 _safe_time_seconds 累加，见 ADR-251，均值 × 场次恒等于总耗时）。
                    "avgTime": self._mean_time(hourly_times.get(key, [])),
                    # Phase 98-part1：逐周期峰值耗时（秒）——周期内各场
                    # time 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总耗时
                    # timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，peakTime 是周期内单场耗时的
                    # 最坏水平；与逐周期 peakBiaoDings 同款峰值口径（见 ADR-339），仅字段不同；复用 Phase 97
                    # 已收集的各粒度 times 列表，不新增收集（缺失 / 非法 / 负值由 _safe_time_seconds
                    # 钳制为 0.0 计入峰值，与总量 timeSeconds 的守卫相同——
                    # 总量亦用 _safe_time_seconds 累加，见 ADR-251；0.0 不影响最大值）。
                    "peakTime": self._max_time(hourly_times.get(key, [])),
                    # Phase 99-part1：逐周期平均字数（字）——周期内各场
                    # charNum 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数
                    # chars（各场 charNum 原值的和，int）——
                    # chars 是周期字数总量，avgChars 是各场字数的
                    # 典型水平；与逐周期 avgTime 同款均值口径（见 ADR-341），仅字段不同；新增各粒度
                    # char_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253，均值 × 场次恒等于总字数）。
                    "avgChars": self._mean_chars(hourly_char_counts.get(key, [])),
                    # Phase 100-part1：逐周期峰值字数（字）——周期内各场
                    # charNum 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数
                    # chars（各场 charNum 原值的和，int）——
                    # chars 是周期字数总量，peakChars 是周期内单场字数的
                    # 最高水平；与逐周期 peakTime 同款峰值口径（见 ADR-343），仅字段不同；复用 Phase 99
                    # 已收集的各粒度 char_counts 列表，不新增收集（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入峰值，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253；0.0 不影响最大值）。
                    "peakChars": self._max_chars(hourly_char_counts.get(key, [])),
                    # Phase 101-part1：逐周期平均正确字数（字）——周期内各场
                    # 正确字数原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
                    # correctChars（各场正确字数原值的和，int）——
                    # correctChars 是周期正确字数总量，avgCorrectChars 是各场正确字数的
                    # 典型水平；与逐周期 avgChars 同款均值口径（见 ADR-345），仅字段不同；新增各粒度
                    # correct_char_counts 收集列表（单场正确字数 = max(charNum -
                    # wrongNum, 0)，与总量 correctChars 同款派生口径，见 ADR-257；缺失 /
                    # 非法 / 负值由 _safe_int 钳制为 0 计入分母，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253，均值 × 场次恒等于总正确字数）。
                    "avgCorrectChars": self._mean_correct_chars(
                        hourly_correct_char_counts.get(key, [])
                    ),
                    # Phase 102-part1：逐周期峰值正确字数（字）——周期内各场
                    # 正确字数原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
                    # correctChars（各场正确字数原值的和，int）——
                    # correctChars 是周期正确字数总量，peakCorrectChars 是各场正确字数的
                    # 最高水平；与逐周期 peakChars 同款峰值口径（见 ADR-347），仅字段不同；复用 Phase 101
                    # 已收集的各粒度 correct_char_counts 列表，不新增收集（单场正确字数 = max(charNum -
                    # wrongNum, 0)，与总量 correctChars 同款派生口径，见 ADR-257；缺失 /
                    # 非法 / 负值由 _safe_int 钳制为 0 计入峰值，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253；0.0 不影响最大值）。
                    "peakCorrectChars": self._max_correct_chars(
                        hourly_correct_char_counts.get(key, [])
                    ),
                    # Phase 103-part1：逐周期平均单场击键总数（次）——周期内各场
                    # keyStrokeCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # keyStrokes（各场 keyStroke 速率原值的和，int，见 ADR-283）——
                    # keyStrokes 是周期击键速率总量，avgKeyStrokeCount 是各场击键总数的
                    # 典型水平；与逐周期 avgCorrectChars 同款均值口径（见 ADR-349），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均修正次数同款守卫，见 ADR-329；
                    # 均值 × 场次恒等于总击键总数（取整 1 位小数后至多差 0.05 × 场次，见 ADR-353）。
                    "avgKeyStrokeCount": self._mean_key_stroke_count(
                        hourly_key_stroke_counts.get(key, [])
                    ),
                    # Phase 104-part1：逐周期峰值单场击键总数（次）——周期内各场
                    # keyStrokeCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # keyStrokes（各场 keyStroke 速率原值的和，int，见 ADR-283）——
                    # keyStrokes 是周期击键速率总量，peakKeyStrokeCount 是各场击键总数的
                    # 最高水平；与逐周期 peakCorrectChars 同款峰值口径（见 ADR-351），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入峰值，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加（见 ADR-253），0.0 不影响最大值；复用 Phase 103
                    # 已收集的各粒度 key_stroke_counts 列表，不新增收集；
                    # 峰值恒 ≥ 平均击键总数、恒 ≤ 周期击键总数之和（见 ADR-355）。
                    "peakKeyStrokeCount": self._max_key_stroke_count(
                        hourly_key_stroke_counts.get(key, [])
                    ),
                    # Phase 105-part1：逐周期总击键总数（次）——周期内各场
                    # keyStrokeCount 原值之和，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # keyStrokes（各场 keyStroke 速率原值的和，int，见 ADR-283）——
                    # keyStrokes 是周期击键速率总量，totalKeyStrokeCount 是各场击键总数的
                    # 总量；与逐周期 correctChars 同款总量口径（见 ADR-257），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入总量，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加（见 ADR-253）；复用 Phase 103
                    # 已收集的各粒度 key_stroke_counts 列表，不新增收集；
                    # 总量恒 = 平均击键总数 × 场次（取整 1 位小数后至多差 0.05 × 场次，见 ADR-357）、恒 ≥ 峰值击键总数。
                    "totalKeyStrokeCount": self._total_key_stroke_count(
                        hourly_key_stroke_counts.get(key, [])
                    ),
                    # Phase 127-part1：逐周期平均最慢字耗时（秒）——周期内各场
                    # slowestCharTime 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgSlowestCharTime 是各场最慢字耗时的
                    # 典型水平；与逐周期 avgTime 同款均值口径（见 ADR-341），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0 计入均值，与平均耗时同款守卫，见 ADR-341；
                    # 均值 × 场次恒等于单场最慢字耗时之和（取整 1 位小数后至多差 0.05 × 场次，见 ADR-401）。
                    "avgSlowestCharTime": self._mean_slowest_char_time(
                        hourly_slowest_char_times.get(key, [])
                    ),
                    # Phase 132-part1：逐周期平均最长连错（字）——周期内各场
                    # longestWrongStreak 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgLongestWrongStreak 是各场最长连错的
                    # 典型水平；与逐周期 avgCorrectChars 同款均值口径（见 ADR-257），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均正确字数同款守卫，见 ADR-257；
                    # 均值 × 场次恒等于单场最长连错之和（取整 1 位小数后至多差 0.05 × 场次，见 ADR-411）。
                    "avgLongestWrongStreak": self._mean_longest_wrong_streak(
                        hourly_longest_wrong_streaks.get(key, [])
                    ),
                    # Phase 131-part1：逐周期平均最长连对（字）——周期内各场
                    # longestCorrectStreak 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgLongestCorrectStreak 是各场最长连对的
                    # 典型水平；与逐周期 avgCorrectChars 同款均值口径（见 ADR-257），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均正确字数同款守卫，见 ADR-257；
                    # 均值 × 场次恒等于单场最长连对之和（取整 1 位小数后至多差 0.05 × 场次，见 ADR-409）。
                    "avgLongestCorrectStreak": self._mean_longest_correct_streak(
                        hourly_longest_correct_streaks.get(key, [])
                    ),
                    # Phase 133-part1：逐周期峰值最长连对（字）——周期内各场
                    # longestCorrectStreak 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，peakLongestCorrectStreak 是各场最长连对的
                    # 最高水平；与逐周期 peakCorrectChars 同款峰值口径（见 ADR-351），仅字段不同；复用 Phase 131
                    # 已收集的各粒度 longest_correct_streaks 列表，不新增收集（单场最长连对 =
                    # r.get("longestCorrectStreak")，缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0，不影响最大值，与平均正确字数同款守卫，见 ADR-257；旧记录无此键亦归一为 0，不影响最大值，见 ADR-413）；
                    # 峰值恒 ≥ 同周期平均最长连对、恒 ≤ 单场最长连对之和（见 ADR-413）。
                    "peakLongestCorrectStreak": self._max_longest_correct_streak(
                        hourly_longest_correct_streaks.get(key, [])
                    ),
                    # Phase 76-part1：逐周期平均码长（键/字）——周期内各场
                    # codeLength 原值的均值，取整 2 位小数；无有效码长的周期
                    # 为 0.0，不由字数或总击键数反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和）——击键数计按键
                    # 总数，码长是每字的平均击键数；与逐周期 avgAccuracy
                    # 同款均值口径（见 ADR-289），仅字段与取整位数不同。
                    "avgCodeLength": self._mean_code_length(
                        hourly_code_lengths.get(key, [])
                    ),
                    # Phase 77-part1：逐周期平均打词率（%）——周期内各场
                    # wordTypingRate 原值的均值，取整 1 位小数；无有效打词率的周期
                    # 为 0.0，不由字数、总击键数或平均码长反推，不是逐周期平均码长
                    # avgCodeLength（周期内各场 codeLength 原值的均值）——码长是每字
                    # 的平均击键数，打词率是词组字符占总已输入字符的比率；与逐周期
                    # avgAccuracy 同款均值口径（见 ADR-289），仅字段不同。
                    "avgWordTypingRate": self._mean_word_typing_rate(
                        hourly_word_typing_rates.get(key, [])
                    ),
                    # Phase 78-part1：逐周期峰值码长（键/字）——周期内各场
                    # peakCodeLength 原值的最小值，取整 2 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均码长反推，不是逐周期平均码长
                    # avgCodeLength（周期内各场 codeLength 原值的均值）——平均码长是
                    # 各场整场码长的典型水平，峰值码长是周期内单场最佳码长（码长越低
                    # 越好，见 typing_events PeaksUpdated）；与逐周期 peakSpeed
                    # 同款峰值口径（见 ADR-275），仅聚合方向不同（速度取最大、
                    # 码长取最小）。
                    "peakCodeLength": self._min_peak_code_length(
                        hourly_peak_code_lengths.get(key, [])
                    ),
                    # Phase 79-part1：逐周期平均峰值码长（键/字）——周期内各场
                    # peakCodeLength 原值的均值，取整 2 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均码长反推，不是逐周期峰值码长
                    # peakCodeLength（周期内各场 peakCodeLength 原值的最小值）——峰值码长是
                    # 周期内单场最佳码长，平均峰值码长是各场峰值的典型水平（码长越低
                    # 越好，见 typing_events PeaksUpdated）；与逐周期 avgPeakSpeed
                    # 同款均值口径（见 ADR-285），仅字段不同。
                    "avgPeakCodeLength": self._mean_peak_code_length(
                        hourly_peak_code_lengths.get(key, [])
                    ),
                    # Phase 80-part1：逐周期峰值击键（键/秒）——周期内各场
                    # peakKeyStroke 原值的最大值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均速度反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和，int）——总击键数计各场
                    # 击键速率原值之和，峰值击键是周期内单场峰值击键速率的最大值；
                    # 也不是逐周期峰值速度 peakSpeed（各场 peakSpeed 原值的最大值）
                    # ——峰值速度是单场内峰值速度（字/分），峰值击键是单场内峰值
                    # 击键速率（键/秒）；与逐周期 peakSpeed 同款峰值口径（见
                    # ADR-275），仅字段不同。
                    "peakKeyStroke": self._max_peak_key_stroke(
                        hourly_peak_key_strokes.get(key, [])
                    ),
                    # Phase 81-part1：逐周期平均峰值击键（键/秒）——周期内各场
                    # peakKeyStroke 原值的均值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均速度反推，不是逐周期峰值击键
                    # peakKeyStroke（周期内各场 peakKeyStroke 原值的最大值）——峰值击键是
                    # 周期内单场峰值击键速率的最大值，平均峰值击键是各场峰值的典型水平；
                    # 也不是逐周期总击键数 keyStrokes（各场 keyStroke 原值的和，int）——
                    # 总击键数计各场击键速率原值之和，平均峰值击键是各场峰值击键速率的均值；
                    # 与逐周期 avgPeakSpeed 同款均值口径（见 ADR-285），仅字段不同；
                    # 复用 Phase 80 已收集的各粒度 peak_key_strokes 列表，不新增遍历。
                    "avgPeakKeyStroke": self._mean_peak_key_stroke(
                        hourly_peak_key_strokes.get(key, [])
                    ),
                    # Phase 82-part1：逐周期平均击键（键/秒）——周期内各场
                    # keyStroke 原值的均值，取整 1 位小数；无有效击键速率的周期
                    # 为 0.0，不由字数、总击键数或平均速度反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和，int）——总击键数计各场
                    # 击键速率原值之和，平均击键是各场击键速率的均值；也不是逐周期
                    # 峰值击键 peakKeyStroke（各场 peakKeyStroke 原值的最大值）——
                    # 峰值击键是单场内峰值击键速率的最大值，平均击键是各场整场击键速率
                    # 的典型水平；与逐周期 speed 同款均值口径（见 ADR-259），仅字段不同。
                    "avgKeyStroke": self._mean_key_stroke(
                        hourly_key_stroke_rates.get(key, [])
                    ),
                    # Phase 84-part1：逐周期平均有效速度（字/分）——周期内各场
                    # 有效速度派生值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总耗时或平均速度反推，不是逐周期速度
                    # speed（周期内各场 speed 原值的均值）——速度是整场速度的
                    # 典型水平，有效速度是扣错后的有效速度；也不是逐周期平均
                    # 正确率 avgAccuracy（周期内各场正确率原值的均值）——正确率
                    # 是字符正确字数占比，有效速度是速度与正确率的乘积；与逐周期
                    # speed 同款均值口径（见 ADR-259），仅字段不同。
                    "avgEffectiveSpeed": self._mean_effective_speed(
                        hourly_effective_speeds.get(key, [])
                    ),
                    # Phase 85-part1：逐周期峰值有效速度（字/分）——周期内各场
                    # 有效速度派生值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总耗时或平均速度反推，不是逐周期平均
                    # 有效速度 avgEffectiveSpeed（周期内各场有效速度派生值的
                    # 均值）——平均有效速度是各场有效速度的典型水平，峰值有效
                    # 速度是周期内单场最佳有效速度；也不是逐周期最高速度
                    # maxSpeed（各场 speed 原值的最大值）——最高速度是整场速度
                    # 的最大值，峰值有效速度是扣错后有效速度的最大值；与逐周期
                    # peakSpeed 同款峰值口径（见 ADR-275），仅字段不同；复用
                    # Phase 84 已收集的各粒度 effective_speeds 列表，不新增遍历。
                    "peakEffectiveSpeed": self._max_effective_speed(
                        hourly_effective_speeds.get(key, [])
                    ),
                    # Phase 86-part1：逐周期峰值正确率（%）——周期内各场
                    # 正确率原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数或总耗时反推，不是逐周期正确率
                    # accuracy（周期内正确字数 / 字数）——accuracy 是周期
                    # 汇总比值，峰值正确率是各场正确率的最大值；也不是逐周期
                    # 平均正确率 avgAccuracy（周期内各场正确率原值的均值）——
                    # 平均正确率是各场正确率的典型水平，峰值正确率是周期内单场
                    # 最佳正确率；与逐周期 peakSpeed 同款峰值口径（见 ADR-275），
                    # 仅字段不同；复用 Phase 71 已收集的各粒度 accuracies 列表，
                    # 不新增遍历。
                    "peakAccuracy": self._max_accuracy(hourly_accuracies.get(key, [])),
                    # Phase 87-part1：逐周期峰值打词率（%）——周期内各场
                    # wordTypingRate 原值的最大值，取整 1 位小数；无有效打词率的周期
                    # 为 0.0，不由字数或总击键数反推，不是逐周期平均打词率
                    # avgWordTypingRate（周期内各场 wordTypingRate 原值的均值）——
                    # 平均打词率是各场打词率的典型水平，峰值打词率是周期内单场
                    # 最佳打词率；与逐周期 peakSpeed 同款峰值口径（见 ADR-275），
                    # 仅字段不同；复用 Phase 77 已收集的各粒度 word_typing_rates 列表，
                    # 不新增遍历。
                    "peakWordTypingRate": self._max_word_typing_rate(
                        hourly_word_typing_rates.get(key, [])
                    ),
                    # Phase 88-part1：逐周期峰值键准（%）——周期内各场
                    # keyAccuracy 原值的最大值，取整 1 位小数；无有效键准的周期
                    # 为 0.0，不由字数或正确率反推，不是逐周期平均键准
                    # keyAccuracy（周期内各场 keyAccuracy 原值的均值）——
                    # 平均键准是各场键准的典型水平，峰值键准是周期内单场
                    # 最佳键准；与逐周期 peakSpeed 同款峰值口径（见 ADR-275），
                    # 仅字段不同；复用 Phase 63 已收集的各粒度 key_accuracies 列表，
                    # 不新增遍历。
                    "peakKeyAccuracy": self._max_key_accuracy(
                        hourly_key_accuracies.get(key, [])
                    ),
                    # Phase 89-part1：逐周期平均错误字数（次）——周期内各场
                    # wrongNum 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数或总错误字数反推，不是逐周期错误字
                    # errorChars（周期内各场 wrongNum 原值的和，int，见 ADR-253）——
                    # errorChars 是周期错误总量，avgErrorChars 是各场错误字数的
                    # 典型水平；与逐周期 avgKeyStroke 同款均值口径（见 ADR-311），仅字段不同。
                    "avgErrorChars": self._mean_error_chars(
                        hourly_error_counts.get(key, [])
                    ),
                    # Phase 90-part1：逐周期峰值错误字数（次）——周期内各场
                    # wrongNum 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总错误字数或平均错误字数反推，不是逐周期错误字
                    # errorChars（周期内各场 wrongNum 原值的和，int，见 ADR-253）——
                    # errorChars 是周期错误总量，avgErrorChars 是各场错误字数的
                    # 典型水平，peakErrorChars 是周期内单场错误字数的最坏水平；与逐周期
                    # peakKeyStroke 同款峰值口径（见 ADR-307），仅字段不同；复用 Phase 89
                    # 已收集的各粒度 error_counts 列表，不新增收集。
                    "peakErrorChars": self._max_error_chars(
                        hourly_error_counts.get(key, [])
                    ),
                    "sessions": hourly_sessions.get(key, 0),
                }
            )
        return result

    def _get_weekly_trend(self, weeks: int = 12) -> list[dict[str, Any]]:
        records = self._load_normalized()["records"]
        weekly: dict[str, int] = defaultdict(int)
        weekly_time: dict[str, float] = defaultdict(float)
        weekly_errors: dict[str, int] = defaultdict(int)
        # Phase 89-part1：逐周期平均错误字数——落入该周期的各场 wrongNum
        # 原值（次，单场错误字数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 errorChars 同款守卫，见 ADR-253；0.0 计入均值——wrongNum
        # 记 0 是落库值本身，与平均击键同款，见 ADR-311）；均值在出项时
        # 取整 1 位小数。
        weekly_error_counts: dict[str, list[float]] = defaultdict(list)
        weekly_speeds: dict[str, list[float]] = defaultdict(list)
        # Phase 63-part1：逐周期平均键准——落入该周期的各场 keyAccuracy
        # 原值（%，与 get_summary() 的 average_key_accuracy 同口径；
        # 缺失 / 非法 / 负值不计入，与速度同款守卫）。
        weekly_key_accuracies: dict[str, list[float]] = defaultdict(list)
        # Phase 64-part1：逐周期场内峰值速度——落入该周期的各场 peakSpeed
        # 原值（字/分，单场内的峰值速度 ctx.peaks.speed；缺失 / 非法 / 负值
        # 不计入，与速度同款守卫）。
        weekly_peak_speeds: dict[str, list[float]] = defaultdict(list)
        # Phase 71-part1：逐周期平均正确率——落入该周期的各场正确率原值
        # （%，单场正确字数 / 单场字数 × 100，正确字数即已归一的单场字数
        # 减错误字数、下限钳制为 0，与 get_summary() 的 average_accuracy
        # 同口径，见 ADR-281；字数为 0 的场不计入，与速度同款守卫）。
        # 历史记录自 Phase 116-part1 起落库 accuracy（注册表 history_key
        # 为 accuracy，见 metrics.py；网关 _normalize_record 以 _safe_float
        # 归一），但趋势仍由 charNum / wrongNum 派生——Phase 116 前落库的
        # 旧记录无此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期均值
        # （与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；
        # 字数为 0 的场不计入——落库 accuracy 对无字场记 100.0
        # （SessionStat 定义），趋势口径不收该约定，见 ADR-379。
        weekly_accuracies: dict[str, list[float]] = defaultdict(list)
        # Phase 72-part1：逐周期总击键数——落入该周期的各场 keyStroke
        # 原值（次，单场击键总数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数或平均速度反推。
        weekly_key_strokes: dict[str, int] = defaultdict(int)
        # Phase 73-part1：逐周期总修正次数——落入该周期的各场 correctionCount
        # 原值（次，单场回改次数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数、总击键数或平均速度反推。
        weekly_corrections: dict[str, int] = defaultdict(int)
        # Phase 91-part1：逐周期平均修正次数——落入该周期的各场 correctionCount
        # 原值（次，单场回改次数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 corrections 不同——总量用 isinstance ≥ 0 守卫跳过非法场，
        # 均值用 _safe_int 钳制为 0 计入分母，见 ADR-329；0.0 计入均值——
        # correctionCount 记 0 是落库值本身，与平均错字同款，见 ADR-325）；
        # 均值在出项时取整 1 位小数。
        weekly_correction_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 74-part1：逐周期总退格次数——落入该周期的各场 backspaceCount
        # 原值（次，单场退格次数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数、总击键数、总修正次数或平均速度反推。
        weekly_backspaces: dict[str, int] = defaultdict(int)
        # Phase 93-part1：逐周期平均退格次数——落入该周期的各场 backspaceCount
        # 原值（次，单场退格次数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 backspaces 不同——总量用 isinstance ≥ 0 守卫跳过非法场，
        # 均值用 _safe_int 钳制为 0 计入分母，见 ADR-333；0.0 计入均值——
        # backspaceCount 记 0 是落库值本身，与平均错字同款，见 ADR-325）；
        # 均值在出项时取整 1 位小数。
        weekly_backspace_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 75-part1：逐周期总标顶次数——落入该周期的各场 biaoDingCount
        # 原值（次，单场标顶次数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数、总击键数、总修正次数、总退格次数或平均速度反推。
        weekly_biao_dings: dict[str, int] = defaultdict(int)
        # Phase 95-part1：逐周期平均标顶次数——落入该周期的各场 biaoDingCount
        # 原值（次，单场标顶次数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 biaoDings 不同——总量用 isinstance ≥ 0 守卫跳过非法场，
        # 均值用 _safe_int 钳制为 0 计入分母，见 ADR-337；0.0 计入均值——
        # biaoDingCount 记 0 是落库值本身，与平均错字同款，见 ADR-325）；
        # 均值在出项时取整 1 位小数。
        weekly_biao_ding_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 97-part1：逐周期平均耗时——落入该周期的各场 time
        # 原值（秒，单场耗时；缺失 / 非法 / 负值由 _safe_time_seconds 钳制
        # 为 0.0，与逐周期 timeSeconds 同款守卫，见 ADR-251；0.0 计入均值——
        # time 记 0 是落库值本身，与总耗时同款，见 ADR-251）；均值在出项时
        # 取整 1 位小数。
        weekly_times: dict[str, list[float]] = defaultdict(list)
        # Phase 99-part1：逐周期平均字数——落入该周期的各场 charNum
        # 原值（字，单场字数；缺失 / 非法 / 负值由 _safe_int 钳制
        # 为 0，与逐周期 chars 同款守卫，见 ADR-253；0 计入均值——
        # charNum 记 0 是落库值本身，与总量同款，见 ADR-253）；均值在出项时
        # 取整 1 位小数。
        weekly_char_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 101-part1：逐周期平均正确字数——落入该周期的各场正确字数
        # 原值（字，单场正确字数 = max(charNum - wrongNum, 0)，与逐周期
        # correctChars 同款派生口径，见 ADR-257；缺失 / 非法 / 负值由
        # _safe_int 钳制为 0，与逐周期 chars 同款守卫，见 ADR-253；0 计入均值——
        # 正确字数记 0 是派生值本身（单场全错或无字），与总量同款，见 ADR-257）；
        # 均值在出项时取整 1 位小数。
        weekly_correct_char_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 103-part1：逐周期平均单场击键总数——落入该周期的各场 keyStrokeCount
        # 原值（次，单场击键总数，见 metrics.py「键数」，Phase 103 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0，与逐周期 chars 同款守卫，见 ADR-253；
        # 0 计入均值——keyStrokeCount 记 0 是落库值本身（无击键场）与旧记录缺失的归一值，
        # 与平均修正次数同款口径，见 ADR-329；旧记录（Phase 103 前落库）无此键，归一为 0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-353；均值在出项时取整 1 位小数。
        weekly_key_stroke_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 127-part1：逐周期平均最慢字耗时——落入该周期的各场 slowestCharTime
        # 原值（秒，单场最慢字耗时，见 metrics.py「最慢字耗时」，Phase 121 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0，与逐周期 avgTime 同款守卫，见 ADR-341；
        # 0.0 计入均值——slowestCharTime 记 0.0 是落库值本身（无慢字场）与旧记录缺失的归一值，
        # 与平均耗时同款口径，见 ADR-341；旧记录（Phase 121 前落库）无此键，归一为 0.0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-401；均值在出项时取整 1 位小数。
        weekly_slowest_char_times: dict[str, list[float]] = defaultdict(list)
        # Phase 132-part1：逐周期平均最长连错——落入该周期的各场 longestWrongStreak
        # 原值（字，单场最长连错，见 metrics.py「最长连错」，Phase 128 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与逐周期 avgCorrectChars 同款守卫，见 ADR-257；
        # 0 计入均值——longestWrongStreak 记 0 是落库值本身（全错场）与旧记录缺失的归一值，
        # 与平均击键总数同款口径，见 ADR-353；旧记录（Phase 128 前落库）无此键，归一为 0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-411；均值在出项时取整 1 位小数。
        weekly_longest_wrong_streaks: dict[str, list[float]] = defaultdict(list)
        # Phase 131-part1：逐周期平均最长连对——落入该周期的各场 longestCorrectStreak
        # 原值（字，单场最长连对，见 metrics.py「最长连对」，Phase 126 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与逐周期 avgCorrectChars 同款守卫，见 ADR-257；
        # 0 计入均值——longestCorrectStreak 记 0 是落库值本身（全错场）与旧记录缺失的归一值，
        # 与平均击键总数同款口径，见 ADR-353；旧记录（Phase 126 前落库）无此键，归一为 0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-409；均值在出项时取整 1 位小数。
        weekly_longest_correct_streaks: dict[str, list[float]] = defaultdict(list)
        # Phase 76-part1：逐周期平均码长——落入该周期的各场 codeLength
        # 原值（键/字，单场击键总数 / 单场字数，见 metrics.py「码长」；
        # 缺失 / 非法 / 负值不计入，与速度同款守卫；字数为 0 的场不计入，
        # 与平均正确率同款守卫，见 ADR-289）；均值在出项时取整 2 位小数。
        weekly_code_lengths: dict[str, list[float]] = defaultdict(list)
        # Phase 77-part1：逐周期平均打词率——落入该周期的各场 wordTypingRate
        # 原值（%，词组字符数 / 总已输入字符数 × 100，见 typing_service
        # _compute_word_typing_rate；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫；字数为 0 的场不计入——无字场无已输入字符，打词率无定义，
        # 与平均正确率同款守卫，见 ADR-289）；均值在出项时取整 1 位小数。
        weekly_word_typing_rates: dict[str, list[float]] = defaultdict(list)
        # Phase 78-part1：逐周期峰值码长——落入该周期的各场 peakCodeLength
        # 原值（键/字，单场内历次码长的最小值，即最佳码长，码长越低越好，
        # 见 typing_events PeaksUpdated；缺失 / 非法 / 负值不计入，与速度
        # 同款守卫；0.0 为“无峰值”哨兵（未出现时记 0.0，见 metrics
        # _peak_code_length），不进最小值；字数为 0 的场不计入，与平均正确率
        # 同款守卫，见 ADR-289）；最小值在出项时取整 2 位小数。
        weekly_peak_code_lengths: dict[str, list[float]] = defaultdict(list)
        # Phase 80-part1：逐周期峰值击键——落入该周期的各场 peakKeyStroke
        # 原值（键/秒，单场内峰值击键速率，见 typing_events PeaksUpdated：
        # state.peak_key_stroke = max(state.peak_key_stroke, s.keyStroke)，
        # 1 秒峰值守卫；缺失 / 非法 / 负值不计入，与峰值速度同款守卫）。
        weekly_peak_key_strokes: dict[str, list[float]] = defaultdict(list)
        # Phase 82-part1：逐周期平均击键——落入该周期的各场 keyStroke
        # 原值（键/秒，单场平均击键速率，见 SessionStat.keyStroke：
        # key_stroke_count / time，time 为 0 时记 0.0；缺失 / 非法 /
        # 负值不计入，与速度同款守卫；0.0 计入均值——time 为 0 的场
        # keyStroke 记 0.0 是落库值本身，与速度同款，见 ADR-259）。
        weekly_key_stroke_rates: dict[str, list[float]] = defaultdict(list)
        # Phase 84-part1：逐周期平均有效速度——落入该周期的各场有效速度
        # 派生值（字/分，单场 speed × 单场正确率 / 100，正确率同 Phase 71
        # 派生口径：单场正确字数 / 单场字数 × 100，正确字数即已归一的单场
        # 字数减错误字数、下限钳制为 0；见 SessionStat.effectiveSpeed：
        # speed * (accuracy / 100)；历史记录自 Phase 115-part1 起落库
        # effectiveSpeed（注册表 history_key 为 effectiveSpeed，见
        # metrics.py；网关 _normalize_record 以 _safe_float 归一），但
        # 趋势仍由 speed 与 charNum / wrongNum 派生——Phase 115 前落库
        # 的旧记录无此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期
        # 均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353），
        # 不由逐周期 speed 或 avgAccuracy 反推；
        # 缺失 / 非法 / 负值 speed 不计入，与速度同款守卫；字数为 0 的场
        # 不计入——无字场正确率无定义，与平均正确率同款守卫，见 ADR-289；
        # 0.0 计入均值——speed 为 0 的场有效速度记 0.0 是派生值本身，
        # 与速度同款，见 ADR-259）。
        weekly_effective_speeds: dict[str, list[float]] = defaultdict(list)
        weekly_sessions: dict[str, int] = defaultdict(int)
        for r in records:
            dt = self._parse_record_datetime(r.get("date"))
            if dt:
                key = self._iso_week_key(dt.date())
                weekly[key] += self._safe_int(r.get("charNum"))
                # Phase 99-part1：逐周期平均字数——各场 charNum 原值
                # 收集（字，单场字数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 chars 同款守卫，见 ADR-253；
                # 0.0 计入均值——charNum 记 0 是落库值本身，与总量同款，
                # 见 ADR-253）；均值在出项时取整 1 位小数。
                weekly_char_counts[key].append(
                    finite_float(self._safe_int(r.get("charNum")))
                )
                # Phase 101-part1：逐周期平均正确字数——各场正确字数原值
                # 收集（字，单场正确字数 = max(charNum - wrongNum, 0)，与逐周期
                # correctChars 同款派生口径，见 ADR-257；缺失 / 非法 / 负值由
                # _safe_int 钳制为 0，与逐周期 chars 同款守卫，见 ADR-253；
                # 0.0 计入均值——正确字数记 0 是派生值本身，与总量同款，
                # 见 ADR-257）；均值在出项时取整 1 位小数。
                weekly_correct_char_counts[key].append(
                    finite_float(
                        max(
                            self._safe_int(r.get("charNum"))
                            - self._safe_int(r.get("wrongNum")),
                            0,
                        )
                    )
                )
                # Phase 103-part1：逐周期平均单场击键总数——各场 keyStrokeCount 原值
                # 收集（次，单场击键总数；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，
                # 与平均修正次数同款守卫，见 ADR-329；0 计入均值——keyStrokeCount 记 0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                weekly_key_stroke_counts[key].append(
                    finite_float(self._safe_int(r.get("keyStrokeCount")))
                )
                # Phase 127-part1：逐周期平均最慢字耗时——各场 slowestCharTime 原值
                # 收集（秒，单场最慢字耗时；缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0 计入均值，
                # 与平均耗时同款守卫，见 ADR-341；0.0 计入均值——slowestCharTime 记 0.0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                weekly_slowest_char_times[key].append(
                    self._safe_time_seconds(r.get("slowestCharTime"))
                )
                # Phase 132-part1：逐周期平均最长连错——各场 longestWrongStreak 原值
                # 收集（字，单场最长连错；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，
                # 与平均正确字数同款守卫，见 ADR-257；0 计入均值——longestWrongStreak 记 0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                weekly_longest_wrong_streaks[key].append(
                    finite_float(self._safe_int(r.get("longestWrongStreak")))
                )
                # Phase 131-part1：逐周期平均最长连对——各场 longestCorrectStreak 原值
                # 收集（字，单场最长连对；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，
                # 与平均正确字数同款守卫，见 ADR-257；0 计入均值——longestCorrectStreak 记 0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                weekly_longest_correct_streaks[key].append(
                    finite_float(self._safe_int(r.get("longestCorrectStreak")))
                )
                weekly_sessions[key] += 1
                weekly_time[key] += self._safe_time_seconds(r.get("time"))
                # Phase 97-part1：逐周期平均耗时——各场 time 原值
                # 收集（秒，单场耗时；缺失 / 非法 / 负值由 _safe_time_seconds
                # 钳制为 0.0，与逐周期 timeSeconds 同款守卫，见 ADR-251；
                # 0.0 计入均值——time 记 0 是落库值本身，与总耗时同款，
                # 见 ADR-251）；均值在出项时取整 1 位小数。
                weekly_times[key].append(self._safe_time_seconds(r.get("time")))
                weekly_errors[key] += self._safe_int(r.get("wrongNum"))
                # Phase 89-part1：逐周期平均错误字数——各场 wrongNum 原值
                # 收集（次，单场错误字数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 errorChars 同款守卫，见 ADR-253；0.0 计入
                # 均值——wrongNum 记 0 是落库值本身，与平均击键同款，见 ADR-311）；
                # 均值在出项时取整 1 位小数。
                weekly_error_counts[key].append(
                    finite_float(self._safe_int(r.get("wrongNum")))
                )
                speed = r.get("speed")
                if isinstance(speed, (int, float)) and speed >= 0:
                    weekly_speeds[key].append(float(speed))
                # Phase 63-part1：逐周期平均键准——各场 keyAccuracy 原值
                # 收集，缺失 / 非法 / 负值不计入（与 get_summary() 的
                # average_key_accuracy 同口径）；均值在出项时取整 1 位小数。
                key_accuracy = r.get("keyAccuracy")
                if isinstance(key_accuracy, (int, float)) and key_accuracy >= 0:
                    weekly_key_accuracies[key].append(float(key_accuracy))
                # Phase 64-part1：逐周期场内峰值速度——各场 peakSpeed 原值
                # 收集，缺失 / 非法 / 负值不计入（与速度同款守卫）；最大值
                # 在出项时取整 1 位小数。
                peak_speed = r.get("peakSpeed")
                if isinstance(peak_speed, (int, float)) and peak_speed >= 0:
                    weekly_peak_speeds[key].append(float(peak_speed))
                # Phase 71-part1：逐周期平均正确率——各场正确率原值收集
                # （单场正确字数 / 单场字数 × 100，正确字数即已归一的
                # 单场字数减错误字数、下限钳制为 0，与 get_summary() 的
                # average_accuracy 同口径，见 ADR-281；字数为 0 的场
                # 不计入）；均值在出项时取整 1 位小数。
                chars = self._safe_int(r.get("charNum"))
                errors = self._safe_int(r.get("wrongNum"))
                if chars > 0:
                    weekly_accuracies[key].append(
                        100.0 * max(chars - errors, 0) / chars
                    )
                # Phase 72-part1：逐周期总击键数——各场 keyStroke 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                key_strokes = r.get("keyStroke")
                if isinstance(key_strokes, (int, float)) and key_strokes >= 0:
                    weekly_key_strokes[key] += int(key_strokes)
                # Phase 73-part1：逐周期总修正次数——各场 correctionCount 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                corrections = r.get("correctionCount")
                if isinstance(corrections, (int, float)) and corrections >= 0:
                    weekly_corrections[key] += int(corrections)
                # Phase 91-part1：逐周期平均修正次数——各场 correctionCount 原值
                # 收集（次，单场回改次数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 corrections 不同——总量用 isinstance ≥ 0 守卫
                # 跳过非法场，均值用 _safe_int 钳制为 0 计入分母，见 ADR-329；
                # 0.0 计入均值——correctionCount 记 0 是落库值本身，与平均错字
                # 同款，见 ADR-325）；均值在出项时取整 1 位小数。
                weekly_correction_counts[key].append(
                    finite_float(self._safe_int(r.get("correctionCount")))
                )
                # Phase 74-part1：逐周期总退格次数——各场 backspaceCount 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                backspaces = r.get("backspaceCount")
                if isinstance(backspaces, (int, float)) and backspaces >= 0:
                    weekly_backspaces[key] += int(backspaces)
                # Phase 93-part1：逐周期平均退格次数——各场 backspaceCount 原值
                # 收集（次，单场退格次数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 backspaces 不同——总量用 isinstance ≥ 0 守卫
                # 跳过非法场，均值用 _safe_int 钳制为 0 计入分母，见 ADR-333；
                # 0.0 计入均值——backspaceCount 记 0 是落库值本身，与平均错字
                # 同款，见 ADR-325）；均值在出项时取整 1 位小数。
                weekly_backspace_counts[key].append(
                    finite_float(self._safe_int(r.get("backspaceCount")))
                )
                # Phase 75-part1：逐周期总标顶次数——各场 biaoDingCount 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                biao_dings = r.get("biaoDingCount")
                if isinstance(biao_dings, (int, float)) and biao_dings >= 0:
                    weekly_biao_dings[key] += int(biao_dings)
                # Phase 95-part1：逐周期平均标顶次数——各场 biaoDingCount 原值
                # 收集（次，单场标顶次数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 biaoDings 不同——总量用 isinstance ≥ 0 守卫
                # 跳过非法场，均值用 _safe_int 钳制为 0 计入分母，见 ADR-337；
                # 0.0 计入均值——biaoDingCount 记 0 是落库值本身，与平均错字
                # 同款，见 ADR-325）；均值在出项时取整 1 位小数。
                weekly_biao_ding_counts[key].append(
                    finite_float(self._safe_int(r.get("biaoDingCount")))
                )
                # Phase 76-part1：逐周期平均码长——各场 codeLength 原值
                # 收集（键/字，单场击键总数 / 单场字数；缺失 / 非法 / 负值
                # 不计入，与速度同款守卫；字数为 0 的场不计入——码长在
                # 无字场上无定义，SessionStat.codeLength 此时为哨兵 0.0，
                # 与平均正确率同款守卫，见 ADR-289）；均值在出项时取整
                # 2 位小数。
                code_length = r.get("codeLength")
                if (
                    chars > 0
                    and isinstance(code_length, (int, float))
                    and code_length >= 0
                ):
                    weekly_code_lengths[key].append(float(code_length))
                # Phase 77-part1：逐周期平均打词率——各场 wordTypingRate 原值
                # 收集（%，词组字符数 / 总已输入字符数 × 100；缺失 / 非法 /
                # 负值不计入，与速度同款守卫；字数为 0 的场不计入——无字场
                # 无已输入字符，打词率无定义，与平均正确率同款守卫，见 ADR-289）；
                # 均值在出项时取整 1 位小数。
                word_typing_rate = r.get("wordTypingRate")
                if (
                    chars > 0
                    and isinstance(word_typing_rate, (int, float))
                    and word_typing_rate >= 0
                ):
                    weekly_word_typing_rates[key].append(float(word_typing_rate))
                # Phase 78-part1：逐周期峰值码长——各场 peakCodeLength 原值
                # 收集（键/字，单场内历次码长的最小值；缺失 / 非法 / 负值
                # 不计入，与速度同款守卫；0.0 为“无峰值”哨兵，不进最小值；
                # 字数为 0 的场不计入——无字场峰值无定义，与平均正确率
                # 同款守卫，见 ADR-289）；最小值在出项时取整 2 位小数。
                peak_code_length = r.get("peakCodeLength")
                if (
                    chars > 0
                    and isinstance(peak_code_length, (int, float))
                    and peak_code_length > 0
                ):
                    weekly_peak_code_lengths[key].append(float(peak_code_length))
                # Phase 80-part1：逐周期峰值击键——各场 peakKeyStroke 原值
                # 收集（键/秒，单场内峰值击键速率，见 typing_events
                # PeaksUpdated；缺失 / 非法 / 负值不计入，与峰值速度同款
                # 守卫）；最大值在出项时取整 1 位小数。
                peak_key_stroke = r.get("peakKeyStroke")
                if isinstance(peak_key_stroke, (int, float)) and peak_key_stroke >= 0:
                    weekly_peak_key_strokes[key].append(float(peak_key_stroke))
                # Phase 82-part1：逐周期平均击键——各场 keyStroke 原值
                # 收集（键/秒，单场平均击键速率，见 SessionStat.keyStroke；
                # 缺失 / 非法 / 负值不计入，与速度同款守卫；0.0 计入均值）；
                # 均值在出项时取整 1 位小数。
                key_stroke = r.get("keyStroke")
                if isinstance(key_stroke, (int, float)) and key_stroke >= 0:
                    weekly_key_stroke_rates[key].append(float(key_stroke))
                # Phase 84-part1：逐周期平均有效速度——各场有效速度派生值
                # 收集（字/分，单场 speed × 单场正确率 / 100，正确率同
                # Phase 71 派生口径；speed 缺失 / 非法 / 负值不计入，与
                # 速度同款守卫；字数为 0 的场不计入，与平均正确率同款守卫，
                # 见 ADR-289；0.0 计入均值）；均值在出项时取整 1 位小数。
                if chars > 0 and isinstance(speed, (int, float)) and speed >= 0:
                    weekly_effective_speeds[key].append(
                        float(speed) * max(chars - errors, 0) / chars
                    )

        current_week_start = self._today() - timedelta(days=self._today().weekday())
        result = []
        for i in range(weeks - 1, -1, -1):
            week_start = current_week_start - timedelta(weeks=i)
            key = self._iso_week_key(week_start)
            result.append(
                {
                    "date": key,
                    "period": "week",
                    "chars": weekly.get(key, 0),
                    "timeSeconds": round(weekly_time.get(key, 0.0), 1),
                    "errorChars": weekly_errors.get(key, 0),
                    "correctChars": max(
                        0, weekly.get(key, 0) - weekly_errors.get(key, 0)
                    ),
                    # Phase 55-part1：逐周期正确率（%）——已归一的正确字数 /
                    # 字数，取整 1 位小数；无字周期为 0.0，不由字数或平均
                    # 速度反推，与设置页按日趋势错误率分图同款百分比口径。
                    "accuracy": self._accuracy(
                        weekly.get(key, 0), weekly_errors.get(key, 0)
                    ),
                    # Phase 56-part1：逐周期速度（字/分）——周期内各场
                    # speed 原值的均值，取整 1 位小数；无有效速度的周期
                    # 为 0.0，不由字数或总耗时反推。
                    "speed": self._mean_speed(weekly_speeds.get(key, [])),
                    # Phase 62-part1：逐周期最高速度（字/分）——周期内各场
                    # speed 原值的最大值，取整 1 位小数；无有效速度的周期
                    # 为 0.0，与 get_summary() 的 max_speed 同口径。
                    "maxSpeed": self._max_speed(weekly_speeds.get(key, [])),
                    # Phase 63-part1：逐周期平均键准（%）——周期内各场
                    # keyAccuracy 原值的均值，取整 1 位小数；无有效键准
                    # 的周期为 0.0，不由字数或正确率反推，与 get_summary()
                    # 的 average_key_accuracy 同口径（各场 keyAccuracy
                    # 原值取均值；不是字符正确率 accuracy——键准是击键
                    # 准确率，正确率是字符正确字数占比，见 ADR-273）。
                    "keyAccuracy": self._mean_key_accuracy(
                        weekly_key_accuracies.get(key, [])
                    ),
                    # Phase 64-part1：逐周期场内峰值速度（字/分）——周期内各场
                    # peakSpeed 原值的最大值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数或总耗时反推，不是最高速度 maxSpeed
                    # （各场 speed 原值的最大值，见 ADR-271）——peakSpeed 是
                    # 单场内的峰值速度（ctx.peaks.speed），maxSpeed 是单场
                    # 整体速度 speed 的周期最大值，见 ADR-275。
                    "peakSpeed": self._max_peak_speed(weekly_peak_speeds.get(key, [])),
                    # Phase 69-part1：逐周期平均峰值速度（字/分）——周期内各场
                    # peakSpeed 原值的均值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数或总耗时反推，不是场内峰值速度
                    # peakSpeed（周期内各场 peakSpeed 原值的最大值）。
                    "avgPeakSpeed": self._mean_peak_speed(
                        weekly_peak_speeds.get(key, [])
                    ),
                    # Phase 71-part1：逐周期平均正确率（%）——周期内各场
                    # 正确率原值的均值，取整 1 位小数；无有效正确率的周期
                    # 为 0.0，不由字数或总耗时反推，不是逐周期正确率
                    # accuracy（周期内正确字数 / 字数，见 ADR-257）——
                    # accuracy 是周期汇总比值，avgAccuracy 是各场正确率
                    # 取均值；与逐周期 keyAccuracy 同款均值口径（见
                    # ADR-273），仅字段不同。
                    "avgAccuracy": self._mean_accuracy(weekly_accuracies.get(key, [])),
                    # Phase 72-part1：逐周期总击键数（次）——周期内各场
                    # keyStroke 原值的和，int；无有效击键的周期为 0，
                    # 不由字数或平均速度反推，不是逐周期字数 chars
                    # （各场 charNum 原值的和）——字数计字符，击键数计
                    # 按键（含退格等修正键）。
                    "keyStrokes": weekly_key_strokes.get(key, 0),
                    # Phase 73-part1：逐周期总修正次数（次）——周期内各场
                    # correctionCount 原值的和，int；无有效修正的周期为 0，
                    # 不由字数、总击键数或平均速度反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和）——击键数计按键
                    # （含退格等修正键），修正次数只计回改动作。
                    "corrections": weekly_corrections.get(key, 0),
                    # Phase 91-part1：逐周期平均修正次数（次）——周期内各场
                    # correctionCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数或总修正次数反推，不是逐周期总修正次数
                    # corrections（各场 correctionCount 原值的和，int，见 ADR-293）——
                    # corrections 是周期修正总量，avgCorrections 是各场修正次数的
                    # 典型水平；与逐周期 avgErrorChars 同款均值口径（见 ADR-325），仅字段不同；
                    # 新增各粒度 correction_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 corrections 的 isinstance ≥ 0 守卫不同，
                    # 见 ADR-329）。
                    "avgCorrections": self._mean_corrections(
                        weekly_correction_counts.get(key, [])
                    ),
                    # Phase 92-part1：逐周期峰值修正次数（次）——周期内各场
                    # correctionCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数或平均修正次数反推，不是逐周期总修正次数
                    # corrections（各场 correctionCount 原值的和，int，见 ADR-293）——
                    # corrections 是周期修正总量，avgCorrections 是各场修正次数的
                    # 典型水平，peakCorrections 是周期内单场修正次数的最坏水平；与逐周期
                    # peakErrorChars 同款峰值口径（见 ADR-327），仅字段不同；复用 Phase 91
                    # 已收集的各粒度 correction_counts 列表，不新增收集。
                    "peakCorrections": self._max_corrections(
                        weekly_correction_counts.get(key, [])
                    ),
                    # Phase 74-part1：逐周期总退格次数（次）——周期内各场
                    # backspaceCount 原值的和，int；无有效退格的周期为 0，
                    # 不由字数、总击键数、总修正次数或平均速度反推，不是逐周期总修正次数
                    # corrections（各场 correctionCount 原值的和）——修正次数只计回改动作，
                    # 退格次数只计退格键。
                    "backspaces": weekly_backspaces.get(key, 0),
                    # Phase 93-part1：逐周期平均退格次数（次）——周期内各场
                    # backspaceCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数或总退格次数反推，不是逐周期总退格次数
                    # backspaces（各场 backspaceCount 原值的和，int，见 ADR-295）——
                    # backspaces 是周期退格总量，avgBackspaces 是各场退格次数的
                    # 典型水平；与逐周期 avgCorrections 同款均值口径（见 ADR-329），仅字段不同；
                    # 新增各粒度 backspace_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 backspaces 的 isinstance ≥ 0 守卫不同，
                    # 见 ADR-333）。
                    "avgBackspaces": self._mean_backspaces(
                        weekly_backspace_counts.get(key, [])
                    ),
                    # Phase 94-part1：逐周期峰值退格次数（次）——周期内各场
                    # backspaceCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数或平均退格次数反推，不是逐周期总退格次数
                    # backspaces（各场 backspaceCount 原值的和，int，见 ADR-295）——
                    # backspaces 是周期退格总量，avgBackspaces 是各场退格次数的
                    # 典型水平，peakBackspaces 是周期内单场退格次数的最坏水平；与逐周期
                    # peakCorrections 同款峰值口径（见 ADR-331），仅字段不同；复用 Phase 93
                    # 已收集的各粒度 backspace_counts 列表，不新增收集。
                    "peakBackspaces": self._max_backspaces(
                        weekly_backspace_counts.get(key, [])
                    ),
                    # Phase 75-part1：逐周期总标顶次数（次）——周期内各场
                    # biaoDingCount 原值的和，int；无有效标顶的周期为 0，
                    # 不由字数、总击键数、总修正次数、总退格次数或平均速度反推，不是逐周期总退格次数
                    # backspaces（各场 backspaceCount 原值的和）——退格次数只计退格键，
                    # 标顶次数只计标点顶字上屏。
                    "biaoDings": weekly_biao_dings.get(key, 0),
                    # Phase 95-part1：逐周期平均标顶次数（次）——周期内各场
                    # biaoDingCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数或总标顶次数反推，不是逐周期总标顶次数
                    # biaoDings（各场 biaoDingCount 原值的和，int，见 ADR-295）——
                    # biaoDings 是周期标顶总量，avgBiaoDings 是各场标顶次数的
                    # 典型水平；与逐周期 avgCorrections 同款均值口径（见 ADR-329），仅字段不同；
                    # 新增各粒度 biao_ding_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 biaoDings 的 isinstance ≥ 0 守卫不同，
                    # 见 ADR-337）。
                    "avgBiaoDings": self._mean_biao_dings(
                        weekly_biao_ding_counts.get(key, [])
                    ),
                    # Phase 96-part1：逐周期峰值标顶次数（次）——周期内各场
                    # biaoDingCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总标顶次数
                    # biaoDings（各场 biaoDingCount 原值的和，int，见 ADR-295）——
                    # biaoDings 是周期标顶总量，avgBiaoDings 是各场标顶次数的
                    # 典型水平，peakBiaoDings 是周期内单场标顶次数的最坏水平；与逐周期
                    # peakBackspaces 同款峰值口径（见 ADR-335），仅字段不同；复用 Phase 95
                    # 已收集的各粒度 biao_ding_counts 列表，不新增收集。
                    "peakBiaoDings": self._max_biao_dings(
                        weekly_biao_ding_counts.get(key, [])
                    ),
                    # Phase 97-part1：逐周期平均耗时（秒）——周期内各场
                    # time 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总耗时
                    # timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgTime 是各场耗时的
                    # 典型水平；与逐周期 avgBiaoDings 同款均值口径（见 ADR-337），仅字段不同；新增各粒度
                    # times 收集列表（缺失 / 非法 / 负值由 _safe_time_seconds
                    # 钳制为 0.0 计入分母，与总量 timeSeconds 的守卫相同——
                    # 总量亦用 _safe_time_seconds 累加，见 ADR-251，均值 × 场次恒等于总耗时）。
                    "avgTime": self._mean_time(weekly_times.get(key, [])),
                    # Phase 98-part1：逐周期峰值耗时（秒）——周期内各场
                    # time 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总耗时
                    # timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，peakTime 是周期内单场耗时的
                    # 最坏水平；与逐周期 peakBiaoDings 同款峰值口径（见 ADR-339），仅字段不同；复用 Phase 97
                    # 已收集的各粒度 times 列表，不新增收集（缺失 / 非法 / 负值由 _safe_time_seconds
                    # 钳制为 0.0 计入峰值，与总量 timeSeconds 的守卫相同——
                    # 总量亦用 _safe_time_seconds 累加，见 ADR-251；0.0 不影响最大值）。
                    "peakTime": self._max_time(weekly_times.get(key, [])),
                    # Phase 99-part1：逐周期平均字数（字）——周期内各场
                    # charNum 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数
                    # chars（各场 charNum 原值的和，int）——
                    # chars 是周期字数总量，avgChars 是各场字数的
                    # 典型水平；与逐周期 avgTime 同款均值口径（见 ADR-341），仅字段不同；新增各粒度
                    # char_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253，均值 × 场次恒等于总字数）。
                    "avgChars": self._mean_chars(weekly_char_counts.get(key, [])),
                    # Phase 100-part1：逐周期峰值字数（字）——周期内各场
                    # charNum 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数
                    # chars（各场 charNum 原值的和，int）——
                    # chars 是周期字数总量，peakChars 是周期内单场字数的
                    # 最高水平；与逐周期 peakTime 同款峰值口径（见 ADR-343），仅字段不同；复用 Phase 99
                    # 已收集的各粒度 char_counts 列表，不新增收集（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入峰值，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253；0.0 不影响最大值）。
                    "peakChars": self._max_chars(weekly_char_counts.get(key, [])),
                    # Phase 101-part1：逐周期平均正确字数（字）——周期内各场
                    # 正确字数原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
                    # correctChars（各场正确字数原值的和，int）——
                    # correctChars 是周期正确字数总量，avgCorrectChars 是各场正确字数的
                    # 典型水平；与逐周期 avgChars 同款均值口径（见 ADR-345），仅字段不同；新增各粒度
                    # correct_char_counts 收集列表（单场正确字数 = max(charNum -
                    # wrongNum, 0)，与总量 correctChars 同款派生口径，见 ADR-257；缺失 /
                    # 非法 / 负值由 _safe_int 钳制为 0 计入分母，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253，均值 × 场次恒等于总正确字数）。
                    "avgCorrectChars": self._mean_correct_chars(
                        weekly_correct_char_counts.get(key, [])
                    ),
                    # Phase 102-part1：逐周期峰值正确字数（字）——周期内各场
                    # 正确字数原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
                    # correctChars（各场正确字数原值的和，int）——
                    # correctChars 是周期正确字数总量，peakCorrectChars 是各场正确字数的
                    # 最高水平；与逐周期 peakChars 同款峰值口径（见 ADR-347），仅字段不同；复用 Phase 101
                    # 已收集的各粒度 correct_char_counts 列表，不新增收集（单场正确字数 = max(charNum -
                    # wrongNum, 0)，与总量 correctChars 同款派生口径，见 ADR-257；缺失 /
                    # 非法 / 负值由 _safe_int 钳制为 0 计入峰值，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253；0.0 不影响最大值）。
                    "peakCorrectChars": self._max_correct_chars(
                        weekly_correct_char_counts.get(key, [])
                    ),
                    # Phase 103-part1：逐周期平均单场击键总数（次）——周期内各场
                    # keyStrokeCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # keyStrokes（各场 keyStroke 速率原值的和，int，见 ADR-283）——
                    # keyStrokes 是周期击键速率总量，avgKeyStrokeCount 是各场击键总数的
                    # 典型水平；与逐周期 avgCorrectChars 同款均值口径（见 ADR-349），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均修正次数同款守卫，见 ADR-329；
                    # 均值 × 场次恒等于总击键总数（取整 1 位小数后至多差 0.05 × 场次，见 ADR-353）。
                    "avgKeyStrokeCount": self._mean_key_stroke_count(
                        weekly_key_stroke_counts.get(key, [])
                    ),
                    # Phase 104-part1：逐周期峰值单场击键总数（次）——周期内各场
                    # keyStrokeCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # keyStrokes（各场 keyStroke 速率原值的和，int，见 ADR-283）——
                    # keyStrokes 是周期击键速率总量，peakKeyStrokeCount 是各场击键总数的
                    # 最高水平；与逐周期 peakCorrectChars 同款峰值口径（见 ADR-351），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入峰值，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加（见 ADR-253），0.0 不影响最大值；复用 Phase 103
                    # 已收集的各粒度 key_stroke_counts 列表，不新增收集；
                    # 峰值恒 ≥ 平均击键总数、恒 ≤ 周期击键总数之和（见 ADR-355）。
                    "peakKeyStrokeCount": self._max_key_stroke_count(
                        weekly_key_stroke_counts.get(key, [])
                    ),
                    # Phase 105-part1：逐周期总击键总数（次）——周期内各场
                    # keyStrokeCount 原值之和，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # keyStrokes（各场 keyStroke 速率原值的和，int，见 ADR-283）——
                    # keyStrokes 是周期击键速率总量，totalKeyStrokeCount 是各场击键总数的
                    # 总量；与逐周期 correctChars 同款总量口径（见 ADR-257），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入总量，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加（见 ADR-253）；复用 Phase 103
                    # 已收集的各粒度 key_stroke_counts 列表，不新增收集；
                    # 总量恒 = 平均击键总数 × 场次（取整 1 位小数后至多差 0.05 × 场次，见 ADR-357）、恒 ≥ 峰值击键总数。
                    "totalKeyStrokeCount": self._total_key_stroke_count(
                        weekly_key_stroke_counts.get(key, [])
                    ),
                    # Phase 127-part1：逐周期平均最慢字耗时（秒）——周期内各场
                    # slowestCharTime 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgSlowestCharTime 是各场最慢字耗时的
                    # 典型水平；与逐周期 avgTime 同款均值口径（见 ADR-341），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0 计入均值，与平均耗时同款守卫，见 ADR-341；
                    # 均值 × 场次恒等于单场最慢字耗时之和（取整 1 位小数后至多差 0.05 × 场次，见 ADR-401）。
                    "avgSlowestCharTime": self._mean_slowest_char_time(
                        weekly_slowest_char_times.get(key, [])
                    ),
                    # Phase 132-part1：逐周期平均最长连错（字）——周期内各场
                    # longestWrongStreak 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgLongestWrongStreak 是各场最长连错的
                    # 典型水平；与逐周期 avgCorrectChars 同款均值口径（见 ADR-257），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均正确字数同款守卫，见 ADR-257；
                    # 均值 × 场次恒等于单场最长连错之和（取整 1 位小数后至多差 0.05 × 场次，见 ADR-411）。
                    "avgLongestWrongStreak": self._mean_longest_wrong_streak(
                        weekly_longest_wrong_streaks.get(key, [])
                    ),
                    # Phase 131-part1：逐周期平均最长连对（字）——周期内各场
                    # longestCorrectStreak 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgLongestCorrectStreak 是各场最长连对的
                    # 典型水平；与逐周期 avgCorrectChars 同款均值口径（见 ADR-257），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均正确字数同款守卫，见 ADR-257；
                    # 均值 × 场次恒等于单场最长连对之和（取整 1 位小数后至多差 0.05 × 场次，见 ADR-409）。
                    "avgLongestCorrectStreak": self._mean_longest_correct_streak(
                        weekly_longest_correct_streaks.get(key, [])
                    ),
                    # Phase 133-part1：逐周期峰值最长连对（字）——周期内各场
                    # longestCorrectStreak 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，peakLongestCorrectStreak 是各场最长连对的
                    # 最高水平；与逐周期 peakCorrectChars 同款峰值口径（见 ADR-351），仅字段不同；复用 Phase 131
                    # 已收集的各粒度 longest_correct_streaks 列表，不新增收集（单场最长连对 =
                    # r.get("longestCorrectStreak")，缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0，不影响最大值，与平均正确字数同款守卫，见 ADR-257；旧记录无此键亦归一为 0，不影响最大值，见 ADR-413）；
                    # 峰值恒 ≥ 同周期平均最长连对、恒 ≤ 单场最长连对之和（见 ADR-413）。
                    "peakLongestCorrectStreak": self._max_longest_correct_streak(
                        weekly_longest_correct_streaks.get(key, [])
                    ),
                    # Phase 76-part1：逐周期平均码长（键/字）——周期内各场
                    # codeLength 原值的均值，取整 2 位小数；无有效码长的周期
                    # 为 0.0，不由字数或总击键数反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和）——击键数计按键
                    # 总数，码长是每字的平均击键数；与逐周期 avgAccuracy
                    # 同款均值口径（见 ADR-289），仅字段与取整位数不同。
                    "avgCodeLength": self._mean_code_length(
                        weekly_code_lengths.get(key, [])
                    ),
                    # Phase 77-part1：逐周期平均打词率（%）——周期内各场
                    # wordTypingRate 原值的均值，取整 1 位小数；无有效打词率的周期
                    # 为 0.0，不由字数、总击键数或平均码长反推，不是逐周期平均码长
                    # avgCodeLength（周期内各场 codeLength 原值的均值）——码长是每字
                    # 的平均击键数，打词率是词组字符占总已输入字符的比率；与逐周期
                    # avgAccuracy 同款均值口径（见 ADR-289），仅字段不同。
                    "avgWordTypingRate": self._mean_word_typing_rate(
                        weekly_word_typing_rates.get(key, [])
                    ),
                    # Phase 78-part1：逐周期峰值码长（键/字）——周期内各场
                    # peakCodeLength 原值的最小值，取整 2 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均码长反推，不是逐周期平均码长
                    # avgCodeLength（周期内各场 codeLength 原值的均值）——平均码长是
                    # 各场整场码长的典型水平，峰值码长是周期内单场最佳码长（码长越低
                    # 越好，见 typing_events PeaksUpdated）；与逐周期 peakSpeed
                    # 同款峰值口径（见 ADR-275），仅聚合方向不同（速度取最大、
                    # 码长取最小）。
                    "peakCodeLength": self._min_peak_code_length(
                        weekly_peak_code_lengths.get(key, [])
                    ),
                    # Phase 79-part1：逐周期平均峰值码长（键/字）——周期内各场
                    # peakCodeLength 原值的均值，取整 2 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均码长反推，不是逐周期峰值码长
                    # peakCodeLength（周期内各场 peakCodeLength 原值的最小值）——峰值码长是
                    # 周期内单场最佳码长，平均峰值码长是各场峰值的典型水平（码长越低
                    # 越好，见 typing_events PeaksUpdated）；与逐周期 avgPeakSpeed
                    # 同款均值口径（见 ADR-285），仅字段不同。
                    "avgPeakCodeLength": self._mean_peak_code_length(
                        weekly_peak_code_lengths.get(key, [])
                    ),
                    # Phase 80-part1：逐周期峰值击键（键/秒）——周期内各场
                    # peakKeyStroke 原值的最大值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均速度反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和，int）——总击键数计各场
                    # 击键速率原值之和，峰值击键是周期内单场峰值击键速率的最大值；
                    # 也不是逐周期峰值速度 peakSpeed（各场 peakSpeed 原值的最大值）
                    # ——峰值速度是单场内峰值速度（字/分），峰值击键是单场内峰值
                    # 击键速率（键/秒）；与逐周期 peakSpeed 同款峰值口径（见
                    # ADR-275），仅字段不同。
                    "peakKeyStroke": self._max_peak_key_stroke(
                        weekly_peak_key_strokes.get(key, [])
                    ),
                    # Phase 81-part1：逐周期平均峰值击键（键/秒）——周期内各场
                    # peakKeyStroke 原值的均值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均速度反推，不是逐周期峰值击键
                    # peakKeyStroke（周期内各场 peakKeyStroke 原值的最大值）——峰值击键是
                    # 周期内单场峰值击键速率的最大值，平均峰值击键是各场峰值的典型水平；
                    # 也不是逐周期总击键数 keyStrokes（各场 keyStroke 原值的和，int）——
                    # 总击键数计各场击键速率原值之和，平均峰值击键是各场峰值击键速率的均值；
                    # 与逐周期 avgPeakSpeed 同款均值口径（见 ADR-285），仅字段不同；
                    # 复用 Phase 80 已收集的各粒度 peak_key_strokes 列表，不新增遍历。
                    "avgPeakKeyStroke": self._mean_peak_key_stroke(
                        weekly_peak_key_strokes.get(key, [])
                    ),
                    # Phase 82-part1：逐周期平均击键（键/秒）——周期内各场
                    # keyStroke 原值的均值，取整 1 位小数；无有效击键速率的周期
                    # 为 0.0，不由字数、总击键数或平均速度反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和，int）——总击键数计各场
                    # 击键速率原值之和，平均击键是各场击键速率的均值；也不是逐周期
                    # 峰值击键 peakKeyStroke（各场 peakKeyStroke 原值的最大值）——
                    # 峰值击键是单场内峰值击键速率的最大值，平均击键是各场整场击键速率
                    # 的典型水平；与逐周期 speed 同款均值口径（见 ADR-259），仅字段不同。
                    "avgKeyStroke": self._mean_key_stroke(
                        weekly_key_stroke_rates.get(key, [])
                    ),
                    # Phase 84-part1：逐周期平均有效速度（字/分）——周期内各场
                    # 有效速度派生值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总耗时或平均速度反推，不是逐周期速度
                    # speed（周期内各场 speed 原值的均值）——速度是整场速度的
                    # 典型水平，有效速度是扣错后的有效速度；也不是逐周期平均
                    # 正确率 avgAccuracy（周期内各场正确率原值的均值）——正确率
                    # 是字符正确字数占比，有效速度是速度与正确率的乘积；与逐周期
                    # speed 同款均值口径（见 ADR-259），仅字段不同。
                    "avgEffectiveSpeed": self._mean_effective_speed(
                        weekly_effective_speeds.get(key, [])
                    ),
                    # Phase 85-part1：逐周期峰值有效速度（字/分）——周期内各场
                    # 有效速度派生值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总耗时或平均速度反推，不是逐周期平均
                    # 有效速度 avgEffectiveSpeed（周期内各场有效速度派生值的
                    # 均值）——平均有效速度是各场有效速度的典型水平，峰值有效
                    # 速度是周期内单场最佳有效速度；也不是逐周期最高速度
                    # maxSpeed（各场 speed 原值的最大值）——最高速度是整场速度
                    # 的最大值，峰值有效速度是扣错后有效速度的最大值；与逐周期
                    # peakSpeed 同款峰值口径（见 ADR-275），仅字段不同；复用
                    # Phase 84 已收集的各粒度 effective_speeds 列表，不新增遍历。
                    "peakEffectiveSpeed": self._max_effective_speed(
                        weekly_effective_speeds.get(key, [])
                    ),
                    # Phase 86-part1：逐周期峰值正确率（%）——周期内各场
                    # 正确率原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数或总耗时反推，不是逐周期正确率
                    # accuracy（周期内正确字数 / 字数）——accuracy 是周期
                    # 汇总比值，峰值正确率是各场正确率的最大值；也不是逐周期
                    # 平均正确率 avgAccuracy（周期内各场正确率原值的均值）——
                    # 平均正确率是各场正确率的典型水平，峰值正确率是周期内单场
                    # 最佳正确率；与逐周期 peakSpeed 同款峰值口径（见 ADR-275），
                    # 仅字段不同；复用 Phase 71 已收集的各粒度 accuracies 列表，
                    # 不新增遍历。
                    "peakAccuracy": self._max_accuracy(weekly_accuracies.get(key, [])),
                    # Phase 87-part1：逐周期峰值打词率（%）——周期内各场
                    # wordTypingRate 原值的最大值，取整 1 位小数；无有效打词率的周期
                    # 为 0.0，不由字数或总击键数反推，不是逐周期平均打词率
                    # avgWordTypingRate（周期内各场 wordTypingRate 原值的均值）——
                    # 平均打词率是各场打词率的典型水平，峰值打词率是周期内单场
                    # 最佳打词率；与逐周期 peakSpeed 同款峰值口径（见 ADR-275），
                    # 仅字段不同；复用 Phase 77 已收集的各粒度 word_typing_rates 列表，
                    # 不新增遍历。
                    "peakWordTypingRate": self._max_word_typing_rate(
                        weekly_word_typing_rates.get(key, [])
                    ),
                    # Phase 88-part1：逐周期峰值键准（%）——周期内各场
                    # keyAccuracy 原值的最大值，取整 1 位小数；无有效键准的周期
                    # 为 0.0，不由字数或正确率反推，不是逐周期平均键准
                    # keyAccuracy（周期内各场 keyAccuracy 原值的均值）——
                    # 平均键准是各场键准的典型水平，峰值键准是周期内单场
                    # 最佳键准；与逐周期 peakSpeed 同款峰值口径（见 ADR-275），
                    # 仅字段不同；复用 Phase 63 已收集的各粒度 key_accuracies 列表，
                    # 不新增遍历。
                    "peakKeyAccuracy": self._max_key_accuracy(
                        weekly_key_accuracies.get(key, [])
                    ),
                    # Phase 89-part1：逐周期平均错误字数（次）——周期内各场
                    # wrongNum 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数或总错误字数反推，不是逐周期错误字
                    # errorChars（周期内各场 wrongNum 原值的和，int，见 ADR-253）——
                    # errorChars 是周期错误总量，avgErrorChars 是各场错误字数的
                    # 典型水平；与逐周期 avgKeyStroke 同款均值口径（见 ADR-311），仅字段不同。
                    "avgErrorChars": self._mean_error_chars(
                        weekly_error_counts.get(key, [])
                    ),
                    # Phase 90-part1：逐周期峰值错误字数（次）——周期内各场
                    # wrongNum 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总错误字数或平均错误字数反推，不是逐周期错误字
                    # errorChars（周期内各场 wrongNum 原值的和，int，见 ADR-253）——
                    # errorChars 是周期错误总量，avgErrorChars 是各场错误字数的
                    # 典型水平，peakErrorChars 是周期内单场错误字数的最坏水平；与逐周期
                    # peakKeyStroke 同款峰值口径（见 ADR-307），仅字段不同；复用 Phase 89
                    # 已收集的各粒度 error_counts 列表，不新增收集。
                    "peakErrorChars": self._max_error_chars(
                        weekly_error_counts.get(key, [])
                    ),
                    "sessions": weekly_sessions.get(key, 0),
                }
            )
        return result

    def _get_monthly_trend(self, months: int = 12) -> list[dict[str, Any]]:
        records = self._load_normalized()["records"]
        monthly: dict[str, int] = defaultdict(int)
        monthly_time: dict[str, float] = defaultdict(float)
        monthly_errors: dict[str, int] = defaultdict(int)
        # Phase 89-part1：逐周期平均错误字数——落入该周期的各场 wrongNum
        # 原值（次，单场错误字数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 errorChars 同款守卫，见 ADR-253；0.0 计入均值——wrongNum
        # 记 0 是落库值本身，与平均击键同款，见 ADR-311）；均值在出项时
        # 取整 1 位小数。
        monthly_error_counts: dict[str, list[float]] = defaultdict(list)
        monthly_speeds: dict[str, list[float]] = defaultdict(list)
        # Phase 63-part1：逐周期平均键准——落入该周期的各场 keyAccuracy
        # 原值（%，与 get_summary() 的 average_key_accuracy 同口径；
        # 缺失 / 非法 / 负值不计入，与速度同款守卫）。
        monthly_key_accuracies: dict[str, list[float]] = defaultdict(list)
        # Phase 64-part1：逐周期场内峰值速度——落入该周期的各场 peakSpeed
        # 原值（字/分，单场内的峰值速度 ctx.peaks.speed；缺失 / 非法 / 负值
        # 不计入，与速度同款守卫）。
        monthly_peak_speeds: dict[str, list[float]] = defaultdict(list)
        # Phase 71-part1：逐周期平均正确率——落入该周期的各场正确率原值
        # （%，单场正确字数 / 单场字数 × 100，正确字数即已归一的单场字数
        # 减错误字数、下限钳制为 0，与 get_summary() 的 average_accuracy
        # 同口径，见 ADR-281；字数为 0 的场不计入，与速度同款守卫）。
        # 历史记录自 Phase 116-part1 起落库 accuracy（注册表 history_key
        # 为 accuracy，见 metrics.py；网关 _normalize_record 以 _safe_float
        # 归一），但趋势仍由 charNum / wrongNum 派生——Phase 116 前落库的
        # 旧记录无此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期均值
        # （与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；
        # 字数为 0 的场不计入——落库 accuracy 对无字场记 100.0
        # （SessionStat 定义），趋势口径不收该约定，见 ADR-379。
        monthly_accuracies: dict[str, list[float]] = defaultdict(list)
        # Phase 72-part1：逐周期总击键数——落入该周期的各场 keyStroke
        # 原值（次，单场击键总数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数或平均速度反推。
        monthly_key_strokes: dict[str, int] = defaultdict(int)
        # Phase 73-part1：逐周期总修正次数——落入该周期的各场 correctionCount
        # 原值（次，单场回改次数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数、总击键数或平均速度反推。
        monthly_corrections: dict[str, int] = defaultdict(int)
        # Phase 91-part1：逐周期平均修正次数——落入该周期的各场 correctionCount
        # 原值（次，单场回改次数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 corrections 不同——总量用 isinstance ≥ 0 守卫跳过非法场，
        # 均值用 _safe_int 钳制为 0 计入分母，见 ADR-329；0.0 计入均值——
        # correctionCount 记 0 是落库值本身，与平均错字同款，见 ADR-325）；
        # 均值在出项时取整 1 位小数。
        monthly_correction_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 74-part1：逐周期总退格次数——落入该周期的各场 backspaceCount
        # 原值（次，单场退格次数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数、总击键数、总修正次数或平均速度反推。
        monthly_backspaces: dict[str, int] = defaultdict(int)
        # Phase 93-part1：逐周期平均退格次数——落入该周期的各场 backspaceCount
        # 原值（次，单场退格次数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 backspaces 不同——总量用 isinstance ≥ 0 守卫跳过非法场，
        # 均值用 _safe_int 钳制为 0 计入分母，见 ADR-333；0.0 计入均值——
        # backspaceCount 记 0 是落库值本身，与平均错字同款，见 ADR-325）；
        # 均值在出项时取整 1 位小数。
        monthly_backspace_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 75-part1：逐周期总标顶次数——落入该周期的各场 biaoDingCount
        # 原值（次，单场标顶次数；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫）；出项时为 int，不由字数、总击键数、总修正次数、总退格次数或平均速度反推。
        monthly_biao_dings: dict[str, int] = defaultdict(int)
        # Phase 95-part1：逐周期平均标顶次数——落入该周期的各场 biaoDingCount
        # 原值（次，单场标顶次数；缺失 / 非法 / 负值由 _safe_int 钳制为 0，
        # 与逐周期 biaoDings 不同——总量用 isinstance ≥ 0 守卫跳过非法场，
        # 均值用 _safe_int 钳制为 0 计入分母，见 ADR-337；0.0 计入均值——
        # biaoDingCount 记 0 是落库值本身，与平均错字同款，见 ADR-325）；
        # 均值在出项时取整 1 位小数。
        monthly_biao_ding_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 97-part1：逐周期平均耗时——落入该周期的各场 time
        # 原值（秒，单场耗时；缺失 / 非法 / 负值由 _safe_time_seconds 钳制
        # 为 0.0，与逐周期 timeSeconds 同款守卫，见 ADR-251；0.0 计入均值——
        # time 记 0 是落库值本身，与总耗时同款，见 ADR-251）；均值在出项时
        # 取整 1 位小数。
        monthly_times: dict[str, list[float]] = defaultdict(list)
        # Phase 99-part1：逐周期平均字数——落入该周期的各场 charNum
        # 原值（字，单场字数；缺失 / 非法 / 负值由 _safe_int 钳制
        # 为 0，与逐周期 chars 同款守卫，见 ADR-253；0 计入均值——
        # charNum 记 0 是落库值本身，与总量同款，见 ADR-253）；均值在出项时
        # 取整 1 位小数。
        monthly_char_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 101-part1：逐周期平均正确字数——落入该周期的各场正确字数
        # 原值（字，单场正确字数 = max(charNum - wrongNum, 0)，与逐周期
        # correctChars 同款派生口径，见 ADR-257；缺失 / 非法 / 负值由
        # _safe_int 钳制为 0，与逐周期 chars 同款守卫，见 ADR-253；0 计入均值——
        # 正确字数记 0 是派生值本身（单场全错或无字），与总量同款，见 ADR-257）；
        # 均值在出项时取整 1 位小数。
        monthly_correct_char_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 103-part1：逐周期平均单场击键总数——落入该周期的各场 keyStrokeCount
        # 原值（次，单场击键总数，见 metrics.py「键数」，Phase 103 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0，与逐周期 chars 同款守卫，见 ADR-253；
        # 0 计入均值——keyStrokeCount 记 0 是落库值本身（无击键场）与旧记录缺失的归一值，
        # 与平均修正次数同款口径，见 ADR-329；旧记录（Phase 103 前落库）无此键，归一为 0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-353；均值在出项时取整 1 位小数。
        monthly_key_stroke_counts: dict[str, list[float]] = defaultdict(list)
        # Phase 127-part1：逐周期平均最慢字耗时——落入该周期的各场 slowestCharTime
        # 原值（秒，单场最慢字耗时，见 metrics.py「最慢字耗时」，Phase 121 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0，与逐周期 avgTime 同款守卫，见 ADR-341；
        # 0.0 计入均值——slowestCharTime 记 0.0 是落库值本身（无慢字场）与旧记录缺失的归一值，
        # 与平均耗时同款口径，见 ADR-341；旧记录（Phase 121 前落库）无此键，归一为 0.0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-401；均值在出项时取整 1 位小数。
        monthly_slowest_char_times: dict[str, list[float]] = defaultdict(list)
        # Phase 132-part1：逐周期平均最长连错——落入该周期的各场 longestWrongStreak
        # 原值（字，单场最长连错，见 metrics.py「最长连错」，Phase 128 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与逐周期 avgCorrectChars 同款守卫，见 ADR-257；
        # 0 计入均值——longestWrongStreak 记 0 是落库值本身（全错场）与旧记录缺失的归一值，
        # 与平均击键总数同款口径，见 ADR-353；旧记录（Phase 128 前落库）无此键，归一为 0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-411；均值在出项时取整 1 位小数。
        monthly_longest_wrong_streaks: dict[str, list[float]] = defaultdict(list)
        # Phase 131-part1：逐周期平均最长连对——落入该周期的各场 longestCorrectStreak
        # 原值（字，单场最长连对，见 metrics.py「最长连对」，Phase 126 起进历史记录；
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与逐周期 avgCorrectChars 同款守卫，见 ADR-257；
        # 0 计入均值——longestCorrectStreak 记 0 是落库值本身（全错场）与旧记录缺失的归一值，
        # 与平均击键总数同款口径，见 ADR-353；旧记录（Phase 126 前落库）无此键，归一为 0 计入均值，
        # 故含旧记录的周期均值会被拉低，见 ADR-409；均值在出项时取整 1 位小数。
        monthly_longest_correct_streaks: dict[str, list[float]] = defaultdict(list)
        # Phase 76-part1：逐周期平均码长——落入该周期的各场 codeLength
        # 原值（键/字，单场击键总数 / 单场字数，见 metrics.py「码长」；
        # 缺失 / 非法 / 负值不计入，与速度同款守卫；字数为 0 的场不计入，
        # 与平均正确率同款守卫，见 ADR-289）；均值在出项时取整 2 位小数。
        monthly_code_lengths: dict[str, list[float]] = defaultdict(list)
        # Phase 77-part1：逐周期平均打词率——落入该周期的各场 wordTypingRate
        # 原值（%，词组字符数 / 总已输入字符数 × 100，见 typing_service
        # _compute_word_typing_rate；缺失 / 非法 / 负值不计入，与速度同款
        # 守卫；字数为 0 的场不计入——无字场无已输入字符，打词率无定义，
        # 与平均正确率同款守卫，见 ADR-289）；均值在出项时取整 1 位小数。
        monthly_word_typing_rates: dict[str, list[float]] = defaultdict(list)
        # Phase 78-part1：逐周期峰值码长——落入该周期的各场 peakCodeLength
        # 原值（键/字，单场内历次码长的最小值，即最佳码长，码长越低越好，
        # 见 typing_events PeaksUpdated；缺失 / 非法 / 负值不计入，与速度
        # 同款守卫；0.0 为“无峰值”哨兵（未出现时记 0.0，见 metrics
        # _peak_code_length），不进最小值；字数为 0 的场不计入，与平均正确率
        # 同款守卫，见 ADR-289）；最小值在出项时取整 2 位小数。
        monthly_peak_code_lengths: dict[str, list[float]] = defaultdict(list)
        # Phase 80-part1：逐周期峰值击键——落入该周期的各场 peakKeyStroke
        # 原值（键/秒，单场内峰值击键速率，见 typing_events PeaksUpdated：
        # state.peak_key_stroke = max(state.peak_key_stroke, s.keyStroke)，
        # 1 秒峰值守卫；缺失 / 非法 / 负值不计入，与峰值速度同款守卫）。
        monthly_peak_key_strokes: dict[str, list[float]] = defaultdict(list)
        # Phase 82-part1：逐周期平均击键——落入该周期的各场 keyStroke
        # 原值（键/秒，单场平均击键速率，见 SessionStat.keyStroke：
        # key_stroke_count / time，time 为 0 时记 0.0；缺失 / 非法 /
        # 负值不计入，与速度同款守卫；0.0 计入均值——time 为 0 的场
        # keyStroke 记 0.0 是落库值本身，与速度同款，见 ADR-259）。
        monthly_key_stroke_rates: dict[str, list[float]] = defaultdict(list)
        # Phase 84-part1：逐周期平均有效速度——落入该周期的各场有效速度
        # 派生值（字/分，单场 speed × 单场正确率 / 100，正确率同 Phase 71
        # 派生口径：单场正确字数 / 单场字数 × 100，正确字数即已归一的单场
        # 字数减错误字数、下限钳制为 0；见 SessionStat.effectiveSpeed：
        # speed * (accuracy / 100)；历史记录自 Phase 115-part1 起落库
        # effectiveSpeed（注册表 history_key 为 effectiveSpeed，见
        # metrics.py；网关 _normalize_record 以 _safe_float 归一），但
        # 趋势仍由 speed 与 charNum / wrongNum 派生——Phase 115 前落库
        # 的旧记录无此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期
        # 均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353），
        # 不由逐周期 speed 或 avgAccuracy 反推；
        # 缺失 / 非法 / 负值 speed 不计入，与速度同款守卫；字数为 0 的场
        # 不计入——无字场正确率无定义，与平均正确率同款守卫，见 ADR-289；
        # 0.0 计入均值——speed 为 0 的场有效速度记 0.0 是派生值本身，
        # 与速度同款，见 ADR-259）。
        monthly_effective_speeds: dict[str, list[float]] = defaultdict(list)
        monthly_sessions: dict[str, int] = defaultdict(int)
        for r in records:
            dt = self._parse_record_datetime(r.get("date"))
            if dt:
                key = dt.strftime("%Y-%m")
                monthly[key] += self._safe_int(r.get("charNum"))
                # Phase 99-part1：逐周期平均字数——各场 charNum 原值
                # 收集（字，单场字数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 chars 同款守卫，见 ADR-253；
                # 0.0 计入均值——charNum 记 0 是落库值本身，与总量同款，
                # 见 ADR-253）；均值在出项时取整 1 位小数。
                monthly_char_counts[key].append(
                    finite_float(self._safe_int(r.get("charNum")))
                )
                # Phase 101-part1：逐周期平均正确字数——各场正确字数原值
                # 收集（字，单场正确字数 = max(charNum - wrongNum, 0)，与逐周期
                # correctChars 同款派生口径，见 ADR-257；缺失 / 非法 / 负值由
                # _safe_int 钳制为 0，与逐周期 chars 同款守卫，见 ADR-253；
                # 0.0 计入均值——正确字数记 0 是派生值本身，与总量同款，
                # 见 ADR-257）；均值在出项时取整 1 位小数。
                monthly_correct_char_counts[key].append(
                    finite_float(
                        max(
                            self._safe_int(r.get("charNum"))
                            - self._safe_int(r.get("wrongNum")),
                            0,
                        )
                    )
                )
                # Phase 103-part1：逐周期平均单场击键总数——各场 keyStrokeCount 原值
                # 收集（次，单场击键总数；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，
                # 与平均修正次数同款守卫，见 ADR-329；0 计入均值——keyStrokeCount 记 0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                monthly_key_stroke_counts[key].append(
                    finite_float(self._safe_int(r.get("keyStrokeCount")))
                )
                # Phase 127-part1：逐周期平均最慢字耗时——各场 slowestCharTime 原值
                # 收集（秒，单场最慢字耗时；缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0 计入均值，
                # 与平均耗时同款守卫，见 ADR-341；0.0 计入均值——slowestCharTime 记 0.0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                monthly_slowest_char_times[key].append(
                    self._safe_time_seconds(r.get("slowestCharTime"))
                )
                # Phase 132-part1：逐周期平均最长连错——各场 longestWrongStreak 原值
                # 收集（字，单场最长连错；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，
                # 与平均正确字数同款守卫，见 ADR-257；0 计入均值——longestWrongStreak 记 0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                monthly_longest_wrong_streaks[key].append(
                    finite_float(self._safe_int(r.get("longestWrongStreak")))
                )
                # Phase 131-part1：逐周期平均最长连对——各场 longestCorrectStreak 原值
                # 收集（字，单场最长连对；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，
                # 与平均正确字数同款守卫，见 ADR-257；0 计入均值——longestCorrectStreak 记 0 是落库值本身，
                # 与总量同款，见 ADR-253；均值在出项时取整 1 位小数。
                monthly_longest_correct_streaks[key].append(
                    finite_float(self._safe_int(r.get("longestCorrectStreak")))
                )
                monthly_sessions[key] += 1
                monthly_time[key] += self._safe_time_seconds(r.get("time"))
                # Phase 97-part1：逐周期平均耗时——各场 time 原值
                # 收集（秒，单场耗时；缺失 / 非法 / 负值由 _safe_time_seconds
                # 钳制为 0.0，与逐周期 timeSeconds 同款守卫，见 ADR-251；
                # 0.0 计入均值——time 记 0 是落库值本身，与总耗时同款，
                # 见 ADR-251）；均值在出项时取整 1 位小数。
                monthly_times[key].append(self._safe_time_seconds(r.get("time")))
                monthly_errors[key] += self._safe_int(r.get("wrongNum"))
                # Phase 89-part1：逐周期平均错误字数——各场 wrongNum 原值
                # 收集（次，单场错误字数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 errorChars 同款守卫，见 ADR-253；0.0 计入
                # 均值——wrongNum 记 0 是落库值本身，与平均击键同款，见 ADR-311）；
                # 均值在出项时取整 1 位小数。
                monthly_error_counts[key].append(
                    finite_float(self._safe_int(r.get("wrongNum")))
                )
                speed = r.get("speed")
                if isinstance(speed, (int, float)) and speed >= 0:
                    monthly_speeds[key].append(float(speed))
                # Phase 63-part1：逐周期平均键准——各场 keyAccuracy 原值
                # 收集，缺失 / 非法 / 负值不计入（与 get_summary() 的
                # average_key_accuracy 同口径）；均值在出项时取整 1 位小数。
                key_accuracy = r.get("keyAccuracy")
                if isinstance(key_accuracy, (int, float)) and key_accuracy >= 0:
                    monthly_key_accuracies[key].append(float(key_accuracy))
                # Phase 64-part1：逐周期场内峰值速度——各场 peakSpeed 原值
                # 收集，缺失 / 非法 / 负值不计入（与速度同款守卫）；最大值
                # 在出项时取整 1 位小数。
                peak_speed = r.get("peakSpeed")
                if isinstance(peak_speed, (int, float)) and peak_speed >= 0:
                    monthly_peak_speeds[key].append(float(peak_speed))
                # Phase 71-part1：逐周期平均正确率——各场正确率原值收集
                # （单场正确字数 / 单场字数 × 100，正确字数即已归一的
                # 单场字数减错误字数、下限钳制为 0，与 get_summary() 的
                # average_accuracy 同口径，见 ADR-281；字数为 0 的场
                # 不计入）；均值在出项时取整 1 位小数。
                chars = self._safe_int(r.get("charNum"))
                errors = self._safe_int(r.get("wrongNum"))
                if chars > 0:
                    monthly_accuracies[key].append(
                        100.0 * max(chars - errors, 0) / chars
                    )
                # Phase 72-part1：逐周期总击键数——各场 keyStroke 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                key_strokes = r.get("keyStroke")
                if isinstance(key_strokes, (int, float)) and key_strokes >= 0:
                    monthly_key_strokes[key] += int(key_strokes)
                # Phase 73-part1：逐周期总修正次数——各场 correctionCount 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                corrections = r.get("correctionCount")
                if isinstance(corrections, (int, float)) and corrections >= 0:
                    monthly_corrections[key] += int(corrections)
                # Phase 91-part1：逐周期平均修正次数——各场 correctionCount 原值
                # 收集（次，单场回改次数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 corrections 不同——总量用 isinstance ≥ 0 守卫
                # 跳过非法场，均值用 _safe_int 钳制为 0 计入分母，见 ADR-329；
                # 0.0 计入均值——correctionCount 记 0 是落库值本身，与平均错字
                # 同款，见 ADR-325）；均值在出项时取整 1 位小数。
                monthly_correction_counts[key].append(
                    finite_float(self._safe_int(r.get("correctionCount")))
                )
                # Phase 74-part1：逐周期总退格次数——各场 backspaceCount 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                backspaces = r.get("backspaceCount")
                if isinstance(backspaces, (int, float)) and backspaces >= 0:
                    monthly_backspaces[key] += int(backspaces)
                # Phase 93-part1：逐周期平均退格次数——各场 backspaceCount 原值
                # 收集（次，单场退格次数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 backspaces 不同——总量用 isinstance ≥ 0 守卫
                # 跳过非法场，均值用 _safe_int 钳制为 0 计入分母，见 ADR-333；
                # 0.0 计入均值——backspaceCount 记 0 是落库值本身，与平均错字
                # 同款，见 ADR-325）；均值在出项时取整 1 位小数。
                monthly_backspace_counts[key].append(
                    finite_float(self._safe_int(r.get("backspaceCount")))
                )
                # Phase 75-part1：逐周期总标顶次数——各场 biaoDingCount 原值
                # 相加（int；缺失 / 非法 / 负值不计入，与速度同款守卫）。
                biao_dings = r.get("biaoDingCount")
                if isinstance(biao_dings, (int, float)) and biao_dings >= 0:
                    monthly_biao_dings[key] += int(biao_dings)
                # Phase 95-part1：逐周期平均标顶次数——各场 biaoDingCount 原值
                # 收集（次，单场标顶次数；缺失 / 非法 / 负值由 _safe_int 钳制
                # 为 0，与逐周期 biaoDings 不同——总量用 isinstance ≥ 0 守卫
                # 跳过非法场，均值用 _safe_int 钳制为 0 计入分母，见 ADR-337；
                # 0.0 计入均值——biaoDingCount 记 0 是落库值本身，与平均错字
                # 同款，见 ADR-325）；均值在出项时取整 1 位小数。
                monthly_biao_ding_counts[key].append(
                    finite_float(self._safe_int(r.get("biaoDingCount")))
                )
                # Phase 76-part1：逐周期平均码长——各场 codeLength 原值
                # 收集（键/字，单场击键总数 / 单场字数；缺失 / 非法 / 负值
                # 不计入，与速度同款守卫；字数为 0 的场不计入——码长在
                # 无字场上无定义，SessionStat.codeLength 此时为哨兵 0.0，
                # 与平均正确率同款守卫，见 ADR-289）；均值在出项时取整
                # 2 位小数。
                code_length = r.get("codeLength")
                if (
                    chars > 0
                    and isinstance(code_length, (int, float))
                    and code_length >= 0
                ):
                    monthly_code_lengths[key].append(float(code_length))
                # Phase 77-part1：逐周期平均打词率——各场 wordTypingRate 原值
                # 收集（%，词组字符数 / 总已输入字符数 × 100；缺失 / 非法 /
                # 负值不计入，与速度同款守卫；字数为 0 的场不计入——无字场
                # 无已输入字符，打词率无定义，与平均正确率同款守卫，见 ADR-289）；
                # 均值在出项时取整 1 位小数。
                word_typing_rate = r.get("wordTypingRate")
                if (
                    chars > 0
                    and isinstance(word_typing_rate, (int, float))
                    and word_typing_rate >= 0
                ):
                    monthly_word_typing_rates[key].append(float(word_typing_rate))
                # Phase 78-part1：逐周期峰值码长——各场 peakCodeLength 原值
                # 收集（键/字，单场内历次码长的最小值；缺失 / 非法 / 负值
                # 不计入，与速度同款守卫；0.0 为“无峰值”哨兵，不进最小值；
                # 字数为 0 的场不计入——无字场峰值无定义，与平均正确率
                # 同款守卫，见 ADR-289）；最小值在出项时取整 2 位小数。
                peak_code_length = r.get("peakCodeLength")
                if (
                    chars > 0
                    and isinstance(peak_code_length, (int, float))
                    and peak_code_length > 0
                ):
                    monthly_peak_code_lengths[key].append(float(peak_code_length))
                # Phase 80-part1：逐周期峰值击键——各场 peakKeyStroke 原值
                # 收集（键/秒，单场内峰值击键速率，见 typing_events
                # PeaksUpdated；缺失 / 非法 / 负值不计入，与峰值速度同款
                # 守卫）；最大值在出项时取整 1 位小数。
                peak_key_stroke = r.get("peakKeyStroke")
                if isinstance(peak_key_stroke, (int, float)) and peak_key_stroke >= 0:
                    monthly_peak_key_strokes[key].append(float(peak_key_stroke))
                # Phase 82-part1：逐周期平均击键——各场 keyStroke 原值
                # 收集（键/秒，单场平均击键速率，见 SessionStat.keyStroke；
                # 缺失 / 非法 / 负值不计入，与速度同款守卫；0.0 计入均值）；
                # 均值在出项时取整 1 位小数。
                key_stroke = r.get("keyStroke")
                if isinstance(key_stroke, (int, float)) and key_stroke >= 0:
                    monthly_key_stroke_rates[key].append(float(key_stroke))
                # Phase 84-part1：逐周期平均有效速度——各场有效速度派生值
                # 收集（字/分，单场 speed × 单场正确率 / 100，正确率同
                # Phase 71 派生口径；speed 缺失 / 非法 / 负值不计入，与
                # 速度同款守卫；字数为 0 的场不计入，与平均正确率同款守卫，
                # 见 ADR-289；0.0 计入均值）；均值在出项时取整 1 位小数。
                if chars > 0 and isinstance(speed, (int, float)) and speed >= 0:
                    monthly_effective_speeds[key].append(
                        float(speed) * max(chars - errors, 0) / chars
                    )

        today = self._today()
        result = []
        for i in range(months - 1, -1, -1):
            month = self._shift_month(today.year, today.month, -i)
            key = f"{month[0]:04d}-{month[1]:02d}"
            result.append(
                {
                    "date": key,
                    "period": "month",
                    "chars": monthly.get(key, 0),
                    "timeSeconds": round(monthly_time.get(key, 0.0), 1),
                    "errorChars": monthly_errors.get(key, 0),
                    "correctChars": max(
                        0, monthly.get(key, 0) - monthly_errors.get(key, 0)
                    ),
                    # Phase 55-part1：逐周期正确率（%）——已归一的正确字数 /
                    # 字数，取整 1 位小数；无字周期为 0.0，不由字数或平均
                    # 速度反推，与设置页按日趋势错误率分图同款百分比口径。
                    "accuracy": self._accuracy(
                        monthly.get(key, 0), monthly_errors.get(key, 0)
                    ),
                    # Phase 56-part1：逐周期速度（字/分）——周期内各场
                    # speed 原值的均值，取整 1 位小数；无有效速度的周期
                    # 为 0.0，不由字数或总耗时反推。
                    "speed": self._mean_speed(monthly_speeds.get(key, [])),
                    # Phase 62-part1：逐周期最高速度（字/分）——周期内各场
                    # speed 原值的最大值，取整 1 位小数；无有效速度的周期
                    # 为 0.0，与 get_summary() 的 max_speed 同口径。
                    "maxSpeed": self._max_speed(monthly_speeds.get(key, [])),
                    # Phase 63-part1：逐周期平均键准（%）——周期内各场
                    # keyAccuracy 原值的均值，取整 1 位小数；无有效键准
                    # 的周期为 0.0，不由字数或正确率反推，与 get_summary()
                    # 的 average_key_accuracy 同口径（各场 keyAccuracy
                    # 原值取均值；不是字符正确率 accuracy——键准是击键
                    # 准确率，正确率是字符正确字数占比，见 ADR-273）。
                    "keyAccuracy": self._mean_key_accuracy(
                        monthly_key_accuracies.get(key, [])
                    ),
                    # Phase 64-part1：逐周期场内峰值速度（字/分）——周期内各场
                    # peakSpeed 原值的最大值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数或总耗时反推，不是最高速度 maxSpeed
                    # （各场 speed 原值的最大值，见 ADR-271）——peakSpeed 是
                    # 单场内的峰值速度（ctx.peaks.speed），maxSpeed 是单场
                    # 整体速度 speed 的周期最大值，见 ADR-275。
                    "peakSpeed": self._max_peak_speed(monthly_peak_speeds.get(key, [])),
                    # Phase 69-part1：逐周期平均峰值速度（字/分）——周期内各场
                    # peakSpeed 原值的均值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数或总耗时反推，不是场内峰值速度
                    # peakSpeed（周期内各场 peakSpeed 原值的最大值）。
                    "avgPeakSpeed": self._mean_peak_speed(
                        monthly_peak_speeds.get(key, [])
                    ),
                    # Phase 71-part1：逐周期平均正确率（%）——周期内各场
                    # 正确率原值的均值，取整 1 位小数；无有效正确率的周期
                    # 为 0.0，不由字数或总耗时反推，不是逐周期正确率
                    # accuracy（周期内正确字数 / 字数，见 ADR-257）——
                    # accuracy 是周期汇总比值，avgAccuracy 是各场正确率
                    # 取均值；与逐周期 keyAccuracy 同款均值口径（见
                    # ADR-273），仅字段不同。
                    "avgAccuracy": self._mean_accuracy(monthly_accuracies.get(key, [])),
                    # Phase 72-part1：逐周期总击键数（次）——周期内各场
                    # keyStroke 原值的和，int；无有效击键的周期为 0，
                    # 不由字数或平均速度反推，不是逐周期字数 chars
                    # （各场 charNum 原值的和）——字数计字符，击键数计
                    # 按键（含退格等修正键）。
                    "keyStrokes": monthly_key_strokes.get(key, 0),
                    # Phase 73-part1：逐周期总修正次数（次）——周期内各场
                    # correctionCount 原值的和，int；无有效修正的周期为 0，
                    # 不由字数、总击键数或平均速度反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和）——击键数计按键
                    # （含退格等修正键），修正次数只计回改动作。
                    "corrections": monthly_corrections.get(key, 0),
                    # Phase 91-part1：逐周期平均修正次数（次）——周期内各场
                    # correctionCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数或总修正次数反推，不是逐周期总修正次数
                    # corrections（各场 correctionCount 原值的和，int，见 ADR-293）——
                    # corrections 是周期修正总量，avgCorrections 是各场修正次数的
                    # 典型水平；与逐周期 avgErrorChars 同款均值口径（见 ADR-325），仅字段不同；
                    # 新增各粒度 correction_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 corrections 的 isinstance ≥ 0 守卫不同，
                    # 见 ADR-329）。
                    "avgCorrections": self._mean_corrections(
                        monthly_correction_counts.get(key, [])
                    ),
                    # Phase 92-part1：逐周期峰值修正次数（次）——周期内各场
                    # correctionCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数或平均修正次数反推，不是逐周期总修正次数
                    # corrections（各场 correctionCount 原值的和，int，见 ADR-293）——
                    # corrections 是周期修正总量，avgCorrections 是各场修正次数的
                    # 典型水平，peakCorrections 是周期内单场修正次数的最坏水平；与逐周期
                    # peakErrorChars 同款峰值口径（见 ADR-327），仅字段不同；复用 Phase 91
                    # 已收集的各粒度 correction_counts 列表，不新增收集。
                    "peakCorrections": self._max_corrections(
                        monthly_correction_counts.get(key, [])
                    ),
                    # Phase 74-part1：逐周期总退格次数（次）——周期内各场
                    # backspaceCount 原值的和，int；无有效退格的周期为 0，
                    # 不由字数、总击键数、总修正次数或平均速度反推，不是逐周期总修正次数
                    # corrections（各场 correctionCount 原值的和）——修正次数只计回改动作，
                    # 退格次数只计退格键。
                    "backspaces": monthly_backspaces.get(key, 0),
                    # Phase 93-part1：逐周期平均退格次数（次）——周期内各场
                    # backspaceCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数或总退格次数反推，不是逐周期总退格次数
                    # backspaces（各场 backspaceCount 原值的和，int，见 ADR-295）——
                    # backspaces 是周期退格总量，avgBackspaces 是各场退格次数的
                    # 典型水平；与逐周期 avgCorrections 同款均值口径（见 ADR-329），仅字段不同；
                    # 新增各粒度 backspace_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 backspaces 的 isinstance ≥ 0 守卫不同，
                    # 见 ADR-333）。
                    "avgBackspaces": self._mean_backspaces(
                        monthly_backspace_counts.get(key, [])
                    ),
                    # Phase 94-part1：逐周期峰值退格次数（次）——周期内各场
                    # backspaceCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数或平均退格次数反推，不是逐周期总退格次数
                    # backspaces（各场 backspaceCount 原值的和，int，见 ADR-295）——
                    # backspaces 是周期退格总量，avgBackspaces 是各场退格次数的
                    # 典型水平，peakBackspaces 是周期内单场退格次数的最坏水平；与逐周期
                    # peakCorrections 同款峰值口径（见 ADR-331），仅字段不同；复用 Phase 93
                    # 已收集的各粒度 backspace_counts 列表，不新增收集。
                    "peakBackspaces": self._max_backspaces(
                        monthly_backspace_counts.get(key, [])
                    ),
                    # Phase 75-part1：逐周期总标顶次数（次）——周期内各场
                    # biaoDingCount 原值的和，int；无有效标顶的周期为 0，
                    # 不由字数、总击键数、总修正次数、总退格次数或平均速度反推，不是逐周期总退格次数
                    # backspaces（各场 backspaceCount 原值的和）——退格次数只计退格键，
                    # 标顶次数只计标点顶字上屏。
                    "biaoDings": monthly_biao_dings.get(key, 0),
                    # Phase 95-part1：逐周期平均标顶次数（次）——周期内各场
                    # biaoDingCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数或总标顶次数反推，不是逐周期总标顶次数
                    # biaoDings（各场 biaoDingCount 原值的和，int，见 ADR-295）——
                    # biaoDings 是周期标顶总量，avgBiaoDings 是各场标顶次数的
                    # 典型水平；与逐周期 avgCorrections 同款均值口径（见 ADR-329），仅字段不同；
                    # 新增各粒度 biao_ding_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 biaoDings 的 isinstance ≥ 0 守卫不同，
                    # 见 ADR-337）。
                    "avgBiaoDings": self._mean_biao_dings(
                        monthly_biao_ding_counts.get(key, [])
                    ),
                    # Phase 96-part1：逐周期峰值标顶次数（次）——周期内各场
                    # biaoDingCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总标顶次数
                    # biaoDings（各场 biaoDingCount 原值的和，int，见 ADR-295）——
                    # biaoDings 是周期标顶总量，avgBiaoDings 是各场标顶次数的
                    # 典型水平，peakBiaoDings 是周期内单场标顶次数的最坏水平；与逐周期
                    # peakBackspaces 同款峰值口径（见 ADR-335），仅字段不同；复用 Phase 95
                    # 已收集的各粒度 biao_ding_counts 列表，不新增收集。
                    "peakBiaoDings": self._max_biao_dings(
                        monthly_biao_ding_counts.get(key, [])
                    ),
                    # Phase 97-part1：逐周期平均耗时（秒）——周期内各场
                    # time 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总耗时
                    # timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgTime 是各场耗时的
                    # 典型水平；与逐周期 avgBiaoDings 同款均值口径（见 ADR-337），仅字段不同；新增各粒度
                    # times 收集列表（缺失 / 非法 / 负值由 _safe_time_seconds
                    # 钳制为 0.0 计入分母，与总量 timeSeconds 的守卫相同——
                    # 总量亦用 _safe_time_seconds 累加，见 ADR-251，均值 × 场次恒等于总耗时）。
                    "avgTime": self._mean_time(monthly_times.get(key, [])),
                    # Phase 98-part1：逐周期峰值耗时（秒）——周期内各场
                    # time 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总耗时
                    # timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，peakTime 是周期内单场耗时的
                    # 最坏水平；与逐周期 peakBiaoDings 同款峰值口径（见 ADR-339），仅字段不同；复用 Phase 97
                    # 已收集的各粒度 times 列表，不新增收集（缺失 / 非法 / 负值由 _safe_time_seconds
                    # 钳制为 0.0 计入峰值，与总量 timeSeconds 的守卫相同——
                    # 总量亦用 _safe_time_seconds 累加，见 ADR-251；0.0 不影响最大值）。
                    "peakTime": self._max_time(monthly_times.get(key, [])),
                    # Phase 99-part1：逐周期平均字数（字）——周期内各场
                    # charNum 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数
                    # chars（各场 charNum 原值的和，int）——
                    # chars 是周期字数总量，avgChars 是各场字数的
                    # 典型水平；与逐周期 avgTime 同款均值口径（见 ADR-341），仅字段不同；新增各粒度
                    # char_counts 收集列表（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入分母，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253，均值 × 场次恒等于总字数）。
                    "avgChars": self._mean_chars(monthly_char_counts.get(key, [])),
                    # Phase 100-part1：逐周期峰值字数（字）——周期内各场
                    # charNum 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数
                    # chars（各场 charNum 原值的和，int）——
                    # chars 是周期字数总量，peakChars 是周期内单场字数的
                    # 最高水平；与逐周期 peakTime 同款峰值口径（见 ADR-343），仅字段不同；复用 Phase 99
                    # 已收集的各粒度 char_counts 列表，不新增收集（缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0 计入峰值，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253；0.0 不影响最大值）。
                    "peakChars": self._max_chars(monthly_char_counts.get(key, [])),
                    # Phase 101-part1：逐周期平均正确字数（字）——周期内各场
                    # 正确字数原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
                    # correctChars（各场正确字数原值的和，int）——
                    # correctChars 是周期正确字数总量，avgCorrectChars 是各场正确字数的
                    # 典型水平；与逐周期 avgChars 同款均值口径（见 ADR-345），仅字段不同；新增各粒度
                    # correct_char_counts 收集列表（单场正确字数 = max(charNum -
                    # wrongNum, 0)，与总量 correctChars 同款派生口径，见 ADR-257；缺失 /
                    # 非法 / 负值由 _safe_int 钳制为 0 计入分母，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253，均值 × 场次恒等于总正确字数）。
                    "avgCorrectChars": self._mean_correct_chars(
                        monthly_correct_char_counts.get(key, [])
                    ),
                    # Phase 102-part1：逐周期峰值正确字数（字）——周期内各场
                    # 正确字数原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
                    # correctChars（各场正确字数原值的和，int）——
                    # correctChars 是周期正确字数总量，peakCorrectChars 是各场正确字数的
                    # 最高水平；与逐周期 peakChars 同款峰值口径（见 ADR-347），仅字段不同；复用 Phase 101
                    # 已收集的各粒度 correct_char_counts 列表，不新增收集（单场正确字数 = max(charNum -
                    # wrongNum, 0)，与总量 correctChars 同款派生口径，见 ADR-257；缺失 /
                    # 非法 / 负值由 _safe_int 钳制为 0 计入峰值，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加，见 ADR-253；0.0 不影响最大值）。
                    "peakCorrectChars": self._max_correct_chars(
                        monthly_correct_char_counts.get(key, [])
                    ),
                    # Phase 103-part1：逐周期平均单场击键总数（次）——周期内各场
                    # keyStrokeCount 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # keyStrokes（各场 keyStroke 速率原值的和，int，见 ADR-283）——
                    # keyStrokes 是周期击键速率总量，avgKeyStrokeCount 是各场击键总数的
                    # 典型水平；与逐周期 avgCorrectChars 同款均值口径（见 ADR-349），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均修正次数同款守卫，见 ADR-329；
                    # 均值 × 场次恒等于总击键总数（取整 1 位小数后至多差 0.05 × 场次，见 ADR-353）。
                    "avgKeyStrokeCount": self._mean_key_stroke_count(
                        monthly_key_stroke_counts.get(key, [])
                    ),
                    # Phase 104-part1：逐周期峰值单场击键总数（次）——周期内各场
                    # keyStrokeCount 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # keyStrokes（各场 keyStroke 速率原值的和，int，见 ADR-283）——
                    # keyStrokes 是周期击键速率总量，peakKeyStrokeCount 是各场击键总数的
                    # 最高水平；与逐周期 peakCorrectChars 同款峰值口径（见 ADR-351），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入峰值，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加（见 ADR-253），0.0 不影响最大值；复用 Phase 103
                    # 已收集的各粒度 key_stroke_counts 列表，不新增收集；
                    # 峰值恒 ≥ 平均击键总数、恒 ≤ 周期击键总数之和（见 ADR-355）。
                    "peakKeyStrokeCount": self._max_key_stroke_count(
                        monthly_key_stroke_counts.get(key, [])
                    ),
                    # Phase 105-part1：逐周期总击键总数（次）——周期内各场
                    # keyStrokeCount 原值之和，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # keyStrokes（各场 keyStroke 速率原值的和，int，见 ADR-283）——
                    # keyStrokes 是周期击键速率总量，totalKeyStrokeCount 是各场击键总数的
                    # 总量；与逐周期 correctChars 同款总量口径（见 ADR-257），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入总量，与总量 chars 的守卫相同——
                    # 总量亦用 _safe_int 累加（见 ADR-253）；复用 Phase 103
                    # 已收集的各粒度 key_stroke_counts 列表，不新增收集；
                    # 总量恒 = 平均击键总数 × 场次（取整 1 位小数后至多差 0.05 × 场次，见 ADR-357）、恒 ≥ 峰值击键总数。
                    "totalKeyStrokeCount": self._total_key_stroke_count(
                        monthly_key_stroke_counts.get(key, [])
                    ),
                    # Phase 127-part1：逐周期平均最慢字耗时（秒）——周期内各场
                    # slowestCharTime 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgSlowestCharTime 是各场最慢字耗时的
                    # 典型水平；与逐周期 avgTime 同款均值口径（见 ADR-341），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0 计入均值，与平均耗时同款守卫，见 ADR-341；
                    # 均值 × 场次恒等于单场最慢字耗时之和（取整 1 位小数后至多差 0.05 × 场次，见 ADR-401）。
                    "avgSlowestCharTime": self._mean_slowest_char_time(
                        monthly_slowest_char_times.get(key, [])
                    ),
                    # Phase 132-part1：逐周期平均最长连错（字）——周期内各场
                    # longestWrongStreak 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgLongestWrongStreak 是各场最长连错的
                    # 典型水平；与逐周期 avgCorrectChars 同款均值口径（见 ADR-257），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均正确字数同款守卫，见 ADR-257；
                    # 均值 × 场次恒等于单场最长连错之和（取整 1 位小数后至多差 0.05 × 场次，见 ADR-411）。
                    "avgLongestWrongStreak": self._mean_longest_wrong_streak(
                        monthly_longest_wrong_streaks.get(key, [])
                    ),
                    # Phase 131-part1：逐周期平均最长连对（字）——周期内各场
                    # longestCorrectStreak 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，avgLongestCorrectStreak 是各场最长连对的
                    # 典型水平；与逐周期 avgCorrectChars 同款均值口径（见 ADR-257），仅字段不同；
                    # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均正确字数同款守卫，见 ADR-257；
                    # 均值 × 场次恒等于单场最长连对之和（取整 1 位小数后至多差 0.05 × 场次，见 ADR-409）。
                    "avgLongestCorrectStreak": self._mean_longest_correct_streak(
                        monthly_longest_correct_streaks.get(key, [])
                    ),
                    # Phase 133-part1：逐周期峰值最长连对（字）——周期内各场
                    # longestCorrectStreak 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期
                    # 总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
                    # timeSeconds 是周期耗时总量，peakLongestCorrectStreak 是各场最长连对的
                    # 最高水平；与逐周期 peakCorrectChars 同款峰值口径（见 ADR-351），仅字段不同；复用 Phase 131
                    # 已收集的各粒度 longest_correct_streaks 列表，不新增收集（单场最长连对 =
                    # r.get("longestCorrectStreak")，缺失 / 非法 / 负值由 _safe_int
                    # 钳制为 0，不影响最大值，与平均正确字数同款守卫，见 ADR-257；旧记录无此键亦归一为 0，不影响最大值，见 ADR-413）；
                    # 峰值恒 ≥ 同周期平均最长连对、恒 ≤ 单场最长连对之和（见 ADR-413）。
                    "peakLongestCorrectStreak": self._max_longest_correct_streak(
                        monthly_longest_correct_streaks.get(key, [])
                    ),
                    # Phase 76-part1：逐周期平均码长（键/字）——周期内各场
                    # codeLength 原值的均值，取整 2 位小数；无有效码长的周期
                    # 为 0.0，不由字数或总击键数反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和）——击键数计按键
                    # 总数，码长是每字的平均击键数；与逐周期 avgAccuracy
                    # 同款均值口径（见 ADR-289），仅字段与取整位数不同。
                    "avgCodeLength": self._mean_code_length(
                        monthly_code_lengths.get(key, [])
                    ),
                    # Phase 77-part1：逐周期平均打词率（%）——周期内各场
                    # wordTypingRate 原值的均值，取整 1 位小数；无有效打词率的周期
                    # 为 0.0，不由字数、总击键数或平均码长反推，不是逐周期平均码长
                    # avgCodeLength（周期内各场 codeLength 原值的均值）——码长是每字
                    # 的平均击键数，打词率是词组字符占总已输入字符的比率；与逐周期
                    # avgAccuracy 同款均值口径（见 ADR-289），仅字段不同。
                    "avgWordTypingRate": self._mean_word_typing_rate(
                        monthly_word_typing_rates.get(key, [])
                    ),
                    # Phase 78-part1：逐周期峰值码长（键/字）——周期内各场
                    # peakCodeLength 原值的最小值，取整 2 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均码长反推，不是逐周期平均码长
                    # avgCodeLength（周期内各场 codeLength 原值的均值）——平均码长是
                    # 各场整场码长的典型水平，峰值码长是周期内单场最佳码长（码长越低
                    # 越好，见 typing_events PeaksUpdated）；与逐周期 peakSpeed
                    # 同款峰值口径（见 ADR-275），仅聚合方向不同（速度取最大、
                    # 码长取最小）。
                    "peakCodeLength": self._min_peak_code_length(
                        monthly_peak_code_lengths.get(key, [])
                    ),
                    # Phase 79-part1：逐周期平均峰值码长（键/字）——周期内各场
                    # peakCodeLength 原值的均值，取整 2 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均码长反推，不是逐周期峰值码长
                    # peakCodeLength（周期内各场 peakCodeLength 原值的最小值）——峰值码长是
                    # 周期内单场最佳码长，平均峰值码长是各场峰值的典型水平（码长越低
                    # 越好，见 typing_events PeaksUpdated）；与逐周期 avgPeakSpeed
                    # 同款均值口径（见 ADR-285），仅字段不同。
                    "avgPeakCodeLength": self._mean_peak_code_length(
                        monthly_peak_code_lengths.get(key, [])
                    ),
                    # Phase 80-part1：逐周期峰值击键（键/秒）——周期内各场
                    # peakKeyStroke 原值的最大值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均速度反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和，int）——总击键数计各场
                    # 击键速率原值之和，峰值击键是周期内单场峰值击键速率的最大值；
                    # 也不是逐周期峰值速度 peakSpeed（各场 peakSpeed 原值的最大值）
                    # ——峰值速度是单场内峰值速度（字/分），峰值击键是单场内峰值
                    # 击键速率（键/秒）；与逐周期 peakSpeed 同款峰值口径（见
                    # ADR-275），仅字段不同。
                    "peakKeyStroke": self._max_peak_key_stroke(
                        monthly_peak_key_strokes.get(key, [])
                    ),
                    # Phase 81-part1：逐周期平均峰值击键（键/秒）——周期内各场
                    # peakKeyStroke 原值的均值，取整 1 位小数；无有效峰值的周期
                    # 为 0.0，不由字数、总击键数或平均速度反推，不是逐周期峰值击键
                    # peakKeyStroke（周期内各场 peakKeyStroke 原值的最大值）——峰值击键是
                    # 周期内单场峰值击键速率的最大值，平均峰值击键是各场峰值的典型水平；
                    # 也不是逐周期总击键数 keyStrokes（各场 keyStroke 原值的和，int）——
                    # 总击键数计各场击键速率原值之和，平均峰值击键是各场峰值击键速率的均值；
                    # 与逐周期 avgPeakSpeed 同款均值口径（见 ADR-285），仅字段不同；
                    # 复用 Phase 80 已收集的各粒度 peak_key_strokes 列表，不新增遍历。
                    "avgPeakKeyStroke": self._mean_peak_key_stroke(
                        monthly_peak_key_strokes.get(key, [])
                    ),
                    # Phase 82-part1：逐周期平均击键（键/秒）——周期内各场
                    # keyStroke 原值的均值，取整 1 位小数；无有效击键速率的周期
                    # 为 0.0，不由字数、总击键数或平均速度反推，不是逐周期总击键数
                    # keyStrokes（各场 keyStroke 原值的和，int）——总击键数计各场
                    # 击键速率原值之和，平均击键是各场击键速率的均值；也不是逐周期
                    # 峰值击键 peakKeyStroke（各场 peakKeyStroke 原值的最大值）——
                    # 峰值击键是单场内峰值击键速率的最大值，平均击键是各场整场击键速率
                    # 的典型水平；与逐周期 speed 同款均值口径（见 ADR-259），仅字段不同。
                    "avgKeyStroke": self._mean_key_stroke(
                        monthly_key_stroke_rates.get(key, [])
                    ),
                    # Phase 84-part1：逐周期平均有效速度（字/分）——周期内各场
                    # 有效速度派生值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总耗时或平均速度反推，不是逐周期速度
                    # speed（周期内各场 speed 原值的均值）——速度是整场速度的
                    # 典型水平，有效速度是扣错后的有效速度；也不是逐周期平均
                    # 正确率 avgAccuracy（周期内各场正确率原值的均值）——正确率
                    # 是字符正确字数占比，有效速度是速度与正确率的乘积；与逐周期
                    # speed 同款均值口径（见 ADR-259），仅字段不同。
                    "avgEffectiveSpeed": self._mean_effective_speed(
                        monthly_effective_speeds.get(key, [])
                    ),
                    # Phase 85-part1：逐周期峰值有效速度（字/分）——周期内各场
                    # 有效速度派生值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总耗时或平均速度反推，不是逐周期平均
                    # 有效速度 avgEffectiveSpeed（周期内各场有效速度派生值的
                    # 均值）——平均有效速度是各场有效速度的典型水平，峰值有效
                    # 速度是周期内单场最佳有效速度；也不是逐周期最高速度
                    # maxSpeed（各场 speed 原值的最大值）——最高速度是整场速度
                    # 的最大值，峰值有效速度是扣错后有效速度的最大值；与逐周期
                    # peakSpeed 同款峰值口径（见 ADR-275），仅字段不同；复用
                    # Phase 84 已收集的各粒度 effective_speeds 列表，不新增遍历。
                    "peakEffectiveSpeed": self._max_effective_speed(
                        monthly_effective_speeds.get(key, [])
                    ),
                    # Phase 86-part1：逐周期峰值正确率（%）——周期内各场
                    # 正确率原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数或总耗时反推，不是逐周期正确率
                    # accuracy（周期内正确字数 / 字数）——accuracy 是周期
                    # 汇总比值，峰值正确率是各场正确率的最大值；也不是逐周期
                    # 平均正确率 avgAccuracy（周期内各场正确率原值的均值）——
                    # 平均正确率是各场正确率的典型水平，峰值正确率是周期内单场
                    # 最佳正确率；与逐周期 peakSpeed 同款峰值口径（见 ADR-275），
                    # 仅字段不同；复用 Phase 71 已收集的各粒度 accuracies 列表，
                    # 不新增遍历。
                    "peakAccuracy": self._max_accuracy(monthly_accuracies.get(key, [])),
                    # Phase 87-part1：逐周期峰值打词率（%）——周期内各场
                    # wordTypingRate 原值的最大值，取整 1 位小数；无有效打词率的周期
                    # 为 0.0，不由字数或总击键数反推，不是逐周期平均打词率
                    # avgWordTypingRate（周期内各场 wordTypingRate 原值的均值）——
                    # 平均打词率是各场打词率的典型水平，峰值打词率是周期内单场
                    # 最佳打词率；与逐周期 peakSpeed 同款峰值口径（见 ADR-275），
                    # 仅字段不同；复用 Phase 77 已收集的各粒度 word_typing_rates 列表，
                    # 不新增遍历。
                    "peakWordTypingRate": self._max_word_typing_rate(
                        monthly_word_typing_rates.get(key, [])
                    ),
                    # Phase 88-part1：逐周期峰值键准（%）——周期内各场
                    # keyAccuracy 原值的最大值，取整 1 位小数；无有效键准的周期
                    # 为 0.0，不由字数或正确率反推，不是逐周期平均键准
                    # keyAccuracy（周期内各场 keyAccuracy 原值的均值）——
                    # 平均键准是各场键准的典型水平，峰值键准是周期内单场
                    # 最佳键准；与逐周期 peakSpeed 同款峰值口径（见 ADR-275），
                    # 仅字段不同；复用 Phase 63 已收集的各粒度 key_accuracies 列表，
                    # 不新增遍历。
                    "peakKeyAccuracy": self._max_key_accuracy(
                        monthly_key_accuracies.get(key, [])
                    ),
                    # Phase 89-part1：逐周期平均错误字数（次）——周期内各场
                    # wrongNum 原值的均值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数或总错误字数反推，不是逐周期错误字
                    # errorChars（周期内各场 wrongNum 原值的和，int，见 ADR-253）——
                    # errorChars 是周期错误总量，avgErrorChars 是各场错误字数的
                    # 典型水平；与逐周期 avgKeyStroke 同款均值口径（见 ADR-311），仅字段不同。
                    "avgErrorChars": self._mean_error_chars(
                        monthly_error_counts.get(key, [])
                    ),
                    # Phase 90-part1：逐周期峰值错误字数（次）——周期内各场
                    # wrongNum 原值的最大值，取整 1 位小数；无有效场的周期
                    # 为 0.0，不由字数、总错误字数或平均错误字数反推，不是逐周期错误字
                    # errorChars（周期内各场 wrongNum 原值的和，int，见 ADR-253）——
                    # errorChars 是周期错误总量，avgErrorChars 是各场错误字数的
                    # 典型水平，peakErrorChars 是周期内单场错误字数的最坏水平；与逐周期
                    # peakKeyStroke 同款峰值口径（见 ADR-307），仅字段不同；复用 Phase 89
                    # 已收集的各粒度 error_counts 列表，不新增收集。
                    "peakErrorChars": self._max_error_chars(
                        monthly_error_counts.get(key, [])
                    ),
                    "sessions": monthly_sessions.get(key, 0),
                }
            )
        return result

    def _load_normalized(self) -> dict[str, Any]:
        # ADR-681：读回与写入同路净化。此前名为归一化却原样透传，
        # 元素级毒化（非 dict 记录、10**400 计数、inf 速度、类型
        # 毒化字符串）让 summary/trend 每次访问都崩，append 正常
        # 记录也修不好（毒记录原样保留落盘）。净化后下一次 append
        # 经三方合并把净化结果落盘，文件自愈。读回即裁到上限，
        # 不等 append 才裁（10 万条毒文件曾让 9 个 summary 属性
        # 各重读解析一遍、共耗 9 秒）。
        data = self._store.load()
        if not isinstance(data, dict):
            data = {}
        records = data.get("records")
        if not isinstance(records, list):
            records = []
        cleaned = [
            self._sanitize_loaded_record(record)
            for record in records[: self._max_records]
            if isinstance(record, dict)
        ]
        # ADR-682：待落盘记录排在磁盘记录之前（更新），合并后裁上限；
        # 落盘成功即清空暂存，不会与磁盘副本重复计数。
        merged = [*self._pending_records, *cleaned][: self._max_records]
        return {
            "version": clamp_integral(data.get("version", 1), 1, 1_000_000, 1),
            "records": merged,
        }

    @classmethod
    def _sanitize_loaded_record(cls, record: dict[str, Any]) -> dict[str, Any]:
        """读回记录净化（ADR-681）：值域/类型收口，保留缺失语义。

        缺失/非法/非有限的指标键保持缺失——聚合口径是「只收有效
        值」，填 0 会把缺失场次算进均值分母（全量测试实证 13 处
        均值口径被改）。计数键在场才钳制（缺失聚合按 0，与旧
        口径一致）；文本/slowChars 在场才净化。
        """
        result: dict[str, Any] = {}
        for key, value in record.items():
            if key in _FLOAT_RECORD_KEYS:
                if isinstance(value, float) and not math.isfinite(value):
                    continue
                if isinstance(value, (int, float)):
                    result[key] = clamp_metric(value)
            elif key in _INT_RECORD_KEYS:
                result[key] = clamp_count(value)
            elif key in _TEXT_RECORD_LIMITS:
                result[key] = cls._safe_text(value, _TEXT_RECORD_LIMITS[key])
            elif key == "slowChars":
                result[key] = cls._safe_slow_chars(value)
            elif isinstance(key, str):
                result.update(cls._safe_unknown_fields({key: value}))
        return result

    def _normalize_record(
        self, record: dict[str, Any], *, fill_date: bool = True
    ) -> dict[str, Any]:
        """清理并补全记录字段（ADR-681 值域/类型/长度单点）。

        fill_date 只用于新记录：读回旧记录缺失/非法 date 保留空串，
        不伪造到今天污染趋势。未知键只保留标量（前向兼容），嵌套
        结构丢弃，防毒化大对象经 get_records 直达 QML。
        """
        return {
            "speed": self._safe_float(record.get("speed")),
            "keyStroke": self._safe_float(record.get("keyStroke")),
            "codeLength": self._safe_float(record.get("codeLength")),
            "accuracy": self._safe_float(record.get("accuracy")),
            "wrongNum": self._safe_int(record.get("wrongNum")),
            "correctionCount": self._safe_int(record.get("correctionCount")),
            "correctionRate": self._safe_float(record.get("correctionRate")),
            "backspaceCount": self._safe_int(record.get("backspaceCount")),
            "backspaceRate": self._safe_float(record.get("backspaceRate")),
            "keyAccuracy": self._safe_float(record.get("keyAccuracy")),
            "effectiveSpeed": self._safe_float(record.get("effectiveSpeed")),
            "wordTypingRate": self._safe_float(record.get("wordTypingRate")),
            "biaoDingCount": self._safe_int(record.get("biaoDingCount")),
            "biaoDingRate": self._safe_float(record.get("biaoDingRate")),
            "slowestCharTime": self._safe_float(record.get("slowestCharTime")),
            "slowCharCount": self._safe_int(record.get("slowCharCount")),
            "slowCharTotalTime": self._safe_float(record.get("slowCharTotalTime")),
            "firstCharTime": self._safe_float(record.get("firstCharTime")),
            "fastestCharTime": self._safe_float(record.get("fastestCharTime")),
            "longestCorrectStreak": self._safe_int(record.get("longestCorrectStreak")),
            "longestWrongStreak": self._safe_int(record.get("longestWrongStreak")),
            "avgCorrectStreak": self._safe_float(record.get("avgCorrectStreak")),
            "avgWrongStreak": self._safe_float(record.get("avgWrongStreak")),
            "penalizedCharCount": self._safe_int(record.get("penalizedCharCount")),
            "charNum": self._safe_int(record.get("charNum")),
            "keyStrokeCount": self._safe_int(record.get("keyStrokeCount")),
            "time": self._safe_float(record.get("time")),
            "date": self._safe_text(record.get("date"), 64)
            or (datetime.now().strftime("%Y-%m-%d %H:%M:%S") if fill_date else ""),
            "segmentNo": self._safe_text(record.get("segmentNo"), 64),
            "scoreText": self._safe_text(record.get("scoreText"), 4096),
            "sourceKey": self._safe_text(record.get("sourceKey"), 512),
            "peakSpeed": self._safe_float(record.get("peakSpeed")),
            "peakKeyStroke": self._safe_float(record.get("peakKeyStroke")),
            "peakCodeLength": self._safe_float(record.get("peakCodeLength")),
            "slowChars": self._safe_slow_chars(record.get("slowChars")),
            **self._safe_unknown_fields(record),
        }

    @staticmethod
    def _safe_text(value: Any, limit: int) -> str:
        """字符串字段：非 str 回空串，截断并剔除孤立代理。

        孤立代理经 json.dumps(ensure_ascii=False) 写盘时 UTF-8
        编码抛 UnicodeEncodeError，会让 append 整体失败。
        """
        if not isinstance(value, str):
            return ""
        cleaned = "".join(
            "\ufffd" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in value[:limit]
        )
        return cleaned

    @classmethod
    def _safe_slow_chars(cls, value: Any) -> list[Any]:
        """slowChars 明细：[字, 秒] 列表，上限 100 条（正常最慢 10 字）。"""
        if not isinstance(value, (list, tuple)):
            return []
        result: list[Any] = []
        # 扫描上限防毒化超长列表逐条过滤的成本，结果上限 100 条。
        for entry in value[:1000]:
            if len(result) >= 100:
                break
            if not isinstance(entry, (list, tuple)) or len(entry) < 2:
                continue
            text = cls._safe_text(entry[0], 64)
            if not text:
                continue
            seconds = cls._safe_float(entry[1])
            result.append(
                (text, seconds) if isinstance(entry, tuple) else [text, seconds]
            )
        return result

    @classmethod
    def _safe_unknown_fields(cls, record: dict[str, Any]) -> dict[str, Any]:
        """未知键前向兼容：只保留有界标量，嵌套结构丢弃。"""
        result: dict[str, Any] = {}
        for key, value in record.items():
            if key in _KNOWN_RECORD_KEYS or not isinstance(key, str):
                continue
            if isinstance(value, bool) or value is None:
                result[key] = value
            elif isinstance(value, int):
                result[key] = clamp_count(value) if value >= 0 else -clamp_count(-value)
            elif isinstance(value, float):
                result[key] = clamp_metric(value)
            elif isinstance(value, str):
                result[key] = cls._safe_text(value, 4096)
        return result

    @staticmethod
    def _safe_int(value: Any) -> int:
        return clamp_count(value)

    @staticmethod
    def _safe_float(value: Any) -> float:
        return clamp_metric(value)

    @staticmethod
    def _safe_time_seconds(value: Any) -> float:
        """单场耗时 time（秒）取有效非负值，否则 0.0。

        与 get_summary() 的总耗时累加守卫同口径
        （Phase 50-part1）：缺失 / 非法 / 负值不计入；趋势四粒度
        共用，逐周期原值加总、取整 1 位小数（Phase 52-part1）。
        """
        if isinstance(value, (int, float)) and value >= 0:
            # ADR-660：inf >= 0 为真会毒化总耗时，超大 int 转 float 溢出。
            return finite_float(value, 0.0)
        return 0.0

    @staticmethod
    def _accuracy(chars: int, errors: int) -> float:
        """逐周期正确率（%）：已归一的正确字数 / 字数，取整 1 位小数。

        正确字数即 chars − errors（下限钳制为 0，与 correctChars
        同款派生口径，Phase 54-part1）；无字周期为 0.0，不出负数、
        不超 100.0；不由字数或平均速度反推（Phase 55-part1）。
        """
        if chars <= 0:
            return 0.0
        return round(100.0 * max(0, chars - errors) / chars, 1)

    @staticmethod
    def _mean_speed(speeds: list[float]) -> float:
        """逐周期平均速度（字/分）：周期内各场 speed 原值的均值，取整 1 位小数。

        与 get_summary() 的 average_speed 同口径（各场 speed 原值均值，
        仅取整位数不同：摘要 2 位、趋势 1 位）；无有效速度的周期为 0.0，
        不由字数或总耗时反推（Phase 56-part1）。
        """
        if not speeds:
            return 0.0
        return round(sum(speeds) / len(speeds), 1)

    @staticmethod
    def _mean_key_accuracy(key_accuracies: list[float]) -> float:
        """逐周期平均键准（%）：周期内各场 keyAccuracy 原值的均值，取整 1 位小数。

        与 get_summary() 的 average_key_accuracy 同口径（各场 keyAccuracy
        原值均值，仅取整位数不同：摘要 2 位、趋势 1 位）；无有效键准的周期
        为 0.0，不由字数或正确率反推；不是字符正确率 accuracy（Phase 63-part1）。
        """
        if not key_accuracies:
            return 0.0
        return round(sum(key_accuracies) / len(key_accuracies), 1)

    @staticmethod
    def _max_key_accuracy(key_accuracies: list[float]) -> float:
        """逐周期峰值键准（%）：周期内各场 keyAccuracy 原值的最大值，取整 1 位小数。

        与 _max_accuracy 同口径（各场原值取最大，仅字段不同）；无有效
        键准的周期为 0.0，不由字数或正确率反推；不是逐周期平均键准
        keyAccuracy（周期内各场 keyAccuracy 原值的均值，见 ADR-273）——
        平均键准是各场键准的典型水平，峰值键准是周期内单场最佳键准；
        复用 Phase 63 已收集的 key_accuracies 列表，不新增收集字典
        （与 _mean_peak_speed 复用 Phase 66 列表同款，见 ADR-285）
        （Phase 88-part1）。
        """
        if not key_accuracies:
            return 0.0
        return round(max(key_accuracies), 1)

    @staticmethod
    def _max_speed(speeds: list[float]) -> float:
        """逐周期最高速度（字/分）：周期内各场 speed 原值的最大值，取整 1 位小数。

        与 get_summary() 的 max_speed 同口径（各场 speed 原值取最大，
        仅取整位数不同：摘要 2 位、趋势 1 位）；无有效速度的周期为 0.0，
        不由字数或总耗时反推；不是记录 peakSpeed（场内峰值）的最大值
        （Phase 62-part1）。
        """
        if not speeds:
            return 0.0
        return round(max(speeds), 1)

    @staticmethod
    def _max_peak_speed(peak_speeds: list[float]) -> float:
        """逐周期场内峰值速度（字/分）：周期内各场 peakSpeed 原值的最大值，取整 1 位小数。

        无有效峰值的周期为 0.0，不由字数或总耗时反推；不是最高速度
        maxSpeed（各场 speed 原值的最大值，见 ADR-271）——peakSpeed
        是单场内的峰值速度（ctx.peaks.speed），见 ADR-275。
        """
        if not peak_speeds:
            return 0.0
        return round(max(peak_speeds), 1)

    @staticmethod
    def _mean_peak_speed(peak_speeds: list[float]) -> float:
        """逐周期平均峰值速度（字/分）：周期内各场 peakSpeed 原值的均值，取整 1 位小数。

        与 _mean_speed 同口径（各场原值均值，仅字段不同）；无有效峰值的
        周期为 0.0，不由字数或总耗时反推；不是场内峰值速度 peakSpeed
        （周期内各场 peakSpeed 原值的最大值，见 ADR-275）——peakSpeed
        是单场内的峰值速度（ctx.peaks.speed），平均峰值速度是各场峰值
        的典型爆发水平（Phase 69-part1）。
        """
        if not peak_speeds:
            return 0.0
        return round(sum(peak_speeds) / len(peak_speeds), 1)

    @staticmethod
    def _mean_accuracy(accuracies: list[float]) -> float:
        """逐周期平均正确率（%）：周期内各场正确率原值的均值，取整 1 位小数。

        与 _mean_key_accuracy 同口径（各场原值均值，仅字段不同）；无有效
        正确率的周期为 0.0，不由字数或总耗时反推；不是逐周期正确率
        accuracy（周期内正确字数 / 字数，见 ADR-257）——accuracy 是周期
        汇总比值，avgAccuracy 是各场正确率取均值（Phase 71-part1）。
        """
        if not accuracies:
            return 0.0
        return round(sum(accuracies) / len(accuracies), 1)

    @staticmethod
    def _max_accuracy(accuracies: list[float]) -> float:
        """逐周期峰值正确率（%）：周期内各场正确率原值的最大值，取整 1 位小数。

        与 _max_peak_speed 同口径（各场峰值原值取最大，仅字段不同）；无有效
        场的周期为 0.0，不由字数或总耗时反推；不是逐周期正确率 accuracy
        （周期内正确字数 / 字数，见 ADR-257）——accuracy 是周期汇总比值，
        峰值正确率是各场正确率的最大值；不是逐周期平均正确率 avgAccuracy
        （周期内各场正确率原值的均值，见 ADR-289）——平均正确率是各场正确率
        的典型水平，峰值正确率是周期内单场最佳正确率；复用 Phase 71 已收集
        的 accuracies 列表，不新增收集字典（与 _mean_peak_speed 复用 Phase 66
        列表同款，见 ADR-285）（Phase 86-part1）。
        """
        if not accuracies:
            return 0.0
        return round(max(accuracies), 1)

    @staticmethod
    def _mean_code_length(code_lengths: list[float]) -> float:
        """逐周期平均码长（键/字）：周期内各场 codeLength 原值的均值，取整 2 位小数。

        与 _mean_accuracy 同口径（各场原值均值，仅字段不同）；无有效
        码长的周期为 0.0，不由字数或总击键数反推；取整 2 位小数——码长
        量级为个位数且落库精度为 2 位小数（见 metrics.py history_precision），
        1 位小数会抹掉真实改进（Phase 76-part1）。
        """
        if not code_lengths:
            return 0.0
        return round(sum(code_lengths) / len(code_lengths), 2)

    @staticmethod
    def _mean_word_typing_rate(word_typing_rates: list[float]) -> float:
        """逐周期平均打词率（%）：周期内各场 wordTypingRate 原值的均值，取整 1 位小数。

        与 _mean_accuracy 同口径（各场原值均值，仅字段不同）；无有效
        打词率的周期为 0.0，不由字数或总击键数反推；取整 1 位小数——打词率
        是百分比量纲，与平均正确率、键准同款 1 位小数（Phase 77-part1）。
        """
        if not word_typing_rates:
            return 0.0
        return round(sum(word_typing_rates) / len(word_typing_rates), 1)

    @staticmethod
    def _max_word_typing_rate(word_typing_rates: list[float]) -> float:
        """逐周期峰值打词率（%）：周期内各场 wordTypingRate 原值的最大值，取整 1 位小数。

        与 _max_peak_speed 同口径（各场峰值原值取最大，仅字段不同）；无有效
        打词率的周期为 0.0，不由字数或总击键数反推；不是逐周期平均打词率
        avgWordTypingRate（周期内各场 wordTypingRate 原值的均值，见 ADR-301）——
        平均打词率是各场打词率的典型水平，峰值打词率是周期内单场最佳打词率；
        复用 Phase 77 已收集的 word_typing_rates 列表，不新增收集字典
        （与 _mean_peak_speed 复用 Phase 66 列表同款，见 ADR-285）
        （Phase 87-part1）。
        """
        if not word_typing_rates:
            return 0.0
        return round(max(word_typing_rates), 1)

    @staticmethod
    def _min_peak_code_length(peak_code_lengths: list[float]) -> float:
        """逐周期峰值码长（键/字）：周期内各场 peakCodeLength 原值的最小值，取整 2 位小数。

        与 _max_peak_speed 同口径（各场峰值原值取最优，仅聚合方向不同：速度取
        最大、码长取最小——码长越低越好）；无有效峰值的周期为 0.0，不由字数或
        总击键数反推；取整 2 位小数——码长量级为个位数且落库精度为 2 位小数
        （见 metrics.py history_precision），1 位小数会抹掉真实改进
        （Phase 78-part1）。
        """
        if not peak_code_lengths:
            return 0.0
        return round(min(peak_code_lengths), 2)

    @staticmethod
    def _mean_peak_code_length(peak_code_lengths: list[float]) -> float:
        """逐周期平均峰值码长（键/字）：周期内各场 peakCodeLength 原值的均值，取整 2 位小数。

        与 _mean_code_length 同口径（各场原值均值，仅字段不同）；无有效
        峰值的周期为 0.0，不由字数或总击键数反推；不是逐周期峰值码长
        peakCodeLength（周期内各场 peakCodeLength 原值的最小值，见 ADR-303）——
        peakCodeLength 是周期内单场最佳码长，avgPeakCodeLength 是各场峰值
        的典型水平；取整 2 位小数——码长量级为个位数且落库精度为 2 位小数
        （见 metrics.py history_precision），1 位小数会抹掉真实改进
        （Phase 79-part1）。
        """
        if not peak_code_lengths:
            return 0.0
        return round(sum(peak_code_lengths) / len(peak_code_lengths), 2)

    @staticmethod
    def _mean_peak_key_stroke(peak_key_strokes: list[float]) -> float:
        """逐周期平均峰值击键（键/秒）：周期内各场 peakKeyStroke 原值的均值，取整 1 位小数。

        与 _mean_peak_speed 同口径（各场峰值原值均值，仅字段不同）；无有效
        峰值的周期为 0.0，不由字数、总击键数或平均速度反推；不是逐周期峰值击键
        peakKeyStroke（周期内各场 peakKeyStroke 原值的最大值，见 ADR-307）——
        peakKeyStroke 是周期内单场峰值击键速率的最大值，avgPeakKeyStroke
        是各场峰值的典型水平；复用 Phase 80 已收集的峰值列表，不新增收集字典
        （与 _mean_peak_speed 复用 Phase 66 列表同款，见 ADR-285）；0.0
        计入均值——峰值未出现时单场峰值记 0.0 是落库值本身（见 metrics.py
        注册表），不是 avgPeakCodeLength 那种 inf 转 0.0 的“无峰值”哨兵
        （见 ADR-305），与 avgPeakSpeed 同款（含 0.0 的场取均值）
        （Phase 81-part1）。
        """
        if not peak_key_strokes:
            return 0.0
        return round(sum(peak_key_strokes) / len(peak_key_strokes), 1)

    @staticmethod
    def _mean_key_stroke(key_strokes: list[float]) -> float:
        """逐周期平均击键（键/秒）：周期内各场 keyStroke 原值的均值，取整 1 位小数。

        与 _mean_speed 同口径（各场原值均值，仅字段不同）；无有效击键速率的
        周期为 0.0，不由字数、总击键数或平均速度反推；不是逐周期总击键数
        keyStrokes（各场 keyStroke 原值的和，int，见 ADR-291）——总击键数计各场
        击键速率原值之和，平均击键是各场击键速率的均值；不是逐周期峰值击键
        peakKeyStroke（周期内各场 peakKeyStroke 原值的最大值，见 ADR-307）——
        峰值击键是单场内峰值击键速率的最大值，平均击键是各场整场击键速率的
        典型水平；0.0 计入均值——time 为 0 的场 keyStroke 记 0.0 是落库值本身
        （见 SessionStat.keyStroke），与 _mean_speed 同款（含 0.0 的场取均值，
        见 ADR-259）（Phase 82-part1）。
        """
        if not key_strokes:
            return 0.0
        return round(sum(key_strokes) / len(key_strokes), 1)

    @staticmethod
    def _mean_effective_speed(effective_speeds: list[float]) -> float:
        """逐周期平均有效速度（字/分）：周期内各场有效速度派生值的均值，取整 1 位小数。

        与 _mean_speed 同口径（各场原值均值，仅字段不同）；无有效场的
        周期为 0.0，不由字数、总耗时或平均速度反推；不是逐周期速度
        speed（周期内各场 speed 原值的均值，见 ADR-259）——速度是整场
        速度的典型水平，有效速度是扣错后的有效速度；不是逐周期平均
        正确率 avgAccuracy（周期内各场正确率原值的均值，见 ADR-289）——
        正确率是字符正确字数占比，有效速度是速度与正确率的乘积；0.0
        计入均值——speed 为 0 的场有效速度记 0.0 是派生值本身，与
        _mean_speed 同款（含 0.0 的场取均值，见 ADR-259）
        （Phase 84-part1）。
        """
        if not effective_speeds:
            return 0.0
        return round(sum(effective_speeds) / len(effective_speeds), 1)

    @staticmethod
    def _max_effective_speed(effective_speeds: list[float]) -> float:
        """逐周期峰值有效速度（字/分）：周期内各场有效速度派生值的最大值，取整 1 位小数。

        与 _max_peak_speed 同口径（各场峰值原值取最大，仅字段不同）；无有效
        场的周期为 0.0，不由字数、总耗时或平均速度反推；不是逐周期平均
        有效速度 avgEffectiveSpeed（周期内各场有效速度派生值的均值，见 ADR-315）——
        平均有效速度是各场有效速度的典型水平，峰值有效速度是周期内单场
        最佳有效速度；不是逐周期最高速度 maxSpeed（各场 speed 原值的最大值，
        见 ADR-271）——最高速度是整场速度的最大值，峰值有效速度是扣错后
        有效速度的最大值；复用 Phase 84 已收集的 effective_speeds 列表，
        不新增收集字典（与 _mean_peak_speed 复用 Phase 66 列表同款，见 ADR-285）
        （Phase 85-part1）。
        """
        if not effective_speeds:
            return 0.0
        return round(max(effective_speeds), 1)

    @staticmethod
    def _max_peak_key_stroke(peak_key_strokes: list[float]) -> float:
        """逐周期峰值击键（键/秒）：周期内各场 peakKeyStroke 原值的最大值，取整 1 位小数。

        与 _max_peak_speed 同口径（各场峰值原值取最大，仅字段不同）；无有效
        峰值的周期为 0.0，不由字数、总击键数或平均速度反推；不是逐周期总击键数
        keyStrokes（各场 keyStroke 原值的和，int）——总击键数计各场击键速率
        原值之和，峰值击键是周期内单场峰值击键速率的最大值；不是逐周期峰值速度
        peakSpeed（各场 peakSpeed 原值的最大值，见 ADR-275）——峰值速度是单场内
        峰值速度（字/分），峰值击键是单场内峰值击键速率（键/秒）
        （Phase 80-part1）。
        """
        if not peak_key_strokes:
            return 0.0
        return round(max(peak_key_strokes), 1)

    @staticmethod
    def _mean_error_chars(error_counts: list[float]) -> float:
        """逐周期平均错误字数（次）：周期内各场 wrongNum 原值的均值，取整 1 位小数。

        与 _mean_key_stroke 同口径（各场原值均值，仅字段不同）；无有效
        场的周期为 0.0，不由字数或总错误字数反推；不是逐周期错误字
        errorChars（各场 wrongNum 原值的和，int，见 ADR-253）——
        errorChars 是周期错误总量，avgErrorChars 是各场错误字数的
        典型水平；0.0 计入均值——wrongNum 记 0 是落库值本身
        （见 metrics.py 注册表「错字」），与 _mean_key_stroke 同款
        （含 0.0 的场取均值，见 ADR-311）（Phase 89-part1）。
        """
        if not error_counts:
            return 0.0
        return round(sum(error_counts) / len(error_counts), 1)

    @staticmethod
    def _max_error_chars(error_counts: list[float]) -> float:
        """逐周期峰值错误字数（次）：周期内各场 wrongNum 原值的最大值，取整 1 位小数。

        与 _max_peak_key_stroke 同口径（各场原值取最大，仅字段不同）；无有效
        场的周期为 0.0，不由字数、总错误字数或平均错误字数反推；不是逐周期错误字
        errorChars（各场 wrongNum 原值的和，int，见 ADR-253）——
        errorChars 是周期错误总量，avgErrorChars 是各场错误字数的
        典型水平，peakErrorChars 是周期内单场错误字数的最坏水平；
        0.0 不影响最大值——wrongNum 记 0 是落库值本身
        （见 metrics.py 注册表「错字」），与 _mean_error_chars 同款
        守卫（Phase 89 已收集的 error_counts 列表，缺失 / 非法 / 负值
        由 _safe_int 钳制为 0，见 ADR-253）（Phase 90-part1）。
        """
        if not error_counts:
            return 0.0
        return round(max(error_counts), 1)

    @staticmethod
    def _mean_corrections(correction_counts: list[float]) -> float:
        """逐周期平均修正次数（次）：周期内各场 correctionCount 原值的均值，取整 1 位小数。

        与 _mean_error_chars 同口径（各场原值均值，仅字段不同）；无有效
        场的周期为 0.0，不由字数、总击键数或总修正次数反推；不是逐周期总修正次数
        corrections（各场 correctionCount 原值的和，int，见 ADR-293）——
        corrections 是周期修正总量，avgCorrections 是各场修正次数的
        典型水平；0.0 计入均值——correctionCount 记 0 是落库值本身
        （见 metrics.py 注册表「回改」），与 _mean_error_chars 同款
        （含 0.0 的场取均值，见 ADR-325）；收集用 _safe_int 钳制
        （缺失 / 非法 / 负值记 0 计入分母），与总量 corrections 的
        isinstance ≥ 0 守卫不同——总量跳过非法场，均值计入钳制后的 0，
        两者之和一致（非法场对总量贡献 0），均值 × 场次恒等于总量
        （取整 1 位小数后至多差 0.05 × 场次，见 ADR-329）（Phase 91-part1）。
        """
        if not correction_counts:
            return 0.0
        return round(sum(correction_counts) / len(correction_counts), 1)

    @staticmethod
    def _max_corrections(correction_counts: list[float]) -> float:
        """逐周期峰值修正次数（次）：周期内各场 correctionCount 原值的最大值，取整 1 位小数。

        与 _max_error_chars 同口径（各场原值取最大，仅字段不同）；无有效
        场的周期为 0.0，不由字数、总击键数、总修正次数或平均修正次数反推；不是逐周期总修正次数
        corrections（各场 correctionCount 原值的和，int，见 ADR-293）——
        corrections 是周期修正总量，avgCorrections 是各场修正次数的
        典型水平，peakCorrections 是周期内单场修正次数的最坏水平；
        0.0 不影响最大值——correctionCount 记 0 是落库值本身
        （见 metrics.py 注册表「回改」），与 _mean_corrections 同款
        守卫（Phase 91 已收集的 correction_counts 列表，缺失 / 非法 / 负值
        由 _safe_int 钳制为 0，见 ADR-329）（Phase 92-part1）。
        """
        if not correction_counts:
            return 0.0
        return round(max(correction_counts), 1)

    @staticmethod
    def _mean_backspaces(backspace_counts: list[float]) -> float:
        """逐周期平均退格次数（次）：周期内各场 backspaceCount 原值的均值，取整 1 位小数。

        与 _mean_corrections 同口径（各场原值均值，仅字段不同）；无有效
        场的周期为 0.0，不由字数、总击键数、总修正次数或总退格次数反推；不是逐周期总退格次数
        backspaces（各场 backspaceCount 原值的和，int，见 ADR-295）——
        backspaces 是周期退格总量，avgBackspaces 是各场退格次数的
        典型水平；0.0 计入均值——backspaceCount 记 0 是落库值本身
        （见 metrics.py 注册表「退格」），与 _mean_error_chars 同款
        （含 0.0 的场取均值，见 ADR-325）；收集用 _safe_int 钳制
        （缺失 / 非法 / 负值记 0 计入分母），与总量 backspaces 的
        isinstance ≥ 0 守卫不同——总量跳过非法场，均值计入钳制后的 0，
        两者之和一致（非法场对总量贡献 0），均值 × 场次恒等于总量
        （取整 1 位小数后至多差 0.05 × 场次，见 ADR-333）（Phase 93-part1）。
        """
        if not backspace_counts:
            return 0.0
        return round(sum(backspace_counts) / len(backspace_counts), 1)

    @staticmethod
    def _max_backspaces(backspace_counts: list[float]) -> float:
        """逐周期峰值退格次数（次）：周期内各场 backspaceCount 原值的最大值，取整 1 位小数。

        与 _max_corrections 同口径（各场原值取最大，仅字段不同）；无有效
        场的周期为 0.0，不由字数、总击键数、总修正次数、总退格次数或平均退格次数反推；不是逐周期总退格次数
        backspaces（各场 backspaceCount 原值的和，int，见 ADR-295）——
        backspaces 是周期退格总量，avgBackspaces 是各场退格次数的
        典型水平，peakBackspaces 是周期内单场退格次数的最坏水平；
        0.0 不影响最大值——backspaceCount 记 0 是落库值本身
        （见 metrics.py 注册表「退格」），与 _mean_backspaces 同款
        守卫（Phase 93 已收集的 backspace_counts 列表，缺失 / 非法 / 负值
        由 _safe_int 钳制为 0，见 ADR-333）（Phase 94-part1）。
        """
        if not backspace_counts:
            return 0.0
        return round(max(backspace_counts), 1)

    @staticmethod
    def _mean_biao_dings(biao_ding_counts: list[float]) -> float:
        """逐周期平均标顶次数（次）：周期内各场 biaoDingCount 原值的均值，取整 1 位小数。

        与 _mean_backspaces 同口径（各场原值均值，仅字段不同）；无有效
        场的周期为 0.0，不由字数、总击键数、总修正次数、总退格次数或总标顶次数反推；不是逐周期总标顶次数
        biaoDings（各场 biaoDingCount 原值的和，int，见 ADR-295）——
        biaoDings 是周期标顶总量，avgBiaoDings 是各场标顶次数的
        典型水平；0.0 计入均值——biaoDingCount 记 0 是落库值本身
        （见 metrics.py 注册表「标顶」），与 _mean_error_chars 同款
        （含 0.0 的场取均值，见 ADR-325）；收集用 _safe_int 钳制
        （缺失 / 非法 / 负值记 0 计入分母），与总量 biaoDings 的
        isinstance ≥ 0 守卫不同——总量跳过非法场，均值计入钳制后的 0，
        两者之和一致（非法场对总量贡献 0），均值 × 场次恒等于总量
        （取整 1 位小数后至多差 0.05 × 场次，见 ADR-337）（Phase 95-part1）。
        """
        if not biao_ding_counts:
            return 0.0
        return round(sum(biao_ding_counts) / len(biao_ding_counts), 1)

    @staticmethod
    def _max_biao_dings(biao_ding_counts: list[float]) -> float:
        """逐周期峰值标顶次数（次）：周期内各场 biaoDingCount 原值的最大值，取整 1 位小数。

        与 _max_backspaces 同口径（各场原值取最大，仅字段不同）；无有效
        场的周期为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推；不是逐周期总标顶次数
        biaoDings（各场 biaoDingCount 原值的和，int，见 ADR-295）——
        biaoDings 是周期标顶总量，avgBiaoDings 是各场标顶次数的
        典型水平，peakBiaoDings 是周期内单场标顶次数的最坏水平；
        0.0 不影响最大值——biaoDingCount 记 0 是落库值本身
        （见 metrics.py 注册表「标顶」），与 _mean_biao_dings 同款
        守卫（Phase 95 已收集的 biao_ding_counts 列表，缺失 / 非法 / 负值
        由 _safe_int 钳制为 0，见 ADR-337）（Phase 96-part1）。
        """
        if not biao_ding_counts:
            return 0.0
        return round(max(biao_ding_counts), 1)

    @staticmethod
    def _mean_time(times: list[float]) -> float:
        """逐周期平均耗时（秒）：周期内各场 time 原值的均值，取整 1 位小数。

        与 _mean_biao_dings 同口径（各场原值均值，仅字段不同）；无有效
        场的周期为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推；不是逐周期总耗时
        timeSeconds（各场 time 原值的和，见 ADR-251）——
        timeSeconds 是周期耗时总量，avgTime 是各场耗时的
        典型水平；0.0 计入均值——time 记 0 是落库值本身
        （与总耗时同款，见 ADR-251），与 _mean_biao_dings 同款
        守卫（各粒度 times 列表，缺失 / 非法 / 负值由 _safe_time_seconds
        钳制为 0.0，见 ADR-251）；均值 × 场次恒等于总耗时
        （取整 1 位小数后至多差 0.05 × 场次，见 ADR-341）（Phase 97-part1）。
        """
        if not times:
            return 0.0
        return round(sum(times) / len(times), 1)

    @staticmethod
    def _max_time(times: list[float]) -> float:
        """逐周期峰值耗时（秒）：周期内各场 time 原值的最大值，取整 1 位小数。

        与 _max_biao_dings 同口径（各场原值取最大，仅字段不同）；无有效
        场的周期为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推；不是逐周期总耗时
        timeSeconds（各场 time 原值的和，见 ADR-251）——
        timeSeconds 是周期耗时总量，peakTime 是周期内单场耗时的
        最坏水平；0.0 不影响最大值——time 记 0 是落库值本身
        （与总耗时同款，见 ADR-251），与 _max_biao_dings 同款
        守卫（各粒度 times 列表，缺失 / 非法 / 负值由 _safe_time_seconds
        钳制为 0.0，见 ADR-251）；复用 Phase 97 已收集的各粒度
        times 列表，不新增收集（Phase 98-part1）。
        """
        if not times:
            return 0.0
        return round(max(times), 1)

    @staticmethod
    def _mean_chars(char_counts: list[float]) -> float:
        """逐周期平均字数（字）：周期内各场 charNum 原值的均值，取整 1 位小数。

        与 _mean_time 同口径（各场原值均值，仅字段不同）；无有效
        场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推；不是逐周期字数
        chars（各场 charNum 原值的和，int）——
        chars 是周期字数总量，avgChars 是各场字数的
        典型水平；0.0 计入均值——charNum 记 0 是落库值本身
        （与总量同款，见 ADR-253），与 _mean_time 同款
        守卫（各粒度 char_counts 列表，缺失 / 非法 / 负值由 _safe_int
        钳制为 0，见 ADR-253）；均值 × 场次恒等于总字数
        （取整 1 位小数后至多差 0.05 × 场次，见 ADR-345）（Phase 99-part1）。
        """
        if not char_counts:
            return 0.0
        return round(sum(char_counts) / len(char_counts), 1)

    @staticmethod
    def _max_chars(char_counts: list[float]) -> float:
        """逐周期峰值字数（字）：周期内各场 charNum 原值的最大值，取整 1 位小数。

        与 _max_time 同口径（各场原值取最大，仅字段不同）；无有效
        场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推；不是逐周期字数
        chars（各场 charNum 原值的和，int）——
        chars 是周期字数总量，peakChars 是周期内单场字数的
        最高水平；0.0 不影响最大值——charNum 记 0 是落库值本身
        （与总量同款，见 ADR-253），与 _max_time 同款
        守卫（各粒度 char_counts 列表，缺失 / 非法 / 负值由 _safe_int
        钳制为 0，见 ADR-253）；复用 Phase 99 已收集的各粒度
        char_counts 列表，不新增收集（Phase 100-part1，见 ADR-347）。
        """
        if not char_counts:
            return 0.0
        return round(max(char_counts), 1)

    @staticmethod
    def _mean_correct_chars(correct_char_counts: list[float]) -> float:
        """逐周期平均正确字数（字）：周期内各场正确字数原值的均值，取整 1 位小数。

        与 _mean_chars 同口径（各场原值均值，仅字段不同）；无有效
        场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推；不是逐周期正确字数
        correctChars（各场正确字数原值的和，int）——
        correctChars 是周期正确字数总量，avgCorrectChars 是各场正确字数的
        典型水平；0.0 计入均值——正确字数记 0 是派生值本身
        （单场全错或无字，与总量同款，见 ADR-257），与 _mean_chars 同款
        守卫（各粒度 correct_char_counts 列表，单场正确字数 =
        max(charNum - wrongNum, 0)，缺失 / 非法 / 负值由 _safe_int
        钳制为 0，见 ADR-253）；均值 × 场次恒等于总正确字数
        （取整 1 位小数后至多差 0.05 × 场次，见 ADR-349）（Phase 101-part1）。
        """
        if not correct_char_counts:
            return 0.0
        return round(sum(correct_char_counts) / len(correct_char_counts), 1)

    @staticmethod
    def _max_correct_chars(correct_char_counts: list[float]) -> float:
        """逐周期峰值正确字数（字）：周期内各场正确字数原值的最大值，取整 1 位小数。

        与 _max_chars 同口径（各场原值取最大，仅字段不同）；无有效
        场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推；不是逐周期正确字数
        correctChars（各场正确字数原值的和，int）——
        correctChars 是周期正确字数总量，peakCorrectChars 是各场正确字数的
        最高水平；0.0 不影响最大值——正确字数记 0 是派生值本身
        （单场全错或无字，与总量同款，见 ADR-257），与 _max_chars 同款
        守卫（各粒度 correct_char_counts 列表，单场正确字数 =
        max(charNum - wrongNum, 0)，缺失 / 非法 / 负值由 _safe_int
        钳制为 0，见 ADR-253）；复用 Phase 101 已收集的各粒度
        correct_char_counts 列表，不新增收集（Phase 102-part1，见 ADR-351）。
        """
        if not correct_char_counts:
            return 0.0
        return round(max(correct_char_counts), 1)

    @staticmethod
    def _mean_key_stroke_count(key_stroke_counts: list[float]) -> float:
        """逐周期平均单场击键总数（次）：周期内各场 keyStrokeCount 原值的均值，取整 1 位小数。

        与 _mean_correct_chars 同口径（各场原值均值，仅字段不同）；无有效
        场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推；不是逐周期
        keyStrokes（各场 keyStroke 速率原值的和，int）——
        keyStrokes 是周期击键速率总量，avgKeyStrokeCount 是各场击键总数的
        典型水平；0.0 计入均值——keyStrokeCount 记 0 是落库值本身
        （无击键场，与总量同款，见 ADR-253），与 _mean_corrections 同款
        守卫（各粒度 key_stroke_counts 列表，单场击键总数 =
        r.get("keyStrokeCount")，缺失 / 非法 / 负值由 _safe_int
        钳制为 0，见 ADR-329；旧记录无此键亦归一为 0 计入均值，见 ADR-353）；均值 × 场次恒等于总击键总数
        （取整 1 位小数后至多差 0.05 × 场次，见 ADR-353）（Phase 103-part1）。
        """
        if not key_stroke_counts:
            return 0.0
        return round(sum(key_stroke_counts) / len(key_stroke_counts), 1)

    @staticmethod
    def _max_key_stroke_count(key_stroke_counts: list[float]) -> float:
        """逐周期峰值单场击键总数（次）：周期内各场 keyStrokeCount 原值的最大值，取整 1 位小数。

        与 _max_correct_chars 同口径（各场原值取最大，仅字段不同）；无有效
        场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推；不是逐周期
        keyStrokes（各场 keyStroke 速率原值的和，int）——
        keyStrokes 是周期击键速率总量，peakKeyStrokeCount 是各场击键总数的
        最高水平；0.0 不影响最大值——keyStrokeCount 记 0 是落库值本身
        （无击键场，与总量同款，见 ADR-253），与 _max_correct_chars 同款
        守卫（各粒度 key_stroke_counts 列表，单场击键总数 =
        r.get("keyStrokeCount")，缺失 / 非法 / 负值由 _safe_int
        钳制为 0，见 ADR-329；旧记录无此键亦归一为 0，不影响最大值，见 ADR-355）；
        复用 Phase 103 已收集的各粒度 key_stroke_counts 列表，不新增收集
        （Phase 104-part1，见 ADR-355）。
        """
        if not key_stroke_counts:
            return 0.0
        return round(max(key_stroke_counts), 1)

    @staticmethod
    def _total_key_stroke_count(key_stroke_counts: list[float]) -> float:
        """逐周期总击键总数（次）：周期内各场 keyStrokeCount 原值之和，取整 1 位小数。

        与 _max_key_stroke_count 同款字段、不同聚合（各场原值求和，仅聚合不同）；无有效
        场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推；不是逐周期
        keyStrokes（各场 keyStroke 速率原值的和，int）——
        keyStrokes 是周期击键速率总量，totalKeyStrokeCount 是各场击键总数的
        总量；0.0 计入总量——keyStrokeCount 记 0 是落库值本身
        （无击键场，与总量同款，见 ADR-253），与 _max_key_stroke_count 同款
        守卫（各粒度 key_stroke_counts 列表，单场击键总数 =
        r.get("keyStrokeCount")，缺失 / 非法 / 负值由 _safe_int
        钳制为 0，见 ADR-329；旧记录无此键亦归一为 0，不影响总量，见 ADR-357）；
        复用 Phase 103 已收集的各粒度 key_stroke_counts 列表，不新增收集
        （Phase 105-part1，见 ADR-357）；总量恒 = 平均击键总数 × 场次
        （取整 1 位小数后至多差 0.05 × 场次）、恒 ≥ 峰值击键总数。
        """
        if not key_stroke_counts:
            return 0.0
        return round(sum(key_stroke_counts), 1)

    @staticmethod
    def _mean_slowest_char_time(slowest_char_times: list[float]) -> float:
        """逐周期平均最慢字耗时（秒）：周期内各场 slowestCharTime 原值的均值，取整 1 位小数。

        与 _mean_time 同口径（各场原值均值，仅字段不同）；无有效
        场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推；不是逐周期
        总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
        timeSeconds 是周期耗时总量，avgSlowestCharTime 是各场最慢字耗时的
        典型水平；0.0 计入均值——slowestCharTime 记 0.0 是落库值本身
        （无慢字场，与总量同款，见 ADR-253），与 _mean_time 同款
        守卫（各粒度 slowest_char_times 列表，单场最慢字耗时 =
        r.get("slowestCharTime")，缺失 / 非法 / 负值由 _safe_time_seconds
        钳制为 0.0，见 ADR-341；旧记录无此键亦归一为 0.0 计入均值，见 ADR-401）；均值 × 场次恒等于单场最慢字耗时之和
        （取整 1 位小数后至多差 0.05 × 场次，见 ADR-401）（Phase 127-part1）。
        """
        if not slowest_char_times:
            return 0.0
        return round(sum(slowest_char_times) / len(slowest_char_times), 1)

    @staticmethod
    def _mean_longest_correct_streak(longest_correct_streaks: list[float]) -> float:
        """逐周期平均最长连对（字）：周期内各场 longestCorrectStreak 原值的均值，取整 1 位小数。

        与 _mean_time 同口径（各场原值均值，仅字段不同）；无有效
        场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推；不是逐周期
        总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
        timeSeconds 是周期耗时总量，avgLongestCorrectStreak 是各场最长连对的
        典型水平；0 计入均值——longestCorrectStreak 记 0 是落库值本身
        （全错场，与总量同款，见 ADR-253），与 _mean_time 同款
        守卫（各粒度 longest_correct_streaks 列表，单场最长连对 =
        r.get("longestCorrectStreak")，缺失 / 非法 / 负值由 _safe_int
        钳制为 0，见 ADR-257；旧记录无此键亦归一为 0 计入均值，见 ADR-409）；均值 × 场次恒等于单场最长连对之和
        （取整 1 位小数后至多差 0.05 × 场次，见 ADR-409）（Phase 131-part1）。
        """
        if not longest_correct_streaks:
            return 0.0
        return round(sum(longest_correct_streaks) / len(longest_correct_streaks), 1)

    @staticmethod
    def _max_longest_correct_streak(longest_correct_streaks: list[float]) -> float:
        """逐周期峰值最长连对（字）：周期内各场 longestCorrectStreak 原值的最大值，取整 1 位小数。

        与 _max_correct_chars 同口径（各场原值取最大，仅字段不同）；无有效
        场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推；不是逐周期
        总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
        timeSeconds 是周期耗时总量，peakLongestCorrectStreak 是各场最长连对的
        最高水平；0 不影响最大值——longestCorrectStreak 记 0 是落库值本身
        （全错场，与总量同款，见 ADR-253），与 _max_correct_chars 同款
        守卫（各粒度 longest_correct_streaks 列表，单场最长连对 =
        r.get("longestCorrectStreak")，缺失 / 非法 / 负值由 _safe_int
        钳制为 0，见 ADR-257；旧记录无此键亦归一为 0，不影响最大值，见 ADR-413）；复用 Phase 131 已收集的各粒度
        longest_correct_streaks 列表，不新增收集（Phase 133-part1，见 ADR-413）；
        峰值恒 ≥ 同周期平均最长连对、恒 ≤ 单场最长连对之和。
        """
        if not longest_correct_streaks:
            return 0.0
        return round(max(longest_correct_streaks), 1)

    @staticmethod
    def _mean_longest_wrong_streak(longest_wrong_streaks: list[float]) -> float:
        """逐周期平均最长连错（字）：周期内各场 longestWrongStreak 原值的均值，取整 1 位小数。

        与 _mean_time 同口径（各场原值均值，仅字段不同）；无有效
        场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推；不是逐周期
        总耗时 timeSeconds（各场 time 原值的和，见 ADR-251）——
        timeSeconds 是周期耗时总量，avgLongestWrongStreak 是各场最长连错的
        典型水平；0 计入均值——longestWrongStreak 记 0 是落库值本身
        （全错场，与总量同款，见 ADR-253），与 _mean_time 同款
        守卫（各粒度 longest_wrong_streaks 列表，单场最长连错 =
        r.get("longestWrongStreak")，缺失 / 非法 / 负值由 _safe_int
        钳制为 0，见 ADR-257；旧记录无此键亦归一为 0 计入均值，见 ADR-411）；均值 × 场次恒等于单场最长连错之和
        （取整 1 位小数后至多差 0.05 × 场次，见 ADR-411）（Phase 132-part1）。
        """
        if not longest_wrong_streaks:
            return 0.0
        return round(sum(longest_wrong_streaks) / len(longest_wrong_streaks), 1)

    @staticmethod
    def _extract_date_key(date_str: Any) -> str | None:
        if not isinstance(date_str, str) or not date_str:
            return None
        # 支持 "2026-07-06 15:00:00"（空格）与 "2026-07-06T15:00:00"（ISO）格式
        parts = date_str.split("T")
        raw = parts[0] if parts else date_str
        # 统一截取前 10 个字符作为日期键
        if len(raw) >= 10:
            return raw[:10]
        return None

    @staticmethod
    def _parse_record_datetime(date_str: Any) -> datetime | None:
        if not isinstance(date_str, str) or not date_str:
            return None
        normalized = date_str.strip().replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(normalized)
        except ValueError:
            pass
        date_key = TypingHistoryGateway._extract_date_key(date_str)
        if date_key:
            try:
                return datetime.combine(date.fromisoformat(date_key), time.min)
            except ValueError:
                return None
        return None

    @staticmethod
    def _iso_week_key(day: date) -> str:
        iso = day.isocalendar()
        return f"{iso.year:04d}-W{iso.week:02d}"

    @staticmethod
    def _shift_month(year: int, month: int, offset: int) -> tuple[int, int]:
        total = year * 12 + (month - 1) + offset
        return total // 12, total % 12 + 1
