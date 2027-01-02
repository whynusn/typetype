# ADR-914: .kml/.kmz/.gpx 地理标注抽名称与说明导入

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增地理
> 标注展开单点 + cli_args/bridge 承接面。无
> 新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器
> 加 .kml/.kmz/.gpx。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/字幕/歌词/表
格/邮件/fb2/网页存档/笔记本/大纲/gettext/
文献库/日历名片/标记文本/剧本/MIDI/OFD/
MOBI/XLIFF·TMX/RSS·Atom·RDF 订阅源/.enex
笔记导出/XPS/Anki 卡组/旧版 Office/.msg/
.webarchive/Visio 绘图/draw.io·Excalidraw·
SVG 图表/.dxf CAD 图纸，唯独地理标注
.kml/.kmz/.gpx 全路不认——本轮探针实证合
法三类文件顶层分类均回 []。地标收藏（谷
歌地球导出）与骑行/徒步航点（运动软件导
出）的名称与说明只能逐个点开复制。三者都
是 XML（.kmz 为 zip 打包）文本容器，stdlib
zipfile/ElementTree 零依赖即可抽，不新增
依赖。只读本地文件、不联网抓取（零服务器
铁律）；.fit/.tcx 等运动二进制与厂商扩展不
认、不引入新依赖。

## 决策

- **新增地理标注展开单点**：GEO_SUFFIXES
  三后缀走 _expand_geo，名称与说明抽成单
  个纯文本 .txt 落缓存 typetype-import-geo
  （同 64MiB 封顶/7 天自清），kind 恒为
  text 进同一分组封顶（20）与预览队列，
  下游零改动。
- **只认真标注**：.kml/.kmz 只认 kml 根、
  .gpx 只认 gpx 根，改扩展名的 XML 不冒
  充；.kmz 取 doc.kml 主文档（无则自然序
  首个 .kml 成员），图片等其余成员从不打
  开，加密/超限成员不读。ENTITY 声明拒
  绝、GBK 编码声明回落同大纲 XML 单点。
- **KML 按文件序**：Document/Folder 名称
  与说明作段首、其下无可见要素不留孤标
  题；Placemark 与三类 Overlay、Network-
  Link 取名称/地址/电话/说明（HTML 说明
  走网页抽取器、链接地址与图片不进；纯文
  本说明按行保留），snippet 是说明的预览
  摘要、无说明时才进免重复；ExtendedData
  属性写「名：值」行。visibility=0 的容
  器与要素整棵不进（文件夹折叠 open=0
  照进）；样式模板（含气球模板文字）/视
  角/区域/时间/巡游/几何坐标不进；
  NetworkLink 只进本地名称与说明，href
  从不抓取。
- **GPX 按文件序**：metadata 名称与说明作
  段首；wpt、rte（后跟 rtept）、trk（后跟
  各 trkseg 的 trkpt）取 name/cmt/desc 与
  link 文字标签，无文字的轨迹点不进、坐
  标串不冒充正文；高程/时间/符号/类型/
  来源与 extensions 厂商扩展不进。
- **封顶与承接面**：带文字要素 10 万/抽
  出文字 1600 万字符封顶（同 CAD 图纸口
  径，超限只取前部）；只有容器标题/
  metadata、要素只有坐标的回 []。顶层四
  路（拖放/粘贴/命令行/转发）+ 文本对话
  框过滤器 + 文件夹成员全认，命令行至多
  20 个、坏文件明说退出 2、usage 同步；
  包内嵌套不递归（zip 里的 .kml 不展开，
  同其余格式）。

## 验证

- 新增 16 则守卫（KML 容器段首与地标文
  件序、HTML 说明与地址与 ExtendedData
  属性、snippet 无说明才进、隐藏整棵与样
  式模板不进与 NetworkLink 不抓取、KMZ
  主文档优先与无主文档取首个、GPX 元数
  据与航点路线轨迹、要素数封顶、改名
  XML/只有标题/只有坐标/只有元数据/根
  不对账/坏 KMZ/空 KMZ/不存在回空、大写
  后缀、文件夹成员位置与坏文件跳过、文件
  夹+同文件去重、包内不递归、命令行接
  受/坏文件/封顶、对话框过滤器与展开、
  桥接转发）。
- 目标+相关回归、ruff check/format 全仓、
  ADR 索引/分层/动态执行、全量分片与
  ui_probe 结果见提交信息。本阶段无可见界
  面变化，无截图。
