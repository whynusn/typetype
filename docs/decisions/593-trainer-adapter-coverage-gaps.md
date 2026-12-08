# ADR-593: trainer_adapter.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`trainer_adapter.py` 剩余单点盲区目标测试收口（`tests/test_adr593_src_gaps.py` 新增 26 则）；生产代码零改动；QML 一字未动
> 前置：ADR-592（其“下轮候选”点名 trainer_adapter.py 53 行缺失最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-592 轮）显示 `src/backend/presentation/adapters/trainer_adapter.py` 61%（162 句 / 53 缺失 / 5 未走完弧），为全仓 src/ 缺失最多。既有测试（`tests/test_trainer_adapter.py`，5 则）只覆盖了目录加载成功、段落加载成功、下一段落、目录加载失败、clear_active 失效过期段落 worker；加载中守卫、过期代际守卫（目录 loaded/failed、段落 failed、worker finished）、当前/上一段落槽、预览整条链（缓存命中/两路拼接/异常回空/断开旧 worker/写缓存/驱逐/失败）、设置段落与乱序槽从未被驱动。
- 分类结论（本轮实测）：**53 句全部可测，无平台残留**。其中三处须注意：预览 worker 的断开只在 `QMetaMethod.fromSignal` + `isSignalConnected` 层面可观测（代际守卫已兜底过期信号，见“决策记录”）；`disconnect()` 的 `except TypeError` 分支在真实 PySide6 信号上不可达（见“已知局限”），以替身 worker 注入锁定；段落失败文案经 `GlobalExceptionHandler.handle` 转换，与目录失败同款前缀格式。
- 本轮缺口逐项（ADR-592 轮全量报告），按函数分组：
- `_set_loading`：54->exit（值无变化时不发射——整条弧从未被走完）。
- `_run_catalog_worker`：109（加载中再次调用直接返回）。
- `_run_segment_worker`：140（加载中再次调用直接返回）。
- `_on_trainers_loaded`：168（过期代际直接返回）。
- `_on_trainers_load_failed`：173（过期代际直接返回）。
- `_on_segment_load_failed`：182-184（过期代际直接返回 + 新鲜失败发射）。
- `loadCurrentTrainerSegment`：214（整槽从未被调用）。
- `loadPreviousTrainerSegment`：232（整槽从未被调用）。
- `loadTrainerPreview`：247-289（整方法从未被调用：缓存命中 247-250、代际递增 252-254、断开旧 worker 257-266、`_do_load` 两路拼接与异常回空 268-277、worker 接线 279-289）。
- `_on_preview_loaded`：292-301（整方法从未被调用：过期守卫 292-293、写缓存 295-300、发射 301）。
- `_on_preview_failed`：304-306（整方法从未被调用）。
- `setTrainerSegment`：311（整槽从未被调用）。
- `shuffleCurrentTrainerGroup`：320（整槽从未被调用）。
- 未走完弧 5 处：54->exit（`_set_loading` 两侧）、109（目录守卫两侧）、140（段落守卫两侧）、182-184 相关弧、`_on_worker_finished` 过期弧（C5 追加锁定，见“决策记录”）。

## 决定

1. **新测试 `tests/test_adr593_src_gaps.py` +26 则**，分 9 组：
- A `_set_loading` 无变化分支 ×2：未加载时 `clear_active()` 不发射（A1）；True/False 各设两次只发射一次（A2）。
- B 加载中守卫 ×2：目录加载中再调目录/段落均不起第二 worker（B1）；段落加载中再调当前/下一段落均不起第二 worker（B2，另断言 usecase 只调一次）。
- C 过期代际守卫 ×5：过期目录 loaded 不发射（C1）；过期目录 failed 不发射（C2）；新鲜段落 failed 发射 `加载练单器段落失败：boom`（C3）；过期段落 failed 不发射（C4）；过期 `_on_worker_finished` 不碰 loading 与 `_active_worker`、新鲜的清 worker 并关 loading（C5，全量报告缺失清单未列、定向覆盖跑实测仍缺失的一行，ADR-592 H2 同款处理）。
- D 当前/上一段落槽 ×2：当前段落发射 payload 且 loading 复位（D1）；上一段落同款（D2）。
- E 预览加载 ×5：缓存命中直接发射、不起 worker、命中条目移到队尾（E1）；variable 模式组内拼接、组间换行（E2）；fixed 模式逐条换行（E3）；lexicon 抛错回空串并写缓存（E4）；第二次预览断开旧 worker 两信号（`isSignalConnected` 双断言）、旧 worker 再跑无发射、新 worker 发射并写缓存（E5）。
- F 预览加载完成 ×5：过期不发射不写缓存（F1）；新鲜写缓存并发射（F2）；满 50 条驱逐最久未访问（F3）；已在缓存的键写回后移到队尾（F4）；trainer_id 为空时跳过写缓存仍发射（F5）。
- G 预览失败 ×2：过期不发射（G1）；新鲜发射空串（G2）。
- H 设置段落/乱序槽 ×2：`set_segment(5)` 发射 index=5 的 payload（H1）；`shuffle_current_group` 发射乱序 payload（H2）。
- I 断开旧 worker 的 TypeError 容错 ×1：替身 worker 的两个 `disconnect()` 均抛 TypeError 时新预览照常进行（I1）。
2. **测试夹具**：复用 `test_trainer_adapter.py` 同款 `DummyThreadPool`（`start` 只记录 worker，`run()` 同步驱动）与 `_build_adapter`；`_segment()` 工厂以默认段落 + 关键字覆盖构造 `TrainerSegment`；I 组 `_RaisingWorker` / `_RaisingSignals` / `_RaisingSignal` 替身（`disconnect()` 抛 TypeError）。
3. **覆盖率**：`trainer_adapter.py` 61%→100%（162 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 26 passed（0.85s；`test_trainer_adapter.py` 既有 5 则同跑 31 passed）。
- ruff check 与 format --check 全过。
- 变异探针 `hidden_files/probe_adr593_src_gaps.py`：23 个，抓获 23，预期无操作 0，问题 0（日志 `hidden_files/probe_adr593_src_gaps.log`）。首轮 22/23：P14（删 `succeeded.disconnect()`）未抓获——代际守卫已兜底过期信号的发射，断开与否在预览内容上不可观测；补 E5 的 `QMetaMethod.fromSignal` + `isSignalConnected` 双断言（直接观测信号连接态）后复跑 23/23。探针全程恢复校验：文件哈希与变异前一致，生产代码零改动。
- 全量（覆盖跑，806.23s）：10294 passed / 0 failed / 1 warning（上轮 10268，+26 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：trainer_adapter.py 61%→100%（53→0 缺失、5→0 未走完弧）；src/ 整体 98%（438→385 缺失、117→112 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-592 轮相同）。

## 已知局限

- `disconnect()` 的 `except TypeError` 分支（260-261、264-265）在真实 PySide6 信号上不可达：实测 `Signal.disconnect()` 在无连接时只发 `RuntimeWarning`、不抛异常；I1 以替身 worker 注入锁定“抛 TypeError 时被吞掉、不中断新预览”的接缝语义，不覆盖真实信号对象抛 TypeError 的时序（该时序在当前 PySide6 版本不存在）。
- 预览断开旧 worker 的语义分两层：行为层（过期信号不发射）由代际守卫兜底、E5 的“旧 worker 再跑无发射”锁定；连接层（信号确实断开）由 `isSignalConnected` 断言锁定。只测行为层时 P14 类变异（删 disconnect）不可观测，须两层同测。
- `_do_load` 的异常回空只锁“`load_lexicon` 抛错 → 预览空串”；真实词库文件损坏、编码异常等具体故障由 `load_lexicon` 自身测试覆盖，不在本文件口径内。
- 各测试只锁 `trainer_adapter.py` 的分支逻辑，不覆盖真实 QThreadPool 的线程时序、真实 QML 练单器页的渲染与交互；`BaseWorker` 的线程投递与信号跨线程排队由 `test_worker_signal_delivery.py` 覆盖，不在本文件口径内。
- 下轮候选：按全量覆盖报告 src/ 缺失最多的模块另行点名（ADR-592 轮：trainer_adapter.py 53 行缺失最多，本轮收口后需重新点名；候选 mac_key_listener.py 47 行，平台相关、需先分类可测与平台残留）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`trainer_adapter.py` 的 53 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。
- C5（`_on_worker_finished` 过期弧）是 ADR-592 轮全量报告的缺失清单未列出、定向覆盖跑（仅本文件 + 既有 trainer_adapter 测试）实测仍缺失的一行：全量报告的缺失清单以行为单位合并展示时可能漏掉单行，或全量中其他测试偶然覆盖；本轮以 C5 在本文件内锁定该分支，不依赖偶然覆盖。缺失清单以实测为准、不以报告清单为限（ADR-592 H2 同款结论）。
- P14 首轮未抓获是一次探针纪律提醒：当实现有双重防线（断开信号 + 代际守卫）时，只断言外层可观测行为会漏掉内层防线的变异；须对内层防线本身加直接观测（本轮：`isSignalConnected`），已写入探针文件头注释与本 ADR“验证”段。
