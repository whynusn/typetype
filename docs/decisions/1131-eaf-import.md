# ADR-1131: EAF .eaf 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> EAF 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

语音族已认 GRXML .grxml（ADR-1011）、JSGF
.jsgf（ADR-1119）、FSG .fsg（ADR-1120）、
ARPA .arpa（ADR-1121）、MLF .mlf
（ADR-1122）、CTM .ctm（ADR-1123）、STM
.stm（ADR-1124）、RTTM .rttm
（ADR-1126）、UEM .uem（ADR-1127）、TRN
.trn（ADR-1128）与 TextGrid .textgrid
（ADR-1130），唯 ELAN 标注 .eaf 全路不
认：拖放/粘贴/命令行/转发、文本对话框、
文件夹成员都不收。EAF 是 ELAN 的标注格
式（XML：时间槽 + 对齐层 + 引用层），形
态与 TextGrid 的层级字段不同，不能靠既
有口径冒充；.eaf 是区分该格式的独立后
缀。

## 决策

新增 EAF 展开（与 TextGrid 同口径）：严
格解析 .eaf 的标注层级，抽成单个纯文本
.txt 进 typetype-import-eaf 缓存，首行
「ELAN EAF 标注 文件名」，逐件带类别标
签渲染：

- ANNOTATION_DOCUMENT 根（FORMAT/
  VERSION 2.7/2.8/3.0 且一致）、HEADER
  头（TIME_UNITS 毫秒）、TIME_ORDER 时
  间槽、TIER 层、LINGUISTIC_TYPE 类型
  声明按序对账，未知子元素整份拒绝；
- 槽/层/类型/标注 id 唯一，时间值非负
  整数且不倒退（无值槽按槽 id 渲染）；
- 对齐标注须属可对齐类型层且无父层，时
  间槽引用逐项核对；引用标注须属不可对
  齐类型层且有父层，引用目标逐项核对；
  同层不混两种标注；
- 空标注跳过但结构照验，至少一条非空标
  注；ENTITY 声明拒绝防实体膨胀。

只渲染不做媒体播放；未知形态整份拒绝；
不调外部工具。编码走 decode_local_text
单点、XML 声明剥掉再解析；文件封顶
64MiB，行/字数封顶同 TextGrid。

承接面与 TextGrid 同口径：顶层拖放/粘
贴/命令行/转发、文本对话框过滤器
（*.eaf 在 *.textgrid 后）、文件夹成员都
认；命令行至多 20 个、坏文件明说退出
2、kind="eaf" 标签「EAF」，usage 同
步；压缩包内成员不递归。过滤器断言串同
步更新既有测试文件（计数见提交信息）。

## 验证

新增 9 则守卫（对齐层+引用层示例、最小
无值槽、GBK、坏形态整份拒绝、文件夹位
置/坏文件跳过/去重、压缩包内不递归、命
令行接受/坏文件/上限、文本对话框展开与
过滤器、大写后缀）。目标测试、ruff
check/format、ADR 索引/分层/动态执行门
禁与全量测试结果见提交信息。无界面变化
（过滤器后缀除外），无截图。
