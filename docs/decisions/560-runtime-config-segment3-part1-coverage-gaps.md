# ADR-560: runtime_config 第三段 Part 1 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：`runtime_config.py` 第三段 Part 1（`_from_dict` 后段非 dict 回退 / `_ui_get` / `_safe_str` / `remove_blocked_content_hash` 不存在分支 / `_save_to_file` 锁与合并写分支 / `reload` 空路径分支，884–1509 行）剩余单点盲区目标测试收口（`tests/test_adr560_src_gaps.py` 新增 20 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-559（其“下轮候选”点名下一处缺口为 `runtime_config.py` 第三段，884–1775 行；本轮收口其中 `_from_dict` 后段与 `_save_to_file` 两块大头及相邻小分支）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-559 轮，`hidden_files/coverage_adr559_src.txt`）显示 `src/` 整体 86%（19780 句、2542 缺失、434 未走完弧），其中 `config/runtime_config.py` 93%（911 句 / 47 缺失 / 39 未走完弧），剩余缺失全部在 884 行之后；本轮只收第三段 Part 1（884–1509 行内的解析回退与写盘分支）。
- 第三段 Part 1 = `_from_dict` 后段（884–1023 行）+ `_ui_get` / `_safe_str` 辅助（1087、1105 行）+ `remove_blocked_content_hash` 不存在分支（1222 行）+ `_save_to_file` / `reload`（1457–1509 行），约 18 缺失行 + 17 未走完弧，全部可在进程内无网络收口：
- `_from_dict` 各段非 dict 回退（884、903、924、962、974、986、996、1011、1023 行）：wenlai / ott / update / text_session / typing / score_text / weak_practice / ai / ui 九段的 `X_data = {}` 回退赋值；另有刷新覆盖非法 mode 的 `continue`（950 行）——950 行实测是非法 mode 分支，区间秒数非 int 的 `continue` 是 953 行，已有既有测试覆盖，本轮一并锁定。
- `_ui_get` / `_safe_str`（1087、1105 行）：`_ui_get` 中间值非 dict 时返回 default；`_safe_str` 空白串 + `allow_empty=False` 时返回默认值。
- `remove_blocked_content_hash`（1222 行）：移除不存在的哈希时返回 False 且不写盘。
- `_save_to_file`（1457->1462、1459–1460、1466、1502->exit、1504–1505 行）：fcntl 为 None 时跳锁（1457->1462 弧）；lockf 抛错降级（1459–1460 行）；磁盘已有文件是合法 JSON 但非 dict 时按空表合并（1466 行）；`_to_dict` 抛错时 tmp 从未创建、exists 假分支直出（1502->exit 弧）；os.replace 失败时清理 tmp（1502 真分支 + 1503 行）；replace 与 unlink 双双失败时仍不抛错（1504–1505 行）。
- `reload`（1509->exit 弧）：`_config_path` 指向不存在的文件时不做任何事。
- repo 写操作段（1295–1431 行）与尾部 update_* 段（1638–1726 行）不在本轮范围，留待后续 ADR 按段收口。

## 决定

1. **新测试 `tests/test_adr560_src_gaps.py` +20 则**，分六组（`_from_dict` 回退 10 则；`_ui_get` / `_safe_str` 2 则；`remove_blocked_content_hash` 1 则；`_save_to_file` 6 则；`reload` 1 则）：
- `_from_dict` ×10：wenlai / ott / update / text_session / typing / score_text / weak_practice / ai / ui 各一段非 dict 输入，断言落回各段默认值（wenlai 默认 base_url `https://qingfawen.fcxxz.com`、segment_mode `manual`；ott 缓存 3600 秒 / 1 MiB；update 24 小时 stable；text_session 100k / 1M；typing 双 False；score_text 全量可选键 + 10；weak_practice 10/5/20/-1/False；ai provider deepseek 且 `__post_init__` 按 provider 补默认 base_url `https://api.deepseek.com` 与 model `deepseek-chat`；ui 空 dict）；刷新覆盖一则同时锁定非法 mode 丢弃与非 int / bool 秒数丢弃，有效条目保留。
- `_ui_get` / `_safe_str` ×2：ui 中间值非 dict 时 `_ui_get` 返回默认串与显式 default；`_safe_str` 空串 / 空白串 + `allow_empty=False` 回默认值、正常串原样返回。
- `remove_blocked_content_hash` ×1：移除不存在的哈希返回 False、列表不变、目标文件未创建（证明未调用 `_save_to_file`）。
- `_save_to_file` ×6：`fcntl=None` 时跳锁照常写回；`lockf` 抛 OSError 时降级照常写回；已有文件为 JSON 数组时按空表合并、写回含 schema_version 2 与 text_sources；`_to_dict` 抛错时不抛错且 tmp 从未创建、目标未创建；`os.replace` 失败时不抛错且 tmp 被清理、目标空文件仍在；`os.replace` 与 `os.unlink` 双双失败时仍不抛错（tmp 残留）。
- `reload` ×1：`_config_path` 指向不存在的文件时不做任何事、字段不变、文件未创建。
2. **平台桩**：与 ADR-559 同款——模块级 `fcntl` 走 monkeypatch（用后自动还原）；`fcntl.lockf` / `os.replace` / `os.unlink` 走 monkeypatch 桩（只影响本测试进程内调用；`Path.unlink` 内部走 `os.unlink`，故桩 `os.unlink` 即可令其抛错）；写失败用目录作目标与 `Path.open` 桩之外的 `_to_dict` 桩触发，不用 chmod（本机以 root 运行，444 权限拦不住写）；`_config_path` 一律绑定 tmp 内目标，不触碰真实配置。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr560_src_gaps.py` **20 passed**（首轮 19 则全过、1 则失败——ai 段断言误写 base_url/model 为空串，实测 `AiConfig.__post_init__` 按 provider deepseek 补默认值；修正期望后 20 则全过；ruff check / format --check 过）。
- 覆盖率：定向覆盖跑（ADR-558/559/560 三则 + 既有 `tests/test_runtime_config.py` 80 则，共 172 则）后本轮范围 0 缺失；全量覆盖为准——`runtime_config.py` 93%→**96%**（911 句、29 缺失、22 未走完弧），缺失 −18、未走完弧 −17；剩余缺失只剩 fcntl 盲区 10–11 两行、repo 写操作段（1295–1431 行）与尾部 update_* 段（1638–1726 行），留待后续 ADR 按段收口。
- 变异探针（`hidden_files/probe_adr560_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr560_src_gaps.log`）：
- 变异 **20 个：抓获 19，预期无操作 1，问题 0**。L15 的 `_save_to_file` 内 `if fcntl is not None:` 取反在进程内不可观测（加锁 best-effort，`fcntl=None` 时 `None.lockf` 抛 AttributeError 也被同一 except 吞掉，写回结果不变），对应弧由覆盖率锁定（见已知局限）。
- 全量：**8864 passed / 0 failed**（上轮 8844/0，+20 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑与无覆盖跑结果一致；唯一 warning 为既有 tarfile DeprecationWarning。
- 全量覆盖：`src/` 整体 86%（19780 句、2524 缺失、417 未走完弧）。与 ADR-559 轮相比：缺失行 2542→2524（−18）、未走完弧 434→417（−17）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批：497/343/411/178/148/214 文件，added 2，removed 0），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `fcntl` 导入回退（10–11 行）仍是 coverage 盲区（ADR-558 已记）：子进程测试验证了语义，但 coverage.py 看不到子进程执行，全量覆盖报告里这两行仍列为缺失；不是真实缺口，生产代码未改。
- `_save_to_file` 内 `if fcntl is not None:`（1457 行）的取反变异不可观测：加锁是 best-effort，`fcntl=None` 时 `None.lockf` 抛 AttributeError 也被同一 except 吞掉，写回结果不变；1457->1462 弧由覆盖率锁定，只锁定、未改生产代码（与 ADR-559 的三处同款）。
- `AiConfig.__post_init__` 按 provider 补默认 base_url / model：`_from_dict` 传入 ai 段非 dict 时落回的空串会在 `AiConfig` 构造时被解析为 deepseek 默认值；测试期望按此修正，不是生产代码行为变更。
- 本机以 root 运行：chmod 444 拦不住写，写失败测试改用 `_to_dict` 桩（序列化失败）与 `os.replace` / `os.unlink` 桩两种真实触发器；桩在 monkeypatch 作用域内自动还原，不影响其他测试。

## 下轮候选

- `runtime_config.py` 第三段 Part 2（repo 写操作段，1295–1431 行，缺口约 13 行 + 未走完弧约 11）：`set_source_repo_enabled` / `set_source_repo_trust` / `confirm` / `reject` 循环未命中弧、`set_source_repo_pinned_ref` 相同钉扎早退、`set_source_refresh_override` 非法 authority 早退、`update_source_repo_refresh` 各字段分支。
- 其后 Part 3（尾部 update_* 段，1638–1726 行，缺口约 26 行）：`update_ai_config` 各字段分支、`update_wenlai_user` / `clear_wenlai_user` / `update_typing_history_max_records` / `update_typing_config` / `update_score_text_config` 整段未覆盖。
- 或 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
