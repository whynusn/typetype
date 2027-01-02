# ADR-826: 跟打历史表键盘横滚收口

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，最小窗 560×440 叠加盘点（ADR-816/817
> 窄窗与 ADR-825 短窗的交点）发现的横向残差。

## 盘点结论（实证）

真实 app 离屏探针（六页 × 560×440 × 100/200%
横向+纵向出窗扫描）：页面级无真裁切（剩余为背景
矩形出血 7px、折叠导航零宽标签）。但跟打页历史表
表头「键准」列 x=552 出窗 56px——深入量测（注入
8 行成绩，560×440 / 1024×700）：

- 11 列总宽 778–842 > 表视口 505（560 窗）/ 809
  （1024 窗），右段列（键准/字数/用时/日期）恒在
  视口外，宽窗也不例外。
- 滚动条在位（RinUI TableView 双向 AsNeeded），
  鼠标可拖/横向 flick；但表获焦后 Left/Right/
  Home/End 无人接，contentX 恒为 0——键盘用户
  看不到右段列（WCAG 2.1.1）。ADR-449 只接了
  上下移行，ADR-791 滚动收口只覆盖纵向。
- 个人中心历史列表行宽 = 列表宽、无横向溢出，
  不在此列；全仓 TableView 仅此一处。

## 决策

- **FocusScroll 补横向口径**：`maxContentX` /
  `clampContentX` / `keyScrollX(left/right/home/end)`
  委托纵向钳制逻辑，不复制第二份（DX/AX 同步
  提升）；毒化值口径与纵向一致，不产 NaN。
- **历史表接线**：Left/Right 单步 48px（与纵向
  LINE_STEP 同口径，560 窗下 6 步到尾），Home/End
  到行首/行尾列——行式模型无单元格焦点，Home/End
  语义即行两端。Keys 无 onHomePressed/onEndPressed
  专用信号（实测赋值即组件加载失败），Home/End
  走通用 Keys.onPressed 入口（TextInfoCard 同款）。
- 上下移行、Enter/Space/Ctrl+C、Tab 交棒不变；
  文字一字不删（R2）。

## 验证

- 目标测试
  tests/test_adr826_history_table_hscroll_keyboard.py
  （QJSEngine 实跑横向口径 + 接线静态锁）+ ruff
  check/format 过。
- 探针改后（560×440 s100/s200、1024×700）：Right
  0→48→96、End→273/273.25（1024 窗钳制 33）、
  Left→225、Home→0，表头随 syncView 同步；截图
  hidden_files/screenshots/adr826/（End 态）。
- 全量分片与空基线比对见提交信息。
- 残差：空表时 TableView contentWidth=0，表头右段
  列名仍被裁且无滚动可达（无成绩时无数据可看，
  列名经读屏 ColumnHeader 可达）；有行后横滚全通。
