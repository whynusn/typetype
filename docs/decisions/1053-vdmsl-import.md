# ADR-1053: VDM-SL 规约 .vdmsl 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> VDM-SL 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

形式化族已认 SMT-LIB .smt2（ADR-1029）、
TPTP .tptp（ADR-1030）、TLA+ .tla
（ADR-1031）、Alloy .als（ADR-1032）、
Promela .pml（ADR-1033）、NuSMV .smv
（ADR-1034）、PRISM .prism（ADR-1035）、
mCRL2 .mcrl2（ADR-1036）、CSP .csp
（ADR-1037）、Lean .lean（ADR-1038）、Coq
.v（ADR-1039）、Isabelle .thy
（ADR-1040）、Agda .agda（ADR-1041）、
Idris .idr（ADR-1042）、Dafny .dfy
（ADR-1043）、F* .fst（ADR-1044）、ATS
.dats（ADR-1045）、PVS .pvs
（ADR-1046）、Boogie .bpl（ADR-1047）、
Viper .vpr（ADR-1048）、Why3 .mlw
（ADR-1049）、Maude .maude（ADR-1050）、
K .k（ADR-1051）、B 机器 .mch
（ADR-1052），唯 VDM-SL 规约 .vdmsl 全
路不认——规约文件只能改扩展名才进来，且
按纯文本收会把注释原样塞给跟打。格式事
实：.vdmsl 可选 module Name 头与 end
Name 收尾（扁平规约无头尾），其间是
types/state/values/functions/
operations 定义节（可重复、顺序不限，
state 至多一节且以 end 闭合）；-- 行注
释与 /* */ 块注释，字符串字面量是原文
载体。有界构造级对账，零新依赖，不调
VDM 工具、不验证。只认专用扩展名
.vdmsl；module 的 imports/exports 接
口与 VDM++ 的 class/traces 不是本口
径，明确不认，未知顶层同样整份拒绝。

## 决策

- **认的形**：.vdmsl 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  module 头须 module 标识符、末行须
  end 同名；扁平规约首行须是定义节关
  键字。定义节与基准同缩进、行首关键
  字切分，节体可同行起头、续行折一
  行。节体非空；types/values 逐
  分号段非空且 values 每段须有单个
  =，functions/operations 须有 ==
  或 is not yet specified，state 须
  Name of + 字段冒号、inv 在 init
  之前且两者体非空、end 闭合。没有
  定义节整份拒绝。括号 ()/[]/{} 配
  平，字符串内不认注释。
- **正文口径**：首行「VDM-SL 规约」，模
  块头尾与各定义节逐条折成一行并带中
  文类别标签（模块/类型/状态/值/函
  数/操作）；注释去掉，字符串字面量
  原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-vdmsl 缓存进同一文
  本预览队列。命令行至多 20 个、坏文
  件明说退出 2、usage 同步。压缩包内
  成员不递归（同既有形式化格式口
  径）。行/字数封顶同 B 机器（100000
  行 / 16000000 字），文件封顶
  64MiB，编码走 decode_local_text
  （GBK 照收）。

## 验证

新增守卫（演示模块与全定义节、扁平规约/
注释/字符串、重复节与未指定体、GBK 编
码、坏形拒绝、文件夹位置与去重、包内不
递归、命令行接受/坏文件/封顶、对话框过
滤器与展开、桥接导入地址与大写后缀）。目
标与相关回归、ruff check/format、ADR
索引/分层/动态执行与全量分片结果见提交
信息。本阶段无可见界面变化（过滤器后缀
除外），无截图。
