# ADR-1139: LIFT .lift 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> LIFT 展开 + cli_args/bridge 承接面。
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
TIMIT 对齐 .phn/.wrd（ADR-1137）与
FLExText .flextext（ADR-1138），唯 LIFT
词典 .lift 全路不认：拖放/粘贴/命令行/
转发、文本对话框、文件夹成员都不收。
LIFT（Lexicon Interchange FormaT）是词典
交换格式（lift/header/entry 层级、
lexical-unit 词头、sense 义项、form/gloss
以 text 承载文字），形态与既有 XML 标注
（EAF/EXB/TRS/ANVIL/FLExText）不同，不能
靠既有口径冒充；.lift 是区分该格式的独立
后缀。

## 决策

新增 LIFT 展开（与 FLExText 同口径）：严格
解析 .lift 的词典，抽成单个纯文本 .txt 进
typetype-import-lift 缓存，首行「LIFT 词典
文件名」，逐词条渲染词头、发音、变体与义
项（词性、释义、定义、例句与例译）：

- 根为 lift，子项只许 header 与 entry；
  header 子树标签走白名单（ranges/range/
  range-element/label/abbrev/description/
  fields/field/encoding/form/text/span）；
- entry 内 lexical-unit 恰一份且 form 非
  空，至少一个 sense；sense（含 subsense
  递归）内 grammatical-info/gloss/
  definition/example/reversal/note/field/
  trait/relation/illustration 逐项对账；
- form/gloss 恰含一份 text，text 内只许
  span 嵌套，文字非空可打印；trait 的
  name/value、relation 的 type/ref、
  illustration/media 的 href 必在；
- 空文件、非 XML、根不对、ENTITY、未知
  子项/标签、无词头、无义项、空 form 一
  律整份拒绝；至少一个 entry。

只渲染不做词典编辑或形态分析；未知形态整
份拒绝；不调外部工具。编码走
decode_local_text 单点；XML 声明与
DOCTYPE 剥掉再解析、ENTITY 拒绝；文件封
顶 64MiB，行/字数封顶同 FLExText，元素数
封顶 200000。

承接面与 FLExText 同口径：顶层拖放/粘贴/
命令行/转发、文本对话框过滤器（*.lift 在
*.flextext 后）、文件夹成员都认；命令行至
多 20 个、坏文件明说退出 2、kind="lift" 标
签「LIFT」，usage 同步；压缩包内成员不递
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
