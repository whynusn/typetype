# ADR-975: UCINET DL 图 .dl 导入

> 日期：2026-12-24 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> UCINET DL 图展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话
> 框过滤器加一个后缀。

## 盘点结论

图数据侧已认 GraphML（ADR-947）、
GEXF（ADR-966）、XGMML（ADR-967）、
TGF（ADR-968）、Graphviz .gv
（ADR-969）、Pajek .net（ADR-970）、
SIF .sif（ADR-971）、LEDA
.gw/.lgr（ADR-972）、Tulip .tlp
（ADR-973）与 GUESS .gdf
（ADR-974），唯 UCINET 的 .dl 全路
不认——标签只能在 UCINET 里逐个复
制。本轮探针实证合法 .dl 顶层分类
回 []。格式事实（UCINET DL 语言
页）：Data Language 纯文本，dl 开
头声明维度（n 方阵或 nr/nc 矩形、
nm 多矩阵）、布局 format
（fullmatrix 默认、edgelist1/2、
nodelist1/2、upperhalf/lowerhalf）
与标签（labels/row labels/column
labels/matrix labels，逗号/空白/
等号分隔；或 labels embedded 把标
签埋进数据），data: 之后是矩阵值
或边/节点表，数值只是关系强弱、
文字全在标签里；多矩阵以 | / !
分隔。纯文本解析零依赖，不新增依
赖。只读本地文件、不联网（零服务
器铁律）。

## 决策

- **认的形**：.dl 后缀（大小写两
  形，判定一律 name.lower()-
  .endswith）。没有 dl/data:、维
  度缺失或互相矛盾、未知布局/头
  声明、标签数与维度对不上、标
  签重名、编号越界、埋入标签不
  在标签表、矩阵数值个数对不
  上——形不符整份拒绝，不按后缀
  猜。外部 datafile 不读（只读本
  地单文件），edgearray 等未列布
  局不认。
- **正文口径**：节点标签逐行出
  （矩形二模先行标签后列标签；
  埋入标签只作目标出现的节点也
  进节点行），非零关系拼箭头行
  （值为 0 的关系不存在不拼；
  upperhalf/lowerhalf 对称矩阵拼
  无向线；diagonal=absent 逐行省
  对角），多矩阵有 matrix labels
  时作标题行随各自关系。数值强
  弱不进正文。
- **读不出即不认**：坏文件、形不
  符、没有标签也没埋标签的纯数
  字图（没有节点文字）一律回空
  走既有空包承接面。
- **有界**：文件封顶 64MiB，编码
  走本地文本单点（BOM/UTF-8/
  GB18030，中文图常见 GBK）；行/
  字数封顶，抽单个 .txt 进
  typetype-import-dl 缓存。
- **全路同口径**：顶层拖放/粘贴/命
  令行/转发、文本对话框过滤器、文
  件夹内成员都认；命令行至多 20
  个、坏文件明说退出 2、usage 同
  步；压缩包内成员是嵌套容器不递
  归（同 .gdf 先例）。
- **不认的**：不写回图，关系数值/
  布局不进正文，不引入新依赖。

## 验证

新增守卫覆盖 edgelist1 标签与零值
关系跳过、fullmatrix 埋入标签与大
写后缀、nodelist1 埋入标签目标节
点保留、二模 nodelist2 行列埋入、
多矩阵标题行、diagonal=absent 与
upperhalf、GBK 编码、缺 dl/data:/
未知布局/标签数/编号越界/埋入标
签不在表/数值个数/纯数字无标签/
重名/datafile 不认、文件夹位置与
坏文件跳过及去重、包内不递归、命
令行接受/坏包/封顶/usage、对话框
过滤器与展开、桥接转发；测试数据
手写同形结构。目标与相关回归、
ruff、ADR 索引/分层/动态执行结果
见提交信息。本阶段无可见界面变化
（过滤器后缀列表除外），无截图。
