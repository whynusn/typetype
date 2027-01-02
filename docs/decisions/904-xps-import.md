# ADR-904: .xps/.oxps XPS 版式文档抽正文导入

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增 XPS
> 展开单点 + cli_args/bridge 承接面。无新界
> 面文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加 XPS
> 后缀。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/字幕/歌词/表
格/邮件/fb2/网页存档/笔记本/大纲/gettext/
文献库/日历名片/标记文本/剧本/MIDI/OFD/
MOBI/XLIFF·TMX/RSS·Atom·RDF 订阅源/.enex
笔记导出，唯独 Windows「Microsoft XPS
Document Writer」打印存档的 .xps/.oxps 全路
不认——本轮探针实证合法 .xps 顶层分类回
[]。版式文档装的是现成逐页文字（与 OFD 同
类），改扩展名当 zip 会把 XML 与字体部件一
起打。stdlib zipfile/ElementTree 零依赖即
可抽，不新增依赖；只读本地文件。

## 决策

- **新增展开单点**：XPS_SUFFIXES =
  .xps/.oxps，标题/作者+逐页正文抽成单个
  纯文本 .txt 落缓存 typetype-import-xps
  （同 64MiB 封顶/7 天自清），kind 恒为
  text 进同一分组封顶（20）与预览队列，
  下游零改动。
- **入口对账**：只认 .fdseq（根
  FixedDocumentSequence 的
  DocumentReference 指 .fdoc，.fdoc 的
  PageContent 指 .fpage 页序）；无 .fdseq
  时回落包内 .fdoc 自然序。改扩展名的普
  通 zip、无文档部件不冒充；内部引用越
  出包根拒绝（同 OFD 口径）。
- **只抽标题/作者与正文**：docProps/
  core.xml 只取 title/creator 作首行（与
  正文首行重复去重），其余元数据/大纲/
  签名/附件不进；只有标题没有正文回 []
  （同只有书名的电子书）。页间空一行，
  多文档按序拼接，重复行保留不去重。
- **版面拼行同 OFD**：Glyphs 的
  UnicodeString 给文字、OriginX/OriginY
  给基线位置、FontRenderingEmSize 给字
  号；片段按 y 再 x 排序，同行（y 差在半
  个字号内）按 x 拼行：大间隔（表格列）
  以制表符连、词间间隔补空格、中文片段
  直接相连；段距明显大于本页行距中位数
  的补空行。Canvas 的 RenderTransform 平
  移累进子元素位置，旋转/斜切不参与排
  序；Opacity=0 的子树不进。
- **无文字字形跳过**：只有字形索引
  （Indices）没有 UnicodeString 的
  Glyphs 无文字可抽，跳过不猜；图片/路
  径/字体部件不进正文。
- **封顶与拒绝**：文档 20/页 2000/片段
  1000000/行 100000/抽出文字 1600 万字
  符封顶（同 OFD）；ENTITY 声明拒绝防实
  体膨胀，编码声明 expat 不认识（如
  gbk）时回落网页解码单点按声明解（同
  OFD XML 口径）；加密成员读不出回空。
- **全路同口径**：顶层拖放/剪贴板粘贴/命
  令行/单实例转发、文本对话框过滤器、文
  件夹内成员都认；命令行至多 20 个、坏文
  件/无正文明说退出 2、usage 同步；压缩
  包内成员不递归（同其余展开类口径）。

## 不认的边界

- 扫描图片型 XPS（整页是图片、无 Glyphs
  文字）回空：不做 OCR（同 PDF 口径）。
- 只有字形索引的混淆字体文本不还原：无
  UnicodeString 时不猜字形到文字的映射。
- XPS 签名/权限（.xps 的数字签名与 DRM）
  不验证不解密：只读未加密的文字部件。

## 验证

- 新增 tests/test_adr904_xps_import.py
  16 则：标题作者与页序、片段位置排序与
  同行拼接（空格/制表符/中文直连）、
  Canvas 平移与 Opacity=0 跳过、段距空
  行与重复行保留、只有索引字形与图片页
  跳过、无 fdseq 回落 fdoc、假 zip/坏文
  件、只有标题/ENTITY 拒绝、页引用越界
  拒绝、大写后缀与 .oxps、文件夹位置与
  坏文件跳过、文件夹与同文件去重、包内
  不递归、命令行接受/坏文件/封顶、对话
  框过滤器与展开、转发入口。
- ruff check/format、ADR 索引、分层与动
  态执行门禁、全量测试与基线比对结果见
  提交信息。
