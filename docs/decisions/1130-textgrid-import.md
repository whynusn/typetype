# ADR-1130: TextGrid .textgrid 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> TextGrid 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

语音族已认 GRXML .grxml（ADR-1011）、JSGF
.jsgf（ADR-1119）、FSG .fsg（ADR-1120）、
ARPA .arpa（ADR-1121）、MLF .mlf
（ADR-1122）、CTM .ctm（ADR-1123）、STM
.stm（ADR-1124）、RTTM .rttm
（ADR-1126）、UEM .uem（ADR-1127）与 TRN
.trn（ADR-1128），唯 Praat 标注 .textgrid
全路不认：拖放/粘贴/命令行/转发、文本对话
框、文件夹成员都不收。TextGrid 是语音标注
的常用层级格式（区间层 + 点层），形态与
STM 的逐段字段、TRN 的逐句转写都不同，不
能靠既有口径冒充；.textgrid 是区分该格式
的独立后缀。

## 决策

新增 TextGrid 展开（与 TRN 同口径）：严格
解析 .textgrid 长格式的标注层级，抽成单个
纯文本 .txt 进 typetype-import-textgrid
缓存，首行「Praat TextGrid 标注 文件名」，
逐件带类别标签渲染：

- ooTextFile/TextGrid 头、全局 xmin/xmax、
  tiers? <exists>、size 个 item 层逐项对账；
- 层只认 IntervalTier（intervals 区间）与
  TextTier（points 点），层名与标注为双引
  号串、内嵌引号双写；
- 计数、序号、时间范围、区间不重叠、点时
  间不倒退逐项核对；空标注跳过但结构照
  验，至少一条非空标注。

只渲染不做声学分析；未知形态（含 Praat 短
格式）整份拒绝；不调外部工具。编码走
decode_local_text 单点；文件封顶 64MiB，
行/字数封顶同 TRN。

承接面与 TRN 同口径：顶层拖放/粘贴/命令行/
转发、文本对话框过滤器（*.textgrid 在
*.trn 后）、文件夹成员都认；命令行至多 20
个、坏文件明说退出 2、kind="textgrid" 标
签「TextGrid」，usage 同步；压缩包内成员
不递归。过滤器断言串同步更新既有测试文件
（计数见提交信息）。

## 验证

新增 9 则守卫（区间层+点层示例、最小单区
间、GBK、坏形态整份拒绝、文件夹位置/坏文
件跳过/去重、压缩包内不递归、命令行接受/
坏文件/上限、文本对话框展开与过滤器、大写
后缀）。目标测试、ruff check/format、ADR
索引/分层/动态执行门禁与全量测试结果见提
交信息。无界面变化（过滤器后缀除外），无
截图。
