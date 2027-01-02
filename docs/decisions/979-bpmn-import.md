# ADR-979: BPMN 图 .bpmn 导入

> 日期：2026-12-24 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> BPMN 图展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话
> 框过滤器加一个后缀。

## 盘点结论

图表侧已认 drawio/
Excalidraw/SVG 与 GraphML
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
（ADR-977）与 D2 图
（ADR-978），唯 BPMN 流程
图的 .bpmn 全路不认——参与
者/任务/连线只能在建模工具
里逐个复制。本轮探针实证合
法 .bpmn 顶层分类回 []。格
式事实：BPMN 2.0 的 XML 交
换形，根 definitions，
collaboration/process/
choreography 内参与者/泳
道/事件/任务/网关/子流程
靠 id 互指，顺序流/消息流/
关联连接，文字在 @name、
documentation 与
textAnnotation 的 text 里；
BPMNDiagram 只管图元坐标，
extensionElements 是厂商扩
展。stdlib ElementTree 有界
解析零依赖，不新引依赖。

## 决策

- **认的形**：.bpmn 后缀（大
  小写两形，判定一律
  name.lower().endswith）。
  根不是 definitions、没有
  process/collaboration/
  choreography、XML 损坏、
  带 ENTITY——整份拒绝，不
  按后缀猜。命名空间前缀
  （bpmn:/bpmn2:/无）一律
  按本地名认。
- **正文口径**：协作/编排/
  流程/参与者/泳道/事件/任
  务/网关/子流程/数据对象/
  消息/错误/信号/分类值名
  按文档序逐行出（分组无名
  时回指分类值）、顺序流/消
  息流拼箭头行（端点回指
  @name、流名缀后，端点无
  名时只出流名）、association
  拼横线行、数据关联同箭头
  行、documentation 与注释
  逐行出。图元坐标、扩展元
  素、条件/脚本表达式、入出
  引用与泳道成员引用不进正
  文。
- **承接面**：顶层拖放/粘贴/
  命令行/单实例转发、文本对
  话框过滤器、文件夹内成员
  都认；抽成单个纯文本 .txt
  进 typetype-import-bpmn 缓
  存进同一文本预览队列。命
  令行至多 20 个、坏文件明
  说退出 2、usage 同步。压
  缩包内成员不递归（同既有
  图格式口径）。行/字数封顶
  同 D2（100000 行 /
  16000000 字），文件封顶
  64MiB、带 ENTITY 拒绝、
  编码声明走大纲 XML 单点。
- **没有可抽文字不认**：只有
  无名节点与无名流的图没有
  正文，整份拒绝，调用方按
  空包承接。

## 验证

新增 13 则守卫（协作/泳道/
连线、子流程/数据关联/边界
事件、消息/错误/分组分类、
documentation/注释多行、无
名端点、编排图、GBK 编码声
明、坏形拒绝、文件夹位置与
去重、包内不递归、命令行接
受/坏文件/封顶、对话框过滤
器与展开、桥接导入地址）。
目标与相关回归、ruff
check/format 全仓、ADR 索
引/分层/动态执行与全量分片
结果见提交信息。本阶段无可
见界面变化（过滤器后缀除
外），无截图。
