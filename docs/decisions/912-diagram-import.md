# ADR-912: .drawio/.dio/.excalidraw/.svg/.svgz 图表抽标签文字导入

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增图表
> 展开单点 + cli_args/bridge 承接面。无新界
> 面文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .drawio/.dio/.excalidraw/.svg/.svgz。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/字幕/歌词/表
格/邮件/fb2/网页存档/笔记本/大纲/gettext/
文献库/日历名片/标记文本/剧本/MIDI/OFD/
MOBI/XLIFF·TMX/RSS·Atom·RDF 订阅源/.enex
笔记导出/XPS/Anki 卡组/旧版 Office/.msg/
.webarchive/Visio 绘图，唯独 draw.io
（.drawio/.dio）、Excalidraw（.excalidraw）
与 SVG 矢量图（.svg/.svgz）全路不认——本
轮探针实证合法三类文件顶层分类均回 []。
流程图/白板/插图里的标签只能先在原工具打
开逐个形状复制。三类都是文本容器（mxfile
XML/JSON 元素表/SVG XML），stdlib 手写有
界解析零依赖即可抽，不新增依赖；只读本地
文件、不联网抓取（零服务器铁律）。

## 决策

- **新增图表展开单点**：DIAGRAM_SUFFIXES
  五后缀同走 _expand_diagram，标签文字抽成
  单个纯文本 .txt 落缓存
  typetype-import-diagram（同 64MiB 封顶/7
  天自清），kind 恒为 text 进同一分组封顶
  （20）与预览队列，下游零改动。
- **draw.io 只认真图**：入口只认 mxfile 根
  （diagram 页）或裸 mxGraphModel 根，改扩
  展名的普通 XML 不冒充。页内容未压缩形取
  mxGraphModel 子元素，压缩形按
  base64(raw deflate(url 编码 XML)) 有界
  解（解出量封顶 64MiB）。mxCell 的 value
  是标签（顶点与连线同口径，HTML 片段复用
  网页抽取器分行），object/UserObject 包
  裹时 label 属性是标签、与 value 不同时随
  后；%name% 占位符是属性引用不进。隐藏
  层/隐藏形状（visible=0）连同子孙整棵不
  进；样式/几何/链接/自定义属性不进。页名
  作段首（多页必带、单页默认名 Page-1/页-1
  不带，同 Visio），只有页名没有标签回空。
- **Excalidraw 只认元素表**：入口只认
  type=excalidraw + elements 列表，普通
  JSON 不冒充。文字元素按元素序取 text
  （容器标签也是独立文字元素，照进；空时
  回落 originalText），frame 名是可见标
  题照进；已删元素（isDeleted）不进，图
  片/文件数据与样式不读。只有 frame 名没
  有文字回空。JSON 解析走 bounded_json_
  loads 有界单点、编码走 decode_local_
  text。
- **SVG 只认 svg 根**：根级 title/desc 作
  首行（与正文首行重复去重），text 元素按
  文档序逐行进（tspan 带 x/y/dy 定位是新
  行、行内 tspan 拼接），foreignObject 的
  HTML 文字照进；defs/script/style/
  metadata 与隐藏子树（display/visibility）
  整棵不进，图片/链接地址不读。.svgz 先有
  界 gzip 解（解出量封顶 64MiB）。只有标
  题/说明没有文字回空。ENTITY 声明拒绝、
  GBK 编码声明回落同大纲单点。
- **封顶与承接面**：页 2000/元素 10 万/行
  10 万/抽出文字 1600 万字符封顶（同 Visio
  口径，超限只取前部）。顶层四路（拖放/粘
  贴/命令行/转发）+ 文本对话框过滤器 + 文
  件夹成员全认，命令行至多 20 个、坏文件明
  说退出 2、usage 同步；包内嵌套不递归
  （zip 里的 .drawio 不展开，同其余格式）。

## 验证

- 新增 16 则守卫（draw.io HTML 标签/连线/
  object 标签/占位符、多页页名与单页命名
  页、压缩页与裸模型、隐藏层与隐藏形状、
  Excalidraw 文字/frame/已删/图片不进、
  SVG 标题说明/text 分行/隐藏与脚本样式
  不进、svgz 与 foreignObject、元素数封
  顶、改名 XML/只有页名/坏压缩/普通 JSON/
  只有 frame/只有标题/ENTITY/截断 svgz/
  不存在回空、五后缀与大写后缀、文件夹成
  员位置与坏文件跳过、文件夹+同文件去重、
  包内不递归、命令行接受/坏文件/封顶、对
  话框过滤器与展开、桥接转发）。
- 目标+相关回归、ruff check/format 全仓、
  ADR 索引/分层/动态执行、全量分片与
  ui_probe 结果见提交信息。本阶段无可见界
  面变化，无截图。
