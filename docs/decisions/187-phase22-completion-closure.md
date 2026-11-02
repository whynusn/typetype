# ADR-187: Phase 22-part2——Phase 22 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

Phase 22 只有 part1（ADR-186）：协议仓 2026-10-24 规范拆分后，
typetype 两处跨仓测试仍指已不存在的 schemas/ 旧路径，致 4 项
权威 schema 校验静默跳过；修复为 spec/schemas/ 优先、旧路径
兼容、全仓搜索兜底的三级解析，并补两处守卫测试与 live hub
构建产物实测。本轮不新增任何统计口径、载体格式、合并语义
与界面组件：实地审计 part1 既定范围全部落地，把收口不变量
固化为自动化门禁并宣告 Phase 22 完成。编号说明：Phase 22
的 ADR 是连续的——186（part1），本收口为 187。

## 决策

- 宣告 Phase 22 完成：跨仓 schema 对齐至此不再是“碰巧没跳过”，
  而是被门禁锁死的链——两处解析同指同一权威 schema、旧路径
  已死、fixture 与 live 产物全等且双双通过权威校验、权威校验
  本身会咬人、守卫与兜底在源码层面齐全。
- 收口门禁 `tests/test_phase22_closure.py` 固化以下不变量，
  均不联网、不启动 UI：
  两处测试模块的真实 `_resolve_official_schema_path()` 返回同一
  路径且恰为 `spec/schemas/ott-repo.schema.json`；旧
  `schemas/` 目录与旧 schema 文件均已不存在（这正是 part1 之前
  静默跳过的根因，收口必须把“旧路径已死”写进断言，否则将来
  旧路径复活会掩盖优先级反转）；vendored fixture 与 live hub
  构建产物各自通过权威 schema 与 `validate_repo_manifest`
  （版本 1.1、源类型恰为 ott-rule / ott-bridge / ott-script），
  且两者全 JSON 相等；删 sources、改 version 为非字符串、改源
  类型为非法值三项篡改都必须报 `jsonschema.ValidationError`。
- 权威校验“咬人”这一点必须单列说准：`validate_repo_manifest`
  是宽容归一化——缺 sources 补 `[]`、非法源静默丢弃——所以没有
  schema 这一道，漂移的 manifest 照样能“通过”validator。收口
  的意义正在于把严格的那一道（schema）锁死，而不是再宣称
  validator 很严格。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点（update_checker
  的 httpx 代理环境解析、ui_probe 环境类），本轮新增失败为 0，
  不借机扩大范围。
- 不把 live hub 产物改写进 fixture：本轮 live 与 fixture 仍全等，
  故无写盘动作；将来不一致时，应由人工确认 hub 产物变更合理
  后再同步 fixture，而不是让测试自动覆盖（ADR-186 的规则延续）。
- 不做多设备水位同步：仍须先定设备维度增量口径（ADR-185 的
  边界至今有效）。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase22_closure.py` 7 项 +
  既有 Phase 22-part1 三组（hub 集成 / repo manifest / SDK hub
  客户端）全过，证明收口未破坏跨仓校验入口。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2437 通过 / 26 失败 / 3 错误、跳过 0 项（较 part1 的
  2430 通过恰好 +7，等于本轮新增的 7 项收口测试）；失败与错误
  节点 29 项 vs 基线 34 项，按节点比对新增失败为 0，失败节点集
  与 part1 完全一致；29 项全部是基线已有节点，基线另有 5 项现
  已通过（ui_probe 隔离 / 冒烟 / 场景自检类，与 ADR-185–186 的
  收口比对一致）；唯一类别变化的节点仍是
  `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
  （基线为 ERROR，现为 FAILED），为同一基线节点、既有环境性
  问题，与本轮零生产代码改动无关。
- hub 仓只读佐证（不在 typetype 提交内）：`tools/hub.py validate /
  build --check / verify` 全过（签名有效、zenquotes 脚本 checksum
  一致），与 ADR-186 的佐证结论一致。

## 后续

- Phase 22 完成；跨仓 schema 对齐链至此被收口门禁锁死，下一次
  协议仓路径迁移或 hub 重建漂移时，报红的是门禁本身，而不是
  悄悄少跑几项校验。
- 下一阶段候选仍是多设备水位同步（须先定设备维度增量口径）与
  52dazi 官方格式迁移（仍被用户决策阻塞），均不在本轮立项；
  下一 Phase 的立项待后续轮次实地核对 git log 后再定。
