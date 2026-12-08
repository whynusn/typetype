# ADR-562: runtime_config 第三段 Part 3 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：`runtime_config.py` 第三段 Part 3（尾部 update_* 段：`update_ai_config` / `update_wenlai_user` / `clear_wenlai_user` / `update_typing_history_max_records` / `update_typing_config` / `update_score_text_config`，1638–1726 行）剩余单点盲区目标测试收口（`tests/test_adr562_src_gaps.py` 新增 23 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-561（其“下轮候选”点名下一处缺口为 `runtime_config.py` 第三段 Part 3，尾部 update_* 段 1638–1726 行；本轮收口该段全部缺口）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-561 轮，`hidden_files/coverage_adr561_src.txt`）显示 `src/` 整体 86%（19780 句、2520 缺失、401 未走完弧），其中 `config/runtime_config.py` 97%（911 句 / 25 缺失 / 6 未走完弧），剩余缺失只剩 fcntl 盲区 10–11 两行与尾部 update_* 段（1638–1726 行）；本轮只收尾部 update_* 段（约 23 缺失行 + 6 未走完弧，全部可在进程内无网络收口）。
- 尾部 update_* 段缺口逐项（ADR-561 轮全量报告）：
- `update_ai_config`（1638-1639、1640->1642、1642->1644、1645、1647、1649）：合法 provider 分支（赋值 + `_resolve_defaults()`）；base_url 为空弧；model 为空弧；合法 api_format 分支；timeout 分支；max_chars 分支。既有测试只以 `base_url` + `model` 齐传调用过该函数（非法 provider、非法 api_format、timeout / max_chars 均未传），故上述分支与弧全部缺失。
- `update_wenlai_user`（1681-1684）：整段未覆盖。
- `clear_wenlai_user`（1687-1690）：整段未覆盖。
- `update_typing_history_max_records`（1694-1695）：整段未覆盖。
- `update_typing_config`（1704-1708）：整段未覆盖。
- `update_score_text_config`（1717-1726）：整段未覆盖。
- `update_wenlai_config`（1652–1676）与 `update_weak_practice_config`（1728 行起）已有既有测试覆盖，不在本轮范围；fcntl 盲区（10–11 行）留待后续 ADR 按段收口。

## 决定

1. **新测试 `tests/test_adr562_src_gaps.py` +23 则**，分六组（`update_ai_config` 10 则；`update_wenlai_user` 2 则；`clear_wenlai_user` 1 则；`update_typing_history_max_records` 3 则；`update_typing_config` 3 则；`update_score_text_config` 4 则）：
- `update_ai_config` ×10：合法 provider 切 qwen 且 base_url/model 为空 → 补齐默认值并写盘（重载验证）；合法 provider 不覆盖已显式设置的 base_url/model；非法 provider 忽略切换、仍写盘；不传 base_url → 旧 base_url 保留、只更新 model；不传 model → 旧 model 保留、base_url 去尾斜杠；合法 api_format（anthropic）切换并写盘；非法 api_format 忽略；timeout 2.0 → 钳制 5.0、60.0 原样；max_chars 10 → 钳制 50、500 原样；六字段齐传 → 全部更新并写盘（重载验证）。
- `update_wenlai_user` ×2：设置三字段并写盘（重载验证）；再次设置整体替换旧用户、不残留。
- `clear_wenlai_user` ×1：先设置用户再清除 → 三字段归零并写盘（重载验证）。
- `update_typing_history_max_records` ×3：正常值 5000 原样保存；50 → 钳制 100、200000 → 钳制 100000；字符串输入 "3000" 经 `int()` 转换后保存。
- `update_typing_config` ×3：只开和弦 → chord 置真、罚五保持关；只开罚五 → 罚五置真、和弦保持关；双开后单关 → 只关指定项，`1` 经 `bool()` 强制为 `True`（`is True` 断言）。
- `update_score_text_config` ×4：只传可选项 → 可选项更新、上限保持现值；只传上限 → 上限更新、可选项保持默认全开；无参调用 → 等值替换后仍写盘；非法/重复可选项由 `ScoreTextConfig.__post_init__` 清洗（`["bogus", "slow_chars", "slow_chars"]` → `["slow_chars"]`）、上限 99 钳制到 10。
2. **测试夹具**：与 ADR-561 同款——配置一律由 `RuntimeConfig()` 默认构造（不写盘），`_config_path` 绑定 tmp 内目标文件；“写盘”断言为目标文件存在且重载验证；`update_ai_config` 的 provider 默认值解析以 `AiConfig.PROVIDER_DEFAULTS` / `_resolve_defaults` 的语义为准（仅空 base_url/model 补默认值），不改生产代码。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr562_src_gaps.py` **23 passed**（首轮即全过；ruff check / format --check 过）。
- 覆盖率：定向覆盖跑（ADR-562 23 则 + 既有 `tests/test_runtime_config.py` 80 则，共 103 则）后本轮范围 0 缺失（缺失列表自 1509->exit 直接跳到 1746-1775）；全量覆盖为准——`runtime_config.py` 97%→**99%**（911 句、2 缺失、0 未走完弧），缺失 −23、未走完弧 −6；剩余缺失只剩 fcntl 盲区 10–11 两行，留待后续 ADR 按段收口。
- 变异探针（`hidden_files/probe_adr562_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr562_src_gaps.log`）：
- 变异 **22 个：抓获 22，预期无操作 0，问题 0**。首轮即 22/22 全抓获，无漏网、无补测。
- 全量：**8907 passed / 0 failed**（上轮 8884/0，+23 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑与无覆盖跑结果一致（同为 8907 passed / 1 warning）；唯一 warning 为既有 tarfile DeprecationWarning。
- 全量覆盖：`src/` 整体 86%（19780 句、2497 缺失、395 未走完弧）。与 ADR-561 轮相比：缺失行 2520→2497（−23）、未走完弧 401→395（−6）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批：497/340/409/182/152/215 文件，added 2，removed 0），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `fcntl` 导入回退（10–11 行）仍是 coverage 盲区（ADR-558 已记）：子进程测试验证了语义，但 coverage.py 看不到子进程执行，全量覆盖报告里这两行仍列为缺失；不是真实缺口，生产代码未改。
- 本机以 root 运行：写盘断言一律用“目标文件存在与否 + 重载验证”，不用 mtime / 权限；桩只用于既有测试，不用于本轮新测试。

## 下轮候选

- `runtime_config.py` 剩余唯一缺口：fcntl 盲区（10–11 行）——coverage 工具层面不可见，需另立 ADR 以子进程语义测试 + 报告说明收口，或接受为永久已知局限。
- 其后：`runtime_config.py` 已达 99%（仅 fcntl 盲区）；下一处缺口按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-561 轮：`src/` 整体 86%，2497 缺失、395 未走完弧）。
- 或 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
