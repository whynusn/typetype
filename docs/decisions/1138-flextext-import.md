# ADR-1138: FLExText .flextext 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> FLExText 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

语音/标注族已认 GRXML .grxml（ADR-1011）、
JSGF .jsgf（ADR-1119）、FSG .fsg
（ADR-1120）、ARPA .arpa（ADR-1121）、MLF
.mlf（ADR-1122）、CTM .ctm（ADR-1123）、
STM .stm（ADR-1124）、RTTM .rttm
（ADR-1126）、UEM .uem（ADR-1127）、TRN
.trn（ADR-1128）、TextGrid .textgrid
（ADR-1130）、EAF .eaf（ADR-1131）、EXB
.exb（ADR-1132）、CHA .cha（ADR-1133）、
TRS .trs（ADR-1134）、ANVIL .anvil
（ADR-1135）、HTK 标签 .lab（ADR-1136）与
TIMIT 对齐 .phn/.wrd（ADR-1137），唯 FLEx
隔行对照 .flextext 全路不认：拖放/粘贴/命
令行/转发、文本对话框、文件夹成员都不
收。FLExText 是 FieldWorks Language
Explorer 的隔行对照导出（document/
interlinear-text/paragraphs/paragraph/
phrases/phrase 层级、item 以 type 区分
txt/gls/punct 等），形态与既有 XML 标注
（EAF/EXB/TRS/ANVIL）不同，不能靠既有口
径冒充；.flextext 是区分该格式的独立后
缀。

## 决策

新增 FLExText 展开（与 TIMIT 同口径）：严
格解析 .flextext 的隔行对照，抽成单个纯文
本 .txt 进 typetype-import-flextext 缓存，
首行「FLExText 隔行对照 文件名」，逐
phrase 渲染原文、词注与译文：

- 根为 document，子项只许 interlinear-
  text；篇内只许 item（title/comment/
  source/note）、languages 与恰一份
  paragraphs；
- paragraph/phrases/phrase 层级逐项对
  账，phrase 内至多一份 words，word 恰有
  txt 或 punct 之一，morphemes/morph 的
  txt 必在；
- item 类型走白名单（title/comment/
  source/txt/gls/punct/pos/cf/hn/msa/
  variantTypes/note），文字非空可打印；
- 空文件、非 XML、根不对、ENTITY、未知
  子项/类型、word 无 txt/punct、空 item
  一律整份拒绝；至少一个 phrase。

phrase 无 txt 时由 word 表面形拼接（punct
不加空格）；只渲染不做词典/语法分析；未
知形态整份拒绝；不调外部工具。编码走
decode_local_text 单点；XML 声明与
DOCTYPE 剥掉再解析、ENTITY 拒绝；文件封
顶 64MiB，行/字数封顶同 TIMIT，元素数封
顶 200000。

承接面与 TIMIT 同口径：顶层拖放/粘贴/命令
行/转发、文本对话框过滤器（*.flextext 在
*.wrd 后）、文件夹成员都认；命令行至多
20 个、坏文件明说退出 2、kind="flextext"
标签「FLExText」，usage 同步；压缩包内成
员不递归。过滤器断言串同步更新既有测试文
件（计数见提交信息）。

## 验证

新增 8 则守卫（示例、GBK、坏形态整份拒
绝、文件夹位置/坏文件跳过/去重、压缩包内
不递归、命令行接受/坏文件/上限、文本对话
框展开与过滤器、大写后缀）。目标测试、
ruff check/format、ADR 索引/分层/动态执行
门禁与全量测试结果见提交信息。无界面变化
（过滤器后缀除外），无截图。
