# ADR-977: Mermaid 图 .mmd/.mermaid 导入

> 日期：2026-12-24 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Mermaid 图展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话
> 框过滤器加两个后缀。

## 盘点结论

图表侧已认 drawio/Excalidraw/SVG
与 GraphML（ADR-947）、GEXF
（ADR-966）、XGMML（ADR-967）、
TGF（ADR-968）、Graphviz .gv
（ADR-969）、Pajek .net
（ADR-970）、SIF .sif
（ADR-971）、LEDA .gw/.lgr
（ADR-972）、Tulip .tlp
（ADR-973）、GUESS .gdf
（ADR-974）、UCINET DL .dl
（ADR-975）图数据与 PlantUML
图（ADR-976），唯 Mermaid 的
.mmd/.mermaid 全路不认——节点
与消息只能在编辑器里逐行复
制。本轮探针实证合法 .mmd 顶
层分类回 []。格式事实：
Mermaid 纯文本图示源码，首行
图类型（flowchart/
sequenceDiagram/classDiagram/
stateDiagram/erDiagram/gantt/
pie/journey/gitGraph/mindmap/
timeline/quadrantChart/
requirementDiagram/C4/sankey/
xychart/block/packet/
architecture/kanban/radar 等）
之后声明节点与参与者（节点形
标签、as 别名）、写边与消息
（--> 带管道或内嵌标签、
->> 消息加冒号标签）、标题/
分段/注释，文字全在源码里；
注释以 %% 写，%%{init}%% 指
令与 classDef/style 只管样
式。纯文本解析零依赖，不新增
依赖。只读本地文件、不联网
（零服务器铁律）。

## 决策

- **认的形**：.mmd/.mermaid 后
  缀（大小写两形，判定一律
  name.lower().endswith）。没
  有可认图类型头、前置元数
  据/无障碍说明块/状态注释块
  未闭合、花括号块（类/实体/
  需求等）未闭合、分组块
  （subgraph/block/alt 等）未
  闭合——形不符整份拒绝，不
  按后缀猜。
- **正文口径**：前置元数据标
  题/标题/无障碍说明、节点与
  参与者声明标签（别名回指声
  明标签，同一标签只出一次，
  声明可写在引用之后）、边与
  消息拼箭头行（标签缀后；无
  向线拼「—」；双向拼
  「↔」）、分组/备选/分段标
  签、类成员/实体属性注释/需
  求文本、甘特与旅程任务、饼
  图标签、思维导图节点、git
  提交与分支、时间线事件、象
  限轴与点、桑基流、数据包字
  段、C4 元素与关系逐行出。
  引号/HTML/Markdown 标记剥
  净，注释、init 指令与样式
  行不进正文，日期/数值/样式
  值不进正文。
- **承接面**：顶层拖放/粘贴/命
  令行/单实例转发、文本对话
  框过滤器、文件夹内成员都
  认；抽成单个纯文本 .txt 进
  typetype-import-mmd 缓存进
  同一文本预览队列。命令行至
  多 20 个、坏文件明说退出
  2、usage 同步。压缩包内成
  员不递归（同既有图格式口
  径）。行/字数封顶同
  PlantUML（100000 行 /
  16000000 字），编码走本地文
  本单点（BOM/UTF-8/
  GB18030）。
- **没有可抽文字不认**：只有样
  式/指令的图没有正文，整份
  拒绝，调用方按空包承接。

## 验证

新增 13 则守卫（流程前置元数
据与分组、时序别名/alt/注
释、类与状态、ER/甘特/饼
图、思维导图/git/时间线、指
令与样式跳过、GBK、坏形拒
绝、文件夹位置与去重、包内
不递归、命令行接受/坏文件/封
顶、对话框过滤器与展开、桥
接导入地址）。目标与相关回
归、ruff check/format 全仓、
ADR 索引/分层/动态执行与全
量分片结果见提交信息。本阶
段无可见界面变化（过滤器后
缀除外），无截图。
