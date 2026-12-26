# ADR-1035: PRISM 模型 .prism 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> PRISM 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

规则/约束族已认 Notation3 .n3（ADR-1017）、
RIF .rif（ADR-1018）、CLIPS .clp
（ADR-1024）、Drools .drl（ADR-1025）、
Prolog .prolog（ADR-1026）、MiniZinc .mzn
（ADR-1027）、ASP .lp（ADR-1028）、SMT-LIB
.smt2（ADR-1029）、TPTP .tptp
（ADR-1030）、TLA+ .tla（ADR-1031）、Alloy
.als（ADR-1032）、Promela .pml
（ADR-1033）、NuSMV .smv（ADR-1034），唯
PRISM 概率模型检查器的模型 .prism 全路不
认——模型只能改扩展名才进来，且按纯文本收
会把注释原样塞给跟打。格式事实：.prism 是
模型类型（dtmc/ctmc/mdp/pta/pomdp/smg）+
const/formula/label/global 声明、module…
endmodule（变量声明与 [动作] 守卫 -> 概率
: 更新 命令）、rewards…endrewards、
player…endplayer、system…endsystem、
init…endinit，// 与 /* */ 注释。有界构造级
对账，零新依赖，不调 PRISM、不求值。只认专
用扩展名 .prism（.pm 歧义不认）。

## 决策

- **认的形**：.prism 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知构造、声
  明/命令/更新形不符、括号不闭合、没有模型
  类型或没有模块整份拒绝，不按后缀猜。更新
  须是 true 或 (变量' = 表达式) 的合取，撇
  号只许出现在更新左值。同一名字多次出现是
  常态，不查重复声明。
- **正文口径**：各条目逐条折成一行并带中文
  类别标签（模型类型/常量/公式/标签/全局变
  量/模块/变量/命令/奖励/奖励条目/玩家/系
  统/初始）；注释去掉。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  prism 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有规则格式口
  径）。行/字数封顶同 NuSMV 模型（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（掷币模型、公式/全局/系统/初始/
玩家、GBK 编码、坏形拒绝、文件夹位置与去
重、包内不递归、命令行接受/坏文件/封顶、
对话框过滤器与展开、桥接导入地址与大写后
缀）。目标与相关回归、ruff check/format、
ADR 索引/分层/动态执行与全量分片结果见提
交信息。本阶段无可见界面变化（过滤器后缀
除外），无截图。
