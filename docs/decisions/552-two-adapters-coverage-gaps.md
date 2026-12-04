# ADR-552: 两处近失适配器剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：两处近失适配器剩余单点盲区目标测试收口（`tests/test_adr552_src_gaps.py` 新增 44 则）+ 两处探针驱动的测试空洞修补 + 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-551（其“已知局限”点名下一处缺口为 80% 的 `text_adapter.py` 与 86% 的 `wenlai_adapter.py`，本轮收口这两处）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-551 轮，`hidden_files/coverage_adr551_src.txt`）显示 `src/` 整体 83%（19780 句、3019 缺失、5950 分支、523 未走完弧），其中两处适配器模块各剩数十行缺失行，全部可在进程内无网络收口：
- `presentation/adapters/text_adapter.py` 80%（205 句 / 30 缺失 / 9 未走完弧）：`_on_text_loaded` 非 str 结果（93-94 行）、`requestLoadText` 加载中早退（110 行）、当前代失败回传（173 行）、过期 finished 静默（177 行）、剪贴板加载中先失效（184 行）与成功 / 失败两路（189-192 行）、`segment_no` 只读属性（206 行）、`get_default_source_key`（220 行）、`get_startup_source_key` 兜底循环与回落（230-233 行）、`get_default_source_label` 两路（237-241 行）、`refresh_runtime_config`（282 行）、`buildFileTextSession` 非法入参（327 行）、`startProviderTextSession` 整方法（365-379 行）、`buildProviderTextSession` 非法入参（394 行）、`get_text_session_segment` 无会话（426 行）。
- `presentation/adapters/wenlai_adapter.py` 86%（216 句 / 29 缺失 / 4 未走完弧）：`logged_in`（55 行）、`current_user`（59-60 行）、六个配置只读属性（88、92、96、100、104、108 行）、`_finish_text_request` 过期代静默（184->exit 弧）、`_on_failed` 非认证失败（198->200 弧）、过期失败非认证静默（245->247 弧）、`login` 整方法（253-258 行）与登录成功回调（263-266 行）、`logout` 整方法（270-276 行）、`loadPrevSegment`（291 行）、`_load_adjacent` 加载中早退（295 行）、`_on_difficulties_loaded`（311 行）、`_on_categories_loaded`（321 行）、`updateConfig` 整方法（335-343 行）。
- 选取理由：两处均为 ADR-551 已知局限点名的下一处缺口，缺口行数 30 + 29、语义成组（文本加载适配层：本地载文与晴发文两条管线），一次收口两处，符合 ADR-532 的做法。定向基线（既有两适配器测试文件子集）另显示 `text_adapter.py` 183-198、393-411、424-427 行与 `wenlai_adapter.py` 192 行只由全量其他测试文件覆盖，本文件一并收口，使新测试自足。

## 决定

1. **新测试 `tests/test_adr552_src_gaps.py` +44 则**，分两组（text_adapter 20 个测试函数、21 个 case；wenlai_adapter 22 个测试函数、23 个 case；另 1 则为补 231->230 弧）：
- 非 str 结果 ×1：`_on_text_loaded` 接 `text=123` 的 SimpleNamespace 回“加载文本失败：返回数据格式错误”，不发 textLoaded；`segment_no` 在校验前已写回，断言为 "第1段"（93-94 行）。
- text_id 缺省 ×1：`text_id=None` 时 textLoaded 回 -1 的阳性对照（95 行）。
- 请求守卫 ×2：`requestLoadText` 加载中直接返回，不规划、不起 worker（110 行）；剪贴板加载中先失效旧请求——旧 worker 成功不再回传，只剩剪贴板结果（184 行）。
- 代际守卫 ×3：当前代 worker 失败回传消息（173 行）；过期 worker 失败静默（`_on_text_load_failed_for_request` 守卫）；过期 worker 的 finished 在新请求在途时不清加载态——只断言“什么都没发生”会留空洞（删守卫后新请求加载态被清），本测试用新请求在途断言之（177 行）。
- 剪贴板三路 ×2：成功回 textLoaded、失败回带原因的 textLoadFailed（189-192 行）；抛错经 `GlobalExceptionHandler` 转可读消息（193-196 行）；三路 finally 均清加载态。
- 只读属性 / 配置查询 ×6：`segment_no` 缺省 ""（206 行）；`get_default_source_key`（220 行）；`get_startup_source_key` 默认 key 缺失时兜底循环回首个来源（230-232 行）与来源表为空时回落默认 key（233 行）；`get_default_source_label` 找到回 label、找不到回 ""（237-241 行）；`refresh_runtime_config` 转调 reload（282 行）。
- 兜底循环弧 ×1：`get_startup_source_key` 231->230 弧——v2 下 `TextSourceEntry.is_local` 恒 True，该弧生产上不可达；用 `is_local=False` 的桩来源锁定“跳过非本地来源”的循环语义（见“决定”第 2 条）。
- 会话构建 ×4：`buildFileTextSession` 空路径 / 非正片长回 None（327 行；用真实工厂——若守卫被删，`create_file` 会对非法入参抛错而非回 None，探针 T15 靠此区分）；`startProviderTextSession` 建会话、挂为当前会话、回首段 "你好"，且 `get_text_session_segment(2)` 回 "世界"（365-379 行）；非法入参（provider 为 None / 片长非正）回 None（394 行）；`buildProviderTextSession` 只构建不替换当前会话，`handle.source_key` 为传入值（393-411 行）。
- 取段 ×1：无当前会话时 `get_text_session_segment` 回 None（424-427 行、426 行）。
- 登录态 / 用户 / 配置 ×3：`logged_in` 直返网关登录态（55 行）；`current_user` 优先 display_name、缺省回 username（59-60 行）；六个配置只读属性逐项断言，含改值后复核（88、92、96、100、104、108 行）。
- 文本请求代际 ×4：过期代 finish 不清加载态（184->exit 弧）；超时早退两路——过期代与当前代但已不在加载态，均不报错（187-195 行、192 行）；当前代超时进行路清加载态并报“晴发文请求超时，请稍后重试”；过期代成功静默丢弃（`_on_text_loaded_for_request` 守卫）。
- 失败分流 ×4：非认证失败只报 loadFailed，不登出、不清当前文本（198->200 弧）；认证失败登出网关、清当前文本，仍报 loadFailed；过期认证失败仍登出清态但不报 loadFailed（245->247 弧认证路）；过期非认证失败静默丢弃（245->247 弧非认证路）。
- 登录 / 登出 ×3：登录成功回 `loginResult(True, "晴发文登录成功")`、发登录态信号并刷新难度与分类，两刷新 worker 成功后分别回难度 / 分 payload，finished 后 `loading` 回 False（253-258、263-266、311、321 行；并断言登录中两个刷新 worker 在途，锁定并行计数）；登录失败回 `loginResult(False, 消息)`（259-260 行 lambda）；logout 登出网关、清当前文本与激活态、发 configChanged 与 loginStateChanged（270-276 行）。
- 换段 ×3：`loadPrevSegment` 经 `_load_adjacent` 调 prev 段（291 行，`worker.run()` 同步执行任务并断言 `load_adjacent` 以当前文本与 "prev" 被调）；无当前文本时换段报“请先加载晴发文文本”（296-298 行）；加载中换段直接丢弃、不起 worker、不报错——只断言“不起 worker”会留空洞（`_run_text_worker` 自己也有加载中守卫），无文本时才可区分，守卫在时静默丢弃、删掉后会误报“请先加载”（295 行）。
- 配置更新 ×1：`updateConfig` 原样转调网关并 `configChanged`（335-343 行）。
- 阳性对照 ×1：无当前文本且未激活时 `clear_active` 直接返回、不发信号（77-84 行）。
2. **231->230 弧的处理（与 ADR-551 的 212/179 行不同）**：该弧在生产上不可达——`get_startup_source_key` 的兜底循环只在默认 key 缺失时进入，而 v2 下 `TextSourceEntry.is_local` 恒 True，循环首个即中，`is_local` 为假的分支永远不走。但它不是 ADR-551 同款“同一执行流内前置条件排除”：排除条件来自另一类 `TextSourceEntry` 的 v2 不变量，而非本方法的执行流；循环的“跳过非本地来源”是有意的防御语义。因此不用桩来源以外的手段：测试用 `is_local=False` 的桩来源走通该弧，锁定跳过语义；生产代码一字未动。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr552_src_gaps.py` **44 passed**（首轮 37 passed 一次全过；探针驱动补过期失败 1 则、过期成功 1 则、认证失败两路 2 则、无文本换段 1 则、进行路超时 1 则；定向覆盖补 231->230 弧 1 则；复核 44 passed；ruff check / format --check 过）。测试文件体例与 ADR-551 同款。
- 覆盖率：定向覆盖跑（80 则：新测试 44 则 + 两适配器既有测试文件）后两模块全部 100%——`text_adapter.py` 100%（205 句、0 缺失、0 未走完弧）、`wenlai_adapter.py` 100%（216 句、0 缺失、0 未走完弧）；全量 `coverage --branch`（`hidden_files/coverage_adr552_full_run.log`，8592 passed / 0 failed）后两模块：`text_adapter.py` 100%、`wenlai_adapter.py` 100%；`src/` 整体 83%（19780 句、2960 缺失、5950 分支、510 未走完）。与 ADR-551 轮相比：缺失行 3019→2960（−59）、未走完弧 523→510（−13）。
- 变异探针（`hidden_files/probe_adr552_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr552_src_gaps.log`）：
- 变异 **46 个：抓获 46，预期无操作 0，问题 0**。
- 探针修过的两处测试空洞（修后重跑 46/46）：`_on_text_load_failed_for_request` 守卫初版变异 `if False:` 未被抓获——本文件初版只有当前代失败测试、没有过期失败测试，补过期失败静默 1 则；`_load_adjacent` 加载中守卫初版变异 `if False:` 未被抓获——`_run_text_worker` 自己也有加载中守卫，有文本时删守卫仍不起 worker，补无文本 + 加载中时静默丢弃（不误报“请先加载”）的变体。
- 全量：**8592 passed / 0 failed**（上轮 8548/0，+44 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑（8592 passed）与无覆盖跑（8592 passed）结果一致；唯一 warning 为既有 tarfile DeprecationWarning。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `src/` 整体仍约 83%：下一处缺口须以本轮全量覆盖表再选（如 63% 的 `upload_text_adapter.py` 21 行缺失、62% 的 `app_paths.py` 42 行缺失、40% 的 `font_adapter.py` 25 行缺失、30% 的 `json_typing_history_store.py` 25 行缺失）。
- 231->230 弧（见“决定”第 2 条）：v2 下生产不可达，但以桩来源锁定了跳过语义；若后续 `TextSourceEntry.is_local` 不再恒 True，该测试即转为真实行为测试，无需改动。
- `_load_adjacent` 的加载中守卫与 `_run_text_worker` 的加载中守卫重叠（见“决定”第 1 条换段组）：有文本时两者任一都能拦住重复请求；守卫保留（分层清晰：适配层早退在先，worker 层兜底在后），不删生产代码。
