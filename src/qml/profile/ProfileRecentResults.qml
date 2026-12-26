import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15
import RinUI
import "../components"
import "../helpers/FocusScroll.js" as FocusScroll

// 个人中心最近成绩区块：表头行（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时 / 最快字耗时 / 最长连对 / 最长连错 / 平均连对 / 平均连错）
// + 历史记录 ListView（id historyList，斑马纹行、键准着色、右键复制
// 成绩文本）+ 无记录 EmptyState。整体自洽于本组件，页面不再持有该区块；
// 桥接经上下文 appBridge 直引，不另设 bridge 属性（与 settings/ 区块
// 及 ProfileTrendChart 约定一致）。
// 间距常量取自原页面根属性：__xs 为 4、__sm 为 8、__md 为 16，组件内自给。
// 耗时列（Phase 51-part1）：记录自带单场 time（秒，网关归一化），
// 与统计卡片总耗时同款分档显示（<60 秒按秒、<3600 秒按分钟、
// 其余按小时，数值 1 位小数），缺失 / 非法 / 负值以 "-" 兜底；
// 错字列（Phase 58-part1）：记录自带单场 wrongNum（网关 _normalize_record
// 以 _safe_int 归一，缺失 / 非法 / 负值已钳制为 0），整数字数、单位“字”，
// 显示侧对 undefined / null / 负值 / NaN 再以 "-" 兜底；
// 正确字列（Phase 60-part1）：单场正确字数由行内 charNum − wrongNum
// 派生（已归一的单场字数减错误字数，下限钳制为 0，防脏数据
// wrongNum 大于 charNum，与摘要 total_correct_chars、趋势 correctChars
// 同款派生口径，见 ADR-255/265），整数字数、单位“字”，缺失 / 非法 /
// 负值以 "-" 兜底；
// 峰值速度列（Phase 65-part1）：记录自带单场 peakSpeed（字/分，单场内的
// 峰值速度 ctx.peaks.speed，网关 _normalize_record 以 _safe_float 归一，
// 缺失 / 非法归一为 0.0，负值不归零、由显示侧兜底），数值 1 位小数，
// 与速度列同款无单位裸数显示、柱色主色（速率量纲，与趋势图峰值速度
// 指标同款，见 ADR-275）；缺失 / 非法 / 负值以 "-" 兜底；
// 正确率列（Phase 68-part1）：单场正确率由行内 charNum − wrongNum
// 派生（已归一的单场字数减错误字数，下限钳制为 0，防脏数据
// wrongNum 大于 charNum，与摘要 average_accuracy 的单场原值、趋势
// accuracy 同款派生口径，见 ADR-257/281），数值 1 位小数、单位“%”，
// 与键准列同款百分数量纲、阈值着色（≥98 成功色、≥95 提示色）；
// 字数为 0 的场无正确率可言、缺失 / 非法 / 负值以 "-" 兜底；
// 击键总数列（Phase 106-part1）：记录自带单场 keyStrokeCount（网关
// _normalize_record 以 _safe_int 归一，缺失 / 非法 / 负值已钳制为 0），
// 整数计数、单位“次”，显示侧对 undefined / null / 负值 / NaN 再以 "-"
// 兜底；不是单场击键速率 keyStroke（键/秒，见 ADR-336）——keyStrokeCount
// 是单场敲键总次数，与趋势图总击键总数同款字段、不同聚合（见 ADR-357），
// 单场原值直接整显，不由速度、字数、耗时或击键速率反推；
// 回改列（Phase 107-part1）：记录自带单场 correctionCount（网关
// _normalize_record 以 _safe_int 归一，缺失 / 非法 / 负值已钳制为 0），
// 整数计数、单位“次”，显示侧对 undefined / null / 负值 / NaN 再以 "-"
// 兜底；不是退格次数 backspaceCount（键，见 ADR-295）——correctionCount
// 只计回改动作，backspaceCount 只计退格键（见 ADR-293）；不是逐周期
// 总修正次数 corrections（各场 correctionCount 原值的和，见 ADR-293）、
// 平均修正次数 avgCorrections（各场原值的均值，见 ADR-329）或峰值修正
// 次数 peakCorrections（各场原值的最大值，见 ADR-331），回改列是单场原值
// 本身；单场原值直接整显，不由键准、码长或退格次数反推；
// 退格列（Phase 108-part1）：记录自带单场 backspaceCount（网关
// _normalize_record 以 _safe_int 归一，缺失 / 非法 / 负值已钳制为 0），
// 整数计数、单位“键”，显示侧对 undefined / null / 负值 / NaN 再以 "-"
// 兜底；不是回改次数 correctionCount（次，见 ADR-361）——backspaceCount
// 只计退格键，correctionCount 只计回改动作（见 ADR-295）；不是逐周期
// 总退格次数 backspaces（各场 backspaceCount 原值的和，见 ADR-295）、
// 平均退格次数 avgBackspaces（各场原值的均值，见 ADR-333）或峰值退格
// 次数 peakBackspaces（各场原值的最大值，见 ADR-335），退格列是单场原值
// 本身；单场原值直接整显，不由键准、码长或回改次数反推；
// 打词率列（Phase 109-part1）：记录自带单场 wordTypingRate（网关
// _normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0，
// 负值不归零、由显示侧兜底，与峰值速度列同款，见 ADR-275），数值 1 位
// 小数、单位“%”，与键准列同款百分数量纲（见 ADR-301）；不是键准
// keyAccuracy（%，见 ADR-273）——keyAccuracy 只计按键正确率，
// wordTypingRate 只计词组字符占总已输入字符的比率（见 ADR-301）；
// 不是逐周期平均打词率 avgWordTypingRate（各场原值的均值，见 ADR-301）
// 或峰值打词率 peakWordTypingRate（各场原值的最大值，见 ADR-321），
// 打词率列是单场原值本身；单场原值直接显示，不由速度、字数或键准反推；
// 标顶列（Phase 110-part1）：记录自带单场 biaoDingCount（网关
// _normalize_record 以 _safe_int 归一，缺失 / 非法 / 负值钳制为 0，
// 与退格列同款，见 ADR-363），整数计数、单位“次”，与回改列同款
// 量纲（见 ADR-361）；不是回改次数 correctionCount（次，见 ADR-361）
// ——correctionCount 只计回改动作，biaoDingCount 只计标顶次数
// （标点键 20ms 内随上屏文本末字标点计 1 次，见 typing_events.py）；
// 不是逐周期总标顶次数 biaoDings（各场原值的和，见 ADR-297）、
// 平均标顶次数 avgBiaoDings（各场原值的均值，见 ADR-337）或峰值
// 标顶次数 peakBiaoDings（各场原值的最大值，见 ADR-339），标顶列
// 是单场原值本身；单场原值直接整显，不由键准、码长或回改次数反推；
// 峰值击键列（Phase 111-part1）：记录自带单场 peakKeyStroke（网关
// _normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0，
// 负值不归零、由显示侧兜底，与峰值速度列同款，见 ADR-275），数值 1 位
// 小数、与峰值速度列同款无单位裸数显示（速率量纲，与趋势图峰值击键
// 指标同款，见 ADR-307）；不是单场击键速率 keyStroke（键/秒，见
// ADR-336）——keyStroke 是整场击键速率（击键总数 / 耗时），
// peakKeyStroke 是单场内峰值击键速率（各次提交时段内击键速率的
// 最大值，见 typing_events.py PeaksUpdated）；不是逐周期峰值击键
// peakKeyStroke（各场原值的最大值，见 ADR-307）或平均峰值击键
// avgPeakKeyStroke（各场原值的均值，见 ADR-309），峰值击键列是单场
// 原值本身；单场原值直接显示，不由击键总数、耗时或字数反推——
// ADR-363 称峰值击键“由既有三列完全决定”不成立：running 最大值
// 取决于全程节奏（先快后慢与匀速两场终值相同、峰值不同），与峰值
// 速度列同款 running 峰值口径，见 ADR-369；
// 最短码长列（Phase 112-part1）：记录自带单场 peakCodeLength（网关
// _normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0，
// 负值不归零、由显示侧兜底，与峰值速度列同款，见 ADR-275），数值 2 位
// 小数、与峰值速度列同款无单位裸数显示（码长量纲，键/字，与趋势图峰值
// 码长指标同款，见 ADR-303）；不是整场平均码长 codeLength（键/字，见
// ADR-313）——codeLength 是整场击键总数 / 字数（SessionStat 终值），
// peakCodeLength 是单场内最短码长（各次提交时码长的最小值，见
// typing_events.py PeaksUpdated，仅当 codeLength 更小时才更新，码长
// 越低越好，1 秒峰值守卫同样适用，见 ADR-143）；不是逐周期峰值码长
// peakCodeLength（各场原值的最小值，见 ADR-303）或平均峰值码长
// avgPeakCodeLength（各场原值的均值，见 ADR-305），最短码长列是单场
// 原值本身；单场原值直接显示，不由击键总数、字数或键准反推——
// ADR-363 称最短码长“由既有三列完全决定”不成立：running 最小值
// 取决于全程节奏（开局打词与码长平稳的两场终值相同、峰值不同），
// 与峰值速度列同款 running 峰值口径，见 ADR-371；0.0 是“峰值未出现”
// 哨兵（PeaksUpdated 初值 inf、落库记 0.0，见 metrics.py
// _peak_code_length），显示侧以 "-" 兜底（与趋势图逐周期峰值码长只计
// > 0 原值同款，见 ADR-303）；
// 平均码长列（Phase 113-part1）：记录自带单场 codeLength（网关
// _normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0，
// 负值不归零、由显示侧兜底，与峰值速度列同款，见 ADR-275），数值 2 位
// 小数、与峰值速度列同款无单位裸数显示（码长量纲，键/字，与趋势图平均
// 码长指标同款，见 ADR-299）；不是单场最短码长 peakCodeLength（键/字，
// 见 ADR-371）——peakCodeLength 是单场内最短码长（各次提交时码长的最
// 小值，见 typing_events.py PeaksUpdated），codeLength 是整场平均码长
// （整场击键总数 / 字数，SessionStat 终值，见 ADR-299）；不是逐周期平均
// 码长 avgCodeLength（各场 codeLength 原值的均值，见 ADR-299）或平均峰值
// 码长 avgPeakCodeLength（各场 peakCodeLength 原值的均值，见 ADR-305），
// 平均码长列是单场原值本身；单场原值直接显示，不由击键总数、字数或键准
// 反推——数值上等于击键总数 / 字数，但列是落库原值直显（注册表
// history_key 为 codeLength、history_precision 为 2，见 metrics.py；
// 与正确率列同款——正确率亦由 charNum / wrongNum 派生仍独立成列，见
// ADR-283），且与最短码长配对（平均 vs 单场最小，同速度 / 峰值速度配对，
// 见 ADR-275）；0.0 是“无字场”哨兵（char_count 为 0 时 SessionStat
// codeLength 返回 0.0，见 ADR-299），显示侧以 "-" 兜底（与趋势图逐周期
// 平均码长不计无字场同款，见 ADR-299）；
// 击键列（Phase 114-part1）：记录自带单场 keyStroke（网关
// _normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0，
// 负值不归零、由显示侧兜底，与峰值速度列同款，见 ADR-275），数值 1 位
// 小数、与峰值速度列同款无单位裸数显示（速率量纲，键/秒，与趋势图平均
// 击键指标同款，见 ADR-311）；不是单场击键总数 keyStrokeCount（次，见
// ADR-359）——keyStrokeCount 是单场敲键总次数，keyStroke 是整场击键
// 速率（击键总数 / 耗时，见 SessionStat.keyStroke，time 为 0 时记 0.0，
// 见 ADR-259）；不是单场峰值击键 peakKeyStroke（键/秒，见 ADR-369）
// ——peakKeyStroke 是单场内峰值击键速率（各次提交时段内击键速率的最
// 大值，见 typing_events.py PeaksUpdated）；不是逐周期平均击键
// avgKeyStroke（各场 keyStroke 原值的均值，见 ADR-311）或逐周期峰值击键
// peakKeyStroke（各场原值的最大值，见 ADR-307），击键列是单场原值本身；
// 单场原值直接显示，不由击键总数、耗时或字数反推——数值上等于击键总数 /
// 耗时、亦等于平均码长 × 速度 / 60，但列是落库原值直显（注册表
// history_key 为 keyStroke、history_precision 为 2，见 metrics.py；
// 与正确率列同款——正确率亦由 charNum / wrongNum 派生仍独立成列，见
// ADR-283），且与峰值击键配对（平均 vs 单场峰值，同速度 / 峰值速度配对，
// 见 ADR-275）；0.0 可直显（time 为 0 的场记 0.0 是落库值本身，与速度
// 同款，见 ADR-259；与平均码长列不同：码长 0.0 是“无字场”哨兵，见
// ADR-299）；
// 有效速度列（Phase 115-part1）：记录自带单场 effectiveSpeed（网关
// _normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0，
// 负值不归零、由显示侧兜底，与峰值速度列同款，见 ADR-275），数值 1 位
// 小数、与速度列同款无单位裸数显示（有效速度量纲，字/分，与趋势图平均
// 有效速度指标同款，见 ADR-315）；不是整场速度 speed（字/分，见
// ADR-259）——speed 是整场速度原值，effectiveSpeed 是扣错后有效速度
// （整场速度 × 字准 / 100，见 SessionStat.effectiveSpeed）；不是逐周期
// 平均有效速度 avgEffectiveSpeed（各场有效速度派生值的均值，见 ADR-315）
// 或逐周期峰值有效速度 peakEffectiveSpeed（各场有效速度派生值的最大值，
// 见 ADR-317），有效速度列是单场原值本身；单场原值直接显示，不由速度、
// 字数或正确率反推——数值上等于速度 × 正确率 / 100，但列是落库原值直显
// （注册表 history_key 为 effectiveSpeed、history_precision 为 2，见
// metrics.py；与正确率列同款——正确率亦由 charNum / wrongNum 派生仍独立
// 成列，见 ADR-283），且与速度配对（原值 vs 扣错后有效值，同速度 / 峰值
// 速度配对，见 ADR-275）；0.0 可直显（speed 为 0 的场记 0.0 是落库值本
// 身，与速度同款，见 ADR-259）；
// 后端：有效速度自本轮起落库（注册表 history_key 由 None 改为
// effectiveSpeed，网关 _normalize_record 补归一，见 ADR-377；趋势图平均 /
// 峰值有效速度仍由 speed 与 charNum / wrongNum 派生，不读落库值——
// Phase 115 前落库的旧记录无此键、归一为 0.0，若读落库值会把旧场计 0
// 拉低周期均值，见 ADR-353）；桥接 / 快照 / 页面链路原样不动。
// 字准列（Phase 116-part1）：记录自带单场 accuracy（网关
// _normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0，
// 负值不归零、由显示侧兜底，与峰值速度列同款，见 ADR-275），数值 1 位
// 小数、单位“%”，与键准 / 正确率列同款百分数量纲（见 ADR-273/283）；
// 不是正确率列——正确率由行内 charNum − wrongNum 派生、字数为 0 的场以
// "-" 兜底（见 ADR-283），字准是落库原值直显（注册表 history_key 为
// accuracy、history_precision 为 2，见 metrics.py；SessionStat.accuracy
// = (char_count − wrong_char_count) / char_count × 100，字数为 0 的场
// 记 100.0，见 ADR-379）；非空正常场两列逐行相同（ADR-377 的判断在此
// 范围内成立），空字场字准列显 "100.0%"、正确率列显 "-"（脏数据
// wrongNum 大于 charNum 时亦不同：字准落库负值、显示侧以 "-" 兜底，
// 正确率钳制为 0.0%，见 ADR-379）；不是逐周期平均正确率 avgAccuracy
// （各场正确率原值的均值，见 ADR-281）或逐周期峰值正确率 peakAccuracy
// （各场正确率原值的最大值，见 ADR-319），字准列是单场原值本身；单场
// 原值直接显示，不由速度、字数或正确率反推；0.0 可直显（错字等于字数
// 的场记 0.0 是落库值本身，与速度同款，见 ADR-259）；
// 后端：字准自本轮起落库（注册表 history_key 由 None 改为 accuracy，
// 网关 _normalize_record 补归一，见 ADR-379；趋势图平均 / 峰值正确率
// 仍由 charNum / wrongNum 派生，不读落库值——Phase 116 前落库的旧记录
// 无此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 字数为 0 的场不计入趋势均值——落库 accuracy 对无字场记 100.0，趋势
// 口径不收该约定，见 ADR-379）；桥接 / 快照 / 页面链路原样不动。
// 有效字数列（Phase 117-part1）：记录自带单场 penalizedCharCount
// （网关 _normalize_record 以 _safe_int 归一，缺失 / 非法归一为 0，
// 负值钳制为 0，与击键总数列同款，见 ADR-359），整数计数、单位“字”，
// 与字数 / 错字 / 正确字列同款整数字数显示（见 ADR-263/267）；不是
// 正确字列——正确字由行内 charNum − wrongNum 派生、下限钳制为 0（见
// ADR-267），有效字数是落库原值直显（注册表 history_key 为
// penalizedCharCount、history_precision 为 None，见 metrics.py；
// SessionStat.penalized_char_count = max(0, char_count −
// wrong_char_count × 5)，错一罚五有效字数，见 ADR-147）；不是整场
// 速度 speed——开关开启后 speed 改用 penalized_char_count 计算（见
// ADR-147），有效字数是字数本身不是速度；不是逐周期平均 / 峰值有效
// 字数（趋势图不设该指标，见 ADR-381），有效字数列是单场原值本身；
// 单场原值直接显示，不由字数、错字或正确字反推——数值上等于字数 −
// 错字 × 5（下限 0），但列是落库原值直显（与正确率列同款——正确率
// 亦由 charNum / wrongNum 派生仍独立成列，见 ADR-283），且与错一罚
// 五速度配对（开关开启后速度由有效字数导出，同速度 / 峰值速度配对，
// 见 ADR-275）；0 可直显（错字过多致有效字数为 0 的场记 0 是落库值
// 本身，与速度同款，见 ADR-259）；
// 后端：有效字数自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-381；趋势图不加指标——旧记录无
// 此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353）；
// 桥接 / 快照 / 页面链路原样不动。
// 回改率列（Phase 118-part1）：记录自带单场 correctionRate
// （网关 _normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0，
// 负值不钳制、落库保留，显示侧以 "-" 兜底，与字准列同款，见 ADR-379），
// 数值 1 位小数、单位“%”，与字准 / 键准 / 打词率列同款百分数量纲
// （见 ADR-273/283/365）；不是回改列——回改是单场 correctionCount
// 原值整数计数、单位“次”（见 ADR-361），回改率是回改次数占已打字数
// 的百分比（SessionStat.correction_rate = correction_count /
// char_count × 100，字数为 0 的场记 0.0，无字则无回改，与字准列的
// 空字场 100.0 不同是定义不同，见 ADR-383）；不是键准列——键准由
// 击键总数、退格与回改 × 码长派生（见 SessionStat.keyAccuracy），
// 回改率只计回改与字数；不是逐周期平均回改率（趋势图不设该指标，
// 见 ADR-383），回改率列是单场原值本身；单场原值直接显示，不由
// 回改或字数反推——数值上等于回改 / 字数 × 100，但列是落库原值
// 直显（与正确率列同款——正确率亦由 charNum / wrongNum 派生仍独立
// 成列，见 ADR-283）；0.0 可直显（无回改的场记 0.0 是落库值本身，
// 与速度同款，见 ADR-259）；
// 后端：回改率自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-383；趋势图不加指标——旧记录无
// 此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 趋势平均回改次数仍由 correctionCount 原值派生，不读落库值，见
// ADR-329）；桥接 / 快照 / 页面链路原样不动。
// 退格率列（Phase 119-part1）：记录自带单场 backspaceRate
// （网关 _normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0，
// 负值不钳制、落库保留，显示侧以 "-" 兜底，与字准列同款，见 ADR-379），
// 数值 1 位小数、单位“%”，与字准 / 键准 / 打词率列同款百分数量纲
// （见 ADR-273/283/365）；不是退格列——退格是单场 backspaceCount
// 原值整数计数、单位“键”（见 ADR-363），退格率是退格次数占已打字数
// 的百分比（SessionStat.backspace_rate = backspace_count /
// char_count × 100，字数为 0 的场记 0.0，无字则无退格，与字准列的
// 空字场 100.0 不同是定义不同，见 ADR-385）；不是键准列——键准由
// 击键总数、退格与回改 × 码长派生（见 SessionStat.keyAccuracy），
// 退格率只计退格与字数；不是回改率列——回改率只计回改与字数（见
// ADR-383），退格率只计退格与字数；不是逐周期平均退格率（趋势图不
// 设该指标，见 ADR-385），退格率列是单场原值本身；单场原值直接显
// 示，不由退格或字数反推——数值上等于退格 / 字数 × 100，但列是落库
// 原值直显（与正确率列同款——正确率亦由 charNum / wrongNum 派生仍独
// 立成列，见 ADR-283）；0.0 可直显（无退格的场记 0.0 是落库值本身，
// 与速度同款，见 ADR-259）；
// 后端：退格率自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-385；趋势图不加指标——旧记录无
// 此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 趋势平均退格次数仍由 backspaceCount 原值派生，不读落库值，见
// ADR-333）；桥接 / 快照 / 页面链路原样不动。
// 标顶率列（Phase 120-part1）：记录自带单场 biaoDingRate
// （网关 _normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0，
// 负值不钳制、落库保留，显示侧以 "-" 兜底，与字准列同款，见 ADR-379），
// 数值 1 位小数、单位“%”，与字准 / 键准 / 打词率列同款百分数量纲
// （见 ADR-273/283/365）；不是标顶列——标顶是单场 biaoDingCount
// 原值整数计数、单位“次”（见 ADR-367），标顶率是标顶次数占已打字数
// 的百分比（SessionStat.biao_ding_rate = biao_ding_count /
// char_count × 100，字数为 0 的场记 0.0，无字则无标顶，与字准列的
// 空字场 100.0 不同是定义不同，见 ADR-387）；不是键准列——键准由
// 击键总数、退格与回改 × 码长派生（见 SessionStat.keyAccuracy），
// 键准公式不含标顶，标顶率只计标顶与字数；不是回改率列——回改率只计
// 回改与字数（见 ADR-383），标顶率只计标顶与字数；不是退格率列——
// 退格率只计退格与字数（见 ADR-385），标顶率只计标顶与字数；不是
// 打词率列——打词率计非标点成词提交占比（标点不参与，见 ADR-365），
// 标顶率只计标点顶字与字数；不是逐周期平均标顶率（趋势图不设该指标，
// 见 ADR-387），标顶率列是单场原值本身；单场原值直接显示，不由标顶
// 或字数反推——数值上等于标顶 / 字数 × 100，但列是落库原值直显（与
// 正确率列同款——正确率亦由 charNum / wrongNum 派生仍独立成列，见
// ADR-283）；0.0 可直显（无标顶的场记 0.0 是落库值本身，与速度同款，
// 见 ADR-259）；
// 后端：标顶率自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-387；趋势图不加指标——旧记录无
// 此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 趋势平均标顶次数仍由 biaoDingCount 原值派生，不读落库值，见
// ADR-337）；桥接 / 快照 / 页面链路原样不动。
// 最慢字耗时列（Phase 121-part1）：记录自带单场 slowestCharTime
// （网关 _normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0，
// 负值不钳制、落库保留，显示侧以 "-" 兜底，与字准列同款，见 ADR-379），
// 数值 1 位小数、单位“秒”，与耗时列同款秒量纲（见 ADR-259）；不是
// 耗时列——耗时是单场 time 总用时（见 ADR-259），最慢字耗时是单场慢字
// 条目中的最大单字平均耗时（SessionStat.slowest_char_time =
// max(slow_chars 各条秒数)，无慢字场记 0.0，见 ADR-389）；不是峰值
// 速度列——峰值速度是单场内峰值速度（字/分，见 ADR-275），最慢字耗时
// 计单字卡顿极值（秒）；不是慢字列表 slowChars——slowChars 是单场最慢
// 10 字明细（字，秒），最慢字耗时是其最大秒数单值；不是逐周期平均最慢
// 字耗时（趋势图不设该指标，见 ADR-389），最慢字耗时列是单场原值本身；
// 单场原值直接显示，不由 slowChars 反推——数值上等于 slowChars 各条秒数
// 的最大值，但列是落库原值直显（与正确率列同款——正确率亦由 charNum /
// wrongNum 派生仍独立成列，见 ADR-283）；0.0 可直显（无慢字的场记 0.0
// 是落库值本身，与速度同款，见 ADR-259）；
// 后端：最慢字耗时自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-389；趋势图不加指标——旧记录无
// 此键、归一为 0.0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 趋势平均慢字耗时仍不设指标，见 ADR-389；TypingService.get_history_record
// 回写慢字条目进 score_data，使注册表取值与记录 slowChars 同源，见
// ADR-389）；桥接 / 快照 / 页面链路原样不动。
// 慢字个数列（Phase 122-part1）：记录自带单场 slowCharCount
// （网关 _normalize_record 以 _safe_int 归一，缺失 / 非法 / 负值钳制
// 为 0，与退格次数列同款，见 ADR-363；显示侧仍以 "-" 兜底，只防快照
// 外注入的脏记录，见 Phase 58 收口），整数计数、单位“个”，与标顶列
// 同款整数量纲（见 ADR-367）；不是最慢字耗时列——最慢字耗时是单场慢
// 字条目中的最大单字平均耗时（秒，见 ADR-389），慢字个数是其条目数
// （SessionStat.slow_char_count = len(slow_chars)，无慢字场记 0，
// 见 ADR-391）；不是 slowChars 明细——slowChars 是单场最慢 10 字明细
// （字，秒），慢字个数是其条目数单值；个数上限为 10（慢字条目至多 10
// 条，连续慢字成词时合并为一条计 1 条，见 ADR-391）；不是逐周期平均
// 慢字个数（趋势图不设该指标，见 ADR-391），慢字个数列是单场原值本身；
// 单场原值直接显示，不由 slowChars 反推——数值上等于 slowChars 条目数，
// 但列是落库原值直显（与正确率列同款——正确率亦由 charNum /
// wrongNum 派生仍独立成列，见 ADR-283）；0 可直显（无慢字的场记 0
// 是落库值本身，与速度同款，见 ADR-259）；
// 后端：慢字个数自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-391；趋势图不加指标——旧记录无
// 此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 趋势平均慢字个数仍不设指标，见 ADR-391；TypingService 无改动——
// Phase 121 已在 get_history_record 回写慢字条目进 score_data，
// 注册表取值（ctx.stat.slow_char_count）与记录 slowChars 同源，见
// ADR-389）；桥接 / 快照 / 页面链路原样不动。
// 慢字总耗时列（Phase 123-part1）：记录自带单场 slowCharTotalTime
// （网关 _normalize_record 以 _safe_float 归一，缺失 / 非法归 0.0，
// 负值落库保留、显示侧兜底，与最慢字耗时列同款，见 ADR-389；显示侧
// 仍以 "-" 兜底，只防快照外注入的脏记录，见 Phase 58 收口），数值
// 1 位小数、单位“秒”，与最慢字耗时列同款秒数量纲（见 ADR-389）；不
// 是最慢字耗时列——最慢字耗时是单场慢字条目中的最大单字平均耗时
// （秒，见 ADR-389），慢字总耗时是其各条秒数之和
// （SessionStat.slow_char_total_time = round(sum(seconds), 1)，
// 无慢字场记 0.0，见 ADR-393）；不是 slowChars 明细——slowChars 是
// 单场最慢 10 字明细（字，秒），慢字总耗时是其秒数和单值；总耗时不钳
// 制上限（条目至多 10 条、每条秒数不钳制，与最慢字耗时不钳制同款，
// 见 ADR-389）；不是逐周期平均慢字总耗时（趋势图不设该指标，见
// ADR-393），慢字总耗时列是单场原值本身；
// 单场原值直接显示，不由 slowChars 反推——数值上等于 slowChars 各条
// 秒数之和，但列是落库原值直显（与正确率列同款——正确率亦由 charNum /
// wrongNum 派生仍独立成列，见 ADR-283）；0.0 可直显（无慢字的场记
// 0.0 是落库值本身，与速度同款，见 ADR-259）；
// 后端：慢字总耗时自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-393；趋势图不加指标——旧记录无
// 此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 趋势平均慢字总耗时仍不设指标，见 ADR-393；TypingService 无改动——
// Phase 121 已在 get_history_record 回写慢字条目进 score_data，
// 注册表取值（ctx.stat.slow_char_total_time）与记录 slowChars 同源，见
// ADR-389）；桥接 / 快照 / 页面链路原样不动。
// 首字耗时列（Phase 124-part1）：记录自带单场 firstCharTime
// （事件溯源计量：首个正向 TextCommitted 事件在 apply_event 内以
// SessionStarted 写下的 last_commit_time_ms 为锚点计首字耗时，单调时钟
// 毫秒差再 round(..., 1)，不走 1 秒定时器量化的 score_data.time；暂停
// 后恢复重锚，暂停区间不计入，与用时口径一致；未按「开始」直接提交不计
// 量；只计一次，删光重打不重计；SessionCleared 与 TotalCharsSet 均归零，
// 见 ADR-395；网关 _normalize_record 以 _safe_float 归一，缺失 / 非法
// 归 0.0，负值落库保留、显示侧兜底，与最慢字耗时列同款，见 ADR-389；
// 显示侧仍以 "-" 兜底，只防快照外注入的脏记录，见 Phase 58 收口），数值
// 1 位小数、单位“秒”，与最慢字耗时列同款秒数量纲（见 ADR-389）；不
// 是耗时列——耗时是单场 time 总用时（见 ADR-259），首字耗时计开局一段；
// 不是最慢字耗时列——最慢字耗时是单场慢字条目中的最大单字平均耗时
// （秒，见 ADR-389），首字耗时与慢字条目无关；0.0 是“未测得”哨兵，显示
// "-"（与峰值码长列同款，见 ADR-371），与最慢字耗时列 0.0 可直显不同；
// 不是逐周期平均首字耗时（趋势图不设该指标，见 ADR-395），首字耗时列是
// 单场原值本身；单场原值直接显示，不由耗时反推——数值上不大于耗时，但
// 两场耗时相同首字耗时仍可不同（与正确率列同款——正确率亦由 charNum /
// wrongNum 派生仍独立成列，见 ADR-283）；
// 后端：首字耗时自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-395；趋势图不加指标——旧记录无
// 此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 趋势平均首字耗时仍不设指标，见 ADR-395；TypingService.get_history_record
// 无改动——首字耗时由事件流计量进 score_data，注册表取值与事件流同源，
// 见 ADR-395）；桥接 / 快照 / 页面链路原样不动。
// 最快字耗时列（Phase 125-part1）：记录自带单场 fastestCharTime
// （本场打得最快的那一个单字的平均耗时，秒；CharStatsService 会话级
// 单字平均耗时缓存 _session_cache / _session_dirty 取最小值，不设阈值、
// 全量单字取最小，与最慢字耗时同源对称——最慢取最大值（见 ADR-389），
// 最快取最小值；avg_ms 与最慢字耗时同款口径，含错字 500ms 罚时，见
// char_stat.py 的 accumulate；TypingService.capture_slow_chars 同调用
// 点随慢字条目一并捕获（FastestCharCaptured 事件，见 ADR-397），未走
// 捕获的回退路径由 get_history_record 现算并回写进 score_data，注册表
// 取值与记录同源，与 slow_chars 回退写法同款，见 ADR-389；
// SessionCleared 与 TotalCharsSet 均归零，见 ADR-397；网关
// _normalize_record 以 _safe_float 归一，缺失 / 非法归 0.0，负值落库
// 保留、显示侧兜底，与首字耗时列同款，见 ADR-395；显示侧仍以 "-" 兜
// 底，只防快照外注入的脏记录，见 Phase 58 收口），数值 2 位小数、单位
// “秒”——最快字值落在 0.0–0.5 秒区间，1 位小数会把真实 0.04 秒抹成
// 0.0 与“未测得”哨兵重合，故服务侧 round(..., 2)、落库 2 位、显示
// toFixed(2)，见 ADR-397；0.0 是“未测得”哨兵，显示 "-"（与首字耗时
// 列同款，见 ADR-395），与最慢字耗时列 0.0 可直显不同；不是耗时列——
// 耗时是单场 time 总用时（见 ADR-259），最快字耗时计单字平均耗时最小
// 值；不是最慢字耗时列——最慢字耗时是单场慢字条目中的最大单字平均耗时
// （秒，见 ADR-389），最快字耗时是全量单字的最小单字平均耗时；不是
// slowChars 明细——slowChars 是单场最慢 10 字明细（字，秒），最快字耗
// 时与慢字条目无关（快字不在慢字阈值内）；不是逐周期平均最快字耗时
// （趋势图不设该指标，见 ADR-397），最快字耗时列是单场原值本身；单场
// 原值直接显示，不由既有 29 列反推——最小值不是最大 / 个数 / 总和的
// 函数（与正确率列同款——正确率亦由 charNum / wrongNum 派生仍独立成
// 列，见 ADR-283）；
// 后端：最快字耗时自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-397；趋势图不加指标——旧记录无
// 此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 趋势平均最快字耗时仍不设指标，见 ADR-397；TypingService.get_history_record
// 回退路径现算最快字耗时并回写进 score_data，注册表取值与记录同源，
// 见 ADR-397）；桥接 / 快照 / 页面链路原样不动。
// 最长连对列（Phase 126-part1）：记录自带单场 longestCorrectStreak
// （本场连续打对的字数的最大值，字；按提交顺序连续提交且与原文一致
// 的字计入当前连续，一个错字打断、当前连续清零，删除 / 替换后当前连
// 续按已打文本末尾重算，历史最大值不回退——与峰值速度“峰值不回退”同
// 款语义；TextCommitted 事件流内折叠，无新增事件类型，数据已在事件流
// 内，与最快字耗时需 CharStatsService 会话缓存不同，见 ADR-399；
// SessionCleared 与 TotalCharsSet 均归零，见 ADR-399；网关
// _normalize_record 以 _safe_int 归一，缺失 / 非法 / 负值钳制为 0，与
// 慢字个数列同款，见 ADR-391；显示侧仍以 "-" 兜底，只防快照外注入的
// 脏记录，见 Phase 58 收口），整数计数、单位“字”，与标顶列同款整数
// 量纲（见 ADR-367）；0 可直显（未打出连续正确字的场记 0 是落库值本
// 身，与速度同款，见 ADR-259），不设“-”哨兵；不是错字列——错字是单
// 场错误字总数，最长连对是连续打对的最大段长；不是正确字列——正确字
// 是单场正确字总数，最长连对是其中最长的一段；不是字准列——字准是正
// 确字占比，最长连对是位置分布（错字均匀分散与集中在开头时，总数相
// 同、最长连对不同）；不是逐周期平均最长连对（趋势图不设该指标，见
// ADR-399），最长连对列是单场原值本身；单场原值直接显示，不由既有
// 30 列反推——需要逐字正确性序列，错字数只给总数不给位置分布；
// 后端：最长连对自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-399；趋势图不加指标——旧记录无
// 此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 趋势平均最长连对仍不设指标，见 ADR-399）；桥接 / 快照 / 页面链路
// 原样不动。
// 最长连错列（Phase 128-part1）：记录自带单场 longestWrongStreak
// （本场连续打错的字数的最大值，字；按提交顺序连续提交且与原文不
// 一致的字计入当前连续，一个正确字打断、当前连续清零，删除 / 替换后
// 当前连续按已打文本末尾重算，历史最大值不回退——与峰值速度“峰值不
// 回退”同款语义；TextCommitted 事件流内折叠，无新增事件类型，数据已
// 在事件流内，与最快字耗时需 CharStatsService 会话缓存不同，见
// ADR-403；SessionCleared 与 TotalCharsSet 均归零，见 ADR-403；网关
// _normalize_record 以 _safe_int 归一，缺失 / 非法 / 负值钳制为 0，与
// 慢字个数列同款，见 ADR-391；显示侧仍以 "-" 兜底，只防快照外注入的
// 脏记录，见 Phase 58 收口），整数计数、单位“字”，与标顶列同款整数
// 量纲（见 ADR-367）；0 可直显（未打出连续错误字的场记 0 是落库值本
// 身，与速度同款，见 ADR-259），不设“-”哨兵；不是错字列——错字是单
// 场错误字总数，最长连错是连续打错的最大段长；不是最长连对列——最长
// 连对是连续打对的最大段长，最长连错是连续打错的最大段长（错字均匀
// 分散与集中连错时，总数相同、最长连错不同）；不是逐周期平均最长连
// 错（趋势图不设该指标，见 ADR-403），最长连错列是单场原值本身；单
// 场原值直接显示，不由既有 31 列反推——需要逐字正确性序列，错字数
// 只给总数不给位置分布；
// 后端：最长连错自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-403；趋势图不加指标——旧记录无
// 此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 趋势平均最长连错仍不设指标，见 ADR-403）；桥接 / 快照 / 页面链路
// 原样不动。
// 平均连对列（Phase 129-part1）：记录自带单场 avgCorrectStreak
// （本场已打文本中各段连续正确字的长度均值，字，1 位小数；按提交顺序
// 连续提交且与原文一致的字成段，一个错字打断、段闭合，删除 / 替换后按
// 已打文本全量重算，无“历史最大值不回退”语义——它是当前已打文本的函
// 数，与最长连对的峰值语义不同，见 ADR-405；TextCommitted 事件流内折
// 叠，无新增事件类型，数据已在事件流内，与最快字耗时需 CharStatsService
// 会话缓存不同，见 ADR-397；SessionCleared 与 TotalCharsSet 均归零，
// 见 ADR-405；网关 _normalize_record 以 _safe_float 归一，缺失 / 非法
// 归 0.0，负值落库保留、显示侧兜底（与首字耗时列同款，见 ADR-395；显
// 示侧仍以 "-" 兜底，只防快照外注入的脏记录，见 Phase 58 收口），数值
// 1 位小数、单位“字”，与速度列同款 1 位小数显示（见 ADR-259）；0.0
// 可直显（无正确字场记 0.0 是落库值本身，与速度同款，见 ADR-259），不
// 设“-”哨兵，与错字 / 回改 / 退格等计数列同款；不是最长连对列——最长
// 连对是连续打对的最大段长，平均连对是各正确段长度的均值（两场错字总
// 数相同、最长连对相同，平均连对仍可不同，见 ADR-405）；不是字准列——
// 字准是正确字占比，平均连对是位置分布的均值；不是逐周期平均连对（趋
// 势图不设该指标，见 ADR-405），平均连对列是单场原值本身；单场原值直
// 接显示，不由既有 32 列反推——均值不是总数 / 最大值的函数，需要逐字
// 正确性序列，错字数只给总数不给位置分布；
// 后端：平均连对自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-405；趋势图不加指标——旧记录无
// 此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 趋势平均连对仍不设指标，见 ADR-405）；桥接 / 快照 / 页面链路
// 原样不动。
// 平均连错列（Phase 130-part1）：记录自带单场 avgWrongStreak
// （本场已打文本中各段连续错误字的长度均值，字，1 位小数；按提交顺序
// 连续提交且与原文不一致的字成段，一个正确字打断、段闭合，删除 / 替换后按
// 已打文本全量重算，无“历史最大值不回退”语义——它是当前已打文本的函
// 数，与最长连错的峰值语义不同，见 ADR-407；TextCommitted 事件流内折
// 叠，无新增事件类型，数据已在事件流内，与最快字耗时需 CharStatsService
// 会话缓存不同，见 ADR-397；SessionCleared 与 TotalCharsSet 均归零，
// 见 ADR-407；网关 _normalize_record 以 _safe_float 归一，缺失 / 非法
// 归 0.0，负值落库保留、显示侧兜底（与首字耗时列同款，见 ADR-395；显
// 示侧仍以 "-" 兜底，只防快照外注入的脏记录，见 Phase 58 收口），数值
// 1 位小数、单位“字”，与速度列同款 1 位小数显示（见 ADR-259）；0.0
// 可直显（无错误字场记 0.0 是落库值本身，与速度同款，见 ADR-259），不
// 设“-”哨兵，与错字 / 回改 / 退格等计数列同款；不是最长连错列——最长
// 连错是连续打错的最大段长，平均连错是各错误段长度的均值（两场错字总
// 数相同、最长连错相同，平均连错仍可不同，见 ADR-407）；不是字准列——
// 字准是正确字占比，平均连错是位置分布的均值；不是逐周期平均连错（趋
// 势图不设该指标，见 ADR-407），平均连错列是单场原值本身；单场原值直
// 接显示，不由既有 33 列反推——均值不是总数 / 最大值的函数，需要逐字
// 正确性序列，错字数只给总数不给位置分布；
// 后端：平均连错自本轮起落库（注册表末位新增 Metric，网关
// _normalize_record 补归一，见 ADR-407；趋势图不加指标——旧记录无
// 此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值，见 ADR-353；
// 趋势平均连错仍不设指标，见 ADR-407）；桥接 / 快照 / 页面链路
// 原样不动。
Frame {
    // 快照输入（ADR-146 子部分 3）：页面持有活动期快照并下发，
    // 本组件不再直绑桥接历史属性，避免缓存页面在离开后重算。
    // 右键复制仍调 appBridge.copyToClipboard（动作类调用）。
    property var typingHistoryRecords: []

    // ADR-725：记录只认数组（字符串曾逐字成行、巨数组全量建行），
    // 畸形赋值清为空态不裸崩。
    onTypingHistoryRecordsChanged: {
        if (!(Array.isArray(typingHistoryRecords) || Object.prototype.toString.call(typingHistoryRecords) === "[object V4Sequence]"))
            typingHistoryRecords = [];
        else if (typingHistoryRecords.length > 500)
            typingHistoryRecords = typingHistoryRecords.slice(0, 500);
    }

    readonly property int __xs: 4
    readonly property int __sm: 8
    readonly property int __md: 16
    radius: 8
    padding: __md

    // 单场耗时分档显示（Phase 51-part1）：与统计卡片总耗时同款
    // 阈值与单位，数值 1 位小数；缺失 / 非法 / 负值以 "-" 兜底。
    function _formatSessionTime(seconds) {
        if (seconds === undefined || seconds === null || seconds < 0) return "-";
        if (typeof seconds !== "number" || !Number.isFinite(seconds) || seconds > 1000000000000000) return "-";
        var s = Number(seconds);
        if (isNaN(s) || s < 0) return "-";
        if (s < 60) return s.toFixed(1) + qsTr("秒");
        if (s < 3600) return (s / 60).toFixed(1) + qsTr("分钟");
        return (s / 3600).toFixed(1) + qsTr("小时");
    }

    // 单场错误字数显示（Phase 58-part1）：整数字数、单位“字”；
    // 缺失 / 非法 / 负值以 "-" 兜底（网关已归一化，本分支只防
    // 快照外注入的脏记录）。
    function _formatErrorChars(count) {
        if (count === undefined || count === null || count < 0) return "-";
        if (typeof count !== "number" || !Number.isFinite(count) || count > 1000000000000000) return "-";
        var n = Number(count);
        if (isNaN(n) || n < 0) return "-";
        return Math.trunc(n) + qsTr("字");
    }

    // 单场正确字数显示（Phase 60-part1）：已归一的单场字数减错误字数，
    // 下限钳制为 0（防脏数据 wrongNum 大于 charNum，网关层不改——
    // wrongNum 原值保留，见 Phase 58 收口；派生口径与摘要
    // total_correct_chars、趋势 correctChars 一致）；整数字数、单位“字”；
    // 任一输入缺失 / 非法 / 负值以 "-" 兜底。
    function _formatCorrectChars(charNum, wrongNum) {
        if (charNum === undefined || charNum === null || charNum < 0) return "-";
        if (wrongNum === undefined || wrongNum === null || wrongNum < 0) return "-";
        if (typeof charNum !== "number" || !Number.isFinite(charNum)
                || typeof wrongNum !== "number"
                || !Number.isFinite(wrongNum)
                || charNum > 1000000000000000
                || wrongNum > 1000000000000000) return "-";
        var c = Number(charNum);
        var w = Number(wrongNum);
        if (isNaN(c) || isNaN(w) || c < 0 || w < 0) return "-";
        return Math.trunc(Math.max(c - w, 0)) + qsTr("字");
    }

    // 单场峰值速度显示（Phase 65-part1）：记录自带单场 peakSpeed
    // 原值（字/分，单场内的峰值速度 ctx.peaks.speed，见 ADR-275），
    // 数值 1 位小数，与速度列同款无单位裸数显示（不是最高速度
    // maxSpeed——maxSpeed 是各场 speed 原值的最大值，见 ADR-271）；
    // 缺失 / 非法 / 负值以 "-" 兜底（网关 _safe_float 不钳制负值，
    // 与单场 time 同款“负值由显示侧兜底”，见 Phase 51 收口）。
    function _formatPeakSpeed(value) {
        if (value === undefined || value === null || value < 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1);
    }

    // 单场正确率数值（Phase 68-part1）：_formatAccuracy 与行着色共用——
    // 已归一的单场字数减错误字数，下限钳制为 0；字数为 0 的场、任一输入
    // 缺失 / 非法 / 负值返回 null（无正确率可言，显示侧以 "-" 兜底），
    // 其余返回 0.0–100.0 的数值（1 位小数取整在 _formatAccuracy 出项时做）。
    function _accuracyValue(charNum, wrongNum) {
        if (charNum === undefined || charNum === null || charNum < 0) return null;
        if (wrongNum === undefined || wrongNum === null || wrongNum < 0) return null;
        if (typeof charNum !== "number" || !Number.isFinite(charNum)
                || typeof wrongNum !== "number"
                || !Number.isFinite(wrongNum)
                || charNum > 1000000000000000
                || wrongNum > 1000000000000000) return null;
        var c = Number(charNum);
        var w = Number(wrongNum);
        if (isNaN(c) || isNaN(w) || c < 0 || w < 0 || c <= 0) return null;
        return 100.0 * Math.max(c - w, 0) / c;
    }

    // 单场正确率显示（Phase 68-part1）：已归一的单场字数减错误字数，
    // 下限钳制为 0（防脏数据 wrongNum 大于 charNum，与 _formatCorrectChars
    // / 摘要 total_correct_chars / 趋势 correctChars 同款派生口径，
    // 见 ADR-257/265）；数值 1 位小数、单位“%”（与键准列同款百分数量纲）；
    // 字数为 0 的场无正确率可言、任一输入缺失 / 非法 / 负值以 "-" 兜底。
    function _formatAccuracy(charNum, wrongNum) {
        var acc = _accuracyValue(charNum, wrongNum);
        if (acc === null) return "-";
        return acc.toFixed(1) + "%";
    }

    // 单场击键总数显示（Phase 106-part1）：记录自带单场 keyStrokeCount
    // 原值（次，单场敲键总次数，网关 _normalize_record 以 _safe_int 归一，
    // 缺失 / 非法归一为 0，负值钳制为 0），整数计数、单位“次”；
    // 缺失 / 非法 / 负值以 "-" 兜底（与单场错字列同款整显 + 单位，
    // 见 Phase 58 收口）；不是单场击键速率 keyStroke（键/秒）。
    function _formatKeyStrokeCount(count) {
        if (count === undefined || count === null || count < 0) return "-";
        if (typeof count !== "number" || !Number.isFinite(count) || count > 1000000000000000) return "-";
        var n = Number(count);
        if (isNaN(n) || n < 0) return "-";
        return Math.trunc(n) + qsTr("次");
    }

    // 单场回改次数显示（Phase 107-part1）：记录自带单场 correctionCount
    // 原值（次，单场回改次数，网关 _normalize_record 以 _safe_int 归一，
    // 缺失 / 非法归一为 0，负值钳制为 0），整数计数、单位“次”；
    // 缺失 / 非法 / 负值以 "-" 兜底（与单场击键总数列同款整显 + 单位，
    // 见 Phase 106 收口）；不是退格次数 backspaceCount（键）。
    function _formatCorrectionCount(count) {
        if (count === undefined || count === null || count < 0) return "-";
        if (typeof count !== "number" || !Number.isFinite(count) || count > 1000000000000000) return "-";
        var n = Number(count);
        if (isNaN(n) || n < 0) return "-";
        return Math.trunc(n) + qsTr("次");
    }

    // 单场退格次数显示（Phase 108-part1）：记录自带单场 backspaceCount
    // 原值（键，单场退格键次数，网关 _normalize_record 以 _safe_int 归一，
    // 缺失 / 非法归一为 0，负值钳制为 0），整数计数、单位“键”；
    // 缺失 / 非法 / 负值以 "-" 兜底（与单场回改列同款整显 + 单位，
    // 见 Phase 107 收口）；不是回改次数 correctionCount（次）。
    function _formatBackspaceCount(count) {
        if (count === undefined || count === null || count < 0) return "-";
        if (typeof count !== "number" || !Number.isFinite(count) || count > 1000000000000000) return "-";
        var n = Number(count);
        if (isNaN(n) || n < 0) return "-";
        return Math.trunc(n) + qsTr("键");
    }

    // 单场打词率显示（Phase 109-part1）：记录自带单场 wordTypingRate
    // 原值（%，词组字符占总已输入字符的比率，网关 _normalize_record
    // 以 _safe_float 归一，缺失 / 非法归一为 0.0，负值不归零、由显示侧
    // 兜底，与峰值速度列同款，见 Phase 65 收口），数值 1 位小数、单位“%”
    // （与键准列同款百分数量纲，见 ADR-301）；不是键准 keyAccuracy。
    function _formatWordTypingRate(rate) {
        if (rate === undefined || rate === null || rate < 0) return "-";
        if (typeof rate !== "number" || !Number.isFinite(rate) || rate > 1000000000000000) return "-";
        var v = Number(rate);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1) + "%";
    }

    // 单场标顶次数显示（Phase 110-part1）：记录自带单场 biaoDingCount
    // 原值（次，标点键 20ms 内随上屏文本末字标点计 1 次，网关
    // _normalize_record 以 _safe_int 归一，缺失 / 非法 / 负值钳制为 0，
    // 与退格列同款，见 ADR-363），整数计数、单位“次”（与回改列同款
    // 量纲，见 ADR-361）；不是回改次数 correctionCount。
    function _formatBiaoDingCount(count) {
        if (count === undefined || count === null || count < 0) return "-";
        if (typeof count !== "number" || !Number.isFinite(count) || count > 1000000000000000) return "-";
        var n = Number(count);
        if (isNaN(n) || n < 0) return "-";
        return Math.trunc(n) + qsTr("次");
    }

    // 单场峰值击键显示（Phase 111-part1）：记录自带单场 peakKeyStroke
    // 原值（键/秒，单场内峰值击键速率 ctx.peaks.key_stroke，见 ADR-307），
    // 数值 1 位小数，与峰值速度列同款无单位裸数显示（不是单场击键速率
    // keyStroke——keyStroke 是整场击键速率，见 ADR-336）；缺失 / 非法 /
    // 负值以 "-" 兜底（网关 _safe_float 不钳制负值，与峰值速度列同款，
    // 见 Phase 65 收口）。
    function _formatPeakKeyStroke(value) {
        if (value === undefined || value === null || value < 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1);
    }

    // 单场最短码长显示（Phase 112-part1）：记录自带单场 peakCodeLength
    // 原值（键/字，单场内最短码长 ctx.peaks.code_length，见 ADR-303），
    // 数值 2 位小数，与峰值速度列同款无单位裸数显示（不是整场平均码长
    // codeLength——codeLength 是整场击键总数 / 字数，见 ADR-313；2 位
    // 小数与注册表 history_precision=2、趋势图 2 位小数同款，1 位小数
    // 会抹掉真实改进，见 ADR-303）；缺失 / 非法 / 负值 / 0.0 以 "-" 兜底
    // （0.0 是“峰值未出现”哨兵，网关 _safe_float 不钳制 0.0，见
    // metrics.py _peak_code_length；与峰值速度列不同：峰值速度 0.0 可直
    // 显，码长 0.0 无意义，与趋势图逐周期峰值码长只计 > 0 原值同款，
    // 见 ADR-303）。
    function _formatPeakCodeLength(value) {
        if (value === undefined || value === null || value <= 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v <= 0) return "-";
        return v.toFixed(2);
    }

    // 单场平均码长显示（Phase 113-part1）：记录自带单场 codeLength
    // 原值（键/字，整场平均码长 ctx.stat.codeLength，见 ADR-299），
    // 数值 2 位小数，与峰值速度列同款无单位裸数显示（不是单场最短码长
    // peakCodeLength——peakCodeLength 是单场内最短码长，见 ADR-371；2 位
    // 小数与注册表 history_precision=2、趋势图 2 位小数同款，1 位小数
    // 会抹掉真实改进，见 ADR-299）；缺失 / 非法 / 负值 / 0.0 以 "-" 兜底
    // （0.0 是“无字场”哨兵，char_count 为 0 时 SessionStat.codeLength
    // 返回 0.0，见 ADR-299；与峰值速度列不同：峰值速度 0.0 可直显，
    // 码长 0.0 无意义，与趋势图逐周期平均码长不计无字场同款，
    // 见 ADR-299）。
    function _formatCodeLength(value) {
        if (value === undefined || value === null || value <= 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v <= 0) return "-";
        return v.toFixed(2);
    }

    // 单场击键显示（Phase 114-part1）：记录自带单场 keyStroke
    // 原值（键/秒，整场击键速率 ctx.stat.keyStroke，见 ADR-311），
    // 数值 1 位小数，与峰值速度列同款无单位裸数显示（不是单场击键总数
    // keyStrokeCount——keyStrokeCount 是单场敲键总次数，见 ADR-359；不是
    // 单场峰值击键 peakKeyStroke——peakKeyStroke 是单场内峰值击键速率，
    // 见 ADR-369；1 位小数与速度 / 峰值速度 / 峰值击键列同款、与趋势图
    // 平均击键 1 位小数同款，见 ADR-311）；缺失 / 非法 / 负值以 "-" 兜底
    // （网关 _safe_float 不钳制负值，与峰值速度列同款，见 Phase 65 收口）；
    // 0.0 可直显（time 为 0 的场记 0.0 是落库值本身，与速度同款，见
    // ADR-259；与平均码长列不同：码长 0.0 是“无字场”哨兵，见 ADR-299）。
    function _formatKeyStroke(value) {
        if (value === undefined || value === null || value < 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1);
    }

    // 单场有效速度显示（Phase 115-part1）：记录自带单场 effectiveSpeed
    // 原值（字/分，整场速度 × 字准 / 100，见 SessionStat.effectiveSpeed），
    // 数值 1 位小数，与速度列同款无单位裸数显示（不是整场速度 speed——
    // speed 是整场速度原值，effectiveSpeed 是扣错后有效速度，见 ADR-377；
    // 1 位小数与速度 / 峰值速度 / 峰值击键列同款、与趋势图平均有效速度
    // 1 位小数同款，见 ADR-315）；缺失 / 非法 / 负值以 "-" 兜底
    // （网关 _safe_float 不钳制负值，与峰值速度列同款，见 Phase 65 收口）；
    // 0.0 可直显（speed 为 0 的场记 0.0 是落库值本身，与速度同款，见
    // ADR-259）。
    function _formatEffectiveSpeed(value) {
        if (value === undefined || value === null || value < 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1);
    }

    // 单场字准显示（Phase 116-part1）：记录自带单场 accuracy 原值
    // （%，SessionStat.accuracy，字数为 0 的场记 100.0，见 ADR-379），
    // 数值 1 位小数、单位“%”，与正确率 / 键准列同款百分数量纲（见
    // ADR-273/283）；缺失 / 非法 / 负值以 "-" 兜底（网关 _safe_float
    // 不钳制负值，与峰值速度列同款，见 Phase 65 收口）；0.0 可直显
    // （错字等于字数的场记 0.0 是落库值本身，与速度同款，见 ADR-259）。
    function _formatAccuracyValue(value) {
        if (value === undefined || value === null || value < 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1) + "%";
    }

    // 单场有效字数显示（Phase 117-part1）：记录自带单场 penalizedCharCount
    // 原值（字，错一罚五有效字数 max(0, char_count − wrong_char_count × 5)，
    // 见 SessionStat.penalized_char_count、ADR-147），网关 _normalize_record
    // 以 _safe_int 归一，缺失 / 非法归一为 0，负值钳制为 0（与击键总数列
    // 同款，见 ADR-359）；整数计数、单位“字”，与字数 / 错字 / 正确字列
    // 同款整数字数显示（见 ADR-263/267）；缺失 / 非法 / 负值以 "-" 兜底
    // （只防快照外注入的脏记录，见 Phase 58 收口）；0 可直显（错字过多
    // 的场记 0 是落库值本身，与速度同款，见 ADR-259）。
    function _formatPenalizedCharCount(count) {
        if (count === undefined || count === null || count < 0) return "-";
        if (typeof count !== "number" || !Number.isFinite(count) || count > 1000000000000000) return "-";
        var n = Number(count);
        if (isNaN(n) || n < 0) return "-";
        return Math.trunc(n) + qsTr("字");
    }

    // 单场回改率显示（Phase 118-part1）：记录自带单场 correctionRate
    // 原值（%，回改次数占已打字数的百分比，见 SessionStat.correction_rate、
    // ADR-383），网关 _normalize_record 以 _safe_float 归一，缺失 / 非法
    // 归一为 0.0，负值不钳制、显示侧以 "-" 兜底（与字准列同款，见 ADR-379；
    // 只防快照外注入的脏记录，见 Phase 58 收口）；数值 1 位小数、单位“%”，
    // 与字准 / 键准 / 打词率列同款百分数量纲（见 ADR-273/283/365）；0.0
    // 可直显（无回改的场记 0.0 是落库值本身，与速度同款，见 ADR-259）。
    function _formatCorrectionRate(value) {
        if (value === undefined || value === null || value < 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1) + "%";
    }

    // 单场退格率显示（Phase 119-part1）：记录自带单场 backspaceRate
    // 原值（%，退格次数占已打字数的百分比，见 SessionStat.backspace_rate、
    // ADR-385），网关 _normalize_record 以 _safe_float 归一，缺失 / 非法
    // 归一为 0.0，负值不钳制、显示侧以 "-" 兜底（与字准列同款，见 ADR-379；
    // 只防快照外注入的脏记录，见 Phase 58 收口）；数值 1 位小数、单位“%”，
    // 与字准 / 键准 / 打词率列同款百分数量纲（见 ADR-273/283/365）；0.0
    // 可直显（无退格的场记 0.0 是落库值本身，与速度同款，见 ADR-259）。
    function _formatBackspaceRate(value) {
        if (value === undefined || value === null || value < 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1) + "%";
    }

    // 单场标顶率显示（Phase 120-part1）：记录自带单场 biaoDingRate
    // 原值（%，标顶次数占已打字数的百分比，见 SessionStat.biao_ding_rate、
    // ADR-387），网关 _normalize_record 以 _safe_float 归一，缺失 / 非法
    // 归一为 0.0，负值不钳制、显示侧以 "-" 兜底（与字准列同款，见 ADR-379；
    // 只防快照外注入的脏记录，见 Phase 58 收口）；数值 1 位小数、单位“%”，
    // 与字准 / 键准 / 打词率列同款百分数量纲（见 ADR-273/283/365）；0.0
    // 可直显（无标顶的场记 0.0 是落库值本身，与速度同款，见 ADR-259）。
    function _formatBiaoDingRate(value) {
        if (value === undefined || value === null || value < 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1) + "%";
    }

    // 单场最慢字耗时显示（Phase 121-part1）：记录自带单场 slowestCharTime
    // 原值（秒，单场慢字条目中的最大单字平均耗时，见
    // SessionStat.slowest_char_time、ADR-389），网关 _normalize_record
    // 以 _safe_float 归一，缺失 / 非法归一为 0.0，负值不钳制、显示侧以 "-"
    // 兜底（与字准列同款，见 ADR-379；只防快照外注入的脏记录，见 Phase 58
    // 收口）；数值 1 位小数、单位“秒”，与耗时列同款秒量纲（见 ADR-259）；
    // 0.0 可直显（无慢字的场记 0.0 是落库值本身，与速度同款，见 ADR-259）。
    function _formatSlowestCharTime(value) {
        if (value === undefined || value === null || value < 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1) + qsTr("秒");
    }

    // 单场慢字个数显示（Phase 122-part1）：记录自带单场 slowCharCount
    // 原值（个，单场慢字条目数，见 SessionStat.slow_char_count、
    // ADR-391），网关 _normalize_record 以 _safe_int 归一，缺失 / 非法 /
    // 负值钳制为 0（与退格次数列同款，见 ADR-363；显示侧仍以 "-" 兜底，
    // 只防快照外注入的脏记录，见 Phase 58 收口）；整数计数、单位“个”，
    // 与标顶列同款整数量纲（见 ADR-367）；0 可直显（无慢字的场记 0
    // 是落库值本身，与速度同款，见 ADR-259）。
    function _formatSlowCharCount(count) {
        if (count === undefined || count === null || count < 0) return "-";
        if (typeof count !== "number" || !Number.isFinite(count) || count > 1000000000000000) return "-";
        var n = Number(count);
        if (isNaN(n) || n < 0) return "-";
        return Math.trunc(n) + qsTr("个");
    }

    // 单场慢字总耗时显示（Phase 123-part1）：记录自带单场 slowCharTotalTime
    // 原值（秒，单场慢字条目各条秒数之和，见 SessionStat.slow_char_total_time、
    // ADR-393），网关 _normalize_record 以 _safe_float 归一，缺失 / 非法
    // 归 0.0，负值落库保留、显示侧兜底（与最慢字耗时列同款，见 ADR-389；
    // 显示侧仍以 "-" 兜底，只防快照外注入的脏记录，见 Phase 58 收口）；
    // 数值 1 位小数、单位“秒”，与最慢字耗时列同款秒数量纲（见 ADR-389）；
    // 0.0 可直显（无慢字的场记 0.0 是落库值本身，与速度同款，见 ADR-259）。
    function _formatSlowCharTotalTime(value) {
        if (value === undefined || value === null || value < 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1) + qsTr("秒");
    }

    // 单场首字耗时显示（Phase 124-part1）：记录自带单场 firstCharTime
    // 原值（秒，按下「开始」到打出第一个字之间计时器累计的用时，见
    // SessionStat.first_char_time、ADR-395），网关 _normalize_record 以
    // _safe_float 归一，缺失 / 非法归 0.0，负值落库保留、显示侧兜底（与
    // 最慢字耗时列同款，见 ADR-389；显示侧仍以 "-" 兜底，只防快照外注入
    // 的脏记录，见 Phase 58 收口）；数值 1 位小数、单位“秒”，与最慢字耗
    // 时列同款秒数量纲（见 ADR-389）；0.0 是“未测得”哨兵，显示 "-"
    // （与峰值码长列同款，见 ADR-371），与最慢字耗时列 0.0 可直显不同。
    function _formatFirstCharTime(value) {
        if (value === undefined || value === null || value <= 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v <= 0) return "-";
        return v.toFixed(1) + qsTr("秒");
    }

    // 单场最快字耗时显示（Phase 125-part1）：记录自带单场 fastestCharTime
    // 原值（秒，本场打得最快的那一个单字的平均耗时，见
    // SessionStat.fastest_char_time、ADR-397），网关 _normalize_record 以
    // _safe_float 归一，缺失 / 非法归 0.0，负值落库保留、显示侧兜底（与
    // 首字耗时列同款，见 ADR-395；显示侧仍以 "-" 兜底，只防快照外注入
    // 的脏记录，见 Phase 58 收口）；数值 2 位小数、单位“秒”——最快字值
    // 落在 0.0–0.5 秒区间，1 位小数会把真实 0.04 秒抹成 0.0 与“未测得”
    // 哨兵重合，故 toFixed(2)，见 ADR-397；0.0 是“未测得”哨兵，显示 "-"
    // （与首字耗时列同款，见 ADR-395），与最慢字耗时列 0.0 可直显不同。
    function _formatFastestCharTime(value) {
        if (value === undefined || value === null || value <= 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v <= 0) return "-";
        return v.toFixed(2) + qsTr("秒");
    }

    // 单场最长连对显示（Phase 126-part1）：记录自带单场 longestCorrectStreak
    // 原值（字，本场连续打对的字数的最大值，见
    // SessionStat.longest_correct_streak、ADR-399），网关 _normalize_record
    // 以 _safe_int 归一，缺失 / 非法 / 负值钳制为 0（与慢字个数列同款，见
    // ADR-391；显示侧仍以 "-" 兜底，只防快照外注入的脏记录，见 Phase 58
    // 收口）；整数计数、单位“字”，与标顶列同款整数量纲（见 ADR-367）；
    // 0 可直显（未打出连续正确字的场记 0 是落库值本身，与速度同款，见
    // ADR-259），不设“-”哨兵，与错字 / 回改 / 退格等计数列同款。
    function _formatLongestCorrectStreak(count) {
        if (count === undefined || count === null || count < 0) return "-";
        if (typeof count !== "number" || !Number.isFinite(count) || count > 1000000000000000) return "-";
        var n = Number(count);
        if (isNaN(n) || n < 0) return "-";
        return Math.trunc(n) + qsTr("字");
    }

    // 单场最长连错显示（Phase 128-part1）：记录自带单场 longestWrongStreak
    // 原值（字，本场连续打错的字数的最大值，见
    // SessionStat.longest_wrong_streak、ADR-403），网关 _normalize_record
    // 以 _safe_int 归一，缺失 / 非法 / 负值钳制为 0（与慢字个数列同款，见
    // ADR-391；显示侧仍以 "-" 兜底，只防快照外注入的脏记录，见 Phase 58
    // 收口）；整数计数、单位“字”，与标顶列同款整数量纲（见 ADR-367）；
    // 0 可直显（未打出连续错误字的场记 0 是落库值本身，与速度同款，见
    // ADR-259），不设“-”哨兵，与错字 / 回改 / 退格等计数列同款。
    function _formatLongestWrongStreak(count) {
        if (count === undefined || count === null || count < 0) return "-";
        if (typeof count !== "number" || !Number.isFinite(count) || count > 1000000000000000) return "-";
        var n = Number(count);
        if (isNaN(n) || n < 0) return "-";
        return Math.trunc(n) + qsTr("字");
    }

    // 单场平均连对显示（Phase 129-part1）：记录自带单场 avgCorrectStreak
    // 原值（字，本场已打文本中各段连续正确字的长度均值，见
    // SessionStat.avg_correct_streak、ADR-405），网关 _normalize_record
    // 以 _safe_float 归一，缺失 / 非法归 0.0，负值落库保留、显示侧兜底（与
    // 首字耗时列同款，见 ADR-395；显示侧仍以 "-" 兜底，只防快照外注入的
    // 脏记录，见 Phase 58 收口）；数值 1 位小数、单位“字”，与速度列同款
    // 1 位小数显示（见 ADR-259）；0.0 可直显（无正确字场记 0.0 是落库值
    // 本身，与速度同款，见 ADR-259），不设“-”哨兵，与错字 / 回改 / 退格
    // 等计数列同款。
    function _formatAvgCorrectStreak(value) {
        if (value === undefined || value === null || value < 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1) + qsTr("字");
    }

    // 单场平均连错显示（Phase 130-part1）：记录自带单场 avgWrongStreak
    // 原值（字，本场已打文本中各段连续错误字的长度均值，见
    // SessionStat.avg_wrong_streak、ADR-407），网关 _normalize_record
    // 以 _safe_float 归一，缺失 / 非法归 0.0，负值落库保留、显示侧兜底（与
    // 首字耗时列同款，见 ADR-395；显示侧仍以 "-" 兜底，只防快照外注入的
    // 脏记录，见 Phase 58 收口）；数值 1 位小数、单位“字”，与速度列同款
    // 1 位小数显示（见 ADR-259）；0.0 可直显（无错误字场记 0.0 是落库值
    // 本身，与速度同款，见 ADR-259），不设“-”哨兵，与错字 / 回改 / 退格
    // 等计数列同款。
    function _formatAvgWrongStreak(value) {
        if (value === undefined || value === null || value < 0) return "-";
        if (typeof value !== "number" || !Number.isFinite(value) || value > 1000000000000000) return "-";
        var v = Number(value);
        if (isNaN(v) || v < 0) return "-";
        return v.toFixed(1) + qsTr("字");
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: __sm

        Text {
            typography: Typography.BodyStrong
            text: qsTr("最近成绩")
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.currentTheme.colors.cardBorderColor
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: __xs

            Text {
                id: hDate
                Layout.fillWidth: true
                Layout.preferredWidth: 130
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("日期")
            }
            Text {
                id: hSeg
                Layout.fillWidth: true
                Layout.preferredWidth: 30
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("段")
            }
            Text {
                id: hSpeed
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("速度")
            }
            Text {
                id: hAcc
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("键准")
            }
            Text {
                id: hChars
                Layout.fillWidth: true
                Layout.preferredWidth: 50
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("字数")
            }
            Text {
                id: hTime
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("耗时")
            }
            Text {
                id: hErr
                Layout.fillWidth: true
                Layout.preferredWidth: 50
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("错字")
            }
            Text {
                id: hCorrect
                Layout.fillWidth: true
                Layout.preferredWidth: 50
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("正确字")
            }
            Text {
                id: hPeak
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("峰值速度")
            }
            Text {
                id: hAccuracy
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("正确率")
            }
            Text {
                id: hKeyStrokeCount
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("击键总数")
            }
            Text {
                id: hCorrectionCount
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("回改")
            }
            Text {
                id: hBackspaceCount
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("退格")
            }
            Text {
                id: hWordTypingRate
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("打词率")
            }
            Text {
                id: hBiaoDingCount
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("标顶")
            }
            Text {
                id: hPeakKeyStroke
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("峰值击键")
            }
            Text {
                id: hPeakCodeLength
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("最短码长")
            }
            Text {
                id: hCodeLength
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("平均码长")
            }
            Text {
                id: hKeyStroke
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("击键")
            }
            Text {
                id: hEffectiveSpeed
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("有效速度")
            }
            Text {
                id: hCharAccuracy
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("字准")
            }
            Text {
                id: hPenalizedCharCount
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("有效字数")
            }
            Text {
                id: hCorrectionRate
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("回改率")
            }
            Text {
                id: hBackspaceRate
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("退格率")
            }
            Text {
                id: hBiaoDingRate
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("标顶率")
            }
            Text {
                id: hSlowestCharTime
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("最慢字耗时")
            }
            Text {
                id: hSlowCharCount
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("慢字个数")
            }
            Text {
                id: hSlowCharTotalTime
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("慢字总耗时")
            }
            Text {
                id: hFirstCharTime
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("首字耗时")
            }
            Text {
                id: hFastestCharTime
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("最快字耗时")
            }
            Text {
                id: hLongestCorrectStreak
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("最长连对")
            }
            Text {
                id: hLongestWrongStreak
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("最长连错")
            }
            Text {
                id: hAvgCorrectStreak
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("平均连对")
            }
            Text {
                id: hAvgWrongStreak
                Layout.fillWidth: true
                Layout.preferredWidth: 70
                horizontalAlignment: Text.AlignRight
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("平均连错")
            }
        }

        // ADR-790：全仓最后一个不可键盘到达的 ListView——此前 Tab
        // 进不来、方向键滚不了、右键复制只有鼠标路径。口径与
        // HistoryArea（ADR-449）/字体列表（ADR-448）一致：列表整体
        // 进 Tab 链，上下键移焦点行，Enter/Space/Ctrl+C 复制当前行
        // 成绩，焦点环只在列表持有键盘焦点时描；无选中态，焦点行
        // 与斑马纹底色分离。获焦/模型晚到补首行、缩短钳末行
        // （ADR-789 同款守卫）。
        ListView {
            id: historyList
            objectName: "profileHistoryList"
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(count * 36, 240)
            Layout.minimumHeight: 60
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            visible: typingHistoryRecords.length > 0
            model: typingHistoryRecords

            keyNavigationEnabled: true
            activeFocusOnTab: true
            Accessible.name: qsTr("历史成绩列表")
            // ADR-797：键盘移行播报行名——焦点在列表本体、行内
            // Text 不在无障碍树，不播报读屏用户不知道移到了哪行；
            // 鼠标点行先设 currentIndex 后 forceActiveFocus，未获焦
            // 时不播。获焦时已有焦点行也播一次（Tab 进列表定位）。
            onCurrentIndexChanged: {
                if (activeFocus && currentItem && currentItem.Accessible.name)
                    Accessible.announce(currentItem.Accessible.name,
                                        Accessible.Polite)
            }
            onActiveFocusChanged: {
                if (!activeFocus) return
                if (currentIndex < 0 && count > 0)
                    currentIndex = 0
                else if (currentItem && currentItem.Accessible.name)
                    Accessible.announce(currentItem.Accessible.name,
                                        Accessible.Polite)
            }
            onCountChanged: {
                if (!activeFocus) return
                if (currentIndex < 0 && count > 0)
                    currentIndex = 0
                else if (currentIndex >= count)
                    currentIndex = count - 1
            }
            Keys.onReturnPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _copyCurrentRow(); event.accepted = true }
            Keys.onEnterPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _copyCurrentRow(); event.accepted = true }
            Keys.onSpacePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _copyCurrentRow(); event.accepted = true }
            Keys.onPressed: function(event) {
                // ADR-829：PageUp/PageDown 翻页、Home/End 首末行
                // （keyNavigationEnabled 只接上下单步）。
                if (FocusScroll.handleListNavKey(historyList, event, ListView.Contain)) return
                if (event.modifiers === Qt.ControlModifier && event.key === Qt.Key_C) {
                    _copyCurrentRow()
                    event.accepted = true
                }
            }

            function _copyCurrentRow() {
                if (currentIndex < 0 || currentIndex >= count) return
                _copyRowData(typingHistoryRecords[currentIndex])
            }

            function _copyRowData(data) {
                if (!appBridge) return
                if (data && typeof data.scoreText === "string"
                        && data.scoreText
                        && data.scoreText.length <= 100000
                        && typeof appBridge.copyToClipboard
                            === "function") {
                    // ADR-639：复制真落地才报成功。
                    var copied = appBridge.copyToClipboard(data.scoreText);
                    if (Window.window && Window.window.appNotificationManager)
                        Window.window.appNotificationManager.show(copied === true ? Severity.Success : Severity.Warning, "", copied === true ? qsTr("已复制到剪贴板") : qsTr("复制失败"), 1600);
                }
            }

            delegate: Rectangle {
                width: historyList.width
                height: 36
                color: index % 2 === 0
                    ? "transparent"
                    : Theme.currentTheme.colors.subtleColor
                // ADR-790：键盘焦点环（ADR-448/449 同款 2px 主色描边，
                // 只在列表获焦时描当前行；边框画在行内不推布局）。
                readonly property bool rowFocused:
                    ListView.isCurrentItem && historyList.activeFocus
                border.color: rowFocused
                    ? Theme.currentTheme.colors.primaryColor
                    : "transparent"
                border.width: rowFocused ? 2 : 0

                property var rowData: modelData
                // ADR-797：34 列行此前无无障碍接口。行名给可播报的
                // 摘要（日期 + 速度 + 键准 + 字数，首列与核心指标），
                // 完整成绩文本放 description 供浏览时读（与复制同源）。
                Accessible.role: Accessible.ListItem
                Accessible.name: rowData
                    ? qsTr("%1，速度 %2，键准 %3，字数 %4")
                          .arg(typeof rowData.date === "string" ? rowData.date.substring(0, 16) : "")
                          .arg(typeof rowData.speed === "number" && Number.isFinite(rowData.speed) ? rowData.speed : "-")
                          .arg(typeof rowData.keyAccuracy === "number" && Number.isFinite(rowData.keyAccuracy) ? rowData.keyAccuracy : "-")
                          .arg(typeof rowData.charNum === "number" && Number.isFinite(rowData.charNum) ? rowData.charNum : "-")
                    : ""
                Accessible.description: rowData && typeof rowData.scoreText === "string"
                    ? rowData.scoreText : ""
                Accessible.selectable: true
                Accessible.selected: ListView.isCurrentItem
                // ADR-839：读屏 Press 与 Enter/Space/右键同义
                // （复制该行成绩）；先同步焦点行再复制。
                Accessible.onPressAction: {
                    historyList.currentIndex = index
                    historyList._copyCurrentRow()
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: __xs
                    anchors.rightMargin: __xs
                    spacing: __xs

                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 130
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: rowData && typeof rowData.date === "string" ? rowData.date.substring(0, 16) : ""
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 30
                        typography: Typography.Caption
                        text: rowData && (typeof rowData.segmentNo === "string" || (typeof rowData.segmentNo === "number" && Number.isFinite(rowData.segmentNo))) ? String(rowData.segmentNo) : ""
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? (typeof rowData.speed === "number" && Number.isFinite(rowData.speed) && rowData.speed >= 0 && rowData.speed <= 1000000000000000 ? Number(rowData.speed).toFixed(1) : "-") : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: {
                            var ka = rowData ? rowData.keyAccuracy : null;
                            if (ka === undefined || ka === null) return Theme.currentTheme.colors.textColor;
                            if (ka >= 98) return Theme.currentTheme.colors.systemSuccessColor;
                            if (ka >= 95) return Theme.currentTheme.colors.systemAttentionColor;
                            return Theme.currentTheme.colors.textColor;
                        }
                        text: rowData ? (typeof rowData.keyAccuracy === "number" && Number.isFinite(rowData.keyAccuracy) && rowData.keyAccuracy >= 0 && rowData.keyAccuracy <= 100 ? Number(rowData.keyAccuracy).toFixed(1) + "%" : "-") : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 50
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: rowData ? (typeof rowData.charNum === "number" && Number.isFinite(rowData.charNum) && rowData.charNum >= 0 && Math.trunc(rowData.charNum) === rowData.charNum ? rowData.charNum + qsTr("字") : "-") : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: rowData ? _formatSessionTime(rowData.time) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 50
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: rowData ? _formatErrorChars(rowData.wrongNum) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 50
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: rowData ? _formatCorrectChars(rowData.charNum, rowData.wrongNum) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatPeakSpeed(rowData.peakSpeed) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: {
                            var acc = rowData ? _accuracyValue(rowData.charNum, rowData.wrongNum) : null;
                            if (acc === null) return Theme.currentTheme.colors.textColor;
                            if (acc >= 98) return Theme.currentTheme.colors.systemSuccessColor;
                            if (acc >= 95) return Theme.currentTheme.colors.systemAttentionColor;
                            return Theme.currentTheme.colors.textColor;
                        }
                        text: rowData ? _formatAccuracy(rowData.charNum, rowData.wrongNum) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: rowData ? _formatKeyStrokeCount(rowData.keyStrokeCount) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: rowData ? _formatCorrectionCount(rowData.correctionCount) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: rowData ? _formatBackspaceCount(rowData.backspaceCount) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: rowData ? _formatWordTypingRate(rowData.wordTypingRate) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: rowData ? _formatBiaoDingCount(rowData.biaoDingCount) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatPeakKeyStroke(rowData.peakKeyStroke) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatPeakCodeLength(rowData.peakCodeLength) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatCodeLength(rowData.codeLength) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatKeyStroke(rowData.keyStroke) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatEffectiveSpeed(rowData.effectiveSpeed) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatAccuracyValue(rowData.accuracy) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatPenalizedCharCount(rowData.penalizedCharCount) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatCorrectionRate(rowData.correctionRate) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatBackspaceRate(rowData.backspaceRate) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatBiaoDingRate(rowData.biaoDingRate) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatSlowestCharTime(rowData.slowestCharTime) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatSlowCharCount(rowData.slowCharCount) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatSlowCharTotalTime(rowData.slowCharTotalTime) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatFirstCharTime(rowData.firstCharTime) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatFastestCharTime(rowData.fastestCharTime) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatLongestCorrectStreak(rowData.longestCorrectStreak) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatLongestWrongStreak(rowData.longestWrongStreak) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatAvgCorrectStreak(rowData.avgCorrectStreak) : "-"
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 70
                        horizontalAlignment: Text.AlignRight
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                        text: rowData ? _formatAvgWrongStreak(rowData.avgWrongStreak) : "-"
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    propagateComposedEvents: true
                    onClicked: (mouse) => {
                        // ADR-790：点行同步键盘焦点行（ADR-448 同款），
                        // 点后方向键从该行继续走；右键在同步后复制该行，
                        // 复制口径与键盘路径共用 _copyRowData。
                        historyList.currentIndex = index
                        historyList.forceActiveFocus()
                        if (mouse.button === Qt.RightButton)
                            historyList._copyRowData(modelData)
                    }
                }
            }

            QQC.ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        }

        EmptyState {
            Layout.alignment: Qt.AlignHCenter
            Layout.fillWidth: true
            // ADR-820：空态高随倍率（探针 boundingRect 偏移是居中
            // 文本的包围盒、非溢出，item 本体整宽居中无误）。
            Layout.preferredHeight: 60 * Utils.textScale
            verticalAlignment: Text.AlignVCenter
            text: qsTr("暂无历史记录")
            visible: typingHistoryRecords.length === 0
        }
    }
}
