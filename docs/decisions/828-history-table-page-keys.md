# ADR-828: 跟打历史表翻页键收口

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-826/827 历史表键盘模型的纵向补全。

## 盘点结论（实证）

真实 app 离屏探针（560×440，注入 60 行历史）：

- 历史表键盘模型此前只有上下单步移行（ADR-449）与
  左右/Home/End 横滚（ADR-826/827）；PageUp/PageDown
  无人接，焦点行与 contentY 纹丝不动，长历史只能
  逐行下移。
- Ctrl+End 被当普通 End 只横滚到行尾列（contentX
  0→337），不移行；Ctrl+Home 同理。网格惯例的
  首/末行跳转缺失。
- 表内确有双向滚动条（RinUI Pane 承接），鼠标路径
  完整，缺的只是键盘翻页。

## 决策

- **页步口径归 FocusScroll 单点**：`pageRowStep`
  （视口 90% 整行数，与 `keyScrollY` 的 PAGE_RATIO
  同口径保留一行上下文，至少 1 行，毒化值回 1）与
  `pageRowTarget`（两端钳制、空表 -1、方向/步长
  毒化不产 NaN）。
- **接线在 HistoryArea 通用 Keys 入口**（Keys 无
  PageUp/PageDown 专用信号，与 Home/End 同处）：
  PageUp/PageDown 翻页移焦点行并滚入视口，
  Ctrl+Home/End 到首/末行；普通 Home/End 仍是
  ADR-826 横滚，Ctrl+C 复制不变。移行播报走既有
  `on_CurrentRowChanged`（ADR-797）。
- 文字一字不删（R2）；上下单步与横滚接线不变。

## 验证

- 目标测试 tests/test_adr828_history_table_page_keys.py
  （页步/落点 QJSEngine 实跑 + 接线静态锁）+
  ruff check/format 过。
- 探针改后（560×440 与 1024×700，60 行）：
  PageDown/PageUp 按页步移行、Ctrl+End 到末行、
  Ctrl+Home 回首行，普通 End 横滚不变；截图
  hidden_files/screenshots/adr828/ 与改前对照
  adr828-before/。
- 全量分片与空基线比对见提交信息。
