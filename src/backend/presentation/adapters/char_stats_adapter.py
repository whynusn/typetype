import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QThreadPool, QTimer, Signal, Slot

from ...application.exception_handler import GlobalExceptionHandler
from ...application.usecases.generate_weak_practice_usecase import (
    GenerateWeakPracticeUseCase,
)
from ...domain.services.char_daily_export_ledger import (
    DailyExportLedgerEntry,
    find_overlapping_ranges,
    ledger_entry_to_dict,
)
from ...domain.services.char_daily_report import check_day
from ...domain.services.char_stats_service import CharStatsService
from ...utils.atomic_write import atomic_write_text
from ...utils.file_read import MAX_LOCAL_JSON_BYTES, read_text_limited
from ...utils.safe_json import bounded_json_loads
from ...utils.logger import log_info
from ...utils.safe_numbers import (
    MAX_QT_INT,
    clean_bounded_text,
    clean_identity_text,
    is_finite_number,
)
from ...workers.base_worker import (
    BaseWorker,
    WorkerReleaseProxy,
    retain_worker,
)
from ...workers.weak_chars_query_worker import WeakCharsQueryWorker
from ...workers.weak_practice_worker import WeakPracticeWorker


class _CharStatsFailure(Exception):
    """Worker 内业务失败的信封：str 即发给 QML 的原样失败文案。

    BaseWorker 的 failed 通道会加 error_prefix，业务文案须原样
    到达信号，故任务内业务失败以本异常为信封经 succeeded 通道
    回传，由 _dispatch 按原样发失败信号；BaseWorker 的 failed
    只留给任务本身的意外异常（bug），前缀兜底。
    """


# ADR-717：直达面有界口径。path 是身份（≤4096 整串拒绝不截断，
# 与 ADR-712/716 同口径）；bool 只认真 bool——"false" 字符串此前
# 让增量导出推进水位、守卫导出绕重叠检查、干跑导入反向误判，
# 非 bool 一律整动作拒绝（fail-closed，不降级猜测）；整数只认
# 非 bool int 且在值域内；日期派发前按 check_day 同口径校验，
# 毒化参数不再先派发 worker 后崩、也不把十万字 repr 进失败信号。
_MAX_PATH_CHARS = 4096
_MAX_MESSAGE_CHARS = 512
_SORT_MODES = ("error_rate", "error_count", "weighted")


def _valid_path(value: object, *, allow_empty: bool = False) -> bool:
    if allow_empty and value in ("", None):
        return True
    return (
        isinstance(value, str)
        and bool(value)
        and "\x00" not in value
        and clean_identity_text(value, _MAX_PATH_CHARS) == value
    )


def _valid_bool(value: object) -> bool:
    return isinstance(value, bool)


def _valid_int(value: object, low: int, high: int) -> bool:
    return (
        isinstance(value, int) and not isinstance(value, bool) and low <= value <= high
    )


def _valid_day(value: object, *, allow_empty: bool = False) -> bool:
    if allow_empty and value in ("", None):
        return True
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        check_day(value)
    except ValueError:
        return False
    return True


def _valid_day_range(start_day: object, end_day: object) -> bool:
    return (
        _valid_day(start_day) and _valid_day(end_day) and str(start_day) <= str(end_day)
    )


def _clean_weights(value: object) -> dict | None | bool:
    """weights 清洗：None 原样；非 dict / 条目海量回 False（拒绝）。

    键只认 ≤64 字 str、值只认有限非 bool 数值，其余条目丢弃
    （与 _normalized_weights 既有丢弃口径一致）；此前 str/list
    weights 在 sorted(weights.keys()) 裸崩、十万字值直达 worker。
    """
    if value is None:
        return None
    if not isinstance(value, dict) or len(value) > 64:
        return False
    cleaned: dict[str, float] = {}
    for key, weight in value.items():
        if not isinstance(key, str) or not key or len(key) > 64:
            continue
        if isinstance(weight, bool) or not is_finite_number(weight):
            continue
        cleaned[key] = float(weight)
    return cleaned or None


class CharStatsAdapter(QObject):
    # ADR-459（I15a）：除 loadWeakChars / generateWeakPractice
    # （早已走 worker）外，本类全部同步入口自本轮起走 QThreadPool：
    # 调用在 GUI 线程只做无服务守卫与派发，服务调用 + 文件读写
    # 全在 worker 线程；成功 / 失败信号一律在主线程发出，QML
    # 侧 busy 标志由信号清（对话框取消由桥接返回 False 清）。
    # 同名方法在飞时新调用直接发失败信号，不排队（见 _dispatch）。
    weakestCharsLoaded = Signal(list)
    # ADR-629：薄弱字查询失败信号。此前 _on_weak_chars_failed 只写
    # log，QML 侧无从得知——首次加载失败与“无记录”同貌（空态），
    # 重载失败则静默保留旧列表。与 weakPracticeFailed 同款拆分。
    weakestCharsLoadFailed = Signal(str)
    weakPracticeGenerated = Signal(dict)
    weakPracticeFailed = Signal(str)
    # 字符统计快照同步 QML 入口（Phase 7-part1，见 ADR-135）：
    # 导出成功 / 导入成功（含干跑）/ 恢复预览成功 / 恢复成功。
    # 自 ADR-459（I15a）起文件读写与服务调用走 worker（GUI 线程
    # 只派发）；导入先经服务层 preview_import 干跑再真实导入，故
    # imported 信号总能带上 changed_chars（新增或字段变化的字）。
    # ADR-461：失败信号按卡拆分——导出 / 导入 / 恢复各走专用失败
    # 信号，不再共用一个 charStatsSyncFailed：三卡在飞守卫只拦同名
    # 方法，导出与导入可同时在飞，共用信号时其一失败会提前清掉另
    # 一卡的 busy 标志（另一卡仍在跑，按钮却恢复可点，见 ADR-459
    # 已知局限）。预览与真实恢复共用 restoreFailed：两步同属恢复
    # 卡同一确认流程，与按日明细导入预览 / 导入共用 failed 同款。
    charStatsSyncExported = Signal(dict)
    charStatsSyncImported = Signal(dict)
    # ADR-860：多快照批量预览/合并结果——逐份 results
    # （path/ok/报告或 error），一份坏不连累其余；整批
    # 派发失败（同名在飞/worker 意外）也走此信号带
    # error + 空 results，等待方不靠超时才推进。
    charStatsSyncBatchImported = Signal(dict)
    charStatsSyncExportFailed = Signal(str)
    charStatsSyncImportFailed = Signal(str)
    charStatsSyncRestoreFailed = Signal(str)
    # 恢复 QML 入口（Phase 7-part3，见 ADR-137）：预览成功 / 恢复成功。
    # 恢复是整表替换（备份里没有的字删除），故分两步：先预览拿删除
    # 清单，QML 确认对话框确认后才真正恢复；两步共用 failed 信号。
    charStatsSyncRestorePreviewed = Signal(dict)
    charStatsSyncRestored = Signal(dict)
    # 学习分析报告 QML 入口（Phase 8-part2，见 ADR-140）：生成成功
    # 发完整报告 dict（与 CLI report 子命令同一口径），参数非法或
    # 无服务发失败信号；只读聚合，不写盘、不改库、不改快照语义。
    charStatsReportLoaded = Signal(dict)
    charStatsReportFailed = Signal(str)
    # 学习分析报告导出 QML 入口（Phase 8-part4，见 ADR-151）：导出成功
    # 发 exported 信号（path / top_n / min_count / totals 摘要），导出
    # 失败发专用的 exportFailed 信号——不复用 reportFailed，以免导出
    # 失败清空已展示的报告（onCharStatsReportFailed 会置 reportLoaded
    # 为假）或把“导出失败”说成“生成失败”。
    charStatsReportExported = Signal(dict)
    charStatsReportExportFailed = Signal(str)
    # 按日趋势 QML 入口（Phase 9-part2，见 ADR-154）：生成成功发
    # 完整区间 dict（days 为 Service.daily_totals 同口径的每日总量
    # 列表，按 day 升序，另带 start_day / end_day / day_count），
    # 参数非法或无服务发失败信号；只读聚合，不写盘、不改库、
    # 不改快照语义。区间取“最近 days 天（含今天）”，QML 不必
    # 输日期文本框——日期校验仍由 Service.daily_totals 兜底。
    charStatsDailyTrendLoaded = Signal(dict)
    charStatsDailyTrendFailed = Signal(str)
    # 按日单字榜单 QML 入口（Phase 9-part3，见 ADR-155）：生成成功发
    # 完整榜单 dict（day / totals / 三榜 / 分桶，与 CLI daily-ranking
    # 同一口径），参数非法或无服务发失败信号；只读聚合，不写盘、
    # 不改库、不改快照语义。day 为空串即今天（QML 不设日期文本框，
    # 见 ADR-154 同款理由；任意指定日仍走 CLI daily-ranking --day）。
    charStatsDailyRankingLoaded = Signal(dict)
    charStatsDailyRankingFailed = Signal(str)
    # 按日趋势 / 按日榜单导出 QML 入口（Phase 9-part4，见 ADR-156）：
    # 与 Phase 8-part4 的报告导出同款隔离——导出成功发 exported
    # 信号（path / 参数 / 摘要），导出失败发专用的 exportFailed
    # 信号，不复用趋势 / 榜单的 Failed 信号，以免导出失败清空
    # 已展示的趋势区或榜单区（onCharStatsDailyTrendFailed /
    # onCharStatsDailyRankingFailed 会置 Loaded 为假）。
    charStatsDailyTrendExported = Signal(dict)
    charStatsDailyTrendExportFailed = Signal(str)
    charStatsDailyRankingExported = Signal(dict)
    charStatsDailyRankingExportFailed = Signal(str)
    # 按日明细传输 QML 入口（Phase 11-part2，见 ADR-163）：导出
    # 成功 / 导出失败（专用信号，不清空导入预览状态）、导入预览
    # 成功 / 导入成功 / 预览或导入失败（共用 failed 信号，与恢复
    # 入口同款：预览与真实导入是同一确认流程的两步）。自
    # ADR-459（I15a）起文件读写与服务调用走 worker（GUI 线程
    # 只派发）；导入先经服务层 preview_daily_import 干跑，QML
    # 确认对话框确认后才调 import_daily_detail 真实合并。
    charStatsDailyDetailExported = Signal(dict)
    charStatsDailyDetailExportFailed = Signal(str)
    charStatsDailyDetailImportPreviewed = Signal(dict)
    charStatsDailyDetailImported = Signal(dict)
    charStatsDailyDetailFailed = Signal(str)
    # 按日明细恢复 QML 入口（Phase 21-part1，见 ADR-184）：与 CLI
    # daily-restore 同款语义——先预览拿声明区间与本机现有行数，
    # 确认对话框确认后才原子替换该区间日行；回执与账本一律不动，
    # 恢复后重导同一文件仍被回执挡为 already_imported。预览与
    # 真实恢复走专用 restoreFailed 信号（不复用导入侧 failed，
    # 以免失败文案写到传输卡状态行），成功发 previewed / restored。
    charStatsDailyDetailRestorePreviewed = Signal(dict)
    charStatsDailyDetailRestored = Signal(dict)
    charStatsDailyDetailRestoreFailed = Signal(str)
    # 按日明细删除 QML 入口（Phase 24-part2，见 ADR-191）：与 CLI
    # daily-delete 同款语义——先预览拿区间内本机现有行数与有记录
    # 的天，确认对话框确认后才原子删除该区间日行；回执与账本一律
    # 不动，删除不是撤销导入，删后重导同一文件仍被回执挡住。
    # 预览与真实删除走专用 deleteFailed 信号（不复用导入侧
    # failed，以免失败文案写到传输卡状态行），成功发 previewed
    # / deleted；无日仓能力时预览仍发信号但 daily_repository 为
    # False，QML 不应弹确认对话框。
    charStatsDailyDetailDeletePreviewed = Signal(dict)
    charStatsDailyDetailDeleted = Signal(dict)
    charStatsDailyDetailDeleteFailed = Signal(str)
    # 按日明细区间汇总 QML 入口（Phase 25-part2，见 ADR-194）：
    # 只读查看 [start_day, end_day] 闭区间的总量（与 CLI
    # daily-summary 同口径，见 ADR-193）。成功发 loaded，带
    # 区间、区间天数、有 / 无记录天数、跨日去重字数、总量、
    # 错误数、错误率与平均耗时；无服务或区间非法发 failed。
    # 与删除预览不同：汇总经 Service 先 flush 再读日表，故
    # 会话内未落库的当日击键也计入，汇总值即当前权威值，
    # 不是“预览值”。无日仓时 Service 退化为零汇总（仍发
    # loaded），QML 不得把零汇总读成“无日仓”。
    charStatsDailyRangeSummaryLoaded = Signal(dict)
    charStatsDailyRangeSummaryFailed = Signal(str)
    # 导出区间汇总文件 QML 入口（Phase 26-part1，见 ADR-196）：
    # 只读导出 [start_day, end_day] 闭区间的汇总（Service
    # daily_range_summary 同口径，与 CLI daily-summary --out
    # 逐项一致）。成功发 exported（path / start_day / end_day），
    # 失败发 exportFailed——导出失败专用信号，不复用查看侧 Failed，
    # 以免清空已展示的汇总；导出本身不记账、不记回执、不改库。
    charStatsDailyRangeSummaryExported = Signal(dict)
    charStatsDailyRangeSummaryExportFailed = Signal(str)
    # 按日明细区间单字榜单 QML 入口（Phase 27-part2，见 ADR-199）：
    # 只读查看 [start_day, end_day] 闭区间的跨日聚合三榜（与 CLI
    # daily-range-ranking 同口径，见 ADR-198）。成功发 loaded，带
    # 区间、覆盖天数、totals、三榜与分桶；无服务或区间 / top_n /
    # min_count 非法发 failed。导出走专用 exported / exportFailed
    # 信号（不复用查看侧 Failed，以免导出失败清空已展示榜单）；
    # 导出时重新经 Service 先 flush 再聚合，不是上次查看的缓存
    # payload；导出只读，不写库、不记账、不记回执。无日仓时
    # Service 退化为空榜（仍发 loaded / 仍导出成功），不得把空榜
    # 读成“无日仓”。
    charStatsDailyRangeRankingLoaded = Signal(dict)
    charStatsDailyRangeRankingFailed = Signal(str)
    charStatsDailyRangeRankingExported = Signal(dict)
    charStatsDailyRangeRankingExportFailed = Signal(str)
    # 按日明细双区间对比 QML 入口（Phase 28-part2，见 ADR-202）：
    # 只读查看基准区间与对比区间（与 CLI daily-range-comparison
    # 同口径，见 ADR-201）。成功发 loaded，带 base / compare 两
    # 区间汇总、totals_delta（compare − base）与 most_improved /
    # most_worsened 两变化榜；无服务或任一区间 / top_n /
    # min_count 非法发 failed。导出走专用 exported / exportFailed
    # 信号（不复用查看侧 Failed，以免导出失败清空已展示对比）；
    # 导出时重新经 Service 先 flush 再聚合，不是上次查看的缓存
    # payload；导出只读，不写库、不记账、不记回执。无日仓时
    # Service 退化为空对比（仍发 loaded / 仍导出成功），不得把
    # 空对比读成“无日仓”。
    charStatsDailyRangeComparisonLoaded = Signal(dict)
    charStatsDailyRangeComparisonFailed = Signal(str)
    charStatsDailyRangeComparisonExported = Signal(dict)
    charStatsDailyRangeComparisonExportFailed = Signal(str)
    # 按日明细单字历史轨迹 QML 入口（Phase 29-part2，见 ADR-205）：
    # 只读查看某字在闭区间内的逐日轨迹（与 CLI daily-char-history
    # 同口径，见 ADR-204）。成功发 loaded，带 char / 起止日 /
    # days_in_range / days_with_records / days_without_records /
    # first_record_day / last_record_day / totals / series（含无记
    # 录占位天，hasRecord=False）；无服务或 char 非单字 / 区间
    # 非法发 failed。导出走专用 exported / exportFailed 信号
    # （不复用查看侧 Failed，以免导出失败清空已展示轨迹）；导出
    # 时重新经 Service 先 flush 再聚合，不是上次查看的缓存
    # payload；导出只读，不写库、不记账、不记回执。无日仓时
    # Service 退化为空轨迹（仍发 loaded / 仍导出成功），不得把
    # 空轨迹读成“无日仓”。轨迹不设 min_count 门槛，练 1 次的
    # 字也有轨迹。
    charStatsDailyCharHistoryLoaded = Signal(dict)
    charStatsDailyCharHistoryFailed = Signal(str)
    charStatsDailyCharHistoryExported = Signal(dict)
    charStatsDailyCharHistoryExportFailed = Signal(str)
    # 守卫导出 QML 入口（Phase 12-part2，见 ADR-166）：守卫成功 /
    # 区间重叠被拒（专用 blocked 信号，带 overlapping 账本行——
    # 拒绝不是失败，不复用 exportFailed，以免被读成“导出失败”）/
    # 参数非法或写盘失败（专用 failed 信号，不碰导入预览状态）。
    # 关键顺序与 CLI --guarded 同款两段提交：先查账、只读导出、
    # 写盘，写盘成功后才记账——故本方法不调 Service 的写盘前
    # 记账版守卫方法（它在写盘前就记账，写盘失败会留下一条
    # 挡住日后导出的账本行）；重叠判定复用纯函数
    # find_overlapping_ranges，记账走 Service.record_daily_export。
    charStatsDailyDetailGuardedExported = Signal(dict)
    charStatsDailyDetailGuardBlocked = Signal(dict)
    charStatsDailyDetailGuardedExportFailed = Signal(str)
    # 导出区间账本列表 QML 入口（Phase 13-part1，见 ADR-168）：
    # 只读查看本机账本（Service.list_daily_export_ledger 同口径），
    # 成功发 loaded（ledger_supported / entries），无服务或账本行
    # 损坏发 failed；不支持账本的仓库仍发 loaded 但
    # ledger_supported 为 False、entries 为空——调用方不得把
    # “无账本”读成“无重叠导出”，与 ADR-165 退化语义一致。
    # 本方法不写盘、不记账、不改库；查账本仍可走 CLI
    # daily-export-ledger（完整指纹），QML 只展示指纹前 12 位。
    # Phase 15-part1（见 ADR-173）起：账本卡另有完整指纹开关
    # 与账本导出——导出写盘的 JSON 含完整指纹，与 CLI 同口径。
    charStatsDailyExportLedgerLoaded = Signal(dict)
    charStatsDailyExportLedgerFailed = Signal(str)
    # 导出区间账本文件 QML 入口（Phase 15-part1，见 ADR-173）：
    # 只读导出本机账本（Service.list_daily_export_ledger 同口径），
    # 成功发 exported（path / entry_count / ledger_supported），
    # 失败发 exportFailed——导出失败专用信号，不复用查看侧 Failed，
    # 以免清空已展示的账本列表；导出本身不记账、不改库。
    charStatsDailyExportLedgerExported = Signal(dict)
    charStatsDailyExportLedgerExportFailed = Signal(str)
    # 按日明细导入回执列表 QML 入口（Phase 16-part1，见 ADR-175）：
    # 只读查看本机回执（Service.list_daily_import_receipts 同口径），
    # 成功发 loaded（receipt_supported / entries），无服务或回执行
    # 损坏发 failed；不支持回执的仓库仍发 loaded 但
    # receipt_supported 为 False、entries 为空——调用方不得把
    # “无回执”读成“未导入过”，与账本退化语义（ADR-165）同款。
    # 本方法不写盘、不记账、不改库；回执只防同一文件重复导入，
    # 不防区间重叠的不同文件（见 ADR-162），查看不改变该语义。
    # Phase 17-part1（见 ADR-177）起：回执卡另有完整指纹开关
    # 与回执导出——导出写盘的 JSON 含完整指纹，与查看同口径。
    charStatsDailyImportReceiptsLoaded = Signal(dict)
    charStatsDailyImportReceiptsFailed = Signal(str)
    # 导出按日明细导入回执文件 QML 入口（Phase 17-part1，见 ADR-177）：
    # 只读导出本机回执（Service.list_daily_import_receipts 同口径），
    # 成功发 exported（path / entry_count / receipt_supported），
    # 失败发 exportFailed——导出失败专用信号，不复用查看侧 Failed，
    # 以免清空已展示的回执列表；导出本身不记账、不改库。
    charStatsDailyImportReceiptsExported = Signal(dict)
    charStatsDailyImportReceiptsExportFailed = Signal(str)

    def __init__(self, char_stats_service: CharStatsService | None = None):
        super().__init__()
        self._char_stats_service = char_stats_service
        # ADR-459：可注入线程池（测试注入同步池；生产走全局池）。
        self._thread_pool = QThreadPool.globalInstance()
        self._active_workers: set[BaseWorker] = set()
        self._release_proxies: dict[int, WorkerReleaseProxy] = {}
        # 在飞的同名方法名（_dispatch 守卫用；注意与弱字查询的
        # bool 型 self._inflight 不同名）。
        self._inflight_methods: set[str] = set()
        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(150)
        self._debounce_timer.timeout.connect(self._dispatch_weak_chars_query)
        self._pending_args: tuple[int, str, dict | None] | None = None
        self._latest_requested: (
            tuple[int, str, tuple[tuple[str, float], ...] | None] | None
        ) = None
        self._inflight = False
        self._rerun_after_inflight = False

    def _start_worker(self, worker: BaseWorker) -> None:
        """持有引用地启动 worker；finished 后释放（RegistryAdapter 同款）。

        QThreadPool 提交后必须持有 Python wrapper 直到 finished，
        否则跨线程排队的 succeeded/failed 会随机丢失（见 AGENTS.md
        已知陷阱）。BaseWorker 已 setAutoDelete(False)，这里再加
        适配器级持有 + 全局 retain 双保险。
        """
        worker.setAutoDelete(False)
        self._active_workers.add(worker)
        proxy = WorkerReleaseProxy(self, worker, self._release_worker)
        self._release_proxies[id(worker)] = proxy
        worker.signals.finished.connect(proxy.release)
        retain_worker(worker)
        self._thread_pool.start(worker)

    def _release_worker(self, worker: BaseWorker) -> None:
        self._active_workers.discard(worker)
        self._release_proxies.pop(id(worker), None)

    def _dispatch(
        self,
        method_name: str,
        task,
        on_success,
        on_failed,
    ) -> None:
        """把一次字符统计同步入口交给 worker（ADR-459，I15a）。

        task 返回成功 payload，或 raise _CharStatsFailure(原样文案)；
        任务内意外异常走 BaseWorker failed，前缀兜底。成功 / 失败
        信号一律经主线程发出（跨线程排队），QML 的 busy 标志由
        信号清。同名方法已有 worker 在飞时新调用直接发失败信号
        （“已有相同操作进行中”），不排队、不并发：快照导入是 max
        合并、恢复是整表替换、守卫导出是查账→写盘→记账，并发同名
        操作会互相踩状态；QML 侧 busy 标志是第一道守卫，这里是
        第二道。finished 恒发（BaseWorker finally），守卫不卡死。
        """
        if method_name in self._inflight_methods:
            on_failed("已有相同操作进行中，请稍候")
            return
        self._inflight_methods.add(method_name)

        def _guarded():
            try:
                return task()
            except _CharStatsFailure as exc:
                return exc

        worker = BaseWorker(task=_guarded, error_prefix="字符统计任务失败")
        worker.signals.succeeded.connect(
            lambda result: (
                on_failed(
                    clean_bounded_text(str(result), _MAX_MESSAGE_CHARS)
                    or "字符统计任务失败"
                )
                if isinstance(result, _CharStatsFailure)
                else on_success(result)
            )
        )
        worker.signals.failed.connect(
            lambda message: on_failed(
                clean_bounded_text(message, _MAX_MESSAGE_CHARS) or "字符统计任务失败"
            )
        )
        worker.signals.finished.connect(
            lambda: self._inflight_methods.discard(method_name)
        )
        self._start_worker(worker)

    def _on_daily_detail_guarded_result(self, result) -> None:
        if (
            not isinstance(result, tuple)
            or len(result) != 2
            or not isinstance(result[1], dict)
        ):
            self.charStatsDailyDetailGuardedExportFailed.emit(
                "守卫导出失败：返回数据格式错误"
            )
            return
        kind, payload = result
        if kind == "blocked":
            self.charStatsDailyDetailGuardBlocked.emit(payload)
        else:
            self.charStatsDailyDetailGuardedExported.emit(payload)

    def _normalized_weights(
        self, weights: dict | None
    ) -> tuple[tuple[str, float], ...] | None:
        if not weights or not isinstance(weights, dict):
            return None
        normalized: list[tuple[str, float]] = []
        for key in sorted(k for k in weights.keys() if isinstance(k, str)):
            try:
                weight = float(weights[key])
            except Exception:
                continue
            # ADR-660：NaN 权重签名永不相等（缓存恒 miss）且毒化排序，丢弃。
            if is_finite_number(weight):
                normalized.append((key, weight))
        return tuple(normalized)

    def _on_weak_chars_loaded(
        self,
        data: list[dict[str, Any]],
        signature: tuple[int, str, tuple[tuple[str, float], ...] | None],
    ) -> None:
        self._inflight = False
        if signature == self._latest_requested:
            if isinstance(data, list):
                self.weakestCharsLoaded.emit(data[:100_000])
            else:
                self.weakestCharsLoadFailed.emit("薄弱字加载失败：返回数据格式错误")
        if self._rerun_after_inflight:
            self._rerun_after_inflight = False
            self._dispatch_weak_chars_query()

    def _on_weak_chars_failed(
        self,
        message: str,
        signature: tuple[int, str, tuple[tuple[str, float], ...] | None],
    ) -> None:
        self._inflight = False
        if signature == self._latest_requested:
            log_info(f"[CharStatsAdapter] {message}")
            # ADR-629：只报最新请求的失败——过期签名（用户已切排序）
            # 的失败不打扰当前列表，与 _on_weak_chars_loaded 同口径。
            self.weakestCharsLoadFailed.emit(message)
        if self._rerun_after_inflight:
            self._rerun_after_inflight = False
            self._dispatch_weak_chars_query()

    def _dispatch_weak_chars_query(self) -> None:
        if not self._char_stats_service or self._pending_args is None:
            return
        if self._inflight:
            self._rerun_after_inflight = True
            return

        n, sort_mode, weights = self._pending_args
        signature = (n, sort_mode, self._normalized_weights(weights))
        if signature != self._latest_requested:
            return

        self._inflight = True
        worker = WeakCharsQueryWorker(
            self._char_stats_service,
            n=n,
            sort_mode=sort_mode,
            weights=weights,
        )
        worker.signals.succeeded.connect(
            lambda data, sig=signature: self._on_weak_chars_loaded(data, sig)
        )
        worker.signals.failed.connect(
            lambda msg, sig=signature: self._on_weak_chars_failed(msg, sig)
        )
        self._start_worker(worker)

    def _on_weak_practice_generated(self, data: dict) -> None:
        if isinstance(data, dict):
            self.weakPracticeGenerated.emit(data)
        else:
            self.weakPracticeFailed.emit("薄弱字练习生成失败：返回数据格式错误")

    def _on_weak_practice_failed(self, message: str) -> None:
        bounded = clean_bounded_text(message, _MAX_MESSAGE_CHARS)
        log_info(f"[CharStatsAdapter] {bounded}")
        self.weakPracticeFailed.emit(bounded or "薄弱字练习生成失败")

    @Slot()
    def generateWeakPractice(
        self,
        n: int = 10,
        sort_mode: str = "error_rate",
        weights: dict | None = None,
        repetitions: int = 5,
        line_length: int = 20,
        seed: int | None = None,
        weighted_repetitions: bool = False,
    ) -> None:
        if not self._char_stats_service:
            # ADR-639：无服务回失败，不再发空材料冒充生成成功（与本
            # 适配器其余无服务路径同口径；ADR-629 已知局限收口）。
            self.weakPracticeFailed.emit("字符统计服务不可用，无法生成薄弱字练习")
            return
        weights = _clean_weights(weights)
        if (
            not _valid_int(n, 1, 100_000)
            or sort_mode not in _SORT_MODES
            or weights is False
            or not _valid_int(repetitions, 1, 1000)
            or not _valid_int(line_length, 1, 10_000)
            or not (seed is None or _valid_int(seed, 0, 2**63 - 1))
            or not _valid_bool(weighted_repetitions)
        ):
            self.weakPracticeFailed.emit("薄弱字练习参数非法")
            return
        worker = WeakPracticeWorker(
            GenerateWeakPracticeUseCase(self._char_stats_service),
            n=n,
            sort_mode=sort_mode,
            weights=weights,
            repetitions_per_char=repetitions,
            line_length=line_length,
            seed=seed,
            weighted_repetitions=weighted_repetitions,
        )
        worker.signals.succeeded.connect(self._on_weak_practice_generated)
        worker.signals.failed.connect(self._on_weak_practice_failed)
        self._start_worker(worker)

    @Slot()
    def loadWeakChars(
        self,
        n: int = 10,
        sort_mode: str = "error_rate",
        weights: dict | None = None,
    ) -> None:
        if not self._char_stats_service:
            # ADR-639：无服务回失败，页面进错误行而非空态冒充无记录。
            self.weakestCharsLoadFailed.emit("字符统计服务不可用，无法加载薄弱字")
            return
        weights = _clean_weights(weights)
        if (
            not _valid_int(n, 1, 100_000)
            or sort_mode not in _SORT_MODES
            or weights is False
        ):
            self.weakestCharsLoadFailed.emit("薄弱字查询参数非法")
            return

        normalized = self._normalized_weights(weights)
        signature = (n, sort_mode, normalized)
        if signature == self._latest_requested and self._debounce_timer.isActive():
            return

        self._pending_args = (n, sort_mode, weights)
        self._latest_requested = signature
        self._debounce_timer.start()

    def exportSnapshot(self, path: str, delta: bool = False) -> None:
        """导出字符统计快照到文件（Phase 7-part1，见 ADR-135；增量
        两段提交见 ADR-136）。

        全量走 CharStatsService.export_snapshot()。增量走两段提交：
        先 prepare_delta_snapshot() 取快照、写盘成功后再
        confirm_delta_export() 推进水位；写盘失败时发 failed 信号
        且水位不动，脏行仍在，下次增量导出会再次含它们——旧的
        “先标水位、后写盘，写盘失败丢增量”语义已废除（见 ADR-135
        已知取舍与 ADR-136）。无服务时同样发 failed，不抛异常
        （QML 路径无 try 接应）。
        """
        if not self._char_stats_service:
            self.charStatsSyncExportFailed.emit("字符统计服务不可用，无法导出快照")
            return
        if not _valid_path(path) or not _valid_bool(delta):
            self.charStatsSyncExportFailed.emit("导出快照参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                if delta:
                    payload = service.prepare_delta_snapshot()
                else:
                    payload = service.export_snapshot()
                atomic_write_text(
                    Path(path), json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
                )
                if delta:
                    service.confirm_delta_export(payload)
            except (OSError, ValueError) as exc:
                raise _CharStatsFailure(
                    f"导出快照失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return {
                "kind": "delta" if delta else "full",
                "path": path,
                "entries": len(payload.get("entries", [])),
            }

        self._dispatch(
            "exportSnapshot",
            _task,
            self.charStatsSyncExported.emit,
            self.charStatsSyncExportFailed.emit,
        )

    @property
    def snapshot_import_in_flight(self) -> bool:
        """快照导入/预览是否在飞（ADR-845 拖放预览派发前查）。"""
        return "importSnapshot" in self._inflight_methods

    def importSnapshot(self, path: str, dry_run: bool = False) -> None:
        """从文件导入字符统计快照（Phase 7-part1，见 ADR-135）。

        先读文件、再经服务层 preview_import 干跑：非法文件或非法
        快照发 failed 且零写盘（服务层整包校验保证）。干跑时只发
        预览报告不写盘；真实导入时先干跑取 changed_chars 再导入，
        故 imported 信号同时带合并报告与 changed_chars。注意预览
        以持久库为准：调用时若有未 flush 的会话击键，真实导入会
        先 flush 再合并，个别字的结果可能与预览不同（与服务层
        preview_import 的既有说明一致，CLI 路径无此偏差）。
        """
        if not self._char_stats_service:
            self.charStatsSyncImportFailed.emit("字符统计服务不可用，无法导入快照")
            return
        if not _valid_path(path) or not _valid_bool(dry_run):
            self.charStatsSyncImportFailed.emit("导入快照参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                raw = bounded_json_loads(
                    read_text_limited(Path(path), MAX_LOCAL_JSON_BYTES)
                )
            except (OSError, json.JSONDecodeError) as exc:
                raise _CharStatsFailure(
                    f"无法读取快照文件：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                preview = service.preview_import(raw)
                if dry_run:
                    return {**preview, "dry_run": True, "path": path}

                report = service.import_snapshot(raw)
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"快照校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return {
                **report,
                "changed_chars": preview.get("changed_chars", []),
                "dry_run": False,
                "path": path,
            }

        self._dispatch(
            "importSnapshot",
            _task,
            self.charStatsSyncImported.emit,
            self.charStatsSyncImportFailed.emit,
        )

    def importSnapshots(self, paths: object, dry_run: bool = False) -> None:
        """批量导入/预览多份快照（ADR-860）：逐份顺序处理。

        此前快照封顶 1：拖入/粘贴/命令行给多份快照只预览
        第一份、其余静默丢弃。合并是 max 语义、幂等，多份
        顺序合并安全；干跑预览逐份对当前库算（不含同批
        前一份的假想合并，报告逐份标注文件名，用户看的
        是每份各自的新增/变化）。一份读坏/校验坏只记它
        自己的 error、其余照常——批量承接面逐行展示，
        不因一份坏文件整批无结果。结果经
        charStatsSyncBatchImported 一次回齐（results 逐份
        path/ok + 报告或 error）；无服务同样逐份记
        error 回齐，不发单份失败信号。参数非法（非列表/
        空/超 20/路径非法/dry_run 非 bool）发
        charStatsSyncImportFailed 整批拒绝（桥接已校验，
        程序化直达的毒化参数不派发 worker）。与单份
        importSnapshot 共用同名在飞守卫，互斥不并发。
        """
        if (
            not isinstance(paths, (list, tuple))
            or not 1 <= len(paths) <= 20
            or not _valid_bool(dry_run)
            or any(not _valid_path(path) for path in paths)
        ):
            self.charStatsSyncImportFailed.emit("导入快照参数非法")
            return
        clean_paths = [str(path) for path in paths]
        service = self._char_stats_service
        if not service:
            self.charStatsSyncBatchImported.emit(
                {
                    "dry_run": dry_run,
                    "results": [
                        {
                            "path": path,
                            "ok": False,
                            "error": "字符统计服务不可用，无法导入快照",
                        }
                        for path in clean_paths
                    ],
                    "succeeded": 0,
                    "failed": len(clean_paths),
                }
            )
            return

        def _one(path: str) -> dict:
            try:
                raw = bounded_json_loads(
                    read_text_limited(Path(path), MAX_LOCAL_JSON_BYTES)
                )
            except (OSError, json.JSONDecodeError) as exc:
                return {
                    "path": path,
                    "ok": False,
                    "error": "无法读取快照文件：" + GlobalExceptionHandler.handle(exc),
                }
            try:
                preview = service.preview_import(raw)
                if dry_run:
                    return {**preview, "path": path, "ok": True}
                report = service.import_snapshot(raw)
            except ValueError as exc:
                return {
                    "path": path,
                    "ok": False,
                    "error": "快照校验失败：" + GlobalExceptionHandler.handle(exc),
                }
            return {
                **report,
                "changed_chars": preview.get("changed_chars", []),
                "path": path,
                "ok": True,
            }

        def _task():
            results = [_one(path) for path in clean_paths]
            succeeded = sum(1 for item in results if item["ok"])
            return {
                "dry_run": dry_run,
                "results": results,
                "succeeded": succeeded,
                "failed": len(results) - succeeded,
            }

        def _failed(message: str) -> None:
            self.charStatsSyncBatchImported.emit(
                {
                    "dry_run": dry_run,
                    "results": [],
                    "succeeded": 0,
                    "failed": len(clean_paths),
                    "error": message,
                }
            )

        self._dispatch(
            "importSnapshot", _task, self.charStatsSyncBatchImported.emit, _failed
        )

    def previewRestoreSnapshot(self, path: str) -> None:
        """干跑恢复：只算删除清单，不写盘（Phase 7-part3，见 ADR-137）。

        读文件失败、非法快照（含增量包）发 failed 且零写盘；成功发
        previewed 信号，带 restored / deleted / deleted_chars 与 path，
        供 QML 确认对话框展示。无服务时同样发 failed，不抛异常。
        """
        if not self._char_stats_service:
            self.charStatsSyncRestoreFailed.emit("字符统计服务不可用，无法预览恢复")
            return
        if not _valid_path(path):
            self.charStatsSyncRestoreFailed.emit("预览恢复参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                raw = bounded_json_loads(
                    read_text_limited(Path(path), MAX_LOCAL_JSON_BYTES)
                )
            except (OSError, json.JSONDecodeError) as exc:
                raise _CharStatsFailure(
                    f"无法读取快照文件：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                preview = service.preview_restore(raw)
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"快照校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return {**preview, "path": path}

        self._dispatch(
            "previewRestoreSnapshot",
            _task,
            self.charStatsSyncRestorePreviewed.emit,
            self.charStatsSyncRestoreFailed.emit,
        )

    def restoreSnapshot(self, path: str, backup_path: str = "") -> None:
        """从文件恢复字符统计整库（Phase 7-part3，见 ADR-137）。

        整表替换：备份里没有的字删除、计数原样写回，恢复行一律标脏。
        顺序保证安全网：先读文件并预览校验（非法 / 增量包拒绝、零写
        盘），再写恢复前备份（backup_path 非空时；备份写失败则取消
        恢复、库未改动），最后才整表替换。backup_path 为空表示调用
        方显式放弃备份——QML 路径恒传备份路径（快照路径 +
        ".before-restore.json"），程序化调用放弃备份时须自担风险。
        备份经 export_snapshot() 取数：先 flush 再读库全集，故备份
        恰为恢复即将替换掉的状态，可直接作下一次 restore 的输入。
        """
        if not self._char_stats_service:
            self.charStatsSyncRestoreFailed.emit("字符统计服务不可用，无法恢复快照")
            return
        if not _valid_path(path) or not _valid_path(backup_path, allow_empty=True):
            self.charStatsSyncRestoreFailed.emit("恢复快照参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                raw = bounded_json_loads(
                    read_text_limited(Path(path), MAX_LOCAL_JSON_BYTES)
                )
            except (OSError, json.JSONDecodeError) as exc:
                raise _CharStatsFailure(
                    f"无法读取快照文件：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                preview = service.preview_restore(raw)
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"快照校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            if backup_path:
                try:
                    backup = service.export_snapshot()
                    atomic_write_text(
                        Path(backup_path),
                        json.dumps(backup, ensure_ascii=False, indent=2) + "\n",
                    )
                except OSError as exc:
                    raise _CharStatsFailure(
                        f"恢复前备份失败，库未改动：{GlobalExceptionHandler.handle(exc)}"
                    )
            try:
                report = service.restore_snapshot(raw)
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"快照校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return {
                **report,
                "deleted": preview["deleted"],
                "deleted_chars": preview["deleted_chars"],
                "path": path,
                "backup_path": backup_path,
            }

        self._dispatch(
            "restoreSnapshot",
            _task,
            self.charStatsSyncRestored.emit,
            self.charStatsSyncRestoreFailed.emit,
        )

    def buildReport(self, top_n: int = 10, min_count: int = 5) -> None:
        """生成本地学习分析报告（Phase 8-part2，见 ADR-140）。

        直通 CharStatsService.build_report()：先 flush 再读库全集，
        只读聚合。参数非法（ValueError / TypeError）或无服务时发
        failed 信号、不抛异常（QML 路径无 try 接应）；成功发
        loaded 信号，带完整报告 dict（totals / 三榜 / 分桶）。
        """
        if not self._char_stats_service:
            self.charStatsReportFailed.emit("字符统计服务不可用，无法生成学习报告")
            return
        if not _valid_int(top_n, 1, MAX_QT_INT) or not _valid_int(
            min_count, 1, MAX_QT_INT
        ):
            self.charStatsReportFailed.emit("学习报告参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                report = service.build_report(top_n=top_n, min_count=min_count)
            except (ValueError, TypeError) as exc:
                raise _CharStatsFailure(
                    f"学习报告参数非法：{GlobalExceptionHandler.handle(exc)}"
                )
            return report

        self._dispatch(
            "buildReport",
            _task,
            self.charStatsReportLoaded.emit,
            self.charStatsReportFailed.emit,
        )

    def exportReport(self, path: str, top_n: int = 10, min_count: int = 5) -> None:
        """把本地学习分析报告导出为 JSON 文件（Phase 8-part4，见 ADR-151）。

        与 CLI report --out 同一口径：先经 CharStatsService.build_report()
        算出完整报告再写盘，写盘格式为 indent=2 的 JSON + 末尾换行；
        参数非法、写盘失败或无服务时发 exportFailed 信号、不抛异常
        （QML 路径无 try 接应），且不改库、不推进快照水位——导出
        本身不产生同步语义，同一报告可反复导出。成功发 exported
        信号，带 path / top_n / min_count 与 totals 摘要（供状态行用，
        完整报告在文件里，不经信号再发一份）。
        """
        if not self._char_stats_service:
            self.charStatsReportExportFailed.emit(
                "字符统计服务不可用，无法导出学习报告"
            )
            return
        if (
            not _valid_path(path)
            or not _valid_int(top_n, 1, MAX_QT_INT)
            or not _valid_int(min_count, 1, MAX_QT_INT)
        ):
            self.charStatsReportExportFailed.emit("导出学习报告参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                report = service.build_report(top_n=top_n, min_count=min_count)
            except (ValueError, TypeError) as exc:
                raise _CharStatsFailure(
                    f"学习报告参数非法：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                # Phase 42-part1（见 ADR-231）：报告 totals 缺 total_ms 的
                # 损坏报告走 exportFailed、零写盘，与按日榜单同款。
                _ = float(report["totals"]["total_ms"])
                # Phase 45-part1（见 ADR-237）：三榜条目缺 totalMs 的
                # 损坏报告同样走 exportFailed、零写盘——条目总耗时既已
                # 成为报告公开字段，缺失即视为损坏载体；正常 Service
                # 载体恒含该字段，故正常导出不受影响。
                for _entries in (
                    report["weakest_by_error_rate"],
                    report["slowest_by_avg_ms"],
                    report["most_practiced"],
                ):
                    for _entry in _entries:
                        _ = float(_entry["totalMs"])
            except (KeyError, TypeError, ValueError, OverflowError) as exc:
                raise _CharStatsFailure(
                    f"学习报告损坏，无法导出：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                atomic_write_text(
                    Path(path), json.dumps(report, ensure_ascii=False, indent=2) + "\n"
                )
            except OSError as exc:
                raise _CharStatsFailure(
                    f"无法写入报告文件：{GlobalExceptionHandler.handle(exc)}"
                )
            totals = report.get("totals", {})
            return {
                "path": path,
                "top_n": top_n,
                "min_count": min_count,
                "distinct_chars": totals.get("distinct_chars", 0),
                "total_keystrokes": totals.get("total_keystrokes", 0),
            }

        self._dispatch(
            "exportReport",
            _task,
            self.charStatsReportExported.emit,
            self.charStatsReportExportFailed.emit,
        )

    def buildDailyTrend(self, days: int = 30, end_day: str = "") -> None:
        """生成最近 days 天的按日趋势（Phase 9-part2，见 ADR-154）。

        直通 CharStatsService.daily_totals()：先 flush 再读日表，
        只读聚合。区间缺省为 [今天 - (days - 1), 今天]；Phase
        14-part2（见 ADR-171）起接受显式截止日 end_day：空串或
        None 即今天，非空须为 YYYY-MM-DD（复用纯领域 check_day
        严格校验），区间为 [end_day - (days - 1), end_day]，无记录
        的天不出现在 days 里（Service 按天汇总只含当日有日行的天，
        QML 不得把缺失的天补 0——那会把“没练”说成“练了 0 次”
        的假数据点）。参数非法（非 int、布尔、< 1 或 > 365、
        非法截止日）或无服务时发 failed 信号、不抛异常；成功发
        loaded 信号，payload 的 start_day / end_day 即本次区间。
        """
        if not self._char_stats_service:
            self.charStatsDailyTrendFailed.emit("字符统计服务不可用，无法生成按日趋势")
            return
        if not _valid_int(days, 1, 365) or not _valid_day(end_day, allow_empty=True):
            self.charStatsDailyTrendFailed.emit("按日趋势参数非法")
            return
        service = self._char_stats_service

        def _task():
            if (
                isinstance(days, bool)
                or not isinstance(days, int)
                or not 1 <= days <= 365
            ):
                raise _CharStatsFailure(
                    f"按日趋势天数非法：{days!r}（须为 1–365 的整数）"
                )
            try:
                end = (
                    date.fromisoformat(check_day(end_day)) if end_day else date.today()
                )
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"按日趋势参数非法：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                start = end - timedelta(days=days - 1)
                start_day = start.isoformat()
                end_day_out = end.isoformat()
                trend = service.daily_totals(start_day, end_day_out)
            except (ValueError, TypeError) as exc:
                raise _CharStatsFailure(
                    f"按日趋势参数非法：{GlobalExceptionHandler.handle(exc)}"
                )
            return {
                "days": trend,
                "start_day": start_day,
                "end_day": end_day_out,
                "day_count": len(trend),
            }

        self._dispatch(
            "buildDailyTrend",
            _task,
            self.charStatsDailyTrendLoaded.emit,
            self.charStatsDailyTrendFailed.emit,
        )

    def buildDailyCharRanking(
        self, day: str = "", top_n: int = 10, min_count: int = 5
    ) -> None:
        """生成某日的单字榜单（Phase 9-part3，见 ADR-155）。

        直通 CharStatsService.daily_char_ranking()：先 flush 再读日表，
        只读聚合。day 为空串或 None 即今天（本地日期）；显式日期
        须为 YYYY-MM-DD。参数非法（日期 / top_n / min_count）或无
        服务时发 failed 信号、不抛异常（QML 路径无 try 接应）；
        成功发 loaded 信号，带完整榜单 dict（day / totals / 三榜 /
        分桶）。无记录的某日发空榜 loaded，不是 failed——“没练”
        不是错误，与趋势“缺失天不进列表”同款立场。
        """
        if not self._char_stats_service:
            self.charStatsDailyRankingFailed.emit(
                "字符统计服务不可用，无法生成按日单字榜单"
            )
            return
        if (
            not _valid_day(day, allow_empty=True)
            or not _valid_int(top_n, 1, MAX_QT_INT)
            or not _valid_int(min_count, 1, MAX_QT_INT)
        ):
            self.charStatsDailyRankingFailed.emit("按日榜单参数非法")
            return
        service = self._char_stats_service

        def _task():
            target_day = day or date.today().isoformat()
            try:
                ranking = service.daily_char_ranking(
                    target_day, top_n=top_n, min_count=min_count
                )
            except (ValueError, TypeError) as exc:
                raise _CharStatsFailure(
                    f"按日单字榜单参数非法：{GlobalExceptionHandler.handle(exc)}"
                )
            return ranking

        self._dispatch(
            "buildDailyCharRanking",
            _task,
            self.charStatsDailyRankingLoaded.emit,
            self.charStatsDailyRankingFailed.emit,
        )

    def exportDailyTrend(self, path: str, days: int = 30, end_day: str = "") -> None:
        """把最近 days 天的按日趋势导出为 JSON 文件（Phase 9-part4，见 ADR-156）。

        与 buildDailyTrend 同一口径、同一区间算法：缺省今天起往前
        days 天；Phase 14-part2（见 ADR-171）起接受显式截止日
        end_day（空串即今天，非空须为 YYYY-MM-DD，非法发
        exportFailed 信号、不写盘），区间为
        [end_day - (days - 1), end_day]，无记录的天不进 days：先算
        完整趋势 payload 再写盘，写盘格式为 indent=2 的 JSON + 末尾
        换行，与 CLI daily --out 一致（CLI 的 --out 写的是 days
        列表本身，本方法写的是 QML 侧的完整 payload，含 start_day /
        end_day / day_count，便于存档时一眼看出区间；days
        列表本身与 CLI 口径逐项一致）。参数非法、写盘失败或
        无服务时发 exportFailed 信号、不抛异常，且不改库、不
        推进快照水位；成功发 exported 信号，带 path / days /
        start_day / end_day / day_count。
        """
        if not self._char_stats_service:
            self.charStatsDailyTrendExportFailed.emit(
                "字符统计服务不可用，无法导出按日趋势"
            )
            return
        if (
            not _valid_path(path)
            or not _valid_int(days, 1, 365)
            or not _valid_day(end_day, allow_empty=True)
        ):
            self.charStatsDailyTrendExportFailed.emit("导出按日趋势参数非法")
            return
        service = self._char_stats_service

        def _task():
            if (
                isinstance(days, bool)
                or not isinstance(days, int)
                or not 1 <= days <= 365
            ):
                raise _CharStatsFailure(
                    f"按日趋势天数非法：{days!r}（须为 1–365 的整数）"
                )
            try:
                end = (
                    date.fromisoformat(check_day(end_day)) if end_day else date.today()
                )
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"按日趋势参数非法：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                start = end - timedelta(days=days - 1)
                start_day = start.isoformat()
                end_day_out = end.isoformat()
                trend = service.daily_totals(start_day, end_day_out)
            except (ValueError, TypeError) as exc:
                raise _CharStatsFailure(
                    f"按日趋势参数非法：{GlobalExceptionHandler.handle(exc)}"
                )
            payload = {
                "days": trend,
                "start_day": start_day,
                "end_day": end_day_out,
                "day_count": len(trend),
            }
            try:
                atomic_write_text(
                    Path(path), json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
                )
            except OSError as exc:
                raise _CharStatsFailure(
                    f"无法写入趋势文件：{GlobalExceptionHandler.handle(exc)}"
                )
            return {
                "path": path,
                "days": days,
                "start_day": start_day,
                "end_day": end_day_out,
                "day_count": len(trend),
            }

        self._dispatch(
            "exportDailyTrend",
            _task,
            self.charStatsDailyTrendExported.emit,
            self.charStatsDailyTrendExportFailed.emit,
        )

    def exportDailyCharRanking(
        self, path: str, day: str = "", top_n: int = 10, min_count: int = 5
    ) -> None:
        """把某日的单字榜单导出为 JSON 文件（Phase 9-part4，见 ADR-156）。

        与 buildDailyCharRanking 同一口径：day 为空串或 None
        即今天（QML 只给今日入口），显式日期须为 YYYY-MM-DD；
        文件内容即完整榜单 dict（day / totals / 三榜 / 分桶），
        与 CLI daily-ranking --out 逐项一致，写盘格式为
        indent=2 的 JSON + 末尾换行。参数非法、写盘失败或无
        服务时发 exportFailed 信号、不抛异常，且不改库、不推
        进快照水位；无记录的某日导出空榜、返回码意义上的
        成功（发 exported），与查看侧“没练不是错误”一致。
        成功发 exported 信号，带 path / day / top_n /
        min_count 与 totals 摘要。
        """
        if not self._char_stats_service:
            self.charStatsDailyRankingExportFailed.emit(
                "字符统计服务不可用，无法导出按日单字榜单"
            )
            return
        if (
            not _valid_path(path)
            or not _valid_day(day, allow_empty=True)
            or not _valid_int(top_n, 1, MAX_QT_INT)
            or not _valid_int(min_count, 1, MAX_QT_INT)
        ):
            self.charStatsDailyRankingExportFailed.emit("导出按日榜单参数非法")
            return
        service = self._char_stats_service

        def _task():
            target_day = day or date.today().isoformat()
            try:
                ranking = service.daily_char_ranking(
                    target_day, top_n=top_n, min_count=min_count
                )
            except (ValueError, TypeError) as exc:
                raise _CharStatsFailure(
                    f"按日单字榜单参数非法：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                # Phase 41-part1（见 ADR-229）：榜单 totals 缺 total_ms 的
                # 损坏榜单走 exportFailed、零写盘，与区间榜单同款。
                _ = float(ranking["totals"]["total_ms"])
                # Phase 45-part1（见 ADR-237）：三榜条目缺 totalMs 的
                # 损坏榜单同样走 exportFailed、零写盘——条目总耗时既已
                # 成为榜单公开字段，缺失即视为损坏载体；正常 Service
                # 载体恒含该字段，故正常导出不受影响。
                for _entries in (
                    ranking["weakest_by_error_rate"],
                    ranking["slowest_by_avg_ms"],
                    ranking["most_practiced"],
                ):
                    for _entry in _entries:
                        _ = float(_entry["totalMs"])
            except (KeyError, TypeError, ValueError, OverflowError) as exc:
                raise _CharStatsFailure(
                    f"按日单字榜单损坏，无法导出：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                atomic_write_text(
                    Path(path), json.dumps(ranking, ensure_ascii=False, indent=2) + "\n"
                )
            except OSError as exc:
                raise _CharStatsFailure(
                    f"无法写入榜单文件：{GlobalExceptionHandler.handle(exc)}"
                )
            totals = ranking.get("totals", {})
            return {
                "path": path,
                "day": target_day,
                "top_n": top_n,
                "min_count": min_count,
                "distinct_chars": totals.get("distinct_chars", 0),
                "total_keystrokes": totals.get("total_keystrokes", 0),
            }

        self._dispatch(
            "exportDailyCharRanking",
            _task,
            self.charStatsDailyRankingExported.emit,
            self.charStatsDailyRankingExportFailed.emit,
        )

    def exportDailyDetail(self, path: str, days: int = 30) -> None:
        """把最近 days 天的按日明细导出为 JSON 文件（Phase 11-part2，见 ADR-163）。

        与 buildDailyTrend 同一区间算法（今天起往前 days 天）与
        Service.export_daily_detail 同一口径：文件内容即完整载体
        dict（kind=\"daily-detail\" / schema_version / 起止日 /
        entries），与 CLI daily-export --out 逐项一致，写盘格式为
        indent=2 的 JSON + 末尾换行。参数非法、写盘失败或无服务
        时发 exportFailed 信号、不抛异常，且不改库、不推进任何
        水位、不记回执——导出不是传输，同一区间可反复导出；
        无记录的区间导出空载体、发 exported，不是失败。
        """
        if not self._char_stats_service:
            self.charStatsDailyDetailExportFailed.emit(
                "字符统计服务不可用，无法导出按日明细"
            )
            return
        if not _valid_path(path) or not _valid_int(days, 1, 365):
            self.charStatsDailyDetailExportFailed.emit("导出按日明细参数非法")
            return
        service = self._char_stats_service

        def _task():
            if (
                isinstance(days, bool)
                or not isinstance(days, int)
                or not 1 <= days <= 365
            ):
                raise _CharStatsFailure(
                    f"按日明细天数非法：{days!r}（须为 1–365 的整数）"
                )
            try:
                end = date.today()
                start = end - timedelta(days=days - 1)
                start_day = start.isoformat()
                end_day = end.isoformat()
                payload = service.export_daily_detail(start_day, end_day)
            except (ValueError, TypeError) as exc:
                raise _CharStatsFailure(
                    f"按日明细参数非法：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                atomic_write_text(
                    Path(path), json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
                )
            except OSError as exc:
                raise _CharStatsFailure(
                    f"无法写入明细文件：{GlobalExceptionHandler.handle(exc)}"
                )
            return {
                "path": path,
                "days": days,
                "start_day": start_day,
                "end_day": end_day,
                "entry_count": len(payload.get("entries", [])),
            }

        self._dispatch(
            "exportDailyDetail",
            _task,
            self.charStatsDailyDetailExported.emit,
            self.charStatsDailyDetailExportFailed.emit,
        )

    def exportDailyDetailGuarded(
        self, path: str, days: int = 30, allow_overlap: bool = False
    ) -> None:
        """守卫导出最近 days 天的按日明细（Phase 12-part2，见 ADR-166）。

        与 exportDailyDetail 同一窗口算法（今天起往前 days 天）与
        同一载体口径，差别只在账本：先查本机账本，区间与已记区间
        重叠且未显式放行时发 blocked 信号、不写文件、不记账；
        放行或无重叠时写盘，写盘成功后才记账（空导出与无账本
        仓库恒不记账，只发 exported 且 recorded 为 False）。
        参数非法、写盘失败或无服务时发 guardedExportFailed 信号、
        不抛异常、不记账；只读导出 exportDailyDetail 一行未动。
        """
        if not self._char_stats_service:
            self.charStatsDailyDetailGuardedExportFailed.emit(
                "字符统计服务不可用，无法守卫导出按日明细"
            )
            return
        if (
            not _valid_path(path)
            or not _valid_int(days, 1, 365)
            or not _valid_bool(allow_overlap)
        ):
            self.charStatsDailyDetailGuardedExportFailed.emit("守卫导出参数非法")
            return
        service = self._char_stats_service

        def _task():
            if (
                isinstance(days, bool)
                or not isinstance(days, int)
                or not 1 <= days <= 365
            ):
                raise _CharStatsFailure(
                    f"按日明细天数非法：{days!r}（须为 1–365 的整数）"
                )
            try:
                end = date.today()
                start = end - timedelta(days=days - 1)
                start_day = start.isoformat()
                end_day = end.isoformat()
                payload = service.export_daily_detail(start_day, end_day)
            except (ValueError, TypeError) as exc:
                raise _CharStatsFailure(
                    f"按日明细参数非法：{GlobalExceptionHandler.handle(exc)}"
                )
            entries = payload.get("entries", [])
            if entries:
                ledger = service.list_daily_export_ledger()
                if ledger.get("ledger_supported"):
                    try:
                        stored = [
                            DailyExportLedgerEntry(
                                fingerprint=str(row["fingerprint"]),
                                start_day=str(row["start_day"]),
                                end_day=str(row["end_day"]),
                                row_count=int(row["row_count"]),
                                exported_at=str(row["exported_at"]),
                            )
                            for row in ledger.get("entries", [])
                        ]
                        overlapping = [
                            ledger_entry_to_dict(entry)
                            for entry in find_overlapping_ranges(
                                stored, start_day, end_day
                            )
                        ]
                    except (ValueError, TypeError, KeyError, OverflowError) as exc:
                        raise _CharStatsFailure(
                            f"按日明细账本损坏，无法守卫导出：{GlobalExceptionHandler.handle(exc)}"
                        )
                    if overlapping and not allow_overlap:
                        return (
                            "blocked",
                            {
                                "path": path,
                                "days": days,
                                "start_day": start_day,
                                "end_day": end_day,
                                "overlapping": overlapping,
                            },
                        )
            try:
                atomic_write_text(
                    Path(path), json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
                )
            except OSError as exc:
                raise _CharStatsFailure(
                    f"无法写入明细文件：{GlobalExceptionHandler.handle(exc)}"
                )
            recorded = False
            ledger_supported = False
            if entries:
                record = service.record_daily_export(start_day, end_day)
                recorded = bool(record.get("recorded"))
                ledger_supported = bool(record.get("ledger_supported"))
            else:
                ledger_supported = bool(
                    service.list_daily_export_ledger().get("ledger_supported")
                )
            return (
                "exported",
                {
                    "path": path,
                    "days": days,
                    "start_day": start_day,
                    "end_day": end_day,
                    "entry_count": len(entries),
                    "recorded": recorded,
                    "ledger_supported": ledger_supported,
                },
            )

        self._dispatch(
            "exportDailyDetailGuarded",
            _task,
            self._on_daily_detail_guarded_result,
            self.charStatsDailyDetailGuardedExportFailed.emit,
        )

    @Slot()
    def loadDailyExportLedger(self) -> None:
        """只读加载本机按日明细导出区间账本（Phase 13-part1，见 ADR-168）。

        直通 CharStatsService.list_daily_export_ledger：不 flush、
        不写库、不记账。无服务时发 failed；账本行损坏（缺字段 /
        类型非法）时发 failed，不发含糊的 loaded。账本不支持时
        仍发 loaded（ledger_supported 为 False、entries 为空），
        由 QML 展示“无账本能力”而非“暂无记录”。
        """
        if not self._char_stats_service:
            self.charStatsDailyExportLedgerFailed.emit(
                "字符统计服务不可用，无法查看导出区间账本"
            )
            return
        service = self._char_stats_service

        def _task():
            try:
                ledger = service.list_daily_export_ledger()
                entries = ledger.get("entries", [])
                for row in entries:
                    _ = (
                        str(row["fingerprint"]),
                        str(row["start_day"]),
                        str(row["end_day"]),
                        int(row["row_count"]),
                        str(row["exported_at"]),
                    )
            except (
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
                OverflowError,
            ) as exc:
                raise _CharStatsFailure(
                    f"导出区间账本损坏，无法查看：{GlobalExceptionHandler.handle(exc)}"
                )
            return ledger

        self._dispatch(
            "loadDailyExportLedger",
            _task,
            self.charStatsDailyExportLedgerLoaded.emit,
            self.charStatsDailyExportLedgerFailed.emit,
        )

    def exportDailyExportLedger(self, path: str) -> None:
        """把本机按日明细导出区间账本导出为 JSON 文件（Phase 15-part1，见 ADR-173）。

        与 loadDailyExportLedger 同一口径：直通
        CharStatsService.list_daily_export_ledger，文件内容即
        {"ledger_supported": bool, "entries": [...]}，entries 每行
        含完整指纹（与 CLI daily-export-ledger 同口径，QML 查看
        缺省只展示前 12 位、完整指纹另由账本卡开关切换）。
        只读：导出不 flush、不写库、不记账、不推进任何水位；
        无服务、账本行损坏或写盘失败时发 exportFailed 信号、
        不写盘、不发 exported，且不清空已展示的账本列表
        （导出失败走专用信号，不复用查看侧 Failed）。
        无账本能力的仓库仍导出成功：文件写 supported 为 False、
        entries 为空的诚实审计视图，调用方不得把空列表读成
        “无重叠导出”。
        """
        if not self._char_stats_service:
            self.charStatsDailyExportLedgerExportFailed.emit(
                "字符统计服务不可用，无法导出区间账本"
            )
            return
        if not _valid_path(path):
            self.charStatsDailyExportLedgerExportFailed.emit("导出账本参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                ledger = service.list_daily_export_ledger()
                entries = ledger.get("entries", [])
                for row in entries:
                    _ = (
                        str(row["fingerprint"]),
                        str(row["start_day"]),
                        str(row["end_day"]),
                        int(row["row_count"]),
                        str(row["exported_at"]),
                    )
            except (
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
                OverflowError,
            ) as exc:
                raise _CharStatsFailure(
                    f"导出区间账本损坏，无法导出：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                atomic_write_text(
                    Path(path), json.dumps(ledger, ensure_ascii=False, indent=2) + "\n"
                )
            except OSError as exc:
                raise _CharStatsFailure(
                    f"无法写入账本文件：{GlobalExceptionHandler.handle(exc)}"
                )
            return {
                "path": path,
                "entry_count": len(entries),
                "ledger_supported": bool(ledger.get("ledger_supported")),
            }

        self._dispatch(
            "exportDailyExportLedger",
            _task,
            self.charStatsDailyExportLedgerExported.emit,
            self.charStatsDailyExportLedgerExportFailed.emit,
        )

    @Slot()
    def loadDailyImportReceipts(self) -> None:
        """只读加载本机按日明细导入回执（Phase 16-part1，见 ADR-175）。

        直通 CharStatsService.list_daily_import_receipts：不 flush、
        不写库、不记账。无服务时发 failed；回执行损坏（缺字段 /
        类型非法）时发 failed，不发含糊的 loaded。回执不支持时
        仍发 loaded（receipt_supported 为 False、entries 为空），
        由 QML 展示“无回执能力”而非“未导入过”。
        """
        if not self._char_stats_service:
            self.charStatsDailyImportReceiptsFailed.emit(
                "字符统计服务不可用，无法查看导入回执"
            )
            return
        service = self._char_stats_service

        def _task():
            try:
                receipts = service.list_daily_import_receipts()
                entries = receipts.get("entries", [])
                for row in entries:
                    _ = (
                        str(row["fingerprint"]),
                        str(row["imported_at"]),
                        int(row["row_count"]),
                    )
            except (
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
                OverflowError,
            ) as exc:
                raise _CharStatsFailure(
                    f"导入回执损坏，无法查看：{GlobalExceptionHandler.handle(exc)}"
                )
            return receipts

        self._dispatch(
            "loadDailyImportReceipts",
            _task,
            self.charStatsDailyImportReceiptsLoaded.emit,
            self.charStatsDailyImportReceiptsFailed.emit,
        )

    def exportDailyImportReceipts(self, path: str) -> None:
        """把本机按日明细导入回执导出为 JSON 文件（Phase 17-part1，见 ADR-177）。

        与 loadDailyImportReceipts 同一口径：直通
        CharStatsService.list_daily_import_receipts，文件内容即
        {"receipt_supported": bool, "entries": [...]}，entries 每行
        含完整指纹（与查看同口径，QML 查看缺省只展示前 12 位、
        完整指纹另由回执卡开关切换）。
        只读：导出不 flush、不写库、不记账、不推进任何水位；
        无服务、回执行损坏或写盘失败时发 exportFailed 信号、
        不写盘、不发 exported，且不清空已展示的回执列表
        （导出失败走专用信号，不复用查看侧 Failed）。
        无回执能力的仓库仍导出成功：文件写 supported 为 False、
        entries 为空的诚实审计视图，调用方不得把空列表读成
        “未导入过”。导出文件本身不是新的回执，不参与导入判定。
        """
        if not self._char_stats_service:
            self.charStatsDailyImportReceiptsExportFailed.emit(
                "字符统计服务不可用，无法导出导入回执"
            )
            return
        if not _valid_path(path):
            self.charStatsDailyImportReceiptsExportFailed.emit("导出回执参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                receipts = service.list_daily_import_receipts()
                entries = receipts.get("entries", [])
                for row in entries:
                    _ = (
                        str(row["fingerprint"]),
                        str(row["imported_at"]),
                        int(row["row_count"]),
                    )
            except (
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
                OverflowError,
            ) as exc:
                raise _CharStatsFailure(
                    f"导入回执损坏，无法导出：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                atomic_write_text(
                    Path(path),
                    json.dumps(receipts, ensure_ascii=False, indent=2) + "\n",
                )
            except OSError as exc:
                raise _CharStatsFailure(
                    f"无法写入回执文件：{GlobalExceptionHandler.handle(exc)}"
                )
            return {
                "path": path,
                "entry_count": len(entries),
                "receipt_supported": bool(receipts.get("receipt_supported")),
            }

        self._dispatch(
            "exportDailyImportReceipts",
            _task,
            self.charStatsDailyImportReceiptsExported.emit,
            self.charStatsDailyImportReceiptsExportFailed.emit,
        )

    def previewDailyDetailImport(self, path: str) -> None:
        """干跑按日明细导入：只算加法合并报告，不写盘（Phase 11-part2，见 ADR-163）。

        直通 CharStatsService.preview_daily_import：读文件失败、
        非法载体（服务层整包校验）或无服务时发 failed 且零写盘；
        成功发 previewed 信号，带预览报告（imported / new /
        merged / changed / already_imported / changed_rows）与
        path，供 QML 确认对话框展示。预览不记回执，重复预览
        同一文件不会被回执挡住；已导入过的文件预览时
        already_imported 为真、changed 为 0，QML 不应再弹确认
        对话框（真实导入将是 no-op）。
        """
        if not self._char_stats_service:
            self.charStatsDailyDetailFailed.emit(
                "字符统计服务不可用，无法预览按日明细导入"
            )
            return
        if not _valid_path(path):
            self.charStatsDailyDetailFailed.emit("预览导入参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                raw = bounded_json_loads(
                    read_text_limited(Path(path), MAX_LOCAL_JSON_BYTES)
                )
            except (OSError, json.JSONDecodeError) as exc:
                raise _CharStatsFailure(
                    f"无法读取按日明细文件：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                preview = service.preview_daily_import(raw)
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"按日明细校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return {**preview, "path": path}

        self._dispatch(
            "previewDailyDetailImport",
            _task,
            self.charStatsDailyDetailImportPreviewed.emit,
            self.charStatsDailyDetailFailed.emit,
        )

    def importDailyDetail(self, path: str) -> None:
        """从文件导入按日明细并加法合并（Phase 11-part2，见 ADR-163）。

        直通 CharStatsService.import_daily_detail：先整包校验、再
        flush、查回执、原子写库 + 记回执。读文件失败、非法载体
        或无服务时发 failed 且零写盘；已导入过的文件整包拒绝
        写入、发 imported 信号且 already_imported 为真、
        applied_rows 为 0（成功的 no-op，不是失败）。调用方
        必须先经 previewDailyDetailImport 确认——加法合并没有
        减法逆操作，导错文件无法靠“再导一次”撤销；导错后的
        补救是恢复卡：导入前先导出本机明细作备份，再用按日明细
        恢复把该区间写回备份值（见 ADR-184）。
        """
        if not self._char_stats_service:
            self.charStatsDailyDetailFailed.emit("字符统计服务不可用，无法导入按日明细")
            return
        if not _valid_path(path):
            self.charStatsDailyDetailFailed.emit("导入按日明细参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                raw = bounded_json_loads(
                    read_text_limited(Path(path), MAX_LOCAL_JSON_BYTES)
                )
            except (OSError, json.JSONDecodeError) as exc:
                raise _CharStatsFailure(
                    f"无法读取按日明细文件：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                report = service.import_daily_detail(raw)
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"按日明细校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return {**report, "path": path}

        self._dispatch(
            "importDailyDetail",
            _task,
            self.charStatsDailyDetailImported.emit,
            self.charStatsDailyDetailFailed.emit,
        )

    def previewDailyDetailRestore(self, path: str) -> None:
        """干跑按日明细恢复：只算载体声明区间与本机现有行数，不写盘
        （Phase 21-part1，见 ADR-184）。

        直通 CharStatsService.preview_daily_restore：读文件失败、
        非法载体（服务层整包校验）或无服务时发 failed 且零写盘；
        成功发 restorePreviewed 信号，带区间（start_day /
        end_day）、载体行数（incoming）与本机现有行数（existing）
        与 path，供 QML 确认对话框展示。预览不写库、不动回执
        与账本；无日仓能力时 preview 仍发信号但 daily_repository
        为 False，QML 不应弹确认对话框。
        """
        if not self._char_stats_service:
            self.charStatsDailyDetailRestoreFailed.emit(
                "字符统计服务不可用，无法预览按日明细恢复"
            )
            return
        if not _valid_path(path):
            self.charStatsDailyDetailRestoreFailed.emit("预览恢复参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                raw = bounded_json_loads(
                    read_text_limited(Path(path), MAX_LOCAL_JSON_BYTES)
                )
            except (OSError, json.JSONDecodeError) as exc:
                raise _CharStatsFailure(
                    f"无法读取按日明细文件：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                preview = service.preview_daily_restore(raw)
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"按日明细校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return {**preview, "path": path}

        self._dispatch(
            "previewDailyDetailRestore",
            _task,
            self.charStatsDailyDetailRestorePreviewed.emit,
            self.charStatsDailyDetailRestoreFailed.emit,
        )

    def restoreDailyDetail(self, path: str) -> None:
        """从文件恢复按日明细并原子替换其声明区间的日行
        （Phase 21-part1，见 ADR-184）。

        直通 CharStatsService.restore_daily_detail：先整包校验、再
        flush、仓库同一事务删旧行 + 写载体行。读文件失败、非法
        载体、无服务或仓库无区间恢复能力时发 failed 且零写盘；
        回执与账本一律不动。调用方必须先经
        previewDailyDetailRestore 确认——替换会删掉区间内载体里
        没有的本机行，确认对话框必须明示该区间与行数。
        """
        if not self._char_stats_service:
            self.charStatsDailyDetailRestoreFailed.emit(
                "字符统计服务不可用，无法恢复按日明细"
            )
            return
        if not _valid_path(path):
            self.charStatsDailyDetailRestoreFailed.emit("恢复按日明细参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                raw = bounded_json_loads(
                    read_text_limited(Path(path), MAX_LOCAL_JSON_BYTES)
                )
            except (OSError, json.JSONDecodeError) as exc:
                raise _CharStatsFailure(
                    f"无法读取按日明细文件：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                report = service.restore_daily_detail(raw)
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"按日明细校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return {**report, "path": path}

        self._dispatch(
            "restoreDailyDetail",
            _task,
            self.charStatsDailyDetailRestored.emit,
            self.charStatsDailyDetailRestoreFailed.emit,
        )

    def previewDailyDetailDelete(self, start_day: str, end_day: str) -> None:
        """干跑按日明细区间删除：只算区间内本机现有行数，不写盘
        （Phase 24-part2，见 ADR-191）。

        直通 CharStatsService.preview_daily_delete：区间非法
        （服务层 check_day_range 校验）或无服务时发 failed 且零写
        盘；成功发 deletePreviewed 信号，带区间（start_day /
        end_day）、区间内现有行数（existing_rows）与有记录的天
        （days_with_rows），供 QML 确认对话框展示。预览不 flush、
        不写库、不动回执与账本；无日仓能力时 preview 仍发信号
        但 daily_repository 为 False，QML 不应弹确认对话框。
        注意：预览不 flush，故会话内未落库的当日行不在计数内，
        真实删除先 flush 再计数，删除报告的行数才是权威值。
        """
        if not self._char_stats_service:
            self.charStatsDailyDetailDeleteFailed.emit(
                "字符统计服务不可用，无法预览按日明细删除"
            )
            return
        if not _valid_day_range(start_day, end_day):
            self.charStatsDailyDetailDeleteFailed.emit("预览删除参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                preview = service.preview_daily_delete(start_day, end_day)
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"按日明细删除校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return preview

        self._dispatch(
            "previewDailyDetailDelete",
            _task,
            self.charStatsDailyDetailDeletePreviewed.emit,
            self.charStatsDailyDetailDeleteFailed.emit,
        )

    def deleteDailyDetail(self, start_day: str, end_day: str) -> None:
        """原子删除 [start_day, end_day] 闭区间的按日明细日行
        （Phase 24-part2，见 ADR-191）。

        直通 CharStatsService.delete_daily_detail_range：先校验
        区间、再确认日仓与 replace 能力（缺失即 ValueError、零写
        盘），然后 flush、经仓库 replace_daily_range([], start,
        end) 在同一事务内删区间旧行。区间非法、无服务或仓库无
        区间删除能力时发 failed 且零写盘；回执与账本一律不动。
        调用方必须先经 previewDailyDetailDelete 确认——删除只改
        日行、删后重导同一文件仍被回执挡住，且区间内行删后只能
        靠事先导出的备份经恢复卡写回，确认对话框必须明示该区间
        与行数并提示先备份。
        """
        if not self._char_stats_service:
            self.charStatsDailyDetailDeleteFailed.emit(
                "字符统计服务不可用，无法删除按日明细"
            )
            return
        if not _valid_day_range(start_day, end_day):
            self.charStatsDailyDetailDeleteFailed.emit("删除按日明细参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                report = service.delete_daily_detail_range(start_day, end_day)
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"按日明细删除校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return report

        self._dispatch(
            "deleteDailyDetail",
            _task,
            self.charStatsDailyDetailDeleted.emit,
            self.charStatsDailyDetailDeleteFailed.emit,
        )

    def loadDailyRangeSummary(self, start_day: str, end_day: str) -> None:
        """只读查看 [start_day, end_day] 闭区间的按日明细区间汇总
        （Phase 25-part2，见 ADR-194）。

        直通 CharStatsService.daily_range_summary：先 flush 再读
        日表（与 daily_totals 同款理由——会话内未落库的当日击键
        也必须计入本区间汇总），只读聚合，不写库、不改快照、
        不改合并语义、不记账、不记回执。无服务或区间非法
        （服务层 check_day_range 校验）时发 failed；日仓缺失时
        Service 退化为该区间的零汇总，仍发 loaded，调用方不得
        把零汇总读成“无日仓”。汇总口径与 CLI daily-summary
        （ADR-193）逐项一致。
        """
        if not self._char_stats_service:
            self.charStatsDailyRangeSummaryFailed.emit(
                "字符统计服务不可用，无法查看区间汇总"
            )
            return
        if not _valid_day_range(start_day, end_day):
            self.charStatsDailyRangeSummaryFailed.emit("区间汇总参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                summary = service.daily_range_summary(start_day, end_day)
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"区间汇总校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return summary

        self._dispatch(
            "loadDailyRangeSummary",
            _task,
            self.charStatsDailyRangeSummaryLoaded.emit,
            self.charStatsDailyRangeSummaryFailed.emit,
        )

    def exportDailyRangeSummary(self, start_day: str, end_day: str, path: str) -> None:
        """把 [start_day, end_day] 闭区间的按日明细区间汇总导出为
        JSON 文件（Phase 26-part1，见 ADR-196）。

        与 loadDailyRangeSummary 同一口径：直通
        CharStatsService.daily_range_summary（先 flush 再读日表，
        故导出文件与刚查看的汇总同为当前权威值，不是上次查看
        的缓存 payload；不复用已展示 payload，避免会话内新击键
        落库后导出旧值）。文件内容即汇总 dict（与 CLI
        daily-summary --out 逐项一致），只读：导出不写库、不记账、
        不记回执、不推进任何水位；无服务、区间非法或写盘失败时
        发 exportFailed 信号、不写盘、不发 exported，且不清空已
        展示的汇总（导出失败走专用信号，不复用查看侧 Failed）。
        无日仓时 Service 退化为零汇总，仍导出成功。
        """
        if not self._char_stats_service:
            self.charStatsDailyRangeSummaryExportFailed.emit(
                "字符统计服务不可用，无法导出区间汇总"
            )
            return
        if not _valid_day_range(start_day, end_day) or not _valid_path(path):
            self.charStatsDailyRangeSummaryExportFailed.emit("导出区间汇总参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                summary = service.daily_range_summary(start_day, end_day)
                _ = (
                    str(summary["start_day"]),
                    str(summary["end_day"]),
                    int(summary["days_in_range"]),
                    int(summary["days_with_records"]),
                    int(summary["days_without_records"]),
                    int(summary["distinct_chars"]),
                    int(summary["total_keystrokes"]),
                    int(summary["total_errors"]),
                    float(summary["error_rate"]),
                    float(summary["avg_ms"]),
                    float(summary["total_ms"]),
                )
            except ValueError as exc:
                raise _CharStatsFailure(
                    f"区间汇总校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            except (TypeError, KeyError, AttributeError) as exc:
                raise _CharStatsFailure(
                    f"区间汇总损坏，无法导出：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                atomic_write_text(
                    Path(path), json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
                )
            except OSError as exc:
                raise _CharStatsFailure(
                    f"无法写入区间汇总文件：{GlobalExceptionHandler.handle(exc)}"
                )
            return {
                "path": path,
                "start_day": summary["start_day"],
                "end_day": summary["end_day"],
            }

        self._dispatch(
            "exportDailyRangeSummary",
            _task,
            self.charStatsDailyRangeSummaryExported.emit,
            self.charStatsDailyRangeSummaryExportFailed.emit,
        )

    def loadDailyRangeRanking(
        self,
        start_day: str,
        end_day: str,
        top_n: int = 10,
        min_count: int = 5,
    ) -> None:
        """只读查看 [start_day, end_day] 闭区间的按日明细区间单字榜单
        （Phase 27-part2，见 ADR-199）。

        直通 CharStatsService.daily_range_ranking：先 flush 再读
        日表（与 daily_range_summary 同款理由——会话内未落库的
        当日击键也必须计入本区间榜单），只读聚合，不写库、不改
        快照、不改合并语义、不记账、不记回执。无服务或区间 /
        top_n / min_count 非法时发 failed；日仓缺失时 Service
        退化为该区间的空榜结构，仍发 loaded，调用方不得把空榜
        读成“无日仓”。榜单口径与 CLI daily-range-ranking
        （ADR-198）逐项一致：同一字跨日加法聚合后按三榜 +
        分桶出榜，条目不含单日极值。
        """
        if not self._char_stats_service:
            self.charStatsDailyRangeRankingFailed.emit(
                "字符统计服务不可用，无法查看区间单字榜单"
            )
            return
        if (
            not _valid_day_range(start_day, end_day)
            or not _valid_int(top_n, 1, MAX_QT_INT)
            or not _valid_int(min_count, 1, MAX_QT_INT)
        ):
            self.charStatsDailyRangeRankingFailed.emit("区间榜单参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                ranking = service.daily_range_ranking(
                    start_day, end_day, top_n=top_n, min_count=min_count
                )
            except (ValueError, TypeError) as exc:
                raise _CharStatsFailure(
                    f"区间单字榜单校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return ranking

        self._dispatch(
            "loadDailyRangeRanking",
            _task,
            self.charStatsDailyRangeRankingLoaded.emit,
            self.charStatsDailyRangeRankingFailed.emit,
        )

    def exportDailyRangeRanking(
        self,
        start_day: str,
        end_day: str,
        path: str,
        top_n: int = 10,
        min_count: int = 5,
    ) -> None:
        """把 [start_day, end_day] 闭区间的按日明细区间单字榜单导出为
        JSON 文件（Phase 27-part2，见 ADR-199）。

        与 loadDailyRangeRanking 同一口径：直通
        CharStatsService.daily_range_ranking（先 flush 再读日表，
        故导出文件与刚查看的榜单同为当前权威值，不是上次查看
        的缓存 payload；不复用已展示 payload，避免会话内新击键
        落库后导出旧值）。文件内容即完整榜单 dict（与 CLI
        daily-range-ranking --out 逐项一致），只读：导出不写库、
        不记账、不记回执、不推进任何水位；无服务、区间 / top_n /
        min_count 非法或写盘失败时发 exportFailed 信号、不写盘、
        不发 exported，且不清空已展示的榜单（导出失败走专用
        信号，不复用查看侧 Failed）。无日仓时 Service 退化为空榜，
        仍导出成功。
        """
        if not self._char_stats_service:
            self.charStatsDailyRangeRankingExportFailed.emit(
                "字符统计服务不可用，无法导出区间单字榜单"
            )
            return
        if (
            not _valid_day_range(start_day, end_day)
            or not _valid_path(path)
            or not _valid_int(top_n, 1, MAX_QT_INT)
            or not _valid_int(min_count, 1, MAX_QT_INT)
        ):
            self.charStatsDailyRangeRankingExportFailed.emit("导出区间榜单参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                ranking = service.daily_range_ranking(
                    start_day, end_day, top_n=top_n, min_count=min_count
                )
                totals = ranking["totals"]
                _ = (
                    str(ranking["start_day"]),
                    str(ranking["end_day"]),
                    int(totals["distinct_chars"]),
                    int(totals["total_keystrokes"]),
                    # Phase 40-part1（见 ADR-227）：榜单 totals 缺 total_ms
                    # 的损坏榜单走 exportFailed、零写盘，与区间汇总同款。
                    float(totals["total_ms"]),
                    list(ranking["weakest_by_error_rate"]),
                    list(ranking["slowest_by_avg_ms"]),
                    list(ranking["most_practiced"]),
                    dict(ranking["error_rate_buckets"]),
                )
                # Phase 43-part1（见 ADR-233）：三榜条目缺 totalMs 的
                # 损坏榜单同样走 exportFailed、零写盘——条目总耗时既已
                # 成为榜单公开字段，缺失即视为损坏载体，不静默导出
                # 旧口径条目；正常 Service 载体恒含该字段，故正常
                # 导出不受影响。
                for _entries in (
                    ranking["weakest_by_error_rate"],
                    ranking["slowest_by_avg_ms"],
                    ranking["most_practiced"],
                ):
                    for _entry in _entries:
                        _ = float(_entry["totalMs"])
            except (ValueError, TypeError, OverflowError) as exc:
                raise _CharStatsFailure(
                    f"区间单字榜单校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            except (KeyError, AttributeError) as exc:
                raise _CharStatsFailure(
                    f"区间单字榜单损坏，无法导出：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                atomic_write_text(
                    Path(path), json.dumps(ranking, ensure_ascii=False, indent=2) + "\n"
                )
            except OSError as exc:
                raise _CharStatsFailure(
                    f"无法写入区间单字榜单文件：{GlobalExceptionHandler.handle(exc)}"
                )
            return {
                "path": path,
                "start_day": ranking["start_day"],
                "end_day": ranking["end_day"],
                "top_n": top_n,
                "min_count": min_count,
                "distinct_chars": totals["distinct_chars"],
                "total_keystrokes": totals["total_keystrokes"],
            }

        self._dispatch(
            "exportDailyRangeRanking",
            _task,
            self.charStatsDailyRangeRankingExported.emit,
            self.charStatsDailyRangeRankingExportFailed.emit,
        )

    def loadDailyRangeComparison(
        self,
        base_start_day: str,
        base_end_day: str,
        compare_start_day: str,
        compare_end_day: str,
        top_n: int = 10,
        min_count: int = 5,
    ) -> None:
        """只读查看基准区间与对比区间的按日明细双区间对比
        （Phase 28-part2，见 ADR-202）。

        直通 CharStatsService.daily_range_comparison：先 flush 再读
        日表（与 daily_range_summary 同款理由——会话内未落库的
        当日击键也必须计入对比），只读聚合，不写库、不改
        快照、不改合并语义、不记账、不记回执。无服务或任一
        区间 / top_n / min_count 非法时发 failed；日仓缺失时
        Service 退化为两区间的空对比结构，仍发 loaded，调用方
        不得把空对比读成“无日仓”。对比口径与 CLI
        daily-range-comparison（ADR-201）逐项一致：两区间汇总
        同口径、totals_delta 为 compare − base、变化榜只收两
        区间均达标且错误率有变化的字。
        """
        if not self._char_stats_service:
            self.charStatsDailyRangeComparisonFailed.emit(
                "字符统计服务不可用，无法查看区间对比"
            )
            return
        if (
            not _valid_day_range(base_start_day, base_end_day)
            or not _valid_day_range(compare_start_day, compare_end_day)
            or not _valid_int(top_n, 1, MAX_QT_INT)
            or not _valid_int(min_count, 1, MAX_QT_INT)
        ):
            self.charStatsDailyRangeComparisonFailed.emit("区间对比参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                comparison = service.daily_range_comparison(
                    base_start_day,
                    base_end_day,
                    compare_start_day,
                    compare_end_day,
                    top_n=top_n,
                    min_count=min_count,
                )
            except (ValueError, TypeError) as exc:
                raise _CharStatsFailure(
                    f"区间对比校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return comparison

        self._dispatch(
            "loadDailyRangeComparison",
            _task,
            self.charStatsDailyRangeComparisonLoaded.emit,
            self.charStatsDailyRangeComparisonFailed.emit,
        )

    def exportDailyRangeComparison(
        self,
        base_start_day: str,
        base_end_day: str,
        compare_start_day: str,
        compare_end_day: str,
        path: str,
        top_n: int = 10,
        min_count: int = 5,
    ) -> None:
        """把基准区间与对比区间的按日明细双区间对比导出为
        JSON 文件（Phase 28-part2，见 ADR-202）。

        与 loadDailyRangeComparison 同一口径：直通
        CharStatsService.daily_range_comparison（先 flush 再读日表，
        故导出文件与刚查看的对比同为当前权威值，不是上次查看
        的缓存 payload；不复用已展示 payload，避免会话内新击键
        落库后导出旧值）。文件内容即完整对比 dict（与 CLI
        daily-range-comparison --out 逐项一致），只读：导出不写库、
        不记账、不记回执、不推进任何水位；无服务、任一区间 /
        top_n / min_count 非法或写盘失败时发 exportFailed 信号、
        不写盘、不发 exported，且不清空已展示的对比（导出失败走
        专用信号，不复用查看侧 Failed）。无日仓时 Service 退化为
        空对比，仍导出成功。
        """
        if not self._char_stats_service:
            self.charStatsDailyRangeComparisonExportFailed.emit(
                "字符统计服务不可用，无法导出区间对比"
            )
            return
        if (
            not _valid_day_range(base_start_day, base_end_day)
            or not _valid_day_range(compare_start_day, compare_end_day)
            or not _valid_path(path)
            or not _valid_int(top_n, 1, MAX_QT_INT)
            or not _valid_int(min_count, 1, MAX_QT_INT)
        ):
            self.charStatsDailyRangeComparisonExportFailed.emit("导出区间对比参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                comparison = service.daily_range_comparison(
                    base_start_day,
                    base_end_day,
                    compare_start_day,
                    compare_end_day,
                    top_n=top_n,
                    min_count=min_count,
                )
                base = comparison["base"]
                compare = comparison["compare"]
                _ = (
                    str(base["start_day"]),
                    str(base["end_day"]),
                    str(compare["start_day"]),
                    str(compare["end_day"]),
                    int(base["total_keystrokes"]),
                    int(compare["total_keystrokes"]),
                    dict(comparison["totals_delta"]),
                    # Phase 40-part1（见 ADR-227）：对比 totals_delta 缺
                    # total_ms 的损坏对比走 exportFailed、零写盘。
                    float(comparison["totals_delta"]["total_ms"]),
                    list(comparison["most_improved"]),
                    list(comparison["most_worsened"]),
                    # Phase 44-part1（见 ADR-235）：两榜条目缺
                    # baseTotalMs / compareTotalMs 的损坏对比走
                    # exportFailed、零写盘，与 totals total_ms 同款。
                    tuple(float(e["baseTotalMs"]) for e in comparison["most_improved"]),
                    tuple(
                        float(e["compareTotalMs"]) for e in comparison["most_improved"]
                    ),
                    tuple(float(e["baseTotalMs"]) for e in comparison["most_worsened"]),
                    tuple(
                        float(e["compareTotalMs"]) for e in comparison["most_worsened"]
                    ),
                )
            except (ValueError, TypeError, OverflowError) as exc:
                raise _CharStatsFailure(
                    f"区间对比校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            except (KeyError, AttributeError) as exc:
                raise _CharStatsFailure(
                    f"区间对比损坏，无法导出：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                atomic_write_text(
                    Path(path),
                    json.dumps(comparison, ensure_ascii=False, indent=2) + "\n",
                )
            except OSError as exc:
                raise _CharStatsFailure(
                    f"无法写入区间对比文件：{GlobalExceptionHandler.handle(exc)}"
                )
            return {
                "path": path,
                "base_start_day": base["start_day"],
                "base_end_day": base["end_day"],
                "compare_start_day": compare["start_day"],
                "compare_end_day": compare["end_day"],
                "top_n": top_n,
                "min_count": min_count,
                "total_keystrokes_delta": comparison["totals_delta"][
                    "total_keystrokes"
                ],
            }

        self._dispatch(
            "exportDailyRangeComparison",
            _task,
            self.charStatsDailyRangeComparisonExported.emit,
            self.charStatsDailyRangeComparisonExportFailed.emit,
        )

    def loadDailyCharHistory(
        self,
        char: str,
        start_day: str,
        end_day: str,
    ) -> None:
        """只读查看某字在 [start_day, end_day] 的逐日轨迹
        （Phase 29-part2，见 ADR-205）。

        直通 CharStatsService.daily_char_history：先 flush 再读
        日表（与 daily_range_summary 同款理由——会话内未落库的
        当日击键也必须计入本字轨迹），只读聚合，不写库、不改
        快照、不改合并语义、不记账、不记回执。无服务或 char
        非单字 / 区间非法时发 failed；日仓缺失时 Service 退化
        为该字该区间的空轨迹（series 全为占位行、totals 全 0、
        首末记录日为 None），仍发 loaded，调用方不得把空轨迹
        读成“无日仓”。轨迹口径与 CLI daily-char-history
        （ADR-204）逐项一致：同日多行加法聚合、按自然日历逐
        日展开含无记录占位天、区间聚合不受 min_count 门槛影响。
        """
        if not self._char_stats_service:
            self.charStatsDailyCharHistoryFailed.emit(
                "字符统计服务不可用，无法查看单字历史轨迹"
            )
            return
        if not (isinstance(char, str) and len(char) == 1) or not _valid_day_range(
            start_day, end_day
        ):
            self.charStatsDailyCharHistoryFailed.emit("单字历史参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                history = service.daily_char_history(
                    char,
                    start_day,
                    end_day,
                )
            except (ValueError, TypeError) as exc:
                raise _CharStatsFailure(
                    f"单字轨迹校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            return history

        self._dispatch(
            "loadDailyCharHistory",
            _task,
            self.charStatsDailyCharHistoryLoaded.emit,
            self.charStatsDailyCharHistoryFailed.emit,
        )

    def exportDailyCharHistory(
        self,
        char: str,
        start_day: str,
        end_day: str,
        path: str,
    ) -> None:
        """把某字在 [start_day, end_day] 的逐日轨迹导出为
        JSON 文件（Phase 29-part2，见 ADR-205）。

        与 loadDailyCharHistory 同一口径：直通
        CharStatsService.daily_char_history（先 flush 再读日表，
        故导出文件与刚查看的轨迹同为当前权威值，不是上次查看
        的缓存 payload；不复用已展示 payload，避免会话内新击键
        落库后导出旧值）。文件内容即完整轨迹 dict（与 CLI
        daily-char-history --out 逐项一致），只读：导出不写库、
        不记账、不记回执、不推进任何水位；无服务、char 非单字
        / 区间非法或写盘失败时发 exportFailed 信号、不写盘、
        不发 exported，且不清空已展示的轨迹（导出失败走专用
        信号，不复用查看侧 Failed）。无日仓时 Service 退化为
        空轨迹，仍导出成功。
        """
        if not self._char_stats_service:
            self.charStatsDailyCharHistoryExportFailed.emit(
                "字符统计服务不可用，无法导出单字历史轨迹"
            )
            return
        if (
            not (isinstance(char, str) and len(char) == 1)
            or not _valid_day_range(start_day, end_day)
            or not _valid_path(path)
        ):
            self.charStatsDailyCharHistoryExportFailed.emit("导出单字历史参数非法")
            return
        service = self._char_stats_service

        def _task():
            try:
                history = service.daily_char_history(
                    char,
                    start_day,
                    end_day,
                )
                _ = (
                    str(history["char"]),
                    str(history["start_day"]),
                    str(history["end_day"]),
                    int(history["days_in_range"]),
                    list(history["series"]),
                    dict(history["totals"]),
                )
            except (ValueError, TypeError, OverflowError) as exc:
                raise _CharStatsFailure(
                    f"单字轨迹校验失败：{GlobalExceptionHandler.handle(exc)}"
                )
            except (KeyError, AttributeError) as exc:
                raise _CharStatsFailure(
                    f"单字轨迹损坏，无法导出：{GlobalExceptionHandler.handle(exc)}"
                )
            try:
                atomic_write_text(
                    Path(path), json.dumps(history, ensure_ascii=False, indent=2) + "\n"
                )
            except OSError as exc:
                raise _CharStatsFailure(
                    f"无法写入单字轨迹文件：{GlobalExceptionHandler.handle(exc)}"
                )
            return {
                "path": path,
                "char": history["char"],
                "start_day": history["start_day"],
                "end_day": history["end_day"],
                "days_in_range": history["days_in_range"],
                "days_with_records": history["days_with_records"],
                "total_keystrokes": history["totals"]["total_keystrokes"],
            }

        self._dispatch(
            "exportDailyCharHistory",
            _task,
            self.charStatsDailyCharHistoryExported.emit,
            self.charStatsDailyCharHistoryExportFailed.emit,
        )
