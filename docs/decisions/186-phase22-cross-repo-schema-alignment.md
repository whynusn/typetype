# ADR-186: Phase 22-part1——跨仓 schema 对齐恢复（协议仓 spec/ 拆分后的路径漂移修复 + hub 构建产物实测）

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

Phase 21 已收口（ADR-185），按日链路在设置页与 CLI 上闭环；下一阶段
候选（多设备水位同步、52dazi 官方格式）均被决策阻塞：前者须先定设备
维度增量口径，后者仍待用户决策（见 ADR-185“不做的事”），本轮均不
擅自立项。实地核对 git log 后，立项一个不涉统计口径与合并语义的
跨仓回归：协议仓 open-typing-texts 在 2026-10-24 规范拆分
（`7f1522b`）中把 schemas/ 整体迁入 spec/schemas/，旧 `schemas/` 路径
已不存在，但 typetype 侧两处跨仓测试仍指旧路径，导致权威 schema 校验
静默跳过——全量测试的 4 项 skipped 恰好就是这 4 项：

- `tests/test_ott_repo_manifest.py` 三项：`test_validate_output_conforms_to_official_schema`、
  `test_validate_directory_output_conforms_to_schema`、
  `test_validate_ott_script_output_conforms_to_v11_schema`
  （共用 `OTT_REPO_SCHEMA_PATH = <兄弟仓>/schemas/ott-repo.schema.json`）
- `tests/test_ott_hub_integration.py` 一项：`test_hub_manifest_valid_against_vendored_schema`
  （内联同款旧路径，找不到即 `pytest.skip`）

跳过是静默的：全量仍绿、基线比对只看失败集，schema 漂移从此无人
察觉。同一时期 hub 仓（ott-source-hub `89e57d8`）改为 adapter 包为
唯一事实来源、ott-repo.json 为构建产物，typetype 的 vendored fixture
（`tests/fixtures/hub/ott-repo.json`）与 live 产物之间也没有任何比对，
fixture 过期同样是静默的。

## 决策

- schema 解析改为三级兜底（两文件同款逻辑，各自独立、不跨测试文件
  import）：首选 `spec/schemas/ott-repo.schema.json`（协议仓 spec/README
  声明的权威位置），其次旧 `schemas/`（老检出兼容），最后在兄弟仓内
  全仓搜索 `ott-repo.schema.json`（排除 `.git`）；兄弟仓不存在时仍按
  旧规则跳过（CI 无兄弟仓时不强制失败）。
- 新增守卫测试（两文件各一）：兄弟仓在场但三路都解析不到 schema 时
  显式失败，文案直指“路径已漂移，须先修复解析路径再谈跳过”——
  下一次路径迁移再发生时，报红的是守卫本身，而不是悄悄少跑 4 项。
- 新增 live hub 产物实测（只读兄弟仓，不改 hub、不在 hub 仓提交）：
  `test_live_hub_manifest_matches_vendored_fixture` 断言 live
  `ott-source-hub/ott-repo.json` 与 vendored fixture 全 JSON 相等，且
  live 产物通过 `validate_repo_manifest`（version 1.1，源类型恰为
  ott-rule / ott-bridge / ott-script）；`test_live_hub_manifest_passes_official_schema`
  断言 live 产物通过协议仓权威 schema。兄弟仓缺席时这两项按旧规则跳过。
- 本轮实测确认：live 产物与 fixture 全等，无需更新 fixture；hub 侧
  `tools/hub.py validate / build --check / verify` 亦全过（签名有效、
  zenquotes 脚本 checksum 一致），但那是 hub 仓自带检查，本轮只作
  佐证、不纳入 typetype 提交。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本轮只改两处测试文件 + ADR + ARCHITECTURE.md 同步，
  `src/`、QML、CLI、载体格式、指纹算法、合并语义一行未动。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，不
  尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：26 失败 / 3 错误仍是既有基线节点（update_checker 的
  httpx 代理环境解析、ui_probe 环境类），本轮新增失败为 0，不借机
  扩大范围；多设备水位同步与 52dazi 官方格式仍按 ADR-185 阻塞处理。
- 不把 live hub 产物改写进 fixture：本轮 live 与 fixture 全等，故无
  写盘动作；将来不一致时，应由人工确认 hub 产物变更合理后再同步
  fixture，而不是让测试自动覆盖。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：`tests/test_ott_hub_integration.py` 8 项（含恢复的
  权威校验、新增守卫与 2 项 live 产物测试）+
  `tests/test_ott_repo_manifest.py` 含 3 项恢复的跨仓校验与新增守卫 +
  `tests/test_ott_sdk_hub_client.py`，三组合计 69 项全过；其中
  schema / live 子集 9 项单列复核全过。
- ruff check / format 通过（项目 .venv 内 pin 的 ruff；本轮两文件
  经 `ruff format` 后复核通过）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2430 通过 / 26 失败 / 3 错误，跳过 0 项（上轮 4 项 skipped
  已全部恢复为通过）；失败与错误节点 29 项 vs 基线 34 项，按节点
  比对新增失败为 0；29 项全部是基线已有节点，基线另有 5 项现已通过
  （ui_probe 隔离 / 冒烟 / 场景自检类，与 ADR-185 的收口比对一致）；
  唯一类别变化的节点仍是 `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
  （基线为 ERROR，现为 FAILED），为同一基线节点、既有环境性问题，
  与本轮零生产代码改动无关。
- 通过数较上轮 2422 增加 8，恰好等于 4 项恢复 + 2 项守卫 + 2 项
  live 产物测试，账目对得上。

## 后续

- Phase 22-part1 完成；Phase 22 的收口门禁（part2）待后续轮次：
  实地审计本轮范围（schema 解析三级兜底、守卫、live 产物比对）后
  宣告 Phase 22 完成，不在本轮提前宣告。
- 多设备水位同步（须先定设备维度增量口径）与 52dazi 官方格式迁移
  （仍被用户决策阻塞）继续作为后续候选，不在本轮立项。
