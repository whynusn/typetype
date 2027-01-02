# ADR-1056: Petri 网 .pnml 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Petri 网展开 + cli_args/bridge 承接面。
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
（ADR-1052）、VDM-SL .vdmsl
（ADR-1053）、Lustre .lus（ADR-1054）、
UPPAAL .xta（ADR-1055），唯 Petri 网交换
形 .pnml 全路不认——网文件只能改扩展名才
进来，且按纯文本收会把 XML 标签原样塞给跟
打。格式事实：.pnml 根 pnml，net 内
page/place/transition/arc，库所可带
initialMarking、弧可带 inscription，另有
referencePlace/referenceTransition 跨页
引用，graphics/toolspecific 是排版与工具
私有段。有界构造级对账，零新依赖，不调
Petri 网工具、不做可达性分析。只认专用扩
展名 .pnml；未知元素整份拒绝。

## 决策

- **认的形**：.pnml 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  根须 pnml（无命名空间或 PNML 2009 命
  名空间），net 至少一且 id 不重；网内
  page/place/transition/arc/
  referencePlace/referenceTransition
  的 id 须齐全且全网不重；name/
  initialMarking/inscription 须单个
  text 子元素且文字非空，初始标记须非
  负整数；弧 source/target 须指向已
  声明节点且两端一为库所一为变迁
  （Petri 网二部，引用按所指类别算）；
  引用 ref 须指向同类节点；每网至少一
  库所一变迁一弧。未知元素、空名、
  ENTITY 声明整份拒绝；
  graphics/toolspecific 跳过不渲染。
- **正文口径**：首行「Petri 网」，网/
  页/库所/变迁/弧/引用逐条一行并带中
  文类别标签，初始标记与弧铭文随行。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-pnml 缓存进同一文
  本预览队列。命令行至多 20 个、坏文
  件明说退出 2、usage 同步。压缩包内
  成员不递归（同既有形式化格式口
  径）。行/字数封顶同 UPPAAL
  （100000 行 / 16000000 字），文件
  封顶 64MiB，XML 走有界单点（GBK 编
  码声明回落照收）。

## 验证

新增守卫（演示网与全元素、引用/弧类型/命
名空间、GBK 编码、坏形与二部拒绝、文件夹
位置与去重、包内不递归、命令行接受/坏文
件/封顶、对话框过滤器与展开、桥接导入地
址与大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与
全量分片结果见提交信息。本阶段无可见界
面变化（过滤器后缀除外），无截图。
