# ADR-1142: brat .ann 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> brat 展开 + cli_args/bridge 承接面。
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
（ADR-1135）、HTK 标签 .lab（ADR-1136）、
TIMIT 对齐 .phn/.wrd（ADR-1137）、
FLExText .flextext（ADR-1138）、LIFT
词典 .lift（ADR-1139）、SFM 标记记录
.sfm（ADR-1140）与 CoNLL-U 标注句
.conllu（ADR-1141），唯 brat 离线标注
.ann 全路不认：拖放/粘贴/命令行/转发、
文本对话框、文件夹成员都不收。.ann 是
brat 的 standoff 标注交换形（每行一条：
T 文本绑定带字符偏移、R 关系、E 事件、
A/M 属性、N 规范化、# 备注、* 等价），
形态与既有标注不同，不能靠既有口径冒
充；.ann 是区分该格式的独立后缀。

## 决策

新增 brat 展开（与 CoNLL-U 同口径）：严
格解析 .ann 的标注，抽成单个纯文本 .txt
进 typetype-import-brat 缓存，首行
「brat 标注 文件名」，逐条渲染类型、跨
度与引用文本：

- 每行编号 + 制表 + 本体（T/N/# 可带第
  三列文本）；编号走 T/R/E/A/M/N/# +
  正整数或 *，全文不重复，至少一条 T；
- T 跨度为「起 止」分号串，递增不重叠，
  覆盖字符数加片段间隔与文本长度对账；
- R 至少两个「角色:目标」、E 触发须为
  T 且参数角色不重复，目标存在且种类对
  （R/E 参数为 T/E、A/M 为 T/R/E、N 为
  T、# 为 T/R/E/A/M/N、* 至少两个 T 且
  不重复），不自指；
- N 本体须为 Reference + 目标 + 库:编号；
  类型与角色走字母起头的标识形态；空文
  件/纯文本/无 T 整份拒绝。

只渲染不做标注分析；未知形态整份拒绝；
不调外部工具。编码走 decode_local_text
单点；文件封顶 64MiB，行/字数封顶同
CoNLL-U。

承接面与 CoNLL-U 同口径：顶层拖放/粘贴/
命令行/转发、文本对话框过滤器（*.ann 在
*.conllu 后）、文件夹成员都认；命令行至
多 20 个、坏文件明说退出 2、kind="brat"
标签「brat」，usage 同步；压缩包内成员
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
