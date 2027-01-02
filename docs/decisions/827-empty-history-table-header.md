# ADR-827: 空历史表表头右段列名可达

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-826 残差收口（空表表头被裁）。

## 盘点结论（实证）

真实 app 离屏探针（560×440，空表起步）：

- TableView `contentWidth=0`、11 列列宽全 -1；表头
  单元格却按默认列宽排到 x=710+132=842 > 视口 505，
  右段列名（键准/字数/用时/日期）被裁。
- ADR-826 的键盘横滚与滚动条都以 contentWidth 为
  口径，空表时 Right/End 后 contentX 恒 0——无成绩
  的新用户看不到右段列名（读屏 ColumnHeader 可达，
  视觉不可达）。
- `columnWidthProvider`（表 + 表头同设）不救：
  空表 contentWidth 仍 0。手动把 contentWidth 设到
  列宽总和 842 则全通：End→337、表头 syncView 同步、
  日期列完整入窗；注入 8 行后 contentWidth 保持 842
  （此前 778 只是已加载列之和，842 才是真总宽，
  有行 End 也随之从 273 修正到 337）；清行回空表
  contentWidth 归零（无托底时）。

## 决策

- **空表 contentWidth 托底**：`_ensureEmptyTableContentWidth()`
  在行数为 0 且 contentWidth 小于目标时托到
  `max(默认列宽总和 842, 最近一次非零 contentWidth)`
  ——拖宽过的列不被默认总和压回去。
- 调用点两处：`Component.onCompleted`（空表起步）与
  `onRowsChanged`（清行回空表，先于焦点行守卫、未
  获焦也托，滚动条靠它出现）。有行后不干预，
  TableView 自行接管。
- 文字一字不删（R2）；ADR-826 横滚接线不变，空表
  走同一条键盘路径。

## 验证

- 目标测试
  tests/test_adr827_empty_history_table_header.py
  （列宽总和 + 托底接线静态锁）+ ruff check/format 过。
- 探针改后（560×440 s100/s200、1024×700，空表）：
  contentWidth 842；Right 0→48、End→337、Left→289、
  Home→0（1024 窗钳制 33），表头同步；seed 8 行
  contentWidth 842 不回归、clear 回空表仍 842；
  截图 hidden_files/screenshots/adr827/（空表 End 态）
  与 adr827-before/（改前空表）。
- 全量分片与空基线比对见提交信息。
