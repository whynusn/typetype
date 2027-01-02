# ADR-911: .vsdx/.vsdm/.vstx/.vstm/.vssx/.vssm Visio 绘图抽形状文字导入

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增 Visio
> 展开单点 + cli_args/bridge 承接面。无新界
> 面文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .vsdx/.vsdm/.vstx/.vstm/.vssx/.vssm。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/字幕/歌词/表
格/邮件/fb2/网页存档/笔记本/大纲/gettext/
文献库/日历名片/标记文本/剧本/MIDI/OFD/
MOBI/XLIFF·TMX/RSS·Atom·RDF 订阅源/.enex
笔记导出/XPS/Anki 卡组/旧版 Office/.msg，
唯独 Visio 绘图（.vsdx 绘图/.vsdm 含宏绘
图/.vstx 模板/.vstm 含宏模板/.vssx 模具/
.vssm 含宏模具）全路不认——本轮探针实证合
法 .vsdx 顶层分类回 []。流程图/组织图/架
构图里的文字只能先在 Visio 打开逐个形状复
制。.vsdx 家族是 OPC zip 容器 + XML 页/母
版部件（形状文字在 Shape/Text），stdlib
zipfile/ElementTree 零依赖即可抽，不新增
依赖；只读本地文件、不联网抓取（零服务器
铁律）。

## 决策

- **新增 Visio 展开单点**：VISIO_SUFFIXES
  六后缀同走 _expand_visio，标题/作者+逐页
  形状文字抽成单个纯文本 .txt 落缓存
  typetype-import-visio（同 64MiB 封顶/7 天
  自清），kind 恒为 text 进同一分组封顶
  （20）与预览队列，下游零改动。
- **只认真 Visio 包**：入口须带
  visio/document.xml 且根为 VisioDocument，
  再有页部件或母版部件才抽；改扩展名的普
  通 zip/docx、无 document 部件、根不对一
  律不冒充。加密 .vsdx 是 OLE 容器非 zip，
  解不开回空。宏部件（.vsdm/.vstm/.vssm
  的 vbaProject.bin）从不读、不执行，图片
  与外部引用同样不进。
- **页序/页名走索引**：visio/pages/pages.xml
  的 Page 元素定序、Name 作段首，r:id 经
  pages.xml.rels 指到页部件（外部引用不
  跟、越界拒绝同 OFD 单点、重复部件只留
  一份）；索引缺失/坏/指不到时回落页部件
  自然序、无段首。多页必带页名段首，单页
  默认名 Page-1/页-1 不带、自定义页名带，
  页名与首个形状文字逐字相同不重复。
- **只抽形状文字**：Shape 的直接 Text 子
  元素按文档序逐行进（混排 cp/pp/tp/fld
  格式与域标记只留文字，形状内换行保留），
  组合形状的嵌套 Shapes 随后；Del=1 已删
  形状、NoShow=1 隐藏形状整棵不进；形状
  名/连接点/数据字段/图层名是标识不是正
  文，不进。无页文字时回落母版部件（模具
  的内容在母版里，母版名作段首，索引口径
  同页）。批注部件 visio/comments/*.xml
  的 Comment 文字殿后。docProps/core.xml
  只取 title/creator 作首行（与正文首行重
  复去重），只有标题/页名没有形状文字回
  空（同只有书名的电子书）。
- **封顶与承接面**：页 2000/形状 10 万/行
  10 万/抽出文字 1600 万字符封顶（同 XPS
  口径，超限只取前部）；成员合计预算
  64MiB、ENTITY 声明拒绝同 OFD 单点。顶
  层四路（拖放/粘贴/命令行/转发）+ 文本
  对话框过滤器 + 文件夹成员全认，命令行
  至多 20 个、坏文件明说退出 2、usage 同
  步；包内嵌套不递归（zip 里的 .vsdx 不
  展开，同其余格式）。

## 验证

- 新增 16 则守卫（标题/作者/组合嵌套/宏与
  图片不进、多页索引定序与页名段首、单页
  命名页段首、无索引自然序回落、模具母版
  回落、隐藏/已删形状与混排域文字、批注
  殿后、形状数封顶、改名 zip/docx/无
  document/根不对/只有标题/外部引用/截断
  包/不存在回空、六后缀与大写后缀、文件
  夹成员位置与坏文件跳过、文件夹+同文件
  去重、包内不递归、命令行接受/坏文件/封
  顶、对话框过滤器与展开、桥接转发）。
- 目标+相关回归、ruff check/format 全仓、
  ADR 索引/分层/动态执行、全量分片与
  ui_probe 结果见提交信息。本阶段无可见界
  面变化，无截图。
