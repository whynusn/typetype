# ADR-210: Phase 31-part2——Phase 31 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-04 | 最后验证: 2026-11-04 -->

## 背景

Phase 31 只有 part1（ADR-209：断点语义的单字历史轨迹平均耗时
/ 击键数分图——新增通用量纲分图组件
DailyCharHistoryMetricChart.qml，错误率图之后、逐日文本明细
之前再加两张分图，三图共享 dailyCharHistoryLoaded 门控与同一
dailyCharHistorySeries；后端领域 / Service / Adapter / Bridge /
CLI 一行未动，口径全部复用 ADR-204 / ADR-205）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为自动
化门禁并宣告 Phase 31 完成。编号说明：Phase 31 的 ADR 是
连续的——209（part1），本收口为 210。

## 决策

- 宣告 Phase 31 完成：按日明细的“单字历史轨迹”至此在 CLI 与
  设置页查看、导出双入口之外，又有三张断点语义折线图——错误率
  图、平均耗时图、击键数图——且被门禁锁死——同日多行加法聚合
  → 按自然日历逐日展开含无记录占位天 → 区间聚合不受 min_count
  门槛影响 → CLI daily-char-history → 设置页单字历史轨迹卡查看
  → 同卡导出（导出时重新聚合，不是上次查看的缓存 payload）
  → 三图按 hasRecord 切段画各自单线，四处同源同口径。
- 收口门禁 `tests/test_phase31_closure.py` 固化以下不变量，均不
  联网、不启动 UI：
  ADR-204、ADR-205、ADR-206、ADR-207、ADR-208 与 ADR-209 与
  ADR-210 恰各一篇，收口 ADR 明确多设备水位同步与 52dazi
  官方格式仍为未做事项；
  part1 / part2 / Phase 29 收口 / Phase 30-part1 / Phase 30 收口 /
  Phase 31-part1 测试文件仍在；
  逐日连续展开：series 覆盖区间内每一天按 day 升序，无记录天
  以 charCount / errorCharCount 为 0、errorRate / avgMs / minMs /
  maxMs 为 0.0、hasRecord 为 False 占位不断档，且与“练了但
  全对 / 全错”可区分（同为 errorRate 0.0 时 hasRecord 真假不同，
  同为 100.0 时亦然）；
  断点分段：按 hasRecord 切段，无记录天断段不连线、不补零，
  连续有记录天一段、孤立单日成段、全是占位天零段；
  三图分图不合图、不双轴：错误率图只读 errorRate 与 hasRecord，
  不碰 avgMs / charCount；分图只读 metricField 指定的那一项，
  平均耗时图不读 charCount，击键数图不读 avgMs；
  量纲各一轴：错误率轴顶不超 100%（轴顶取
  min(100, max(5, ceil(maxValue * 1.15)))）；平均耗时与击键数
  各轴底 10（ms / 次）、1.15 裕度、无 100 上限（毫秒与次数没有
  天然上限）；颜色与同量纲榜单同款（耗时主色、次数成功色，
  警示色只属于错误率图）；刻度分量纲（次数整数、耗时一位小数）；
  门控只能是 hasRecord，不能是数值是否为 0：占位天的 avgMs /
  charCount 本就是 0.0 / 0，画成点会谎称“那天练了且平均耗时
  0ms / 击键 0 次”；
  横轴是自然日历下标：横轴跨度取整条 series（含占位天），
  不是仅有记录天，日历间距不压缩；
  只读不写库不记账不记回执：导出文件即 Service 轨迹（与查看 /
  CLI daily-char-history --out 同口径），重复导出一致；
  CLI 收口：stdout 与 --out 文件同口径；
  设置页闭环接线：三图顺序为错误率图 → 平均耗时图 → 击键数图
  → 逐日文本明细，高度同为 212（与 Phase 10 各图同款），共享
  dailyCharHistoryLoaded 门控与同一 series，qmldir 各注册唯一，
  柱状图实例仍为 6（本轮加的是折线图，不是柱状图）；
  Loaded 设 series、Failed 清空 series（避免旧图残留）、导出
  成功 / 失败只改状态行、不碰已展示轨迹与三张图（与 ADR-206
  的导出失败隔离一致，查看失败清空是查看语义，不是导出语义，
  本轮门禁把两者分开断言）；
  Bridge / Adapter 查看与导出四路信号与三槽接线完整。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不把三线合图、不加双轴：合图与双轴是 ADR-159 / ADR-207 已否
  定的形状，本轮分图就是对该否定的坚持，不是临时折中。
- 不给轨迹加 min_count 门槛、不加周 / 月快捷区间、不加确认
  对话框（轨迹是只读查看，没有写库副作用需要二次确认）。
- 不做多设备水位同步：轨迹是纯本机只读聚合，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase31_closure.py` 12 项（ADR 门禁
  2 项 + 轨迹与分图链不变量 4 项 + CLI 收口 1 项 + QML 闭环接线
  5 项）与既有 Phase 29-part1 组、Phase 29-part2 组、Phase 29
  收口组、Phase 30-part1 组、Phase 30 收口组、Phase 31-part1 组
  组合计 77 项全过；改动文件 ruff check/format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2705 通过 / 26 失败 / 3 错误（较 Phase 31-part1 恰好
  +12，即本轮新测试）；失败与错误节点共 29 个，按节点身份
  全部落在基线 34 个节点之内，新增失败为 0；另有 5 个基线节点
  本轮通过（ui_probe 隔离与场景自检类，含
  test_no_unexpected_warnings）。其中 test_every_scenario_passes
  在基线中为 ERROR、本轮为 FAILED，属同一节点的形态变化，根因为
  应用装配 InvalidURL 环境性错误，与本轮零生产代码改动无关。

## 后续

- Phase 31 完成；“单字历史轨迹”至此在 CLI 与设置页查看、导出
  双入口之外，又有三张断点语义折线图且被收口门禁锁死：下一次
  轨迹口径、占位天语义、折线图量纲或卡片文案漂移时，报红的是
  门禁本身，而不是悄悄把缺失画成零点或连线。
- 下一阶段候选仍是多设备水位同步（须先定设备维度增量口径）与
  52dazi 官方格式迁移（仍被用户决策阻塞），均不在本轮立项；
  双区间对比变化榜画法亦为后续候选；下一 Phase 的立项待后续
  轮次实地核对 git log 后再定。
