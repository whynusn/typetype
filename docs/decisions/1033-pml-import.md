# ADR-1033: Promela 规约 .pml 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Promela 展开 + cli_args/bridge 承接面。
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
.als（ADR-1032），唯 SPIN 模型检查器的
Promela 规约 .pml 全路不认——规约只能改扩
展名才进来，且按纯文本收会把注释原样塞给
跟打。格式事实：.pml 是 mtype/typedef/
chan/变量声明、proctype/init/never/ltl/
inline 单元与 #define 预处理行，/* */ 与
// 注释，printf 等处有字符串字面量。有界
单元级对账，零新依赖，不调 SPIN、不展开
宏、不跟 #include 读外部文件。只认专用扩
展名 .pml。

## 决策

- **认的形**：.pml 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知顶层单
  元、声明形不符、参数/字段/成员对账不
  过、括号/注释/字符串不闭合、含 #include
  等非 define/undef 预处理行、没有任何
  proctype/init/never/ltl/inline 整份拒
  绝，不按后缀猜。同一名字多次出现是常
  态，不查重复声明。
- **正文口径**：各顶层单元逐条折成一行并带
  中文类别标签（定义/消息类型/类型定义/
  通道/声明/进程/初始进程/永不/时序性
  质/内联）；注释去掉，字符串原文保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  pml 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有规则格式口
  径）。行/字数封顶同 Alloy 规约（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（发送者规约、typedef/ltl/inline/
#define/printf 字符串、GBK 编码、坏形拒
绝、文件夹位置与去重、包内不递归、命令行
接受/坏文件/封顶、对话框过滤器与展开、桥
接导入地址与大写后缀）。目标与相关回归、
ruff check/format、ADR 索引/分层/动态执行
与全量分片结果见提交信息。本阶段无可见界
面变化（过滤器后缀除外），无截图。
