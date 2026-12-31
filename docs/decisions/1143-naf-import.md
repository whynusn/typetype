# ADR-1143: NAF .naf 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> NAF 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

语音/标注族已认至 brat 离线标注 .ann
（ADR-1142），唯 NAF（NLP Annotation
Format）标注交换形 .naf 全路不认：拖放/
粘贴/命令行/转发、文本对话框、文件夹成员
都不收。.naf 是多层 NLP 标注的 XML 交换
形（raw 原文、text/wf 词形带字符偏移、
terms 词项、entities 实体、deps 依存、
coreferences 共指），形态与既有标注不同，
不能靠既有口径冒充；.naf 是区分该格式的
独立后缀。

## 决策

新增 NAF 展开（与 brat 同口径）：严格解析
.naf 的标注层，抽成单个纯文本 .txt 进
typetype-import-naf 缓存，首行
「NAF 标注 文件名」，逐句渲染词形并逐条
渲染词项/实体/依存/共指：

- 根须为 NAF，层只认 nafHeader/raw/text/
  terms/deps/entities/coreferences 且不
  重复，text 层必在且至少一个 wf；
- wf 编号 w+正整数不重复，offset 递增、
  length 与词形长度对账，sent 不倒退，
  raw 在场时 offset/length 须切出词形；
- term/entity/coref 编号分层唯一，span
  目标存在且不重复，entity 须有 type，
  coref 至少两个提及 span；
- dep 的 from/to 须为已有 term、不自指、
  三元组不重复，rfunc 必在；空文件/纯文
  本/未知层整份拒绝。

只渲染不做 NLP 分析；未知形态整份拒绝；
不调外部工具。编码走 decode_local_text
单点，XML 声明与 DOCTYPE 剥掉、ENTITY
拒绝；文件封顶 64MiB，行/字数封顶同
brat。

承接面与 brat 同口径：顶层拖放/粘贴/
命令行/转发、文本对话框过滤器（*.naf 在
*.ann 后）、文件夹成员都认；命令行至多
20 个、坏文件明说退出 2、kind="naf"
标签「NAF」，usage 同步；压缩包内成员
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
