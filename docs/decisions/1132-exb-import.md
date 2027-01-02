# ADR-1132: EXB .exb 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> EXB 展开 + cli_args/bridge 承接面。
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
（ADR-1130）与 EAF .eaf（ADR-1131），唯
EXMARaLDA 基础转写 .exb 全路不认：拖放/
粘贴/命令行/转发、文本对话框、文件夹成员
都不收。EXB 是 EXMARaLDA 的基础转写格式
（XML：说话人表 + 共同时间线 + 层事件），
形态与 EAF 的时间槽/引用层不同，不能靠既
有口径冒充；.exb 是区分该格式的独立后
缀。

## 决策

新增 EXB 展开（与 EAF 同口径）：严格解析
.exb 的转写层级，抽成单个纯文本 .txt 进
typetype-import-exb 缓存，首行
「EXMARaLDA EXB 标注 文件名」，逐件带类
别标签渲染：

- basic-transcription 根、head 头
  （meta-information 元信息 /
  speakertable 说话人表）、basic-body
  体（common-timeline 时间线 + tier
  层）按序对账，未知子元素整份拒绝；
- 说话人/时间点/层 id 唯一，时间值有限非
  负且不倒退（无值时间点按 id 渲染）；
- 层 type 只认 t/d/a/l/u，层说话人引用逐
  项核对；事件起止引用逐项核对且起不晚于
  止（按时间线顺序）；
- 空事件跳过但结构照验，至少一条非空事
  件；ENTITY 声明拒绝防实体膨胀。

只渲染不做媒体播放；未知形态整份拒绝；
不调外部工具。编码走 decode_local_text
单点、XML 声明剥掉再解析；文件封顶
64MiB，行/字数封顶同 EAF。

承接面与 EAF 同口径：顶层拖放/粘贴/命令
行/转发、文本对话框过滤器（*.exb 在
*.eaf 后）、文件夹成员都认；命令行至多
20 个、坏文件明说退出 2、kind="exb" 标
签「EXB」，usage 同步；压缩包内成员不递
归。过滤器断言串同步更新既有测试文件（计
数见提交信息）。

## 验证

新增 9 则守卫（说话人层+注释层示例、最小
无值时间点、GBK、坏形态整份拒绝、文件夹
位置/坏文件跳过/去重、压缩包内不递归、命
令行接受/坏文件/上限、文本对话框展开与过
滤器、大写后缀）。目标测试、ruff
check/format、ADR 索引/分层/动态执行门禁
与全量测试结果见提交信息。无界面变化（过
滤器后缀除外），无截图。
