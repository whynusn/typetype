# ADR-599: source_status_store.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`source_status_store.py` 剩余单点盲区目标测试收口（`tests/test_adr599_src_gaps.py` 新增 19 则）；生产代码零改动；QML 一字未动
> 前置：ADR-598（其“下轮候选”点名 source_status_store.py；本轮按 ADR-598 轮全量报告重排，source_status_store.py 以 22 行缺失 + 8 未走完弧居全仓之首，先收口）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-598 轮）显示 `src/backend/integration/source_status_store.py` 75%（94 句 / 22 缺失 / 8 未走完弧），为全仓 src/ 缺失最多。既有测试（`tests/test_source_status_store.py` 5 则 + snapshot_catalog 相关 57 则）只覆盖成功路径与两条容错路径（文件缺失、损坏 JSON）；`__init__` 的 OSError 降级、`list_all` 的五条跳过/兜底分支、`remove` 的两条守卫、`update` 的空 authority / repo_id / repo_url / 写盘 OSError 从未被驱动。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。`SourceStatusStore` 只依赖 `pathlib` / `json` / `hashlib` / `time` 与注入的目录路径，全部以 `tmp_path` 真实文件系统驱动，无真实网络、无 Qt 调用、无平台分支；OSError 注入只走 `Path` 子类替身（mkdir / exists / replace）或真实文件系统形态（目录占位触发 `unlink` 的 `IsADirectoryError`），不改生产代码。定向覆盖跑（仅本文件 + 相关测试）复现了与全量报告完全一致的缺失清单（22 行），无报告外追加行。
- 本轮缺口逐项（ADR-598 轮全量报告），按函数分组：
- `__init__`：29-31（mkdir 失败的 OSError 降级）。
- `get`：51（JSON 非 dict 的兜底）。
- `list_all`：60（根目录不存在）、63（glob 条目非文件）、67-68（单文件读/解析失败跳过）、70（内容非 dict 跳过）、73（无 authority 跳过）、75-76（外层 OSError 兜底）。
- `remove`：81-82（空 authority 早退）、84-86（unlink 失败静默）。
- `update`：127（空 authority 早退）、160（repo_id 元数据）、164（repo_url 元数据）、175-176（写盘 OSError 静默）。
- 8 条未走完弧正好对应 8 处 `if` 的未走真值侧：50（get 非 dict）、59（list_all 根缺失）、62（list_all 非文件）、69（list_all 内容非 dict）、71（list_all 无 authority）、126（update 空 authority）、159（repo_id）、163（repo_url）；每条弧都通向一条缺失行，覆盖 22 行即全部闭合。
- 另补三条报告未列为缺失、但分支未锁死的默认：`get` 的损坏 JSON（B4，锁 `except` 的 JSONDecodeError 路）、`get` 的 dict 缺 authority（B3，锁 `setdefault` 的填充行为）、失败更新的默认文案与计数（N1，锁 `or "刷新失败"` 两路与 `failures += 1`）。

## 决定

1. **新测试 `tests/test_adr599_src_gaps.py` +19 则**，分 8 组：
- A `__init__` OSError 降级 ×1：mkdir 抛错仍构造成功、mkdir 确被调用、get 退化为 unknown（A1，29-31）。
- B `get` ×4：列表 JSON（B1，51）、字符串 JSON（B2，51）、dict 缺 authority 时 `setdefault` 补齐（B3，52）、损坏 JSON（B4，48-49）。
- C `list_all` 根目录缺失 ×1：删根目录后返回 `{}`（C1，60）。
- D/E/F/G `list_all` 单条跳过 ×5：目录占位条目（D1，63）、损坏文件（E1，67-68）、非 dict 内容（F1，70）、`{}`（G1，73）、`{"authority": ""}`（G2，73）；每则均配一个有效 a2，证明其余条目不受影响。
- H `list_all` 外层 OSError ×1：`_root.exists()` 抛错返回 `{}`（H1，75-76）。
- I/J `remove` ×3：空 authority 时哨兵文件 untouched（I1，81-82）；目录占位时 unlink 失败不抛错、目录仍在（J1，84-86）；持久化文件正常删除（J2，84）。
- K `update` 空 authority ×1：不产生任何文件（K1，127）。
- L `update` 元数据 ×1：ok 更新带 repo_id / repo_url / label / type / name，落盘文件直读含 authority（L1，160、164；另锁 ok 分支的 message 清空、last_success_at、失败清零）。
- M `update` 写盘 OSError ×1：`replace` 抛错不抛错、目标文件不存在（M1，175-176）。
- N 失败更新默认 ×1：无 message、无 checked_at 时 message/last_error 均为“刷新失败”、连续失败 1、last_checked_at > 0 且等于 last_error_at（N1，147、150、143、128）。
2. **测试夹具**：`_store()` 构造仓储；`_write_raw()` 向 `_path(authority)` 直写原始 JSON；OSError 注入分两类——`Path` 子类替身覆盖模块内 `Path` 名（A1 的 mkdir 抛错并记调用、H1 的 exists 抛错、M1 的 replace 抛错），与真实文件系统形态（D1/J1 的目录占位，`unlink` 触发 `IsADirectoryError`）。
3. **覆盖率**：`source_status_store.py` 75%→100%（94 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 19 passed（0.27s）；定向覆盖跑实测 0 缺失、0 未走完弧，与全量报告一致，无报告外追加行。
- ruff check 与 format --check 全仓通过（目标测试文件一次成型，无需整理；869→870 文件）。
- 变异探针 `hidden_files/probe_adr599_src_gaps.py`：30 个，抓获 28，预期无操作 2，问题 0（日志 `hidden_files/probe_adr599_src_gaps.log`）。首轮 28/28 中 P22 漏网、P28 锚点计数 2 跳过；修正后复跑 28/28 均为 exit=1 行为级抓获；探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。
- 全量（覆盖跑，648.72s）：10468 passed / 0 failed / 1 warning（上轮 10447 passed / 2 failed；总数 10468 = 10447 + 19 新增 + 2（上轮 test_adr480 时序 artifact，本轮索引先 `--apply` 后通过），吻合）。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：source_status_store.py 75%→100%（22→0 缺失、8→0 未走完弧）；src/ 整体 99%（199→177 缺失、72→64 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-597/598 轮相同）。

## 已知局限

- 各测试只锁 `source_status_store.py` 的分支逻辑，不覆盖 Qt 侧源组头展示（上层 Adapter 职责）与真实磁盘故障（只读挂载、磁盘满），OSError 注入以替身与目录占位模拟。
- 两处防御性冗余经探针证实为行为等价、无法以黑盒测试区分，已记为预期无操作：P06（`list_all` 的 `is_file` 守卫——打开目录同样触发 `IsADirectoryError` 后由内层处理跳过）；P22（`update` 的 `setdefault("authority", …)`——`get` 已保证 `current` 恒含 authority，167 行永不生效）。两者均保留：删改生产代码不在本轮口径内，且冗余本身无害。
- `update` 的 tmp 残留文件（`replace` 失败后 `.tmp` 文件留在盘上）不在断言口径内：失败写盘本就允许残留临时文件，由后续成功写盘覆盖。
- 下轮候选：按全量覆盖报告 src/ 缺失最多者点名（本轮全量报告：secure_storage.py 23 行、api_client.py 21 行、smart_router.py 20 行、file_segment_provider.py 18 行、wenlai_gateway.py 17 行、ott_client.py 10 行 + 17 未走完弧，均需先分类可测与平台/网络残留）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`source_status_store.py` 的 22 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现——P06/P22 证实的防御性冗余除外，已记入已知局限。
- 缺失清单以实测为准、不以报告清单为限（ADR-592 H2 同款结论）：本轮定向覆盖跑（仅本文件 + 相关测试）实测 22 行缺失，与全量报告一致，无报告外追加行；B3/B4/N1 是报告清单之外、人工走查发现的未锁死分支，同样收口。
- 锚点计数须防子串误判（P28 教训）：8 空格锚点会命中 16 空格同文本行的子串，计数为 2 而跳过；多行锚点须带上一行加以区分（`data = json.load(f)` + `except …`）。
- 预期无操作不是探针失败：P06/P22 的行为等价经逐项论证（打开目录必进内层 OSError 处理；`get` 已保证 authority），记为预期无操作而非漏网；若未来重构使两处可区分，探针应改为抓获。
- 索引 `--apply` 必须在全量跑之前完成（ADR-598 教训）：先写 ADR 文档、跑 `--apply`，再启全量。
