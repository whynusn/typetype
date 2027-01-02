# ADR-983: UML XMI 模型 .xmi/.uml 导入

> 日期：2026-12-24 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> UML XMI 模型展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话
> 框过滤器加两个后缀。

## 盘点结论

建模侧已认 PlantUML 图
（ADR-976）、Mermaid 图
（ADR-977）、D2 图
（ADR-978）、OMG 三件套
BPMN 流程图（ADR-979）、
DMN 决策模型（ADR-980）、
CMMN 案例模型（ADR-981）
与 ArchiMate 架构模型
（ADR-982），唯 UML 模型
的交换形 .xmi 与 Eclipse
UML2 的 .uml 全路不认——
类/属性/操作/关系只能在
建模工具里逐项复制。本轮
探针实证合法 .xmi/.uml 顶
层分类回 []。格式事实：
UML XMI 是 XML，有两形——
交换形（根 xmi:XMI，内
uml:Model/Package，
packagedElement 以
xmi:type 分型、xmi:id 互
指，ownedAttribute/
ownedOperation 是成员，
generalization 以 general
指父类，Association 以
ownedEnd/memberEnd 指两
端，Dependency 以
client/supplier 互指，
xmi:Extension 装图与工具
私有数据，构造型应用是根
下同级元素）与 Eclipse
UML2 形（根即
uml:Model，其余同交换
形）。文字在 @name、注释
body、约束 specification
与默认值里。stdlib
ElementTree 有界解析零依
赖，不新引依赖。

## 决策

- **认的形**：.xmi/.uml 后
  缀（大小写两形，判定一律
  name.lower().endswith）。
  交换形与 Eclipse 形同
  认。根不是 XMI/Model/
  Package/Profile、没有
  UML 元素、XML 损坏、带
  ENTITY——整份拒绝，不按
  后缀猜。命名空间前缀一律
  按本地名认。
- **正文口径**：命名元素
  （模型/包/类/接口/用例/
  枚举/状态/动作等）按文
  档序逐行出，属性出「名：
  类型 = 默认值」、操作出
  「名（参数）→ 返回」
  （类型按 xmi:id 解名，
  href 取片段名），泛化/
  依赖/接口实现/用例包含/
  状态迁移/活动边拼箭头行
  （来源 → 目标，关系名缀
  后），关联以两端类型拼
  「—」行，注释/约束正文
  逐行出。xmi:Extension
  图、profile 应用、构造
  型应用、关联端本身不进正
  文；引用悬空不出假箭头
  行，有名出关系名、无名不
  出。
- **承接面**：顶层拖放/粘贴/
  命令行/单实例转发、文本对
  话框过滤器、文件夹内成员
  都认；抽成单个纯文本 .txt
  进 typetype-import-xmi
  缓存进同一文本预览队列。
  命令行至多 20 个、坏文件
  明说退出 2、usage 同步。
  压缩包内成员不递归（同既
  有图格式口径）。行/字数封
  顶同 ArchiMate（100000
  行 / 16000000 字），文件
  封顶 64MiB、带 ENTITY
  拒绝、编码声明走大纲
  XML 单点。
- **没有可抽文字不认**：只有
  无名元素与悬空引用的模型
  没有正文，整份拒绝，调用
  方按空包承接。

## 验证

新增 12 则守卫（XMI 形元
素/关系、Eclipse 形接口
实现与用例包含、状态迁移
与活动边、memberEnd 关联
与约束、悬空引用、GBK 编
码声明、坏形拒绝、文件夹
位置与去重、包内不递归、
命令行接受/坏文件/封顶、
对话框过滤器与展开、桥接
导入地址）。目标与相关回
归、ruff check/format 全
仓、ADR 索引/分层/动态执
行与全量分片结果见提交信
息。本阶段无可见界面变化
（过滤器后缀除外），无截
图。
