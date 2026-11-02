# ADR-191: Phase 24-part2——按日明细删除设置页入口

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

Phase 24-part1（ADR-190）把“删除几天日行”补成了一等能力，但
只落在 Service + CLI：设置页用户在传输卡看到重叠预警、或发现
某几天日行是错的之后，仍须切到 CLI 做 daily-delete。恢复卡
（ADR-184）已证明了设置页接线的固定模式：预览 → 确认对话框
→ 真实写盘，三路专用信号、不复用导入侧 failed。本轮把删除
按同一模式接到设置页，不新增任何统计口径、载体格式、合并
语义与回执规则；Service 方法（preview_daily_delete /
delete_daily_detail_range）已由 part1 落地并覆盖，本轮生产
代码只加 Adapter / Bridge 转发与 QML 卡片。

## 决策

- Adapter 新增 `previewDailyDetailDelete(start, end)` /
  `deleteDailyDetail(start, end)` 与 deletePreviewed / deleted /
  deleteFailed 三路信号：无服务或区间非法发 failed 且零写盘；
  预览直通 Service preview（不 flush、不写库、不动回执与账本），
  无日仓时仍发 previewed 但 daily_repository 为 False；删除直通
  Service delete（先校验、确认 replace 能力、再 flush、原子替换），
  回执与账本一律不动。
- Bridge 转发三路信号，提供 `previewCharStatsDailyDetailDelete`
  / `deleteCharStatsDailyDetailFrom` 两个槽：日期由 QML 文本框
  传入，无需文件对话框（删除的输入是起止日期，不是文件，这点
  与恢复卡不同）；确认对话框确认后才调删除槽。
- QML 在恢复卡后新增“按日明细删除”卡（起止日期框
  YYYY-MM-DD 闭区间 + 预览按钮 + 状态行）与确认对话框（明示
  区间、区间内现有行数、有记录的天；同时明示回执与账本不动、
  删除不是撤销导入、删后重导同一文件仍被回执挡住）；无日仓时
  预览不弹确认对话框，状态行明示不可用。卡片与对话框双双提示
  删前备份链：先用传输卡导出该区间备份，删错后可用恢复卡把
  备份写回该区间——这是 ADR-190 “删除可逆”在设置页的唯一
  落点，删除本身不写恢复前备份（与恢复卡不写恢复前备份同理：
  备份的动作属于调用方事先导出，不属于删除操作本身）。
- 预览与删除报告的行数口径差额仍只有一处来源（ADR-190 已定）：
  预览不 flush、会话内未落库的当日行不在计数内，删除报告才是
  权威值；QML 属性注释与 Adapter docstring 均重申此点，确认
  对话框展示的是预览值，删除成功后的状态行展示删除报告值。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 Service 删除语义、载体格式、指纹算法、加法合并、账本与
  回执的记账时机；不做回执删除 / 编辑，不做删除前自动备份
  （备份是调用方事先导出的动作，不是删除操作的内置步骤）。
- 不做多设备水位同步：删除是纯本机区间操作，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase24_part2_daily_delete_qml_entry.py`
  （Adapter 无服务失败 / 预览删除闭环且区间外行不动 / 删除后
  回执保留且重导仍挡 / 非法区间零写盘 / 无日仓预览退化且删除
  失败 / 无 replace 能力仓库删除失败；QML 卡片对话框处理器与
  备份提示、Bridge / Adapter / Service 接线、ADR 存在）。
- 相关既有组（Phase 24-part1、Phase 21-part1、Phase 23 收口、
  Phase 22 收口）与新组合计 54 项全过；ruff check/format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2488 通过 / 26 失败 / 3 错误（较 Phase 24-part1 收口恰好
  +9，等于本轮新增的 9 项测试）；失败与错误节点 29 项全部是基线
  已有节点，新增失败为 0，基线另有 5 项现已通过（ui_probe 隔离
  / 冒烟 / 场景自检类，与 ADR-185–190 的收口比对一致）。

## 后续

- Phase 24-part2 完成；“预警后纠错”至此在设置页完整闭环：
  传输卡预警 → 删除卡预览 → 确认删除 →（删错时）恢复卡写回
  事先导出的备份。Phase 24 的收口门禁（part3）待后续轮次；
  下一阶段候选仍是多设备水位同步（须先定设备维度增量口径）
  与 52dazi 官方格式迁移（仍被用户决策阻塞），均不在本轮立项。
