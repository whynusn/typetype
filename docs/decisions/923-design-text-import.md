# ADR-923: 设计稿界面文字抽文本导入

<!-- 状态: accepted | 决策日期: 2026-12-22 | 最后验证: 2026-12-22 -->

> 日期：2026-12-22 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增设
> 计稿展开单点 + cli_args/bridge 承接面。无
> 新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 设计稿后缀。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/外挂字幕/歌
词/表格/邮件/fb2/网页存档/笔记本/大纲/
gettext/文献库/日历名片/标记文本/剧本/
MIDI/OFD/MOBI/XLIFF·TMX/RSS·Atom·RDF
订阅源/.enex 笔记导出/XPS/Anki 卡组/旧
版 Office/.msg/.webarchive/Visio 绘图/
draw.io·Excalidraw·SVG 图表/.dxf CAD 图
纸/.kml·.kmz·.gpx 地理标注/.m3u·.m3u8·
.pls·.cue·.xspf·.asx 播放列表/.musicxml·
.mxl·.mscz·.mscx 乐谱/.resx·.strings·
.arb·.ftl·.mo 本地化翻译/.ps·.eps·.epsf
PostScript/音频内嵌歌词/视频内嵌字幕/图
片内嵌文字与 3D 模型内嵌文字，唯独设计稿
文件本身全路不认——本轮探针实证 .sketch/
.xd/.bmml 合法文件顶层分类均回 []。设计
稿里的界面文案（按钮/标题/说明）是现成的
跟打素材，设计稿在手边却只能在设计软件里
逐条复制。Sketch/XD 是 zip 容器装 JSON
图层树、Balsamiq .bmml 是 XML 线框图，
stdlib 手写有界解析零依赖即可抽，不新增
依赖。只读本地文件、不联网（零服务器铁
律）；图片/预览成员从不读入。

## 决策

- **新增设计稿展开单点**：DESIGN_SUFFIXES
  三后缀（.sketch/.xd/.bmml）走
  _expand_design，文字抽成单个纯文本
  .txt 落缓存 typetype-import-design
  （7 天自清），kind 恒为 text 进同一分
  组封顶（20）与预览队列，下游零改动。
- **有界读法**：Sketch/XD 是 zip 容器，
  页面/画板 JSON 成员合计封顶 64MiB
  （声明+流式双封顶同电子书口径），
  images/previews 等成员从不读；.bmml
  整读封顶 64MiB。抽出文字 1600 万字、
  条目 10 万、扫描 100 万封顶，图层树
  迭代前序走（深嵌套不爆栈），JSON 走
  bounded_json_loads 有界单点。
- **各容器口径**：Sketch（页面序按
  document.json 的 pages 引用，缺失回
  落 pages/*.json 自然序；page/
  artboard/symbolMaster 名作小节行，
  text 图层 attributedString.string 与
  symbolInstance 文字覆盖作正文）；XD
  （artwork/*/graphics/
  graphicContent.agc 自然序、resources
  组件库殿后去重；artboard 名作小节行，
  text 节点 rawText 作正文）；Balsamiq
  （controlProperties 的 text/label 作
  正文，%0A 形百分号编码命中才解、字面
  % 不动；带 DOCTYPE 拒绝，防实体膨胀
  同办公文档口径）。
- **正文口径**：页面/画板名作小节行，界
  面文字为正文，多处同文合并去重。软件
  自动名（Page 1/Artboard 2/Symbols
  之类）不作小节行；图层名（Rectangle
  12 之类自动名与人工命名一律）、样式/
  坐标/字体名从不进正文——图层名不是界
  面上看得见的文字。隐藏图层/节点整棵
  跳过。只有小节行、没有界面文字时回空
  不冒充，坏文件/不存在同走空包承接。
- **承接面同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹内成
  员都认；命令行至多 20 个、坏文件明说
  退出 2、usage 同步；压缩包内设计稿同
  嵌套容器先例不递归。
- **不认的**：.fig（Figma 专有二进制）、
  .ai/.indd（Adobe 专有/版式二进制）、
  .bmpr（Balsamiq 数据库形）、设计稿里
  图片上的文字（不做 OCR）；不写文字回
  设计稿文件。

## 验证

新增守卫覆盖 Sketch 页面/画板/文字图层/
覆盖/隐藏图层/自动名排除、页面序回落与
去重、XD 画板/组件库/隐藏节点、Balsamiq
控件文字与百分号口径、只有小节行与坏文
件回空、大写后缀、文件夹位置与去重、包
内不递归、命令行接受/坏文件/封顶、对话
框过滤器与展开、桥接转发；目标与相关回
归、ruff、ADR 索引/分层/动态执行、全量
分片与基线比对结果见提交信息。本阶段无
可见界面变化（过滤器后缀列表除外），无
截图。
