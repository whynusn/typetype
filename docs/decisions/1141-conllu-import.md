# ADR-1141: CoNLL-U .conllu 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> CoNLL-U 展开 + cli_args/bridge 承接面。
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
词典 .lift（ADR-1139）与 SFM 标记记录
.sfm（ADR-1140），唯通用依存标注句
.conllu 全路不认：拖放/粘贴/命令行/转发、
文本对话框、文件夹成员都不收。CoNLL-U
是 Universal Dependencies 的标注句交换形
（空行分句、# sent_id/text 注释、词行十列
制表分隔、多词区间与空节点），形态与既有
标注不同，不能靠既有口径冒充；.conllu 是
区分该格式的独立后缀。

## 决策

新增 CoNLL-U 展开（与 SFM 同口径）：严格
解析 .conllu 的标注句，抽成单个纯文本
.txt 进 typetype-import-conllu 缓存，首行
「CoNLL-U 标注句 文件名」，逐句渲染原文
（# text，缺时按词形拼）与逐词原形/词性/
依存关系：

- 空行分句；# 注释只许在句首词行之前，
  同键不重复，sent_id 全文不重复，sent_id/
  text 值非空；
- 词行恰十列制表分隔，各列非空无空白可打
  印；FEATS/MISC 为 _ 或键=值竖线串，DEPS
  为 _ 或中心词:关系竖线串；
- 编号：普通词自 1 连续；多词区间 a-b 须
  起于下一普通编号且 b>a、中心词与关系为
  _、区间不越句尾；空节点 a.b 须 a 小于下
  一普通编号；
- 词性走 UD 十七类白名单或 _；普通词中心
  词为句内编号或 0、不自指，每句恰一个根
  且根关系为 root、非根关系走小写（含冒号
  子类）形态；
- 至少一句、每句至少一个普通词，空文件/
  纯文本/只有注释整份拒绝。

只渲染不做句法分析；未知形态整份拒绝；不
调外部工具。编码走 decode_local_text 单
点；文件封顶 64MiB，行/字数封顶同 SFM。

承接面与 SFM 同口径：顶层拖放/粘贴/命令
行/转发、文本对话框过滤器（*.conllu 在
*.sfm 后）、文件夹成员都认；命令行至多
20 个、坏文件明说退出 2、kind="conllu"
标签「CoNLL-U」，usage 同步；压缩包内成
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
