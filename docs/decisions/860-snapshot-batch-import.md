# ADR-860: 多快照批量干跑预览 + 一次合并全部

<!-- 状态: accepted | 决策日期: 2026-12-19 | 最后验证: 2026-12-19 -->

> 日期：2026-12-19 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils.import_expand / cli_args /
> instance_inbox、CharStatsAdapter.importSnapshots、
> 桥接 loadDroppedSnapshotFiles /
> importCharStatsSnapshotsFrom /
> charStatsSyncBatchImported、MainDropImport、
> UploadDropArea、CharStatsSyncSection。无新界面
> 文字类别（R2）：状态行逐份报文件名与报告，是
> 内容本身。

## 盘点结论

导入线逐路打通后（ADR-841–859），快照仍封顶 1：
拖入/粘贴/命令行/文件夹给多份 .json 只预览第一
份、其余静默丢弃（分类单点 IMPORT_KIND_CAPS、
剪贴板分组、拖放回落判定、分组规范化四处同写
1），命令行直给两份快照直接退出 2。用户从另一台
设备拷来一文件夹备份快照，只能一份一份拖、预览、
合并。ADR-859 已记为下一候选。

## 决策

- **封顶 1→20 全口径同步**：分类单点、桥接剪贴板
  分组上限、UploadDropArea 回落判定与回包校验、
  MainDropImport 分组规范化同改 20（与文本队列同
  量级）；命令行直给至多 20 份、超限明说退出 2；
  单实例信箱上限 141→160（文本 20+字体 100+快照
  20+文件夹 20），桥接参数截断同步 160。覆盖层
  读屏名改报实际个数「将预览 N 个快照」。
- **批量预览、一次合并**（不逐个等确认）：快照
  合并是 max 语义、幂等（重复导入 changed 归
  零），且没有文本导入那种逐份编辑（标题/标签）
  需求；逐个等合并/跳过只会把用户钉在设置页。
  故同批快照一次派发批量干跑预览（零写盘），逐
  份结果回齐后用户点一次「导入合并」合全部。
- **适配层批量单点** `importSnapshots(paths,
  dry_run)`：单 worker 顺序逐份读+预览/合并，一
  份读坏/校验坏只记它自己的 error、其余照常，
  结果经新信号 `charStatsSyncBatchImported` 一次
  回齐（results 逐份 path/ok + 报告或 error、
  succeeded/failed 计数）；无服务逐份记 error 回
  齐；整批派发失败（同名在飞/worker 意外）也走
  此信号带 error + 空 results，等待方不靠 60 秒
  超时才推进。参数非法（非列表/空/超 20/路径非
  法/dry_run 非 bool）发单份失败信号整批拒绝、不
  派发。与单份 importSnapshot 共用同名在飞守卫，
  批量与手动单份互斥不并发。
- **桥接两槽**：`loadDroppedSnapshotFiles(urls)`
  只认 file:// 的 .json 至多 20 份、干跑预览、在
  飞时返回 False 不派发（与单份同口径）；
  `importCharStatsSnapshotsFrom(paths)` 合并待合
  并列表。单份槽保留兼容。桥接信号 159→160、槽
  188→190。
- **设置页待合并列表**：pendingSnapshotImportPaths
  逐份进（批量预览成功份、手动单份预览同样进、
  同路径不重复），pendingSnapshotImportPath 恒为
  首项兼容旧承接面；合并一次合全部，成功份出列
  表、失败份保留可重试；状态行逐份一行（文件名
  + 共/新增/变化或失败原因），一份坏看得见是哪
  份、其余照常进列表。
- **分组推进**：MainDropImport 快照阶段走批量槽、
  等 batch 信号推进（超时兜底不变）；批量在飞时
  手动操作的单份结果信号不误推进本阶段；旧桥接
  无批量槽时回落单份槽只预览第一份（旧口径）。

## 已知局限

- 批量干跑预览逐份对当前库算，不含同批前一份的
  假想合并：两份快照含同一字时各自的「新增」会
  重复计数，合并后以 max 为准、结果正确，预览
  数字是逐份口径（状态行逐份标注文件名）。
- 待合并列表只活在本次会话的设置页组件里，重启
  不保留（与单份 pending 同口径）；预览后不合并
  直接关应用，下次重新拖入即可。
- 快照 .json 不预检内容是不是真快照，同拖放单
  份：批量预览逐份报错承接。

## 验证

- 目标测试 tests/test_adr860_snapshot_batch_import.py：
  分类封顶 20、命令行 20 份放行、信箱 160 往返、
  适配层批量预览部分失败零写盘、批量合并全进且
  重复合并幂等、参数非法整批拒绝、无服务逐份
  报错、桥接批量槽封顶/在飞拒绝/参数校验、QML
  接线契约。
- 离屏探针真机启动带三份快照参数（两真一坏）：
  设置页状态行逐份预览、坏份报错、好份进待合并
  （截图 hidden_files/screenshots/adr860-after/）。
- 全量分片与空基线比对，新增失败 0（见提交
  信息）。
