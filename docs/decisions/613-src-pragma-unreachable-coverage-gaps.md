# ADR-613: src/ 剩余 9 处已证不可达/平台分支 pragma 收口 + 行为锁定测试

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：9 处 `# pragma: no cover` 注释（零行为变化）+ `tests/test_adr613_src_gaps.py` 新增 15 则；QML 一字未动
> 前置：ADR-612（全量报告点名 src/ 仅余 10 行缺失 / 7 未走完弧）；ADR-548 / ADR-550 / ADR-551（三处 / 三处 / 两处不可达定性）；ADR-558（fcntl 平台分支行为证明）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-612 轮）显示 src/ 整体 99%（19802 句 / 10 缺失 / 7 未走完弧），仅余 9 处。本轮全量报告重排后，缺失行与未走完弧与 ADR-612 轮完全一致。
- 9 处缺口逐项（ADR-612 轮全量报告），按文件分组：
- `pinning.py` 106-107（`pinned_manifest_url` 第二处 `urlparse` try/except）；`runtime_config.py` 10-11（`import fcntl` 回退分支）；`session_context.py` 212（`setup_slice_mode` 中 `_slice_total <= 0` 早退）；`ott_rule_interpreter.py` 396（`_pin_url` 的 `outcome.kind!= "pinned"` 回原 URL）；`manifest.py` 382（`_normalize_source` 末尾 `return None`）；`normalize.py` 155（`is_valid_ipfs_cid` 中 `raw[0]!= 0x01` 守卫）；`open_library_model.py` 179（`data()` 末尾 `return None`）；`text_load_coordinator.py` 436（`load_random_slice` 重置后 `if not unvisited: return`）；`char_stats_service.py` 1164->1162 弧（`get_slow_entries` 第 3 步 `if ch in slow_data:` 的假分支）。
- 分类结论（本轮复核，证明均已发表在先 ADR，本轮只复核不重证）：
- **8 处严格不可达**：`pinning.py` 106-107、`ott_rule_interpreter.py` 396、`text_load_coordinator.py` 436（ADR-548“不可达定性”）；`char_stats_service.py` 1164 弧、`manifest.py` 382、`normalize.py` 155（ADR-550“不可达定性”，其中 normalize 有长度 2–4 全量 + 长度 5–10 各抽 20000 的实测枚举）；`session_context.py` 212、`open_library_model.py` 179（ADR-551“不可达定性”）。本轮复核三处证明的前提在当前代码中仍成立（行号与 ADR-612 轮报告一致；normalize 的位运算结论本轮另做 Python 实测复核：`baf` / `bafkreigh2akiscaild` / 完整 CIDv1 三例解码首字节均为 `0x01`）。
- **1 处平台分支**：`runtime_config.py` 10-11（Windows 无 fcntl 时的回退）：Linux 环境永不执行；行为已由 ADR-558 的子进程测试证明（挡住 fcntl 导入后 `rc.fcntl is None`），另有 ADR-559 的 monkeypatch 测试锁 `fcntl is None` 时写盘照常（跳过加锁、原子写回）。
- 本轮缺口的意义：这 9 处之后，src/ 不再有任何**可达**未覆盖代码——剩余缺失全部是已证不可达或平台分支。本轮是该收口线的终点：此后 src/ 计量为 100%（可达代码全覆盖 + 9 处 pragma 排除，逐条列明）。

## 决定

1. **生产代码只加 9 处 `# pragma: no cover` 注释，零行为变化**（每处注释只引已发表的定性 ADR，不重复证明）：
- `pinning.py:106`（`except (ValueError, OSError):` 行）：`# pragma: no cover - ADR-548 已证不可达`。
- `runtime_config.py:10`（`except ImportError:` 行）：`# pragma: no cover - Windows 平台分支，见 ADR-558`。
- `session_context.py:211`（`if self._slice_total <= 0:` 行）：`# pragma: no cover - ADR-551 已证不可达`。
- `ott_rule_interpreter.py:395`（`if outcome.kind!= "pinned":` 行）：`# pragma: no cover - ADR-548 已证不可达`。
- `manifest.py:382`（`return None` 行）：`# pragma: no cover - ADR-550 已证不可达`。
- `normalize.py:154`（`if not raw or raw[0]!= 0x01:` 行）：`# pragma: no cover - ADR-550 已证不可达`。
- `open_library_model.py:179`（`return None` 行）：`# pragma: no cover - ADR-551 已证不可达`。
- `text_load_coordinator.py:435`（`if not unvisited:` 行）：`# pragma: no cover - ADR-548 已证不可达`。
- `char_stats_service.py:1164`（`if ch in slow_data:` 行）：`# pragma: no cover - ADR-550 已证不可达`。
- 放置规则（本轮实测验证，见“验证”）：pragma 写在复合语句的头行（`if` / `except`）时排除整块体与未走完弧；写在裸 `return` 行时排除该行与末尾回落弧。注释须短：初版长注释使行超 88 列，ruff format 要求拆开 `except (...)`，已缩短为只引 ADR 的短注释（仓内先例 `snapshot_schedule.py:77` 同款短注释）。
2. **新测试 `tests/test_adr613_src_gaps.py` +15 则**，分 8 组——只锁各 pragma 邻域的**可达**行为（不可达行本身不写测试，ADR-551 同款）：
- A pinning ×2：A1 raw URL + 合法 ref → ref 替换、query/fragment 保留；A2 非法 ref / 非 raw 形态 → None。
- B session_context ×1：`setup_slice_mode("abcde", 2, …)` → 3（向上取整）、`("abcd", 2)` → 2。
- C interpreter ×1：`_pin_url("http://example.com/manifest.json", …)`（DNS mock 为 93.184.216.34）→ `http://93.184.216.34:80/manifest.json` + `Host: example.com`，原请求头保留。
- D manifest ×5（parametrize）：五种 kind 各自归一化为含正确 `type` 的 dict。
- E normalize ×2：codec raw（0x55）合法 CIDv1 → True；multihash sha2-512（0x13）+ 64 字节摘要 → True。
- F open_library_model ×2：同一组两条目，表头行与条目行的 18 个 role 各回确定值；未注册 role → None（`name is None` 早退，与 179 行末尾回 None 同值不同路）。
- G coordinator ×1：total=2、全部访问过时重置已访问集，只剩当前片之外的 1 个可选项 → 确定性选 2。
- H char_stats ×1：`get_slow_entries("慢字好", phrase_positions={0})` → 词组条目（慢，1.2）与逐条条目（字，1.5）都在，返回按耗时降序。
- 夹具：`_qapp`（`test_adr551` 同款，`QCoreApplication.instance()` 复用）；`_mock_dns`（ADR-548 同款，`socket.getaddrinfo` 固定为 93.184.216.34）；`_cid`（ADR-547 同款手工拼 CIDv1）；`_e` / `_make_bridge` / `_make_coordinator`（分别复 `test_open_library_model.py` 与 `test_adr545_src_gaps.py` 的同款 helper）。
3. **变异探针 `hidden_files/probe_adr613_src_gaps.py`**：8 个，抓获 8，预期无操作 0，问题 0（日志 `hidden_files/probe_adr613_src_gaps.log`）；探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。探针后导入验证通过；探针后目标测试重跑 15 passed（防 stale.pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。runtime_config 无探针：fcntl 分支无新增测试（行为见 ADR-558 / ADR-559）。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试 15 passed；定向覆盖跑（366 则：新测试 15 则 + 九模块既有测试文件 351 则）后 9 处全部消除——`open_library_model.py` 100%；其余 8 文件的缺失表里 9 处行/弧均不再出现（各文件 Stmts 下降数与排除行数一致：pinning 60→58、runtime_config 911→909、session_context 317→315、interpreter 188→186、manifest 215→214、normalize 132→130、open_library 225→224、coordinator 413→411、char_stats 454→451）。
- ruff check 全仓通过；ruff format --check 通过（初版 7 文件待格式化：长注释行超 88 列致 `except (...)` 需拆分；已缩短注释 + `ruff format` 测试文件后复查通过，目标测试重跑 15 passed）。
- 变异探针 `hidden_files/probe_adr613_src_gaps.py`：8 个，抓获 8，预期无操作 0，问题 0（日志 `hidden_files/probe_adr613_src_gaps.log`）；探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。探针后导入验证通过（8 文件模块均可正常导入）；探针后目标测试重跑 15 passed（防 stale.pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。
- 全量（覆盖跑）：10733 passed / 0 failed / 1 warning（上轮 10717 passed / 1 failed；总数 +15 恰为本轮新增测试；上轮唯一的失败是 `test_every_scenario_passes` 的 `app-typing-keyboard-nav` 场景抖动，本轮同场景通过——与 ADR-612 的“既有环境性抖动”判定一致）。compare_full_run.py 对空基线报新增失败 0。唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：src/ 整体 **100%**（19785 句 / 0 缺失 / 5940 分支 / 0 未走完弧）；9 文件全部 100%（`session_context.py` 315 句、`runtime_config.py` 909 句、`char_stats_service.py` 451 句、`ott_rule_interpreter.py` 186 句、`manifest.py` 214 句、`normalize.py` 130 句、`pinning.py` 58 句、`open_library_model.py` 224 句、`text_load_coordinator.py` 411 句）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-612 轮相同；初版 13 通过 / 1 错误是 ADR 索引未重生成，`regen_adr_index.py --apply` 后复验通过）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- pragma 排除本身不被测试锁定：若有人误删 pragma，覆盖率报告会重新报出缺失——全量报告即守门人；删除 pragma 的提交会在全量比对中显形（缺失行重现）。
- `runtime_config.py` fcntl 分支仍只在子进程中验证（ADR-558）：进程内 reload 会重建模块级 dataclass，旧引用与新类 `isinstance` 错位，可能污染 10k+ 用例的全量套件，故不改。
- src/ 100% 的口径是“可达代码全覆盖 + 9 处 pragma 排除”：9 处排除逐条在“背景”列明出处与证明，不是无解释的豁免；其中 8 处为已证不可达、1 处为平台分支。
- 下轮候选：本收口线已终点；下一里程碑由下轮按全量报告重排（若全量 100% 保持，可转向其他自找工作）。

## 决策记录

- **为什么用 pragma 而不是删除**：ADR-548/550/551 对其中 8 处已明确决定“纵深防御，不删”；其中 5 处（pinning try/except、interpreter 安全回退、normalize 校验守卫、coordinator 防御、char_stats 守卫）删掉会削弱未来防御——若前置不变式被后人改动，守卫是最后一道防线；其余 3 处（session_context、manifest、open_library 末尾 return）删除后行为恒等、只丢显式意图。统一用 pragma：既保住防御代码与既有决定，又让计量诚实。ADR-612 的死分支是另一类（意图正确但永远走不到的 bug，修法是让它走得到）；本轮 9 处是意图已由前置条件保证的防御，修法是让计量承认它。
- **为什么不用进程内 reload 覆盖 fcntl**：reload 会重建模块级 dataclass，旧引用与新类 `isinstance` 错位，可能污染全量套件；ADR-558 的子进程方案已证明行为，计量上 pragma 是平台分支的标准做法（仓内先例 `snapshot_schedule.py:77`）。
- **为什么新测试只锁邻域行为**：不可达行本身不可写测试（ADR-551 同款）；邻域行为锁是回归网——未来改动破坏不变式时，测试先失败（探针 8/8 已证网眼有效）。
