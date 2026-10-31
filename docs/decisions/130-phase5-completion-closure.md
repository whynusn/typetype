# ADR-130: Phase 5 完成宣告——薄弱字练习材料生成收口（Phase 5-part11）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 5 自 part1（薄弱字练习材料生成后端链路，ADR-120）起，按
“薄弱字页只做实例化、输入供给与信号接线，生成与展示本体全部落在
weakchars 组件里”的单一约定推进了 10 轮；part10（ADR-129）落地
逐字明细后，生成 → 参数 → 持久化 → 种子 → 过期 → 复制 → 开始练习
→ 加权 → 明细的闭环已完整。本轮不再抽取新子系统：实地审计
Phase 5 的既定范围是否全部落地，把收口不变量固化为自动化门禁，
并宣告 Phase 5 完成；未完成或有意不做的项如实列在“不做 / 后续”
中，不以宣告掩盖。

## 审计证据（本轮逐项实测，非推断）

### 1. 子系统闭环：part1–part10 每轮一篇 ADR，编号 120–129 连续

| 轮次 | 落地内容 | ADR |
|:---|:---|:---|
| part1 | 纯领域服务生成（每字恰好遍数、按行切分、堆式消相邻重复、seed 确定性），经 UseCase → Worker → Adapter → Bridge 全链路可达 | 120 |
| part2 | QML 入口：新 WeakPracticeGenerator 组件承载生成按钮、材料预览与开始练习（复用 loadFullText 全文载入，不新增后端槽） | 121 |
| part3 | 生成参数可调面板：字数 / 遍数 / 行长三组 SpinBox | 122 |
| part4 | 失败路径补齐：Adapter weakPracticeFailed → Bridge 转发 → 生成器复位并显示错误行，不清旧预览 | 123 |
| part5 | 参数持久化：config.json 独立 weak_practice 段，Bridge get/set 两槽 | 124 |
| part6 | 种子控制：-1 随机 / >= 0 固定，种子本身参与持久化 | 125 |
| part7 | 材料过期提示：pending* / used* 快照比对，过期横幅提示、开始练习不拦截 | 126 |
| part8 | 材料复制：经既有 copyToClipboard 槽写全文入剪贴板，不新增后端槽 | 127 |
| part9 | 按错误率加权遍数：遍数在基准一半到一倍间缩放，下限 1 遍不丢字 | 128 |
| part10 | 逐字明细：新 WeakPracticeBreakdown 组件按错误率降序展示“字 错误率%×遍数遍”，加权结果可见可核 | 129 |

### 2. 页面与组件清单（收口实测）

- WeakCharsPage.qml 100 行，恰在 Phase 4 收口预算内；根级具名函数
  为零（ADR-117 口径：4 空格缩进的根级 `function`；Connections 内
  处理器与匿名回调是接线，不计入）。
- weakchars 目录 6 个组件：WeakCharsCharCard、WeakCharsReloader、
  WeakCharsSortBar、WeakCharsWeightPanel、WeakPracticeGenerator、
  WeakPracticeBreakdown，qmldir 逐项注册齐全。
- src/qml 下共 98 个 QML 文件（Phase 4 收口 96 个 + part2 生成器
  + part10 明细组件）。
- 弱练习链路文件齐全：领域服务、编排用例、Worker、适配器、桥接；
  五组专项测试文件齐全：服务、编排链、参数、生成器 QML 静态、
  明细 QML 静态。

### 3. 闭环的另一端：练后统计回流

开始练习复用既有全文载入路径，跟打产生的击键统计经现有
`CharStatsService` 自然累积；跟打结束（`onTypingEnded`）与薄弱字页
重新激活时均触发重载，薄弱字列表随之刷新——生成 → 练习 → 统计 →
再生成构成闭环，不依赖材料写盘（ADR-120 已定材料为派生视图，
每次按当前薄弱字现算）。

## 决策

- 宣告 Phase 5 完成：范围 = 基于薄弱字自动生成练习材料（后端链路
  + QML 入口 + 参数 / 持久化 / 种子 / 过期 / 复制 / 加权 / 明细）。
  后续薄弱字工作按新需求立项，不再挂 Phase 5 名下。
- 新增收口门禁 `tests/test_qml_phase5_closure.py`（4 测）：
  薄弱字页面行数预算（100 行）、weakchars 组件清单与 qmldir 注册
  （6 个组件齐全、QML 总数 ≥97）、Phase 5 ADR 序列 120–129 连续
  且 130 存在、弱练习链路文件与五组专项测试文件齐全。超预算或
  删组件的功能性改动须先在 ADR 中说明并同步调门禁，不能静默超。
- ARCHITECTURE.md 补 Phase 5 收口小结并指向本篇；后续方向表高
  优先级项同步标注已收口完成。

## 实测验证（本轮逐项跑过，非推断）

- 新增门禁与目标测试合跑通过（见提交信息）；ruff check / format
  通过。
- 全量测试与 part10 基线逐项比对（见提交信息），无新增失败。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做明细可交互（点击某字重练、剔除某字）：ADR-129 已定明细只是
  核对视图，改字集仍走字数 / 排序 / 加权开关重新生成。
- 不把练习材料写盘或记入统计：ADR-120 已定材料是派生视图，每次
  按当前薄弱字现算；跟打统计仍经现有 `CharStatsService` 自然累积。
- 不启动后续方向表的中 / 低优先级项（远端同步字符统计 / AI Typing
  Coach / 更细粒度学习分析）：它们是下一阶段的候选立项，不是
  Phase 5 的遗留缺口，本轮宣告不掩盖、也不顺带启动。
- 不动三仓（open-typing-texts / ott-source-hub）与 main 分支；
  本轮只改 typetype 的 dev/overhaul，提交只留本地。

## 后续

- Phase 5 已完成；下一阶段按新需求立项，不沿用 Phase 5-part 编号。
- 薄弱字页面行数预算与 weakchars 组件清单由
  `tests/test_qml_phase5_closure.py` 长期看守；预算调整必须配 ADR 说明。
