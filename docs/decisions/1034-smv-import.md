# ADR-1034: NuSMV 模型 .smv 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> NuSMV 展开 + cli_args/bridge 承接面。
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
（ADR-1033），唯 NuSMV/nuXmv 符号模型检查
器的模型 .smv 全路不认——模型只能改扩展名
才进来，且按纯文本收会把注释原样塞给跟打。
格式事实：.smv 是 MODULE 头 + VAR/IVAR/
FROZENVAR 声明、DEFINE、CONSTANTS、
ASSIGN、TRANS/INIT/INVAR、FAIRNESS/
JUSTICE/COMPASSION、SPEC/CTLSPEC/
LTLSPEC/INVARSPEC、COMPUTE、ISA 段，
-- 行注释，case/esac 表达式。有界段级对
账，零新依赖，不调 NuSMV、不求值。只认专
用扩展名 .smv。

## 决策

- **认的形**：.smv 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知段、声
  明/类型/赋值形不符、括号或 case/esac 不
  闭合、没有 MODULE 或模块无段整份拒绝，
  不按后缀猜。单条语句段许省略分号以下一
  段为界（NuSMV 常见写法）。同一名字多次
  出现是常态，不查重复声明。
- **正文口径**：各段条目逐条折成一行并带
  中文类别标签（模块/变量/输入变量/冻结
  变量/定义/常量/赋值/转移/初始/不变式/
  公平/正义/同情/CTL性质/LTL性质/不变式
  性质/计算/继承）；注释去掉。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  smv 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有规则格式口
  径）。行/字数封顶同 Promela 规约（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（互斥模型、子模块/word/数组/
FAIRNESS、GBK 编码、坏形拒绝、文件夹位
置与去重、包内不递归、命令行接受/坏文件/
封顶、对话框过滤器与展开、桥接导入地址与
大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与全
量分片结果见提交信息。本阶段无可见界面变
化（过滤器后缀除外），无截图。
