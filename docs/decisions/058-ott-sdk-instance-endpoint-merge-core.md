# ADR-058: OTT SDK 抽取第三十七批——实例端点合并纯核心（Phase 3b-part37）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

ADR-057（动态源条目装饰）落地后，
`integration/ott_federation_provider.py` 里
`_build_instance_client` 的同 authority 合并分支仍是一段
纯计算：跨订阅出现同一 authority 时，把后一订阅的
endpoint 合并进已建 `_InstanceClient`（去重、补 profile
声明、按 priority 重排）。该合并不碰网络、缓存与客户端
构造，只做列表与 profile 映射运算，符合 ott_sdk 收敛
口径；抽成纯函数后，合并语义（含两处边缘口径）由一处
实现保证，后续改动不再有调用方与 SDK 两处漂移的风险。

## 决策

- `ott_sdk/federation.py` 新增 `merge_instance_endpoints(
  existing_endpoints, incoming_endpoints)`，返回
  （合并后按 priority 升序、缺省 1 的新列表，仅新追加 url
  的 `url → profile` 声明映射）：已有 url 跳过（其
  priority 与 profile 声明不被 incoming 覆盖）；新 url
  追加并经 `normalize_endpoint_profile` 补声明（非法归
  None）；入参列表本身不改动（端点 dict 对象共用），
  返回新列表。
- `integration/ott_federation_provider.py` 改为薄壳：
  `_build_instance_client` 的合并分支只剩一行纯函数调用
  加切片赋值写回自有列表（`existing._endpoints[:] =
  merged`，保持列表对象身份）与 `_profiles.update(
  new_profiles)`；此前因合并分支而引入的
  `normalize_endpoint_profile` 导入随之删除（无其他
  使用处）；客户端构造与缓存读写仍在调用方。
- `sort_endpoints_by_priority` 的文档注释同步修正：合并
  分支不再“原地排序”，改为以切片赋值写回
  `merge_instance_endpoints` 返回的已排序新列表。
- `tests/test_ott_sdk_federation_instance_merge.py` 新增纯
  函数测试（不引 integration、不做磁盘 IO 与网络）：
  新 url 追加 + priority 重排 + profile 声明归一化 /
  已有 url 跳过且 profile 映射不含已有 url /
  incoming 内重复新 url 两次追加且 profile 以后一次为准 /
  空 incoming 返回已排序副本且入参不改动 /
  priority 相等时稳定排序保持原有相对顺序。
- 调用方合并分支另以一次性冒烟脚本验证（未入仓）：
  用 `object.__new__` 绕开 `OttFederationProvider.__init__`
  构造合并分支所需的最小对象，断言返回 authority、
  写回后的端点顺序与 `_profiles`（已有声明不被覆盖、
  新声明正确补入）均与原分支一致。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `seen` 只按合并前已有的 url 建表，循环内不补：
  incoming 内重复出现的新 url 会两次追加，profile 映射
  以后一次为准，与原分支逐字一致。
- 已有 url 的 incoming 条目整体跳过，其 profile 声明
  不覆盖已有映射（即使 incoming 声明了不同的 profile）。
- url 按 `ep.get("url")` 原样取键（缺失时为 None），
  与原分支一致，不在此处跳过空 url；排序键仍为
  `e.get("priority", 1)`，不做 None 归一化。

## 验证

- 目标测试：`tests/test_ott_sdk_federation_instance_merge.py` +
  `tests/test_ott_sdk_federation_source_entries.py` +
  `tests/test_ott_sdk_federation.py` +
  `tests/test_ott_bridge_federation.py` +
  `tests/test_ott_rule_federation.py` +
  `tests/test_ott_script_federation.py`，80 项通过
  （其中新文件 3 项）。
- 全量（仅排除 `tests/ui_probe`，因 pytest-qt 插件本身在缺 libEGL
  时 configure 失败，故加 `-p no:pytest-qt --continue-on-collection-errors`）：
  25 failed、1488 passed、4 skipped；与 part36 基线
  （`hidden_files/full_run_part36.txt`，25 failed、1485 passed、
  4 skipped）逐项比对：失败 ID 集完全一致，新增失败为零，
  passed 增量即本批 3 项新测试；剩余 25 项既有失败
  （builtin_default_source / container_adapters /
  ott_rule_interpreter JSON 深度守卫 / update_checker）与基线一致，
  故不带红。
- ruff：改动模块与新文件 `ruff check` 仅 1 项 E402（中途
  import，part15 遗留、HEAD 基线复核同样存在，与本批无关，
  新测试文件 0 项）；`ruff format --check`（改动文件）全过。
- ARCHITECTURE.md 同步：目录树 ott_sdk 段追加“实例端点
  合并纯核心”，函数归属表新增对应行（ADR-058）。
