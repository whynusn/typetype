# ADR-561: runtime_config 第三段 Part 2 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：`runtime_config.py` 第三段 Part 2（repo 写操作段：`set_source_repo_enabled` / `set_source_repo_pinned_ref` / `set_source_refresh_override` / `set_source_repo_trust` / `confirm_source_repo_trust` / `reject_source_repo_trust` / `update_source_repo_refresh`，1295–1431 行）剩余单点盲区目标测试收口（`tests/test_adr561_src_gaps.py` 新增 20 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-560（其“下轮候选”点名下一处缺口为 `runtime_config.py` 第三段 Part 2，repo 写操作段 1295–1431 行；本轮收口该段全部缺口）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-560 轮，`hidden_files/coverage_adr560_src.txt`）显示 `src/` 整体 86%（19780 句、2524 缺失、417 未走完弧），其中 `config/runtime_config.py` 96%（911 句 / 29 缺失 / 22 未走完弧），剩余缺失只剩 fcntl 盲区 10–11 两行、repo 写操作段（1295–1431 行）与尾部 update_* 段（1638–1726 行）；本轮只收 repo 写操作段（约 4 缺失行 + 16 未走完弧，全部可在进程内无网络收口）。
- repo 写操作段缺口逐项（ADR-560 轮全量报告）：
- `set_source_repo_enabled`（1295->exit、1296->1295）：订阅不存在时循环走完无返回；首条不匹配继续扫描到第二条。
- `set_source_repo_pinned_ref`（1322）：钉扎值与现有相同 → 早退返回 True，不清除 etag、不写盘。
- `set_source_refresh_override`（1337）：authority 为空串 / 空白串 / 非 str 时早退忽略。
- `set_source_repo_trust`（1363->exit、1364->1363）：订阅不存在时循环走完无返回；首条不匹配继续扫描。
- `confirm_source_repo_trust`（1380->exit、1381->1380、1386->1390）：订阅不存在；首条不匹配继续扫描；`decide_user_confirm` 判定不变（pending 无公钥 / 已 verified）时不写盘、不记日志。
- `reject_source_repo_trust`（1400->exit、1401->1400、1406->1411）：订阅不存在；首条不匹配继续扫描；`decide_user_reject` 判定不变（非 pending）时不写盘。
- `update_source_repo_refresh`（1423->exit、1426、1428、1429->1431）：订阅不存在；只传 etag 时 `repo.etag` 赋值行；只传 trust_state 时 `repo.trust_state` 赋值行；`last_snapshot_hash` 为空时跳过赋值弧。
- 尾部 update_* 段（1638–1726 行）与 fcntl 盲区（10–11 行）不在本轮范围，留待后续 ADR 按段收口。

## 决定

1. **新测试 `tests/test_adr561_src_gaps.py` +20 则**，分七组（`set_source_repo_enabled` 2 则；`set_source_repo_pinned_ref` 2 则；`set_source_refresh_override` 2 则；`set_source_repo_trust` 2 则；`confirm_source_repo_trust` 4 则；`reject_source_repo_trust` 3 则；`update_source_repo_refresh` 5 则）：
- `set_source_repo_enabled` ×2：不存在的订阅 → 返回 None、两条目原样、目标文件未创建；双订阅首条不匹配、第二条命中后禁用并写盘（重载验证）。
- `set_source_repo_pinned_ref` ×2：相同钉扎值 → 返回 True、旧 etag 保留、不写盘；已无钉扎时再清除（空串 / 空白串）→ 返回 True、不写盘。
- `set_source_refresh_override` ×2：authority 为空串 / 空白串 → 忽略、不写盘；authority 非 str（`123`）→ 忽略、`get_source_refresh_override("123")` 为 None、不写盘。
- `set_source_repo_trust` ×2：不存在的订阅 → 条目原样、不写盘；双订阅首条不匹配、第二条命中后信任态与公钥更新并写盘（重载验证）。
- `confirm_source_repo_trust` ×4：不存在的订阅 → 原样、不写盘；双订阅首条不匹配、第二条 pending+公钥确认后 verified 并写盘；pending 但无固定公钥 → 决策不变、不写盘；已是 verified → 决策不变、公钥保留、不写盘。
- `reject_source_repo_trust` ×3：不存在的订阅 → 原样、公钥保留、不写盘；双订阅首条不匹配、第二条 pending 拒绝后 unverified、公钥清空并写盘；非 pending（verified）→ 决策不变、公钥保留、不写盘。
- `update_source_repo_refresh` ×5：不存在的订阅 → 原样、不写盘；只传 etag → 仅 etag 更新、其余不动、仍写盘；只传 trust_state → 仅信任态更新、其余不动、仍写盘；双订阅首条不匹配、第二条命中后更新 etag 并写盘；三字段齐传 → etag / 信任态 / 快照哈希全部更新并写盘（JSON 落盘验证）。
2. **测试夹具**：与 ADR-560 同款——配置一律由 `RuntimeConfig._from_dict({"source_repos": [...]})` 搭建（不写盘），`_config_path` 绑定 tmp 内目标文件；“不写盘”断言为目标文件不存在，“写盘”断言为目标文件存在且重载验证；`_from_dict` 解析保留 `pinned_ref` / `etag` / `last_snapshot_hash` / `trust_state` / `pinned_pubkey` / `enabled` 全部字段；确认 / 拒绝的“决策不变”分支以 `ott_sdk.trust.decide_user_confirm` / `decide_user_reject` 的语义为准（仅 pending+公钥确认生效、仅 pending 拒绝生效），不改生产代码。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr561_src_gaps.py` **20 passed**（首轮 19 则全过；变异探针 M15 首轮漏网后补第 20 则双订阅扫描测试，重跑 20 则全过；ruff check / format --check 过）。
- 覆盖率：定向覆盖跑（ADR-558/559/560/561 四则 + 既有 `tests/test_runtime_config.py` 80 则，共 192 则）后本轮范围 0 缺失；全量覆盖为准——`runtime_config.py` 96%→**97%**（911 句、25 缺失、6 未走完弧），缺失 −4、未走完弧 −16；剩余缺失只剩 fcntl 盲区 10–11 两行与尾部 update_* 段（1638–1726 行），留待后续 ADR 按段收口。
- 变异探针（`hidden_files/probe_adr561_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr561_src_gaps.log`）：
- 变异 **19 个：抓获 19，预期无操作 0，问题 0**。首轮 18/19：M15（`update_source_repo_refresh` 循环只扫首条 `repos[:1]`）漏网——各 G 组测试均为单订阅配置，切片变异不可观测；补第 20 则双订阅扫描测试后重跑 19/19 全抓获。本轮无预期无操作变异。
- 全量：**8884 passed / 0 failed**（上轮 8864/0，+20 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑与无覆盖跑结果一致（同为 8884 passed / 1 warning）；唯一 warning 为既有 tarfile DeprecationWarning。
- 全量覆盖：`src/` 整体 86%（19780 句、2520 缺失、401 未走完弧）。与 ADR-560 轮相比：缺失行 2524→2520（−4）、未走完弧 417→401（−16）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批：497/344/410/179/148/215 文件，added 2，removed 0），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `fcntl` 导入回退（10–11 行）仍是 coverage 盲区（ADR-558 已记）：子进程测试验证了语义，但 coverage.py 看不到子进程执行，全量覆盖报告里这两行仍列为缺失；不是真实缺口，生产代码未改。
- `set_source_repo_trust` 无 `pinned_pubkey` 时跳过赋值的弧（1366->1368）在定向跑（192 则）里仍列缺失：全量跑为准——全量报告里该弧不在缺失列表中，已由既有测试覆盖；不是真实缺口。
- 覆盖跑中途因服务重启中断过一次（覆盖跑在 2% 处被杀、无覆盖跑已先完成 8884 passed）：覆盖阶段单独重跑后与无覆盖跑结果一致（同为 8884 passed / 1 warning），数据有效。
- 本机以 root 运行：写盘断言一律用“目标文件存在与否 + 重载验证”，不用 mtime / 权限；桩只用于既有测试，不用于本轮新测试。

## 下轮候选

- `runtime_config.py` 第三段 Part 3（尾部 update_* 段，1638–1726 行，缺口约 19 行 + 6 未走完弧）：`update_ai_config` 各字段分支、`update_wenlai_user` / `clear_wenlai_user` / `update_typing_history_max_records` / `update_typing_config` / `update_score_text_config` 整段未覆盖。
- 其后：`runtime_config.py` 剩余零星缺口（定向跑里 162、249->253、351->350、389->exit、1089、1197、1243、1269-1280、1746-1775——全量报告里均已覆盖，属定向子集假象；若全量仍有残留再单独立项）。
- 或 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
