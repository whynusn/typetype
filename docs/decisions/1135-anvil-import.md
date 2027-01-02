# ADR-1135: ANVIL .anvil 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> ANVIL 展开 + cli_args/bridge 承接面。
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
.trn（ADR-1128）、TextGrid .textgrid
（ADR-1130）、EAF .eaf（ADR-1131）、EXB
.exb（ADR-1132）、CHA .cha（ADR-1133）与
TRS .trs（ADR-1134），唯 ANVIL 的多模态
标注 .anvil 全路不认：拖放/粘贴/命令行/
转发、文本对话框、文件夹成员都不收。
ANVIL 是 XML 轨道/元素/属性标注格式
（规格文件外置引用、媒体引用、信息键），
形态与 TRS 的段/轮层级不同，不能靠既有
口径冒充；.anvil 是区分该格式的独立后缀。

## 决策

新增 ANVIL 展开（与 TRS 同口径）：严格解析
.anvil 的标注层级，抽成单个纯文本 .txt 进
typetype-import-anvil 缓存，首行
「ANVIL 标注 文件名」，逐件带类别标签渲染：

- annotation 根下 head/body 依序且不重复，
  head 内 specification/video/audio/info
  逐项核对（规格与媒体至多一份、信息键
  唯一、信息类型枚举），未知子元素整份
  拒绝；
- body 轨道名唯一、轨道类型枚举
  （primary/point/singleton/span/
  subdivision），singleton 至多一元素；
- 元素 index 在轨道内唯一、时间非负且止
  不早于起、point 起止同刻，属性名在元
  素内唯一且值非空，元素按时间渲染；至
  少一条属性值，空轨道/空元素拒绝。

只渲染不做媒体播放；未知形态整份拒绝；
不调外部工具。编码走 decode_local_text
单点，XML 声明与 DOCTYPE 剥掉再解析、
ENTITY 拒绝；文件封顶 64MiB，行/字数封
顶同 TRS。

承接面与 TRS 同口径：顶层拖放/粘贴/命令
行/转发、文本对话框过滤器（*.anvil 在
*.trs 后）、文件夹成员都认；命令行至多
20 个、坏文件明说退出 2、kind="anvil" 标
签「ANVIL」，usage 同步；压缩包内成员不
递归。过滤器断言串同步更新既有测试文件
（计数见提交信息）。

## 验证

新增 9 则守卫（规格+媒体+信息+多轨道示
例、最小无头信息、GBK、坏形态整份拒绝、
文件夹位置/坏文件跳过/去重、压缩包内不
递归、命令行接受/坏文件/上限、文本对话
框展开与过滤器、大写后缀）。目标测试、
ruff check/format、ADR 索引/分层/动态执
行门禁与全量测试结果见提交信息。无界面
变化（过滤器后缀除外），无截图。
