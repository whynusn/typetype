"""OTA 更新检查后台 Worker（ADR-014）。

在后台线程执行 ``UpdateChecker.check_for_update()``，避免阻塞 UI。
- 手动检查（``force=True``）：总是执行，错误抛给 UI。
- 自动检查（``force=False``）：受 ``check_interval_hours`` 节流，
  失败仅 log_warning，不抛给 UI（静默）。
- 节流时间戳存内存（类级共享，跨 worker 实例）；启动时内存为空，
  因此每次启动都会执行一次自动检查（满足"启动时检查一次"）。
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal

from ..application.exception_handler import GlobalExceptionHandler
from ..utils.logger import log_info, log_warning
from ..utils.safe_numbers import clamp_integral, is_valid_identity_text
from .base_worker import BaseWorker

if TYPE_CHECKING:
    from ..models.dto.update_info import UpdateInfo

# ADR-723：间隔界限与 runtime_config 同口径（≤0 / 非法回 24，
# 上限 24*366）；版本是身份（≤128 整串拒绝不截断，与
# update_adapter ADR-715 同界）。
_MAX_INTERVAL_HOURS = 24 * 366
_MAX_VERSION_CHARS = 128


class UpdateWorkerSignals(QObject):
    """UpdateWorker 专用信号。

    checkFinished(available, version, error_message)：检查完成。
    - 有新版：available=True，version=新版本号
    - 无新版：available=False，version=""，error=""
    - 失败：available=False，error=错误消息（自动检查时为空串，静默）
    """

    checkFinished = Signal(bool, str, str)
    infoReady = Signal(object)
    finished = Signal()


class UpdateWorker(BaseWorker):
    """后台执行更新检查的 Worker。"""

    # 内存节流时间戳（monotonic 秒，类级共享，跨实例生效）。
    # 不持久化：每次启动从 0 开始，保证启动时自动检查一次。
    last_check_at = 0.0

    def __init__(
        self,
        update_checker,
        check_interval_hours: int = 24,
        force: bool = False,
    ) -> None:
        self._update_checker = update_checker
        # ADR-723：间隔只认真 int / 整数值 float 并钳界——"5" /
        # True / 2.5 / NaN / inf / 容器不再强转或裸崩，巨数钳上限。
        interval = clamp_integral(check_interval_hours, 1, _MAX_INTERVAL_HOURS, 24)
        # clamp 把 ≤0 钳到 1；config 口径 ≤0 回默认 24，在此纠正：
        # 只有真整数值且 ≤0 才回 24（非法已由 default 回 24）。
        if isinstance(check_interval_hours, (int, float)) and not isinstance(
            check_interval_hours, bool
        ):
            if check_interval_hours <= 0:
                interval = 24
        self._check_interval_hours = interval
        # ADR-723：force 只认真 True——"false" 不绕节流、不暴露错误。
        self._force = force is True
        super().__init__(task=self._check, error_prefix="检查更新失败")
        # BaseWorker.__init__ 会覆盖 signals，必须在 super 之后重建
        self.signals = UpdateWorkerSignals()

    def run(self) -> None:
        """执行检查并发射 checkFinished。失败不经过 BaseWorker 的 failed 信号。"""
        try:
            info = self._task()
            if info is None:
                self.signals.checkFinished.emit(False, "", "")
            else:
                # ADR-723：version 身份校验在发信号前（_check 已验，
                # 此处防御 _task 被替换的直达面）——非 str / 超长
                # 整串拒绝走失败，十万字不回显、不发 infoReady。
                version = getattr(info, "version", None)
                if not is_valid_identity_text(version, _MAX_VERSION_CHARS):
                    raise TypeError("update info version is invalid")
                self.signals.infoReady.emit(info)
                self.signals.checkFinished.emit(True, version, "")
        except Exception as e:
            msg = GlobalExceptionHandler.handle(e)
            log_warning(f"[UpdateWorker] 检查更新失败: {msg}")
            # 手动检查把错误抛给 UI；自动检查静默（error 传空串）。
            # ADR-632：异常消息为空时兜底——空 error 与“无新版”同形，
            # QML 会误显「已是最新版本」。
            self.signals.checkFinished.emit(
                False, "", (msg or "检查更新失败") if self._force else ""
            )
        finally:
            self.signals.finished.emit()

    def _check(self) -> "UpdateInfo | None":
        """节流判定 + 调用 UpdateChecker。"""
        now = time.monotonic()
        if not self._force:
            # ADR-723：节流戳被毒化（NaN / 容器 / 未来巨数）时按
            # 未检查处理，不让比较恒假永久跳过或裸崩。
            last = UpdateWorker.last_check_at
            if not isinstance(last, (int, float)) or isinstance(last, bool):
                last = 0.0
            elapsed = now - last
            if elapsed != elapsed or elapsed < 0:  # NaN / 时钟回拨
                elapsed = float("inf")
            if elapsed < self._check_interval_hours * 3600:
                log_info(
                    f"[UpdateWorker] 距上次检查不足 {self._check_interval_hours}h，"
                    "跳过自动检查"
                )
                return None
        check = getattr(self._update_checker, "check_for_update", None)
        if not callable(check):
            raise TypeError("update checker is not callable")
        info = check()
        # ADR-723：回包形状校验在推进节流戳前——失败 / 毒化回包
        # 不推进节流戳，下次自动检查仍可重试；成功（含无新版）
        # 才记戳。
        if info is not None and not is_valid_identity_text(
            getattr(info, "version", None), _MAX_VERSION_CHARS
        ):
            raise TypeError("update info version is invalid")
        UpdateWorker.last_check_at = now
        return info
