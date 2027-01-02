# ADR-1181: TOP .top/.itp 导入

> 日期：2027-01-02 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> TOP 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多两个后缀。

## 盘点结论

结构族已认至 PRMTOP
（ADR-1180），唯
GROMACS 拓扑形
.top/.itp 全路不认：
拖放/粘贴/命令行/转
发、文本对话框、文
件夹成员都不收。TOP
以 [ section ] 分节
组织，; 为注释，
#include/#define/
#ifdef 等预处理行穿
插其间，本轮取
.top/.itp。

## 决策

新增 TOP 展开（与
PRMTOP 同口径）：严
格解析 .top/.itp 的
拓扑记录，抽成单个
纯文本 .txt 进
typetype-import-top
缓存，首行「TOP 拓
扑 文件名」，逐节渲
染包含/默认参数/力
场类型/分子类型/原
子/键/对/角/二面角/
位置约束/体系/分子
组成等行：

- 节名合法，未知节整
  份拒绝；defaults 与
  力场节（atomtypes/
  bondtypes/
  constrainttypes/
  angletypes/
  dihedraltypes/
  cmaptypes/pairtypes/
  nonbond_params）为
  单例且须在分子类型
  之前，条目不重复；
- moleculetype 可多
  个、名称不重复，每
  个分子类型必须有
  atoms 且 atoms 为
  其首个子节；分子内
  子节（bonds/pairs/
  angles/dihedrals/
  exclusions/
  constraints/
  settles/
  virtual_sites*/
  position_restraints）
  按 GROMACS 语义可
  重复出现并合并，但
  条目（无向/反向等
  价形）不重复，条件
  分支互斥的条目不算
  重复；
- atoms 编号从 1 连
  续，残基号为正且不
  递减、同残基号同残
  基名、同残基内原子
  名不重复，电荷有限、
  质量非负，B 态三字
  段同口径对账；
- bonds/pairs/angles/
  dihedrals/constraints
  等索引在原子范围内、
  同条不重复，函数号
  为正，参数有限、字
  段数与节形态对账；
  defaults、atomtypes
  （7/8 字段两形）、
  cmaptypes 网格计数
  逐项对账；
- system 与 molecules
  成对出现且在末尾，
  molecules 数目为正、
  名称不重复，引用已
  定义的 moleculetype；
  文件含 #include 时
  未在本文件定义的名
  称按外部定义如实标
  注（定义在被包含文
  件里），无 #include
  时未定义引用整份拒
  绝；
- #include 只记录不跟
  随：不递归、不读包
  外路径，渲染时如实
  列出「未跟随读取」；
  #define 记录，
  #ifdef/#ifndef/
  #else/#endif 配平
  校验，未知预处理指
  令整份拒绝；
- 只渲染文本不做力场
  计算：力常数等参数
  随条目原样列出，不
  求值、不补全缺省参
  数。

## 承接面

- 顶层四路（拖放/粘
  贴/命令行/转发）+
  文本对话框过滤器
  （*.top *.itp 在
  *.parm7 后）+ 文件
  夹成员全认；压缩包
  内成员不递归。
- 命令行至多 20 个，
  坏文件明说退出 2，
  kind="top" 标签
  「TOP」，usage 同步
  一行。
- 编码走
  decode_local_text 单
  点（含 GBK）；文件封
  顶 64MiB，行/字数封
  顶同 PRMTOP；不调外
  部工具。

## 验证

新增守卫覆盖演示拓
扑逐行渲染、力场
.itp 各节、GBK、
#include 不跟随、坏
形拒绝矩阵（未知/
重复节、编号不连
续、索引越界/重复、
非有限数、molecules
未定义引用、预处理
不配平等）、文件夹
位置与去重、包内不
递归、命令行接受/
坏文件/封顶、对话
框过滤器与展开、大
写后缀。全量测试与
基线比对、ruff、ADR
索引/分层门禁见提
交信息。
