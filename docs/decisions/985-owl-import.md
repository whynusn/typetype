# ADR-985: OWL 本体 .owl 导入

> 日期：2026-12-24 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增 OWL 本体展开 +
> cli_args/bridge 承接面。无新界面文字（R2）：覆盖层角标/
> 预览队列/对话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

建模侧已认 PlantUML 图（ADR-976）、Mermaid 图
（ADR-977）、D2 图（ADR-978）、OMG 三件套 BPMN 流程图
（ADR-979）、DMN 决策模型（ADR-980）、CMMN 案例模型
（ADR-981）、ArchiMate 架构模型（ADR-982）、UML XMI
模型（ADR-983）与 EMF Ecore 元模型（ADR-984），唯 W3C
OWL 本体 .owl 全路不认——类/属性/个体/公理只能在
Protégé 等本体编辑器里逐项复制。本轮探针实证合法 .owl
顶层分类回 []。格式事实：.owl 是 XML，两种形并存——
RDF/XML（根 rdf:RDF，owl:Class / ObjectProperty /
DatatypeProperty / AnnotationProperty / NamedIndividual
等实体以 rdf:about 命名，rdfs:label/comment 是注解，
subClassOf/subPropertyOf/domain/range/equivalentClass/
disjointWith/inverseOf 等子元素以 rdf:resource 指关系，
owl:Restriction 嵌在 subClassOf 里带 onProperty 与
someValuesFrom 等限制，个体断言是带 rdf:about 的类型
元素）与 OWL/XML（根 Ontology，Declaration 声明实体，
SubClassOf 等公理元素以 IRI/abbreviatedIRI 互指，
AnnotationAssertion 带 Literal 注解）。文字在实体名、
标签/注释与关系两端。stdlib ElementTree 有界解析零
依赖，不新引依赖；导入（owl:imports / Import）只出被
导入名，绝不联网拉取（零服务器铁律）。

## 决策

- **认的形**：.owl 后缀（大小写两形，判定一律
  name.lower().endswith）。根不是 RDF/Ontology、没有
  实体、XML 损坏、带 ENTITY——整份拒绝，不按后缀猜。
  命名空间前缀一律按本地名认。IRI 按片段末名解（百分号
  编码解回原文），悬空引用也出名不出假关系。
- **正文口径**：实体按文档序逐行出（标签与名不同时随
  后一行，注释逐行），父类/父属性/个体类型拼箭头行，
  限制出「名 → 属性（存在/任意/取值/至少/至多 目标）」，
  等价出 =、不交出 ≠、逆属性出 ↔、并集/交集/枚举集合
  拼 = 顿号行，定义域/值域出「名 定义域/值域 目标」，
  个体断言出「个体 属性 值」，导入出「导入 名」。前缀
  声明、版本 IRI、deprecated 等机器字段不进正文。
- **承接面**：顶层拖放/粘贴/命令行/单实例转发、文本
  对话框过滤器、文件夹内成员都认；抽成单个纯文本 .txt
  进 typetype-import-owl 缓存进同一文本预览队列。命令行
  至多 20 个、坏文件明说退出 2、usage 同步。压缩包内
  成员不递归（同既有建模格式口径）。行/字数封顶同
  Ecore（100000 行 / 16000000 字），文件封顶 64MiB、
  带 ENTITY 拒绝、编码声明走大纲 XML 单点。
- **没有可抽文字不认**：只有无名实体的本体没有正文，
  整份拒绝，调用方按空包承接。

## 验证

新增 12 则守卫（RDF/XML 实体与关系、OWL/XML 形、
百分号编码与基数限制、GBK 编码声明、坏形拒绝、文件
夹位置与去重、包内不递归、命令行接受/坏文件/封顶、
对话框过滤器与展开、桥接导入地址、大写后缀与
Description、父属性与等价属性）。目标与相关回归、
ruff check/format 全仓、ADR 索引/分层/动态执行与全量
分片结果见提交信息。本阶段无可见界面变化（过滤器后缀
除外），无截图。
