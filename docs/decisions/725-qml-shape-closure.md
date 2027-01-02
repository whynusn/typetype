# ADR-725: QML 直达面形状收口——bool 真值、V4Sequence 双认、校验先于写状态

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `src/qml/` 自有 115 个 QML + 6 个 helpers JS
> （426 个具名函数）。承接 ADR-715~724 直达面
> 系列：Python 各层已收口，QML 函数参数无类型、
> `property var`/var 信号内容不设防，是最后一层。

## 背景

四路探针实测确认（改前）：

- 假 bool 误派发/假成功：`sliceMode="false"` 进
  分片分支、未知 sliceResult 默认推进下一段清屏；
  上传/导入 `success="false"` 清表单报成功；
  `fullText="false"` 丢分片参数走全文；
  `hasAiApiKey/wenlaiLoggedIn="false"` 启用生成/
  显示已登录；`condition_on="false"` 误启用达标
  并落盘；通知/导航/提示多处同类。
- 先写状态后崩/假成功：载文先清错误再强转派发
  `"[object Object]"` 建会话；弱字页先 finishLoad
  清表再对 null 裸崩；文本源列表先 clear 再崩
  驻留空；联邦条目毒化驻留且清错误；历史
  maxRows=-1 死循环挂死 UI、记录 null 裸崩/
  字符串假插入毒化行。
- 字符串逐字拆/原型键：repos/trendDays/entries/
  labels 等 `"abc"` 逐字成行伪造整图整表；
  authority/url=`__proto__` 改原型丢状态、
  `constructor` 命中继承成员冒充已订阅/状态；
  空身份条目互判已选中 Enter 直接载入。
- 数值毒化：图表 Infinity 撑爆 axisMax 整图
  空白、hasRecord=`"false"` 伪造有记录补 0
  画假点、Number() 异形强转（true→1、[5]→5、
  "0x10"→16）、parseInt/parseFloat 部分解析
  （"50abc"→50、"6abc"→6）、外部阈值 NaN/巨数
  被 SpinBox 洗白回写落盘、段号标签造假进
  剪贴板、NaN 高度驻留不自愈。
- 同步锁卡死：Wenlai/Ziti/Keyboard/筛选/覆盖
  同步标志置位后循环裸崩永不复位，设置此后
  改不动；通知队列重复销毁抽干突破上限；
  非法索引 -1/NaN 静默写入持久刷新配置。

关键实证：Python bridge 的 list（Signal(list)/
Property/QVariant/方法返回/dict 内嵌 list）进
QML 是 `[object V4Sequence]`，`Array.isArray`
恒为 false（离屏 QQmlEngine 实测）。单判
Array.isArray 的数组收口会误杀全部合法回包，
必须双认；V4Sequence 的 slice/filter/map/
indexOf/join 均可用。

## 决策

沿用 ADR-719~724 口径：bool 只认真 bool
（`=== true`）、校验在写状态/清模型/派发/落盘
之前、失败不写状态不清旧数据、整表校验后才
替换、计数钳界、身份整串拒绝、原型键不命中
（hasOwnProperty/Object.create(null)）、数值
只认有限 number（图表另认严格数字串）、非法点
断段不补 0、parseInt/parseFloat 整串正则、
同步标志 try/finally 复位、数组判定双认
Array 与 V4Sequence（不变量测试钉死：每文件
`Array.isArray(` 与 `[object V4Sequence]` 计数
相等）。合法语义逐字保留，不改可见文案；
profile 指标表达式只在入口清洗，不做指标表
重构。已知局限：发现页 delegate 直读 modelData
靠入口清洗保证，外部直写内部属性毒化仍可能
绑定裸崩；HubMainLayout pageHeight NaN 几何行
被静态测试钉死未改。

## 验证

- 新增 390 则收口测试（四文件：pages_typing
  96、components 91、settings 194、hub_profile
  9，含 V4Sequence 不变量与 QJSEngine 实跑）。
- 离屏 QQmlEngine 毒化探针：毒值不派发、合法
  路径逐字保留；qmllint 改动文件无语法错误。
- 全量测试与空基线比对见提交信息。收口轮 ui_probe
  scenario 抓到三处合法语义回归并修复：canLoad 用
  `[object Object]` 判桥接 dict（QVariantMap）误杀选中项、
  openRepoConfig 拒空 repoId（manifest 无 repo_id /
  拉取失败时合法为空）、loadPersistedParams 随机种子
  -1 覆盖 seedDraft 编辑缓冲；均补回归断言，陷阱记
  AGENTS.md §8。
- 无界面变化（仅校验守卫，文案未改）。
