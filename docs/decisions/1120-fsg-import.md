# ADR-1120: FSG .fsg 导入

> 日期：2026-12-30 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> FSG 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

语音文法族已认 GRXML
.grxml（ADR-1011）与
JSGF .jsgf
（ADR-1119），解析器生
成器族已认 ANTLR
.g4（ADR-1079）、JavaCC
.jj（ADR-1093）、Bison
.y/.ypp（ADR-1096）、
Flex .l/.lex
（ADR-1097）、Menhir
.mly（ADR-1101）、
ocamllex .mll
（ADR-1102）、Jison
.jison（ADR-1103）、
Coco/R .atg
（ADR-1104）、SableCC
.sablecc（ADR-1105）、
LALRPOP .lalrpop
（ADR-1106）、BNFC .cf
（ADR-1107）、SDF3
.sdf3（ADR-1108）、
Rascal .rsc
（ADR-1109）、Alex .x
（ADR-1110）、JJTree
.jjt（ADR-1111）、Lezer
.grammar（ADR-1112）、
Lemon .lemon
（ADR-1113）、Pegen
.gram（ADR-1114）、
Marpa .slif
（ADR-1115）、Pegex .pgx
（ADR-1116）、Treetop
.treetop（ADR-1117）、
Citrus .citrus
（ADR-1118）等，唯 CMU
Sphinx/PocketSphinx 的
有限状态语音识别文法
.fsg 全路不认：拖放/粘
贴/命令行/转发、文本对
话框、文件夹成员都不
收，FSG 文法文件只能当
未知文件丢弃。FSG 的形
态（FSG_BEGIN 带文法
名、NUM_STATES/
START_STATE/
FINAL_STATE 声明、带概
率的 TRANSITION 状态转
移、FSG_END 收尾）和既
有各族都不同，不能靠其
他口径冒充；.fsg 是区
分 FSG 文法的独立后缀。

## 决策

新增 FSG 展开（与 JSGF
同口径）：严格解析 .fsg
文法，抽成单个纯文本
.txt 进
typetype-import-fsg
缓存，首行「FSG 文法
文件名」，逐件带类别标签
渲染：

- 首行 FSG_BEGIN，可带
  一个文法名；其后依次
  NUM_STATES/
  START_STATE/
  FINAL_STATE（或短形
  N/S/F）各恰好一条，状
  态数在 1 到 1000000
  内，起止状态号落在状
  态数内，整数不许符号
  与前导零；
- 再是至少一条
  TRANSITION（或短形
  T）转移「源 目标 概率
  [词]」：源/目标落在状
  态数内，概率是 (0, 1]
  内的小数，无词是空转
  移，转移（源/目标/词）
  不许重复；
- 至少一条带词转移，且
  终止状态须从起始状态
  经转移可达；# 整行注
  释可出现在任意位置；
  末行 FSG_END，其后不
  许再有内容。

只渲染不做识别；未知形
态、状态越界、概率越
界、重复转移、终止不可
达整份拒绝；不调外部工
具。编码走
decode_local_text 单点；
文件封顶 64MiB，行/字数
封顶同 JSGF。

承接面与 JSGF 同口径：顶
层拖放/粘贴/命令行/转发、
文本对话框过滤器（*.fsg
在 *.jsgf 后）、文件夹
成员都认；命令行至多 20
个、坏文件明说退出 2、
kind="fsg" 标签
「FSG」，usage 同步；
压缩包内成员不递归。过滤
器断言串同步更新 157 个既
有测试文件。

## 验证

新增 10 则守卫（命令文法
示例、短形关键字与空转
移/特殊词、最小文法、
GBK、坏形态整份拒绝、
文件夹位置/坏文件跳过/
去重、压缩包内不递归、
命令行接受/坏文件/上
限、文本对话框展开与过
滤器、大写后缀）。目标
测试、ruff
check/format、ADR 索引/
分层/动态执行门禁与全量
测试结果见提交信息。无界
面变化（过滤器后缀除
外），无截图。
