# ADR-563: score_gateway 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：`score_gateway.py`（成绩网关：DTO 转换 + 剪贴板操作 + 分片聚合，214 行）剩余单点盲区目标测试收口（`tests/test_adr563_src_gaps.py` 新增 28 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-562（其“下轮候选”点名下一处缺口按全量覆盖报告 `src/` 缺失最多的模块另行点名；本轮收口 `score_gateway.py` 全部缺口）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-562 轮，`hidden_files/coverage_adr562_src.txt`）显示 `src/` 整体 86%（19780 句、2497 缺失、395 未走完弧），其中 `application/gateways/score_gateway.py` 17%（98 句 / 75 缺失 / 0 未走完弧），是除 `bridge.py`（975 缺失，Qt 桥接巨文件、需分段）与平台相关的 `global_key_listener.py`（151 缺失）之外缺失最集中的纯逻辑模块；本轮只收该文件全部缺口（75 缺失行，全部可在进程内无网络收口）。
- `score_gateway.py` 缺口逐项（ADR-562 轮全量报告）：
- `enabled_optional_items` 属性（44-46）：有 `runtime_config` 时读配置的分支。
- `slow_chars_limit` 属性（50-52）：有 `runtime_config` 时读配置的分支。
- `get_score_text_options`（55）：整段未覆盖。
- `is_score_text_item_enabled`（61）：整段未覆盖。
- `set_score_text_item_enabled`（64-71）：整段未覆盖。
- `update_score_text_config`（81-97）：委托分支与本地清洗/钳制路径均未覆盖。
- `build_score_message`（101-103）：有数据分支未覆盖。
- `build_score_plain_text`（110-112）：有数据分支未覆盖。
- `copy_score_to_clipboard`（119-122）：整段未覆盖。
- `build_aggregate_message`（131-175）：整段未覆盖。
- `build_aggregate_plain_text`（181-202）：整段未覆盖。
- 既有测试只以 `MagicMock(spec=ScoreGateway)` 注入网关（ADR-459/461/470），从未构造真实 `ScoreGateway`，故上述分支全部缺失；`ScoreSummaryDTO` 本身已 100%，本轮不碰。

## 决定

1. **新测试 `tests/test_adr563_src_gaps.py` +28 则**，分八组（属性与可选项 4 则；`set_score_text_item_enabled` 无配置 3 则 + 有配置 1 则；`update_score_text_config` 无配置 3 则 + 有配置 1 则；`build_score_message`/`build_score_plain_text` 6 则；`copy_score_to_clipboard` 2 则；`build_aggregate_message` 4 则；`build_aggregate_plain_text` 3 则；非法键不委托 1 则）：
- 属性与可选项 ×4：无配置默认可选项全开、上限 10；有配置时属性读配置；`get_score_text_options` 与 `SCORE_TEXT_OPTIONAL_ITEM_DEFINITIONS` 一一对应；`is_score_text_item_enabled` 默认键开、未知键关、关掉后即关。
- `set_score_text_item_enabled`（无配置）×3：非法键开/关均无操作；关掉再打开回到规范顺序位置、不重复；已开启的键再开一次不重复。
- `set_score_text_item_enabled`（有配置）×1：经 `update_score_text_config` 委托并写盘（重载验证）。
- `update_score_text_config`（无配置）×3：本地清洗去非法、去重、保留输入顺序；上限 0→1、99→10、字符串经 `int()` 转换；无参调用不变。
- `update_score_text_config`（有配置）×1：委托给 `RuntimeConfig` 并写盘（重载验证）。
- `build_score_message`/`build_score_plain_text` ×6：无数据 → “获取分数失败”/空串；有数据 → HTML 含速度/错字/峰值/慢字、纯文本含对应单行项；关掉的可选项不在 HTML 里；慢字按上限截断只留最慢一条。
- `copy_score_to_clipboard` ×2：无数据 → 剪贴板不动；有数据 → 恰写一次纯文本、与 `build_score_plain_text` 一致。
- `build_aggregate_message` ×4：空片 → 空串；两片聚合 HTML 全量精确匹配（均值/合计/键准）；键数缺 `key_stroke_count` 键 → 键准 100.00；标题用 `slice_count` 参数、均值仍按实际片数算。
- `build_aggregate_plain_text` ×3：空片 → 空串；两片聚合纯文本全量精确匹配；键数为 0 → 键准 100.00%。
- 非法键不委托 ×1：假配置记录委托调用，非法键开/关一次也不调 `update_score_text_config`——真实配置下非法键经规范键过滤后状态不变，守卫本身只能由此观测（见验证 M5）。
2. **测试夹具**：假剪贴板 `_FakeClipboard`（记录 `setText` 调用）；假配置 `_FakeRuntimeConfig`（持真实 `ScoreTextConfig` + 记录委托调用）；真实配置沿用 ADR-562 同款（`RuntimeConfig()` 默认构造 + `_config_path` 绑定 tmp 内目标文件，写盘断言为目标文件存在且重载验证）；`SessionStat` 固定一场成绩（速度 240.00 / 击键 5.00 / 码长 1.25 / 键准 97.50，峰值 300.00/6.00/1.50，慢字两条）；分片快照为 dict（`key_stroke_count` 缺键时走 `.get` 默认 0，覆盖键准 else 分支）。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr563_src_gaps.py` **28 passed**（首轮 27 则全过；变异探针 M5 漏网后补 1 则，见下）。
- 覆盖率：定向覆盖跑（ADR-563 28 则 + 既有 `tests/test_score_dto.py` / `tests/test_score_text.py` 10 则，共 38 则）后 `score_gateway.py` **100%**（98 句、0 缺失、0 未走完弧）；全量覆盖为准——`score_gateway.py` 17%→**100%**，缺失 −75、未走完弧 −0；`src/` 整体仍 86%（19780 句、2497→2422 缺失、395 未走完弧）。
- 变异探针（`hidden_files/probe_adr563_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr563_src_gaps.log`）：
- 变异 **23 个：抓获 23，预期无操作 0，问题 0**。首轮 22/23：M5（`set_score_text_item_enabled` 非法键守卫恒假）漏网——守卫去掉后非法键仍经 `update_score_text_config` 的规范键过滤被丢掉，真实配置下状态不变；补 `test_set_invalid_key_does_not_delegate_to_config`（假配置记委托调用）后重跑 23/23 全抓获，无漏网、无补测。
- 全量：**8935 passed / 0 failed**（上轮 8907/0，+28 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑与无覆盖跑结果一致（同为 8935 passed / 1 warning）；唯一 warning 为既有 tarfile DeprecationWarning。
- 全量覆盖：`src/` 整体 86%（19780 句、2422 缺失、395 未走完弧）。与 ADR-562 轮相比：缺失行 2497→2422（−75）、未走完弧 395→395（−0）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批：497/341/409/182/152/216 文件，added 2，removed 0），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `fcntl` 导入回退（10–11 行）仍是 coverage 盲区（ADR-558 已记）：子进程测试验证了语义，但 coverage.py 看不到子进程执行，全量覆盖报告里这两行仍列为缺失；不是真实缺口，生产代码未改。
- 本机以 root 运行：写盘断言一律用“目标文件存在与否 + 重载验证”，不用 mtime / 权限；桩只用于既有测试，不用于本轮新测试。

## 下轮候选

- `runtime_config.py` 剩余唯一缺口：fcntl 盲区（10–11 行）——coverage 工具层面不可见，需另立 ADR 以子进程语义测试 + 报告说明收口，或接受为永久已知局限。
- 其后：按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-563 轮：`bridge.py` 975 缺失需分段、`ott_script_runner.py` 193、`typing_adapter.py` 169、`global_key_listener.py` 151 平台相关、`registry_adapter.py` 87；其中 `typing_adapter.py` 是下一处最顺手的纯逻辑模块）。
- 或 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
