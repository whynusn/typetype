# ADR-1146: TCF .tcf 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> TCF 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

语音/标注族已认至 GATE XML 标注形 .gate
（ADR-1145），唯 WebLicht TCF（Text
Corpus Format）标注形 .tcf 全路不认：
拖放/粘贴/命令行/转发、文本对话框、文件
夹成员都不收。.tcf 是 WebLicht 服务链的
标注交换形（D-Spin 命名空间、正文与词
元、句子/词元形/词性/命名实体层经
tokenIDs 指词元），形态与既有标注不同，
不能靠既有口径冒充；.tcf 是区分该格式的
独立后缀。

## 决策

新增 TCF 展开（与 GATE 同口径）：严格
解析 .tcf 的标注层，抽成单个纯文本 .txt
进 typetype-import-tcf 缓存，首行
「TCF 标注 文件名」，渲染正文、元数据
来源、词元并逐层渲染标注（句子、词元
形、词性、实体）：

- 根须为 D-Spin（D-Spin 命名空间或无命
  名空间），子层序固定为 MetaData（可
  选）、TextCorpus；
- TextCorpus 层序固定为 text、tokens、
  sentences、lemmas、POStags、
  namedEntities（后四层可选），正文与
  词元非空；
- 词元 ID 全文唯一，tokenIDs 引用须指
  已声明词元且不重复，标注 ID 唯一，
  实体 class 必在，完全相同的实体不重
  复；空文件/纯文本/未知层整份拒绝。

只渲染不做 NLP 分析；未知形态整份拒绝；
不调外部工具。编码走 decode_local_text
单点，XML 声明与 DOCTYPE 剥掉、ENTITY
拒绝；文件封顶 64MiB，行/字数封顶同
GATE。

承接面与 GATE 同口径：顶层拖放/粘贴/
命令行/转发、文本对话框过滤器（*.tcf 在
*.gate 后）、文件夹成员都认；命令行至多
20 个、坏文件明说退出 2、kind="tcf"
标签「TCF」，usage 同步；压缩包内成员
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
