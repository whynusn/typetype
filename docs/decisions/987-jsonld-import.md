# ADR-987: JSON-LD .jsonld 导入

> 日期：2026-12-24 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增 JSON-LD 展开 +
> cli_args/bridge 承接面。无新界面文字（R2）：覆盖层角标/
> 预览队列/对话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

建模/语义侧已认 PlantUML 图（ADR-976）、Mermaid 图
（ADR-977）、D2 图（ADR-978）、OMG 三件套 BPMN 流程图
（ADR-979）、DMN 决策模型（ADR-980）、CMMN 案例模型
（ADR-981）、ArchiMate 架构模型（ADR-982）、UML XMI
模型（ADR-983）、EMF Ecore 元模型（ADR-984）、OWL
本体（ADR-985）与 Turtle RDF（ADR-986），唯 W3C
JSON-LD .jsonld 全路不认——链接数据/本体词表的
JSON 形（schema.org 结构化数据同形）只能在文本编辑
器里逐行看。格式事实：.jsonld 是 JSON，@context 词
条定义（词条→IRI、前缀→命名空间、@type:@id 引用形）
后以 @id/@type 节点写内容，@graph 是节点图，属性值
可以是字面量、{"@id": …} 引用、嵌套节点（OWL 限制
就写在里面）、@list/@set 集合、{"@value": …} 值对象
（可带 @language/@type），@reverse 写反向关系。文字
在主体名、name/label/description 字面量与关系两端。
有界 JSON 解析零新依赖（bounded_json_loads 单点）；
远程 @context（字符串形 URL）只作标记、绝不联网拉
取（零服务器铁律），词条只按本地定义展开。

## 决策

- **认的形**：.jsonld 后缀（大小写两形，判定一律
  name.lower().endswith；.json 是快照口径不冒认）。不
  是 JSON、没有 JSON-LD 标记（@context/@graph/@id/
  @type/@value/@list 全无，普通 JSON 改名不认）、没有
  节点——整份拒绝，不按后缀猜。词条与 IRI 一律按本地
  名认（百分号编码解回原文），悬空引用也出名不出假
  关系；嵌套深度封顶 32，节点预算封顶。
- **正文口径**：主体按文档序逐行出（同 @id 多处合并，
  标签与名不同时随后一行，注释逐行），类型/父类/父
  属性拼箭头行，嵌套空白节点限制出「名 → 属性（存
  在/任意/取值/至少/至多 目标）」，等价/sameAs 出 =、
  不交/differentFrom 出 ≠、逆属性出 ↔、并集/交集/枚
  举 @list 拼 = 顿号行，定义域/值域出「名 定义域/值
  域 目标」，一般断言出「主体 谓词 宾语」，导入出
  「导入 名」，@reverse 翻回正向主体行。@context 定
  义、版本字段、rdf:first/rest 等机器字段不进正文。
- **承接面**：顶层拖放/粘贴/命令行/单实例转发、文本
  对话框过滤器、文件夹内成员都认；抽成单个纯文本 .txt
  进 typetype-import-jsonld 缓存进同一文本预览队列。
  命令行至多 20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有建模格式口径）。行/字数封顶
  同 Turtle（100000 行 / 16000000 字），文件封顶
  64MiB，编码走 decode_local_text 本地文本单点
  （GBK/UTF-16 可救）。
- **没有可抽文字不认**：只有无名空白节点/只有类型没
  有正文的文档整份拒绝，调用方按空包承接。

## 验证

新增 13 则守卫（主体与关系、schema.org 远程
@context 不拉取、@reverse 反向关系、百分号编码与基
数限制、GBK 编码、坏形拒绝、文件夹位置与去重、包
内不递归、命令行接受/坏文件/封顶、对话框过滤器与
展开、桥接导入地址、大写后缀与无 @id 主体、同 @id
合并与 @set）。目标与相关回归、ruff check/format
全仓、ADR 索引/分层/动态执行与全量分片结果见提交
信息。本阶段无可见界面变化（过滤器后缀除外），无
截图。
