# ADR-924: 白板文字抽文本导入

<!-- 状态: accepted | 决策日期: 2026-12-22 | 最后验证: 2026-12-22 -->

> 日期：2026-12-22 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增白
> 板展开单点 + cli_args/bridge 承接面。无
> 新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 白板后缀。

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
片内嵌文字/3D 模型内嵌文字与设计稿界面
文字，唯独白板文件本身全路不认——本轮探
针实证 .canvas/.tldr 合法文件顶层分类均
回 []。白板上的文字卡片（头脑风暴/读书笔
记/项目规划）是现成的跟打素材，白板在手
边却只能逐张复制。Obsidian Canvas 与
tldraw 都是 JSON 容器，stdlib 有界 JSON
解析零依赖即可抽，不新增依赖。只读本地文
件、不联网（零服务器铁律）；图片资产数据
从不读入。

## 决策

- **新增白板展开单点**：BOARD_SUFFIXES
  两后缀（.canvas/.tldr）走
  _expand_board，文字抽成单个纯文本
  .txt 落缓存 typetype-import-board
  （7 天自清），kind 恒为 text 进同一分
  组封顶（20）与预览队列，下游零改动。
- **有界读法**：两形都是 JSON 整读封顶
  64MiB，编码走 decode_local_text 本地
  文本单点，JSON 走 bounded_json_loads
  有界单点；抽出文字 1600 万字、条目
  10 万、扫描 100 万封顶（同设计稿口
  径），richText 迭代走不爆栈。
- **各容器口径**：Canvas（只认带 nodes
  列表的根；text 节点 markdown 原文作
  正文同 .md 直拖口径不剥标记、group
  节点 label 作小节行、连线 label 殿后
  作正文；file/link 节点路径与 URL 不
  是白板上写的字，不进正文）；tldraw
  （只认 records 列表或 store 记录表两
  根；page 名作小节行、其下形状含画框
  内形状按记录序进、无页归属形状殿后，
  frame 形状 name 作小节行，其余形状
  props.text 旧形或 props.richText 新
  形——ProseMirror 段落/标题各成一行、
  hardBreak 断行——作正文；asset/
  instance 等非形状记录不进）。
- **正文口径**：分组/页面/画框名作小节
  行，白板文字为正文，多处同文合并去
  重。软件自动名（Group 1/Frame 2/
  Page 1 之类）不作小节行；路径/URL/
  坐标/样式/资产数据从不进正文。只有
  小节行、没有白板文字时回空不冒充，
  普通 JSON 改扩展名（无 nodes/records
  根形状）同样不冒充，坏文件/不存在同
  走空包承接。
- **承接面同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹内成
  员都认；命令行至多 20 个、坏文件明说
  退出 2、usage 同步；压缩包内白板同嵌
  套容器先例不递归。
- **不认的**：.miro/.figjam/.jam 等专有
  云端白板格式（无本地文件口径）、白板
  里图片上的文字（不做 OCR）、file 节
  点指向的笔记正文（不跟随引用读外部
  文件）；不写文字回白板文件。

## 验证

新增守卫覆盖 Canvas 文本/分组/连线标签/
路径 URL 排除、tldraw 页面/画框/text 旧
形/richText 新形/资产排除与 store 快照
形、只有小节行与普通 JSON 改名不冒充、
坏文件回空、大写后缀、文件夹位置与去
重、包内不递归、命令行接受/坏文件/封
顶、对话框过滤器与展开、桥接转发；目标
与相关回归、ruff、ADR 索引/分层/动态执
行、全量分片与基线比对结果见提交信息。
本阶段无可见界面变化（过滤器后缀列表除
外），无截图。
