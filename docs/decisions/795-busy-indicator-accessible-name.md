# ADR-795: BusyIndicator 无障碍名收口（加载态读屏可达）

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-793/794 键盘/无障碍线同类残差
> （ADR-794 明确留待单独评估的一项）。

## 背景（实证）

ADR-794 收口输入控件时把 BusyIndicator 留待单独评估：
怕逐个命名与相邻文字重复播报。本轮盘点 src 共 34 个，
离屏探针（`QAccessible.setActive(True)` 后查接口与
父级子节点遍历）实证：

- **RinUI BusyIndicator 是 QQC.ProgressBar 的
  indeterminate 形态**：role=ProgressBar、Name 为空、
  无 busy 状态位——读屏只报一个无名进度条。
- **相邻 Text 根本不在无障碍树里**（无 accessible
  interface）：标题、状态小字读屏都够不着；相邻按钮
  只报 disabled，不报「正在做事」。
- **独立加载态无任何信号**：ADR-438/447 按 R1 删掉
  「正在聚合开源文本...」「正在检查更新」等小字后，
  居中转圈 / AiLoadingBar / UpdateSection 只剩转圈，
  读屏侧是空白。
- `visible: running` 的转圈停转后带 invisible 状态
  留在树里（读屏跳过）；`Accessible.ignored: true`
  的项从父级子节点遍历中消失（探针实证）。
- 两处订阅按钮文案本身随状态变（目录订阅
  「label（正在订阅…）」、发现页「正在订阅…」），
  前者已完整承载状态，后者丢了 Hub 名。

## 决策

- **31 处补 `Accessible.name`**，名称说明正在进行
  什么，不新增可见文字（R2 不破）：
  - 多实例带所属对象：「正在刷新%1…」（源组名）、
    「正在订阅%1…」（Hub 名，发现页按钮文案丢名
    由转圈补回）、「正在载入%1…」（面板/列表标题）。
  - 独立加载态恢复被删小字的语义、只给读屏：
    「正在聚合开源文本…」「AI 正在生成文本…」
    「正在检查更新…」「正在加载薄弱字…」。
  - CharStatsSyncSection 15 处按卡命名：单动作卡
    用「正在导出快照…」式，查看/导出共用转圈的卡
    用「区间汇总处理中…」式（不冒充具体动作）。
- **3 处标 `Accessible.ignored: true`**——信息已由
  相邻控件名或同页已命名转圈完整承载，命名只会
  重复播报：RepoEntriesPanel 页眉转圈（与居中转圈
  同绑 `root.loading` 同现）、HubAddRepoDialog
  目录订阅转圈（按钮文案已含「正在订阅…」）、
  ToolLine AI 转圈（与已命名的 AiLoadingBar 同页
  同绑 `aiTextLoading` 同现）。
- **不用 `Accessible.announce`**（探针确认 Qt 6.10
  可用）：34 处里多数是近即时的本地导出或自动
  刷新，逐个主动播报会刷屏；完成由内容变化与
  按钮恢复承载。长耗时网络载文（联邦载入 45 秒
  超时）若日后要播报，单独评估，不 blanket 打开。

## 后果

- 读屏浏览到任一转圈即知在等什么；鼠标路径、布局、
  可见文案零变化。
- 契约测试 `test_adr795_busy_indicator_accessible_name.py`
  锁死盘点结论（34 个、31 名、3 ignored 且 ignored
  集合逐项登记、动态名带所属对象、独立加载态有名）。
- 无界面变化（仅读屏名），无截图。
