# ADR-247: Phase 50-part1——个人中心统计卡片总耗时展示

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

历史记录自带单场耗时 `time`（秒，`SessionStat.time` 经单调时钟
累计，见 ADR-144；`build_history_record` 经指标注册表写出，
`TypingHistoryGateway._normalize_record` 以 `_safe_float` 接住），
但 `get_summary()` 只聚合速度 / 键准 / 字数，从未加总耗时；
个人中心六张卡片（今日字数 / 总字数 / 平均速度 / 最高速度 /
平均键准 / 总场次）只看得到平均速度。同均速不同总投入的两库
在个人中心看不出差别——与 Phase 36–49 补齐各展示面总耗时的
缺口同款，只是位置在个人中心统计卡片。实地核对确认载体早已
就绪：记录 `time` 字段自有，`get_summary()` 是唯一聚合点，
Bridge 摘要属性、ProfileSnapshot 快照、ProfilePage 下发、
ProfileStatsCards 模型四级链路完整，只缺总耗时这一路。

## 决策

- 聚合口径：`get_summary()` 新增 `total_time_seconds`——各记录
  `time` 原值加总，1 位小数，不由平均速度反推；缺失 / 非法 /
  负值不计入（与速度 / 键准同款 `isinstance` + `>= 0` 守卫），
  空库 0.0。鉴别例：平均速度同为 100 字/分，300 秒与 1800 秒
  两库总耗时一低一高。
- 链路：Bridge 新增 `typingHistoryTotalTimeSeconds` 属性
  （float，`typingHistorySummaryChanged` 通知，无 gateway 时 0.0，
  跟打结束即发该信号，卡片随之刷新）→ ProfileSnapshot 新增同
  名 real 属性并在 `refreshHistorySummary()` 同步 → ProfilePage
  下发 → ProfileStatsCards 新增同名 real 属性。
- 展示：卡片新增第七张“总耗时”，在总场次之后、模型末位；
  分档显示（<60 秒按秒、<3600 秒按分钟、其余按小时，数值 1 位
  小数），数值与单位分离、沿用既有 `{value, unit}` 模型，
  缺失以 0 兜底；图标用已在用的 `ic_fluent_history_20_regular`。
- 既有六卡顺序、取值与列数判定（宽 >= 760 时 3 列否则 2 列）
  不动；七卡后 3 列布局末行剩一张，GridLayout 自然处理。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改记录写入：`time` 的产生（单调时钟累计）与归一化不动，
  本轮只读聚合；旧记录缺 `time` 时按 0 计，不回填、不迁移。
- 不改趋势图与最近成绩：趋势图只画字数、最近成绩表头
  （日期 / 段 / 速度 / 键准 / 字数）不动，本轮只补统计卡片。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
  均不动；总耗时只进个人中心摘要，不进快照与明细载体。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase50_part1_profile_total_time.py` 与既有
  `test_typing_history_gateway`、`test_qml_profile_page_complete`、
  `test_qml_profile_snapshot` 组合计 21 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3129 通过 / 26 失败 / 3 错误；失败与错误节点 29 项按
  测试身份全在基线 34 个节点内，新增失败为 0（另 5 个基线节点
  本轮通过，属环境波动；test_every_scenario_passes 由基线 ERROR
  变为 FAILED，根因同为 ui_probe 场景装配 InvalidURL 环境问题，
  与本轮改动无关）。

## 后续

- Phase 50-part1 完成；Phase 50 收口为后续候选：把本轮
  卡片与链路不变量固化为自动化门禁并宣告 Phase 50 完成。
- 至此，累计报告、按日链路各 totals 与条目、实体级 to_dict()、
  薄弱字卡片、单字轨迹文本明细与汇总行、按日趋势文本明细与
  分图、个人中心统计卡片均已下发总耗时；多设备水位同步与
  52dazi 官方格式仍为后续候选，仍待用户决策。
