# ADR-861: 快照导出/导入/恢复状态行归位到各自卡内

<!-- 状态: accepted | 决策日期: 2026-12-19 | 最后验证: 2026-12-19 -->

> 日期：2026-12-19 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，settings/CharStatsSyncSection.qml。
> 无新界面文字（R2）：状态文案一字未改，只换位置与
> 归属，位置即说明。

## 盘点结论

字符统计同步区块共 15 张卡，其余 12 张卡的状态行都
在卡内（按钮下方）；唯独快照导出/导入/恢复三卡共用
一个 `statusText`，其 Text 挂在全部卡片与四个确认
弹窗之后（区块最末）。用户在顶部点「导出全量快照」
或拖入快照预览，结果出现在几屏之外的区块底部，不
滚到底看不见——ADR-860 的离屏探针须把设置页滚到
底部状态行才入镜，即为实证。共用一行还有第二层损
失：导出成功后再预览导入，前一条结果被后一条覆盖，
三卡结果不能并存对照。

## 决策

- **一拆三**：`statusText` 退役，改为
  `snapshotExportStatusText` /
  `snapshotImportStatusText` /
  `snapshotRestoreStatusText`，与既有 busy 标志
  （snapshotBusy / snapshotImportBusy /
  snapshotRestoreBusy）同粒度、同命名族。
- **状态行进卡**：三卡内容各包一层 ColumnLayout
  （与其余卡同构），按钮行下方放本卡状态 Text——
  Caption、次要色、WordWrap、空时塌陷不留空行、
  `announceOnChange: true` 读屏播报（ADR-808 口
  径，本文件播报点 13→15）。底部共用 Text 删除。
- **信号只写本卡**：Exported/ExportFailed 写导出
  卡，Imported/BatchImported/ImportFailed 写导入
  卡，Restored/RestoreFailed 写恢复卡；三卡结果
  并存、互不覆盖。文案、busy 清除、待合并列表等
  行为一字未改。

## 已知局限

- 状态行宽度随卡内容列（按钮行宽）换行，与其余
  卡同款；导出成功行含完整路径，长路径多折几行，
  不撑卡、不溢窗。
- 三卡状态仍只活在本次会话组件里，重启不保留，
  与既有口径一致。

## 验证

- 目标测试 tests/test_adr861_snapshot_status_in_card.py：
  三属性在位且共用名退役、状态 Text 在各自卡内
  （含播报与空塌陷）、七个结果处理器只写本卡、
  Connections 之后无状态行。旧断言同步：
  phase7 入口、no-labels 盘点、ADR-808 播报清单
  （13→15、总数 39→41）。
- 离屏探针真机启动带三份快照参数：不滚动，导入
  卡内状态行逐份预览在位（截图
  hidden_files/screenshots/adr861-after/，与
  ADR-860 须滚到底对照）。
- 全量分片与空基线比对，新增失败 0（见提交
  信息）。
