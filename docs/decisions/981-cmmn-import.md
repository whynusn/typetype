# ADR-981: CMMN 案例模型 .cmmn 导入

> 日期：2026-12-24 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> CMMN 案例模型展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话
> 框过滤器加一个后缀。

## 盘点结论

图表侧已认 drawio/
Excalidraw/SVG、GraphML
（ADR-947）、GEXF
（ADR-966）、XGMML
（ADR-967）、TGF
（ADR-968）、Graphviz .gv
（ADR-969）、Pajek .net
（ADR-970）、SIF .sif
（ADR-971）、LEDA .gw/.lgr
（ADR-972）、Tulip .tlp
（ADR-973）、GUESS .gdf
（ADR-974）、UCINET DL .dl
（ADR-975）图数据、PlantUML
图（ADR-976）、Mermaid 图
（ADR-977）、D2 图
（ADR-978）、BPMN 流程图
（ADR-979）与 DMN 决策模型
（ADR-980），唯同为 OMG
三件套的 CMMN 案例模型
.cmmn 全路不认——阶段/任
务/准则只能在建模工具里逐
项复制。本轮探针实证合法
.cmmn 顶层分类回 []。格式
事实：CMMN 的 XML 交换形，
根 definitions，case 下
casePlanModel 以 planItem
引用阶段/人工/流程/案例/
决策任务/里程碑/事件监听
定义，sentry 的 onPart 指
来源项、ifPart 带条件，被
entryCriterion/
exitCriterion 以 sentryRef
挂到计划项上，文字在
@name/@label、documentation
与表达式里；CMMNDI 只管图
元坐标，extensionElements
是厂商扩展。stdlib
ElementTree 有界解析零依
赖，不新引依赖。

## 决策

- **认的形**：.cmmn 后缀（大
  小写两形，判定一律
  name.lower().endswith）。
  根不是 definitions、没有
  case 元素、XML 损坏、带
  ENTITY——整份拒绝，不按
  后缀猜。命名空间前缀一律
  按本地名认。
- **正文口径**：模型/案例/阶
  段/任务/里程碑/事件监听/
  角色/案例文件项名按文档
  序逐行出（计划项自带名且
  与定义名不同时出自带名，
  无名不重复出定义名；无名
  计划项以定义名作标签供
  sentry 来源解析）、入口准
  则拼箭头行（来源 → 计划
  项，条件缀后；只有条件时
  出计划项加条件）、出口准
  则同形缀（退出）、计划项
  控制规则（必需/重复/手动
  激活/完成）与定时表达式
  逐行出、说明/注释逐行
  出、association 拼横线
  行。图元坐标、扩展元素不
  进正文；sentryRef 指向不
  存在的 sentry 不出假行。
- **承接面**：顶层拖放/粘贴/
  命令行/单实例转发、文本对
  话框过滤器、文件夹内成员
  都认；抽成单个纯文本 .txt
  进 typetype-import-cmmn 缓
  存进同一文本预览队列。命
  令行至多 20 个、坏文件明
  说退出 2、usage 同步。压
  缩包内成员不递归（同既有
  图格式口径）。行/字数封顶
  同 DMN（100000 行 /
  16000000 字），文件封顶
  64MiB、带 ENTITY 拒绝、
  编码声明走大纲 XML 单点。
- **没有可抽文字不认**：只有
  无名案例与悬空引用的模型
  没有正文，整份拒绝，调用
  方按空包承接。

## 验证

新增 13 则守卫（准则箭头/
控制规则、任务种类与计划项
自带名、只有条件与悬空
sentry、重复/手动规则、案
例文件来源、注释多行、GBK
编码声明、坏形拒绝、文件夹
位置与去重、包内不递归、命
令行接受/坏文件/封顶、对话
框过滤器与展开、桥接导入地
址）。目标与相关回归、ruff
check/format 全仓、ADR 索
引/分层/动态执行与全量分片
结果见提交信息。本阶段无可
见界面变化（过滤器后缀除
外），无截图。
