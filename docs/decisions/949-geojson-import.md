# ADR-949: GeoJSON/TopoJSON 地理数据 .geojson/.topojson 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand GeoJSON
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .geojson/.topojson 后缀。

## 盘点结论

导入线已认压缩包/电子书/办公/字
幕/邮件/数据库/结构化/平台条目/安装包/
ISO/Cabinet/XAR/7z/ar·cpio/.Z·LZMA/
MDict/StarDict/DSL/dictd/XDXF/TBX/
TEI/DITA/JATS/DocBook/AbiWord/
GraphML/GEDCOM 等，地理标注线认了
KML/KMZ/GPX（ADR-914），唯 GeoJSON
地理数据全路不认——GeoJSON 是地理数
据交换标准格式（FeatureCollection/
Feature 的 properties 载地名与说明、
geometry 载坐标，QGIS、地图平台与开
放数据门户都导出），TopoJSON 是其拓
扑压缩形（Topology 的 objects 图层
同样以 properties 载名称），地名与说
明正是跟打素材，却只能在 GIS 软件里
逐个复制。本轮探针实证 .geojson 与
.topojson 顶层分类均回 []。格式是单
个 JSON 文本文件，有界 JSON 解析抽取
即可展开，不新增依赖。只读本地文
件、不联网（零服务器铁律）。

## 决策

- **认的形**：.geojson/.topojson 单
  文件（后缀大小写两形，判定一律
  name.lower().endswith）。后缀与内
  容形必须相符：.geojson 只认
  FeatureCollection/Feature/几何
  type，.topojson 只认 Topology，
  互冒充整份拒绝（同 KML 根判定）；
  坏 JSON/非对象根整份拒绝，坏要素
  跳过不拖垮整份。
- **正文口径**：集合/拓扑外来成员
  name/title/description 作卷首；
  Feature 的 properties 名称键
  （name/title/label，大小写不敏
  感）先行、说明键（description/
  desc/comment/notes/note/remark/
  remarks/address）随后（HTML 说
  明走网页抽取器、链接地址与图片不
  进，纯文本说明按行保留），其余字
  符串属性按文档序写「名：值」行
  （字符串列表顿号连、嵌套字典按
  「名.子名」有界展开）；名称说明挂
  在 properties 之外的外来成员同认
  且不与 properties 重复。TopoJSON
  图层名作段首、图形 properties 同
  Feature 口径，字符串 id 在无名称
  时作名称（纯数字 id 是编码不
  进）。坐标/arcs/transform/bbox/
  crs、simplestyle 样式键（marker-
  color/stroke/fill 等）、敏感/元数
  据键、数值/布尔属性、纯 URL/UUID
  值不进正文。汉字间折行空格去掉，
  作者空格（汉字与英文间）保留（复
  用 DocBook 清洗单点）。文档序保
  真不去重。只有集合题名/只有坐标
  没有名称说明不认（同 GraphML）。
- **编码**：走本地文本单点
  decode_local_text（BOM/UTF-8/
  GB18030，中文地名数据常见 GBK）；
  JSON 解析走 bounded_json_loads 有
  界单点（深嵌套拒绝）。
- **有界**：entered 同步判定只取封顶
  前部；行 10 万、字数 1600 万、扫
  描 64MiB、对象扫描 40 万全封顶
  （同 GEDCOM 口径）。缓存
  typetype-import-geojson 同口径。
- **全路同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹
  内成员都认；命令行至多 20 个、坏
  文件明说退出 2、usage 同步；压缩
  包内 .geojson 是嵌套容器不递归
  （同 .ged 先例，不进包内成员口
  径）。
- **不认的**：不写回 GeoJSON 文件，
  不跟随 properties 里的外链，不解
  析 .json 改名冒充（.json 已走结构
  化口径 ADR-926），不引入新依赖。

## 验证

新增守卫覆盖集合题名/要素名称说明/
HTML 说明/属性行与标签列表、单
Feature 与外来成员、嵌套属性与敏感
键跳过、TopoJSON 图层与 id 回落、
GeometryCollection 外来名称、大写
后缀与 GBK 回落、后缀形不符与垃圾
文本不认、只有坐标/只有集合名不
认、文件夹位置与坏文件跳过及去
重、包内不递归、行数封顶保前部、
命令行接受/坏文件/封顶/usage、对
话框过滤器与展开、桥接转发、汉字
折行空格与同名保留；测试数据手写
GeoJSON/TopoJSON。目标与相关回
归、ruff、ADR 索引/分层/动态执行
结果见提交信息。本阶段无可见界面
变化（过滤器后缀列表除外），无截
图。
