# ADR-184: Phase 21-part1——按日明细恢复设置页入口

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 20（ADR-182 / ADR-183）把按日区间恢复闭环落在 CLI：restore /
daily-import 加 --backup-to、新增 daily-restore 与仓库
replace_daily_range，收口时明言“设置页侧导入 / 恢复卡片的备份
入口仍属后续候选”。此前设置页只有传输卡（导出 / 预览导入）与
回执卡：用户在设置页导错按日明细后，只能切到 CLI 做 daily-restore，
且导入确认对话框还写着“不设备份（备份的日明细同样只能加法导入，
起不到回滚作用）”——这句话在 daily-restore 落地后已过时：导入前
导出的本机明细恰好就是 daily-restore 的合法输入。本轮不新增任何
统计口径、载体格式、合并语义与回执规则：只把既有 CLI 恢复能力
接到设置页，并修正那句过时文案。

## 决策

- Service 新增 `preview_daily_restore` / `restore_daily_detail`，
  与 CLI daily-restore 同款语义：载体先经 daily_detail_from_dict
  整包校验（非法即 ValueError、零写盘），再 flush、经仓库
  replace_daily_range 在同一事务内删旧行 + 写载体行（载体行集
  为空即清空该区间）；预览只算声明区间与本机现有行数，不写盘。
- 恢复的边界与 CLI 一致，必须说准：回执表与账本表一律不动，
  累计快照表与同步水位一律不动；恢复只改日行，不删除“曾经导入
  过”的事实，恢复后重导同一文件仍被回执挡为 already_imported；
  恢复不是撤销导入——恢复是“把区间日行写回载体值”。
- Adapter 新增 `previewDailyDetailRestore` / `restoreDailyDetail`
  与 restorePreviewed / restored / restoreFailed 三路信号：失败走
  恢复专用 restoreFailed 信号，不复用导入侧 failed，以免失败文案
  写到传输卡状态行；无日仓能力的仓库恢复时 ValueError、发 failed。
- Bridge 转发三路信号，提供 `restoreCharStatsDailyDetail`
  （系统文件对话框，只选文件不恢复）、
  `previewRestoreCharStatsDailyDetailFrom` /
  `restoreCharStatsDailyDetailFrom`（供测试与程序化调用）。
  按日恢复不写恢复前备份——与快照恢复不同：恢复的输入文件本身
  就是导入前导出的备份，恢复前如需留档应先用传输卡导出当前区间。
- QML 在传输卡后新增“按日明细恢复”卡（预览按钮 + 状态行）与
  确认对话框（明示声明区间、载体行数、本机现有行数、回执与账本
  不动）；无日仓能力时预览不弹确认对话框，状态行明示不可用。
- 导入确认对话框与 Adapter / Bridge 的相关 docstring 同步修正：
  不再说“不设备份”，改为“导错后的补救是恢复卡（导入前先导出
  本机明细作备份，再用按日明细恢复写回该区间）”。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改载体格式、指纹算法、加法合并语义、账本与回执的记账时机；
  不做回执删除 / 编辑，不做导入侧区间重叠检测。
- 不给按日恢复再加 --backup-to 式恢复前备份：恢复本身就是补救
  路径，调用方如需恢复前留档可用传输卡先导出。
- 不做多设备水位同步：回执仍是导入方本地事实记录，不是设备维度
  水位（ADR-179 的边界至今有效）。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不碰 main 分支与另外两仓（open-typing-texts / ott-source-hub）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase21_part1_daily_restore_qml_entry.py`
  12 项（Service 预览 / 区间替换 / 回执保留与重导仍挡 / 空载体
  只清区间 / 非法载体零写盘 / 无区间恢复能力仓库报错；Adapter
  无服务失败 / 预览恢复闭环 / 坏文件与坏载体失败且零写盘；
  QML 卡片对话框处理器与过时文案消除、Bridge / Adapter /
  Service 接线、ADR 存在）+ 既有 Phase 20 / 19 / 18 收口组全过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2414 通过 / 26 失败 / 4 跳过 / 3 错误；失败与错误节点
  29 项 vs 基线 34 项，新增失败为 0，29 项全部是基线已有节点，
  基线另有 5 项现已通过（ui_probe 隔离 / 冒烟类，与 ADR-178–183
  的收口比对一致）。中途曾出现 1 项新增失败，是 Phase 11 收口
  测试锁死的旧断言（确认对话框须含“不设备份”），本轮语义已按
  ADR-184 有意取代该说法，故同步更新该断言为“对话框须指明
  恢复卡补救路径”，更新后该测试通过，最终比对新增失败为 0。

## 后续

- Phase 21-part1 完成；设置页按日链路至此覆盖导出 / 导入 / 恢复 /
  账本 / 回执，CLI 备份恢复闭环在设置页有了入口。
- 下一阶段候选仍是多设备水位同步（须先定设备维度增量口径）与
  52dazi 官方格式迁移（仍被用户决策阻塞），均不在本轮立项；
  Phase 21 的收口门禁（part2）待后续轮次。
