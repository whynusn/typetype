# ADR-1133: CHA .cha 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> CHA 展开 + cli_args/bridge 承接面。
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
（ADR-1130）、EAF .eaf（ADR-1131）与 EXB
.exb（ADR-1132），唯 CHILDES/CLAN 的 CHAT
转写 .cha 全路不认：拖放/粘贴/命令行/转
发、文本对话框、文件夹成员都不收。CHA 是
行式转写格式（参与者表 + 主层话语 + 依赖层
注释），形态与 EXB 的 XML 时间线/层事件不
同，不能靠既有口径冒充；.cha 是区分该格式
的独立后缀。

## 决策

新增 CHA 展开（与 EXB 同口径）：严格解析
.cha 的转写层级，抽成单个纯文本 .txt 进
typetype-import-cha 缓存，首行
「CHAT CHA 转写 文件名」，逐件带类别标签
渲染：

- @UTF8（可选）/@Begin 头、@End 尾，
  头部字段只认已知 CHAT 头名，正文内只认
  Comment/Bg/Eg/G/New Episode 类注记头；
- @Participants 参与者代码唯一，@ID 代码
  与主层 *XXX 说话人逐项对账，@ID 同代码
  不重复，@Languages 语言代码逐项核对；
- 依赖层 %xxx 必须跟在主层之后、不得悬
  空，续行（行首制表符）并入上一渲染层；
- 时间戳子弹起不晚于止，渲染时去掉；空
  行、未知行形态整份拒绝；至少一条主层
  话语。

只渲染不做媒体播放；未知形态整份拒绝；
不调外部工具。编码走 decode_local_text
单点；文件封顶 64MiB，行/字数封顶同
EXB。

承接面与 EXB 同口径：顶层拖放/粘贴/命令
行/转发、文本对话框过滤器（*.cha 在
*.exb 后）、文件夹成员都认；命令行至多
20 个、坏文件明说退出 2、kind="cha" 标
签「CHA」，usage 同步；压缩包内成员不递
归。过滤器断言串同步更新既有测试文件（计
数见提交信息）。

## 验证

新增 9 则守卫（参与者+依赖层+子弹示例、
最小无 @UTF8、GBK、坏形态整份拒绝、文件
夹位置/坏文件跳过/去重、压缩包内不递归、
命令行接受/坏文件/上限、文本对话框展开与
过滤器、大写后缀）。目标测试、ruff
check/format、ADR 索引/分层/动态执行门禁
与全量测试结果见提交信息。无界面变化（过
滤器后缀除外），无截图。
