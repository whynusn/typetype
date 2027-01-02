# ADR-982: ArchiMate 架构模型 .archimate 导入

> 日期：2026-12-24 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> ArchiMate 架构模型展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话
> 框过滤器加一个后缀。

## 盘点结论

建模侧已认 PlantUML 图
（ADR-976）、Mermaid 图
（ADR-977）、D2 图
（ADR-978）与 OMG 三件套
BPMN 流程图（ADR-979）、
DMN 决策模型（ADR-980）、
CMMN 案例模型（ADR-981），
唯企业架构建模的
ArchiMate 模型 .archimate
全路不认——业务/应用/技术
层元素与关系只能在建模工
具里逐项复制。本轮探针实
证合法 .archimate 顶层分
类回 []。格式事实：
ArchiMate 模型是 XML，有
两形——Open Group 交换形
（根 model，elements 下
element 带 identifier 与
子元素 name/documentation，
relationships 下
relationship 以
source/target 指元素，
views 下 view 是视图，
organizations 是组织结
构，propertyDefinitions
是属性定义）与 Archi 原生
形（根 archimate:model，
folder 下 element 带
@name/@id，关系也是
element 且 xsi:type 以
Relationship 结尾，图是
ArchimateDiagramModel 元
素，child/connection 是图
元）。文字在 @name、子元
素 name/label、
documentation/purpose 与
property 里。stdlib
ElementTree 有界解析零依
赖，不新引依赖。

## 决策

- **认的形**：.archimate 后
  缀（大小写两形，判定一律
  name.lower().endswith）。
  交换形与原生形同认。根不
  是 model、没有元素/关系/
  视图、XML 损坏、带
  ENTITY——整份拒绝，不按
  后缀猜。命名空间前缀一律
  按本地名认。
- **正文口径**：模型/元素/
  视图名按文档序逐行出（元
  素名 @name 优先、退子元
  素 name/label），关系拼箭
  头行（来源 → 目标，关系
  名缀后），说明/用途逐行
  出，属性出「键：值」行
  （交换形按
  propertyDefinitionRef 解
  键名，原生形取 @key/
  @value）。图元节点/连线、
  组织结构、属性定义本身、
  folder 名不进正文；引用悬
  空不出假箭头行，有名出关
  系名、无名不出。
- **承接面**：顶层拖放/粘贴/
  命令行/单实例转发、文本对
  话框过滤器、文件夹内成员
  都认；抽成单个纯文本 .txt
  进 typetype-import-archimate
  缓存进同一文本预览队列。
  命令行至多 20 个、坏文件
  明说退出 2、usage 同步。
  压缩包内成员不递归（同既
  有图格式口径）。行/字数封
  顶同 CMMN（100000 行 /
  16000000 字），文件封顶
  64MiB、带 ENTITY 拒绝、
  编码声明走大纲 XML 单点。
- **没有可抽文字不认**：只有
  无名元素与悬空引用的模型
  没有正文，整份拒绝，调用
  方按空包承接。

## 验证

新增 13 则守卫（交换形元
素/关系/视图、原生形、悬
空与无名关系、label 回退
与草图/画布图、视图说明与
属性、属性仅键/仅值、GBK
编码声明、坏形拒绝、文件
夹位置与去重、包内不递
归、命令行接受/坏文件/封
顶、对话框过滤器与展开、
桥接导入地址）。目标与相
关回归、ruff check/format
全仓、ADR 索引/分层/动态
执行与全量分片结果见提交
信息。本阶段无可见界面变
化（过滤器后缀除外），无
截图。
