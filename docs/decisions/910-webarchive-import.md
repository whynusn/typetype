# ADR-910: .webarchive Safari 网页存档抽标题与正文导入

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 网页存档
> 展开单点扩 Safari plist 形 + cli_args/bridge
> 承接面。无新界面文字（R2）：覆盖层角标/
> 预览队列/对话框全部复用既有口径，文本
> 对话框过滤器加 .webarchive。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/字幕/歌词/表
格/邮件/fb2/网页存档（.mhtml/.mht）/笔记
本/大纲/gettext/文献库/日历名片/标记文本/
剧本/MIDI/OFD/MOBI/XLIFF·TMX/RSS·Atom·
RDF 订阅源/.enex 笔记导出/XPS/Anki 卡组/
旧版 Office/.msg，唯独 Safari「存储为网页
存档」的 .webarchive 全路不认（ADR-879 明
记不认边界）——本轮探针实证合法 .webarchive
顶层分类回 []。Mac 上另存的课文只能先在
Safari 打开复制。.webarchive 是 plist 容器
（WebMainResource 主资源 + WebSubresources
资源部件 + WebSubframeArchives 子框架），
stdlib plistlib 零依赖即可抽，不新增依赖；
只读本地文件、不联网抓取（零服务器铁律）。

## 决策

- **同走网页存档展开单点**：
  WEB_ARCHIVE_SUFFIXES 扩至 .mhtml/.mht/
  .webarchive，_expand_web_archive 按后缀
  分派 MIME 部件口径（ADR-879）与 Safari
  plist 口径（本 ADR），标题+正文抽成单个
  纯文本 .txt 落同一缓存
  typetype-import-webarchive（同 64MiB 封
  顶/7 天自清），kind 恒为 text 进同一分组
  封顶（20）与预览队列，下游零改动。抽出
  文字量封顶 1600 万字符（同 .mhtml 口径）。
- **只抽主资源与子框架正文**：plist 二进
  制/XML 两形都认（plistlib）；根须是带
  WebMainResource 的 dict，改扩展名的普通
  plist/纯 HTML/MHTML 不冒充。主资源只认
  text/html、application/xhtml+xml 与
  text/plain（MIME 缺失按 Safari 主文档作
  HTML、带参数的 MIME 取分号前段），图片/
  PDF 等主资源不冒充。HTML 复用网页抽取
  器剥 script/style/隐藏元素；标题取抽取
  器标题（无标题行时页面 title），与正文
  首行重复时不重复进，只有标题无正文回空
  （同 .mhtml 口径）。编码优先
  WebResourceTextEncodingName 声明（gbk
  按 gb18030），不认识/缺失回落网页解码单
  点（BOM/meta charset）。
- **子框架按序、资源部件不进**：
  WebSubframeArchives 子框架（含嵌套）主
  资源正文按文档序随后，与前一框架逐字相
  同的只留一份，框架标题不作首行；
  WebSubresources 资源部件（图片/CSS/脚
  本，含其中的 HTML 资源）与 URL/帧名一
  律不进。二进制 plist 引用可别名同一存
  档/资源对象，按对象身份去重防重复抽取
  放大；框架总数封顶 100、嵌套深度封顶
  8（entered 同步判定有界）。
- **坏文件承接**：非 plist、截断 plist、无
  WebMainResource、主资源非文本、只有标
  题/资源、无正文一律回空，调用方按空包口
  径承接（拖放拒绝、命令行明说退出 2、对
  话框空预览对）；文件夹内坏文件静默跳过
  不拖垮同夹。
- **全路同口径**：顶层拖放/粘贴/命令行/
  单实例转发、文本导入对话框（过滤器加
  *.webarchive、只取 text 类不串字体/快照
  上下文）、文件夹内成员（抽出文本占原文
  件在夹内排序中的位置）都认；命令行直给
  至多 20 个、坏文件明说退出 2，usage 与
  不支持说明同步。压缩包内的 .webarchive
  是嵌套容器，同嵌套压缩包先例不递归。

## 已知局限

- 网页不做正文抽取算法（同 ADR-872/
  879）：导航/页脚等可见文字都在，只剥
  脚本/样式/隐藏元素。
- 子框架先后按存档文档序，不按框架布局
  还原阅读序（同 ADR-879）。
- 主资源是 PDF/图片的存档（Safari 存 PDF
  页）不抽，走 .pdf 路另存。
- 预览路径显示缓存路径，同 ADR-865 已
  知局限。

## 验证

- 目标测试 tests/test_adr910_webarchive_
  import.py 14 则：二进制/XML plist 两形、
  标题+正文与资源部件跳过、子框架按序/
  嵌套/逐字重复去重、GBK 编码名与未知编
  码回落 meta、text/plain/XHTML/MIME 缺
  失、框架数与深度封顶、坏/空/缺失回空、
  文件夹成员位置与坏文件跳过、文件夹+同
  文件去重、包内不递归、大写后缀、命令
  行接受/坏文件/封顶 20、对话框过滤器与
  展开、桥接转发入口。
- 全量与基线比对结果见提交信息。
