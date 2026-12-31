# ADR-1140: SFM .sfm 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> SFM 展开 + cli_args/bridge 承接面。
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
FLExText .flextext（ADR-1138）与 LIFT
词典 .lift（ADR-1139），唯 SFM 标记记录
.sfm 全路不认：拖放/粘贴/命令行/转发、文
本对话框、文件夹成员都不收。SFM
（Standard Format Markers）是 Toolbox/FLEx
词典与隔行文本的标记记录交换形（空行分记
录、\lx 词条/\ref 参照开记录、\ps/\ge 等
字段标记、续行折行），形态与既有 XML 标注
不同，不能靠既有口径冒充；.sfm 是区分该
格式的独立后缀。

## 决策

新增 SFM 展开（与 LIFT 同口径）：严格解析
.sfm 的标记记录，抽成单个纯文本 .txt 进
typetype-import-sfm 缓存，首行「SFM 标记
记录 文件名」，逐记录渲染词头/参照与词
性、释义、定义、例句、原文、意译等字段：

- 空行分记录；无空行时 \lx/\ref 同样开新
  记录；记录首字段只许 \lx 或 \ref 且值非
  空，记录内再现 \lx/\ref 整份拒绝；
- 字段标记走 MDF 词典 + 隔行文本白名单
  （lc/hm/ps/ge/gn/gv/de/dn/dv/xe/xn/
  xv/xr/rf/va/ve/vn/vv/se/sn/ph/bw/et/
  ec/cf/sy/an/nt/us/ue/un/uv/sc/sd/mr/
  ms/mn/mv/pdl/pdv/sg/pl/rd/th/li/ln/
  lv/oe/on/ov/rt/tx/mb/gl/ft），未知标记
  整份拒绝；\dt/\pc/\sf 只对账不渲染；
- 首条记录可为 \_sh 文件头（只含下划线标
  记、只对账不渲染），下划线标记出现在其
  他位置整份拒绝；
- 非标记行是上一字段的续行（并回、空白折
  叠），无上一字段的续行整份拒绝；字段值
  非空可打印；
- \lx 记录至少含一个词性/释义/定义/子词
  条字段，\ref 记录至少含原文或意译；至少
  一条记录，空文件/纯文本整份拒绝。

只渲染不做词典编辑或形态分析；未知形态整
份拒绝；不调外部工具。编码走
decode_local_text 单点；文件封顶 64MiB，
行/字数封顶同 LIFT。

承接面与 LIFT 同口径：顶层拖放/粘贴/命令
行/转发、文本对话框过滤器（*.sfm 在
*.lift 后）、文件夹成员都认；命令行至多
20 个、坏文件明说退出 2、kind="sfm" 标签
「SFM」，usage 同步；压缩包内成员不递
归。过滤器断言串同步更新既有测试文件（计
数见提交信息）。

## 验证

新增 8 则守卫（示例、GBK、坏形态整份拒
绝、文件夹位置/坏文件跳过/去重、压缩包内
不递归、命令行接受/坏文件/上限、文本对话
框展开与过滤器、大写后缀）。目标测试、
ruff check/format、ADR 索引/分层/动态执行
门禁与全量测试结果见提交信息。无界面变化
（过滤器后缀除外），无截图。
