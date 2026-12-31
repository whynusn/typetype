# ADR-1145: GATE .gate 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> GATE 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

语音/标注族已认至 FoLiA 标注交换形 .folia
（ADR-1144），唯 GATE XML 标注形 .gate
全路不认：拖放/粘贴/命令行/转发、文本对
话框、文件夹成员都不收。.gate 是 GATE
（General Architecture for Text
Engineering）的 XML 标注形（文档特征、
TextWithNodes 正文与 Node 偏移、
AnnotationSet 标注经 StartNode/EndNode
指节点、Feature 特征），形态与既有标注不
同，不能靠既有口径冒充；.gate 是区分该
格式的独立后缀。

## 决策

新增 GATE 展开（与 FoLiA 同口径）：严格
解析 .gate 的标注层，抽成单个纯文本 .txt
进 typetype-import-gate 缓存，首行
「GATE 标注 文件名」，渲染正文、文档特征
并逐条渲染标注（集名、类型、跨度原文、
特征）：

- 根须为 GateDocument 且无命名空间，子层
  序固定为 GateDocumentFeatures（可选）、
  TextWithNodes、AnnotationSet（至少一
  个）；
- Node id 全文唯一且为非负整数，首个节点
  偏移为 0、末个节点偏移钉住正文末尾，正
  文非空；
- AnnotationSet 集名不重复且每集非空，标
  注 Id 集内唯一，Type 必在，
  StartNode/EndNode 须指已声明节点且跨
  度非空，完全相同的标注不重复；
- Feature 恰含 Name/Value，特征名在同一
  容器内不重复；空文件/纯文本/未知层整份
  拒绝。

只渲染不做 NLP 分析；未知形态整份拒绝；
不调外部工具。编码走 decode_local_text
单点，XML 声明与 DOCTYPE 剥掉、ENTITY
拒绝；文件封顶 64MiB，行/字数封顶同
FoLiA。

承接面与 FoLiA 同口径：顶层拖放/粘贴/
命令行/转发、文本对话框过滤器（*.gate 在
*.folia 后）、文件夹成员都认；命令行至多
20 个、坏文件明说退出 2、kind="gate"
标签「GATE」，usage 同步；压缩包内成员
不递归。过滤器断言串同步更新既有测试文
件（计数见提交信息）。

## 验证

新增 8 则守卫（示例、GBK、坏形态整份拒
绝、文件夹位置/坏文件跳过/去重、压缩包
内不递归、命令行接受/坏文件/上限、文本
对话框展开与过滤器、大写后缀）。目标测
试、ruff check/format、ADR 索引/分层/动
态执行门禁与全量测试结果见提交信息。无
界面变化（过滤器后缀除外），无截图。
