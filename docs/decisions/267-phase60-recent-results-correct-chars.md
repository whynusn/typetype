# ADR-267: Phase 60-part1——个人中心最近成绩表单场正确字数列

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

历史记录自带单场字数 `charNum` 与单场错误字数 `wrongNum`
（经 `_normalize_record` 以 `_safe_int` 归一：缺失 / 非法 /
负值钳制为 0），统计卡片已在 Phase 59-part1 下发总正确字数，
趋势图已在 Phase 54-part1 下发逐周期 `correctChars`，单字轨迹
已在 Phase 35-part1 下发正确字数折线图，最近成绩表已在
Phase 58-part1 下发单场错字列，但该表（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字）仍无单场正确字数：同速度同字数
同耗时同错字数的两场在最近成绩表上看不出差别——更关键的是，
同字数同错字数的两场本应正确字数相同，而同字数不同错字数的
两场（例如两场各打 100 字、一场错 1 字一场错 25 字，正确字数
99 字与 75 字不同）在最近成绩表上只看得到错字列 1 与 25，
正确字数仍需逐场心算。本轮：记录 `charNum` / `wrongNum`
经网关归一化已在最近 50 条记录里（Bridge / 快照 / 页面链路
原样不动，后端零改动），只补展示——ProfileRecentResults
新增“正确字”列（表头末位、行末单元格），单场正确字数由行内
`charNum − wrongNum` 派生、下限钳制为 0，整数字数、单位“字”；
缺失 / 非法 / 负值以 "-" 兜底。既有七列顺序、取值、行高、
斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计
卡片、导出、快照与明细载体均不动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计确认最近成绩表是最后一个只有单场字数与单场错误字数、
没有单场正确字数维度的个人中心展示面（统计卡片总正确字数、
趋势图逐周期正确字数、单字轨迹正确字数折线图均已在
Phase 59 / 54 / 35 下发，均不在本轮范围；多设备水位同步与
52dazi 官方格式仍为后续候选，仍待用户决策）。

## 决策

- 单场正确字数由 QML 侧 `_formatCorrectChars(charNum, wrongNum)`
  派生：`Math.trunc(Math.max(Number(charNum) − Number(wrongNum), 0))`
  + "字"（int；下限钳制为 0，防脏数据 `wrongNum > charNum`——
  网关层不改，`wrongNum` 原值保留，见 Phase 58 收口；派生口径
  与摘要 `total_correct_chars`、趋势 `correctChars` 一致，见
  ADR-255/265）→ 任一输入 `undefined` / `null` / 负值 / NaN
  以 "-" 兜底（与 `_formatErrorChars` 同款守卫）→
  ProfileRecentResults 表头与行末新增“正确字”列（错字列之后、
  表头末位，宽 50、右对齐）→ 既有七列顺序、取值、行高、斑马纹、
  键准着色、右键复制、空态均不动 → 趋势图与统计卡片、设置页按日
  趋势与单字轨迹正确字数图、导出与快照原样不动，正确字列不直绑
  桥接属性，取值仍走页面下发的快照记录。
- 演进（有意变更，非放宽）：`test_phase51_closure.py` 的表头断言
  随八列演进（正确字末位，测试改名
  `test_seven_headers_in_order_with_error_last`→
  `test_eight_headers_in_order_with_correct_last`）；
  `test_phase58_closure.py` 的表头常量与断言随八列演进
  （`HEADER_LABELS` / `HEADER_IDS` 补“正确字”/ `hCorrect`，测试改名
  `test_seven_headers_in_order_with_error_last`→
  `test_eight_headers_in_order_with_correct_last`）；
  `test_phase57_closure.py` 的“错字列在表头末位”注释随八列演进
  （错字列仍在耗时之后、正确字列之前，不再是末位）；
  `test_qml_profile_page_complete.py` 的表头断言随八列演进
  （补 `hCorrect` 与“正确字”）。
- 编号说明：Phase 60 的 ADR 是连续的——267（part1），收口
  属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：单场正确字数列只读展示，不参与排序键与窗口判定；
  记录其余字段口径与取整不动。
- 不改正确字数定义：单场正确字数是已归一的字数减错误字数、下限
  钳制为 0，不由总字数减总错误字数反推（`total_chars −
  total_error_chars` 在脏数据 `wrongNum > charNum` 下会失真）；
  趋势的 `correctChars`、单字轨迹的正确字数折线图、摘要的
  `total_correct_chars` 与本列只是聚合粒度不同，口径一致。
- 不改网关与记录载体：`_normalize_record` 不新增 `correctChars`
  键，记录键集不动；单场正确字数只在最近成绩表行内派生，
  不进快照与明细载体。
- 不改趋势图与单字轨迹：逐周期正确字数与正确字数折线图原样不动；
  本轮只补最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
  单场正确字数只进最近成绩表，不进导出文本。
- 不改右键复制：最近成绩表复制仍走既有 `scoreText`；行高、斑马纹、
  键准着色、空态均不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase60_part1_recent_results_correct_chars.py` 12 项
  与既有网关、Phase 58-part1、Phase 58 收口、Phase 51-part1、
  Phase 51 收口、Phase 57 收口、Phase 59 收口、整页与趋势图组件
  计 130 项全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3428 通过 / 26 失败 / 3 错误；失败与错误节点 29 项
  全在基线 fail_after.txt 的 34 个节点内，新增失败为 0
  （5 个基线节点本轮通过，属 ui_probe 环境波动；
  `test_every_scenario_passes` 由基线 ERROR 变为 FAILED，
  同一节点——13 个 app 场景装配均报 `InvalidURL: Invalid port:
  ':1]'`，与本轮改动无关，见 ADR-264 同款波动；见本轮全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase60_part1.txt`）。

## 后续

- Phase 60-part1 完成；Phase 60 收口属下轮候选：个人中心
  最近成绩表至此在日期、段、速度、键准、字数、耗时与错字之外，
  有单场正确字数同口径列：同字数不同错字数的两场在正确字列上
  不再同高。下一次表头集、正确字数口径或列顺序语义漂移时，报红的
  是本轮测试，而不是悄悄把单场正确字数算成总字数减总错误字数反推。
- 至此，个人中心最近成绩表八列（日期 / 段 / 速度 / 键准 / 字数 /
  耗时 / 错字 / 正确字）均已下发；多设备水位同步与 52dazi 官方格式
  仍为后续候选，仍待用户决策。
