# ADR-950: OSM 地图数据 .osm 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand OSM
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .osm 后缀。

## 盘点结论

导入线已认压缩包/电子书/办公/字
幕/邮件/数据库/结构化/平台条目/安装包/
ISO/Cabinet/XAR/7z/ar·cpio/.Z·LZMA/
MDict/StarDict/DSL/dictd/XDXF/TBX/
TEI/DITA/JATS/DocBook/AbiWord/
GraphML/GEDCOM/GeoJSON 等，地理线认了
KML/KMZ/GPX（ADR-914）与 GeoJSON/
TopoJSON（ADR-949），唯 OSM 地图数据
全路不认——.osm 是 OpenStreetMap 地图
数据交换格式（node/way/relation 三类
要素以 tag 键值对载地名与说明、lat/lon
与 nd/member 载几何引用，JOSM、iD 与
Overpass 都导出），地名与说明正是跟打
素材，却只能在地图编辑器里逐个复制。
本轮探针实证 .osm 顶层分类回 []。格式
是单个 XML 文本文件，XML 解析抽取即可
展开，不新增依赖。只读本地文件、不联
网（零服务器铁律）。

## 决策

- **认的形**：.osm 单文件（后缀大小
  写两形，判定一律
  name.lower().endswith）。只认
  osm/osmChange 根，改扩展名的 XML
  整份拒绝（同 KML 根判定）；坏 XML
  整份拒绝，ENTITY 声明拒绝防实体膨
  胀；osmChange 只取 create/modify，
  delete 子树与 visible=false/
  action=delete 要素不进。
- **正文口径**：要素按文档序；同一要
  素内 name 先行、其余名称键
  （official_name/alt_name/
  short_name/loc_name/old_name/
  int_name/nat_name/reg_name 与
  name:* 各语言名）随后、说明键
  （description/description:*/
  note/inscription/comment）再后
  （HTML 说明走网页抽取器、链接地址
  与图片不进，纯文本说明按行保留），
  其余人读标签按文档序写「键：值」
  行——含汉字/假名/谚文的值、人读键
  （operator/brand/cuisine/
  religion/denomination/
  artist_name/architect/
  manufacturer/network/from/to/
  via/destination 与 addr:* 除邮编
  与国家码）的值、含空格的字母值进；
  同一要素内同名不重复，跨要素同名保
  留。坐标（lat/lon/bounds）、引用
  （nd/member/role）、分类代码值
  （amenity=cafe、highway=primary
  一类单英文词）、机器/编辑元数据键
  （source*/created_by/import*/
  ref*/wikidata/wikipedia*/
  website/url/contact:*/phone/
  email/image/mapillary/
  check_date*/survey*/fixme*/
  todo*/opening_hours）、敏感键、
  纯 URL/UUID 值、changeset/note
  编辑元数据不进正文。汉字间折行空格
  去掉，作者空格（汉字与英文间）保留
  （复用 DocBook 清洗单点）。只有坐
  标与分类代码没有名称说明不认（同
  GeoJSON）。
- **编码**：XML 解析走大纲 XML 单点
  _parse_outline_xml（ENTITY 拒绝、
  GBK 编码声明回落按声明解）。
- **有界**：entered 同步判定只取封顶
  前部；行 10 万、字数 1600 万、扫
  描 64MiB、要素扫描 40 万全封顶
  （同 GeoJSON 口径）。缓存
  typetype-import-osm 同口径。
- **全路同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹
  内成员都认；命令行至多 20 个、坏
  文件明说退出 2、usage 同步；压缩
  包内 .osm 是嵌套容器不递归（同
  .geojson 先例，不进包内成员口
  径）。
- **不认的**：不写回 OSM 文件，不跟
  随标签里的外链，不解析 .xml 改名
  冒充（.xml 已走结构化口径
  ADR-926），.osm.bz2/.pbf 二进制
  形不认，不引入新依赖。

## 验证

新增守卫覆盖三类要素名称说明与人读
标签、名称变体与说明备注、人读标签
保留与分类代码元数据跳过、osmChange
只取 create/modify、不可见与待删要
素跳过、大写后缀与 GBK 回落、根不符
与垃圾文本及 ENTITY 不认、只有坐标
分类不认、文件夹位置与坏文件跳过及
去重、包内不递归、行数封顶保前部、
命令行接受/坏文件/封顶/usage、对
话框过滤器与展开、桥接转发、汉字折
行空格与同名保留；测试数据手写 OSM。
目标与相关回归、ruff、ADR 索引/分
层/动态执行结果见提交信息。本阶段无
可见界面变化（过滤器后缀列表除
外），无截图。
