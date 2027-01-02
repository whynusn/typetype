# ADR-590: local_article_adapter.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`local_article_adapter.py` 剩余单点盲区目标测试收口（`tests/test_adr590_src_gaps.py` 新增 24 则）；生产代码零改动；QML 一字未动
> 前置：ADR-589（其“下轮候选”点名 local_article_adapter.py 61 行缺失最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-589 轮）显示 `src/backend/presentation/adapters/local_article_adapter.py` 58%（163 句 / 61 缺失 / 5 未走完弧），为全仓缺失最多的模块。既有测试（`tests/test_local_article_adapter.py`）只覆盖了列表/片段加载的主干与失败态、clear_active 代际失效，`_set_loading` 的无变化分支、三个直通方法、四个回调的陈旧代际守卫、两个加载中守卫、delete/rename 两条 Slot、预览缓存与旧 worker 断开、`_on_preview_loaded/_on_preview_failed` 的全部状态机从未被驱动。
- 分类结论（本轮实测）：**61 句全部可测，无平台残留**。其中两处须注意：PySide6 的 `Signal.disconnect()` 在无连接时只发 `RuntimeWarning`、不抛错，故 `loadLocalArticlePreview` 里两个 `except TypeError: pass` 防御分支在真实 Qt 行为下到不了，只能用替身把 `disconnect` 钉成抛 `TypeError` 经接缝锁定（见“已知局限”）；`_do_load` 内部吞掉全部 `Exception`，故预览 worker 的 `failed` 接线在真实任务路径上到不了，只能直接发射 worker 的 `failed` 信号验证接线。
- 本轮缺口逐项（ADR-589 轮全量报告），按函数分组：
- `_set_loading`：45->exit（无变化时不发射）。
- `get_full_article_content`：87（委托 gateway.load_content）。
- `get_article_title`：91（委托 gateway.get_article 取 title）。
- `resolve_article_path`：95（委托 gateway.resolve_article_path）。
- `_on_articles_loaded`：114（陈旧代际丢弃）。
- `_on_articles_load_failed`：119（陈旧代际丢弃）。
- `_on_segment_load_failed`：128-130（整个方法：陈旧代际丢弃 + 当前代际发射）。
- `loadLocalArticles`：141（加载中直接返回）。
- `loadLocalArticleSegment`：172（加载中直接返回）。
- `deleteArticle`：201-211（整个方法：删除任务 + 成功/失败发射 + 入队）。
- `loadLocalArticlePreview`：227-264（整个方法：缓存命中同步发射 + 代际递增 + 断开旧 worker 双信号 + `_do_load` 异常返空 + worker 接线入队）。
- `_on_preview_loaded`：267-276（整个方法：陈旧代际丢弃 + 写缓存 + 超限驱逐最久未访问）。
- `_on_preview_failed`：279-282（整个方法：陈旧代际丢弃 + 发空内容）。
- `renameArticle`：286-296（整个方法：重命名任务 + 成功/失败发射 + 入队）。

## 决定

1. **新测试 `tests/test_adr590_src_gaps.py` +24 则**，分 10 组：
- A `_set_loading` 无变化分支 ×1：已是 False 时调 False 不发射、已是 True 时调 True 不发射、变化时恰发射一次。
- B 直通方法 ×3：`get_full_article_content` / `get_article_title` / `resolve_article_path`（含 None 返回）各断言一次委托与参数。
- C 代际守卫 ×3：`_on_articles_loaded` / `_on_articles_load_failed` / `_on_segment_load_failed` 陈旧代际（999）均不发射、当前代际均发射。
- D 加载中守卫 ×2：`loadLocalArticles` / `loadLocalArticleSegment` 加载中第二次调用不入队、空闲后可再次入队。
- E `deleteArticle` ×3：成功发射 `(True, "文章已删除")` 且不占用加载态；gateway 抛错发射 `(False, "删除文章失败：boom")`；gateway 返 False 仍走 succeeded 通路（返回值本身不参与判定，锁死现状）。
- F `renameArticle` ×2：成功发射 `(True, "重命名成功")` 且参数透传、加载态不动；失败发射 `(False, "重命名失败：boom")`。
- G 预览缓存 ×3：命中时同步发射且不入队；命中移队尾后驱逐顺序变为最久未访问（上限钉为 2：a1/a2 → 命中 a1 → 进 a3 驱逐 a2）；`_do_load` 内异常返 `""`，仍走 succeeded 发空内容并缓存 `""`。
- H 预览断开旧 worker ×2：连续两次预览后运行旧 worker 不回调 `_on_preview_loaded`、不发射，运行新 worker 正常发射（spy 锁死回调次数）；无连接 `disconnect` 的 `except TypeError` 两分支用 `_BoomSignal` 替身（disconnect 钉成抛 TypeError）锁定“吞掉、继续建新 worker”。
- I `_on_preview_loaded` ×3：陈旧代际不发射不写缓存；当前文章 id 为空时发射但不写缓存（`if article_id:` 假弧）；上限钉为 2 时写第三条驱逐最旧一条。
- J `_on_preview_failed` ×2：陈旧代际不发射、当前代际发 `""`；直接发射 worker 的 `failed` 信号验证接线路由到 `_on_preview_failed`并发 `""`。
2. **测试夹具**：复用 `tests/test_local_article_adapter.py` 同款 `DummyThreadPool`（只记录、不真跑线程）与 `_build_adapter`（MagicMock gateway/usecase + 注入假线程池）；`_run_preview`（走一遍预览 worker 并返回发射内容）、`_catalog_item` / `_segment` 两个 DTO 构造器；预览上限用实例属性 `_PREVIEW_CACHE_MAX = 2` 钉小，避免塞满 50 条。
3. **覆盖率**：`local_article_adapter.py` 58%→100%（163 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 24 passed（0.70s；首版 23 则全过后 `_run_preview` 的 worker 计数断言在同测试多次调用时失效，改为相对计数后 24 则全过且模块 100%）。
- ruff check 与 format --check 全过。
- 变异探针 `hidden_files/probe_adr590_src_gaps.py`：25 个，抓获 25，预期无操作 0，问题 0（日志 `hidden_files/probe_adr590_src_gaps.log`）。
- 全量（覆盖跑，643.33s）：10193 passed / 0 failed / 1 warning（上轮 10169，+24 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：local_article_adapter.py 58%→100%（163→0 缺失、5→0 未走完弧）；src/ 整体 96%→97%（619→558 缺失、141→136 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-589 轮相同）。

## 已知局限

- `except TypeError: pass` 两分支（241、245）是防御性死代码：实测 PySide6 `Signal.disconnect()` 无连接时只发 `RuntimeWarning`、不抛任何异常；本轮用替身把 `disconnect` 钉成抛 `TypeError` 才命中——锁定的是“一旦 Qt 抛 TypeError 就吞掉”的契约，不是当前 Qt 版本的真实行为。若未来 Qt 改为抛错，测试仍能锁住；若改抛其他异常类型，分支仍会漏过。
- 预览 worker 的 `failed` 接线（260-262 的 lambda 体）在真实任务路径上到不了：`_do_load` 吞掉全部 `Exception`，`BaseWorker.run` 只在任务抛 `BaseException` 时才走 failed，而测试里抛 `KeyboardInterrupt` 会穿透 `run()`、污染测试进程；本轮直接发射 worker 的 `failed` 信号验证接线，不覆盖真实任务抛 `BaseException` 的路径。
- `deleteArticle` / `renameArticle` 的成功判定只看“任务没抛错”：gateway 返 False 仍报成功（E 组第三则锁死现状）；若将来要把 False 判为失败，需改生产代码的 `_do_delete/_do_rename` 返回值语义，本轮不动。
- 各测试只锁 Adapter 的分支逻辑，不覆盖真实线程池调度时序、真实文件读盘延迟、QML 侧预览卡片的实际渲染；代际守卫的并发竞态（两个 worker 同时完成）由串行 `run()` 替身覆盖时序，真实竞态不在本文件口径内。
- 下轮候选：按全量覆盖报告 src/ 缺失最多的模块另行点名（ADR-589 轮：ott_script_client.py 60、hub_client.py 60）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`local_article_adapter.py` 的 61 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。
- 探针 25 个全部抓获、无预期无操作：每一处变异都改变了可观测行为（信号发射次数与内容、worker 入队数、缓存键顺序与长度、回调次数、错误前缀），测试逐一锁定。
