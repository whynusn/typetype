# ADR-558: runtime_config 第一段剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：`runtime_config.py` 第一段（各配置 dataclass 的 `__post_init__` 校验段，31–392 行）剩余单点盲区目标测试收口（`tests/test_adr558_src_gaps.py` 新增 44 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-557（其“下轮候选”点名下一处缺口为 81% 的 `runtime_config.py`，按段收口；本轮收口第一段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-557 轮，`hidden_files/coverage_adr557_src.txt`）显示 `src/` 整体 85%（19780 句、2639 缺失、5950 分支、484 未走完弧），其中 `config/runtime_config.py` 81%（911 句 / 144 缺失 / 89 未走完弧），缺口最大但语义杂——按段收口，本轮只收第一段。
- 第一段 = 各配置 dataclass 的 `__post_init__` 校验归一化（31–392 行）+ 模块顶层 `fcntl` 导入回退（10–11 行）：41 缺失行 + 1 未走完弧（`AiConfig._resolve_defaults` 的 `110->115` 弧），全部可在进程内无网络收口：
- `WenlaiConfig.__post_init__`（49–66 行）：非法类型回退（51、53、55、57、59 行）与下限钳制（62、64 行）、非法取值回退（66 行）——既有 `tests/test_runtime_config.py`（80 则）只走了合法主弧。
- `AiConfig.__post_init__` / `_resolve_defaults`（101–119 行）：未知 provider 回退（103 行）、未知 api_format 回退（105 行）、`defaults` 为空弧（110->115）、timeout 下限钳制（116 行）、max_chars 下限钳制（118 行）。
- `OttConfig.__post_init__`（146–163 行）：cache_ttl 负值回退（148 行）、scripts_enabled 非布尔回退（152 行）。
- `UpdateConfig.__post_init__`（182–198 行）：enabled / auto_check 非布尔回退（184、186 行）、检查间隔非法回退（191 行）、channel 非法回退（193 行）、mirrors 非列表回退（195 行）。
- `SourceRepoEntry.__post_init__`（224–257 行）：url 非法回退（226 行）、enabled 非布尔回退（230 行）、trust_state 非法回退（233 行）、pinned_pubkey / etag / added_at / last_snapshot_hash 非字符串回退（235、242、244、246 行）、refresh_ttl 非法回退（240 行）。
- `SourceReposConfig.__post_init__`（265–267 行）：repos 非列表回退（267 行）；`SourceRefreshOverridesConfig.__post_init__` / `__eq__`（283–293 行）：overrides 非 dict 回退（285 行）、同类比较分支（291–292 行）、无关类型 `NotImplemented` 返回（293 行）。
- `TextSessionConfig.__post_init__`（303–308 行）：两阈值负值钳制（305、307 行）；`TypingConfig.__post_init__`（324–329 行）：两开关非布尔回退（326、328 行）。
- `ScoreTextConfig.__post_init__`（345–362 行）：可选键非列表回退全量默认（355 行）、`slow_chars_limit` 非法回退（359–360 行）。
- 模块顶层（9–11 行）：`import fcntl` 失败回退 `fcntl = None`（Windows 无 fcntl）——Linux 进程内不可达，只可子进程验证（见已知局限）。

## 决定

1. **新测试 `tests/test_adr558_src_gaps.py` +44 则**，分十一组（fcntl 1 则；Wenlai 9 则；Ai 5 则；Ott 2 则；Update 7 则；RepoEntry 9 则；Repos/Overrides 4 则；TextSession/Typing 4 则；ScoreText 3 则）：
- fcntl ×1：子进程里以 `sys.meta_path` 桩挡住 `fcntl` 导入再 import 模块，断言 `rc.fcntl is None`（`PYTHONPATH` 指仓根、`sys.executable` 即 venv 解释器；进程隔离，无重载污染）。
- Wenlai ×9：base_url 非字符串 / 空白回退默认 URL、category / username / display_name 非字符串回退空串、segment_mode 非字符串与非法取值（`"fast"`）回退 `"manual"`、length / difficulty_level 负值钳制为 0。
- Ai ×5：未知 provider 回退 deepseek 并填 deepseek 默认 base_url/model、未知 api_format 回退 `openai_chat`、直接调 `_resolve_defaults` 且 provider 为未知值时显式 base_url/model 原样保留（`defaults` 为空弧）、timeout 1.0→5.0、max_chars 10→50。
- Ott ×2：cache_ttl_seconds −1→3600、scripts_enabled 非布尔回退平台默认值（`sys.platform != "win32"`，Linux 上为 True）。
- Update ×7：enabled / auto_check 非布尔回退 True、check_interval_hours 0 与非整数回退 24、channel 非法取值与非字符串回退 `"stable"`、mirrors 非列表回退 `[]`。
- RepoEntry ×9：url 非字符串 / 空白回退 `""`、enabled 非布尔回退 True、trust_state 非法回退 `"unverified"`、pinned_pubkey / etag / added_at / last_snapshot_hash 非字符串回退 `""`、refresh_ttl_seconds 0→86400。
- Repos/Overrides ×4：repos 非列表回退 `[]`、overrides 非 dict 回退 `{}`、`__eq__` 同类比较（等值 True、不等 False）、无关类型直接返回 `NotImplemented`（`==` 兜底为 False）。
- TextSession/Typing ×4：两阈值负值钳制回默认值（100_000 / 1_000_000）、两开关非布尔回退 False。
- ScoreText ×3：enabled_optional_items 非列表回退全部可选键、slow_chars_limit 非法字符串（ValueError 路）与 None（TypeError 路）回退 10。
2. **平台桩**：与 ADR-557 同款——dataclass 构造直接传非法类型值（dataclass 不强制类型，正是 `__post_init__` 要防的输入形态）；`_resolve_defaults` 空 defaults 弧须构造后改 provider 再直接调用（生产 `__post_init__` 总先把 provider 归一化，该弧生产上不可达，见已知局限）；fcntl 回退走子进程，进程内不做模块重载（重载会抹掉 conftest 的隔离补丁）。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr558_src_gaps.py` **44 passed**（首轮即全过；ruff check / format --check 过）。
- 覆盖率：定向覆盖跑（44 则 + 既有 `tests/test_runtime_config.py` 80 则，共 124 则）后该段除 fcntl 两行外全部覆盖；全量覆盖为准——`runtime_config.py` 81%→**87%**（911 句、105 缺失、53 未走完弧），缺失 −39（恰为本段 41 行减去 coverage 盲区的 fcntl 2 行）、未走完弧 −36；该段内剩余缺失仅 10–11 两行（见已知局限），其余缺失全部在 448 行之后（`load_from_file` / 迁移 / `_from_dict` / 写盘与 repo 写操作段，留待后续 ADR 按段收口）。
- 变异探针（`hidden_files/probe_adr558_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr558_src_gaps.log`）：
- 变异 **39 个：抓获 38，预期无操作 1，问题 0**。首轮即 38 抓获、1 未抓获（C2），定性为等价变异后重跑 38 抓获、1 预期无操作：C2 的 except 回退值经 `min(max(limit, 1), 10)` 钳制，10 与 11 都得 10，除 `slow_chars_limit` 外无其他可观测通道，无法用测试区分（见已知局限）。
- 全量：**8816 passed / 0 failed**（上轮 8772/0，+44 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑与无覆盖跑结果一致；唯一 warning 为既有 tarfile DeprecationWarning。
- 全量覆盖：`src/` 整体 85%（19780 句、2600 缺失、5950 分支、448 未走完弧）。与 ADR-557 轮相比：缺失行 2639→2600（−39，恰为本轮收口行数）、未走完弧 484→448（−36）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批：497/345/409/176/146/214 文件，added 2，removed 0），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `fcntl` 导入回退（10–11 行）是 coverage 盲区：子进程测试验证了语义（挡住导入时 `rc.fcntl is None`），但 coverage.py 看不到子进程内的执行，全量覆盖报告里这两行仍列为缺失；不是真实缺口，生产代码未改。
- `ScoreTextConfig.__post_init__` 的 except 回退值不可观测（等价变异 C2）：`int()` 抛错后 `limit = 10` 再经 `min(max(limit, 1), 10)` 钳制，10 与 11 都得 10；`slow_chars_limit` 是唯一可观测通道；本轮只锁定语义，未改生产代码。
- `AiConfig._resolve_defaults` 的 `defaults` 为空弧（110->115）生产上不可达：`__post_init__` 总先把 provider 归一化到 `PROVIDER_DEFAULTS` 内，`defaults` 恒为真；本轮用“构造后改 provider 再直接调用”的方式锁定该弧的防御语义，未改生产代码。
