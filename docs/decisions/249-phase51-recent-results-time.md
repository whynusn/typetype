# ADR-249: Phase 51-part1——个人中心最近成绩表单场耗时列

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

历史记录自带单场耗时 `time`（秒，`SessionStat.time` 经单调时钟
累计，见 ADR-144；`build_history_record` 经指标注册表写出，
`TypingHistoryGateway._normalize_record` 以 `_safe_float` 接住），
统计卡片已在 Phase 50-part1（ADR-247）下发总耗时，但最近成绩表
（日期 / 段 / 速度 / 键准 / 字数）仍无单场耗时：同速度不同耗时的
两场在最近成绩表上看不出差别——与 Phase 36–50 补齐各展示面总耗时的
缺口同款，只是位置在最近成绩表的单场行。实地核对确认载体早已
就绪：`get_records(50)` 返回的归一化记录自带 `time`，Bridge
`typingHistoryRecords` → ProfileSnapshot
`typingHistoryRecords` → ProfilePage 下发 → ProfileRecentResults
`typingHistoryRecords` 四级链路完整，只缺耗时这一列。

## 决策

- 展示口径：`ProfileRecentResults` 新增“耗时”列——表头末位
  （字数之后）、行末单元格；单场 `time` 原值分档显示，与统计卡片
  总耗时同款阈值与单位（<60 秒按秒、<3600 秒按分钟、其余按小时，
  数值 1 位小数），不由平均速度反推；缺失 / 非法 / 负值以 "-"
  兜底（与同表速度 / 键准 / 字数的缺失文案一致）。鉴别例：速度同为
  100 字/分，300 秒与 1800 秒两场耗时一短一长。
- 实现：组件内新增 `_formatSessionTime(seconds)`  helper（秒 /
  分钟 / 小时三档 + "-" 兜底）→ 表头新增 `hTime`（宽 70、右对齐，
  与速度 / 键准列同宽）→ 委托行末新增同宽单元格
  `_formatSessionTime(rowData.time)`，无记录行仍为 "-"。
- 既有五列顺序、取值、行高 36 / 上限 240、斑马纹、键准着色
  （>=98 成功色 / >=95 注意色）、右键复制 `scoreText`、无记录
  EmptyState 文案均不动；行高与列表高度预算不动。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改记录写入与归一化：`time` 的产生（单调时钟累计）与
  `_normalize_record` 不动，本轮只读展示；旧记录缺 `time` 时
  归一化为 0.0，显示 "0.0秒"，不回填、不迁移。
- 不改 Bridge / 快照 / 页面：`typingHistoryRecords` 链路四级
  原样不动，本轮只改 `ProfileRecentResults.qml` 一个组件与测试；
  不新增 Bridge 属性与快照字段。
- 不改统计卡片与趋势图：七卡顺序、取值与列数判定不动；趋势图
  只画字数、最近成绩表头其余五列不动。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
  均不动；单场耗时只进最近成绩表，不进快照与明细载体。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase51_part1_recent_results_time.py`（7 项）与既有
  `test_qml_profile_page_complete`（5 项）、
  `test_typing_history_gateway`（4 项）组合计 16 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3156 通过 / 26 失败 / 3 错误；失败与错误节点 29 项按
  测试身份全在基线 34 个节点内，新增失败为 0（另 5 个基线节点
  本轮通过，属环境波动；test_every_scenario_passes 由基线 ERROR
  变为 FAILED，根因同为 ui_probe 场景装配 InvalidURL 环境问题，
  与本轮改动无关）。

## 后续

- Phase 51-part1 完成；Phase 51 收口为后续候选：把本轮
  耗时列与链路不变量固化为自动化门禁并宣告 Phase 51 完成。
- 至此，累计报告、按日链路各 totals 与条目、实体级 to_dict()、
  薄弱字卡片、单字轨迹文本明细与汇总行、按日趋势文本明细与
  分图、个人中心统计卡片与最近成绩表单场行均已下发总耗时；
  多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
