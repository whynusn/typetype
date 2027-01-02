# ADR-966: GEXF 图 .gexf 导入

> 日期：2026-12-24 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> GEXF 图展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话
> 框过滤器加一个后缀。

## 盘点结论

图数据侧已认 GraphML（ADR-947），唯
Gephi 的 GEXF .gexf 全路不认——节点
与边标签只能在 Gephi 里逐个复制。本
轮探针实证合法 .gexf 顶层分类回 []。
格式事实：.gexf 是 XML 图交换形（根
gexf 带命名空间、meta 存说明等元数
据、graph 内 nodes/edges 靠 id 互指，
文字在 node/edge 的 @label 与
attributes 声明的 attvalues，边方向
由 graph 的 defaultedgetype 与边
@type 给出）。XML 解析零依赖，不新增
依赖。只读本地文件、不联网（零服务器
铁律）。

## 决策

- **认的形**：.gexf 后缀（大小写两
  形，判定一律 name.lower()-
  .endswith）。根须是 gexf 且带
  graph，后缀与内容形不符整份拒绝，
  不按后缀猜容器。
- **正文口径**：meta 说明居首、节点
  标签逐行（嵌套 nodes 同走，@label
  缺失退题为 label/name/title/text
  的文本型 attvalue 且不重复出行），
  边按方向拼关系行——有向箭头、无
  向横线、双向双箭头，边标签缀后；
  端点无标签时只出边标签。
  attributes 声明的文本型
  （string/liststring/anyURI）
  attvalues 作「题：值」行随节点/
  边，liststring 以顿号连。同文节
  点是正文不去重。
- **不进正文**：数值/布尔/日期型属
  性、未声明的 attvalue、属性
  default（模式而非正文）、颜色/坐
  标/viz/权重/spells/creator/
  keywords 不进正文。
- **读不出即不认**：坏文件、根形不
  符、无 graph、只有说明与数值属性
  （没有节点与边文字）一律回空走既
  有空包承接面。
- **有界**：文件封顶 64MiB、带
  ENTITY 的拒绝（同大纲口径）；行/
  字数封顶同 GraphML，抽单个 .txt
  进 typetype-import-gexf 缓存。
- **全路同口径**：顶层拖放/粘贴/命
  令行/转发、文本对话框过滤器、文
  件夹内成员都认；命令行至多 20 个、
  坏文件明说退出 2、usage 同步；压缩
  包内成员是嵌套容器不递归（同
  .cxl 先例）。
- **不认的**：不写回图，不读动态图
  时间片正文，不引入新依赖。

## 验证

新增守卫覆盖说明/节点/边/文本型属
性与非正文排除、大写后缀、双向与缺
省无向、@label 缺失退 attvalue 与嵌
套节点、端点无标签保边标签、垃圾/根
形不符/无 graph/空文件不认、只有说
明与数值属性不认、文件夹位置与坏文
件跳过及去重、包内不递归、命令行接
受/坏包/封顶/usage、对话框过滤器与
展开、桥接转发；测试数据手写同形结
构（含命名空间/viz/属性声明）。目标
与相关回归、ruff、ADR 索引/分层/动
态执行结果见提交信息。本阶段无可见
界面变化（过滤器后缀列表除外），无
截图。
