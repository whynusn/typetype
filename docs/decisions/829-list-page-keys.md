# ADR-829: 六个键盘 ListView 翻页/首末键收口

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-828 历史表翻页键的列表侧补全。

## 盘点结论（实证）

真实 app 离屏探针（1024×700，个人中心历史成绩列表注入
60 行，视口高 240、行高 36）：

- Qt ListView 的 `keyNavigationEnabled` 只接上下单步；
  PageUp/PageDown/Home/End/Ctrl+Home/End 全部无人接，
  焦点行与 contentY 纹丝不动（独立 ListView 复刻与
  真实列表双实证）。
- 全仓六个键盘 ListView 同款：开源条目
  （RepoEntriesPanel）、我的订阅（SubscriptionsDialog）、
  Hub 发现（HubRegistryDiscoveryDialog）、历史成绩
  （ProfileRecentResults）、字体（FontManagerDialog）、
  文本源（TextSourceListPanel）。条目/注册表/字体列表
  都能长到上百行，键盘用户此前只能逐行走。
- 改后探针另发现：只设 `currentIndex` 时 highlight
  跟随动画恒速滚动，End 跳 60 行末 contentY 1.5 秒
  只走到 423/1920，焦点行数秒不在视口内。

## 决策

- **落点与接线归 FocusScroll 单点**：`listNavTarget`
  纯落点复用 ADR-828 `pageRowStep`/`pageRowTarget`
  口径（视口 90% 整行数、两端钳制、空列表 -1、未知
  action -2 不吞键），列表与历史表翻页手感一致；
  `handleListNavKey(list, event, ListView.Contain)`
  统一接线——行高取平均行高（contentHeight/count，
  含 spacing，变高行列表页步更贴近真实一页），
  移行后 `positionViewAtIndex(Contain)` 立即滚入
  视口（Contain 枚举由调用方传入，JS 库无 ListView
  类型）。
- **修饰键口径**：列表无横滚，Home/End 与
  Ctrl+Home/End 同义（不必像宽表靠 Ctrl 区分）；
  Alt/Meta 组合不吞，留给系统/窗口管理；空列表与
  已在两端仍吞键，焦点在列表内不漏给外层滚动区。
- **六列表各一行接入** `Keys.onPressed`；既有
  Enter/Space/Delete、组头 R/I、历史 Ctrl+C 处理
  不变（翻页键先判、命中即返回）。移行播报走各列表
  既有 `onCurrentIndexChanged`（ADR-797）。
- 文字一字不删（R2）；上下单步仍归
  `keyNavigationEnabled`，不另接。

## 验证

- 目标测试 tests/test_adr829_list_page_keys.py
  （落点/接线 QJSEngine 实跑含 positionViewAtIndex
  记录 + 六列表接线静态锁）+ ruff check/format 过。
- 探针改后（1024×700，60 行）：Down→1、
  PageDown→7→13（页步 6）、PageUp→7、End→59 且
  contentY 立即 1920、Home→0/0、Ctrl+End→59、
  Ctrl+Home→0；截图
  hidden_files/screenshots/adr829-after/ 与改前对照
  adr829-before/。
- 全量分片与空基线比对见提交信息。
