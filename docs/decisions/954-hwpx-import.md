# ADR-954: HWPX 文档 .hwpx 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand HWPX
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .hwpx 后缀。

## 盘点结论

导入线已认压缩包/电子书/办公/字
幕/邮件/数据库/结构化/平台条目/安装包/
ISO/Cabinet/XAR/7z/ar·cpio/.Z·LZMA/
MDict/StarDict/DSL/dictd/XDXF/TBX/
TEI/DITA/JATS/DocBook/AbiWord/
GraphML/GEDCOM/GeoJSON/OSM/GML/DBF/
TCX 等，办公线认了 docx/odt/pptx/xlsx
与旧版 doc/xls/ppt（ADR-873/887），唯
HWPX 文档全路不认——.hwpx 是 Hancom
Hangul 的 OWPML 文档（韩国办公软件的
开放格式，zip 容器），正文段落与表格
正是跟打素材，却只能在 Hangul 里逐段
复制。本轮探针实证 .hwpx 顶层分类回
[]、命令行退出 2。格式是 zip+XML，标
准库解析抽取即可展开，不新增依赖。只
读本地文件、不联网（零服务器铁律）。

## 决策

- **认的形**：.hwpx 单文件（后缀大小
  写两形，判定一律
  name.lower().endswith）。包内须有
  Contents/section<序号>.xml 成员且节
  根是 sec（命名空间无关，改扩展名的
  docx 等不冒充）；节序以
  Contents/content.hpf 的 spine 经
  manifest 指向为准（文件名序号不等于
  阅读序，同 pptx 口径），content.hpf
  缺失/坏/指不上时回落 section 序号自
  然序；包外路径不跟随。
- **正文口径**：content.hpf 的 title
  题名先行，正文按节序、段落序。
  hp:p 段落取 hp:t 拼接（tab 与
  lineBreak 照留），表格 hp:tbl 题注
  先行、同行格制表符连且空格照留、格
  内段落与嵌套表行空格连，图形文字
  drawText 照收。韩文词间空格是分词
  本身，清洗只压连续空白、不删词间空
  格（与汉字折行清洗口径不同）。样式
  header.xml、预览 Preview/PrvText.txt
  （截断预览不是全文，拿它冒充正文会
  缺字）、BinData 图片、页眉页脚/脚
  注尾注/公式脚本/控件参数（超链接地
  址、书签、域参数）不进正文。只有题
  名没有正文不认（同 AbiWord）；坏节
  跳过、好节照收（同办公文档坏成员口
  径）。
- **有界**：entered 同步判定只取封顶
  前部；行 10 万、字数 1600 万、节
  1000、嵌套深度 200、正文 XML 合计
  64MiB 全封顶，带 DOCTYPE 的成员拒
  绝（同办公文档口径，防实体膨胀）。
  缓存 typetype-import-hwpx 同口径。
- **全路同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹
  内成员都认；命令行至多 20 个、坏
  文件明说退出 2、usage 同步；压缩
  包内 .hwpx 是嵌套容器不递归（同
  .tcx 先例，不进包内成员口径）。
- **不认的**：不写回 HWPX 文件，不跟
  随域里的外链，不读同目录伴随文
  件，旧二进制 .hwp 与 .hwpx.gz 等压
  缩形不认，不引入新依赖。

## 验证

新增守卫覆盖题名与段落（含换行与
tab、韩文词间空格保留）、spine 节序
胜过文件名序号、无 content.hpf 时序
号自然序回落、表格题注与空格、图形
文字与格内嵌套表、页眉页脚脚注公式
控件跳过、大写后缀、垃圾与无 section
及错根与实体声明不认、只有题名不
认、坏节跳过好节照收、文件夹位置与
坏文件跳过及去重、包内不递归、行数
封顶保前部、命令行接受/坏文件/封顶/
usage、对话框过滤器与展开、桥接转
发；测试数据手写 HWPX。目标与相关回
归、ruff、ADR 索引/分层/动态执行结
果见提交信息。本阶段无可见界面变化
（过滤器后缀列表除外），无截图。
