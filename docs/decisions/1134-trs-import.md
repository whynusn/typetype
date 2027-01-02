# ADR-1134: TRS .trs 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> TRS 展开 + cli_args/bridge 承接面。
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
.exb（ADR-1132）与 CHA .cha
（ADR-1133），唯 Transcriber 的转写 .trs
全路不认：拖放/粘贴/命令行/转发、文本对
话框、文件夹成员都不收。TRS 是 XML 段/轮
转写格式（说话人表 + 主题表 + 同步点），
形态与 CHA 的行式层级不同，不能靠既有口
径冒充；.trs 是区分该格式的独立后缀。

## 决策

新增 TRS 展开（与 CHA 同口径）：严格解析
.trs 的转写层级，抽成单个纯文本 .txt 进
typetype-import-trs 缓存，首行
「Transcriber TRS 转写 文件名」，逐件带类
别标签渲染：

- Trans 根下 Speakers/Topics/Episode 依序
  且不重复，Episode 必有，段/轮层级逐项
  核对，未知子元素整份拒绝；
- 说话人/主题 id 唯一，轮的说话人引用与
  段的主题引用逐项对账，轮内说话人不重
  复，Who 重叠切换序号在轮说话人范围内
  且其后必须有话语；
- 段/轮时间不重叠、轮不出段，Sync 同步
  点在轮内且不倒退，Event/Comment/
  Background 枚举与描述逐项核对；至少一
  条话语，空轮拒绝。

只渲染不做媒体播放；未知形态整份拒绝；
不调外部工具。编码走 decode_local_text
单点，XML 声明与 DOCTYPE 剥掉再解析、
ENTITY 拒绝；文件封顶 64MiB，行/字数封
顶同 CHA。

承接面与 CHA 同口径：顶层拖放/粘贴/命令
行/转发、文本对话框过滤器（*.trs 在
*.cha 后）、文件夹成员都认；命令行至多
20 个、坏文件明说退出 2、kind="trs" 标
签「TRS」，usage 同步；压缩包内成员不递
归。过滤器断言串同步更新既有测试文件（计
数见提交信息）。

## 验证

新增 9 则守卫（说话人+主题+同步点+重叠
示例、最小无说话人、GBK、坏形态整份拒
绝、文件夹位置/坏文件跳过/去重、压缩包
内不递归、命令行接受/坏文件/上限、文本
对话框展开与过滤器、大写后缀）。目标测
试、ruff check/format、ADR 索引/分层/动
态执行门禁与全量测试结果见提交信息。无界
面变化（过滤器后缀除外），无截图。
