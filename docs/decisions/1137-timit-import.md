# ADR-1137: TIMIT 对齐 .phn/.wrd 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> TIMIT 对齐展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多两个后缀。

## 盘点结论

语音族已认 GRXML .grxml（ADR-1011）、JSGF
.jsgf（ADR-1119）、FSG .fsg（ADR-1120）、
ARPA .arpa（ADR-1121）、MLF .mlf
（ADR-1122）、CTM .ctm（ADR-1123）、STM
.stm（ADR-1124）、RTTM .rttm
（ADR-1126）、UEM .uem（ADR-1127）、TRN
.trn（ADR-1128）、TextGrid .textgrid
（ADR-1130）、EAF .eaf（ADR-1131）、EXB
.exb（ADR-1132）、CHA .cha（ADR-1133）、
TRS .trs（ADR-1134）、ANVIL .anvil
（ADR-1135）与 HTK 标签 .lab
（ADR-1136），唯 TIMIT 对齐 .phn/.wrd 全路
不认：拖放/粘贴/命令行/转发、文本对话
框、文件夹成员都不收。TIMIT 对齐是逐行
起/止/标签的采样点对齐标注（.phn 标签是
音素、.wrd 是词），形态与 LAB 的 100ns
时间/辅标签不同（恰三字段、起止为采样
点序号），不能靠既有口径冒充；.phn/.wrd
是区分该格式的独立后缀。

## 决策

新增 TIMIT 对齐展开（与 LAB 同口径）：严
格解析 .phn/.wrd 的对齐行，抽成单个纯文
本 .txt 进 typetype-import-timit 缓存，首
行「TIMIT 对齐 文件名（音素/词）」，逐段
带采样点区间渲染：

- 每行恰三字段「起 止 标签」，起止为非负
  整数（采样点序号）；
- 止不早于起，后段起不早于前段止（段间
  不重叠、间隔允许）；
- 空文件、字段数对不上、起止非整数、时
  间倒置或重叠一律整份拒绝；至少一段。

采样率不在文件内，只渲染采样点区间、不
换算秒；只渲染不做对齐/识别；未知形态
整份拒绝；不调外部工具。编码走
decode_local_text 单点；文件封顶 64MiB，
行/字数封顶同 LAB。

承接面与 LAB 同口径：顶层拖放/粘贴/命令
行/转发、文本对话框过滤器（*.phn *.wrd
在 *.lab 后）、文件夹成员都认；命令行至
多 20 个、坏文件明说退出 2、kind="timit"
标签「TIMIT 对齐」，usage 同步；压缩包
内成员不递归。过滤器断言串同步更新既有
测试文件（计数见提交信息）。

## 验证

新增 9 则守卫（音素示例、词示例、GBK、
坏形态整份拒绝、文件夹位置/坏文件跳过/
去重、压缩包内不递归、命令行接受/坏文
件/上限、文本对话框展开与过滤器、大写
后缀）。目标测试、ruff check/format、ADR
索引/分层/动态执行门禁与全量测试结果见
提交信息。无界面变化（过滤器后缀除
外），无截图。
