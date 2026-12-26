# ADR-984: EMF Ecore 元模型 .ecore 导入

> 日期：2026-12-24 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> EMF Ecore 元模型展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话
> 框过滤器加一个后缀。

## 盘点结论

建模侧已认 PlantUML 图
（ADR-976）、Mermaid 图
（ADR-977）、D2 图
（ADR-978）、OMG 三件套
BPMN 流程图（ADR-979）、
DMN 决策模型（ADR-980）、
CMMN 案例模型（ADR-981）、
ArchiMate 架构模型
（ADR-982）与 UML XMI 模
型（ADR-983），唯 Eclipse
EMF 的元模型 .ecore 全路
不认——包/类/属性/引用/
操作只能在 EMF 编辑器里逐
项复制。本轮探针实证合法
.ecore 顶层分类回 []。格
式事实：Ecore 是 XML，根
ecore:EPackage，
eClassifiers 以 xsi:type
分 EClass/EEnum/
EDataType，成员是
eStructuralFeatures
（EAttribute/EReference）
与 eOperations，类型以
eType="#//名"互指（外部
文件形 file.ecore#//名、
EMF 内置形
"ecore:EDataType …#//EString"），
父类在 eSuperTypes，枚举
值在 eLiterals，子包在
eSubpackages，文档在
eAnnotations 的
documentation detail。
文字在 @name、默认值与文
档正文里。stdlib
ElementTree 有界解析零依
赖，不新引依赖。

## 决策

- **认的形**：.ecore 后缀
  （大小写两形，判定一律
  name.lower().endswith）。
  根不是 EPackage、没有分
  类器/子包、XML 损坏、带
  ENTITY——整份拒绝，不按
  后缀猜。命名空间前缀一律
  按本地名认。
- **正文口径**：包/子包/类/
  枚举/数据类型按文档序逐
  行出（数据类型带
  instanceClassName 时缀
  后），属性/引用出「名：
  类型 [下限..上限] = 默
  认值」（默认 0..1 不出
  多重性，上限 -1 出 *），
  操作出「名（参数）→ 返
  回」，父类拼箭头行，枚举
  值逐行（literal 与名不同
  时缀 = literal），
  documentation 注解正文
  逐行出。非文档注解、泛型
  界与 eGenericType、eKeys
  不进正文；类型引用按片段
  末名解（片段本身就是类型
  名，悬空也出名不出假关
  系）。
- **承接面**：顶层拖放/粘贴/
  命令行/单实例转发、文本对
  话框过滤器、文件夹内成员
  都认；抽成单个纯文本 .txt
  进 typetype-import-ecore
  缓存进同一文本预览队列。
  命令行至多 20 个、坏文件
  明说退出 2、usage 同步。
  压缩包内成员不递归（同既
  有图格式口径）。行/字数封
  顶同 XMI（100000 行 /
  16000000 字），文件封顶
  64MiB、带 ENTITY 拒绝、
  编码声明走大纲 XML 单点。
- **没有可抽文字不认**：只有
  无名分类器的元模型没有正
  文，整份拒绝，调用方按空
  包承接。

## 验证

新增 12 则守卫（包/类/成
员/枚举/子包、外部与子包
类型引用、操作多重性、GBK
编码声明、坏形拒绝、文件
夹位置与去重、包内不递
归、命令行接受/坏文件/封
顶、对话框过滤器与展开、
桥接导入地址、大写后缀与
子元素 eType、只有子包）。
目标与相关回归、ruff
check/format 全仓、ADR 索
引/分层/动态执行与全量分
片结果见提交信息。本阶段
无可见界面变化（过滤器后
缀除外），无截图。
