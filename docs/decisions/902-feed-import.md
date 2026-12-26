# ADR-902: .rss/.atom/.rdf 订阅源抽标题与正文导入

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增订阅
> 源展开单点 + cli_args/bridge 承接面。无新
> 界面文字（R2）：覆盖层角标/预览队列/对话
> 框全部复用既有口径，文本对话框过滤器加
> 订阅源后缀。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/字幕/歌词/表
格/邮件/fb2/网页存档/笔记本/大纲/gettext/
文献库/日历名片/标记文本/剧本/MIDI/OFD/
MOBI/XLIFF·TMX，唯独 RSS/Atom/RDF 订阅
源文件全路不认——本轮探针实证合法 .rss/
.atom/.rdf 顶层分类均回 []。博客/播客/新
闻站导出的订阅源文件装的是现成文章标题与
正文，改扩展名当 txt 会把 XML 标签、链接
与 GUID 一起打。stdlib ElementTree 零依赖
即可抽，不新增依赖；只读本地文件、不联网
抓取（零服务器铁律）。

## 决策

- **新增展开单点**：FEED_SUFFIXES =
  .rss/.atom/.rdf，标题与正文抽成单个纯
  文本 .txt 落缓存 typetype-import-feed
  （同 64MiB 封顶/7 天自清），kind 恒为
  text 进同一分组封顶（20）与预览队列，
  下游零改动。
- **只抽标题与正文**：频道/源标题与简介
  （description/subtitle/tagline）作首
  块，条目标题与正文逐条成块、块间空一
  行，重复段落保留不去重。链接、日期、
  GUID/id、作者、分类、附件 enclosure
  不进。条目正文优先序 content:encoded /
  Atom content > description > summary >
  subtitle：全文在场时摘录不重复进，全
  文为空（如 Atom content 只给 src 外
  链）才回落摘要。
- **正文三形同收**：Atom type=xhtml 的真
  子元素按块级标签断行（script/style/
  隐藏元素整段跳过、tail 照进，迭代走防
  深嵌套爆栈）；CDATA/转义包的 HTML 片
  段复用网页抽取器（脚本/隐藏跳过同网
  页口径）；纯文本按原行，纯文本里的
  `a < b` 不误判 HTML。
- **根与后缀对账**：.atom 只认 feed 根、
  .rdf 只认 RDF 根（RSS 1.0，条目与
  channel 同级）、.rss 认 rss 根与 RDF
  根（1.0 源常存 .rss），改扩展名的
  XML 不冒充。只有频道信息、条目只有
  链接的回 []。ENTITY 声明拒绝防实体
  膨胀；编码声明 expat 不认识（如 gbk）
  时回落网页解码单点按声明解（同大纲
  XML 口径）。条目封顶 100000、抽出文
  字封顶 1600 万字符。
- **全路同口径**：顶层拖放/剪贴板粘贴/命
  令行/单实例转发、文本对话框过滤器、文
  件夹内成员都认；命令行至多 20 个、坏文
  件/无条目文字明说退出 2、usage 同步；
  压缩包内成员不递归（同其余展开类口
  径）。

## 不认的边界

- JSON Feed（.json 已是快照类、形状对账
  另议）与 .opml 订阅清单（ADR-882 只
  抽节点文字、URL 不进）不认：清单本身
  不是正文，联网抓取违零服务器铁律。
- 播客音频附件、媒体 enclosure 不进：
  只抽文字简介，正文口径同上。

## 验证

- 新增 tests/test_adr902_feed_import.py
  16 则：RSS 2.0 全文优先于摘录与元数
  据不进、description HTML/纯文本、Atom
  content 优先于 summary、Atom XHTML
  块断行与脚本/隐藏跳过、content 外链
  回落 summary 与纯文本多行、RSS 1.0
  RDF 同级条目、根错配/假文件、只有频
  道信息与 ENTITY 拒绝、GBK 编码声明
  回落、大写后缀、文件夹位置与坏文件跳
  过、文件夹与同文件去重、包内不递归、
  命令行接受/坏文件/封顶、对话框过滤器
  与展开、转发入口。
- ruff check/format、ADR 索引、分层与动
  态执行门禁、全量测试与基线比对结果见
  提交信息。
