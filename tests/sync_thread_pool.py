"""同步执行线程池（测试替身）：start() 内立即跑 worker.run()。

供字符统计 Adapter 测试（ADR-459 起 CharStatsAdapter 入口走 worker）
注入 `adapter._thread_pool`，使信号在调用内同步发出、既有断言
零改动——与 test_worker_signal_delivery.py 所述“既有 Adapter
测试用同步跑 worker.run() 的 DummyThreadPool”同款做法。跨线程
真实投递另由 tests/test_adr459_char_stats_worker.py 用真实
QThreadPool 覆盖；本池只保确定性，不测线程。
"""


class SyncThreadPool:
    """start() 即同步执行 worker（不排队、不跨线程）。"""

    def __init__(self) -> None:
        self.started_workers = []

    def start(self, worker) -> None:
        self.started_workers.append(worker)
        worker.run()
