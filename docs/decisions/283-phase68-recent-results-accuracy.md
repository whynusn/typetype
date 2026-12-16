# ADR-283: Phase 68-part1——个人中心最近成绩表单场正确率列

<!-- 状态: accepted | 决策日期: 2026-11-07 | 最后验证: 2026-11-07 -->

## 背景

历史记录自带单场字数 `charNum` 与单场错误字数 `wrongNum`（网关
`_normalize_record` 以 `_safe_int` 归一：缺失 / 非法归一为 0，负值
钳制为 0），趋势图已在 Phase 55-part1 下发逐周期 `accuracy`（周期内
正确字数 / 字数 × 100，取整 1 位小数，见 ADR-257），统计卡片已在
Phase 67-part1 下发全库平均正确率（各场正确率原值的均值，见
ADR-281），但最近成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 /
错字 / 正确字 / 峰值速度）仍无单场正确率：同速度同键准同字数的两场
在最近成绩表上看不出字符正确率的差别（例如两场各打 100 字、速度
同为 60、键准同为 90.0，一场错 5 字一场错 15 字，键准列同高，正确率
95.0% 与 85.0% 仍需逐场心算；趋势图正确率是逐周期汇总比值，也分
不出同周期内的两场；统计卡片平均正确率是全库均值，同样分不出单场）。
本轮：记录 `charNum` / `wrongNum` 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“正确率”列（表头末位、行末单元格），单场
正确率由行内 `charNum − wrongNum` 派生（下限钳制为 0，防脏数据
`wrongNum` 大于 `charNum`，与摘要 `average_accuracy` 的单场原值、
趋势 `accuracy` 同款派生口径，见 ADR-257/281），数值 1 位小数、
单位“%”，与键准列同款百分数量纲、阈值着色（≥98 成功色、≥95 提示色，
其余正文色）；字数为 0 的场无正确率可言、缺失 / 非法 / 负值以 "-"
兜底。既有九列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录
占位均不动；趋势图、统计卡片、导出、快照与明细载体均不动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计确认最近成绩表是最后一个只有单场键准、没有单场字符正确率
维度的个人中心展示面（趋势图逐周期正确率已在 Phase 55 下发，统计
卡片平均正确率已在 Phase 67 下发，见 ADR-257/281；多设备水位同步
与 52dazi 官方格式仍为后续候选，仍待用户决策）。

## 决策

- 单场正确率由 QML 侧 `_accuracyValue(charNum, wrongNum)` 派生并由
  `_formatAccuracy(charNum, wrongNum)` 展示：正确字数 = 已归一的单场
  字数减错误字数、下限钳制为 0（与 `_formatCorrectChars` / 摘要
  `total_correct_chars` / 趋势 `correctChars` 同款派生口径，见
  ADR-255/265；不是平均键准 `keyAccuracy`——键准是击键准确率，
  正确率是字符正确字数占比，见 ADR-273）→ 单场正确率 =
  正确字数 / 单场字数 × 100，数值 1 位小数、单位“%”（与键准列同款
  百分数量纲，不是统计卡片平均正确率——那是各场正确率原值的均值，
  见 ADR-281；不是趋势逐周期 `accuracy`——那是周期内汇总比值，
  见 ADR-257，仅聚合粒度不同）→ 字数为 0 的场、任一输入
  `undefined` / `null` / 负值 / NaN 以 "-" 兜底（与
  `_formatSessionTime` / `_formatErrorChars` / `_formatCorrectChars`
  同款守卫；网关 `_safe_int` 已把 `charNum` / `wrongNum` 的缺失 /
  非法 / 负值钳制为 0，本分支只防快照外注入的脏记录）→
  ProfileRecentResults 表头与行末新增“正确率”列（峰值速度列之后、
  表头末位，宽 70、右对齐，单元格阈值着色 ≥98 成功色、≥95 提示色，
  与键准列同款）→ 既有九列顺序、取值、行高、斑马纹、键准着色、右键
  复制、空态均不动 → 趋势图与统计卡片、设置页按日趋势与单字轨迹、
  导出与快照原样不动，正确率列不直绑桥接属性，取值仍走页面下发的
  快照记录。
- 演进（有意变更，非放宽）：`test_phase51_closure.py` 的表头断言
  随十列演进（正确率末位，测试改名
  `test_nine_headers_in_order_with_peak_speed_last`→
  `test_ten_headers_in_order_with_accuracy_last`）；
  `test_phase58_closure.py` 与 `test_phase60_closure.py`
  的表头常量与断言随十列演进（`HEADER_LABELS` /
  `HEADER_IDS` 补“正确率”/ `hAccuracy`，测试改名
  `test_nine_headers_in_order_with_peak_speed_last`→
  `test_ten_headers_in_order_with_accuracy_last`）；
  `test_phase61_closure.py`、`test_phase62_closure.py`、
  `test_phase63_closure.py`、`test_phase64_closure.py`、
  `test_phase66_closure.py` 与 `test_phase67_closure.py`
  的“最近成绩表九列原样不动”断言随十列演进（测试改名
  `test_recent_results_nine_columns_unchanged`→
  `test_recent_results_ten_columns_unchanged`，补正确率列与
  `_formatAccuracy` 断言）；
  `test_phase65_closure.py` 与
  `tests/test_phase65_part1_recent_results_peak_speed.py`
  的表头断言随十列演进（测试改名
  `test_nine_headers_in_order_with_peak_speed_last`→
  `test_ten_headers_in_order_with_accuracy_last`）；
  `test_qml_profile_page_complete.py` 的表头断言随十列演进
  （补 `hAccuracy` 与“正确率”）。
- 编号说明：Phase 68 的 ADR 是连续的——283（part1），收口
  属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：单场正确率列只读展示，不参与排序键与窗口判定；
  记录其余字段口径与取整不动。
- 不改正确率定义：单场正确率是单场正确字数 / 单场字数 × 100（正确
  字数即已归一的单场字数减错误字数、下限钳制为 0），不是各场
  `keyAccuracy` 原值的均值（那是平均键准，见 ADR-273），不是全库
  比值（总正确字数 / 总字数 × 100 是另一统计量，见 ADR-281）；
  不由平均速度、字数或总耗时反推。
- 不改网关与记录载体：`_normalize_record` 不新增键，记录键集不动；
  单场正确率只在最近成绩表行内派生，不进快照与明细载体。
- 不改摘要与统计卡片：不给摘要加单场正确率字段，不给统计卡片加
  正确率卡片；统计卡片平均正确率与本列只是聚合粒度不同，口径一致
  （各场原值 vs 各场原值的均值）。
- 不改趋势图与单字轨迹：逐周期正确率指标原样不动；本轮只补
  最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
  单场正确率只进最近成绩表，不进导出文本。
- 不改右键复制：最近成绩表复制仍走既有 `scoreText`；行高、斑马纹、
  键准着色、空态均不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase68_part1_recent_results_accuracy.py` 15 项
  与既有网关、Phase 50–67 part1 与收口、整页与快照与趋势图组件
  计 568 项全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3667 通过 / 28 失败 / 6 错误；失败与错误节点 34 项
  与基线 fail_after.txt 34 个节点逐项一致，新增失败为 0
  （通过数较 Phase 67-part2 全量 +15，恰为本轮新增的 15 项 part1
  测试；失败节点仍为既有环境性失败，见本轮全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase68_part1.txt`）。

## 后续

- Phase 68-part1 完成；Phase 68 收口属下轮候选：个人中心
  最近成绩表至此在日期、段、速度、键准、字数、耗时、错字与
  正确字、峰值速度之外，有单场正确率同口径列：同键准不同正确率的
  两场在正确率列上不再同高。下一次表头集、正确率口径或列顺序语义
  漂移时，报红的是本轮测试，而不是悄悄把单场正确率画成平均键准
  或把列画错位置。
- 至此，个人中心最近成绩表十列（日期 / 段 / 速度 / 键准 / 字数 /
  耗时 / 错字 / 正确字 / 峰值速度 / 正确率）均已下发；多设备水位
  同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
