"""拖放/粘贴导入分类与文件夹展开单点（ADR-858）。

ADR-841–857 的导入线全程只看扩展名：拖入/复制一个装满
文本的文件夹会被 entered 拒绝或静默忽略，用户只能先在
文件管理器里全选文件再拖。本模块是分类口径的单一事实
源（此前 QML 正则、剪贴板用例后缀表、桥接封顶各一份）：
file: URL 列表 → [(kind, urls)] 分组，目录判定先于后缀
（名为 x.txt 的文件夹展开而不是误收成文本预览报错），
文件夹递归展开收集可认文件，与直拖文件合并后统一封顶。

展开口径（entered 是同步判定，预算必须有界）：
- 封顶与既有分类一致：文本至多 20 个进导入队列
  （ADR-856）、字体单次入库至多 100 个（ADR-844）、
  快照批量干跑预览至多 20 个（ADR-860，此前只取
  第一个、其余静默丢弃）。
- 扫描预算：全部文件夹合计至多看 4096 个目录项、
  向下至多 4 层子目录；三组封顶全满即早停。拖一个
  巨型目录不会冻结 UI，角标只报实际收下的个数。
- 夹内排序：深度优先 + 相对路径自然序（本地长文库
  ADR-692 同口径），第 2 章排在第 10 章前、浅层在前；
  顶层保持用户拖放/复制的排列序，展开内容占文件夹
  在队列中的位置。
- 夹内跳过隐藏项（.git 之类不是用户要导入的文本，
  cache_quota 同口径）与符号链接（不跟随链接目录防
  环与越界，长文库同口径）；不可读子目录静默跳过。
  顶层是用户明确拖入/复制的：符号链接跟随判定、
  隐藏文件夹照常展开（只跳它里面的隐藏项）。
- 去重：展开收下的文件与已收下的同路径只收一份
  （文件夹 + 夹内文件一起拖不重复预览）；直拖文件
  本身不去重——同文件给两次是两个队列项（ADR-856
  既有口径不变）。
- 不存在的路径按后缀照收（拖放源与松手之间文件被
  移走时预览报错推进，与 ADR-857 之前一致）；存在
  但既非普通文件也非目录（FIFO/设备）不收。

压缩包展开（ADR-865/866）：.zip 与 tar 家族
（.tar/.tar.gz/.tgz/.tar.bz2/.tbz2/.tar.xz/.txz，
stdlib tarfile 透明解压）与文件夹同口径——包内
可认文件（文本/字体/快照）展开进同一分组封顶，下游
预览/入库/干跑零改动。成员不是本地文件，分类时把
收下的成员解压到系统临时目录的缓存子目录（按包的
绝对路径+修改时间+大小作键，拖放 entered/dropped
与重复拖入复用同一份，不重复解压），回包是解压后
文件的 file: URL。entered 是同步判定，解压预算有
界：成员扫描共用 4096 目录项预算、深度同文件夹
（至多 4 层子目录）、隐藏项/符号链接成员/加密成员
跳过、嵌套 .zip 不递归；单成员与单包解压总量各封
顶 64MiB（声明大小先筛、流式解压再数实际字节，
防 zip 炸弹），超限成员跳过、角标只报实际收下。
成员路径逐段校验（绝对路径/``..``/空段拒绝），解压
目标恒在缓存目录内。缓存子目录 7 天未用在下次解压
时顺手清掉。坏包/空包（无可认成员）回无组，拖放
拒绝、命令行明说，不弹空预览。tar 成员只认普通
文件（符号/硬链接、设备、FIFO 跳过），``./`` 前缀
（GNU tar 常见形）归一剥掉；嵌套压缩包不递归。

单文件压缩（ADR-868）：.txt.gz/.ttf.xz/.json.bz2
这类「可认文件 + 一层 gz/bz2/xz」同口径认——内层
后缀定类（剥掉压缩后缀后须是文本/字体/快照后缀，
foo.gz 内层无类不猜），stdlib gzip/bz2/lzma 解压
进同一缓存口径（typetype-import-single、64MiB
封顶流式计数）。顶层拖入/粘贴/命令行/转发/对话框
与文件夹内成员都认；压缩包内成员是嵌套压缩，同
嵌套 .zip 先例不递归。

文件夹内压缩包（ADR-869）：文件夹不是压缩容器，
夹内的 .zip/tar 家族同顶层口径展开（与夹内单文件
压缩 ADR-868 同理），成员占压缩包在夹内排序中的
位置、包内序保持展开函数的深度+自然序；成员扫描
与文件夹共用同一 4096 目录项预算，隐藏/符号链接
压缩包随夹内规则跳过，坏包/空包静默跳过不拖垮
同夹其他文件。压缩包内的嵌套压缩包仍不递归。

电子书展开（ADR-870）：.epub 是 zip 容器装 XHTML
章节，此前全路不认——书在手边却只能先用别的工具
转 txt。按 container.xml → OPF spine 阅读序把
章节抽成纯文本 .txt 进同一缓存口径（typetype-
import-epub、64MiB 封顶、7 天自清），kind 恒为
text 进同一预览队列；顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都认。OPF 缺失/损坏时
回落包内 XHTML 自然序（畸形书能救多少救多少）；
nav 目录文档、linear=no 辅助页、空章节（封面图
页）跳过。压缩包内的 .epub 是嵌套容器，同嵌套
压缩包先例不递归。

办公文档展开（ADR-871）：.docx/.odt 同样是 zip
容器装 XML 正文（word/document.xml /
content.xml），此前全路不认——老师/同学发的
Word 文档是最常见的跟打文本来源之一，却只能先
另存为 txt。按段落/标题/表格抽纯文本为单个
.txt 进同一缓存口径（typetype-import-office、
64MiB 封顶、7 天自清），kind 恒为 text；顶层
四路、文本对话框、文件夹内成员都认。修订删除
（w:del）、域代码、注音注释、批注、脚注不进
正文；加密文档（OLE 容器非 zip）读不出按坏
文档承接。压缩包内的办公文档同嵌套容器先例
不递归；旧二进制 .doc/.wps 无 stdlib 解码不认。
续 ADR-901：办公家族补齐同容器变体——OOXML 宏/
模板/放映（.docm/.dotx/.dotm/.pptm/.potx/.potm/
.ppsx/.ppsm/.xlsm/.xltx/.xltm）、ODF 模板与绘图
（.ott/.otp/.ots/.odg/.otg）与扁平 ODF 单文件
XML（.fodt/.fodp/.fods/.fodg，根与 body 类型与
后缀对账）；宏部件（vbaProject.bin 等）从不读、
不执行，只抽正文 XML。二进制 .xlsb 与旧 .doc/
.ppt/.xls 仍不认。

富文本展开（ADR-872）：.html/.htm/.xhtml 网页与
.rtf 此前全路不认——浏览器另存的课文、写字板/
Word 另存的 .rtf 都只能先转 txt。网页复用电子
书 XHTML 抽取器（块级断行、script/style/注音
剥离，另跳 noscript/template/svg 与隐藏元素），
编码按 BOM/meta charset 判定（中文另存页常见
GBK）；.rtf 用 stdlib 手写有界解析（目的地组
跳过、\\'xx 按 ansicpg 解码、\\uN 含代理对、
隐藏/修订删除文字不进正文）。两者同抽单个
.txt 进 typetype-import-richtext 缓存同封顶，
顶层四路、文本对话框、文件夹内成员都认；压
缩包内成员同嵌套先例不递归，.mhtml/.doc 等
无 stdlib 口径不认。

PDF 展开（ADR-873）：.pdf 是课文/教材/电子
书最常见的形态之一，此前全路不认。抽取走
已声明依赖 pyside6-addons 的 QtPdf
（QPdfDocument.getAllText，pdfium 内核，
中文 CID 字体经 ToUnicode 正确还原），不
新增依赖、不手写 PDF 解析器（xref 流/
对象流/CID 映射手写质量不可靠）。正文抽
单个 .txt 进 typetype-import-pdf 缓存同
封顶，顶层四路、文本对话框、文件夹内成
员都认；加密（需密码）/扫描图片型（无文
字层）/损坏回空，压缩包内 .pdf 同嵌套先
例不递归。QtPdf 懒导入：只在真遇到 .pdf
时加载，--help 与无 PDF 的分类不碰 Qt。

字幕展开（ADR-874）：.srt/.vtt/.ass/.ssa 此前
全路不认——影视/课程字幕是跟打台词的常见来
源，改扩展名当 txt 又会把序号、时间轴、样式
标签一起打进去。只抽台词为单个 .txt 进同一
缓存口径（typetype-import-subtitle、64MiB 封
顶、7 天自清），顶层四路、文本对话框、文件
夹内成员都认；相邻重复台词只留一份（滚动字
幕逐字重复），压缩包内字幕同嵌套先例不递归。

歌词与表格展开（ADR-876）：.lrc 歌词与
.csv/.tsv 表格同为纯文本容器，此前全路不
认——歌词改扩展名当 txt 会把时间戳与元数据
标签一起打，Excel/词典导出的生词表 CSV 只
能先另存 txt 且引号逗号全进正文。歌词只抽
歌词行（多时间戳副歌按时间展开排序、逐字
时间戳剥掉、元数据/段落标记不进），表格按
分隔符抽单元格（行内制表符连、空位保列对
齐，同 xlsx/ods 口径），各抽单个 .txt 进同
一缓存口径（typetype-import-lyrics /
typetype-import-table），顶层四路、文本对
话框、文件夹内成员都认；压缩包内成员同嵌
套先例不递归，.krc/.qrc 等加密歌词无
stdlib 口径不认。

邮件展开（ADR-877）：.eml 单封邮件与
.mbox 邮箱导出此前全路不认——老师/同学
发的课文邮件、订阅的通讯、导出的邮箱只能
先复制粘贴或另存 txt，改扩展名当 txt 又会
把邮件头、MIME 边界与 base64 一起打。只抽
主题与正文为单个 .txt 进同一缓存口径
（typetype-import-mail、64MiB 封顶、7 天
自清），顶层四路、文本对话框、文件夹内成
员都认；附件不进正文，压缩包内邮件同嵌套
先例不递归，Outlook 二进制 .msg 自
ADR-907 起认。

FictionBook 展开（ADR-878）：.fb2 是 XML
电子书（俄语区与国产阅读器常见），此前全
路不认——书在手边只能先转 txt，改扩展名当
txt 又会把 XML 标签与 base64 图片一起打。
只抽书名与 body 正文为单个 .txt 进同一缓
存口径（typetype-import-fb2、64MiB 封顶、
7 天自清），顶层四路、文本对话框、文件夹
内成员都认；description 元数据、binary
图片、脚注 body 不进正文，压缩包内 .fb2
同嵌套先例不递归，.mobi/.azw 自
ADR-897 起认。

网页存档展开（ADR-879）：.mhtml/.mht 是
浏览器「另存为单文件」的 MIME 容器（主
文档 HTML + 图片/CSS/脚本部件），此前全
路不认——另存的课文只能先在浏览器打开再
复制，改扩展名当 txt 又会把 MIME 边界、
quoted-printable 与 base64 图片一起打。
只抽标题与 HTML 部件正文为单个 .txt 进
同一缓存口径（typetype-import-webarchive、
64MiB 封顶、7 天自清），顶层四路、文本
对话框、文件夹内成员都认；图片/CSS/脚本
部件不进正文，压缩包内成员同嵌套先例不
递归。Safari 的 .webarchive（plist 容器）
自 ADR-910 起同走网页存档展开单点。

笔记本展开（ADR-880）：.ipynb 是 JSON
容器装 markdown/code 单元与输出，此前
全路不认——课程/教程笔记本只能先在
Jupyter 里逐单元复制，改扩展名当 txt
又会把 JSON 结构、base64 图片输出一起
打。只抽单元源码与文本输出为单个
.txt 进同一缓存口径（typetype-import-
notebook、64MiB 封顶、7 天自清），顶
层四路、文本对话框、文件夹内成员都
认；图片/HTML 输出与附件不进正文，压
缩包内笔记本同嵌套先例不递归。

字幕家族补齐（ADR-881）：.ttml/.dfxp
（W3C TTML/IMSC，流媒体与广播字幕）、
.sbv（YouTube 导出）、.smi/.sami（SAMI，
韩剧/老播放器常见）此前全路不认——同
为台词容器却要先转 srt，改扩展名当
txt 会把 XML/样式/时间戳一起打。只抽
台词进同一字幕缓存口径，顶层四路、文
本对话框、文件夹内成员都认；压缩包内
成员同嵌套先例不递归。

乐谱展开（ADR-916）：.musicxml/.mxl/
.mscz/.mscx 此前全路不认——乐谱里的歌词
与谱面文字只能在打谱软件里逐音节复制，
改扩展名当 txt 又会把 XML 标签与排版参
数一起打。只抽标题/作者/谱面文字/歌词
为单个 .txt 进同一缓存口径（typetype-
import-score、64MiB 封顶、7 天自清），
顶层四路、文本对话框、文件夹内成员都
认；压缩包内乐谱同嵌套先例不递归，
Sibelius/Finale/Dorico 专有二进制不认、
不引入新依赖。

大纲/思维导图展开（ADR-882）：.xmind
（XMind，zip 装 content.json/content.xml）、
.mm（FreeMind/Freeplane）、.opml（大纲/
订阅清单）此前全路不认——读书笔记与
课程大纲只能在原工具里逐节点复制，改
扩展名当 txt 会把 JSON/XML 结构与样式
一起打。只抽节点标题（按层级缩进，布
局即层级）与备注/标签为单个 .txt 进同
一缓存口径（typetype-import-outline、
64MiB 封顶、7 天自清），顶层四路、文
本对话框、文件夹内成员都认；压缩包内
成员同嵌套先例不递归。

播放列表展开（ADR-915）：.m3u/.m3u8/
.pls/.cue/.xspf/.asx 此前全路不认——歌单
与整轨分轨表里的曲名/艺人/专辑只能在播
放器里逐条复制，改扩展名当 txt 又会把路
径、链接与时间轴一起打。只抽曲目文字为
单个 .txt 进同一缓存口径（typetype-
import-playlist、64MiB 封顶、7 天自
清），顶层四路、文本对话框、文件夹内成
员都认；清单里的远程地址从不抓取，压缩
包内播放列表同嵌套先例不递归。

本地化翻译展开（ADR-917）：.resx
（.NET 资源 XML）、.strings（Apple
本地化，旧式文本与 plist 两形）、.arb
（Flutter ARB JSON）、.ftl（Mozilla
Fluent）、.mo（gettext 编译目录）此前
全路不认——界面文案与译文只能在原工具
里逐条复制，改扩展名当 txt 又会把键名、
元数据与二进制表一起打。只抽文案句子
为单个 .txt 进同一缓存口径
（typetype-import-localization、64MiB
封顶、7 天自清），顶层四路、文本对话
框、文件夹内成员都认；压缩包内成员同
嵌套先例不递归，Qt .ts 与 MPEG-TS/
TypeScript 撞后缀不认、不引入新依赖。

PostScript 展开（ADR-918）：.ps/.eps/
.epsf 此前全路不认——学术论文、打印存
档与 EPS 图形标签只能在阅读器里逐段复
制，改扩展名当 txt 会把字体程序、图片
数据与操作符一起打。只抽 show 家族操
作数正文为单个 .txt 进同一缓存口径
（typetype-import-postscript、64MiB
封顶、7 天自清），顶层四路、文本对话
框、文件夹内成员都认；绝不执行
PostScript，压缩包内成员同嵌套先例不
递归、不引入新依赖。

音频内嵌歌词展开（ADR-919）：.mp3/.flac/
.ogg/.opus/.m4a/.wav/.wma 等音频容器里内嵌
的歌词（ID3 USLT/SYLT、Vorbis comment、
MP4 ©lyr、ASF WM/Lyrics、APEv2、Lyrics3）
此前全路不认——歌在手边、词在标签里，却只
能在播放器里逐行复制。只 seek 读标签区抽
歌词（章节/简介兜底、歌名歌手作首行）为单
个 .txt 进同一缓存口径（typetype-import-
audio、标签区封顶、7 天自清），音频数据从
不读入、整文件大小不设限，顶层四路、文本
对话框、文件夹内成员都认；压缩包内成员同
嵌套先例不递归，.mka/.ra 专有/EBML 标签不
认、不引入新依赖。

视频内嵌字幕展开（ADR-920）：.mp4/.mov/
.mkv/.webm/.avi/.wmv/.flv 等视频容器里内嵌
的文本字幕轨（MP4 tx3g/stpp/wvtt、MKV
S_TEXT、AVI txts、FLV 脚本字幕、ASF
CAPTION 命令）此前全路不认——台词在文件
里，却只能在播放器里逐句复制。只 seek 走
容器结构抽字幕（章节/简介兜底、片名作首
行）为单个 .txt 进同一缓存口径
（typetype-import-video、结构区封顶、7 天
自清），音视频数据从不读入、整文件大小不
设限，顶层四路、文本对话框、文件夹内成
员都认；压缩包内成员同嵌套先例不递归，
位图字幕（PGS/VobSub）与 .mpg/.vob/.rm
等无文本字幕轨的容器不认、不引入新依赖。

图片内嵌文字展开（ADR-921）：.jpg/.png/
.gif/.webp/.tif/.heic/.avif/.psd 与 RAW 等
图片容器里人写的标题/说明/注释/关键词
（EXIF、XMP、IPTC、PNG 文本块、GIF 注
释）此前全路不认——照片说明只能在看图软
件里逐条复制。只 seek 走容器结构抽文字为
单个 .txt 进同一缓存口径（typetype-
import-image、元数据区封顶、7 天自清），
像素数据从不读入、整文件大小不设限，顶
层四路、文本对话框、文件夹内成员都认；
相机型号/日期/GPS 从不进正文，压缩包内
成员同嵌套先例不递归，不做 OCR、不引入
新依赖。

3D 模型内嵌文字展开（ADR-922）：.obj/
.stl/.ply/.gltf/.glb/.dae/.3mf/.amf/
.x3d/.wrl/.vrml/.step/.stp/.iges/.igs/
.ifc/.3ds/.lwo/.usda/.usdz 模型容器里
人写的标题/说明/注释与对象·节点·材质
名称此前全路不认——模型在手边却只能在
建模软件里逐条复制名称。抽单个 .txt
进同一缓存口径（typetype-import-
model、结构区封顶、7 天自清），顶点/
面片/坐标数据从不读入，顶层四路、文本
对话框、文件夹内成员都认；软件名/日
期/文件名不进正文，只有标题不冒充，压
缩包内成员同嵌套先例不递归，不引入新
依赖。

设计稿文字展开（ADR-923）：.sketch/
.xd 是 zip 容器装 JSON 图层树、.bmml
是 Balsamiq XML 线框图，界面文案（按
钮/标题/说明）此前全路不认——设计稿在
手边却只能在设计软件里逐条复制。抽单
个 .txt 进同一缓存口径（typetype-
import-design、成员合计封顶、7 天自
清），页面/画板名作小节行、界面文字
为正文，图层名/样式/图片数据从不读
入，顶层四路、文本对话框、文件夹内成
员都认；只有小节行不冒充，压缩包内成
员同嵌套先例不递归，.fig 等专有二进
制不认、不引入新依赖。

白板文字展开（ADR-924）：.canvas
（Obsidian Canvas）与 .tldr
（tldraw）都是 JSON 容器装白板上
的文字卡片，此前全路不认——头脑风
暴/读书笔记白板在手边却只能逐张复
制。抽单个 .txt 进同一缓存口径
（typetype-import-board、整读封
顶、7 天自清），分组/页面/画框名
作小节行、白板文字为正文，路径/
URL/资产数据从不读入，顶层四路、
文本对话框、文件夹内成员都认；只
有小节行不冒充，压缩包内成员同嵌
套先例不递归，.miro/.figjam 等专
有云端格式不认、不引入新依赖。

数据库文字展开（ADR-925）：.sqlite/
.sqlite3/.db 是 SQLite 容器装表与文本
单元格（笔记/词典/收藏等应用导出），
此前全路不认——文字在库里却只能装
数据库工具逐表复制。只读不可变连接
抽文本单元格为单个 .txt 进同一缓存
口径（typetype-import-database、扫描
封顶、7 天自清），表名作小节行；二进
制/数值单元格、内部表与全文索引影子
表、口令/令牌类敏感列不进正文，顶层
四路、文本对话框、文件夹内成员都
认；压缩包内成员同嵌套先例不递归，
加密库（SQLCipher 等）与 .mdb/.accdb
专有格式不认、不引入新依赖。

结构化数据文字展开（ADR-926）：.xml/
.jsonl/.ndjson/.yaml/.yml/.toml/.ini/
.cfg 是键值容器装字符串值（导出/数据
集/配置），此前全路不认——文字在字段里
却只能逐字段复制。抽字符串值为单个
.txt 进同一缓存口径（typetype-import-
structured、整读/扫描封顶、7 天自清），
INI 节名作小节行；键名/数值/布尔、口
令令牌类敏感键与 id/role/url 等元数据
键、纯 URL/UUID 值从不进正文，顶层四
路、文本对话框、文件夹内成员都认；压
缩包内成员同嵌套先例不递归，.json 仍
是快照口径不改、不引入新依赖。
"""

import base64
import bz2
import codecs
import csv
import email
import email.parser
import email.policy
import gzip
import hashlib
import io
import lzma
import math
import os
import plistlib
import re
import posixpath
import quopri
import shutil
import sqlite3
import stat
import struct
import tarfile
import tempfile
import time
import tomllib
import unicodedata
import zlib
import zipfile
from html import unescape as _html_unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urlparse
from xml.etree import ElementTree

from .file_read import (
    decode_local_text,
    ensure_regular_file,
    open_regular_file,
    read_bytes_limited,
)
from .safe_json import bounded_json_loads
from .text_normalize import natural_sort_key

# kind → 后缀表（与导入对话框过滤器同口径，ADR-847/848）。
IMPORT_KIND_SUFFIXES = {
    "text": (".txt", ".md", ".markdown"),
    "font": (".ttf", ".otf", ".ttc"),
    "snapshot": (".json",),
}
# kind → 单次收下上限（ADR-844/845/856）。
IMPORT_KIND_CAPS = {"text": 20, "font": 100, "snapshot": 20}
# 输入条数上限（ADR-859 由 64 抬到 192）：字体单次
# 封顶 100，直拖/命令行给 100 个字体时输入面不能先
# 截到 64；192 覆盖三类封顶和（140，ADR-860 快照
# 封顶 20）加文件夹余量，
# entered 同步 stat 有界、扫盘预算另有封顶。
_MAX_INPUT_URLS = 192
_MAX_SCAN_ENTRIES = 4096
_MAX_DEPTH = 4
# 压缩包后缀（ADR-865/866）：.zip 与 tar 家族
# （stdlib zipfile/tarfile 零依赖，tar 的 gz/bz2/xz
# 压缩层 tarfile 透明解；.rar/.tar.zst 无
# stdlib 解码，不引入新依赖，.7z 见 ADR-933）。续 ADR-928：同容
# 器的包变体全路认——zip 形 .zipx/.jar/.war/
# .ear/.aar/.apk/.ipa/.whl/.egg/.nupkg/.vsix/
# .xpi/.crx/.oxt/.appx/.msix/.alfredworkflow
# 与 tar 形 .box/.crate，成员口径不变（只收
# 文本/字体/快照，嵌套包不递归、从不执行包
# 内代码）；.crx 的 Cr24 前缀头 zipfile 按自
# 解压拼接形读。成员确无可收类的包不认：
# .gem/.unitypackage/.appxbundle 等嵌套包、
# .cbz/.cbt 纯图片漫画、.snupkg 纯符号、
# .ova 纯磁盘镜像，认了也只回空包。
ZIP_SUFFIXES = (
    ".zip",
    ".zipx",
    ".jar",
    ".war",
    ".ear",
    ".aar",
    ".apk",
    ".ipa",
    ".whl",
    ".egg",
    ".nupkg",
    ".vsix",
    ".xpi",
    ".crx",
    ".oxt",
    ".appx",
    ".msix",
    ".alfredworkflow",
)
TAR_SUFFIXES = (
    ".tar",
    ".tar.gz",
    ".tgz",
    ".tar.bz2",
    ".tbz2",
    ".tbz",
    ".tar.xz",
    ".txz",
    ".box",
    ".crate",
    ".tar.z",
    ".taz",
    ".tar.lzma",
)
ARCHIVE_SUFFIXES = ZIP_SUFFIXES + TAR_SUFFIXES
# 单文件压缩后缀（ADR-868/935）：内层后缀定类，
# .tar.gz 先被 ARCHIVE_SUFFIXES 认作 tar 包；
# .Z 是 Unix compress LZW（手写有界解码），
# .lzma 是 LZMA-Alone（stdlib lzma）；.tar.Z/
# .taz/.tar.lzma 与 .cpio.Z/.cpio.lzma 同解码
# 单点。zstd/brotli 无 stdlib 解码不认。
SINGLE_COMPRESSED_SUFFIXES = (".gz", ".bz2", ".xz", ".z", ".lzma")
# 电子书后缀（ADR-870）：zip 容器 + XHTML 章节，
# stdlib zipfile/html.parser 零依赖抽纯文本。
EPUB_SUFFIXES = (".epub",)
# 办公文档后缀（ADR-871/875/901/955）：zip 容
# 器 + XML 正文（扁平 ODF 为单文件 XML），
# stdlib zipfile/ElementTree 零依赖抽纯文本。
# 875 补演示文稿与表格（.pptx/.xlsx/.odp/
# .ods），901 补同容器变体：OOXML 宏/模板/
# 放映、ODF 模板/绘图与扁平 .fodt/.fodp/
# .fods/.fodg，955 补 ODF 前身 OpenOffice.org
# 1.x/StarOffice XML 家族 .sxw/.stw/.sxg/
# .sxc/.stc/.sxi/.sti/.sxd/.std（content.xml
# 同成员、根 office:class 与后缀对账），与
# .docx/.odt 同一展开单点。宏部件从不读、不
# 执行，只抽正文 XML。
OFFICE_SUFFIXES = (
    ".docx",
    ".docm",
    ".dotx",
    ".dotm",
    ".odt",
    ".ott",
    ".pptx",
    ".pptm",
    ".potx",
    ".potm",
    ".ppsx",
    ".ppsm",
    ".odp",
    ".otp",
    ".xlsx",
    ".xlsm",
    ".xltx",
    ".xltm",
    ".ods",
    ".ots",
    ".odg",
    ".otg",
    ".fodt",
    ".fodp",
    ".fods",
    ".fodg",
    ".sxw",
    ".stw",
    ".sxg",
    ".sxc",
    ".stc",
    ".sxi",
    ".sti",
    ".sxd",
    ".std",
)
# 富文本后缀（ADR-872）：网页 + RTF，stdlib
# html.parser / 手写有界 RTF 解析零依赖抽纯文本。
RICH_TEXT_SUFFIXES = (".html", ".htm", ".xhtml", ".rtf")
# PDF 后缀（ADR-873）：QtPdf（pyside6-addons
# 已声明依赖）逐页抽文字层为纯文本。
PDF_SUFFIXES = (".pdf",)
# 字幕后缀（ADR-874/881）：台词+时间轴/样式
# 容器，stdlib 手写有界解析零依赖抽台词。
SUBTITLE_SUFFIXES = (
    ".srt",
    ".vtt",
    ".ass",
    ".ssa",
    ".ttml",
    ".dfxp",
    ".sbv",
    ".smi",
    ".sami",
)
# 歌词后缀（ADR-876）：纯文本容器装歌词+时间戳/
# 元数据标签，stdlib 手写有界解析零依赖抽歌词。
LYRICS_SUFFIXES = (".lrc",)
# 表格后缀（ADR-876）：纯文本容器装分隔单元格，
# stdlib csv 零依赖抽单元格（行内制表符连）。
TABLE_SUFFIXES = (".csv", ".tsv")
# 邮件后缀（ADR-877）：MIME 容器装主题+正文，
# stdlib email 零依赖抽正文（附件不进）。
MAIL_SUFFIXES = (".eml", ".mbox")
# FictionBook 后缀（ADR-878）：XML 电子书，
# stdlib ElementTree 零依赖抽书名+正文。
FB2_SUFFIXES = (".fb2",)
# 网页存档后缀（ADR-879/910）：.mhtml/.mht
# 是 MIME 容器、.webarchive 是 Safari plist
# 容器，均装 HTML 主文档+资源部件，stdlib
# email/plistlib + 网页抽取器零依赖抽标题+正文。
WEB_ARCHIVE_SUFFIXES = (".mhtml", ".mht", ".webarchive")
# 笔记本后缀（ADR-880）：JSON 容器装
# markdown/code 单元与输出，stdlib
# 有界 JSON 解析零依赖抽纯文本。
NOTEBOOK_SUFFIXES = (".ipynb",)
# 大纲/思维导图后缀（ADR-882）：节点树
# 容器装标题+备注，stdlib zipfile/JSON/
# ElementTree 零依赖抽节点文字。
OUTLINE_SUFFIXES = (".xmind", ".mm", ".opml")
# gettext 翻译后缀（ADR-883）：条目容器装
# 原文/译文句对，stdlib 手写有界解析零依
# 赖抽句子。
GETTEXT_SUFFIXES = (".po", ".pot")
# 文献库后缀（ADR-884）：条目容器装题
# 名/作者/出处/摘要，stdlib 手写有界
# 解析零依赖抽文字。
BIBLIOGRAPHY_SUFFIXES = (".bib", ".ris", ".nbib")
# 日历/名片后缀（ADR-885）：iCalendar/vCard
# 条目容器装标题/地点/说明/姓名/机构，
# stdlib 手写有界解析零依赖抽文字。
CALENDAR_CARD_SUFFIXES = (".ics", ".ical", ".vcf", ".vcard")
# 标记文本后缀（ADR-886）：LaTeX/Org/RST/
# AsciiDoc 容器装标题/段落/列表，stdlib
# 手写有界解析零依赖抽正文。
MARKUP_SUFFIXES = (".tex", ".org", ".rst", ".adoc", ".asciidoc")
# 剧本后缀（ADR-887）：Fountain 纯文本与
# Final Draft XML 容器装场景/动作/对白，
# stdlib 手写有界解析零依赖抽正文。
SCREENPLAY_SUFFIXES = (".fountain", ".fdx")
# MIDI 卡拉OK后缀（ADR-895）：SMF 容器装
# 歌词/文本 meta 事件, stdlib 手写有界
# 解析零依赖抽歌词。
MIDI_SUFFIXES = (".mid", ".midi", ".kar")
# OFD 版式文档后缀（ADR-896）：zip 容器 +
# XML 逐页文字对象，stdlib zipfile/
# ElementTree 零依赖抽纯文本。
OFD_SUFFIXES = (".ofd",)
# MOBI 电子书后缀（ADR-897）：PalmDB 容器 +
# PalmDOC 压缩 HTML，stdlib 手写有界解析零
# 依赖抽纯文本。
MOBI_SUFFIXES = (".mobi", ".azw", ".azw3", ".prc")
# XLIFF/TMX 翻译文件后缀（ADR-900）：XML
# 句对容器装原文/译文，stdlib ElementTree
# 零依赖抽句子（同 gettext 句对口径）。
XLIFF_SUFFIXES = (".xliff", ".xlf", ".sdlxliff", ".tmx")
# RSS/Atom/RDF 订阅源后缀（ADR-902）：XML
# 条目容器装频道/条目标题与正文，stdlib
# ElementTree 零依赖抽文字。只读本地文
# 件、不联网抓取（零服务器铁律）。
FEED_SUFFIXES = (".rss", ".atom", ".rdf")
# 笔记导出后缀（ADR-903）：Evernote/印象笔记
# .enex 是 XML 条目容器装笔记标题+ENML 正文
# （附件 base64 随行），stdlib ElementTree +
# 网页抽取器零依赖抽文字。只读本地文件。
ENEX_SUFFIXES = (".enex",)
# XPS 版式文档后缀（ADR-904）：.xps/.oxps 是
# OPC zip 容器 + FixedPage XML 的 Glyphs 文
# 字对象（Windows 打印存档），stdlib
# zipfile/ElementTree 零依赖抽纯文本。
XPS_SUFFIXES = (".xps", ".oxps")
# Anki 卡组后缀（ADR-905）：.apkg/.colpkg
# 是 zip 容器 + SQLite 卡组数据库 +
# 媒体成员，stdlib zipfile/sqlite3 零
# 依赖抽卡片字段文字（媒体不读）。
ANKI_SUFFIXES = (".apkg", ".colpkg")
# 旧版 Office 后缀（ADR-906）：OLE 复合文件
# 容器装 Word/Excel/PowerPoint 97–2003 二进
# 制流，stdlib 手写有界 CFB/BIFF/记录解析零
# 依赖抽纯文本。宏流从不读、不执行。(.pot
# 已是 gettext 模板口径，不在此列。)
LEGACY_OFFICE_SUFFIXES = (".doc", ".dot", ".xls", ".xlt", ".ppt", ".pps")
# Outlook 邮件后缀（ADR-907）：.msg 是 OLE
# 复合文件容器装 MAPI 属性流（主题/正文/
# HTML/压缩 RTF）与附件/收件人子存储，
# stdlib 手写有界 CFB + 属性流解析零依赖
# 抽主题与正文。附件数据从不打开。
MSG_SUFFIXES = (".msg",)
# Visio 绘图后缀（ADR-911）：.vsdx 家族是
# OPC zip 容器 + XML 页/母版部件的形状文
# 字（流程图/组织图/模具/模板），stdlib
# zipfile/ElementTree 零依赖抽纯文本。宏
# 部件从不读、不执行。
VISIO_SUFFIXES = (
    ".vsdx",
    ".vsdm",
    ".vstx",
    ".vstm",
    ".vssx",
    ".vssm",
)
# 图表后缀（ADR-912）：draw.io（.drawio/.dio
# 是 mxfile XML，页内容可压缩）、Excalidraw
# （.excalidraw 是 JSON 元素表）与 SVG 矢量图
# （.svg/.svgz 的 text 元素）装形状/节点标签
# 文字，stdlib 手写有界解析零依赖抽纯文本。
# 脚本/样式/图片数据从不读、不执行。
DIAGRAM_SUFFIXES = (".drawio", ".dio", ".excalidraw", ".svg", ".svgz")
# CAD 图纸后缀（ADR-913）：.dxf 是组码/值
# 成对的文本容器装 TEXT/MTEXT/ATTRIB/
# DIMENSION/MLEADER 标注文字，stdlib 手
# 写有界解析零依赖抽纯文本。二进制 DXF
# 与 .dwg 专有二进制不认（无 stdlib 解
# 码，不引入新依赖）。
DXF_SUFFIXES = (".dxf",)
# 地理标注后缀（ADR-914）：.kml 是 XML 地标
# 容器（Document/Folder/Placemark 树）、.kmz
# 是其 zip 打包（doc.kml 为主文档）、.gpx 是
# XML 航点/路线/轨迹容器，均装名称与说明
# 文字，stdlib zipfile/ElementTree 零依赖抽
# 纯文本。坐标/样式/网络链接从不读、不抓取
# （零服务器铁律）。
GEO_SUFFIXES = (".kml", ".kmz", ".gpx")
# 播放列表后缀（ADR-915）：.m3u/.m3u8 是
# EXTINF 曲目清单（IPTV/HLS 同容器）、
# .pls 是 INI 形曲目表、.cue 是整轨分轨
# 表、.xspf/.asx（及 .wax/.wvx/.wmx 变
# 体）是 XML 曲目表，均装曲名/艺人/专辑
# 文字，stdlib 手写有界解析/ElementTree
# 零依赖抽纯文本。路径/链接/时长从不进
# 正文、远程地址从不抓取（零服务器铁
# 律）。
PLAYLIST_SUFFIXES = (
    ".m3u",
    ".m3u8",
    ".pls",
    ".cue",
    ".xspf",
    ".asx",
    ".wax",
    ".wvx",
    ".wmx",
)
# 乐谱后缀（ADR-916）：.musicxml 是
# MusicXML 交换格式、.mxl 是其 zip 打包，
# .mscx 是 MuseScore 谱面 XML、.mscz 是
# 其 zip 打包，均装标题/作者/谱面文字/
# 歌词，stdlib zipfile/ElementTree 零依
# 赖抽纯文本。音高/时值/排版/和弦符号
# 从不进正文；Sibelius .sib、Finale
# .musx、Dorico .dorico 专有二进制无
# stdlib 解码，不认、不引入新依赖。
SCORE_SUFFIXES = (".musicxml", ".mxl", ".mscz", ".mscx")
# 本地化翻译后缀（ADR-917）：.resx 是
# .NET 资源 XML、.strings 是 Apple 本地
# 化（旧式文本/plist 两形）、.arb 是
# Flutter ARB JSON、.ftl 是 Mozilla
# Fluent 消息表、.mo 是 gettext 编译目
# 录，均装界面文案句子，stdlib
# ElementTree/plistlib/有界 JSON/手写有
# 界解析零依赖抽纯文本。键名/元数据/二
# 进制资源从不进正文；Qt Linguist .ts
# 与 MPEG-TS/TypeScript 撞后缀，不认。
LOCALIZATION_SUFFIXES = (".resx", ".strings", ".arb", ".ftl", ".mo")
# PostScript 后缀（ADR-918）：.ps 是
# 版式文档、.eps/.epsf 是封装图形
# （含 DOS EPS 二进制预览头形），均装
# show 家族操作数正文，stdlib 手写有
# 界分词零依赖抽纯文本。绝不执行：字
# 体程序/图片数据/eexec 加密段整段跳
# 过，未显示的字符串不进正文。
POSTSCRIPT_SUFFIXES = (".ps", ".eps", ".epsf")
# 音频后缀（ADR-919）：音频容器装内嵌歌词
# 标签（ID3/Vorbis comment/MP4 ilst/ASF/
# APEv2/Lyrics3），stdlib 手写有界 seek 解
# 析零依赖抽歌词。音频数据/封面图从不读；
# .mka 的 EBML 标签与 .ra 专有容器不认。
AUDIO_SUFFIXES = (
    ".mp3",
    ".flac",
    ".ogg",
    ".oga",
    ".opus",
    ".spx",
    ".m4a",
    ".m4b",
    ".aac",
    ".wav",
    ".wave",
    ".aif",
    ".aiff",
    ".aifc",
    ".wma",
    ".ape",
    ".mpc",
    ".wv",
    ".tta",
    ".ofr",
    ".ofs",
    ".tak",
    ".dsf",
    ".dff",
)
# 视频后缀（ADR-920）：视频容器装内嵌文本
# 字幕轨（MP4 tx3g/stpp/wvtt、MKV S_TEXT、
# AVI txts、FLV 脚本字幕、ASF CAPTION），
# stdlib 手写有界 seek 解析零依赖抽台词。
# 音视频数据从不读；位图字幕与 .mpg/.vob/
# .m2ts/.rm/.ogv 等不认。
VIDEO_SUFFIXES = (
    ".mp4",
    ".m4v",
    ".mov",
    ".qt",
    ".mkv",
    ".webm",
    ".avi",
    ".divx",
    ".wmv",
    ".asf",
    ".flv",
    ".f4v",
    ".3gp",
    ".3g2",
)
# 图片后缀（ADR-921）：图片容器装人写的
# 标题/说明/注释/关键词（EXIF/XMP/IPTC/
# PNG 文本块/GIF 注释），stdlib 手写有界
# seek 解析零依赖抽文字。像素数据从不读，
# 相机参数/GPS 不进正文；.bmp/.ico 无文字
# 元数据口径、.x3f/.mrw 专有 RAW 不认。
IMAGE_SUFFIXES = (
    ".jpg",
    ".jpeg",
    ".jpe",
    ".jfif",
    ".png",
    ".gif",
    ".webp",
    ".tif",
    ".tiff",
    ".heic",
    ".heif",
    ".hif",
    ".avif",
    ".jxl",
    ".jp2",
    ".j2k",
    ".psd",
    ".psb",
    ".dng",
    ".cr2",
    ".nef",
    ".nrw",
    ".arw",
    ".srf",
    ".sr2",
    ".pef",
    ".srw",
    ".orf",
    ".rw2",
    ".raf",
)
# 3D 模型后缀（ADR-922）：模型容器装
# 对象/节点/材质名称、说明与注释
# （OBJ/STL/PLY/glTF/GLB/COLLADA/
# 3MF/AMF/X3D/VRML/STEP·IGES·IFC/
# 3DS/LWO/USD），stdlib 手写有界解析
# 零依赖抽纯文本。顶点/面片/坐标数据从
# 不读，软件名/日期/文件名不进正文；
# .fbx/.blend/.max/.skp 专有二进制与
# .usdc crate 无 stdlib 解码，不认。
MODEL_SUFFIXES = (
    ".obj",
    ".stl",
    ".ply",
    ".gltf",
    ".glb",
    ".dae",
    ".3mf",
    ".amf",
    ".x3d",
    ".wrl",
    ".vrml",
    ".step",
    ".stp",
    ".iges",
    ".igs",
    ".ifc",
    ".3ds",
    ".lwo",
    ".usda",
    ".usdz",
)
# 设计稿后缀（ADR-923）：.sketch/.xd 是
# zip 容器装 JSON 图层树（页面/画板/
# 文字图层）、.bmml 是 Balsamiq XML 线
# 框图，均装界面文案，stdlib zipfile/
# 有界 JSON/ElementTree 零依赖抽纯文
# 本。图层名/样式/坐标/图片数据从不
# 读；.fig/.indd 专有二进制与
# .bmpr 数据库形不认。
DESIGN_SUFFIXES = (".sketch", ".xd", ".bmml")
# 白板后缀（ADR-924）：.canvas 是
# Obsidian Canvas 的 JSON 节点/连
# 线表、.tldr 是 tldraw 的 JSON 记
# 录表，均装白板文字卡片，stdlib
# 有界 JSON 零依赖抽纯文本。路径/
# URL/图片资产/坐标样式从不读；
# .miro/.figjam 专有云端格式不认。
BOARD_SUFFIXES = (".canvas", ".tldr")
# 数据库后缀（ADR-925）：.sqlite/.sqlite3/
# .db 是 SQLite 容器装表与文本单元格，
# stdlib sqlite3 只读不可变连接零依赖抽
# 纯文本。文件头魔数守卫（普通文件改后
# 缀不冒充，.db 后缀泛用更需魔数）；二
# 进制/数值单元格、内部表、全文索引影
# 子表、口令/令牌类敏感列从不进正文，
# 加密库与 .mdb/.accdb 专有格式不认。
DATABASE_SUFFIXES = (".sqlite", ".sqlite3", ".db")
# 结构化数据后缀（ADR-926）：.xml/.jsonl/
# .ndjson/.yaml/.yml/.toml/.ini/.cfg 是键
# 值容器装字符串值，stdlib ElementTree/
# 有界 JSON/tomllib 与手写有界 YAML/INI
# 解析零依赖抽纯文本。键名/数值/布尔、
# 敏感与元数据键、纯 URL/UUID 值从不进
# 正文；.json 仍是快照口径，不在此列。
STRUCTURED_SUFFIXES = (
    ".xml",
    ".jsonl",
    ".ndjson",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
)
# 平台条目后缀（ADR-927）：.plist 是
# Apple 属性表、.properties 是 Java 资
# 源表、.desktop/.directory 是
# freedesktop 条目、.reg 是 Windows 注
# 册表导出、.inf 是 Windows 安装信息、
# .service 是 systemd 单元，均装名称/
# 说明/文案字符串，stdlib plistlib 与
# 手写有界解析零依赖抽纯文本。键名/路
# 径/数值/二进制数据、敏感与元数据键、
# 纯 URL/UUID 值从不进正文。
PLATFORM_SUFFIXES = (
    ".plist",
    ".properties",
    ".desktop",
    ".directory",
    ".reg",
    ".inf",
    ".service",
)
# 系统安装包后缀（ADR-929）：.deb 是 ar 容器 +
# data.tar.* 载荷、.rpm 是 lead/header + cpio
# 载荷，均装 README/许可文本与字体，stdlib
# tarfile/gzip/lzma/bz2 + 手写有界 ar/cpio 解析
# 零依赖收文本/字体/快照成员。控制段/签名/安装
# 脚本从不读、不执行；zstd 载荷无 stdlib 解码
# 不认；.msi/.dmg/.snap 专有容器不认。
PACKAGE_SUFFIXES = (".deb", ".rpm")
# ISO 镜像后缀（ADR-930）：.iso 是 ISO9660 容器
# （主卷 8.3 名 + Rock Ridge 长名，或 Joliet
# UCS-2 长名），装 README/许可文本与字体，
# 手写有界目录记录解析零依赖收文本/字体/快照
# 成员。引导镜像从不读、不执行；纯 UDF 镜像、
# .dmg/.img 等专有镜像不认。
ISO_SUFFIXES = (".iso",)
# Cabinet 后缀（ADR-931）：.cab 是微软 Cabinet
# 容器（folder 分块 stored/MSZIP deflate），装
# 驱动/安装包里的 README/许可文本与字体，手写
# 有界 CFHEADER/CFFOLDER/CFFILE/CFDATA 解析零
# 依赖收文本/字体/快照成员。Quantum/LZX folder
# 无 stdlib 解码不认，跨柜续接文件不收半截；
# .msi/.dmg/.snap 专有容器不认。
CAB_SUFFIXES = (".cab",)
# XAR 后缀（ADR-932）：.pkg 是 macOS 安装包、
# .xar 是其通用归档形，都是 xar! 头 + zlib
# 压缩 XML TOC + heap 成员段，装 Payload
# cpio 载荷里的 README/许可文本与字体，手写
# 有界 TOC 解析零依赖收文本/字体/快照成员。
# 组件包只展开一层，Scripts/安装元数据从不
# 读、不执行；.msi/.dmg/.snap 专有容器不认。
XAR_SUFFIXES = (".pkg", ".xar")
# 7z 后缀（ADR-933）：.7z 是通用归档容器
# （签名头 + 明文/编码头 + folder coder 图，
# solid 包多文件共一 folder），装 README/许可
# 文本与字体，手写有界头解析 + stdlib
# lzma/bz2/zlib 解 Copy/LZMA/LZMA2/BZip2/
# Deflate folder 收文本/字体/快照成员。
# BCJ/Delta/PPMD/AES/ZSTD folder 无 stdlib
# 解码跳过（加密包因此无可收成员）；.msi/
# .dmg/.snap 专有容器不认。
SEVENZIP_SUFFIXES = (".7z",)
# ar/cpio 归档后缀（ADR-934）：.ar/.a 是 Unix ar
# 归档（静态库/字体包同形，成员名 GNU 长名表/
# BSD #1/ 前缀两形）、.cpio 是 cpio 归档
# （initramfs 同形，newc/odc 两形与多段拼接、
# gz/bz2/xz 压缩形），手写有界解析零依赖收
# 文本/字体/快照成员。thin ar（成员在包外文件）
# 与 zstd 压缩 cpio 无 stdlib 解码不认；.rar/
# .msi/.dmg/.snap 专有容器不认。
AR_CPIO_SUFFIXES = (
    ".ar",
    ".a",
    ".cpio",
    ".cpio.gz",
    ".cpio.bz2",
    ".cpio.xz",
    ".cpio.z",
    ".cpio.lzma",
)
# MDict 词典后缀（ADR-936）：.mdx 是 MDict
# 电子词典容器（UTF-16 XML 头 + 词条索引块
# + 释义记录块，zlib/无压缩），装词条与
# HTML 释义，手写有界解析零依赖抽纯文本。
# 加密词典、LZO 块、v3.0 分块布局与装图片/
# 音频资源的 .mdd 不认（无 stdlib 解码或
# 无文字口径，不引入新依赖、不绕加密）。
MDICT_SUFFIXES = (".mdx",)
# StarDict 词典后缀（ADR-937）：.ifo 是
# StarDict 词典头（同目录同主干 .idx 索
# 引 + .dict/.dict.dz 释义三件套），装词
# 条与释义，手写有界解析零依赖抽纯文本。
# 缺兄弟文件、索引对账不过不认；.idx/
# .dict/.syn 单独出现不认（无词典头定
# 类，防与 .ifo 展开重复）。
STARDICT_SUFFIXES = (".ifo",)
# DSL 词典后缀（ADR-938）：.dsl 是
# ABBYY Lingvo / GoldenDict 词典源
# 文本（顶格词头 + tab 缩进释义、
# [m1]/[b] 等标记），.dsl.dz 是其
# dictzip 压缩形，手写有界解析零依
# 赖抽纯文本。判定一律 name.lower()
# .endswith（.dsl.dz 的 suffix 是
# .dz）；.ann 注释文件与资源文件不
# 单独收，#INCLUDE 不跟随。
DSL_SUFFIXES = (".dsl", ".dsl.dz")
# dictd 词典后缀（ADR-939）：.index 是
# dictd 词典索引头（同目录同主干 .dict/
# .dict.dz 释义两件套，索引行是词头 +
# dictd base64 偏移/长度），装词条与释
# 义，手写有界解析零依赖抽纯文本。缺兄
# 弟文件、索引行形不对不认；.dict/
# .dict.dz 单独出现不认（无索引头定类，
# 防与 .index 展开重复；.index 是泛用
# 后缀，靠兄弟文件与索引行形双重对账
# 才认）。
DICTD_SUFFIXES = (".index",)
# XDXF 词典后缀（ADR-940）：.xdxf 是
# XML 词典交换格式（GoldenDict 经典
# 词典格式，lexicon 装 ar 词条、k 词
# 头、def 释义，visual/logical 两形），
# .xdxf.dz 是其 dictzip 压缩形，stdlib
# ElementTree 有界解析零依赖抽纯文本。
# 判定一律 name.lower().endswith
# （.xdxf.dz 的 suffix 是 .dz）；根不是
# xdxf 不认，缩略语全称表与 description
# 元数据不进正文。
XDXF_SUFFIXES = (".xdxf", ".xdxf.dz")
# TBX 术语库后缀（ADR-941）：.tbx 是
# ISO 30042 术语库交换格式（翻译工
# 具与术语管理系统通用，martif 旧代
# termEntry/langSet/tig 与 tbx 新代
# conceptEntry/langSec/termSec 两形），
# stdlib ElementTree 有界解析零依赖
# 抽纯文本。判定一律
# name.lower().endswith；根不是
# martif/tbx 不认，文件头元数据除标
# 题外不进正文。
TBX_SUFFIXES = (".tbx",)
# TEI 学术文本后缀（ADR-942）：.tei 是
# TEI P5 学术编辑/语料交换格式（数字
# 人文与古籍语料通用，teiHeader 元数
# 据 + text 正文两段，teiCorpus 装多
# 篇），stdlib ElementTree 有界解析零
# 依赖抽纯文本。判定一律
# name.lower().endswith；根不是
# TEI/teiCorpus 不认，页眉元数据除标
# 题外不进正文。.tei.xml 仍走 .xml 结
# 构化口径，不在此列。
TEI_SUFFIXES = (".tei",)
# DITA 技术文档后缀（ADR-943）：.dita
# 是 OASIS DITA 主题（topic/concept/
# task/reference/glossentry 等，技术写
# 作与产品文档通用），.ditamap 是其地
# 图（bookmap 同形，topicref 组织主
# 题），stdlib ElementTree 有界解析零
# 依赖抽纯文本。判定一律
# name.lower().endswith；根不是 DITA
# 主题/地图（含 class 特化形）不认，
# prolog 元数据与 related-links 导航
# 不进正文，topicref 外链主题不跟随。
DITA_SUFFIXES = (".dita", ".ditamap")
# JATS 期刊论文后缀（ADR-944）：.nxml
# 是 NISO JATS 期刊论文交换格式
# （PubMed Central 全文库通用，
# article 前置元数据/正文/后置三段，
# BITS 书形 book 同构），stdlib
# ElementTree 有界解析零依赖抽纯文
# 本。判定一律
# name.lower().endswith；根不是
# article/book 不认，期刊与作者等
# 元数据除题名/摘要外不进正文。
# .xml 仍走结构化口径，不在此列。
JATS_SUFFIXES = (".nxml",)
# DocBook 文档后缀（ADR-945）：.dbk
# 是 DocBook 技术文档/书籍的专用
# 扩展名（OASIS DocBook 5 命名空间
# 形与 DocBook 4 无命名空间形同
# 认，book/article/chapter/section
# 等根），stdlib ElementTree 有界
# 解析零依赖抽纯文本。判定一律
# name.lower().endswith；根不是
# DocBook 文档根不认，info 里除题
# 名/摘要外作者等元数据不进正文。
# .xml 已走结构化口径（ADR-926），
# 与其它 XML 导入冲突，不在此列，
# 只认专用扩展名 .dbk。
DOCBOOK_SUFFIXES = (".dbk",)
# AbiWord 文档后缀（ADR-946）：.abw
# 是 AbiWord 字处理器的原生 XML 文档
# （abiword 根、metadata 元数据、
# section 里的 p/c 段落与字符运行），
# .zabw 是其 gzip 压缩形；stdlib
# ElementTree 有界解析零依赖抽纯文
# 本。判定一律 name.lower().endswith；
# 根不是 abiword 不认，metadata 只
# 取 dc.title 作卷首、作者等元数据不
# 进正文，styles/lists/data 图片数
# 据不进正文。.xml 已走结构化口径
# （ADR-926），只认专用扩展名。
ABIWORD_SUFFIXES = (".abw", ".zabw")
# GraphML 图后缀（ADR-947）：.graphml
# 是图交换标准格式（graphml 根、key
# 声明属性、graph 里 node/edge 以
# data 载标签，yEd 的 y:NodeLabel/
# y:EdgeLabel 同认），stdlib
# ElementTree 有界解析零依赖抽纯文
# 本。判定一律 name.lower().endswith；
# 根不是 graphml 不认，数值/颜色等非
# 文本属性与坐标不进正文。.xml 已走
# 结构化口径（ADR-926），只认专用扩
# 展名 .graphml。
GRAPHML_SUFFIXES = (".graphml",)
# GEDCOM 家谱后缀（ADR-948）：.ged
# 是家谱交换标准格式（HEAD 头、INDI
# 人物/FAM 家庭/NOTE 备注记录，行格
# 式「层级 [@引用@] 标签 值」），行
# 解析零依赖抽纯文本。判定一律
# name.lower().endswith；首条记录不
# 是 HEAD 不认，软件信息/提交者等元
# 数据不进正文。只认专用扩展名
# .ged。
GEDCOM_SUFFIXES = (".ged",)
# GeoJSON/TopoJSON 地理数据后缀
# （ADR-949）：.geojson 是地理数据
# 交换标准格式（FeatureCollection/
# Feature 的 properties 载地名与
# 说明），.topojson 是其拓扑压缩
# 形（Topology 的 objects 图层），
# 有界 JSON 解析零依赖抽纯文本。判
# 定一律 name.lower().endswith；后
# 缀与内容形不符不认，坐标/样式/
# 机器 id 不进正文。.json 已走结
# 构化口径（ADR-926），只认专用扩
# 展名。
GEOJSON_SUFFIXES = (".geojson", ".topojson")
# OSM 地图数据后缀（ADR-950）：
# .osm 是 OpenStreetMap 地图数
# 据交换格式（node/way/relation
# 以 tag 键值对载地名与说明），
# XML 解析零依赖抽纯文本。判定
# 一律 name.lower().endswith；
# 根不是 osm/osmChange 不认，坐
# 标/引用/分类代码/编辑元数据
# 不进正文。.xml 已走结构化口径
# （ADR-926），只认专用扩展名。
OSM_SUFFIXES = (".osm",)
# GML 地理标记后缀（ADR-951）：
# .gml 是 OGC 地理标记交换格式
# （FeatureCollection/featureMember
# 包要素，gml:name/description 与
# 应用 schema 属性元素载地名说
# 明），XML 解析零依赖抽纯文本。
# 判定一律 name.lower().endswith；
# 根不是 FeatureCollection/成员容
# 器/单个要素形不认，几何/机器
# id/样式元数据不进正文。.xml 已
# 走结构化口径（ADR-926），只认
# 专用扩展名。
GML_SUFFIXES = (".gml",)
# DBF 属性表后缀（ADR-952）：
# .dbf 是 dBASE 表格、也是
# Shapefile 的属性表（同名 .shp
# 几何旁的 .dbf 以定宽字段记录
# 载地名说明），定宽记录解析零
# 依赖抽纯文本。判定一律
# name.lower().endswith；表头/
# 字段描述不合 dBASE 形不认，数
# 值/日期/逻辑/备注指针/机器
# id 不进正文。只认专用扩展名。
DBF_SUFFIXES = (".dbf",)
# TCX 运动记录后缀（ADR-953）：
# .tcx 是 Garmin Training Center
# 运动记录交换格式（Activity 的
# Notes、Course 的 Name/Notes 与
# CoursePoint、Workout 的 Name/
# Step 载活动名与备注），XML 解析
# 零依赖抽纯文本。判定一律
# name.lower().endswith；根不是
# TrainingCenterDatabase 不认，
# 轨迹点数值/设备与作者元数据/
# 厂商扩展不进正文。.xml 已走结
# 构化口径（ADR-926），只认专用
# 扩展名。
TCX_SUFFIXES = (".tcx",)
# HWPX 文档后缀（ADR-954）：
# .hwpx 是 Hancom Hangul 的
# OWPML 文档（韩国办公软件的开放
# 格式，zip 容器，Contents/
# section*.xml 的 hp:p/hp:t 载正
# 文、content.hpf 载题名与节
# 序），zip+XML 解析零依赖抽纯文
# 本。判定一律
# name.lower().endswith；包内无
# section 成员或节根不是 sec 不
# 认，样式/预览截断文本/页眉页
# 脚/脚注/公式脚本不进正文。旧
# 二进制 .hwp 不认，只认专用扩展
# 名。
HWPX_SUFFIXES = (".hwpx",)
# Scribus 排版文档后缀（ADR-956）：
# .sla 是 Scribus 桌面排版的 XML
# 文档（1.3 起 SCRIBUSUTF8NEW、
# 更早 SCRIBUSUTF8/SCRIBUS，旧扩
# 展名 .scd），正文在 PAGEOBJECT
# 文本框的 StoryText/ITEXT CH 属
# 性里，ElementTree 零依赖抽纯文
# 本。判定一律 name.lower()-
# .endswith；根不是 Scribus 三形
# 或无 DOCUMENT 不认，母版页对
# 象/样式/颜色/字体定义不进正
# 文。gzip 压缩的 .sla.gz 内层无
# 类不猜（同单文件压缩口径），只
# 认专用扩展名。
SCRIBUS_SUFFIXES = (".sla", ".scd")
# Krita 文档后缀（ADR-957）：
# .kra 是 Krita 绘画的原生文档
# （.krz 是同容器不带合并预览的
# 形），zip 容器：maindoc.xml 载
# 画布与图层树、documentinfo.xml
# 载题名与摘要，文字形状在形状/
# 矢量图层的 content.svg 里，
# zip+XML 解析零依赖抽纯文本。
# 判定一律 name.lower().endswith；
# 包内无 maindoc.xml 或根不是
# DOC/IMAGE 不认，图层名/像素数
# 据/合并预览不进正文。只认专用
# 扩展名。
KRITA_SUFFIXES = (".kra", ".krz")
# KiCad 设计文件后缀（ADR-958）：
# .kicad_sch 原理图、.kicad_pcb
# PCB、.kicad_sym 符号库、
# .kicad_mod 封装，都是 S 表达
# 式纯文本，标题栏/文字/标签/
# 元件值与说明可零依赖抽纯文
# 本。判定一律 name.lower()-
# .endswith；后缀与根节点不符
# 整份拒绝，库定义/位号/坐标/
# 几何不进正文。只认专用扩展
# 名。
KICAD_SUFFIXES = (".kicad_sch", ".kicad_pcb", ".kicad_sym", ".kicad_mod")
# FreeCAD 文档后缀（ADR-959）：
# .FCStd 是 FreeCAD 三维建模的
# 原生文档，zip 容器：
# Document.xml 载对象树与属性
# （标签/注释/标注文字/电子表
# 格文字格），形状 .brp 与视图
# GuiDocument.xml 不读。判定一
# 律 name.lower().endswith；包
# 内无 Document.xml 或根不是
# Document 不认，自动标签（与
# 对象内部名相同）/几何/公式不
# 进正文。只认专用扩展名。
FREECAD_SUFFIXES = (".fcstd",)
# GIMP 文档后缀（ADR-960）：
# .xcf 是 GIMP 的原生图像文
# 档，文字图层文字与图像注释
# 存寄生虫，像素瓦片不读。判
# 定一律 name.lower().endswith；
# 头不是 gimp xcf、没有文字图
# 层不认，图层名/通道/路径不
# 进正文。压缩形 .xcf.gz 等与
# CinePaint 的 v100 起不认。
GIMP_SUFFIXES = (".xcf",)
# InDesign IDML 文档后缀
# （ADR-961）：.idml 是 Adobe
# InDesign 的开放交换包（zip
# 容器，mimetype 定类、
# designmap.xml 索引跨页与故
# 事），正文在 Stories/ 的故
# 事 XML 里，zip+XML 解析零依
# 赖抽纯文本。判定一律
# name.lower().endswith；包形
# 不符（mimetype/designmap/
# 故事缺一）不认，母版页故事/
# 样式/字体/几何不进正文。只
# 认专用扩展名，.indd 专有二
# 进制不认。
IDML_SUFFIXES = (".idml",)
# Illustrator 文档后缀
# （ADR-962）：.ai 是 Adobe
# Illustrator 原生文档、.ait
# 是其模板同容器。现代形是
# PDF 兼容包（%PDF- 头、画板
# 即 PDF 页、私有编辑数据在
# PieceInfo 流里），旧版
# （3–8）形是 PostScript
# （%!PS 头、文本 Tx/TX 算
# 子）；按文件头分发到 PDF
# （ADR-873）/PostScript
# （ADR-918）展开单点，私有
# 数据从不读。判定一律
# name.lower().endswith；头
# 形不符不认，未勾 PDF 兼容/
# 文字已转曲读不出文字。只认
# 专用扩展名。
ILLUSTRATOR_SUFFIXES = (".ai", ".ait")
# MindManager 导图后缀
# （ADR-963）：.mmap 是
# MindManager 原生导图、.mmat
# 是其模板同容器（zip 包、
# Document.xml 是导图本体，
# 主题树 Text/@PlainText 与
# Notes XHTML 备注）；.xmmap/
# .xmmat 是同一 XML 裸存。判
# 定一律 name.lower()-
# .endswith；根不是 Map、没有
# 主题文字不认，样式/图标/任
# 务/附件不进正文。只认专用
# 扩展名。
MMAP_SUFFIXES = (".mmap", ".mmat", ".xmmap", ".xmmat")
# SimpleMind 导图后缀
# （ADR-964）：.smmx 是
# SimpleMind 原生导图（zip 包、
# document/mindmap.xml 是导图
# 本体，topics 扁平列表靠
# @parent 指回 @id、主题文字在
# @text），同一 XML 裸存同认。
# 判定一律 name.lower()-
# .endswith；根形不符、没有主
# 题文字不认，样式/图标/位置/
# 附件不进正文。只认专用扩展名。
SMMX_SUFFIXES = (".smmx",)
# CmapTools 概念图后缀
# （ADR-965）：.cxl 是
# CmapTools 概念图的 XML 交换
# 形（根 cmap、map 内 concept/
# linking-phrase/connection 三
# 表靠 id 互指，命题是概念—连
# 接词—概念）。判定一律
# name.lower().endswith；根形
# 不符、没有概念文字不认，样
# 式/位置/资源链接不进正文。
# 只认专用扩展名，.cmap 专有
# 二进制不认。
CXL_SUFFIXES = (".cxl",)
# GEXF 图后缀（ADR-966）：.gexf 是
# Gephi 的图交换 XML 形（根 gexf、
# graph 内 nodes/edges 靠 id 互指，
# 文字在 node/edge 的 @label 与
# attributes 声明的 attvalues）。
# 判定一律 name.lower().endswith；
# 根不是 gexf、没有节点/边文字不
# 认，数值/颜色/坐标/viz 不进正
# 文。只认专用扩展名 .gexf。
GEXF_SUFFIXES = (".gexf",)
# XGMML 图后缀（ADR-967）：.xgmml
# 是 Cytoscape 的图交换 XML 形
# （根 graph 带 @label/@directed，
# node/edge 靠 id 互指，文字在
# @label 与 att 属性）。判定一律
# name.lower().endswith；根不是
# graph、没有节点/边文字不认，
# 数值/图形不进正文。只认专用
# 扩展名 .xgmml。
XGMML_SUFFIXES = (".xgmml",)
# TGF 图后缀（ADR-968）：.tgf 是
# Trivial Graph Format 纯文本图
# 形（# 单独一行分隔：上段节点
# 表「id 标签」、下段边表「源
# 目标 标签」，靠 id 互指）。
# 判定一律 name.lower().endswith；
# 没有节点行、没有节点/边文字
# 不认，id 本身不进正文。只认
# 专用扩展名 .tgf。
TGF_SUFFIXES = (".tgf",)
# entered 是同步判定：页数与抽出文字量封顶
# （同文件夹扫描预算口径，超限只取前部）。
_MAX_PDF_PAGES = 2000
_MAX_PDF_TEXT_CHARS = 16_000_000
_MAX_ZIP_MEMBER_BYTES = 64 * 1024 * 1024
_MAX_ZIP_TOTAL_BYTES = 64 * 1024 * 1024
_ZIP_CACHE_MAX_AGE = 7 * 24 * 3600


def file_url_to_path(url: object) -> str:
    """file:// URL → 本地路径；不认回空串。

    unquote 还原、Windows 盘符/UNC 口径与桥接拖放
    _dropped_file_path、剪贴板 _clipboard_file_path 一致。
    """
    if not isinstance(url, str) or not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme.lower() != "file":
        return ""
    file_path = unquote(parsed.path)
    if parsed.netloc and parsed.netloc.lower() != "localhost":
        file_path = f"//{parsed.netloc}{file_path}"
    elif len(file_path) >= 3 and file_path[0] == "/" and file_path[2] == ":":
        file_path = file_path[1:]
    return file_path


def _kind_for_name(name: str) -> str:
    lowered = name.lower()
    for kind, suffixes in IMPORT_KIND_SUFFIXES.items():
        if lowered.endswith(suffixes):
            return kind
    return ""


def single_compressed_kind(name: str) -> tuple[str, str]:
    """单文件压缩名 → (kind, 内层文件名)，不认回 ("", "")。

    只认「可认后缀 + .gz/.bz2/.xz/.Z/.lzma」一层：
    text.txt.gz
    是文本，foo.gz / foo.dat.gz 内层无类不猜，
    text.txt.gz.gz 双层不递归。内层名取 basename
    原样大小写（解压缓存里看到的还是原名）。
    """
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    lowered = base.lower()
    for suffix in SINGLE_COMPRESSED_SUFFIXES:
        if lowered.endswith(suffix):
            inner = base[: -len(suffix)]
            kind = _kind_for_name(inner)
            if kind:
                return kind, inner
            return "", ""
    return "", ""


def _expand_folder(root: Path, budget: list[int]) -> list[tuple[str, str]]:
    """展开一个文件夹 → [(kind, file_url)]（排序后、未封顶）。

    budget 是单元素列表作可变计数器：全部文件夹共享
    4096 个目录项预算，看完即停、回已收集部分。
    """
    found: list[tuple[int, tuple, str, str]] = []
    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack and budget[0] > 0:
        directory, depth = stack.pop()
        try:
            entries = list(os.scandir(directory))
        except OSError:
            continue
        for entry in entries:
            if budget[0] <= 0:
                break
            budget[0] -= 1
            if entry.name.startswith("."):
                continue
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if depth < _MAX_DEPTH:
                        stack.append((Path(entry.path), depth + 1))
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
            except OSError:
                continue
            kind = _kind_for_name(entry.name)
            path = Path(entry.path)
            try:
                rel = path.relative_to(root).as_posix()
            except ValueError:
                rel = entry.name
            key = natural_sort_key(rel)
            if kind:
                found.append((depth, key, kind, path.as_uri()))
                continue
            if entry.name.lower().endswith(ARCHIVE_SUFFIXES):
                # ADR-869：夹内压缩包同顶层口径展开，成员
                # 占压缩包的位置（同 depth+key，稳定排序
                # 保持包内深度+自然序），扫描共用预算。
                expand = (
                    _expand_zip
                    if entry.name.lower().endswith(ZIP_SUFFIXES)
                    else _expand_tar
                )
                for member_kind, member_url in expand(path, budget):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(EPUB_SUFFIXES):
                # ADR-870：夹内电子书同顶层口径展开，
                # 章节占电子书的位置、阅读序保持。
                for member_kind, member_url in _expand_epub(path, budget):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(OFFICE_SUFFIXES):
                # ADR-871：夹内办公文档同顶层口径展开，
                # 抽出的文本占文档在夹内排序中的位置。
                for member_kind, member_url in _expand_office(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(RICH_TEXT_SUFFIXES):
                # ADR-872：夹内网页/RTF 同顶层口径展开，
                # 抽出的文本占原文件在夹内排序中的位置。
                for member_kind, member_url in _expand_rich_text(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(PDF_SUFFIXES):
                # ADR-873：夹内 PDF 同顶层口径展开，
                # 抽出的文本占原文件在夹内排序中的位置。
                for member_kind, member_url in _expand_pdf(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(SUBTITLE_SUFFIXES):
                # ADR-874：夹内字幕同顶层口径展开，
                # 抽出的台词占原文件在夹内排序中的位置。
                for member_kind, member_url in _expand_subtitle(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(LYRICS_SUFFIXES):
                # ADR-876：夹内歌词同顶层口径展开，
                # 抽出的歌词占原文件在夹内排序中的位置。
                for member_kind, member_url in _expand_lyrics(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(TABLE_SUFFIXES):
                # ADR-876：夹内表格同顶层口径展开，
                # 抽出的单元格占原文件在夹内排序中的位置。
                for member_kind, member_url in _expand_table(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(MAIL_SUFFIXES):
                # ADR-877：夹内邮件同顶层口径展开，
                # 抽出的正文占原文件在夹内排序中的位置。
                for member_kind, member_url in _expand_mail(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(FB2_SUFFIXES):
                # ADR-878：夹内 FictionBook 同顶层
                # 口径展开，抽出的正文占原文件位置。
                for member_kind, member_url in _expand_fb2(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(WEB_ARCHIVE_SUFFIXES):
                # ADR-879：夹内网页存档同顶层口径
                # 展开，抽出的正文占原文件位置。
                for member_kind, member_url in _expand_web_archive(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(NOTEBOOK_SUFFIXES):
                # ADR-880：夹内笔记本同顶层口径
                # 展开，抽出的正文占原文件位置。
                for member_kind, member_url in _expand_notebook(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(OUTLINE_SUFFIXES):
                # ADR-882：夹内大纲/思维导图同顶
                # 层口径展开，抽出的节点文字占原
                # 文件位置。
                for member_kind, member_url in _expand_outline(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(GETTEXT_SUFFIXES):
                # ADR-883：夹内 gettext 翻译文件
                # 同顶层口径展开，抽出的句子占原
                # 文件位置。
                for member_kind, member_url in _expand_gettext(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(BIBLIOGRAPHY_SUFFIXES):
                # ADR-884：夹内文献库同顶层口径
                # 展开，抽出的条目文字占原文件
                # 位置。
                for member_kind, member_url in _expand_bibliography(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(CALENDAR_CARD_SUFFIXES):
                # ADR-885：夹内日历/名片同顶层口
                # 径展开，抽出的条目文字占原文件
                # 位置。
                for member_kind, member_url in _expand_calendar_card(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(MARKUP_SUFFIXES):
                # ADR-886：夹内标记文本同顶层口
                # 径展开，抽出的正文占原文件位置。
                for member_kind, member_url in _expand_markup(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(SCREENPLAY_SUFFIXES):
                # ADR-887：夹内剧本同顶层口径展
                # 开，抽出的正文占原文件位置。
                for member_kind, member_url in _expand_screenplay(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(MIDI_SUFFIXES):
                # ADR-895：夹内 MIDI 同顶层口径
                # 展开，抽出的歌词占原文件位置。
                for member_kind, member_url in _expand_midi(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(OFD_SUFFIXES):
                # ADR-896：夹内 OFD 同顶层口径展开，
                # 抽出的正文占原文件位置。
                for member_kind, member_url in _expand_ofd(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(MOBI_SUFFIXES):
                # ADR-897：夹内 MOBI 同顶层口径展开，
                # 抽出的正文占原文件位置。
                for member_kind, member_url in _expand_mobi(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(XLIFF_SUFFIXES):
                # ADR-900：夹内 XLIFF/TMX 翻译文件
                # 同顶层口径展开，抽出的句子占原
                # 文件位置。
                for member_kind, member_url in _expand_xliff(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(FEED_SUFFIXES):
                # ADR-902：夹内 RSS/Atom/RDF 订阅
                # 源同顶层口径展开，抽出的标题与
                # 正文占原文件位置。
                for member_kind, member_url in _expand_feed(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(ENEX_SUFFIXES):
                # ADR-903：夹内 .enex 笔记导出同顶
                # 层口径展开，抽出的标题与正文占
                # 原文件位置。
                for member_kind, member_url in _expand_enex(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(XPS_SUFFIXES):
                # ADR-904：夹内 .xps/.oxps 版式文
                # 档同顶层口径展开，抽出的正文占
                # 原文件位置。
                for member_kind, member_url in _expand_xps(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(ANKI_SUFFIXES):
                # ADR-905：夹内 .apkg/.colpkg 卡
                # 组同顶层口径展开，抽出的卡片文
                # 字占原文件位置。
                for member_kind, member_url in _expand_anki(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(LEGACY_OFFICE_SUFFIXES):
                # ADR-906：夹内旧版 Office 同顶层
                # 口径展开，抽出的正文占原文件位
                # 置。
                for member_kind, member_url in _expand_legacy_office(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(MSG_SUFFIXES):
                # ADR-907：夹内 Outlook 邮件同顶
                # 层口径展开，抽出的主题与正文占
                # 原文件位置。
                for member_kind, member_url in _expand_msg(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(VISIO_SUFFIXES):
                # ADR-911：夹内 Visio 绘图同顶层
                # 口径展开，抽出的形状文字占原
                # 文件位置。
                for member_kind, member_url in _expand_visio(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(DIAGRAM_SUFFIXES):
                # ADR-912：夹内图表同顶层口径展
                # 开，抽出的标签文字占原文件位
                # 置。
                for member_kind, member_url in _expand_diagram(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(DXF_SUFFIXES):
                # ADR-913：夹内 CAD 图纸同顶层口
                # 径展开，抽出的标注文字占原文件
                # 位置。
                for member_kind, member_url in _expand_dxf(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(GEO_SUFFIXES):
                # ADR-914：夹内地理标注同顶层口
                # 径展开，抽出的名称与说明占原
                # 文件位置。
                for member_kind, member_url in _expand_geo(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(PLAYLIST_SUFFIXES):
                # ADR-915：夹内播放列表同顶层口
                # 径展开，抽出的曲目文字占原文件
                # 位置。
                for member_kind, member_url in _expand_playlist(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(SCORE_SUFFIXES):
                # ADR-916：夹内乐谱同顶层口径展
                # 开，抽出的歌词文字占原文件位
                # 置。
                for member_kind, member_url in _expand_score(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(LOCALIZATION_SUFFIXES):
                # ADR-917：夹内本地化翻译同顶层
                # 口径展开，抽出的文案占原文件
                # 位置。
                for member_kind, member_url in _expand_localization(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(POSTSCRIPT_SUFFIXES):
                # ADR-918：夹内 PostScript 同顶
                # 层口径展开，抽出的正文占原文
                # 件位置。
                for member_kind, member_url in _expand_postscript(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(AUDIO_SUFFIXES):
                # ADR-919：夹内音频同顶层口径
                # 展开，抽出的歌词占原文件位置。
                for member_kind, member_url in _expand_audio(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(VIDEO_SUFFIXES):
                # ADR-920：夹内视频同顶层口径
                # 展开，抽出的字幕占原文件位置。
                for member_kind, member_url in _expand_video(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(IMAGE_SUFFIXES):
                # ADR-921：夹内图片同顶层口径
                # 展开，抽出的说明占原文件位置。
                for member_kind, member_url in _expand_image(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(MODEL_SUFFIXES):
                # ADR-922：夹内 3D 模型同顶层
                # 口径展开，抽出的名称占原文
                # 件位置。
                for member_kind, member_url in _expand_model(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(DESIGN_SUFFIXES):
                # ADR-923：夹内设计稿同顶层口径
                # 展开，抽出的界面文字占原文件
                # 位置。
                for member_kind, member_url in _expand_design(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(BOARD_SUFFIXES):
                # ADR-924：夹内白板同顶层口径
                # 展开，抽出的文字占原文件位
                # 置。
                for member_kind, member_url in _expand_board(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(DATABASE_SUFFIXES):
                # ADR-925：夹内数据库同顶层口
                # 径展开，抽出的文字占原文件
                # 位置。
                for member_kind, member_url in _expand_database(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(STRUCTURED_SUFFIXES):
                # ADR-926：夹内结构化数据同顶
                # 层口径展开，抽出的文字占原
                # 文件位置。
                for member_kind, member_url in _expand_structured(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(PLATFORM_SUFFIXES):
                # ADR-927：夹内平台条目同顶层
                # 口径展开，抽出的文字占原文
                # 件位置。
                for member_kind, member_url in _expand_platform(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(PACKAGE_SUFFIXES):
                # ADR-929：夹内系统安装包同顶层口
                # 径展开，成员占安装包在夹内排序
                # 中的位置，扫描共用预算。
                for member_kind, member_url in _expand_package(path, budget):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(ISO_SUFFIXES):
                # ADR-930：夹内 ISO 镜像同顶层口径
                # 展开，成员占镜像在夹内排序中的
                # 位置，扫描共用预算。
                for member_kind, member_url in _expand_iso(path, budget):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(CAB_SUFFIXES):
                # ADR-931：夹内 Cabinet 包同顶层口径
                # 展开，成员占包在夹内排序中的位置，
                # 扫描共用预算。
                for member_kind, member_url in _expand_cab(path, budget):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(XAR_SUFFIXES):
                # ADR-932：夹内 XAR 包同顶层口径展开，
                # 成员占包在夹内排序中的位置，扫描
                # 共用预算。
                for member_kind, member_url in _expand_xar(path, budget):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(SEVENZIP_SUFFIXES):
                # ADR-933：夹内 7z 包同顶层口径展开，
                # 成员占包在夹内排序中的位置，扫描
                # 共用预算。
                for member_kind, member_url in _expand_7z(path, budget):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(AR_CPIO_SUFFIXES):
                # ADR-934：夹内 ar/cpio 归档同顶层
                # 口径展开，成员占归档在夹内排序
                # 中的位置，扫描共用预算。
                for member_kind, member_url in _expand_ar_cpio(path, budget):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(MDICT_SUFFIXES):
                # ADR-936：夹内 MDict 词典同顶层
                # 口径展开，抽出的词条占原文件
                # 位置。
                for member_kind, member_url in _expand_mdict(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(STARDICT_SUFFIXES):
                # ADR-937：夹内 StarDict 词典同
                # 顶层口径展开（兄弟文件同目录
                # 读取），抽出的词条占原文件位
                # 置；.idx/.dict/.syn 本身不单独
                # 收，防重复。
                for member_kind, member_url in _expand_stardict(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(DSL_SUFFIXES):
                # ADR-938：夹内 DSL 词典同顶层口
                # 径展开，抽出的词条占原文件位
                # 置。
                for member_kind, member_url in _expand_dsl(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(DICTD_SUFFIXES):
                # ADR-939：夹内 dictd 词典同顶层
                # 口径展开（兄弟文件同目录读
                # 取），抽出的词条占原文件位置；
                # .dict/.dict.dz 本身不单独收，
                # 防重复。
                for member_kind, member_url in _expand_dictd(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(XDXF_SUFFIXES):
                # ADR-940：夹内 XDXF 词典同顶层
                # 口径展开，抽出的词条占原文件
                # 位置。
                for member_kind, member_url in _expand_xdxf(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(TBX_SUFFIXES):
                # ADR-941：夹内 TBX 术语库同顶
                # 层口径展开，抽出的术语占原文
                # 件位置。
                for member_kind, member_url in _expand_tbx(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(TEI_SUFFIXES):
                # ADR-942：夹内 TEI 文本同顶层
                # 口径展开，抽出的正文占原文件
                # 位置。
                for member_kind, member_url in _expand_tei(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(DITA_SUFFIXES):
                # ADR-943：夹内 DITA 文档同顶
                # 层口径展开，抽出的正文占原文
                # 件位置。
                for member_kind, member_url in _expand_dita(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(JATS_SUFFIXES):
                # ADR-944：夹内 JATS 论文同顶
                # 层口径展开，抽出的正文占原文
                # 件位置。
                for member_kind, member_url in _expand_jats(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(DOCBOOK_SUFFIXES):
                # ADR-945：夹内 DocBook 文档
                # 同顶层口径展开，抽出的正文
                # 占原文件位置。
                for member_kind, member_url in _expand_docbook(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(ABIWORD_SUFFIXES):
                # ADR-946：夹内 AbiWord 文档
                # 同顶层口径展开，抽出的正文
                # 占原文件位置。
                for member_kind, member_url in _expand_abiword(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(GRAPHML_SUFFIXES):
                # ADR-947：夹内 GraphML 图同
                # 顶层口径展开，抽出的正文占
                # 原文件位置。
                for member_kind, member_url in _expand_graphml(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(GEDCOM_SUFFIXES):
                # ADR-948：夹内 GEDCOM 家谱
                # 同顶层口径展开，抽出的正文
                # 占原文件位置。
                for member_kind, member_url in _expand_gedcom(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(GEOJSON_SUFFIXES):
                # ADR-949：夹内 GeoJSON 地理
                # 数据同顶层口径展开，抽出的
                # 正文占原文件位置。
                for member_kind, member_url in _expand_geojson(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(OSM_SUFFIXES):
                # ADR-950：夹内 OSM 地图数据
                # 同顶层口径展开，抽出的正文
                # 占原文件位置。
                for member_kind, member_url in _expand_osm(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(GML_SUFFIXES):
                # ADR-951：夹内 GML 地理标记
                # 同顶层口径展开，抽出的正文
                # 占原文件位置。
                for member_kind, member_url in _expand_gml(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(DBF_SUFFIXES):
                # ADR-952：夹内 DBF 属性表同
                # 顶层口径展开，抽出的正文占
                # 原文件位置。
                for member_kind, member_url in _expand_dbf(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(TCX_SUFFIXES):
                # ADR-953：夹内 TCX 运动记录
                # 同顶层口径展开，抽出的正文
                # 占原文件位置。
                for member_kind, member_url in _expand_tcx(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(HWPX_SUFFIXES):
                # ADR-954：夹内 HWPX 文档同
                # 顶层口径展开，抽出的正文占
                # 原文件位置。
                for member_kind, member_url in _expand_hwpx(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(SCRIBUS_SUFFIXES):
                # ADR-956：夹内 Scribus 文档
                # 同顶层口径展开，抽出的正文
                # 占原文件位置。
                for member_kind, member_url in _expand_scribus(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(KRITA_SUFFIXES):
                # ADR-957：夹内 Krita 文档同
                # 顶层口径展开，抽出的正文占
                # 原文件位置。
                for member_kind, member_url in _expand_krita(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(KICAD_SUFFIXES):
                # ADR-958：夹内 KiCad 设计
                # 文件同顶层口径展开，抽出
                # 的正文占原文件位置。
                for member_kind, member_url in _expand_kicad(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(FREECAD_SUFFIXES):
                # ADR-959：夹内 FreeCAD 文
                # 档同顶层口径展开，抽出的
                # 正文占原文件位置。
                for member_kind, member_url in _expand_freecad(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(GIMP_SUFFIXES):
                # ADR-960：夹内 GIMP 文档
                # 同顶层口径展开，抽出的正
                # 文占原文件位置。
                for member_kind, member_url in _expand_gimp(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(IDML_SUFFIXES):
                # ADR-961：夹内 IDML 文档
                # 同顶层口径展开，抽出的正
                # 文占原文件位置。
                for member_kind, member_url in _expand_idml(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(ILLUSTRATOR_SUFFIXES):
                # ADR-962：夹内 Illustrator
                # 文档同顶层口径展开，抽出
                # 的正文占原文件位置。
                for member_kind, member_url in _expand_illustrator(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(MMAP_SUFFIXES):
                # ADR-963：夹内 MindManager
                # 导图同顶层口径展开，抽出
                # 的正文占原文件位置。
                for member_kind, member_url in _expand_mmap(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(SMMX_SUFFIXES):
                # ADR-964：夹内 SimpleMind
                # 导图同顶层口径展开，抽出
                # 的正文占原文件位置。
                for member_kind, member_url in _expand_smmx(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(CXL_SUFFIXES):
                # ADR-965：夹内 CmapTools
                # 概念图同顶层口径展开，抽
                # 出的正文占原文件位置。
                for member_kind, member_url in _expand_cxl(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(GEXF_SUFFIXES):
                # ADR-966：夹内 GEXF 图同
                # 顶层口径展开，抽出的正
                # 文占原文件位置。
                for member_kind, member_url in _expand_gexf(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(XGMML_SUFFIXES):
                # ADR-967：夹内 XGMML 图
                # 同顶层口径展开，抽出的
                # 正文占原文件位置。
                for member_kind, member_url in _expand_xgmml(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            if entry.name.lower().endswith(TGF_SUFFIXES):
                # ADR-968：夹内 TGF 图同
                # 顶层口径展开，抽出的正
                # 文占原文件位置。
                for member_kind, member_url in _expand_tgf(path):
                    found.append((depth, key, member_kind, member_url))
                continue
            # ADR-868：夹内单文件压缩同口径解压收下。
            expanded = _expand_single_compressed(path)
            if expanded:
                member_kind, member_url = expanded[0]
                found.append((depth, key, member_kind, member_url))
    found.sort(key=lambda item: (item[0], item[1]))
    return [(kind, url) for _depth, _key, kind, url in found]


def _zip_member_name(info: zipfile.ZipInfo) -> str:
    """成员名还原：无 UTF-8 标记的旧包按 GBK 试解。

    zipfile 对无标记成员按 cp437 解码，中文 Windows
    打包工具写的 GBK 文件名会变乱码；能按 GBK 还原
    就用还原名（预览里看到的才是原名），还原失败
    保留 zipfile 的解码结果。
    """
    name = info.filename
    if info.flag_bits & 0x800:
        return name
    try:
        return name.encode("cp437").decode("gbk")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name


def _archive_member_rel(
    name: str, max_depth: int = _MAX_DEPTH
) -> tuple[str, ...] | None:
    """成员名 → 安全相对路径段，不合口径回 None。

    绝对路径、``..``、空段、隐藏段（含 __MACOSX 的
    ``._`` 资源叉）一律拒绝；深度与文件夹同口径
    （至多 4 层子目录）。tar 的 ``./`` 前缀（GNU tar
    常见形）归一剥掉，剥完为空拒绝。
    """
    normalized = name.replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    if not normalized or normalized.startswith("/") or normalized.endswith("/"):
        return None
    parts = tuple(normalized.split("/"))
    if len(parts) - 1 > max_depth:
        return None
    for part in parts:
        if not part or part in (".", "..") or part.startswith("."):
            return None
    return parts


def _zip_cache_dir(
    archive: Path, root_name: str = "typetype-import-zip"
) -> Path | None:
    """压缩包解压缓存目录（路径+mtime+大小作键）。"""
    try:
        info = archive.stat()
    except OSError:
        return None
    key_source = f"{archive.resolve()}|{info.st_mtime_ns}|{info.st_size}"
    key = hashlib.sha256(key_source.encode("utf-8")).hexdigest()[:32]
    return Path(tempfile.gettempdir()) / root_name / key


def _prune_zip_cache(root: Path) -> None:
    """顺手清 7 天未用的解压缓存（有界、失败静默）。"""
    try:
        entries = list(root.iterdir())[:256]
    except OSError:
        return
    cutoff = time.time() - _ZIP_CACHE_MAX_AGE
    for entry in entries:
        try:
            if entry.is_dir() and entry.stat().st_mtime < cutoff:
                shutil.rmtree(entry, ignore_errors=True)
        except OSError:
            continue


def _cached_archive_members(cache: Path) -> list[tuple[str, str]] | None:
    """缓存已完整解压时回成员分组；未缓存回 None。"""
    marker = cache / ".complete"
    if not marker.is_file():
        return None
    try:
        os.utime(cache)
    except OSError:
        pass
    found = []
    for path in cache.rglob("*"):
        if path.is_file() and path != marker:
            kind = _kind_for_name(path.name)
            if kind:
                rel = path.relative_to(cache)
                found.append(
                    (len(rel.parts) - 1, natural_sort_key(rel.as_posix()), kind, path)
                )
    found.sort(key=lambda item: (item[0], item[1]))
    return [(kind, path.as_uri()) for _d, _k, kind, path in found]


def _extract_archive_members(cache, members):
    """把成员流解压进 staging 再原子落缓存。

    members: [(parts, kind, declared_size, open_fn)]，
    open_fn() 回可读二进制流或 None。单成员/单包
    解压总量封顶与 zip 同口径（声明先筛、流式计数）。
    回 [(kind, parts)]（解压序）或 None（无成员/失败）。
    """
    staging = cache.with_name(f"{cache.name}.tmp-{os.getpid()}")
    shutil.rmtree(staging, ignore_errors=True)
    extracted: dict[tuple[str, ...], str] = {}
    total = 0
    try:
        for parts, kind, declared, open_fn in members:
            if declared > _MAX_ZIP_MEMBER_BYTES:
                continue
            if total + declared > _MAX_ZIP_TOTAL_BYTES:
                continue
            target = staging.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            written = 0
            try:
                source = open_fn()
                if source is None:
                    continue
                with source, open(target, "wb") as sink:
                    while chunk := source.read(1024 * 1024):
                        written += len(chunk)
                        if written > _MAX_ZIP_MEMBER_BYTES:
                            break
                        sink.write(chunk)
            except (
                OSError,
                RuntimeError,
                EOFError,
                zipfile.BadZipFile,
                tarfile.TarError,
                lzma.LZMAError,
                zlib.error,
            ):
                target.unlink(missing_ok=True)
                continue
            if written > _MAX_ZIP_MEMBER_BYTES:
                target.unlink(missing_ok=True)
                continue
            total += written
            extracted[parts] = kind  # 同名成员后者覆盖
        if not extracted:
            shutil.rmtree(staging, ignore_errors=True)
            return None
        os.close(os.open(staging / ".complete", os.O_CREAT | os.O_WRONLY, 0o600))
        cache.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        _prune_zip_cache(cache.parent)
        try:
            os.replace(staging, cache)
        except OSError:
            # 并发分类已先落同一缓存：用已有的那份。
            shutil.rmtree(staging, ignore_errors=True)
            if not (cache / ".complete").is_file():
                return None
    except OSError:
        shutil.rmtree(staging, ignore_errors=True)
        return None
    return [(kind, parts) for parts, kind in extracted.items()]


def _expand_tar(archive: Path, budget: list[int]) -> list[tuple[str, str]]:
    """展开一个 tar 家族包 → [(kind, file_url)]。

    与 .zip 同口径（ADR-866）：只认普通文件成员，
    符号/硬链接、设备、FIFO 跳过；成员按包内序流式
    解压（gz/bz2/xz 不回退寻道），结果按深度+自然序。
    """
    cache = _zip_cache_dir(archive, "typetype-import-tar")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    raw = None
    try:
        lowered = archive.name.lower()
        if lowered.endswith((".tar.z", ".taz")):
            # ADR-935：tarfile 不认 compress LZW，先过
            # _CompressReader 单点再流式读 tar。
            raw = open_regular_file(archive, "rb")
            bundle = tarfile.open(fileobj=_CompressReader(raw), mode="r|")
        elif lowered.endswith(".tar.lzma"):
            raw = open_regular_file(archive, "rb")
            bundle = tarfile.open(
                fileobj=lzma.LZMAFile(raw, format=lzma.FORMAT_ALONE), mode="r|"
            )
        else:
            bundle = tarfile.open(archive, "r:*")
    except (OSError, tarfile.TarError, EOFError, lzma.LZMAError):
        if raw is not None:
            raw.close()
        return []

    def members():
        # 边迭代边解压：gz/bz2/xz 流不回退寻道重解。
        for info in bundle:
            if budget[0] <= 0:
                break
            budget[0] -= 1
            if not info.isfile():
                continue
            parts = _archive_member_rel(info.name)
            if parts is None:
                continue
            kind = _kind_for_name(parts[-1])
            if not kind:
                continue
            yield (parts, kind, info.size, lambda i=info: bundle.extractfile(i))

    try:
        with bundle:
            extracted = _extract_archive_members(cache, members())
    except (OSError, tarfile.TarError, EOFError, lzma.LZMAError):
        return []
    finally:
        if raw is not None:
            raw.close()
    if not extracted:
        return []
    extracted.sort(
        key=lambda item: (len(item[1]) - 1, natural_sort_key("/".join(item[1])))
    )
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


def _expand_zip(archive: Path, budget: list[int]) -> list[tuple[str, str]]:
    """展开一个 .zip → [(kind, file_url)]（排序后、未封顶）。

    收下的成员解压到缓存目录（同包复用）；坏包、加密
    成员、超限成员静默跳过，与文件夹展开同口径。
    """
    cache = _zip_cache_dir(archive)
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        bundle = zipfile.ZipFile(archive)
    except (OSError, zipfile.BadZipFile):
        return []
    members: dict[tuple[str, ...], tuple[str, zipfile.ZipInfo]] = {}
    with bundle:
        for info in bundle.infolist():
            if budget[0] <= 0:
                break
            budget[0] -= 1
            if info.is_dir() or info.flag_bits & 0x1:
                continue
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:  # 符号链接成员不跟随
                continue
            parts = _archive_member_rel(_zip_member_name(info))
            if parts is None:
                continue
            kind = _kind_for_name(parts[-1])
            if not kind or info.file_size > _MAX_ZIP_MEMBER_BYTES:
                continue
            members[parts] = (kind, info)  # 同名成员后者覆盖
        ordered = sorted(
            members.items(),
            key=lambda item: (
                len(item[0]) - 1,
                natural_sort_key("/".join(item[0])),
            ),
        )
        extracted = _extract_archive_members(
            cache,
            [
                (parts, kind, info.file_size, lambda i=info: bundle.open(i))
                for parts, (kind, info) in ordered
            ],
        )
    if not extracted:
        return []
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


# ---- 系统安装包展开（ADR-929） ----

# 成员深度：系统包路径天然深（usr/share/fonts/
# truetype/<族>/<字体>.ttf 已 5 层），放宽到 8 层；
# 其余成员口径（隐藏段/越界/链接）与压缩包一致。
_PACKAGE_MAX_DEPTH = 8
# 载荷解压扫描封顶：顺序流跳过非收成员也要读过，
# 超限整包不认，防解压炸弹拖死同步分类。
_PACKAGE_MAX_SCAN_BYTES = 1024 * 1024 * 1024


def _package_member_rel(name: str) -> tuple[str, ...] | None:
    """系统包成员名 → 安全相对路径段，不合口径回 None。

    载荷路径常带 ./ 或 / 前缀（装到系统根的口径），
    剥掉后逐段校验与压缩包一致（.. /隐藏段拒绝），
    落缓存的仍是相对路径，不写系统位置。
    """
    normalized = name.replace("\\", "/").lstrip("/")
    return _archive_member_rel(normalized, _PACKAGE_MAX_DEPTH)


class _SectionReader(io.RawIOBase):
    """文件一段 [start, start+size) 的只读可寻道视图。"""

    def __init__(self, raw, start: int, size: int) -> None:
        self._raw = raw
        self._start = start
        self._size = size
        self._pos = 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = self._size - self._pos
        size = min(size, self._size - self._pos)
        if size <= 0:
            return b""
        self._raw.seek(self._start + self._pos)
        data = self._raw.read(size)
        self._pos += len(data)
        return data

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_CUR:
            offset += self._pos
        elif whence == io.SEEK_END:
            offset += self._size
        self._pos = min(max(offset, 0), self._size)
        return self._pos

    def tell(self) -> int:
        return self._pos


_DEB_DATA_NAMES = frozenset(
    {
        "data.tar",
        "data.tar.gz",
        "data.tar.bz2",
        "data.tar.xz",
        "data.tar.lzma",
    }
)


def _deb_data_section(raw) -> tuple[int, int] | None:
    """ar 容器里定位 data.tar.* 段 (偏移, 大小)。

    须有 debian-binary 成员才认 .deb（普通 ar 改后缀
    不冒充）；data.tar.zst 无 stdlib 解码不认。成员
    数与段大小有界，头损坏回 None。
    """
    raw.seek(0)
    if raw.read(8) != b"!<arch>\n":
        return None
    seen_binary = False
    section = None
    for _ in range(64):
        header = raw.read(60)
        if len(header) < 60:
            break
        if header[58:60] != b"`\n":
            return None
        try:
            size = int(header[48:58].decode("ascii").strip() or "0")
        except (UnicodeDecodeError, ValueError):
            return None
        if size < 0:
            return None
        name = header[:16].decode("ascii", "replace").strip().rstrip("/")
        start = raw.tell()
        if name == "debian-binary":
            seen_binary = True
        elif name in _DEB_DATA_NAMES:
            section = (start, size)
        raw.seek(start + size + (size % 2))
    if not seen_binary:
        return None
    return section


def _deb_members(bundle, budget):
    for info in bundle:
        if budget[0] <= 0:
            break
        budget[0] -= 1
        if not info.isfile():
            continue
        parts = _package_member_rel(info.name)
        if parts is None:
            continue
        kind = _kind_for_name(parts[-1])
        if not kind:
            continue
        yield (parts, kind, info.size, lambda i=info: bundle.extractfile(i))


class _ScanCappedReader:
    """解压流计数封顶：读/跳总量超限抛 OSError。"""

    def __init__(self, stream) -> None:
        self._stream = stream
        self._scanned = 0

    def _account(self, count: int) -> None:
        self._scanned += count
        if self._scanned > _PACKAGE_MAX_SCAN_BYTES:
            raise OSError("package payload scan cap exceeded")

    def read_exact(self, size: int) -> bytes:
        chunks = []
        remaining = size
        while remaining > 0:
            chunk = self._stream.read(min(remaining, 1024 * 1024))
            if not chunk:
                break
            self._account(len(chunk))
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def read_upto(self, size: int) -> bytes:
        data = self._stream.read(size)
        self._account(len(data))
        return data

    def skip(self, size: int) -> None:
        remaining = size
        while remaining > 0:
            chunk = self._stream.read(min(remaining, 1024 * 1024))
            if not chunk:
                return
            self._account(len(chunk))
            remaining -= len(chunk)


class _CpioEntryReader(io.RawIOBase):
    """cpio 当前条目数据的有界只读视图（顺序流）。"""

    def __init__(self, capped: _ScanCappedReader, size: int) -> None:
        self._capped = capped
        self.remaining = size

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = self.remaining
        size = min(size, self.remaining)
        if size <= 0:
            return b""
        data = self._capped.read_upto(size)
        self.remaining -= len(data)
        return data


def _rpm_header_size(raw, offset: int) -> int | None:
    """RPM header 段总长（16 字节头+索引+存储区）。"""
    raw.seek(offset)
    head = raw.read(16)
    if len(head) < 16 or head[:4] != b"\x8e\xad\xe8\x01":
        return None
    nindex, hsize = struct.unpack(">II", head[8:16])
    if nindex > 1_000_000 or hsize > 256 * 1024 * 1024:
        return None
    return 16 + nindex * 16 + hsize


def _rpm_payload_stream(raw):
    """定位并打开 RPM 载荷解压流，不认回 None。

    lead(96) + 签名 header（8 字节对齐）+ 主 header
    之后是 cpio 载荷，压缩形认 gzip/xz/bzip2/lzma
    alone/未压缩；zstd 无 stdlib 解码不认。签名与
    header 内容从不读、不执行包内脚本。
    """
    raw.seek(0)
    lead = raw.read(96)
    if len(lead) < 96 or lead[:4] != b"\xed\xab\xee\xdb":
        return None
    if lead[4] not in (3, 4):
        return None
    sig_size = _rpm_header_size(raw, 96)
    if sig_size is None:
        return None
    main_offset = 96 + sig_size + (-sig_size % 8)
    main_size = _rpm_header_size(raw, main_offset)
    if main_size is None:
        return None
    payload_offset = main_offset + main_size
    raw.seek(payload_offset)
    magic = raw.read(6)
    raw.seek(payload_offset)
    if magic[:2] == b"\x1f\x8b":
        return gzip.GzipFile(fileobj=raw)
    if magic == b"\xfd7zXZ\x00":
        return lzma.LZMAFile(raw, format=lzma.FORMAT_XZ)
    if magic[:3] == b"BZh":
        return bz2.BZ2File(raw)
    if magic[:6] in (b"070701", b"070702"):
        return raw
    if magic[:4] == b"\x28\xb5\x2f\xfd":
        return None  # zstd 载荷无 stdlib 解码
    # lzma alone（旧 RPM）：props 字节与字典大小先验，
    # 防毒化头声明巨型字典。
    if len(magic) == 6 and magic[0] <= 224:
        dict_size = struct.unpack("<I", magic[1:5])[0]
        if 0 < dict_size <= 64 * 1024 * 1024:
            return lzma.LZMAFile(raw, format=lzma.FORMAT_ALONE)
    return None


def _cpio_members(stream, budget, prefix=(), segments=False):
    """cpio 顺序迭代 → 可收成员（边读边解压）。

    newc（070701/070702，RPM 载荷）与 odc
    （070707，macOS Payload 载荷）两形同认；
    只收普通文件，符号链接/目录/设备/FIFO 跳过，
    零大小普通条目是硬链接占位（内容在同组另一
    条目），跳过不落空文件。TRAILER!!! 收尾；
    prefix 是所在容器给成员路径加的前缀段。
    segments=True（独立 cpio 归档，ADR-934）时
    TRAILER!!! 后跳过段间零填充继续下一段
    （initramfs 多段拼接形）；容器载荷默认一段。
    """
    capped = _ScanCappedReader(stream)
    seen_trailer = False
    while budget[0] > 0:
        if seen_trailer:
            # 段间零填充有界跳过：填充超限或到流尾
            # 都收尾，不拿填充后的垃圾冒充下一段。
            first = b""
            for _ in range(16 * 1024 * 1024):
                byte = capped.read_exact(1)
                if not byte:
                    return
                if byte != b"\x00":
                    first = byte
                    break
            if not first:
                return
            magic = first + capped.read_exact(5)
            seen_trailer = False
        else:
            magic = capped.read_exact(6)
        if len(magic) < 6:
            return
        if magic in (b"070701", b"070702"):
            rest = capped.read_exact(104)
            if len(rest) < 104:
                return
            header = magic + rest
            try:
                fields = [int(header[6 + i * 8 : 14 + i * 8], 16) for i in range(13)]
            except ValueError:
                return
            mode, filesize, namesize = fields[1], fields[6], fields[11]
            if namesize < 1 or namesize > 8192 or filesize < 0:
                return
            name_raw = capped.read_exact(namesize)
            if len(name_raw) < namesize:
                return
            capped.skip((-(110 + namesize)) % 4)
            pad = (-filesize) % 4
        elif magic == b"070707":
            rest = capped.read_exact(70)
            if len(rest) < 70:
                return
            header = magic + rest
            try:
                mode = int(header[18:24].strip(b"\x00 "), 8)
                namesize = int(header[59:65].strip(b"\x00 "), 8)
                filesize = int(header[65:76].strip(b"\x00 "), 8)
            except ValueError:
                return
            if namesize < 1 or namesize > 8192 or filesize < 0:
                return
            name_raw = capped.read_exact(namesize)
            if len(name_raw) < namesize:
                return
            pad = 0
        else:
            return
        name = name_raw.rstrip(b"\x00").decode("utf-8", "replace")
        budget[0] -= 1
        if name == "TRAILER!!!":
            if not segments:
                return
            capped.skip(filesize + pad)
            seen_trailer = True
            continue
        reader = _CpioEntryReader(capped, filesize)
        parts = None
        kind = ""
        if mode & 0o170000 == 0o100000 and filesize > 0:
            member = _package_member_rel(name)
            if member is not None:
                candidate = prefix + member
                if len(candidate) - 1 <= _PACKAGE_MAX_DEPTH:
                    parts = candidate
                    kind = _kind_for_name(parts[-1])
        if parts is not None and kind:
            yield (parts, kind, filesize, lambda r=reader: r)
        # 解压侧未读完（超限跳过/读失败）时补跳剩余与
        # 对齐填充，顺序流才能到下一条目头。
        capped.skip(reader.remaining + pad)


def _rpm_members(stream, budget):
    """RPM cpio 载荷成员（口径见 _cpio_members）。"""
    yield from _cpio_members(stream, budget)


def _expand_package(package: Path, budget: list[int]) -> list[tuple[str, str]]:
    """展开一个 .deb/.rpm → [(kind, file_url)]。

    与压缩包同口径（ADR-865/866/928）：只收文本/字体/
    快照成员，缓存/封顶/排序复用；控制段/签名/脚本
    从不读、不执行，嵌套包不递归。坏包、zstd 载荷、
    无可收成员回 []，调用方按空包口径承接。
    """
    cache = _zip_cache_dir(package, "typetype-import-package")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        raw = open_regular_file(package, "rb")
    except OSError:
        return []
    extracted = None
    with raw:
        try:
            if package.suffix.lower() == ".deb":
                section = _deb_data_section(raw)
                if section is None:
                    return []
                start, size = section
                with tarfile.open(
                    fileobj=_SectionReader(raw, start, size), mode="r:*"
                ) as bundle:
                    extracted = _extract_archive_members(
                        cache, _deb_members(bundle, budget)
                    )
            else:
                stream = _rpm_payload_stream(raw)
                if stream is None:
                    return []
                extracted = _extract_archive_members(
                    cache, _rpm_members(stream, budget)
                )
        except (
            OSError,
            EOFError,
            tarfile.TarError,
            lzma.LZMAError,
            zlib.error,
        ):
            return []
    if not extracted:
        return []
    extracted.sort(
        key=lambda item: (len(item[1]) - 1, natural_sort_key("/".join(item[1])))
    )
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


# ---- ISO 镜像展开（ADR-930） ----

# ISO9660 逻辑扇区固定 2048（CD/DVD 镜像口径）；
# 成员深度同系统包放宽到 8 层（pool/main/<首字母>/
# <包>/<文件> 一类发行版镜像路径已 4 层起）。
_ISO_SECTOR = 2048
_ISO_MAX_DEPTH = 8
# 单目录记录区读入封顶：预算 4096 条记录先到顶，
# 超大目录只扫前部，不整段读入内存。
_ISO_MAX_DIR_BYTES = 32 * 1024 * 1024


def _iso_both32(data: bytes, offset: int) -> int | None:
    """ISO both-endian 32 位（小端+大端须一致）。"""
    if offset + 8 > len(data):
        return None
    little = int.from_bytes(data[offset : offset + 4], "little")
    big = int.from_bytes(data[offset + 4 : offset + 8], "big")
    return little if little == big else None


def _iso_both16(data: bytes, offset: int) -> int | None:
    """ISO both-endian 16 位（小端+大端须一致）。"""
    if offset + 4 > len(data):
        return None
    little = int.from_bytes(data[offset : offset + 2], "little")
    big = int.from_bytes(data[offset + 2 : offset + 4], "big")
    return little if little == big else None


def _iso_strip_version(name: str) -> str:
    """剥 ISO9660 版本后缀（README.TXT;1 → README.TXT）。"""
    head, sep, tail = name.rpartition(";")
    if sep and head and tail.isdigit():
        name = head
    if name.endswith("."):
        name = name[:-1]
    return name


def _iso_rock_ridge(record: bytes, name_len: int) -> tuple[str | None, bool]:
    """Rock Ridge 系统区 → (NM 长名, 是否特殊文件)。

    NM 分段续接（CONTINUE 位）拼全；续接要走 CE
    续接区才补得全的名字回 None（回落 PVD 名，
    不拿半截名冒充）。SL 符号链接、PX 模式非普通
    文件/目录（设备/FIFO/socket）标特殊，调用方跳过。
    """
    offset = 33 + name_len + (0 if name_len % 2 else 1)
    name_parts: list[bytes] = []
    name_complete = False
    special = False
    while offset + 4 <= len(record):
        signature = record[offset : offset + 2]
        entry_len = record[offset + 2]
        if entry_len < 4 or offset + entry_len > len(record):
            break
        entry = record[offset : offset + entry_len]
        if signature == b"NM" and entry_len >= 5:
            flags = entry[4]
            if flags & 0b110:  # CURRENT/PARENT 不是真名
                return None, special
            name_parts.append(entry[5:])
            name_complete = not flags & 0b001
        elif signature == b"SL":
            special = True
        elif signature == b"PX" and entry_len >= 12:
            mode = _iso_both32(entry, 4)
            if mode is not None and mode & 0o170000 not in (0o100000, 0o040000):
                special = True
        offset += entry_len
    if name_parts and name_complete:
        name = b"".join(name_parts).decode("utf-8", "replace")
        if name:
            return name, special
    return None, special


def _iso_record_name(record: bytes, joliet: bool) -> tuple[str, bool] | None:
    """目录记录 → (名字, 是否特殊文件)；./.. 回 ("", False)。

    Joliet 名 UCS-2 大端；PVD 名优先 Rock Ridge NM
    长名、回落 8.3 名（剥版本后缀）。名字含路径
    分隔符的记录不认（成员名不该自带层级）。
    """
    name_len = record[32]
    if name_len < 1 or 33 + name_len > len(record):
        return None
    raw_name = record[33 : 33 + name_len]
    if raw_name in (b"\x00", b"\x01"):
        return "", False
    special = False
    if joliet:
        if name_len % 2:
            return None
        try:
            name = raw_name.decode("utf-16-be")
        except UnicodeDecodeError:
            return None
        name = name.rstrip("\x00")
    else:
        rr_name, special = _iso_rock_ridge(record, name_len)
        name = rr_name or raw_name.decode("ascii", "replace")
    name = _iso_strip_version(name)
    if not name or "/" in name or "\\" in name:
        return None
    return name, special


def _iso_volume_root(raw, file_size: int) -> tuple[int, int, bool] | None:
    """卷描述符区 → (根目录 extent, 大小, 是否 Joliet)。

    16 扇区起逐个读描述符（CD001 魔数守卫，普通文件
    改后缀不冒充）；Joliet 补充卷（UCS-2 转义序列）
    优先于主卷（长名/中文名不截断），无 Joliet 用
    主卷 + Rock Ridge。纯 UDF 镜像无 CD001 不认。
    """
    primary = None
    joliet = None
    for sector in range(16, 64):
        offset = sector * _ISO_SECTOR
        if offset + _ISO_SECTOR > file_size:
            break
        raw.seek(offset)
        descriptor = raw.read(_ISO_SECTOR)
        if len(descriptor) < _ISO_SECTOR:
            break
        if descriptor[1:6] != b"CD001" or descriptor[6] != 1:
            break
        kind = descriptor[0]
        if kind == 255:
            break
        if kind not in (1, 2):
            continue
        if _iso_both16(descriptor, 128) != _ISO_SECTOR:
            continue
        root = descriptor[156:190]
        if len(root) < 34 or root[0] < 34:
            continue
        extent = _iso_both32(root, 2)
        size = _iso_both32(root, 10)
        if extent is None or size is None or not root[25] & 0x02:
            continue
        if kind == 1 and primary is None:
            primary = (extent, size, False)
        elif kind == 2 and joliet is None:
            escapes = descriptor[88:120]
            if any(mark in escapes for mark in (b"%/@", b"%/C", b"%/E")):
                joliet = (extent, size, True)
    return joliet or primary


def _iso_members(raw, file_size: int, budget: list[int]):
    """目录树迭代 → 可收成员 [(parts, kind, size, open_fn)]。

    只收普通文件文本/字体/快照；隐藏/关联/多 extent/
    交错文件、Rock Ridge 链接与特殊文件跳过；extent
    越界、目录环（visited）、深度与扫描预算有界。
    引导目录/El Torito 引导镜像不是成员，不读不执行。
    """
    root = _iso_volume_root(raw, file_size)
    if root is None:
        return []
    root_extent, root_size, joliet = root
    members = []
    visited: set[int] = set()
    stack: list[tuple[int, int, tuple[str, ...]]] = [(root_extent, root_size, ())]
    while stack and budget[0] > 0:
        extent, size, prefix = stack.pop()
        if extent in visited or size <= 0:
            continue
        visited.add(extent)
        start = extent * _ISO_SECTOR
        if start + size > file_size:
            continue
        raw.seek(start)
        data = raw.read(min(size, _ISO_MAX_DIR_BYTES))
        offset = 0
        while offset < len(data) and budget[0] > 0:
            record_len = data[offset]
            if record_len == 0:
                # 记录不跨扇区：零长是扇区尾填充。
                offset += _ISO_SECTOR - offset % _ISO_SECTOR
                continue
            if record_len < 34 or offset + record_len > len(data):
                break
            record = data[offset : offset + record_len]
            offset += record_len
            budget[0] -= 1
            parsed = _iso_record_name(record, joliet)
            if parsed is None:
                continue
            name, special = parsed
            if not name or special:
                continue
            flags = record[25]
            # 隐藏/关联文件、多 extent（>4GiB 分段）、
            # 交错存放都不收（截断/错位内容不冒充）。
            if flags & 0x85 or record[26] or record[27]:
                continue
            entry_extent = _iso_both32(record, 2)
            entry_size = _iso_both32(record, 10)
            if entry_extent is None or entry_size is None:
                continue
            # 扩展属性记录占 extent 前部若干块，数据在其后。
            entry_extent += record[1]
            entry_start = entry_extent * _ISO_SECTOR
            if entry_start + entry_size > file_size:
                continue
            parts = _archive_member_rel("/".join((*prefix, name)), _ISO_MAX_DEPTH)
            if parts is None:
                continue
            if flags & 0x02:
                if len(prefix) < _ISO_MAX_DEPTH:
                    stack.append((entry_extent, entry_size, parts))
                continue
            kind = _kind_for_name(name)
            if not kind:
                continue
            members.append(
                (
                    parts,
                    kind,
                    entry_size,
                    lambda s=entry_start, n=entry_size: _SectionReader(raw, s, n),
                )
            )
    return members


def _expand_iso(image: Path, budget: list[int]) -> list[tuple[str, str]]:
    """展开一个 .iso → [(kind, file_url)]。

    与压缩包同口径（ADR-865/866/929）：只收文本/字体/
    快照成员，缓存/封顶/排序复用；嵌套包不递归、
    引导镜像不读不执行。坏镜像、纯 UDF、无可收
    成员回 []，调用方按空包口径承接。
    """
    cache = _zip_cache_dir(image, "typetype-import-iso")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        raw = open_regular_file(image, "rb")
    except OSError:
        return []
    with raw:
        try:
            file_size = os.fstat(raw.fileno()).st_size
            members = _iso_members(raw, file_size, budget)
            members.sort(
                key=lambda item: (
                    len(item[0]) - 1,
                    natural_sort_key("/".join(item[0])),
                )
            )
            extracted = _extract_archive_members(cache, members)
        except OSError:
            return []
    if not extracted:
        return []
    extracted.sort(
        key=lambda item: (len(item[1]) - 1, natural_sort_key("/".join(item[1])))
    )
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


# ---- Cabinet 包展开（ADR-931） ----

# 成员深度同系统包/ISO 放宽到 8 层（驱动包路径
# drivers\x64\... 一类天然深）；其余成员口径
# （隐藏段/越界/隐藏属性）与压缩包一致。
_CAB_MAX_DEPTH = 8
# CFDATA 单块解压上限：格式定死 32KiB，超限是
# 损坏/毒化头，不按声明读入。
_CAB_BLOCK_MAX = 32768
# folder 解压扫描封顶同系统包：顺序解压跳过非收
# 区间也要解过（MSZIP 字典链），超限整 folder
# 不认，防解压炸弹拖死同步分类。
_CAB_MAX_SCAN_BYTES = _PACKAGE_MAX_SCAN_BYTES
# 跨柜续接文件标记：内容分在多个 .cab 里，单柜
# 只有半截，不拿半截冒充完整成员。
_CAB_CONTINUED = 0xFFFD


def _cab_cstring(raw, offset, bound, cap=4096):
    """有界读 NUL 结尾串 → (bytes, 下一偏移) 或 None。"""
    if offset < 0 or offset >= bound:
        return None
    raw.seek(offset)
    data = raw.read(min(cap, bound - offset))
    end = data.find(bytes([0]))
    if end < 0:
        return None
    return data[:end], offset + end + 1


def _cab_name(raw_name: bytes, attribs: int) -> str:
    """CFFILE 名解码：UTF-8 标记优先，无标记试 UTF-8/GBK。

    无标记名是打包机 ANSI 代码页（中文 Windows 即
    GBK）；能按 UTF-8 严格解就用 UTF-8，否则 GBK
    还原（同 zip 成员名口径），再不行替换字符兜底。
    """
    if attribs & 0x80:
        return raw_name.decode("utf-8", "replace")
    try:
        return raw_name.decode("utf-8")
    except UnicodeDecodeError:
        return raw_name.decode("gbk", "replace")


def _cab_parse_header(raw, file_size: int):
    """CFHEADER + CFFOLDER 表 → 结构元组或 None。

    MSCF 魔数守卫（普通文件改后缀不冒充）；cbCabinet
    是柜体总长（签名附加段在其外，不读），一切偏移
    以它为界；RESERVE_PRESENT 的三级保留区与
    PREV/NEXT 柜名串逐项跳过。回 (bound, coff_files,
    c_files, folders, cb_data_reserve)，folders 为
    [(coff_cab_start, c_blocks, type_compress)]。
    """
    if file_size < 36:
        return None
    raw.seek(0)
    header = raw.read(36)
    if len(header) < 36 or header[:4] != b"MSCF":
        return None
    cb_cabinet, coff_files = (
        struct.unpack_from("<II", header, 8)[0],
        struct.unpack_from("<I", header, 16)[0],
    )
    if header[25] != 1:  # versionMajor，格式定死 1.3
        return None
    c_folders, c_files, flags = struct.unpack_from("<HHH", header, 26)
    if not 36 <= cb_cabinet <= file_size or coff_files >= cb_cabinet:
        return None
    if c_folders < 1 or c_files < 1:
        return None
    bound = cb_cabinet
    offset = 36
    cb_folder_reserve = 0
    cb_data_reserve = 0
    if flags & 0x0004:  # RESERVE_PRESENT
        if offset + 4 > bound:
            return None
        raw.seek(offset)
        reserve = raw.read(4)
        if len(reserve) < 4:
            return None
        cb_header_reserve = struct.unpack_from("<H", reserve, 0)[0]
        cb_folder_reserve = reserve[2]
        cb_data_reserve = reserve[3]
        offset += 4 + cb_header_reserve
    for flag in (0x0001, 0x0002):  # PREV_CABINET / NEXT_CABINET
        if flags & flag:
            for _ in range(2):  # 柜名 + 盘名
                parsed = _cab_cstring(raw, offset, bound, cap=1024)
                if parsed is None:
                    return None
                offset = parsed[1]
    entry_size = 8 + cb_folder_reserve
    if offset + c_folders * entry_size > coff_files:
        return None
    folders = []
    for index in range(c_folders):
        raw.seek(offset + index * entry_size)
        entry = raw.read(8)
        if len(entry) < 8:
            return None
        coff_start, c_blocks, type_compress = struct.unpack_from("<IHH", entry, 0)
        folders.append((coff_start, c_blocks, type_compress))
    return bound, coff_files, c_files, folders, cb_data_reserve


def _cab_file_entries(raw, bound, coff_files, c_files, folders, budget):
    """CFFILE 表 → 可收成员 dict 或 None（表结构损坏）。

    只收文本/字体/快照普通文件；隐藏/系统/目录
    属性、跨柜续接、folder 索引越界、路径逐段校验
    不过的一律跳过；同名成员后者覆盖（同 zip）。
    扫描共用预算，预算耗尽只取前部。
    """
    wanted = {}
    offset = coff_files
    for _ in range(c_files):
        if budget[0] <= 0:
            break
        budget[0] -= 1
        if offset + 16 > bound:
            return None
        raw.seek(offset)
        entry = raw.read(16)
        if len(entry) < 16:
            return None
        cb_file, uoff = struct.unpack_from("<II", entry, 0)
        i_folder, attribs = (
            struct.unpack_from("<H", entry, 8)[0],
            struct.unpack_from("<H", entry, 14)[0],
        )
        parsed = _cab_cstring(raw, offset + 16, bound)
        if parsed is None:
            return None
        raw_name, offset = parsed
        if i_folder >= _CAB_CONTINUED or i_folder >= len(folders):
            continue
        if attribs & 0x16:  # 隐藏/系统/目录
            continue
        parts = _archive_member_rel(_cab_name(raw_name, attribs), _CAB_MAX_DEPTH)
        if parts is None:
            continue
        kind = _kind_for_name(parts[-1])
        if not kind or cb_file > _MAX_ZIP_MEMBER_BYTES:
            continue
        wanted[parts] = (kind, i_folder, uoff, cb_file)
    return wanted


def _cab_folder_slices(raw, bound, folder, cb_data_reserve, needs, scan):
    """解压一个 folder → {parts: bytes} 或 None（folder 损坏）。

    needs 为 [(parts, uoff, size)]，只解到最远需求
    区间为止、只留需求切片（内存有界）；MSZIP 块
    CK 签名 + raw deflate，前块解压结果作字典链
    （格式口径，独立块带字典也无害）；stored 块
    直取。Quantum/LZX 无 stdlib 解码回 {}（该
    folder 成员不收，其余 folder 照常）。块头越界、
    解压失败、解压长度与声明不符整 folder 不认，
    不拿错位内容冒充；需求区间超出 folder 实际
    解压总长的成员单独丢弃。
    """
    coff_start, c_blocks, type_compress = folder
    compression = type_compress & 0x000F
    if compression not in (0, 1):
        return {}
    slices = {parts: bytearray() for parts, _uoff, _size in needs}
    needed_end = max((uoff + size for _p, uoff, size in needs), default=0)
    offset = coff_start
    stream_pos = 0
    previous = b""
    for _ in range(c_blocks):
        if stream_pos >= needed_end:
            break
        header_size = 8 + cb_data_reserve
        if offset + header_size > bound:
            return None
        raw.seek(offset)
        block_header = raw.read(header_size)
        if len(block_header) < header_size:
            return None
        cb_data, cb_uncomp = struct.unpack_from("<HH", block_header, 4)
        data_start = offset + header_size
        data_end = data_start + cb_data
        if data_end > bound or cb_uncomp > _CAB_BLOCK_MAX:
            return None
        scan[0] -= cb_uncomp
        if scan[0] < 0:
            return None
        raw.seek(data_start)
        data = raw.read(cb_data)
        if len(data) < cb_data:
            return None
        if compression == 0:
            if cb_data < cb_uncomp:
                return None
            block = data[:cb_uncomp]
        else:
            if cb_data < 2 or data[:2] != b"CK":
                return None
            try:
                inflater = zlib.decompressobj(-15, zdict=previous)
                block = inflater.decompress(data[2:], cb_uncomp + 1)
            except zlib.error:
                return None
            if len(block) != cb_uncomp:
                return None
        block_end = stream_pos + cb_uncomp
        for parts, uoff, size in needs:
            start = max(uoff, stream_pos)
            end = min(uoff + size, block_end)
            if start < end:
                slices[parts] += block[start - stream_pos : end - stream_pos]
        previous = block
        stream_pos = block_end
        offset = data_end
    return {
        parts: bytes(data)
        for (parts, _uoff, size), data in zip(
            needs, (slices[parts] for parts, _u, _s in needs)
        )
        if len(data) == size
    }


def _expand_cab(cabinet: Path, budget: list[int]) -> list[tuple[str, str]]:
    """展开一个 .cab → [(kind, file_url)]。

    与压缩包同口径（ADR-865/866/929/930）：只收文本/
    字体/快照成员，缓存/封顶/排序复用；嵌套包不
    递归、包内代码从不执行。坏包、Quantum/LZX
    folder、跨柜续接成员、无可收成员回 []，调用方
    按空包口径承接。
    """
    cache = _zip_cache_dir(cabinet, "typetype-import-cab")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        raw = open_regular_file(cabinet, "rb")
    except OSError:
        return []
    with raw:
        try:
            file_size = os.fstat(raw.fileno()).st_size
            parsed = _cab_parse_header(raw, file_size)
            if parsed is None:
                return []
            bound, coff_files, c_files, folders, cb_data_reserve = parsed
            wanted = _cab_file_entries(raw, bound, coff_files, c_files, folders, budget)
            if not wanted:
                return []
            # 总量封顶在解压前按排序序裁剪（同
            # _extract_archive_members 口径），切片
            # 驻留内存不超单包解压总量封顶。
            ordered = sorted(
                wanted.items(),
                key=lambda item: (
                    len(item[0]) - 1,
                    natural_sort_key("/".join(item[0])),
                ),
            )
            kept = {}
            total = 0
            for parts, entry in ordered:
                if total + entry[3] > _MAX_ZIP_TOTAL_BYTES:
                    continue
                total += entry[3]
                kept[parts] = entry
            needs_by_folder = {}
            for parts, (_kind, i_folder, uoff, size) in kept.items():
                needs_by_folder.setdefault(i_folder, []).append((parts, uoff, size))
            scan = [_CAB_MAX_SCAN_BYTES]
            collected = {}
            for i_folder, needs in needs_by_folder.items():
                slices = _cab_folder_slices(
                    raw, bound, folders[i_folder], cb_data_reserve, needs, scan
                )
                if slices:
                    collected.update(slices)
            members = [
                (
                    parts,
                    kept[parts][0],
                    kept[parts][3],
                    lambda data=collected[parts]: io.BytesIO(data),
                )
                for parts, _entry in ordered
                if parts in collected
            ]
            extracted = _extract_archive_members(cache, members)
        except OSError:
            return []
    if not extracted:
        return []
    extracted.sort(
        key=lambda item: (len(item[1]) - 1, natural_sort_key("/".join(item[1])))
    )
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


# ---- XAR 包展开（ADR-932） ----

# 成员深度同系统包/ISO/Cabinet 放宽到 8 层
# （Payload 内 usr/share/... 一类路径天然深）；
# 其余成员口径（隐藏段/越界/链接）与压缩包一致。
_XAR_MAX_DEPTH = 8
# TOC 解压后封顶：目录表本身不该比成员还大，
# 超限整包不认，防 TOC 炸弹拖死同步分类。
_XAR_TOC_MAX_BYTES = 64 * 1024 * 1024
# 组件包只展开一层（产品包 → 组件包是格式结构，
# 同 .deb 的 data.tar 载荷口径）；更深嵌套不递归。
_XAR_MAX_NEST = 1
# 成员编码口径：stored 与 gzip/bzip2/xz/lzma
# 都是 stdlib 可解；其余编码成员跳过、不猜。
_XAR_ENCODINGS = frozenset(
    {
        "",
        "application/octet-stream",
        "application/x-gzip",
        "application/x-bzip2",
        "application/x-xz",
        "application/x-lzma",
    }
)


def _xar_local(tag: str) -> str:
    """XML 标签去命名空间 → 本地名。"""
    return tag.rpartition("}")[2]


def _xar_child_text(element, tag: str) -> str | None:
    """file 元素的直接子项文本（name/type 等）。"""
    for child in element:
        if _xar_local(child.tag) == tag:
            return child.text or ""
    return None


def _xar_int(text: str | None) -> int | None:
    """TOC 数值字段 → 非负 int，不合口径回 None。"""
    if text is None:
        return None
    stripped = text.strip()
    if not stripped.isdigit() or len(stripped) > 19:
        return None
    return int(stripped)


def _xar_toc(raw, base: int, size: int):
    """XAR 头 + TOC → (heap 起点, heap 大小, toc 元素)。

    xar! 魔数守卫（普通文件/zip 改后缀不冒充）；
    TOC 是 zlib 压缩 XML，解压长度须与声明逐字
    对账、带 ENTITY 声明拒绝防实体膨胀；签名段
    在 TOC 内只作子元素出现，从不读、不验签名。
    结构不合口径回 None，整包不认。
    """
    if size < 28:
        return None
    raw.seek(base)
    header = raw.read(28)
    if len(header) < 28 or header[:4] != b"xar!":
        return None
    header_size, version = struct.unpack_from(">HH", header, 4)
    toc_comp, toc_uncomp = struct.unpack_from(">QQ", header, 8)
    if version != 1 or not 28 <= header_size <= 65536:
        return None
    if toc_uncomp > _XAR_TOC_MAX_BYTES:
        return None
    if header_size + toc_comp > size:
        return None
    if toc_comp > _XAR_TOC_MAX_BYTES + 1024 * 1024:
        return None
    raw.seek(base + header_size)
    compressed = raw.read(toc_comp)
    if len(compressed) != toc_comp:
        return None
    try:
        inflater = zlib.decompressobj()
        toc_bytes = inflater.decompress(compressed, toc_uncomp + 1)
    except zlib.error:
        return None
    if len(toc_bytes) != toc_uncomp or not inflater.eof or inflater.unused_data:
        return None
    if b"<!ENTITY" in toc_bytes:
        return None
    try:
        root = ElementTree.fromstring(toc_bytes)
    except ElementTree.ParseError:
        return None
    if _xar_local(root.tag) != "xar":
        return None
    for child in root:
        if _xar_local(child.tag) == "toc":
            heap = base + header_size + toc_comp
            return heap, size - header_size - toc_comp, child
    return None


def _xar_member_stream(raw, start: int, size: int, encoding: str):
    """成员 heap 段 → 解码流，未知编码回 None。"""
    section = _SectionReader(raw, start, size)
    if encoding in ("", "application/octet-stream"):
        return section
    if encoding == "application/x-gzip":
        return gzip.GzipFile(fileobj=section)
    if encoding == "application/x-bzip2":
        return bz2.BZ2File(section)
    if encoding == "application/x-xz":
        return lzma.LZMAFile(section, format=lzma.FORMAT_XZ)
    if encoding == "application/x-lzma":
        return lzma.LZMAFile(section, format=lzma.FORMAT_ALONE)
    return None


def _xar_payload_stream(raw, start: int, size: int, encoding: str):
    """Payload 段 → cpio 顺序流，不认回 None。

    编码已声明压缩时解码后即 cpio；stored 时按
    魔数嗅探（macOS 载荷是 gzip 包 cpio，xz/
    bzip2/未压缩同认），zstd 等无 stdlib 解码
    的载荷不认。Scripts 段从不打开（同 .deb
    维护脚本口径），安装脚本从不执行。
    """
    if encoding not in ("", "application/octet-stream"):
        return _xar_member_stream(raw, start, size, encoding)
    section = _SectionReader(raw, start, size)
    magic = section.read(6)
    section.seek(0)
    if magic[:2] == b"\x1f\x8b":
        return gzip.GzipFile(fileobj=section)
    if magic == b"\xfd7zXZ\x00":
        return lzma.LZMAFile(section, format=lzma.FORMAT_XZ)
    if magic[:3] == b"BZh":
        return bz2.BZ2File(section)
    if magic[:6] in (b"070701", b"070702", b"070707"):
        return section
    return None


def _xar_file_data(element):
    """file 的 data 子项 → (偏移, 归档大小, 原大小, 编码)。"""
    for child in element:
        if _xar_local(child.tag) != "data":
            continue
        offset = _xar_int(_xar_child_text(child, "offset"))
        archived = _xar_int(_xar_child_text(child, "size"))
        length = _xar_int(_xar_child_text(child, "length"))
        if offset is None or archived is None:
            return None
        if length is None:
            length = archived
        encoding = ""
        for sub in child:
            if _xar_local(sub.tag) == "encoding":
                encoding = sub.get("style", "")
        return offset, archived, length, encoding
    return None


def _xar_members(raw, base: int, size: int, budget, prefix=(), nest=0):
    """TOC 文件树迭代 → 可收成员（边迭代边解压）。

    只收普通文件文本/字体/快照；目录递归、链接/
    设备/FIFO 跳过，隐藏名与越界名拒绝。Payload
    按 cpio 载荷展开（成员路径带所在目录前缀），
    组件 .pkg/.xar 只展开一层且成员带组件名前缀
    防同名相撞；Distribution/PackageInfo/Bom/
    Scripts 等安装元数据与脚本从不读、不执行，
    其余嵌套包不递归。扫描共用预算。
    """
    parsed = _xar_toc(raw, base, size)
    if parsed is None:
        return
    heap, heap_size, toc = parsed
    stack = [
        (child, prefix)
        for child in reversed(list(toc))
        if _xar_local(child.tag) == "file"
    ]
    while stack:
        if budget[0] <= 0:
            return
        element, dir_prefix = stack.pop()
        budget[0] -= 1
        name = _xar_child_text(element, "name")
        if (
            not name
            or "/" in name
            or "\\" in name
            or name in (".", "..")
            or name.startswith(".")
        ):
            continue
        file_type = _xar_child_text(element, "type") or ""
        if file_type == "directory":
            if len(dir_prefix) < _XAR_MAX_DEPTH:
                for child in reversed(list(element)):
                    if _xar_local(child.tag) == "file":
                        stack.append((child, dir_prefix + (name,)))
            continue
        if file_type != "regular file":
            continue
        data = _xar_file_data(element)
        if data is None:
            continue
        offset, archived, length, encoding = data
        if offset + archived > heap_size:
            continue
        start = heap + offset
        if name == "Payload":
            stream = _xar_payload_stream(raw, start, archived, encoding)
            if stream is not None:
                yield from _cpio_members(stream, budget, dir_prefix)
            continue
        if name.lower().endswith(XAR_SUFFIXES) and nest < _XAR_MAX_NEST:
            # 组件包须 stored 才能在原文件内定界递归；
            # 压缩编码的组件包不物化整包、不展开。
            if encoding in ("", "application/octet-stream") and (
                len(dir_prefix) < _XAR_MAX_DEPTH
            ):
                yield from _xar_members(
                    raw, start, archived, budget, dir_prefix + (name,), nest + 1
                )
            continue
        kind = _kind_for_name(name)
        if not kind or encoding not in _XAR_ENCODINGS:
            continue
        parts = dir_prefix + (name,)
        if len(parts) - 1 > _XAR_MAX_DEPTH:
            continue
        yield (
            parts,
            kind,
            length,
            lambda s=start, n=archived, e=encoding: _xar_member_stream(raw, s, n, e),
        )


def _expand_xar(package: Path, budget: list[int]) -> list[tuple[str, str]]:
    """展开一个 .pkg/.xar → [(kind, file_url)]。

    与压缩包同口径（ADR-865/866/929/930/931）：
    只收文本/字体/快照成员，缓存/封顶/排序复用；
    Payload cpio 与组件包一层是格式结构展开，
    其余嵌套包不递归、包内代码从不执行。坏包、
    未知编码/载荷、无可收成员回 []，调用方按
    空包口径承接。
    """
    cache = _zip_cache_dir(package, "typetype-import-xar")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        raw = open_regular_file(package, "rb")
    except OSError:
        return []
    extracted = None
    with raw:
        try:
            file_size = os.fstat(raw.fileno()).st_size
            extracted = _extract_archive_members(
                cache, _xar_members(raw, 0, file_size, budget)
            )
        except (OSError, EOFError, lzma.LZMAError, zlib.error):
            return []
    if not extracted:
        return []
    extracted.sort(
        key=lambda item: (len(item[1]) - 1, natural_sort_key("/".join(item[1])))
    )
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


# ---- 7z 包展开（ADR-933） ----

# 成员深度同压缩包（至多 4 层子目录）；其余成员
# 口径（隐藏段/越界/链接）与压缩包一致。
_7Z_MAX_DEPTH = _MAX_DEPTH
# 头（明文或编码头解出）封顶：目录表本身不该比
# 成员还大，超限整包不认，防头炸弹拖死同步分类。
_7Z_HEADER_MAX_BYTES = 64 * 1024 * 1024
# folder 解压扫描封顶同系统包/Cabinet：solid 包
# 顺序解压跳过非收区间也要解过，超限整 folder
# 不认，防解压炸弹拖死同步分类。
_7Z_MAX_SCAN_BYTES = _PACKAGE_MAX_SCAN_BYTES
# LZMA 字典封顶：头里声明的字典可达 GiB 级，
# 按声明分配会 OOM；钳到 256MiB，距离超钳后
# 字典的 folder 解码失败单独丢弃、不冒充。
_7Z_DICT_MAX = 256 * 1024 * 1024
_7Z_MAGIC = b"7z\xbc\xaf'\x1c"
# 认的 coder：Copy/LZMA/LZMA2/BZip2/Deflate 都是
# stdlib 可解；BCJ/Delta/PPMD/AES/ZSTD 等 folder
# 跳过（同 Cabinet 的 Quantum/LZX 口径），其余
# folder 照常。加密包因此整包无可收成员。
_7Z_CODER_COPY = b"\x00"
_7Z_CODER_LZMA = b"\x03\x01\x01"
_7Z_CODER_LZMA2 = b"\x21"
_7Z_CODER_BZIP2 = b"\x04\x02\x02"
_7Z_CODER_DEFLATE = b"\x04\x01\x08"


class _7zCursor:
    """头字节游标：变长 UINT64/位向量/CRC 向量。

    一切读取越界回 None（结构损坏整包不认），
    计数先与剩余字节对账再分配，防毒化头用
    巨计数骗内存。
    """

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._pos = 0

    def remaining(self) -> int:
        return len(self._data) - self._pos

    def byte(self) -> int | None:
        if self._pos >= len(self._data):
            return None
        value = self._data[self._pos]
        self._pos += 1
        return value

    def take(self, count: int) -> bytes | None:
        if count < 0 or count > self.remaining():
            return None
        value = self._data[self._pos : self._pos + count]
        self._pos += count
        return value

    def u64(self) -> int | None:
        """7z 变长 UINT64：首字节高位 1 的个数定长。"""
        first = self.byte()
        if first is None:
            return None
        mask = 0x80
        value = 0
        for index in range(8):
            if not first & mask:
                value |= (first & (mask - 1)) << (8 * index)
                return value
            extra = self.byte()
            if extra is None:
                return None
            value |= extra << (8 * index)
            mask >>= 1
        return value

    def bool_vector(self, count: int) -> list[bool] | None:
        """MSB 在前的位向量（EmptyStream/属性定义等）。"""
        if count < 0 or count > self.remaining() * 8:
            return None
        raw = self.take((count + 7) // 8)
        if raw is None:
            return None
        return [bool(raw[index // 8] & (0x80 >> (index % 8))) for index in range(count)]

    def crc_vector(self, count: int) -> list[bool] | None:
        """CRC 向量 → 逐项是否定义（值本身不验、跳过）。

        成员内容真伪由解码长度对账与下游文本解析
        承接，同 zip 口径不逐成员验 CRC。
        """
        all_defined = self.byte()
        if all_defined is None or all_defined > 1:
            return None
        if all_defined:
            defined = [True] * count
        else:
            defined = self.bool_vector(count)
            if defined is None:
                return None
        if self.take(4 * sum(defined)) is None:
            return None
        return defined


def _7z_parse_folder(cursor: _7zCursor):
    """一个 Folder（coder 图）→ dict 或 None。

    coder 列表 + bind pair 连边 + packed 流入边
    原样保留，解码时按图走（不假设列表序就是
    解码序）；复杂 coder（多入多出，如 BCJ2）
    结构照解析、解码时整 folder 跳过。
    """
    num_coders = cursor.u64()
    if num_coders is None or not 1 <= num_coders <= 16:
        return None
    coders = []
    total_in = 0
    total_out = 0
    for _ in range(num_coders):
        main = cursor.byte()
        if main is None or main & 0xC0:
            return None
        coder_id = cursor.take(main & 0x0F)
        if not coder_id:
            return None
        num_in = 1
        num_out = 1
        if main & 0x10:  # complex coder
            num_in = cursor.u64()
            num_out = cursor.u64()
            if (
                num_in is None
                or num_out is None
                or not 1 <= num_in <= 16
                or not 1 <= num_out <= 16
            ):
                return None
        props = b""
        if main & 0x20:  # has attributes
            props_size = cursor.u64()
            if props_size is None or props_size > 1024 * 1024:
                return None
            props = cursor.take(props_size)
            if props is None:
                return None
        coders.append((coder_id, num_in, num_out, props))
        total_in += num_in
        total_out += num_out
    if total_out < 1 or total_in < total_out:
        return None
    bind_pairs = []
    bound_in = set()
    bound_out = set()
    for _ in range(total_out - 1):
        in_index = cursor.u64()
        out_index = cursor.u64()
        if (
            in_index is None
            or out_index is None
            or in_index >= total_in
            or out_index >= total_out
            or in_index in bound_in
            or out_index in bound_out
        ):
            return None
        bound_in.add(in_index)
        bound_out.add(out_index)
        bind_pairs.append((in_index, out_index))
    num_packed = total_in - (total_out - 1)
    if num_packed < 1:
        return None
    if num_packed == 1:
        packed_in = [index for index in range(total_in) if index not in bound_in]
        if len(packed_in) != 1:
            return None
    else:
        packed_in = []
        for _ in range(num_packed):
            in_index = cursor.u64()
            if (
                in_index is None
                or in_index >= total_in
                or in_index in bound_in
                or in_index in packed_in
            ):
                return None
            packed_in.append(in_index)
    unbound_out = [index for index in range(total_out) if index not in bound_out]
    if len(unbound_out) != 1:
        return None
    return {
        "coders": coders,
        "bind": bind_pairs,
        "packed_in": packed_in,
        "out_sizes": [],
        "unpack_size": 0,
        "digest_defined": False,
        "unbound_out": unbound_out[0],
    }


def _7z_parse_streams_info(cursor: _7zCursor):
    """StreamsInfo → (pack_pos, pack_sizes, folders)。

    PackInfo/UnpackInfo/SubStreamsInfo 三段按格式
    序出现；SubStreamsInfo 的子流数/大小只作结构
    消费（成员归属按 FilesInfo 大小与 folder 解压
    总长对账推导，不依赖它），其 CRC 向量项数按
    格式口径（单子流且 folder 已有 digest 的不
    重复计）消费。结构不合口径回 None。
    """
    pack_pos = 0
    pack_sizes: list[int] = []
    folders: list[dict] = []
    while True:
        section = cursor.byte()
        if section is None:
            return None
        if section == 0x00:  # kEnd
            return pack_pos, pack_sizes, folders
        if section == 0x06:  # kPackInfo
            pack_pos = cursor.u64()
            num_pack = cursor.u64()
            if pack_pos is None or num_pack is None or num_pack > cursor.remaining():
                return None
            while True:
                item = cursor.byte()
                if item is None:
                    return None
                if item == 0x00:
                    break
                if item == 0x09:  # kSize
                    pack_sizes = []
                    for _ in range(num_pack):
                        size = cursor.u64()
                        if size is None:
                            return None
                        pack_sizes.append(size)
                elif item == 0x0A:  # kCRC
                    if cursor.crc_vector(num_pack) is None:
                        return None
                else:
                    return None
            if len(pack_sizes) != num_pack:
                return None
        elif section == 0x07:  # kUnpackInfo
            if cursor.byte() != 0x0B:  # kFolder
                return None
            num_folders = cursor.u64()
            if num_folders is None or num_folders > cursor.remaining():
                return None
            external = cursor.byte()
            if external != 0:  # folder 定义在别处，不认
                return None
            folders = []
            for _ in range(num_folders):
                folder = _7z_parse_folder(cursor)
                if folder is None:
                    return None
                folders.append(folder)
            if cursor.byte() != 0x0C:  # kCodersUnpackSize
                return None
            for folder in folders:
                out_sizes = []
                for _coder_id, _num_in, num_out, _props in folder["coders"]:
                    for _ in range(num_out):
                        size = cursor.u64()
                        if size is None:
                            return None
                        out_sizes.append(size)
                folder["out_sizes"] = out_sizes
                folder["unpack_size"] = out_sizes[folder["unbound_out"]]
            while True:
                item = cursor.byte()
                if item is None:
                    return None
                if item == 0x00:
                    break
                if item == 0x0A:  # kCRC（folder digest）
                    defined = cursor.crc_vector(num_folders)
                    if defined is None:
                        return None
                    for folder, flag in zip(folders, defined):
                        folder["digest_defined"] = flag
                else:
                    return None
        elif section == 0x08:  # kSubStreamsInfo
            num_unpack = [1] * len(folders)
            while True:
                item = cursor.byte()
                if item is None:
                    return None
                if item == 0x00:
                    break
                if item == 0x0D:  # kNumUnpackStream
                    num_unpack = []
                    for _ in folders:
                        count = cursor.u64()
                        if count is None or count > cursor.remaining() + 1:
                            return None
                        num_unpack.append(count)
                elif item == 0x09:  # kSize（每 folder 末子流由总长推）
                    for count in num_unpack:
                        for _ in range(max(count - 1, 0)):
                            if cursor.u64() is None:
                                return None
                elif item == 0x0A:  # kCRC
                    num_digests = sum(
                        count
                        for count, folder in zip(num_unpack, folders)
                        if count != 1 or not folder["digest_defined"]
                    )
                    if cursor.crc_vector(num_digests) is None:
                        return None
                else:
                    return None
        else:
            return None


def _7z_parse_files_info(cursor: _7zCursor):
    """FilesInfo → 文件表 list[dict] 或 None。

    属性逐项带大小，先整段收集再解释（序不定）；
    名字 UTF-16LE、external 名字（存 packed 流里）
    不认；EmptyStream/EmptyFile/Anti 三位向量分
    目录/空文件/反条目；Size 只给有流文件。
    """
    num_files = cursor.u64()
    if num_files is None or num_files > cursor.remaining():
        return None
    props: dict[int, bytes] = {}
    while True:
        prop_id = cursor.byte()
        if prop_id is None:
            return None
        if prop_id == 0x00:  # kEnd（kDummy 填充同在此收尾）
            break
        size = cursor.u64()
        if size is None:
            return None
        blob = cursor.take(size)
        if blob is None:
            return None
        props[prop_id] = blob
    name_blob = props.get(0x11)  # kName
    if name_blob is None or not name_blob or name_blob[0] != 0:
        return None
    names = name_blob[1:].decode("utf-16-le", "replace").split("\x00")
    if len(names) < num_files:
        return None
    names = names[:num_files]

    def bits(prop_id: int, count: int) -> list[bool] | None:
        blob = props.get(prop_id)
        if blob is None:
            return [False] * count
        sub = _7zCursor(blob)
        vector = sub.bool_vector(count)
        if vector is None or sub.remaining():
            return None
        return vector

    empty_stream = bits(0x0E, num_files)  # kEmptyStream
    if empty_stream is None:
        return None
    num_empty = sum(empty_stream)
    empty_file = bits(0x0F, num_empty)  # kEmptyFile
    anti = bits(0x10, num_empty)  # kAnti
    if empty_file is None or anti is None:
        return None
    sizes: list[int] = []
    if num_files > num_empty:
        size_blob = props.get(0x09)  # kSize
        if size_blob is None:
            return None
        sub = _7zCursor(size_blob)
        for _ in range(num_files - num_empty):
            size = sub.u64()
            if size is None:
                return None
            sizes.append(size)
        if sub.remaining():
            return None
    attribs: list[int] = [0] * num_files
    attrib_blob = props.get(0x15)  # kWinAttrib
    if attrib_blob is not None:
        sub = _7zCursor(attrib_blob)
        all_defined = sub.byte()
        if all_defined is None or all_defined > 1:
            return None
        if all_defined:
            defined = [True] * num_files
        else:
            defined = sub.bool_vector(num_files)
            if defined is None:
                return None
        for index, flag in enumerate(defined):
            if flag:
                raw = sub.take(4)
                if raw is None:
                    return None
                attribs[index] = struct.unpack("<I", raw)[0]
        if sub.remaining():
            return None
    files = []
    size_index = 0
    empty_index = 0
    for index in range(num_files):
        entry = {
            "name": names[index],
            "has_stream": not empty_stream[index],
            "is_empty_file": False,
            "is_anti": False,
            "size": 0,
            "attrib": attribs[index],
        }
        if empty_stream[index]:
            entry["is_empty_file"] = empty_file[empty_index]
            entry["is_anti"] = anti[empty_index]
            empty_index += 1
        else:
            entry["size"] = sizes[size_index]
            size_index += 1
        files.append(entry)
    return files


def _7z_coder_decoder(coder_id: bytes, props: bytes):
    """coder → 增量解码器（feed/finish）或 None 不认。

    LZMA 字典按声明钳封顶（见 _7Z_DICT_MAX）；
    props 形状不合口径回 None，整 folder 跳过。
    """
    if coder_id == _7Z_CODER_COPY:
        return _7zCopyDecoder()
    if coder_id == _7Z_CODER_LZMA:
        if len(props) != 5 or props[0] >= 225:
            return None
        lc = props[0] % 9
        lp = (props[0] // 9) % 5
        pb = props[0] // 45
        if lc + lp > 4:
            return None
        dict_size = struct.unpack_from("<I", props, 1)[0]
        dict_size = min(max(dict_size, 4096), _7Z_DICT_MAX)
        return _7zLzmaDecoder(
            [
                {
                    "id": lzma.FILTER_LZMA1,
                    "dict_size": dict_size,
                    "lc": lc,
                    "lp": lp,
                    "pb": pb,
                }
            ]
        )
    if coder_id == _7Z_CODER_LZMA2:
        if len(props) != 1 or props[0] > 40:
            return None
        if props[0] == 40:
            dict_size = _7Z_DICT_MAX
        else:
            dict_size = (2 | (props[0] & 1)) << (props[0] // 2 + 11)
            dict_size = min(dict_size, _7Z_DICT_MAX)
        return _7zLzmaDecoder([{"id": lzma.FILTER_LZMA2, "dict_size": dict_size}])
    if coder_id == _7Z_CODER_BZIP2:
        return _7zBz2Decoder()
    if coder_id == _7Z_CODER_DEFLATE:
        return _7zDeflateDecoder()
    return None


class _7zCopyDecoder:
    def feed(self, chunk: bytes) -> list[bytes]:
        return [chunk] if chunk else []

    def finish(self) -> list[bytes]:
        return []


class _7zLzmaDecoder:
    """raw LZMA1/LZMA2 增量解码（无结束标记也认）。"""

    def __init__(self, filters) -> None:
        self._decoder = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=filters)

    def feed(self, chunk: bytes) -> list[bytes]:
        out = []
        data = chunk
        while not self._decoder.eof:
            piece = self._decoder.decompress(data, 1024 * 1024)
            if piece:
                out.append(piece)
            if self._decoder.needs_input:
                break
            data = b""
        return out

    def finish(self) -> list[bytes]:
        return []


class _7zBz2Decoder:
    def __init__(self) -> None:
        self._decoder = bz2.BZ2Decompressor()

    def feed(self, chunk: bytes) -> list[bytes]:
        out = []
        data = chunk
        while not self._decoder.eof:
            piece = self._decoder.decompress(data, 1024 * 1024)
            if piece:
                out.append(piece)
            if self._decoder.needs_input:
                break
            data = b""
        return out

    def finish(self) -> list[bytes]:
        return []


class _7zDeflateDecoder:
    def __init__(self) -> None:
        self._decoder = zlib.decompressobj(-15)

    def feed(self, chunk: bytes) -> list[bytes]:
        out = []
        data = chunk
        while data:
            piece = self._decoder.decompress(data, 1024 * 1024)
            if piece:
                out.append(piece)
            data = self._decoder.unconsumed_tail
            if not piece and not data:
                break
        return out

    def finish(self) -> list[bytes]:
        piece = self._decoder.flush()
        return [piece] if piece else []


def _7z_folder_chain(folder):
    """folder coder 图 → 解码序 decoder 列表或 None。

    只认单入单出 coder 的线性链：packed 入边起步，
    沿 bind pair 走到未绑定出边，须覆盖全部 coder；
    复杂 coder/未知 coder/props 不合口径回 None
    （整 folder 跳过，其余 folder 照常）。
    """
    coders = folder["coders"]
    if any(num_in != 1 or num_out != 1 for _id, num_in, num_out, _p in coders):
        return None
    if len(folder["packed_in"]) != 1:
        return None
    # 单入单出时入/出流序号即 coder 序号。
    next_coder = {out_index: in_index for in_index, out_index in folder["bind"]}
    chain = []
    index = folder["packed_in"][0]
    seen = set()
    while True:
        if index in seen or index >= len(coders):
            return None
        seen.add(index)
        coder_id, _num_in, _num_out, props = coders[index]
        decoder = _7z_coder_decoder(coder_id, props)
        if decoder is None:
            return None
        chain.append(decoder)
        if index == folder["unbound_out"]:
            break
        index = next_coder.get(index)
        if index is None:
            return None
    if len(chain) != len(coders):
        return None
    return chain


def _7z_packed_sections(streams, file_size: int):
    """StreamsInfo → 每 folder 的 packed 段表或 None。

    packed 流按 folder 序顺序分配，段界以文件
    总长定界；流数与 folder 需求对不上回 None。
    """
    pack_pos, pack_sizes, folders = streams
    sections = []
    offset = 32 + pack_pos
    index = 0
    for folder in folders:
        folder_sections = []
        for _ in folder["packed_in"]:
            if index >= len(pack_sizes):
                return None
            size = pack_sizes[index]
            index += 1
            if offset + size > file_size:
                return None
            folder_sections.append((offset, size))
            offset += size
        sections.append(folder_sections)
    if index != len(pack_sizes):
        return None
    return sections


def _7z_folder_slices(raw, folder, sections, needs, scan):
    """解压一个 folder → {parts: bytes} 或 None/{ }。

    needs 为 [(parts, uoff, size)]，只解到最远需求
    区间为止、只留需求切片（内存有界，同 Cabinet
    口径）；解压总长超 folder 声明、解码失败回
    None 整 folder 不认，不拿错位内容冒充；未知
    coder 回 {}（该 folder 成员不收、其余照常）。
    需求区间超出实际解压总长的成员单独丢弃。
    """
    chain = _7z_folder_chain(folder)
    if chain is None:
        return {}
    slices = {parts: bytearray() for parts, _uoff, _size in needs}
    needed_end = max((uoff + size for _p, uoff, size in needs), default=0)
    stream_pos = 0

    def absorb(chunks) -> bool:
        nonlocal stream_pos
        for block in chunks:
            block_end = stream_pos + len(block)
            if block_end > folder["unpack_size"]:
                return False
            scan[0] -= len(block)
            if scan[0] < 0:
                return False
            for parts, uoff, size in needs:
                start = max(uoff, stream_pos)
                end = min(uoff + size, block_end)
                if start < end:
                    slices[parts] += block[start - stream_pos : end - stream_pos]
            stream_pos = block_end
        return True

    try:
        for start, size in sections:
            remaining = size
            raw.seek(start)
            while remaining > 0 and stream_pos < needed_end:
                chunk = raw.read(min(1024 * 1024, remaining))
                if not chunk:
                    return None
                remaining -= len(chunk)
                chunks = [chunk]
                for decoder in chain:
                    chunks = [piece for item in chunks for piece in decoder.feed(item)]
                if not absorb(chunks):
                    return None
        if stream_pos < needed_end:
            chunks = chain[0].finish()
            for decoder in chain[1:]:
                chunks = [
                    piece for item in chunks for piece in decoder.feed(item)
                ] + decoder.finish()
            if not absorb(chunks):
                return None
    except (OSError, EOFError, lzma.LZMAError, zlib.error):
        return None
    return {
        parts: bytes(data)
        for (parts, _uoff, size), data in zip(
            needs, (slices[parts] for parts, _u, _s in needs)
        )
        if len(data) == size
    }


def _7z_parse_header(data: bytes, raw, file_size: int, encoded_ok: bool):
    """头字节 → (streams, files) 或 None。

    明文头（kHeader）与编码头（kEncodedHeader：
    头本身是 packed 流，解出后递归一层）两形；
    ArchiveProperties/AdditionalStreamsInfo 只
    消费结构不取义。streams/files 可缺省（空包/
    纯目录包），由调用方按无可收成员承接。
    """
    cursor = _7zCursor(data)
    head_id = cursor.byte()
    if head_id == 0x17:  # kEncodedHeader
        if not encoded_ok:
            return None
        streams = _7z_parse_streams_info(cursor)
        if streams is None:
            return None
        sections = _7z_packed_sections(streams, file_size)
        if sections is None:
            return None
        total = sum(folder["unpack_size"] for folder in streams[2])
        if total > _7Z_HEADER_MAX_BYTES:
            return None
        scan = [_7Z_HEADER_MAX_BYTES]
        decoded = bytearray()
        for folder, folder_sections in zip(streams[2], sections):
            needs = [(("header",), 0, folder["unpack_size"])]
            slices = _7z_folder_slices(raw, folder, folder_sections, needs, scan)
            if not slices or len(slices[("header",)]) != folder["unpack_size"]:
                return None
            decoded += slices[("header",)]
        return _7z_parse_header(bytes(decoded), raw, file_size, False)
    if head_id != 0x01:  # kHeader
        return None
    streams = (0, [], [])
    files: list[dict] = []
    while True:
        section = cursor.byte()
        if section is None:
            return None
        if section == 0x00:  # kEnd
            return streams, files
        if section == 0x02:  # kArchiveProperties
            while True:
                prop_id = cursor.byte()
                if prop_id is None:
                    return None
                if prop_id == 0x00:
                    break
                size = cursor.u64()
                if size is None or cursor.take(size) is None:
                    return None
        elif section == 0x03:  # kAdditionalStreamsInfo
            if _7z_parse_streams_info(cursor) is None:
                return None
        elif section == 0x04:  # kMainStreamsInfo
            parsed = _7z_parse_streams_info(cursor)
            if parsed is None:
                return None
            streams = parsed
        elif section == 0x05:  # kFilesInfo
            parsed_files = _7z_parse_files_info(cursor)
            if parsed_files is None:
                return None
            files = parsed_files
        else:
            return None


def _7z_parse(raw, file_size: int):
    """签名头 + NextHeader → (streams, files) 或 None。

    7z 魔数守卫（普通文件/zip 改后缀不冒充，自解压
    前缀形不认）；StartHeader/NextHeader 两处 CRC
    逐字对账，头长封顶、packed 段以文件总长定界。
    """
    if file_size < 32:
        return None
    raw.seek(0)
    signature = raw.read(32)
    if len(signature) < 32 or signature[:6] != _7Z_MAGIC:
        return None
    if signature[6] != 0:  # 主版本号格式定死 0
        return None
    start_crc = struct.unpack_from("<I", signature, 8)[0]
    if zlib.crc32(signature[12:32]) & 0xFFFFFFFF != start_crc:
        return None
    next_offset, next_size = struct.unpack_from("<QQ", signature, 12)
    next_crc = struct.unpack_from("<I", signature, 28)[0]
    if next_size > _7Z_HEADER_MAX_BYTES:
        return None
    header_start = 32 + next_offset
    if header_start + next_size > file_size:
        return None
    raw.seek(header_start)
    header = raw.read(next_size)
    if len(header) != next_size:
        return None
    if zlib.crc32(header) & 0xFFFFFFFF != next_crc:
        return None
    parsed = _7z_parse_header(header, raw, file_size, True)
    if parsed is None:
        return None
    streams, files = parsed
    if _7z_packed_sections(streams, file_size) is None:
        return None
    return streams, files


def _expand_7z(package: Path, budget: list[int]) -> list[tuple[str, str]]:
    """展开一个 .7z → [(kind, file_url)]。

    与压缩包同口径（ADR-865/866/929/930/931/932）：
    只收文本/字体/快照普通文件成员，缓存/封顶/
    排序复用；solid 包按 folder 顺序解压只留需求
    切片，嵌套包不递归、包内代码从不执行。坏包、
    未知/加密 coder、无可收成员回 []，调用方按
    空包口径承接。
    """
    cache = _zip_cache_dir(package, "typetype-import-7z")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        raw = open_regular_file(package, "rb")
    except OSError:
        return []
    with raw:
        try:
            file_size = os.fstat(raw.fileno()).st_size
            parsed = _7z_parse(raw, file_size)
            if parsed is None:
                return []
            streams, files = parsed
            folders = streams[2]
            sections = _7z_packed_sections(streams, file_size)
            if sections is None:
                return []
            # 成员归属预推：有流文件按序填 folder，
            # 累计大小须与 folder 解压总长逐字对账，
            # 对不上是结构损坏整包不认。
            placement: list[tuple[int, int] | None] = []
            folder_index = 0
            folder_offset = 0
            for entry in files:
                if not entry["has_stream"]:
                    placement.append(None)
                    continue
                size = entry["size"]
                while (
                    folder_index < len(folders)
                    and folder_offset == folders[folder_index]["unpack_size"]
                    and size > 0
                ):
                    folder_index += 1
                    folder_offset = 0
                if folder_index >= len(folders):
                    if size == 0:
                        placement.append(None)
                        continue
                    return []
                if folder_offset + size > folders[folder_index]["unpack_size"]:
                    return []
                placement.append((folder_index, folder_offset))
                folder_offset += size
                if folder_offset == folders[folder_index]["unpack_size"]:
                    folder_index += 1
                    folder_offset = 0
            if any(folder["unpack_size"] > 0 for folder in folders[folder_index:]):
                return []
            wanted = {}
            for entry, place in zip(files, placement):
                if budget[0] <= 0:
                    break
                budget[0] -= 1
                if entry["is_anti"]:
                    continue
                attrib = entry["attrib"]
                if attrib & 0x16:  # 隐藏/系统/目录属性
                    continue
                unix_type = (attrib >> 16) & 0o170000
                if unix_type not in (0, 0o100000):
                    continue  # 链接/设备/FIFO/目录（unix 模式高位）
                parts = _archive_member_rel(entry["name"], _7Z_MAX_DEPTH)
                if parts is None:
                    continue
                kind = _kind_for_name(parts[-1])
                if not kind or entry["size"] > _MAX_ZIP_MEMBER_BYTES:
                    continue
                if not entry["has_stream"] and not entry["is_empty_file"]:
                    continue  # 目录条目
                wanted[parts] = (kind, place, entry["size"])
            if not wanted:
                return []
            # 总量封顶在解压前按排序序裁剪（同
            # Cabinet 口径），切片驻留内存有界。
            ordered = sorted(
                wanted.items(),
                key=lambda item: (
                    len(item[0]) - 1,
                    natural_sort_key("/".join(item[0])),
                ),
            )
            kept = {}
            total = 0
            for parts, entry in ordered:
                if total + entry[2] > _MAX_ZIP_TOTAL_BYTES:
                    continue
                total += entry[2]
                kept[parts] = entry
            needs_by_folder: dict[int, list] = {}
            collected: dict[tuple[str, ...], bytes] = {}
            for parts, (_kind, place, size) in kept.items():
                if place is None:
                    collected[parts] = b""
                else:
                    needs_by_folder.setdefault(place[0], []).append(
                        (parts, place[1], size)
                    )
            scan = [_7Z_MAX_SCAN_BYTES]
            for index, needs in needs_by_folder.items():
                slices = _7z_folder_slices(
                    raw, folders[index], sections[index], needs, scan
                )
                if slices:
                    collected.update(slices)
            members = [
                (
                    parts,
                    kept[parts][0],
                    kept[parts][2],
                    lambda data=collected[parts]: io.BytesIO(data),
                )
                for parts, _entry in ordered
                if parts in collected
            ]
            extracted = _extract_archive_members(cache, members)
        except OSError:
            return []
    if not extracted:
        return []
    extracted.sort(
        key=lambda item: (len(item[1]) - 1, natural_sort_key("/".join(item[1])))
    )
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


# ---- ar/cpio 归档展开（ADR-934） ----

# GNU ar 长名表（// 成员）读入封顶：超限长名成员
# 跳过、其余照常，不整表读入内存。
_AR_STRING_TABLE_MAX_BYTES = 16 * 1024 * 1024
# BSD ar #1/ 长名前缀封顶（与 cpio 名长同口径）。
_AR_NAME_MAX_BYTES = 8192


def _ar_members(raw, budget, file_size):
    """ar 顺序迭代 → 可收成员（成员段定界视图）。

    只认 !<arch> 普通归档（thin ar 成员在包外文件、
    AIX 大格式都不认，魔数守卫）；GNU 形（name/
    尾斜杠、// 长名表 + /<偏移> 引用、/ 与 /SYM64/
    符号表）与 BSD 形（#1/<长> 名字前缀、__.SYMDEF
    符号表）同认。模式字段带文件类型且非普通文件
    的成员（链接等）跳过；头损坏/成员段越界即收尾
    （顺序格式无从重新同步，已收成员照常）。成员
    口径同压缩包：路径逐段校验、深度 4 层、零大小
    照收、同名后者覆盖由解压侧统一处理。
    """
    raw.seek(0)
    if raw.read(8) != b"!<arch>\n":
        return
    string_table = b""
    while budget[0] > 0:
        header = raw.read(60)
        if len(header) < 60:
            return
        if header[58:60] != b"`\n":
            return
        try:
            size = int(header[48:58].decode("ascii").strip() or "0")
        except (UnicodeDecodeError, ValueError):
            return
        if size < 0:
            return
        start = raw.tell()
        if start + size > file_size:
            return
        budget[0] -= 1
        raw_name = header[:16].decode("utf-8", "replace").strip()
        name = None
        data_start = start
        data_size = size
        if raw_name in ("/", "/SYM64/") or raw_name.startswith("__.SYMDEF"):
            pass  # 符号表不是成员内容
        elif raw_name == "//":
            if size <= _AR_STRING_TABLE_MAX_BYTES:
                raw.seek(start)
                string_table = raw.read(size)
        elif raw_name.startswith("#1/"):
            try:
                name_len = int(raw_name[3:])
            except ValueError:
                name_len = -1
            if 0 < name_len <= min(size, _AR_NAME_MAX_BYTES):
                raw.seek(start)
                name = raw.read(name_len).decode("utf-8", "replace").rstrip("\x00")
                data_start = start + name_len
                data_size = size - name_len
        elif raw_name.startswith("/") and raw_name[1:].isdigit():
            offset = int(raw_name[1:])
            if offset < len(string_table):
                end = string_table.find(b"\n", offset)
                if end < 0:
                    end = len(string_table)
                name = (
                    string_table[offset:end]
                    .decode("utf-8", "replace")
                    .rstrip("\r")
                    .removesuffix("/")
                )
        else:
            name = raw_name.removesuffix("/")
        mode_ok = True
        mode_text = header[40:48].decode("ascii", "replace").strip()
        if mode_text:
            try:
                mode = int(mode_text, 8)
            except ValueError:
                mode_ok = False
            else:
                file_type = mode & 0o170000
                if file_type and file_type != 0o100000:
                    mode_ok = False
        if name and mode_ok:
            parts = _archive_member_rel(name)
            kind = _kind_for_name(parts[-1]) if parts else ""
            if parts and kind:
                yield (
                    parts,
                    kind,
                    data_size,
                    lambda s=data_start, z=data_size: _SectionReader(raw, s, z),
                )
        raw.seek(start + size + (size % 2))


def _expand_ar_cpio(package: Path, budget: list[int]) -> list[tuple[str, str]]:
    """展开一个 .ar/.a/.cpio* → [(kind, file_url)]。

    与压缩包同口径（ADR-865/866）：只收文本/字体/
    快照成员，缓存/封顶/排序复用，嵌套包不递归、
    包内代码从不执行。cpio 走 _cpio_members 单点
    （newc/odc、多段拼接、gz/bz2/xz 压缩形，深度
    同系统包 8 层，零大小硬链接占位口径不变）；
    ar 走 _ar_members（GNU/BSD 两形，深度同压缩包
    4 层）。坏包、无可收成员回 []。
    """
    cache = _zip_cache_dir(package, "typetype-import-ar-cpio")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        raw = open_regular_file(package, "rb")
    except OSError:
        return []
    extracted = None
    lowered = package.name.lower()
    with raw:
        try:
            if lowered.endswith(
                (".cpio", ".cpio.gz", ".cpio.bz2", ".cpio.xz", ".cpio.z", ".cpio.lzma")
            ):
                if lowered.endswith(".gz"):
                    stream = gzip.GzipFile(fileobj=raw)
                elif lowered.endswith(".bz2"):
                    stream = bz2.BZ2File(raw)
                elif lowered.endswith(".xz"):
                    stream = lzma.LZMAFile(raw, format=lzma.FORMAT_XZ)
                elif lowered.endswith(".lzma"):
                    stream = lzma.LZMAFile(raw, format=lzma.FORMAT_ALONE)
                elif lowered.endswith(".z"):
                    stream = _CompressReader(raw)
                else:
                    stream = raw
                extracted = _extract_archive_members(
                    cache, _cpio_members(stream, budget, segments=True)
                )
            else:
                file_size = os.fstat(raw.fileno()).st_size
                extracted = _extract_archive_members(
                    cache, _ar_members(raw, budget, file_size)
                )
        except (OSError, EOFError, lzma.LZMAError, zlib.error):
            return []
    if not extracted:
        return []
    extracted.sort(
        key=lambda item: (len(item[1]) - 1, natural_sort_key("/".join(item[1])))
    )
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


# ---- Unix compress .Z 解码（ADR-935） ----


class _CompressReader(io.RawIOBase):
    """compress LZW 流 → 明文字节流（只读、不可寻道）。

    头 1f 9d + 标志字节（0x80 块模式、低下 5 位最
    大码宽 9–16）；码 LSB 先行、9 位起步，词典满
    一档码宽 +1，码按 8 个一组对齐（变宽/clear 后
    组内剩余填充丢弃）。词典存（前缀码， 尾字节）
    链不存整串， crafted 流也撑不爆内存；码越界/
    头损坏抛 OSError，调用方按坏流口径承接。块模
    式 clear 码（256）重置词典与码宽。
    """

    def __init__(self, raw) -> None:
        self._raw = raw
        header = raw.read(3)
        if len(header) < 3 or header[:2] != b"\x1f\x9d":
            raise OSError("not a compress .Z stream")
        self._block_mode = bool(header[2] & 0x80)
        self._max_bits = header[2] & 0x1F
        if not 9 <= self._max_bits <= 16:
            raise OSError("compress .Z max bits out of range")
        self._buffer = bytearray()
        self._eof = False
        self._chunk = b""
        self._chunk_bitpos = 0
        self._reset_table()
        self._old_code = -1
        self._old_entry = b""

    def _reset_table(self) -> None:
        # (前缀码， 尾字节， 串长)；256 是 clear 占位
        # （块模式）或首个可分配项（非块模式）。
        self._table = [(-1, value, 1) for value in range(256)]
        if self._block_mode:
            self._table.append((-1, 0, 0))
        self._free_ent = len(self._table)
        self._n_bits = 9
        self._maxcode = (1 << self._n_bits) - 1

    def readable(self) -> bool:
        return True

    def _next_code(self) -> int | None:
        if self._free_ent > self._maxcode and self._n_bits < self._max_bits:
            self._n_bits += 1
            self._maxcode = (
                (1 << self._n_bits) - 1
                if self._n_bits < self._max_bits
                else 1 << self._max_bits
            )
            self._chunk = b""
            self._chunk_bitpos = 0
        if self._chunk_bitpos + self._n_bits > len(self._chunk) * 8:
            self._chunk = self._raw.read(self._n_bits)
            self._chunk_bitpos = 0
            if len(self._chunk) * 8 < self._n_bits:
                return None
        value = int.from_bytes(self._chunk, "little") >> self._chunk_bitpos
        self._chunk_bitpos += self._n_bits
        return value & ((1 << self._n_bits) - 1)

    def _entry(self, code: int) -> bytes:
        parts = bytearray()
        while code >= 0:
            prefix, last, _length = self._table[code]
            parts.append(last)
            code = prefix
        parts.reverse()
        return bytes(parts)

    def _decode_one(self) -> bool:
        code = self._next_code()
        if code is None:
            return False
        if self._block_mode and code == 256:
            self._reset_table()
            self._old_code = -1
            self._old_entry = b""
            self._chunk = b""
            self._chunk_bitpos = 0
            return True
        if code < len(self._table) and self._table[code][2]:
            entry = self._entry(code)
        elif code == self._free_ent and self._old_code >= 0:
            entry = self._old_entry + self._old_entry[:1]
        else:
            raise OSError("compress .Z code out of range")
        self._buffer += entry
        if self._old_code >= 0 and self._free_ent < (1 << self._max_bits):
            self._table.append((self._old_code, entry[0], len(self._old_entry) + 1))
            self._free_ent += 1
        self._old_code = code
        self._old_entry = entry
        return True

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            while not self._eof:
                if not self._decode_one():
                    self._eof = True
            size = len(self._buffer)
        while len(self._buffer) < size and not self._eof:
            if not self._decode_one():
                self._eof = True
        out = bytes(self._buffer[:size])
        del self._buffer[:size]
        return out

    def close(self) -> None:
        try:
            self._raw.close()
        finally:
            super().close()


def _expand_single_compressed(path: Path) -> list[tuple[str, str]]:
    """展开一个单文件压缩 → [(kind, file_url)] 或 []。

    与压缩包同缓存口径（路径+mtime+大小作键、7 天
    自清、64MiB 流式封顶）；坏流/超限回 []，调用方
    按空包口径承接（拖放拒绝、命令行明说、对话框
    失败信号）。声明大小未知（gz 头只有模 4GiB 的
    ISIZE，不可信），declared 传 0 只靠流式计数。
    """
    kind, inner = single_compressed_kind(path.name)
    if not kind:
        return []
    cache = _zip_cache_dir(path, "typetype-import-single")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached

    def opener():
        suffix = path.suffix.lower()
        if suffix == ".z":
            return _CompressReader(open_regular_file(path, "rb"))
        if suffix == ".lzma":
            return lzma.LZMAFile(
                open_regular_file(path, "rb"), format=lzma.FORMAT_ALONE
            )
        return {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}[suffix](
            path, "rb"
        )

    extracted = _extract_archive_members(cache, [((inner,), kind, 0, opener)])
    if not extracted:
        return []
    return [(kind, cache.joinpath(inner).as_uri())]


# ---- 电子书展开（ADR-870） ----

_EPUB_DOC_SUFFIXES = (".xhtml", ".html", ".htm")
# container.xml / OPF 是小元数据：声明大小超限即
# 当损坏处理走回落，不给实体膨胀留空间。
_EPUB_META_MAX_BYTES = 1024 * 1024
_EPUB_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "dd",
        "div",
        "dl",
        "dt",
        "figcaption",
        "figure",
        "footer",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "td",
        "th",
        "tr",
        "ul",
    }
)
# script/style 不是正文；rt/rp 是注音（拼音/假名注
# 释混进正文会污染跟打）；head 只取 title 作章名。
_EPUB_SKIP_TAGS = frozenset(
    {"script", "style", "rt", "rp", "noscript", "template", "svg", "select"}
)
# 隐藏元素判定（ADR-872）：hidden 属性、
# aria-hidden=true、行内 display:none /
# visibility:hidden——页面上看不见的文字混进
# 跟打是污染（同办公文档 w:vanish 口径）。
_HTML_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)


class _XhtmlTextExtractor(HTMLParser):
    """XHTML 章节 → 纯文本行 + 章名（ADR-870）。

    块级标签断行、<br> 断行、段内空白折叠（源码
    缩进/换行不是正文）；<pre> 保留原行（诗歌/
    代码的换行是内容）。畸形 XHTML 不抛错——
    HTMLParser 本就容错，抽多少算多少。
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self._current: list[str] = []
        self._skip_depth = 0
        self._tag_stack: list[tuple[str, bool]] = []
        self._hidden_depth = 0
        self._pre_depth = 0
        self._in_head = False
        self._capture: str | None = None  # "title" | "heading"
        self.title_parts: list[str] = []
        self.heading_parts: list[str] = []

    def _flush(self) -> None:
        text = "".join(self._current)
        self._current = []
        if self._pre_depth:
            for line in text.split("\n"):
                if line.strip():
                    self.lines.append(line.rstrip())
            return
        collapsed = " ".join(text.split())
        if collapsed:
            self.lines.append(collapsed)

    def handle_starttag(self, tag: str, attrs) -> None:
        attr_map = {name.lower(): (value or "") for name, value in attrs}
        style = "".join(attr_map.get("style", "").lower().split())
        hidden = (
            "hidden" in attr_map
            or attr_map.get("aria-hidden", "").lower() == "true"
            or "display:none" in style
            or "visibility:hidden" in style
        )
        if tag not in _HTML_VOID_TAGS and len(self._tag_stack) < 100_000:
            self._tag_stack.append((tag, hidden))
            if hidden:
                self._hidden_depth += 1
        if tag == "head":
            self._in_head = True
        elif tag == "title" and self._in_head:
            self._capture = "title"
        elif tag in ("h1", "h2", "h3") and not self.heading_parts:
            self._capture = "heading"
        if tag in _EPUB_SKIP_TAGS:
            self._skip_depth += 1
        if tag == "pre":
            self._flush()
            self._pre_depth += 1
        elif tag in _EPUB_BLOCK_TAGS or tag == "br":
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        floor = max(len(self._tag_stack) - 64, 0)
        for position in range(len(self._tag_stack) - 1, floor - 1, -1):
            if self._tag_stack[position][0] == tag:
                self._hidden_depth -= sum(
                    1 for _tag, hidden in self._tag_stack[position:] if hidden
                )
                del self._tag_stack[position:]
                break
        if tag == "head":
            self._in_head = False
        elif tag == "title" and self._capture == "title":
            self._capture = None
        elif tag in ("h1", "h2", "h3") and self._capture == "heading":
            self._capture = None
        if tag in _EPUB_SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
        if tag == "pre":
            self._flush()
            if self._pre_depth:
                self._pre_depth -= 1
        elif tag in _EPUB_BLOCK_TAGS:
            self._flush()

    def handle_data(self, data: str) -> None:
        if self._capture == "title":
            self.title_parts.append(data)
            return
        if self._in_head or self._skip_depth or self._hidden_depth:
            return
        if self._capture == "heading":
            self.heading_parts.append(data)
        self._current.append(data)

    def result(self) -> tuple[str, str]:
        """(章名, 正文)：章名优先首个标题、次 head title。"""
        self._flush()
        heading = " ".join("".join(self.heading_parts).split())
        title = " ".join("".join(self.title_parts).split())
        return heading or title, "\n".join(self.lines)


def _decode_epub_doc(data: bytes) -> str:
    """章节字节 → 文本：BOM 嗅探（UTF-32/16/8），余 utf-8。"""
    if data.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        return data.decode("utf-32", errors="replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8-sig", errors="replace")


def _epub_member_bytes(
    bundle: zipfile.ZipFile, name: str, max_bytes: int
) -> bytes | None:
    """读一个成员（声明+流式双封顶），失败回 None。"""
    try:
        info = bundle.getinfo(name)
    except KeyError:
        return None
    if info.flag_bits & 0x1 or info.file_size > max_bytes:
        return None
    try:
        with bundle.open(info) as source:
            data = source.read(max_bytes + 1)
    except (OSError, RuntimeError, EOFError, zipfile.BadZipFile):
        return None
    return data if len(data) <= max_bytes else None


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _epub_spine_names(bundle: zipfile.ZipFile) -> list[str]:
    """container.xml → OPF → spine 阅读序的章节成员名。

    任一步失败回 []，调用方回落自然序。nav 目录
    文档与 linear=no 辅助页（封面/版权页多在此）
    不进正文队列；href 相对 OPF 目录解析、去片段。
    """
    container = _epub_member_bytes(
        bundle, "META-INF/container.xml", _EPUB_META_MAX_BYTES
    )
    if container is None:
        return []
    try:
        root = ElementTree.fromstring(container)
    except ElementTree.ParseError:
        return []
    opf_name = ""
    for element in root.iter():
        if _local_tag(element.tag) == "rootfile":
            opf_name = element.get("full-path", "")
            break
    if not opf_name:
        return []
    opf = _epub_member_bytes(bundle, opf_name, _EPUB_META_MAX_BYTES)
    if opf is None:
        return []
    try:
        root = ElementTree.fromstring(opf)
    except ElementTree.ParseError:
        return []
    manifest: dict[str, tuple[str, str, str]] = {}
    spine: list[tuple[str, str]] = []
    for element in root.iter():
        tag = _local_tag(element.tag)
        if tag == "item" and element.get("id"):
            manifest[element.get("id", "")] = (
                element.get("href", ""),
                element.get("media-type", ""),
                element.get("properties", ""),
            )
        elif tag == "itemref" and element.get("idref"):
            spine.append((element.get("idref", ""), element.get("linear", "")))
    opf_dir = posixpath.dirname(opf_name)
    names: list[str] = []
    for idref, linear in spine:
        if linear == "no":
            continue
        href, media_type, properties = manifest.get(idref, ("", "", ""))
        if not href or "nav" in properties.split():
            continue
        if media_type and media_type != "application/xhtml+xml":
            continue
        href = unquote(href.split("#", 1)[0])
        if not href.lower().endswith(_EPUB_DOC_SUFFIXES):
            continue
        name = posixpath.normpath(posixpath.join(opf_dir, href))
        if name.startswith("../") or name == "..":
            continue
        if name not in names:
            names.append(name)
    return names


def _epub_fallback_names(bundle: zipfile.ZipFile) -> list[str]:
    """OPF 不可用时：包内 XHTML 自然序（救畸形书）。

    nav/toc 目录文档按名跳过（目录不是正文）；
    隐藏段与加密成员同压缩包口径跳过。
    """
    names = []
    for info in bundle.infolist():
        if info.is_dir() or info.flag_bits & 0x1:
            continue
        name = _zip_member_name(info)
        lowered = name.lower()
        if not lowered.endswith(_EPUB_DOC_SUFFIXES):
            continue
        parts = name.replace("\\", "/").split("/")
        if any(part.startswith(".") for part in parts):
            continue
        stem = parts[-1].rsplit(".", 1)[0].lower()
        if stem in ("nav", "toc"):
            continue
        names.append(name)
    names.sort(key=natural_sort_key)
    return names


def _epub_chapter_filename(index: int, title: str, member_name: str) -> str:
    """章节缓存文件名：序号保阅读序 + 章名可读。

    章名清洗路径分隔/控制字符并截断；无章名用
    成员主干。序号三位起、自然序下 1000 章后
    仍有序（缓存复用按自然序回放）。
    """
    cleaned = "".join(
        ch if ch not in '/\\:*?"<>|' and ch.isprintable() else " " for ch in title
    )
    cleaned = " ".join(cleaned.split()).strip(". ")[:60].strip()
    if not cleaned:
        stem = member_name.replace("\\", "/").rsplit("/", 1)[-1]
        cleaned = stem.rsplit(".", 1)[0] or "章节"
    return f"{index:03d} {cleaned}.txt"


def _expand_epub(book: Path, budget: list[int]) -> list[tuple[str, str]]:
    """展开一个 .epub → [(text, 章节 txt file_url)]。

    与压缩包同缓存/封顶口径（ADR-870）：章节按
    spine 阅读序抽纯文本落缓存，空章节跳过；坏
    书/无正文回 []，调用方按空包口径承接（拖放
    拒绝、命令行明说、对话框失败信号）。成员扫
    描与文件夹共用 4096 预算。
    """
    cache = _zip_cache_dir(book, "typetype-import-epub")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        bundle = zipfile.ZipFile(book)
    except (OSError, zipfile.BadZipFile):
        return []
    chapters: list[tuple[tuple[str, ...], str, int, object]] = []
    with bundle:
        names = _epub_spine_names(bundle) or _epub_fallback_names(bundle)
        for name in names:
            if budget[0] <= 0:
                break
            budget[0] -= 1
            data = _epub_member_bytes(bundle, name, _MAX_ZIP_MEMBER_BYTES)
            if data is None:
                continue
            extractor = _XhtmlTextExtractor()
            try:
                extractor.feed(_decode_epub_doc(data))
                extractor.close()
            except Exception:  # noqa: BLE001 - 畸形章节不拖垮整书
                continue
            title, text = extractor.result()
            if not text.strip():
                continue
            filename = _epub_chapter_filename(len(chapters) + 1, title, name)
            payload = (text + "\n").encode("utf-8")
            chapters.append(
                ((filename,), "text", len(payload), lambda p=payload: io.BytesIO(p))
            )
    if not chapters:
        return []
    extracted = _extract_archive_members(cache, chapters)
    if not extracted:
        return []
    # _extract_archive_members 回解压序即阅读序，
    # 不再按深度/自然序重排（序号前缀已保序）。
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


# ---- 办公文档展开（ADR-871） ----

# 单成员正文的容器内固定路径（pptx/xlsx 多
# 成员按关系表走，见 _pptx_lines/_xlsx_lines）。
_OFFICE_BODY_MEMBER = {
    ".docx": "word/document.xml",
    ".docm": "word/document.xml",
    ".dotx": "word/document.xml",
    ".dotm": "word/document.xml",
    ".odt": "content.xml",
    ".ott": "content.xml",
    ".odp": "content.xml",
    ".otp": "content.xml",
    ".ods": "content.xml",
    ".ots": "content.xml",
    ".odg": "content.xml",
    ".otg": "content.xml",
    ".sxw": "content.xml",
    ".stw": "content.xml",
    ".sxg": "content.xml",
    ".sxc": "content.xml",
    ".stc": "content.xml",
    ".sxi": "content.xml",
    ".sti": "content.xml",
    ".sxd": "content.xml",
    ".std": "content.xml",
}
# OpenOffice.org 1.x/StarOffice XML（ADR-955）：
# ODF 前身，content.xml 根 office:document-
# content 带 office:class 标明文档类（text/
# spreadsheet/presentation/drawing），与后缀
# 对账、错配不冒充（同扁平 ODF body 对账口
# 径）；.sxg 主控文档同 text 类。公式 .sxm
# 不认（同 .odf 公式口径）。
_LEGACY_OOO_CLASS = {
    ".sxw": frozenset({"text"}),
    ".stw": frozenset({"text"}),
    ".sxg": frozenset({"text", "text-global"}),
    ".sxc": frozenset({"spreadsheet"}),
    ".stc": frozenset({"spreadsheet"}),
    ".sxi": frozenset({"presentation"}),
    ".sti": frozenset({"presentation"}),
    ".sxd": frozenset({"drawing"}),
    ".std": frozenset({"drawing"}),
}
# 演示/表格变体与正体同成员结构（ADR-901）：
# 宏/模板/放映只差 [Content_Types] 声明与宏
# 部件，正文成员路径不变。
_OFFICE_SLIDE_SUFFIXES = frozenset(
    {".pptx", ".pptm", ".potx", ".potm", ".ppsx", ".ppsm"}
)
_OFFICE_SHEET_SUFFIXES = frozenset({".xlsx", ".xlsm", ".xltx", ".xltm"})
_OFFICE_ODS_SUFFIXES = frozenset({".ods", ".ots", ".fods", ".sxc", ".stc"})
# 扁平 ODF（ADR-901）：单文件 XML，根
# office:document 的 body 子元素类型与后缀
# 对账（text/spreadsheet/presentation/
# drawing），错配不冒充。
_FLAT_ODF_BODY = {
    ".fodt": "text",
    ".fods": "spreadsheet",
    ".fodp": "presentation",
    ".fodg": "drawing",
}
# 幻灯片/工作表/抽出行数与列数封顶（entered
# 同步判定，超限只取前部，同 PDF 页数口径）。
_MAX_OFFICE_PARTS = 2000
_MAX_OFFICE_LINES = 200_000
_MAX_SHEET_COLUMNS = 256
# 不进正文的子树（本地名）：修订删除/域代码/注音
# 注释/批注/脚注/修订记录/回落副本（AlternateContent
# 的 Fallback 与 Choice 内容重复，两份都收会翻倍）。
_OFFICE_SKIP_TAGS = frozenset(
    {
        "del",
        "instrText",
        "rt",
        "ruby-text",
        "annotation",
        "note",
        "notes",
        "rPh",
        "tracked-changes",
        "Fallback",
        "sectPr",
        "pPr",
        "rPr",
        "tblPr",
        "trPr",
        "tcPr",
        "styles",
        "automatic-styles",
        "font-face-decls",
        "font-decls",
        "settings",
        "meta",
        "scripts",
    }
)


def _office_inline_text(element: ElementTree.Element) -> str:
    """段落元素 → 行内文本（跳过删除/注释等子树）。

    docx 取 w:t、w:tab、w:br/w:cr；odt 取文本节点、
    text:s（连续空格，c 属性给个数）、text:tab、
    text:line-break。隐藏 run（w:vanish）不进正文。
    """
    parts: list[str] = []

    def walk(node: ElementTree.Element) -> None:
        tag = _local_tag(node.tag)
        if tag in _OFFICE_SKIP_TAGS:
            return
        if tag == "r":
            # docx run：rPr 里有 vanish 是隐藏文字。
            for child in node:
                if _local_tag(child.tag) == "rPr" and any(
                    _local_tag(prop.tag) == "vanish" for prop in child
                ):
                    return
        if tag == "t":
            parts.append(node.text or "")
            return
        if tag in ("tab", "tab-stop"):
            # tab-stop 是 1.x 的 text:tab-stop
            # （ODF 改名 text:tab，ADR-955）。
            parts.append("\t")
            return
        if tag in ("br", "cr", "line-break"):
            parts.append("\n")
            return
        if tag == "s":
            count = 1
            for key, value in node.attrib.items():
                if _local_tag(key) == "c":
                    try:
                        count = min(max(int(value), 0), 1000)
                    except ValueError:
                        count = 1
            parts.append(" " * count)
            return
        if node.text and tag not in ("document", "body", "text"):
            # odt 行内文本直接挂在 span/a/p 上；docx 的
            # 文本只在 w:t 里。纯格式化空白（带换行的
            # 缩进）不是正文，不进。
            if node.text.strip() or "\n" not in node.text:
                parts.append(node.text)
        for child in node:
            walk(child)
            if child.tail and (child.tail.strip() or "\n" not in child.tail):
                parts.append(child.tail)

    walk(element)
    return "".join(parts)


def _office_lines(element: ElementTree.Element) -> list[str]:
    """正文 XML 树 → 文本行（段落/标题/表格行）。"""
    tag = _local_tag(element.tag)
    if tag in _OFFICE_SKIP_TAGS:
        return []
    if tag in ("p", "h"):
        text = _office_inline_text(element)
        return [line for line in text.split("\n") if line.strip()]
    if tag in ("tbl", "table"):
        lines: list[str] = []
        for row in element:
            if _local_tag(row.tag) not in ("tr", "table-row"):
                continue
            cells = []
            for cell in row:
                if _local_tag(cell.tag) not in ("tc", "table-cell"):
                    continue
                cells.append(" ".join(_office_lines(cell)))
            if any(cells):
                lines.append("\t".join(cells))
        return lines
    lines = []
    for child in element:
        lines.extend(_office_lines(child))
    return lines


def _office_xml(
    bundle: zipfile.ZipFile, member: str, budget: list[int]
) -> ElementTree.Element | None:
    """读一个正文 XML 成员（预算内、拒 DOCTYPE）。

    budget 是全文档共享的剩余字节数：多成员
    （幻灯片/工作表）合计封顶 64MiB，单成员
    声明与流式双封顶同电子书口径。坏成员回
    None，调用方跳过不拖垮整份。带 ENTITY
    声明的拒绝防实体膨胀；无 ENTITY 的
    DOCTYPE 放行——1.x 真文档 content.xml
    带外部 DTD 声明（office.dtd，expat 不
    跟随外部 DTD，未声明实体解析即失败），
    一律拒 DOCTYPE 会把真 .sxw 全挡在门外
    （ADR-955）。
    """
    if budget[0] <= 0:
        return None
    data = _epub_member_bytes(bundle, member, budget[0])
    if data is None:
        return None
    budget[0] -= len(data)
    if b"<!ENTITY" in data:
        return None
    try:
        return ElementTree.fromstring(data)
    except ElementTree.ParseError:
        return None


def _office_rels(
    bundle: zipfile.ZipFile, member: str, budget: list[int]
) -> dict[str, str]:
    """成员的关系表 → {Id: 容器内目标路径}。

    pptx/xlsx 的幻灯片/工作表顺序与文件名由
    presentation.xml/workbook.xml 的 r:id 经
    _rels 指向（文件名序号不等于播放/排列序，
    删页后更对不上）。外部目标不收，目标按
    成员所在目录归一。
    """
    directory, _, name = member.rpartition("/")
    rels_member = (
        f"{directory}/_rels/{name}.rels" if directory else f"_rels/{name}.rels"
    )
    root = _office_xml(bundle, rels_member, budget)
    targets: dict[str, str] = {}
    if root is None:
        return targets
    for rel in root:
        if _local_tag(rel.tag) != "Relationship":
            continue
        if rel.get("TargetMode") == "External":
            continue
        rel_id = rel.get("Id") or ""
        target = rel.get("Target") or ""
        if not rel_id or not target:
            continue
        if target.startswith("/"):
            resolved = posixpath.normpath(target.lstrip("/"))
        else:
            resolved = posixpath.normpath(posixpath.join(directory, target))
        if resolved.startswith("../") or resolved == "..":
            continue
        targets[rel_id] = resolved
    return targets


def _office_rid(element: ElementTree.Element) -> str:
    """元素的 r:id（与普通 id 属性区分命名空间）。"""
    for key, value in element.attrib.items():
        if key.endswith("}id"):
            return value
    return ""


def _pptx_lines(bundle: zipfile.ZipFile, budget: list[int]) -> list[str]:
    """演示文稿 → 文本行（播放序，隐藏页跳过）。

    顺序取 presentation.xml 的 sldIdLst 经关系
    表指向的幻灯片成员；关系表缺失/对不上时
    回落 ppt/slides/slide*.xml 自然序。每页按
    段落/表格抽（a:p/a:t 与 docx 同本地名口
    径）；演讲者备注在 notesSlides 成员里，
    不读、不进正文。
    """
    members: list[str] = []
    root = _office_xml(bundle, "ppt/presentation.xml", budget)
    if root is not None:
        rels = _office_rels(bundle, "ppt/presentation.xml", budget)
        for element in root.iter():
            if _local_tag(element.tag) != "sldId":
                continue
            if element.get("show") in ("0", "false"):
                continue
            target = rels.get(_office_rid(element), "")
            if target:
                members.append(target)
    if not members:
        members = sorted(
            (
                name
                for name in bundle.namelist()
                if name.startswith("ppt/slides/slide") and name.endswith(".xml")
            ),
            key=natural_sort_key,
        )
    lines: list[str] = []
    for member in members[:_MAX_OFFICE_PARTS]:
        slide = _office_xml(bundle, member, budget)
        if slide is None:
            continue
        lines.extend(_office_lines(slide))
        if len(lines) >= _MAX_OFFICE_LINES:
            break
    return lines[:_MAX_OFFICE_LINES]


def _xlsx_cell_text(cell: ElementTree.Element, shared: list[str]) -> str:
    """一个单元格 → 显示文本（公式只取缓存值）。

    t=s 查共享字符串表、inlineStr 取内联文本、
    str 取公式缓存字符串、b 是布尔、e 是错误
    值（不进正文）；无 t 是数字，整数形去掉
    小数尾巴。日期/货币等数字格式在 styles
    里，不解读、按原值进（已知局限）。
    """
    cell_type = cell.get("t") or ""
    value = ""
    inline = None
    for child in cell:
        tag = _local_tag(child.tag)
        if tag == "v":
            value = child.text or ""
        elif tag == "is":
            inline = child
    if cell_type == "inlineStr":
        return _office_inline_text(inline) if inline is not None else ""
    if cell_type == "s":
        try:
            index = int(value)
        except ValueError:
            return ""
        return shared[index] if 0 <= index < len(shared) else ""
    if cell_type == "e":
        return ""
    if cell_type == "b":
        return "TRUE" if value in ("1", "true") else "FALSE" if value else ""
    if cell_type in ("str", "") and value:
        try:
            number = float(value)
        except ValueError:
            return value
        if number == int(number) and abs(number) < 1e15:
            return str(int(number))
        return repr(number)
    return value


def _xlsx_sheet_lines(sheet: ElementTree.Element, shared: list[str]) -> list[str]:
    """一张工作表 → 文本行（行内单元格制表符连）。

    稀疏单元格按 r 属性列字母补空位保列对齐
    （词表两列中间缺一格不串列），列数封顶
    256；整行全空跳过。
    """
    lines: list[str] = []
    for row in sheet.iter():
        if _local_tag(row.tag) != "row":
            continue
        cells: dict[int, str] = {}
        next_column = 0
        for cell in row:
            if _local_tag(cell.tag) != "c":
                continue
            ref = cell.get("r") or ""
            column = 0
            for char in ref:
                if not char.isalpha():
                    break
                column = column * 26 + (ord(char.upper()) - ord("A") + 1)
            column = column - 1 if column else next_column
            next_column = column + 1
            if column >= _MAX_SHEET_COLUMNS:
                continue
            text = _xlsx_cell_text(cell, shared).strip()
            if text:
                cells[column] = text
        if cells:
            width = max(cells) + 1
            lines.append("\t".join(cells.get(index, "") for index in range(width)))
        if len(lines) >= _MAX_OFFICE_LINES:
            break
    return lines


def _xlsx_lines(bundle: zipfile.ZipFile, budget: list[int]) -> list[str]:
    """电子表格 → 文本行（工作表排列序）。

    表序与表名取 workbook.xml 经关系表指向的
    工作表成员，隐藏表跳过；关系表缺失回落
    xl/worksheets/sheet*.xml 自然序。多张表
    时表名作一行标在该表内容前（单表不标，
    同电子书章名口径的简化）。共享字符串表
    先读，注音 rPh 不进正文。
    """
    shared: list[str] = []
    shared_root = _office_xml(bundle, "xl/sharedStrings.xml", budget)
    if shared_root is not None:
        for item in shared_root:
            if _local_tag(item.tag) == "si":
                shared.append(_office_inline_text(item))
    sheets: list[tuple[str, str]] = []
    root = _office_xml(bundle, "xl/workbook.xml", budget)
    if root is not None:
        rels = _office_rels(bundle, "xl/workbook.xml", budget)
        for element in root.iter():
            if _local_tag(element.tag) != "sheet":
                continue
            if (element.get("state") or "") in ("hidden", "veryHidden"):
                continue
            target = rels.get(_office_rid(element), "")
            if target:
                sheets.append((element.get("name") or "", target))
    if not sheets:
        sheets = [
            ("", name)
            for name in sorted(
                (
                    name
                    for name in bundle.namelist()
                    if name.startswith("xl/worksheets/sheet") and name.endswith(".xml")
                ),
                key=natural_sort_key,
            )
        ]
    lines: list[str] = []
    named = len(sheets) > 1
    for name, member in sheets[:_MAX_OFFICE_PARTS]:
        sheet = _office_xml(bundle, member, budget)
        if sheet is None:
            continue
        sheet_lines = _xlsx_sheet_lines(sheet, shared)
        if not sheet_lines:
            continue
        if named and name.strip():
            lines.append(name.strip())
        lines.extend(sheet_lines)
        if len(lines) >= _MAX_OFFICE_LINES:
            break
    return lines[:_MAX_OFFICE_LINES]


def _ods_lines(root: ElementTree.Element) -> list[str]:
    """OpenDocument 表格 → 文本行（表序同 xlsx）。

    行/列重复属性（空行常写成重复一百多万
    行）不展开：空行整行跳过、非空行重复封
    顶、列重复封顶 256。合并格的影子格
    covered-table-cell 不进正文。多张表表名
    作一行，同 xlsx 口径。
    """
    tables = [element for element in root.iter() if _local_tag(element.tag) == "table"]
    # 单元格内嵌套表只算外层（内层行已随外层
    # 单元格文本进，不重复收）。
    outer = []
    for table in tables:
        if any(table is not other and _is_descendant(table, other) for other in tables):
            continue
        outer.append(table)
    lines: list[str] = []
    named = len(outer) > 1
    for table in outer[:_MAX_OFFICE_PARTS]:
        table_lines: list[str] = []
        rows: list[ElementTree.Element] = []

        def collect_rows(element: ElementTree.Element) -> None:
            for child in element:
                tag = _local_tag(child.tag)
                if tag == "table-row":
                    rows.append(child)
                elif tag not in ("table-cell", "covered-table-cell"):
                    collect_rows(child)

        collect_rows(table)
        for row in rows:
            cells: list[str] = []
            for cell in row:
                tag = _local_tag(cell.tag)
                if tag == "covered-table-cell":
                    cells.append("")
                    continue
                if tag != "table-cell":
                    continue
                text = " ".join(_office_lines(cell)).strip()
                repeat = 1
                for key, value in cell.attrib.items():
                    if _local_tag(key) == "number-columns-repeated":
                        try:
                            repeat = max(int(value), 1)
                        except ValueError:
                            repeat = 1
                cells.extend([text] * min(repeat, _MAX_SHEET_COLUMNS))
                if len(cells) >= _MAX_SHEET_COLUMNS:
                    break
            cells = cells[:_MAX_SHEET_COLUMNS]
            while cells and not cells[-1]:
                cells.pop()
            if not any(cells):
                continue
            repeat = 1
            for key, value in row.attrib.items():
                if _local_tag(key) == "number-rows-repeated":
                    try:
                        repeat = max(int(value), 1)
                    except ValueError:
                        repeat = 1
            table_lines.extend(["\t".join(cells)] * min(repeat, 100))
            if len(table_lines) >= _MAX_OFFICE_LINES:
                break
        if not table_lines:
            continue
        name = ""
        for key, value in table.attrib.items():
            if _local_tag(key) == "name":
                name = value.strip()
        if named and name:
            lines.append(name)
        lines.extend(table_lines)
        if len(lines) >= _MAX_OFFICE_LINES:
            break
    return lines[:_MAX_OFFICE_LINES]


def _is_descendant(element: ElementTree.Element, ancestor: ElementTree.Element) -> bool:
    return any(node is element for node in ancestor.iter())


def _flat_odf_lines(data: bytes, suffix: str) -> list[str]:
    """扁平 ODF 单文件 XML → 文本行（ADR-901）。

    根只认 office:document、body 子元素类型
    与后缀对账（.fodt=text、.fods=spreadsheet、
    .fodp=presentation、.fodg=drawing），改扩
    展名的 XML 与互改的四种扁平文档回 [] 不
    冒充。只抽 body：meta/settings/scripts/
    styles 等子树由 _OFFICE_SKIP_TAGS 跳过，
    脚本从不执行。带 ENTITY 声明的拒绝防实
    体膨胀；编码声明 expat 不认识（如 gbk）
    时回落网页解码单点按声明解、剥 XML 声明
    再解析（同 FB2/XLIFF 口径）。
    """
    if b"<!ENTITY" in data[:65536]:
        return []
    try:
        root = ElementTree.fromstring(data)
    except (ElementTree.ParseError, ValueError):
        text = _decode_html_doc(data)
        text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text, count=1)
        try:
            root = ElementTree.fromstring(text.encode("utf-8"))
        except (ElementTree.ParseError, ValueError):
            return []
    if _local_tag(root.tag) != "document":
        return []
    body = None
    for child in root:
        if _local_tag(child.tag) == "body":
            body = child
            break
    if body is None or not len(body):
        return []
    if _local_tag(body[0].tag) != _FLAT_ODF_BODY[suffix]:
        return []
    lines = _ods_lines(body) if suffix == ".fods" else _office_lines(body)
    return lines[:_MAX_OFFICE_LINES]


def _expand_office(document: Path) -> list[tuple[str, str]]:
    """展开一个办公文档 → [(text, 抽出 txt 的 URL)]。

    与电子书同缓存/封顶口径（ADR-871/875/
    901/955）：文字处理正文、演示幻灯片文
    字、表格单元格、绘图文字框抽成单个纯文
    本 .txt（文件名取文档主干）；宏/模板/放
    映变体与正体同成员结构，宏部件从不读、
    不执行；扁平 ODF 读单文件 XML、根与
    body 类型与后缀对账；1.x 家族 content.xml
    根 office:class 与后缀对账。坏文档/无正
    文/加密（非 zip）回 []，调用方按空包口
    径承接。正文 XML 合计封顶 64MiB、带
    ENTITY 声明的拒绝（防实体膨胀，无
    ENTITY 的外部 DTD 声明放行，1.x 真文档
    带之）。
    """
    suffix = document.suffix.lower()
    if suffix not in OFFICE_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-office")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    if suffix in _FLAT_ODF_BODY:
        try:
            data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
        except OSError:
            return []
        lines = _flat_odf_lines(data, suffix)
    else:
        try:
            bundle = zipfile.ZipFile(document)
        except (OSError, zipfile.BadZipFile):
            return []
        budget = [_MAX_ZIP_TOTAL_BYTES]
        with bundle:
            if suffix in _OFFICE_SLIDE_SUFFIXES:
                lines = _pptx_lines(bundle, budget)
            elif suffix in _OFFICE_SHEET_SUFFIXES:
                lines = _xlsx_lines(bundle, budget)
            else:
                root = _office_xml(bundle, _OFFICE_BODY_MEMBER[suffix], budget)
                if root is None:
                    return []
                if suffix in _LEGACY_OOO_CLASS:
                    # ADR-955：1.x 根与 office:class
                    # 与后缀对账，改扩展名的 ODF/
                    # 互改的四类 1.x 文档不冒充。
                    doc_class = ""
                    for key, value in root.attrib.items():
                        if _local_tag(key) == "class":
                            doc_class = value
                    if (
                        _local_tag(root.tag) != "document-content"
                        or doc_class not in _LEGACY_OOO_CLASS[suffix]
                    ):
                        return []
                lines = (
                    _ods_lines(root)
                    if suffix in _OFFICE_ODS_SUFFIXES
                    else _office_lines(root)
                )
    if not lines:
        return []
    stem = "".join(
        ch if ch not in '/\\:*?"<>|' and ch.isprintable() else " "
        for ch in document.stem
    )
    filename = (" ".join(stem.split()).strip(". ")[:80].strip() or "文档") + ".txt"
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    extracted = _extract_archive_members(
        cache, [((filename,), "text", len(payload), lambda: io.BytesIO(payload))]
    )
    if not extracted:
        return []
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


# ---- 富文本展开（ADR-872） ----


def _decode_html_doc(data: bytes) -> str:
    """网页字节 → 文本：BOM 优先，次 meta/XML 编码声明。

    中文浏览器另存页常见 GBK 且只在 <meta charset>
    里声明；gb2312/gbk 统一按 gb18030 解（超集）。
    声明的编码不认识/解不开回落 utf-8 replace，
    畸形页面抽多少算多少，不抛错。
    """
    if data.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        return data.decode("utf-32", errors="replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig", errors="replace")
    match = re.search(
        rb"(?:charset|encoding)\s*=\s*[\"']?\s*([A-Za-z0-9._-]+)",
        data[:4096],
        re.IGNORECASE,
    )
    if match:
        name = match.group(1).decode("ascii", errors="replace").lower()
        if name in ("gb2312", "gbk", "gb-2312", "x-gbk"):
            name = "gb18030"
        try:
            codecs.lookup(name)
        except LookupError:
            name = ""
        if name:
            return data.decode(name, errors="replace")
    return data.decode("utf-8", errors="replace")


# RTF 不进正文的目的地组（字体/颜色/样式表、图片、
# 页眉页脚、脚注批注、列表与主题元数据等）。
_RTF_SKIP_DESTINATIONS = frozenset(
    {
        "fonttbl",
        "colortbl",
        "stylesheet",
        "info",
        "pict",
        "object",
        "objdata",
        "header",
        "headerl",
        "headerr",
        "headerf",
        "footer",
        "footerl",
        "footerr",
        "footerf",
        "footnote",
        "annotation",
        "atnauthor",
        "listtable",
        "listoverridetable",
        "rsidtbl",
        "generator",
        "themedata",
        "colorschememapping",
        "datastore",
        "latentstyles",
        "wgrffmtfilter",
        "shpinst",
        "shprslt",
        "nonshppict",
        "background",
        "filetbl",
        "revtbl",
        "protusertbl",
        "keycode",
        "bkmkstart",
        "bkmkend",
    }
)
_RTF_SYMBOL_WORDS = {
    "bullet": "•",
    "endash": "–",
    "emdash": "—",
    "lquote": "‘",
    "rquote": "’",
    "ldblquote": "“",
    "rdblquote": "”",
    "enspace": " ",
    "emspace": " ",
    "qmspace": " ",
}
_RTF_CODEPAGES = {
    932: "shift_jis",
    936: "gb18030",
    949: "euc_kr",
    950: "big5",
    65001: "utf-8",
}


def _rtf_text(data: bytes) -> str:
    """RTF 字节 → 纯文本；不是 RTF/无正文回空串。

    有界手写解析：组栈复制状态（跳过目的地、
    \\uc 回落字数、隐藏/修订删除），\\'xx 字节
    与原始高字节攒齐按 ansicpg 代码页解码（GBK
    双字节不拆），\\uN 按 UTF-16 码元收集、代理
    对在收尾合并。深度封顶防畸形嵌套耗尽栈。
    """
    stripped = data.lstrip(b"\xef\xbb\xbf \t\r\n")
    if not stripped.startswith(b"{\\rtf"):
        return ""
    codepage = "cp1252"
    # 状态栈：[skip, uc, hidden, pending, star]
    # pending=组内首个控制词未判定目的地。
    stack: list[list] = [[False, 1, False, True, False]]
    out: list[str] = []
    pending_bytes = bytearray()
    skip_fallback = 0

    def flush_bytes() -> None:
        if pending_bytes:
            out.append(bytes(pending_bytes).decode(codepage, errors="replace"))
            pending_bytes.clear()

    def visible() -> bool:
        return not stack[-1][0] and not stack[-1][2]

    index = 0
    size = len(data)
    while index < size:
        byte = data[index]
        if byte == 0x7B:  # {
            if len(stack) >= 200:
                return ""
            parent = stack[-1]
            stack.append([parent[0], parent[1], parent[2], True, False])
            index += 1
            continue
        if byte == 0x7D:  # }
            flush_bytes()
            if len(stack) > 1:
                stack.pop()
            index += 1
            continue
        if byte in (0x0D, 0x0A):
            index += 1
            continue
        if byte != 0x5C:  # 普通文本字节
            if skip_fallback:
                skip_fallback -= 1
            elif visible():
                pending_bytes.append(byte)
            stack[-1][3] = False
            index += 1
            continue
        # 反斜杠：控制词 / 控制符号 / \'xx
        index += 1
        if index >= size:
            break
        following = data[index]
        if following == 0x27:  # \'xx 十六进制字节
            hex_part = data[index + 1 : index + 3]
            try:
                value = int(hex_part, 16)
            except ValueError:
                index += 1
                continue
            if skip_fallback:
                skip_fallback -= 1
            elif visible():
                pending_bytes.append(value)
            stack[-1][3] = False
            index += 3
            continue
        if following in (0x0D, 0x0A):  # \<换行> 同 \par
            if visible():
                flush_bytes()
                out.append("\n")
            index += 1
            continue
        if not (0x41 <= following <= 0x5A or 0x61 <= following <= 0x7A):
            symbol = chr(following)
            if symbol == "*":
                stack[-1][4] = True
            elif visible():
                flush_bytes()
                out.append(
                    {
                        "{": "{",
                        "}": "}",
                        "\\": "\\",
                        "~": "\u00a0",
                        "_": "\u2011",
                    }.get(symbol, "")
                )
            index += 1
            continue
        start = index
        while index < size and (
            0x41 <= data[index] <= 0x5A or 0x61 <= data[index] <= 0x7A
        ):
            index += 1
        word = data[start:index].decode("ascii")
        number: int | None = None
        sign = 1
        if index < size and data[index] == 0x2D:  # -
            sign = -1
            index += 1
        digits_start = index
        while index < size and 0x30 <= data[index] <= 0x39:
            index += 1
        if index > digits_start:
            number = sign * int(data[digits_start:index])
        elif sign < 0:
            index -= 1
        if index < size and data[index] == 0x20:  # 分隔空格
            index += 1
        state = stack[-1]
        if state[3]:
            state[3] = False
            if word in _RTF_SKIP_DESTINATIONS or state[4]:
                # {\*\...} 是可忽略目的地：不认识的一律
                # 跳过（书签/批注引用等不是正文）。
                state[0] = True
                continue
        if word == "ansicpg" and number is not None:
            flush_bytes()
            candidate = _RTF_CODEPAGES.get(number, f"cp{number}")
            try:
                codecs.lookup(candidate)
                codepage = candidate
            except LookupError:
                pass
            continue
        if word == "uc" and number is not None:
            state[1] = max(number, 0)
            continue
        if word in ("v", "deleted"):
            state[2] = number != 0
            continue
        if not visible():
            continue
        if word == "u" and number is not None:
            flush_bytes()
            out.append(chr(number if number >= 0 else number + 65536))
            skip_fallback = state[1]
        elif word in ("par", "line", "sect", "page", "row"):
            flush_bytes()
            out.append("\n")
        elif word in ("tab", "cell"):
            flush_bytes()
            out.append("\t")
        elif word in _RTF_SYMBOL_WORDS:
            flush_bytes()
            out.append(_RTF_SYMBOL_WORDS[word])
    flush_bytes()
    # \u 代理对合并、孤代理换替换符。
    text = (
        "".join(out)
        .encode("utf-16-le", errors="surrogatepass")
        .decode("utf-16-le", errors="replace")
    )
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def _expand_rich_text(document: Path) -> list[tuple[str, str]]:
    """展开一个网页/RTF → [(text, 抽出 txt 的 URL)]。

    与办公文档同缓存/封顶口径（ADR-872）：正文抽
    成单个纯文本 .txt（文件名取原文件主干）；坏
    文件/无正文/超 64MiB 回 []，调用方按空包口径
    承接。网页不做正文抽取算法（导航/页脚等可见
    文字都在），只剥脚本/样式/隐藏元素。
    """
    suffix = document.suffix.lower()
    if suffix not in RICH_TEXT_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-richtext")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        # ADR-747：普通文件判定 + 有界读单点，
        # FIFO/设备不挂死、超 64MiB 抛错回空。
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    if suffix == ".rtf":
        text = _rtf_text(data)
    else:
        extractor = _XhtmlTextExtractor()
        try:
            extractor.feed(_decode_html_doc(data))
            extractor.close()
        except Exception:  # noqa: BLE001 - 畸形页面不拖垮导入
            return []
        _title, text = extractor.result()
    if not text.strip():
        return []
    stem = "".join(
        ch if ch not in '/\\:*?"<>|' and ch.isprintable() else " "
        for ch in document.stem
    )
    filename = (" ".join(stem.split()).strip(". ")[:80].strip() or "文档") + ".txt"
    payload = (text.rstrip("\n") + "\n").encode("utf-8")
    extracted = _extract_archive_members(
        cache, [((filename,), "text", len(payload), lambda: io.BytesIO(payload))]
    )
    if not extracted:
        return []
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


# ---- PDF 展开（ADR-873） ----


def _expand_pdf(document: Path) -> list[tuple[str, str]]:
    """展开一个 .pdf → [(text, 抽出 txt 的 URL)]。

    与富文本同缓存/封顶口径（ADR-873）：逐页抽
    文字层为单个纯文本 .txt（文件名取原文件主
    干），空行不进正文（同电子书/办公文档）；
    加密（需密码）、扫描图片型（无文字层）、
    损坏、超 64MiB 一律回 []，调用方按空包口
    径承接。QtPdf 自行打开文件，先经
    ensure_regular_file 做普通文件预检（ADR-747，
    FIFO/设备不挂死）并以 stat 尺寸封顶；QtPdf
    懒导入，模块缺失（平台未带 addons）回 []。
    """
    if document.suffix.lower() not in PDF_SUFFIXES + ILLUSTRATOR_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-pdf")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        ensure_regular_file(document)
        if document.stat().st_size > _MAX_ZIP_MEMBER_BYTES:
            return []
    except OSError:
        return []
    try:
        from PySide6.QtPdf import QPdfDocument
    except ImportError:
        return []
    pdf = QPdfDocument()
    try:
        pdf.load(str(document))
        if pdf.status() != QPdfDocument.Status.Ready:
            return []
        lines: list[str] = []
        total_chars = 0
        for page in range(min(pdf.pageCount(), _MAX_PDF_PAGES)):
            for line in pdf.getAllText(page).text().splitlines():
                cleaned = line.rstrip()
                if not cleaned.strip():
                    continue
                lines.append(cleaned)
                total_chars += len(cleaned) + 1
            if total_chars > _MAX_PDF_TEXT_CHARS:
                break
    except Exception:  # noqa: BLE001 - 畸形 PDF 不拖垮导入
        return []
    finally:
        pdf.close()
    if not lines:
        return []
    stem = "".join(
        ch if ch not in '/\\:*?"<>|' and ch.isprintable() else " "
        for ch in document.stem
    )
    filename = (" ".join(stem.split()).strip(". ")[:80].strip() or "文档") + ".txt"
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    extracted = _extract_archive_members(
        cache, [((filename,), "text", len(payload), lambda: io.BytesIO(payload))]
    )
    if not extracted:
        return []
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


# ---- 字幕展开（ADR-874） ----

# 时间轴行（SRT 逗号毫秒 / VTT 点毫秒、小时可省）。
_SUBTITLE_TIMING_RE = re.compile(r"^\d{1,3}:\d{2}(?::\d{2})?[.,]\d{1,3}\s*-->")
_SUBTITLE_TAG_RE = re.compile(r"<[^>]*>")
_SUBTITLE_OVERRIDE_RE = re.compile(r"\{[^}]*\}")


def _clean_cue_text(raw: str) -> list[str]:
    """一条字幕的原始文本 → 台词行（剥标签/特效码）。

    HTML 形标签（<i>/<font>/<v 名字>/VTT 内嵌时间戳）、
    ASS 特效覆写块 {\\an8}、实体转义都不进正文；
    空行不进（同电子书/办公文档口径）。
    """
    text = _SUBTITLE_OVERRIDE_RE.sub("", raw)
    text = _SUBTITLE_TAG_RE.sub("", text)
    text = _html_unescape(text)
    return [line.strip() for line in text.splitlines() if line.strip()]


def _srt_vtt_lines(text: str, *, vtt: bool) -> list[str]:
    """SRT/VTT → 台词行：只取时间轴行之后的正文。

    序号、cue 标识、时间轴与 VTT 的 WEBVTT 头、
    NOTE/STYLE/REGION 块不进正文；无时间轴的块
    不是一条字幕，跳过（畸形块不拖垮整份）。
    """
    lines: list[str] = []
    for block in re.split(r"\n[ \t]*\n", text.replace("\r\n", "\n")):
        block_lines = [line for line in block.split("\n") if line.strip()]
        if not block_lines:
            continue
        if vtt and block_lines[0].split(None, 1)[0] in (
            "WEBVTT",
            "NOTE",
            "STYLE",
            "REGION",
        ):
            continue
        timing = next(
            (
                index
                for index, line in enumerate(block_lines)
                if _SUBTITLE_TIMING_RE.match(line.strip())
            ),
            None,
        )
        if timing is None:
            continue
        lines.extend(_clean_cue_text("\n".join(block_lines[timing + 1 :])))
    return lines


def _ass_lines(text: str) -> list[str]:
    """ASS/SSA → 台词行：只取 [Events] 的 Dialogue。

    Text 列位置按 Format 行判定（列序各工具不一），
    缺 Format 时按标准列序（Text 第 10 列）；Comment
    行与样式/字体段不进正文。\\N/\\n 是行内换行、
    \\h 是硬空格，特效覆写块由 _clean_cue_text 剥。
    """
    lines: list[str] = []
    in_events = False
    text_index = 9
    field_count = 10
    for raw_line in text.replace("\r\n", "\n").split("\n"):
        line = raw_line.strip()
        if line.startswith("[") and line.endswith("]"):
            in_events = line.lower() == "[events]"
            continue
        if not in_events:
            continue
        if line.lower().startswith("format:"):
            fields = [field.strip().lower() for field in line[7:].split(",")]
            if "text" in fields:
                text_index = fields.index("text")
                field_count = len(fields)
            continue
        if not line.lower().startswith("dialogue:"):
            continue
        parts = line[9:].split(",")
        if len(parts) <= text_index:
            continue
        if len(parts) > field_count:
            # 台词本身含逗号：多出的段并回 Text 列
            # （Text 在末列是常态，非末列同样成立）。
            excess = len(parts) - field_count
            parts[text_index : text_index + excess + 1] = [
                ",".join(parts[text_index : text_index + excess + 1])
            ]
        cue = (
            parts[text_index]
            .replace("\\N", "\n")
            .replace("\\n", "\n")
            .replace("\\h", " ")
        )
        lines.extend(_clean_cue_text(cue))
    return lines


# SBV 时间轴行（YouTube 导出：起,止 逗号分隔）。
_SBV_TIMING_RE = re.compile(
    r"^\d{1,3}:\d{2}:\d{2}[.,]\d{1,3}\s*,\s*\d{1,3}:\d{2}:\d{2}[.,]\d{1,3}\s*$"
)
# SAMI 的 SYNC 切分与要整段丢弃的头/样式/注释。
_SAMI_SYNC_RE = re.compile(r"<\s*sync\b[^>]*>", re.IGNORECASE)
_SAMI_DROP_RE = re.compile(
    r"<!--.*?-->|<\s*(head|style|title)\b[^>]*>.*?</\s*\1\s*>",
    re.IGNORECASE | re.DOTALL,
)
_SAMI_BREAK_RE = re.compile(r"<\s*(br|p)\b[^>]*>", re.IGNORECASE)


def _sbv_lines(text: str) -> list[str]:
    """SBV → 台词行：只取时间轴行之后的正文。

    块与块之间空行分隔（个别导出无空行、时间轴
    行直接跟在上一条台词后，同样切分）；无时间
    轴的散行不是一条字幕，跳过。台词里的 <br>
    是行内换行。
    """
    lines: list[str] = []
    in_cue = False
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw_line.strip()
        if _SBV_TIMING_RE.match(line):
            in_cue = True
            continue
        if not line:
            in_cue = False
            continue
        if in_cue:
            cue = re.sub(r"<\s*br\b[^>]*>", "\n", line, flags=re.IGNORECASE)
            lines.extend(_clean_cue_text(cue))
    return lines


def _ttml_cue_lines(paragraph: ElementTree.Element) -> list[str]:
    """一个 TTML <p> → 台词行（span 拼、br 断行）。

    display="none" 的 span/p 是隐藏轨，不进正文；
    排版缩进的空白折成单个空格（xml:space 默认
    collapse 口径），行首尾空白去掉。
    """
    parts: list[str] = []

    def walk(node: ElementTree.Element) -> None:
        if any(
            _local_tag(key) == "display" and value.strip().lower() == "none"
            for key, value in node.attrib.items()
        ):
            return
        if node.text:
            parts.append(node.text)
        for child in node:
            if _local_tag(child.tag) == "br":
                # 哨兵区别于排版换行：源文件缩进
                # 换行只是空白，<br/> 才是断行。
                parts.append("\x00")
            else:
                walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(paragraph)
    lines = []
    for line in "".join(parts).split("\x00"):
        cleaned = " ".join(line.split())
        if cleaned:
            lines.append(cleaned)
    return lines


def _ttml_lines(text: str) -> list[str]:
    """TTML/DFXP → 台词行：只取 body 里的 <p>。

    根元素不是 tt 的不是 TTML（改扩展名的 XML
    不冒充），回 []；head 里的样式/区域/元数据
    （含 ttm:title）不进正文。带 ENTITY 声明的
    拒绝（防实体膨胀，同 FB2 口径）。编码已由
    decode_local_text 判定（GBK/UTF-16 可救），
    XML 声明剥掉再解析、声明里的编码不再左右。
    """
    if "<!ENTITY" in text[:65536]:
        return []
    stripped = re.sub(r"^\s*<\?xml[^>]*\?>", "", text, count=1)
    stripped = re.sub(r"<!DOCTYPE[^>\[]*(\[[^\]]*\])?\s*>", "", stripped, count=1)
    try:
        root = ElementTree.fromstring(stripped.encode("utf-8"))
    except (ElementTree.ParseError, ValueError):
        return []
    if _local_tag(root.tag) != "tt":
        return []
    bodies = [node for node in root.iter() if _local_tag(node.tag) == "body"]
    scopes = bodies or [root]
    lines: list[str] = []
    for scope in scopes:
        for node in scope.iter():
            if _local_tag(node.tag) == "p":
                lines.extend(_ttml_cue_lines(node))
    return lines


def _sami_lines(text: str) -> list[str]:
    """SAMI → 台词行：只取 SYNC 段里的正文。

    head/style/title 与注释整段丢弃；SYNC 之后
    的 <P Class=...> 各语言轨逐行进（同 ASS 双
    语口径），清屏段（只有 &nbsp;）与无 SYNC
    的散行不进。没有 SYNC 的不是 SAMI（改扩展
    名的 HTML 不冒充），回 []。
    """
    if not _SAMI_SYNC_RE.search(text):
        return []
    cleaned = _SAMI_DROP_RE.sub("", text)
    lines: list[str] = []
    for segment in _SAMI_SYNC_RE.split(cleaned)[1:]:
        segment = re.split(r"</\s*(body|sami)\s*>", segment, flags=re.IGNORECASE)[0]
        cue = _SAMI_BREAK_RE.sub("\n", segment)
        for line in _clean_cue_text(cue):
            # &nbsp; 清屏段解出来是 U+00A0，不是台词。
            if line.strip("\u00a0 \t"):
                lines.append(line.replace("\u00a0", " ").strip())
    return [line for line in lines if line]


def _expand_subtitle(document: Path) -> list[tuple[str, str]]:
    """展开一个字幕文件 → [(text, 抽出 txt 的 URL)]。

    与 PDF 同缓存/封顶口径（ADR-874）：台词抽成单个
    纯文本 .txt（文件名取原文件主干），序号/时间轴/
    样式标签不进正文，相邻完全相同的台词行只留一
    份（滚动字幕同一句逐字重复多条，重复打无意义；
    非相邻的重复台词照留）。编码走本地文本单点
    decode_local_text（BOM → utf-8 → gb18030，中文
    字幕常见 GBK/UTF-16）。坏文件/无台词/超 64MiB
    回 []，调用方按空包口径承接。
    """
    suffix = document.suffix.lower()
    if suffix not in SUBTITLE_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-subtitle")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
        text = decode_local_text(data)
    except (OSError, UnicodeDecodeError):
        return []
    if suffix in (".ass", ".ssa"):
        cue_lines = _ass_lines(text)
    elif suffix in (".ttml", ".dfxp"):
        cue_lines = _ttml_lines(text)
    elif suffix == ".sbv":
        cue_lines = _sbv_lines(text)
    elif suffix in (".smi", ".sami"):
        cue_lines = _sami_lines(text)
    else:
        cue_lines = _srt_vtt_lines(text, vtt=suffix == ".vtt")
    lines: list[str] = []
    for line in cue_lines:
        if not lines or lines[-1] != line:
            lines.append(line)
    if not lines:
        return []
    stem = "".join(
        ch if ch not in '/\\:*?"<>|' and ch.isprintable() else " "
        for ch in document.stem
    )
    filename = (" ".join(stem.split()).strip(". ")[:80].strip() or "字幕") + ".txt"
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    extracted = _extract_archive_members(
        cache, [((filename,), "text", len(payload), lambda: io.BytesIO(payload))]
    )
    if not extracted:
        return []
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


# ---- 歌词与表格展开（ADR-876） ----

# LRC 时间戳标签 [mm:ss.xx]（小数点或冒号分隔、
# 小数可省）；逐字歌词的 <mm:ss.xx> 同款剥掉。
_LRC_TIME_TAG_RE = re.compile(r"\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]")
_LRC_WORD_TAG_RE = re.compile(r"<\d{1,3}:\d{2}(?:[.:]\d{1,3})?>")
# 整行方括号是元数据（[ti:歌名]/[offset:+500]）
# 或段落标记（[Chorus]），不是歌词。
_LRC_META_LINE_RE = re.compile(r"^\[[^\]]*\]$")


def _lrc_lines(text: str) -> list[str]:
    """LRC → 歌词行：只抽歌词、按时间戳排序。

    多时间戳一行（副歌重复）按每个时间戳展开
    进排序后的位置，还原整首歌的演唱序（同
    pptx 播放序/epub 阅读序口径）；同一时间戳
    的行保持文件序。元数据与段落标记整行跳
    过、逐字时间戳剥掉、空歌词行（间奏标记）
    跳过。相邻重复歌词照留（重复唱是歌词本
    身，与滚动字幕逐字重复不同）。有时间戳行
    时无时间戳的散行多是制作信息，不进正文；
    全无时间戳时散行即歌词（畸形文件能救多
    少救多少），元数据行仍跳过。
    """
    timed: list[tuple[float, int, str]] = []
    plain: list[str] = []
    sequence = 0
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        stamps: list[float] = []
        rest = line
        while match := _LRC_TIME_TAG_RE.match(rest):
            minutes, seconds, fraction = match.groups()
            stamp = int(minutes) * 60 + int(seconds)
            if fraction:
                stamp += int(fraction) / 10 ** len(fraction)
            stamps.append(stamp)
            rest = rest[match.end() :].lstrip()
        lyric = _LRC_WORD_TAG_RE.sub("", rest).strip()
        if stamps:
            if lyric:
                for stamp in stamps:
                    timed.append((stamp, sequence, lyric))
                    sequence += 1
            continue
        if _LRC_META_LINE_RE.match(line):
            continue
        plain.append(_LRC_WORD_TAG_RE.sub("", line).strip())
    if timed:
        timed.sort(key=lambda item: (item[0], item[1]))
        return [lyric for _stamp, _sequence, lyric in timed]
    return [line for line in plain if line]


# 表格列数封顶（同 xlsx/ods _MAX_SHEET_COLUMNS）。
_MAX_TABLE_COLUMNS = 256
# csv 单字段上限抬到 16MiB：stdlib 默认 128KiB
# 会让装了长文章的单元格整份报错；文件本身已
# 有 64MiB 封顶，字段上限不另成攻击面。
_MAX_TABLE_FIELD_BYTES = 16 * 1024 * 1024


def _table_lines(text: str, *, delimiter: str, quoting: int) -> list[str]:
    """CSV/TSV → 文本行（行内单元格制表符连）。

    同 xlsx/ods 口径：单元格 strip、中间空位保
    列对齐、行尾空位去掉、整行全空跳过、列数
    封顶 256。引号内含分隔符/换行的单元格按
    csv 规则还原，单元格内换行与制表符换空格
    （不伪造行列结构）。畸形到 csv 报错（如
    NUL 字节）时保留已抽出的行、不拖垮整份。
    """
    lines: list[str] = []
    reader = csv.reader(
        io.StringIO(text, newline=""), delimiter=delimiter, quoting=quoting
    )
    previous_limit = csv.field_size_limit()
    csv.field_size_limit(max(previous_limit, _MAX_TABLE_FIELD_BYTES))
    try:
        for row in reader:
            cells = [
                cell.replace("\r\n", " ")
                .replace("\r", " ")
                .replace("\n", " ")
                .replace("\t", " ")
                .strip()
                for cell in row[:_MAX_TABLE_COLUMNS]
            ]
            while cells and not cells[-1]:
                cells.pop()
            if any(cells):
                lines.append("\t".join(cells))
    except csv.Error:
        pass
    finally:
        csv.field_size_limit(previous_limit)
    return lines


def _finish_text_extract(
    document: Path, cache: Path, fallback_stem: str, lines: list[str]
) -> list[tuple[str, str]]:
    """抽出的行落缓存单个 .txt（ADR-876 两路共用）。

    文件名取原文件主干（清洗同字幕口径），无行
    回 []，调用方按空包口径承接。
    """
    if not lines:
        return []
    stem = "".join(
        ch if ch not in '/\\:*?"<>|' and ch.isprintable() else " "
        for ch in document.stem
    )
    filename = (
        " ".join(stem.split()).strip(". ")[:80].strip() or fallback_stem
    ) + ".txt"
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    extracted = _extract_archive_members(
        cache, [((filename,), "text", len(payload), lambda: io.BytesIO(payload))]
    )
    if not extracted:
        return []
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


def _expand_lyrics(document: Path) -> list[tuple[str, str]]:
    """展开一个 .lrc → [(text, 抽出 txt 的 URL)]。

    与字幕同缓存/封顶口径（ADR-876）：歌词抽
    成单个纯文本 .txt 进 typetype-import-lyrics
    缓存，时间戳/元数据不进正文。编码走本地
    文本单点 decode_local_text（中文歌词常见
    GBK）。坏文件/无歌词/超 64MiB 回 []。
    """
    if document.suffix.lower() not in LYRICS_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-lyrics")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        text = decode_local_text(read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES))
    except (OSError, UnicodeDecodeError):
        return []
    return _finish_text_extract(document, cache, "歌词", _lrc_lines(text))


def _expand_table(document: Path) -> list[tuple[str, str]]:
    """展开一个 .csv/.tsv → [(text, 抽出 txt 的 URL)]。

    与歌词同缓存/封顶口径（ADR-876）：单元格
    抽成单个纯文本 .txt 进 typetype-import-table
    缓存。.csv 按逗号分隔、引号规则同 Excel
    导出；.tsv 按制表符分隔且不认引号（TSV
    无引号机制，引号是单元格内容本身）。编码
    走 decode_local_text（Excel 中文 CSV 常见
    GBK、UTF-8 BOM 不进正文）。坏文件/全空/
    超 64MiB 回 []。
    """
    suffix = document.suffix.lower()
    if suffix not in TABLE_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-table")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        text = decode_local_text(read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES))
    except (OSError, UnicodeDecodeError):
        return []
    if suffix == ".tsv":
        lines = _table_lines(text, delimiter="\t", quoting=csv.QUOTE_NONE)
    else:
        lines = _table_lines(text, delimiter=",", quoting=csv.QUOTE_MINIMAL)
    return _finish_text_extract(document, cache, "表格", lines)


# ---- 邮件展开（ADR-877） ----

# mbox 分隔行（From_ 行）：行首 From + 发件人 +
# 日期（含星期缩写），且须在文件开头或空行之后
# ——正文里以 From 开头的普通行不切分。Gmail/
# Thunderbird/Apple Mail 导出同此形。
_MBOX_SEPARATOR_RE = re.compile(
    rb"(?m)^From [^\r\n]*\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\b[^\r\n]*\r?\n"
)
# mboxrd 转义：正文行首 >From / >>From 是存储时
# 加的转义，抽正文时剥一层。
_MBOX_ESCAPED_FROM_RE = re.compile(rb"(?m)^>(>*From )")
# entered 是同步判定：单文件邮件封数与单封
# MIME 部件数封顶（同 PDF 页数口径，超限只
# 取前部）。
_MAX_MAIL_MESSAGES = 1000
_MAX_MAIL_PARTS = 10000


def _mbox_messages(data: bytes) -> list[bytes]:
    """mbox 字节 → 每封邮件的原始字节。

    分隔行只认文件开头或空行之后的 From_ 行；
    无分隔行时整份按一封（部分工具导出的单封
    mbox 无 From_ 行）。分隔行本身不进正文，
    mboxrd 的 >From 转义剥一层。封数封顶。
    """
    starts: list[tuple[int, int]] = []
    for match in _MBOX_SEPARATOR_RE.finditer(data):
        start = match.start()
        if start == 0 or data[:start].endswith((b"\n\n", b"\r\n\r\n")):
            starts.append((start, match.end()))
    if not starts:
        return [data]
    messages: list[bytes] = []
    for index, (_start, body_start) in enumerate(starts):
        end = starts[index + 1][0] if index + 1 < len(starts) else len(data)
        chunk = data[body_start:end]
        messages.append(_MBOX_ESCAPED_FROM_RE.sub(rb"\1", chunk))
        if len(messages) >= _MAX_MAIL_MESSAGES:
            break
    return messages


def _part_decoded_text(part: email.message.Message) -> str:
    """一个 text/* 部件 → 解码后原文（失败回空串）。

    传输编码（base64/quoted-printable）由 stdlib
    还原；字符集按声明解（gb2312/gbk 按 gb18030
    超集），声明不认识或解不开回落网页解码单
    点（HTML，按 meta charset）或本地文本单点
    decode_local_text（BOM → utf-8 → gb18030）。
    邮件（ADR-877）与网页存档（ADR-879）共用。
    """
    try:
        payload = part.get_payload(decode=True)
    except Exception:  # noqa: BLE001 - 畸形部件不拖垮整封
        return ""
    if not isinstance(payload, bytes) or not payload:
        return ""
    charset = (part.get_content_charset() or "").lower()
    if charset in ("gb2312", "gbk", "gb-2312", "x-gbk"):
        charset = "gb18030"
    text = ""
    if charset:
        try:
            text = payload.decode(charset)
        except (LookupError, UnicodeDecodeError, ValueError):
            text = ""
    if not text:
        if part.get_content_type() in ("text/html", "application/xhtml+xml"):
            text = _decode_html_doc(payload)
        else:
            try:
                text = decode_local_text(payload)
            except UnicodeDecodeError:
                text = payload.decode("utf-8", errors="replace")
    return text


def _mail_part_text(part: email.message.Message) -> str:
    """一个 text/* 邮件部件 → 纯文本（失败回空串）。

    解码走 _part_decoded_text 单点；text/html
    复用网页抽取器剥标签/脚本/样式。
    """
    text = _part_decoded_text(part)
    if text and part.get_content_type() == "text/html":
        extractor = _XhtmlTextExtractor()
        try:
            extractor.feed(text)
            extractor.close()
        except Exception:  # noqa: BLE001 - 畸形 HTML 不拖垮整封
            return ""
        _title, text = extractor.result()
    return text


def _mail_subject(message: email.message.Message) -> str:
    """邮件主题 → 单行文本（RFC 2047 解码，缺失回空）。

    主题是正文的一部分（同电子书章节题口径）；
    发件人/日期/路由头是元数据，不进正文。折行
    与多余空白压成单行，孤代理换替换符。
    """
    try:
        raw = message["Subject"]
        subject = str(raw) if raw is not None else ""
    except Exception:  # noqa: BLE001 - 畸形主题不拖垮整封
        return ""
    subject = " ".join(subject.split())
    return subject.encode("utf-8", errors="replace").decode("utf-8")


def _mail_lines(raw: bytes) -> list[str]:
    """一封邮件原始字节 → 主题+正文行。

    无任何邮件头的不是邮件（改扩展名的纯文本
    不冒充），回 []。正文优先 text/plain 部件
    （multipart/alternative 的 HTML 版不重复
    进），全无 plain 时才抽 text/html；附件
    （Content-Disposition: attachment）不进
    正文，转发内嵌的 message/rfc822 其主题与
    正文照进。空行不进（同电子书/办公文档）。
    """
    try:
        message = email.parser.BytesParser(policy=email.policy.default).parsebytes(raw)
    except Exception:  # noqa: BLE001 - 畸形邮件不拖垮整份
        return []
    if len(message.keys()) == 0:
        return []
    subjects = [_mail_subject(message)]
    plain: list[str] = []
    html: list[str] = []
    for index, part in enumerate(message.walk()):
        if index >= _MAX_MAIL_PARTS:
            break
        content_type = part.get_content_type()
        if content_type == "message/rfc822":
            payload = part.get_payload()
            if isinstance(payload, list) and payload:
                subjects.append(_mail_subject(payload[0]))
            continue
        if content_type not in ("text/plain", "text/html"):
            continue
        if part.get_content_disposition() == "attachment":
            continue
        text = _mail_part_text(part)
        if not text.strip():
            continue
        (plain if content_type == "text/plain" else html).append(text)
    body = plain or html
    lines = [subject for subject in subjects if subject]
    for text in body:
        lines.extend(line.strip() for line in text.splitlines() if line.strip())
    return lines


def _expand_mail(document: Path) -> list[tuple[str, str]]:
    """展开一个 .eml/.mbox → [(text, 抽出 txt 的 URL)]。

    与歌词/表格同缓存/封顶口径（ADR-877）：主题
    +正文抽成单个纯文本 .txt 进
    typetype-import-mail 缓存，邮件头/MIME 边
    界/附件不进正文。.mbox 多封按文件序拼接、
    封间空一行。坏文件/无正文/超 64MiB 回 []，
    调用方按空包口径承接。
    """
    suffix = document.suffix.lower()
    if suffix not in MAIL_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-mail")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    chunks = _mbox_messages(data) if suffix == ".mbox" else [data]
    lines: list[str] = []
    for chunk in chunks:
        message_lines = _mail_lines(chunk)
        if not message_lines:
            continue
        if lines:
            lines.append("")
        lines.extend(message_lines)
    return _finish_text_extract(document, cache, "邮件", lines)


# ---- FictionBook 展开（ADR-878） ----

# entered 是同步判定：抽出文字量封顶（同
# PDF 口径，超限只取前部）。
_MAX_FB2_TEXT_CHARS = 16_000_000
# 正文块级标签：各成一行（title 的行在其
# p 子项里，容器标签只递归不自成行）。
_FB2_LINE_TAGS = frozenset({"p", "v", "subtitle", "text-author"})
# 脚注 body 的 name 值：有正文 body 时跳过
# （脚注脱离上下文排在书末会污染跟打，同
# epub linear=no 口径）。
_FB2_NOTE_BODY_NAMES = frozenset({"notes", "comments", "footnotes"})


def _fb2_inline_text(element: ElementTree.Element) -> str:
    """块内行内文本（迭代收集，防深嵌套爆栈）。

    emphasis/strong/a 等行内标签的文字照进；
    脚注链接（a type=note）的标记（如 [1]）
    与 image 不进正文，其 tail 照进。
    """
    parts: list[str] = []
    stack: list[tuple[ElementTree.Element, bool]] = [(element, False)]
    while stack:
        node, exiting = stack.pop()
        if exiting:
            if node is not element and node.tail:
                parts.append(node.tail)
            continue
        tag = _local_tag(node.tag)
        if node is not element and (
            tag == "image" or (tag == "a" and node.get("type") == "note")
        ):
            stack.append((node, True))
            continue
        if node.text:
            parts.append(node.text)
        stack.append((node, True))
        stack.extend((child, False) for child in reversed(list(node)))
    return " ".join("".join(parts).split())


def _fb2_body_lines(
    body: ElementTree.Element, lines: list[str], budget: list[int]
) -> None:
    """一个 body → 正文行（文档序，迭代遍历）。

    section/title/epigraph/cite/poem/stanza/
    annotation 等容器递归；p/v/subtitle/
    text-author 各成一行；table 按行抽单元格
    （制表符连，同表格导入口径）；empty-line
    与 image 跳过。budget 是剩余字符数，耗尽
    即停（同 PDF 封顶口径）。
    """
    stack = list(reversed(list(body)))
    while stack and budget[0] > 0:
        node = stack.pop()
        tag = _local_tag(node.tag)
        if tag in ("empty-line", "image", "binary"):
            continue
        if tag == "table":
            for row in node:
                if _local_tag(row.tag) != "tr":
                    continue
                cells = [
                    _fb2_inline_text(cell)
                    for cell in row
                    if _local_tag(cell.tag) in ("td", "th")
                ]
                while cells and not cells[-1]:
                    cells.pop()
                if any(cells):
                    line = "\t".join(cells)
                    lines.append(line)
                    budget[0] -= len(line)
            continue
        if tag == "title" and not any(_local_tag(child.tag) == "p" for child in node):
            # 少数生成器把章名直接写在 title 里
            # （无 p 子项），整段作一行。
            line = _fb2_inline_text(node)
            if line:
                lines.append(line)
                budget[0] -= len(line)
            continue
        if tag in _FB2_LINE_TAGS:
            line = _fb2_inline_text(node)
            if line:
                lines.append(line)
                budget[0] -= len(line)
            continue
        stack.extend(reversed(list(node)))


def _fb2_lines(data: bytes) -> list[str]:
    """FictionBook 字节 → 书名+正文行。

    根元素不是 FictionBook 的不是电子书（改
    扩展名的 XML 不冒充），回 []。description
    只取 book-title 作首行（同邮件主题口径），
    作者/简介/出版信息等元数据不进；binary
    图片与 stylesheet 不进。有正文 body 时
    name=notes/comments/footnotes 的脚注
    body 跳过。带 ENTITY 声明的拒绝（防实体
    膨胀，同办公文档 DOCTYPE 口径；裸
    DOCTYPE 引用外部 DTD 时解析器不抓取，
    照常抽）。编码声明 expat 不认识（如
    gbk）时回落网页解码单点按声明解、剥
    XML 声明再解析。
    """
    if b"<!ENTITY" in data[:65536]:
        return []
    try:
        root = ElementTree.fromstring(data)
    except (ElementTree.ParseError, ValueError):
        # 编码声明 expat 不认识（如 gbk）抛
        # ValueError 而非 ParseError。
        text = _decode_html_doc(data)
        text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text, count=1)
        try:
            root = ElementTree.fromstring(text.encode("utf-8"))
        except (ElementTree.ParseError, ValueError):
            return []
    if _local_tag(root.tag) != "FictionBook":
        return []
    lines: list[str] = []
    budget = [_MAX_FB2_TEXT_CHARS]
    for child in root:
        if _local_tag(child.tag) != "description":
            continue
        for element in child.iter():
            if _local_tag(element.tag) == "book-title":
                title = _fb2_inline_text(element)
                if title:
                    lines.append(title)
                    budget[0] -= len(title)
                break
        break
    bodies = [child for child in root if _local_tag(child.tag) == "body"]
    main_bodies = [
        body
        for body in bodies
        if (body.get("name") or "").strip().lower() not in _FB2_NOTE_BODY_NAMES
    ]
    body_start = len(lines)
    for body in main_bodies or bodies:
        _fb2_body_lines(body, lines, budget)
        if budget[0] <= 0:
            break
    if len(lines) == body_start:
        # 只有书名没有正文的不是可打的书，
        # 同只有邮件头的邮件回空。
        return []
    return lines


def _expand_fb2(document: Path) -> list[tuple[str, str]]:
    """展开一个 .fb2 → [(text, 抽出 txt 的 URL)]。

    与邮件同缓存/封顶口径（ADR-878）：书名+
    正文抽成单个纯文本 .txt 进
    typetype-import-fb2 缓存，元数据/图片/
    脚注不进正文。坏文件/无正文/超 64MiB
    回 []，调用方按空包口径承接。
    """
    if document.suffix.lower() not in FB2_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-fb2")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    return _finish_text_extract(document, cache, "电子书", _fb2_lines(data))


# ---- 网页存档展开（ADR-879） ----

# entered 是同步判定：抽出文字量封顶（同
# FB2/PDF 口径，超限只取前部）。
_MAX_WEB_ARCHIVE_TEXT_CHARS = 16_000_000
_HTML_PART_TYPES = frozenset({"text/html", "application/xhtml+xml"})


def _web_archive_lines(raw: bytes) -> list[str]:
    """一份网页存档字节 → 标题+正文行。

    无任何 MIME 头的不是存档（改扩展名的纯
    HTML 不冒充，走 .html 路），回 []。正文
    取全部非附件 HTML 部件按文件序（主文档
    在前、框架页随后；与前一部件逐字相同的
    重复部件只留一份），图片/CSS/脚本等资
    源部件不进；全无 HTML 时才抽 text/plain
    部件。标题取 Subject 头（浏览器写页面
    标题，RFC 2047 解码同邮件），缺失取首
    个 HTML 部件的标题/首个标题行，与正文
    首行重复时不重复进。只有标题无正文回
    []（同只有主题的邮件）。
    """
    try:
        message = email.parser.BytesParser(policy=email.policy.default).parsebytes(raw)
    except Exception:  # noqa: BLE001 - 畸形存档不拖垮导入
        return []
    if len(message.keys()) == 0:
        return []
    html_texts: list[str] = []
    html_title = ""
    plain_texts: list[str] = []
    for index, part in enumerate(message.walk()):
        if index >= _MAX_MAIL_PARTS:
            break
        content_type = part.get_content_type()
        if content_type not in _HTML_PART_TYPES and content_type != "text/plain":
            continue
        if part.get_content_disposition() == "attachment":
            continue
        text = _part_decoded_text(part)
        if not text.strip():
            continue
        if content_type == "text/plain":
            plain_texts.append(text)
            continue
        extractor = _XhtmlTextExtractor()
        try:
            extractor.feed(text)
            extractor.close()
        except Exception:  # noqa: BLE001 - 畸形 HTML 不拖垮整份
            continue
        title, body = extractor.result()
        if not html_title:
            html_title = title
        if not body.strip():
            continue
        if html_texts and html_texts[-1] == body:
            continue
        html_texts.append(body)
    lines: list[str] = []
    total_chars = 0
    for text in html_texts or plain_texts:
        for line in text.splitlines():
            cleaned = line.strip()
            if not cleaned:
                continue
            lines.append(cleaned)
            total_chars += len(cleaned) + 1
            if total_chars > _MAX_WEB_ARCHIVE_TEXT_CHARS:
                break
        if total_chars > _MAX_WEB_ARCHIVE_TEXT_CHARS:
            break
    if not lines:
        return []
    title = _mail_subject(message) or html_title
    if title and title != lines[0]:
        lines.insert(0, title)
    return lines


# Safari 子框架存档封顶：框架数与嵌套深度
# （entered 同步判定，plist 引用别名防重复抽）。
_MAX_WEB_ARCHIVE_FRAMES = 100
_MAX_WEB_ARCHIVE_DEPTH = 8


def _safari_resource_body(resource: object) -> tuple[str, str]:
    """一个 WebResource → (标题, 正文)，不认回 ("", "")。

    只认 text/html、application/xhtml+xml 与
    text/plain 主资源（MIME 缺失按 Safari 主
    文档口径作 HTML）；图片/PDF 等主资源不冒
    充。编码优先 WebResourceTextEncodingName
    声明（gbk 按 gb18030），不认识/解不开回
    落网页解码单点（BOM/meta charset）。
    """
    if not isinstance(resource, dict):
        return "", ""
    data = resource.get("WebResourceData")
    if not isinstance(data, (bytes, bytearray)) or not data:
        return "", ""
    mime = resource.get("WebResourceMIMEType")
    mime = mime.strip().lower() if isinstance(mime, str) else ""
    mime = mime.split(";")[0].strip() or "text/html"
    if mime not in _HTML_PART_TYPES and mime != "text/plain":
        return "", ""
    encoding = resource.get("WebResourceTextEncodingName")
    text = ""
    if isinstance(encoding, str) and encoding.strip():
        name = encoding.strip().lower()
        if name in ("gb2312", "gbk", "gb-2312", "x-gbk"):
            name = "gb18030"
        try:
            codecs.lookup(name)
        except LookupError:
            name = ""
        if name:
            text = bytes(data).decode(name, errors="replace")
    if not text:
        text = _decode_html_doc(bytes(data))
    if mime == "text/plain":
        return "", text
    extractor = _XhtmlTextExtractor()
    try:
        extractor.feed(text)
        extractor.close()
    except Exception:  # noqa: BLE001 - 畸形 HTML 不拖垮整份
        return "", ""
    return extractor.result()


def _safari_web_archive_lines(raw: bytes) -> list[str]:
    """一份 Safari .webarchive 字节 → 标题+正文行。

    plist（二进制/XML 两形，stdlib plistlib）
    根须是带 WebMainResource 的 dict，改扩展
    名的普通 plist/MHTML 不冒充，回 []。正文
    取主资源 + WebSubframeArchives 子框架主
    资源按序（与前一框架逐字相同的只留一
    份）；WebSubresources 资源部件（图片/
    CSS/脚本）与 URL/帧名不进。标题取主资
    源页面标题，与正文首行重复时不重复进；
    只有标题无正文回 []（同 .mhtml 口径）。
    二进制 plist 引用可别名同一资源/框架，
    按对象身份去重防重复抽取放大；框架数/
    深度/抽出文字量封顶。
    """
    try:
        root = plistlib.loads(raw)
    except Exception:  # noqa: BLE001 - 畸形 plist 不拖垮导入
        return []
    if not isinstance(root, dict) or "WebMainResource" not in root:
        return []
    bodies: list[str] = []
    title = ""
    seen: set[int] = set()
    frames = 0
    stack: list[tuple[object, int]] = [(root, 0)]
    while stack:
        archive, depth = stack.pop()
        if not isinstance(archive, dict) or id(archive) in seen:
            continue
        seen.add(id(archive))
        frames += 1
        if frames > _MAX_WEB_ARCHIVE_FRAMES:
            break
        resource = archive.get("WebMainResource")
        if isinstance(resource, dict) and id(resource) not in seen:
            seen.add(id(resource))
            frame_title, body = _safari_resource_body(resource)
            if not title:
                title = frame_title
            if body.strip() and (not bodies or bodies[-1] != body):
                bodies.append(body)
        if depth >= _MAX_WEB_ARCHIVE_DEPTH:
            continue
        subframes = archive.get("WebSubframeArchives")
        if isinstance(subframes, list):
            # 栈后进先出：逆序压入保文档序。
            stack.extend((item, depth + 1) for item in reversed(subframes))
    lines: list[str] = []
    total_chars = 0
    for body in bodies:
        for line in body.splitlines():
            cleaned = line.strip()
            if not cleaned:
                continue
            lines.append(cleaned)
            total_chars += len(cleaned) + 1
            if total_chars > _MAX_WEB_ARCHIVE_TEXT_CHARS:
                break
        if total_chars > _MAX_WEB_ARCHIVE_TEXT_CHARS:
            break
    if not lines:
        return []
    if title and title != lines[0]:
        lines.insert(0, title)
    return lines


def _expand_web_archive(document: Path) -> list[tuple[str, str]]:
    """展开一个网页存档 → [(text, 抽出 txt 的 URL)]。

    与 FictionBook 同缓存/封顶口径（ADR-879/
    910）：.mhtml/.mht 走 MIME 部件口径，
    .webarchive 走 Safari plist 口径，标题+正
    文抽成单个纯文本 .txt 进 typetype-import-
    webarchive 缓存，资源部件不进正文。坏文
    件/无正文/超 64MiB 回 []，调用方按空包
    口径承接。
    """
    if document.suffix.lower() not in WEB_ARCHIVE_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-webarchive")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    if document.suffix.lower() == ".webarchive":
        lines = _safari_web_archive_lines(data)
    else:
        lines = _web_archive_lines(data)
    return _finish_text_extract(document, cache, "网页存档", lines)


# ---- 笔记本展开（ADR-880） ----

# entered 是同步判定：单元数与抽出文字量
# 封顶（同邮件部件/FB2 口径，超限只取前部）。
_MAX_NOTEBOOK_CELLS = 10_000
_MAX_NOTEBOOK_TEXT_CHARS = 16_000_000
# 输出里的 ANSI 颜色/光标序列不是正文。
_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _notebook_source_text(value: object) -> str:
    """单元源码/输出文本：str 或 list[str] 两形。"""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(item for item in value if isinstance(item, str))
    return ""


def _notebook_output_texts(output: object) -> list[str]:
    """一个输出 → 文本段（图片/HTML 输出不进）。

    nbformat 4：stream 取 text，execute_result/
    display_data 只取 data 的 text/plain，error
    取 ename: evalue（traceback 带 ANSI 与框架
    噪声，不进）。nbformat 3：stream 同形，
    pyout 取 text，pyerr 同 error 口径。
    """
    if not isinstance(output, dict):
        return []
    output_type = output.get("output_type")
    if output_type == "stream":
        return [_notebook_source_text(output.get("text"))]
    if output_type in ("execute_result", "display_data"):
        data = output.get("data")
        if isinstance(data, dict):
            return [_notebook_source_text(data.get("text/plain"))]
        return []
    if output_type == "pyout":
        return [_notebook_source_text(output.get("text"))]
    if output_type in ("error", "pyerr"):
        ename = output.get("ename")
        evalue = output.get("evalue")
        parts = [
            part.strip()
            for part in (ename, evalue)
            if isinstance(part, str) and part.strip()
        ]
        return [": ".join(parts)] if parts else []
    return []


def _notebook_cells(document: dict) -> list | None:
    """笔记本 → 单元列表；不是笔记本回 None。

    nbformat 4 顶层 cells；nbformat 3 在
    worksheets[].cells。两者皆无（改扩展名
    的普通 JSON）不冒充，回 None。
    """
    cells = document.get("cells")
    if isinstance(cells, list):
        return cells
    worksheets = document.get("worksheets")
    if isinstance(worksheets, list):
        merged: list = []
        for sheet in worksheets:
            if isinstance(sheet, dict) and isinstance(sheet.get("cells"), list):
                merged.extend(sheet["cells"])
        return merged
    return None


def _notebook_lines(text: str) -> list[str]:
    """一份笔记本 JSON 文本 → 单元正文行。

    markdown/code/raw 单元按序抽源码（代码
    缩进保留、只去行尾空白，空行不进），
    code 单元后跟其文本输出；heading 单元
    （nbformat 3）按 level 补 # 前缀同
    markdown 标题形。markdown 附件（base64
    图片）、图片/HTML 输出、元数据不进；
    metadata.title 在场且与首行不重复时作
    首行。无单元/无正文回 []。
    """
    try:
        document = bounded_json_loads(text)
    except ValueError:
        return []
    if not isinstance(document, dict):
        return []
    cells = _notebook_cells(document)
    if cells is None:
        return []
    lines: list[str] = []
    total_chars = 0

    def take(segment: str) -> bool:
        nonlocal total_chars
        for line in segment.splitlines():
            cleaned = _ANSI_ESCAPE_RE.sub("", line).rstrip()
            if not cleaned.strip():
                continue
            lines.append(cleaned)
            total_chars += len(cleaned) + 1
            if total_chars > _MAX_NOTEBOOK_TEXT_CHARS:
                return False
        return True

    for cell in cells[:_MAX_NOTEBOOK_CELLS]:
        if not isinstance(cell, dict):
            continue
        cell_type = cell.get("cell_type")
        if cell_type == "heading":
            level = cell.get("level")
            marks = "#" * level if isinstance(level, int) and 1 <= level <= 6 else "#"
            source = _notebook_source_text(cell.get("source")).strip()
            if source and not take(f"{marks} {source}"):
                break
            continue
        if cell_type not in ("markdown", "code", "raw"):
            continue
        # nbformat 3 的 code 单元源码在 input。
        source = _notebook_source_text(cell.get("source"))
        if not source and cell_type == "code":
            source = _notebook_source_text(cell.get("input"))
        if not take(source):
            break
        if cell_type != "code":
            continue
        outputs = cell.get("outputs")
        if not isinstance(outputs, list):
            continue
        exhausted = False
        for output in outputs:
            for segment in _notebook_output_texts(output):
                if not take(segment):
                    exhausted = True
                    break
            if exhausted:
                break
        if exhausted:
            break
    if not lines:
        return []
    metadata = document.get("metadata")
    title = metadata.get("title") if isinstance(metadata, dict) else None
    if isinstance(title, str) and title.strip() and title.strip() != lines[0]:
        lines.insert(0, title.strip())
    return lines


def _expand_notebook(document: Path) -> list[tuple[str, str]]:
    """展开一个 .ipynb → [(text, 抽出 txt 的 URL)]。

    与网页存档同缓存/封顶口径（ADR-880）：
    单元源码与文本输出抽成单个纯文本 .txt
    进 typetype-import-notebook 缓存，JSON
    结构与 base64 图片不进正文。坏文件/无
    正文/超 64MiB 回 []，调用方按空包口径
    承接。编码走 decode_local_text 本地文本
    单点（笔记本规范是 UTF-8，GBK 另存的
    也能救）。
    """
    if document.suffix.lower() not in NOTEBOOK_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-notebook")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        text = decode_local_text(read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES))
    except (OSError, UnicodeDecodeError):
        return []
    return _finish_text_extract(document, cache, "笔记本", _notebook_lines(text))


# ---- 大纲/思维导图展开（ADR-882） ----

# entered 是同步判定：节点数与抽出文字量
# 封顶（同笔记本单元/FB2 口径，超限只取
# 前部）；缩进层级封顶，深层节点不再右移。
_MAX_OUTLINE_NODES = 100_000
_MAX_OUTLINE_TEXT_CHARS = 16_000_000
_MAX_OUTLINE_INDENT_DEPTH = 20


def _collect_outline(items) -> list[str]:
    """节点流 (深度, 标题, 备注列表, 标签列表) → 文本行。

    层级由缩进表达（每层两个空格，布局即
    层级，R1），备注缩进一层跟在节点后，
    标签并到标题行尾括号里；标题/备注的
    多行逐行同缩进，空行不进。
    """
    lines: list[str] = []
    total_chars = 0
    nodes = 0
    for depth, title, notes, labels in items:
        nodes += 1
        if nodes > _MAX_OUTLINE_NODES:
            break
        label_text = "、".join(label.strip() for label in labels if label.strip())
        if label_text and title.strip():
            title = title.rstrip() + "（" + label_text + "）"
            label_text = ""
        segments = [(depth, title)] if title.strip() else []
        if label_text:
            segments.append((depth, label_text))
        segments.extend((depth + 1, note) for note in notes if note.strip())
        for segment_depth, segment in segments:
            pad = "  " * min(segment_depth, _MAX_OUTLINE_INDENT_DEPTH)
            for line in segment.splitlines():
                cleaned = line.strip()
                if not cleaned:
                    continue
                lines.append(pad + cleaned)
                total_chars += len(pad) + len(cleaned) + 1
                if total_chars > _MAX_OUTLINE_TEXT_CHARS:
                    return lines
    return lines


def _html_fragment_lines(markup: str) -> list[str]:
    """HTML 片段 → 纯文本行（复用网页抽取器）。"""
    extractor = _XhtmlTextExtractor()
    extractor.feed(markup)
    extractor.close()
    return extractor.result()[1].splitlines()


def _parse_outline_xml(data: bytes) -> ElementTree.Element | None:
    """大纲 XML 字节 → 根元素；坏文件回 None。

    带 ENTITY 声明拒绝防实体膨胀（同 FB2
    口径）；编码声明 expat 不认识（如 gbk）
    时回落网页解码单点按声明解、剥 XML
    声明再解析。
    """
    if b"<!ENTITY" in data[:65536]:
        return None
    try:
        return ElementTree.fromstring(data)
    except (ElementTree.ParseError, ValueError):
        text = _decode_html_doc(data).lstrip()
        if text.startswith("<?xml"):
            end = text.find("?>")
            if end >= 0:
                text = text[end + 2 :]
        try:
            return ElementTree.fromstring(text.encode("utf-8"))
        except (ElementTree.ParseError, ValueError):
            return None


def _xmind_json_notes(topic: dict) -> list[str]:
    """XMind JSON 主题 → 备注文本（纯文本优先）。"""
    raw = topic.get("notes")
    if not isinstance(raw, dict):
        return []
    plain = raw.get("plain")
    if isinstance(plain, dict) and isinstance(plain.get("content"), str):
        return [plain["content"]]
    if isinstance(plain, str):
        return [plain]
    html = raw.get("html")
    if isinstance(html, dict) and isinstance(html.get("content"), str):
        return ["\n".join(_html_fragment_lines(html["content"]))]
    return []


def _xmind_json_items(sheets: list):
    """XMind content.json 画布列表 → 节点流。

    子主题 attached 在前、callout 标注与
    detached 浮动主题随后；summary 概要
    括号的文字是范围复述，不进。多画布
    时画布名作一行、根主题缩进一层，单
    画布的画布名多是「画布 1」式噪声，
    不进。
    """
    multi = len(sheets) > 1
    for sheet in sheets:
        if not isinstance(sheet, dict):
            continue
        root_topic = sheet.get("rootTopic")
        if not isinstance(root_topic, dict):
            continue
        depth = 0
        sheet_title = sheet.get("title")
        root_title = root_topic.get("title")
        root_text = root_title.strip() if isinstance(root_title, str) else ""
        if (
            multi
            and isinstance(sheet_title, str)
            and sheet_title.strip()
            and sheet_title.strip() != root_text
        ):
            yield 0, sheet_title, [], []
            depth = 1
        stack = [(root_topic, depth)]
        while stack:
            topic, topic_depth = stack.pop()
            title = topic.get("title")
            labels = topic.get("labels")
            yield (
                topic_depth,
                title if isinstance(title, str) else "",
                _xmind_json_notes(topic),
                [label for label in labels if isinstance(label, str)]
                if isinstance(labels, list)
                else [],
            )
            children = topic.get("children")
            ordered: list[dict] = []
            if isinstance(children, dict):
                for key in ("attached", "callout", "detached"):
                    group = children.get(key)
                    if isinstance(group, list):
                        ordered.extend(
                            child for child in group if isinstance(child, dict)
                        )
            stack.extend((child, topic_depth + 1) for child in reversed(ordered))


def _xmind_xml_topic_parts(topic: ElementTree.Element):
    """XMind 旧版 XML 主题 → (标题, 备注, 标签, 子主题)。"""
    title = ""
    notes: list[str] = []
    labels: list[str] = []
    groups: dict[str, list[ElementTree.Element]] = {
        "attached": [],
        "callout": [],
        "detached": [],
    }
    for child in topic:
        tag = _local_tag(child.tag)
        if tag == "title":
            title = "".join(child.itertext())
        elif tag == "notes":
            for part in child:
                if _local_tag(part.tag) == "plain":
                    notes.append("".join(part.itertext()))
                elif _local_tag(part.tag) == "html" and not notes:
                    markup = ElementTree.tostring(part, encoding="unicode")
                    notes.append("\n".join(_html_fragment_lines(markup)))
        elif tag == "labels":
            labels = [
                "".join(label.itertext())
                for label in child
                if _local_tag(label.tag) == "label"
            ]
        elif tag == "children":
            for group in child:
                if _local_tag(group.tag) != "topics":
                    continue
                kind = group.get("type") or "attached"
                if kind in groups:
                    groups[kind].extend(
                        node for node in group if _local_tag(node.tag) == "topic"
                    )
    ordered = groups["attached"] + groups["callout"] + groups["detached"]
    return title, notes, labels, ordered


def _xmind_xml_items(root: ElementTree.Element):
    """XMind content.xml 根 → 节点流（口径同 JSON 版）。"""
    sheets = [child for child in root if _local_tag(child.tag) == "sheet"]
    multi = len(sheets) > 1
    for sheet in sheets:
        root_topic = next(
            (child for child in sheet if _local_tag(child.tag) == "topic"),
            None,
        )
        if root_topic is None:
            continue
        depth = 0
        sheet_title = ""
        for child in sheet:
            if _local_tag(child.tag) == "title":
                sheet_title = "".join(child.itertext())
                break
        root_title = _xmind_xml_topic_parts(root_topic)[0]
        if (
            multi
            and sheet_title.strip()
            and sheet_title.strip() != (root_title.strip())
        ):
            yield 0, sheet_title, [], []
            depth = 1
        stack = [(root_topic, depth)]
        while stack:
            topic, topic_depth = stack.pop()
            title, notes, labels, ordered = _xmind_xml_topic_parts(topic)
            yield topic_depth, title, notes, labels
            stack.extend((child, topic_depth + 1) for child in reversed(ordered))


def _xmind_lines(document: Path) -> list[str]:
    """一份 .xmind → 节点文字行；不是 XMind 回 []。

    新版 content.json 优先，旧版（XMind 8
    及更早）content.xml 次之；两者皆无或
    结构不对（改扩展名的普通 zip）不冒充。
    图片/附件成员不读。
    """
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        return []
    with bundle:
        data = _epub_member_bytes(bundle, "content.json", _MAX_ZIP_MEMBER_BYTES)
        if data is not None:
            try:
                sheets = bounded_json_loads(decode_local_text(data))
            except (ValueError, UnicodeDecodeError):
                sheets = None
            if isinstance(sheets, list) and any(
                isinstance(sheet, dict) and isinstance(sheet.get("rootTopic"), dict)
                for sheet in sheets
            ):
                return _collect_outline(_xmind_json_items(sheets))
        data = _epub_member_bytes(bundle, "content.xml", _MAX_ZIP_MEMBER_BYTES)
        if data is not None:
            root = _parse_outline_xml(data)
            if root is not None and _local_tag(root.tag) == "xmap-content":
                return _collect_outline(_xmind_xml_items(root))
    return []


def _richcontent_text(element: ElementTree.Element) -> str:
    """FreeMind richcontent → 纯文本（内嵌 HTML 抽行）。"""
    for child in element:
        if _local_tag(child.tag) == "html":
            markup = ElementTree.tostring(child, encoding="unicode")
            return "\n".join(_html_fragment_lines(markup))
    return "".join(element.itertext()).strip()


def _mm_lines(data: bytes) -> list[str]:
    """一份 .mm 字节 → 节点文字行；根不是 map 回 []。

    节点标题取 TEXT 属性，富文本节点（无
    TEXT、richcontent TYPE=NODE）抽内嵌
    HTML；备注取 richcontent TYPE=NOTE。
    折叠（FOLDED）只是视图状态，文字照
    进；图标/连线/云框/属性不进。
    """
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) != "map":
        return []
    root_node = next((child for child in root if _local_tag(child.tag) == "node"), None)
    if root_node is None:
        return []

    def items():
        stack = [(root_node, 0)]
        while stack:
            node, depth = stack.pop()
            title = node.get("TEXT") or ""
            notes: list[str] = []
            children: list[ElementTree.Element] = []
            for child in node:
                tag = _local_tag(child.tag)
                if tag == "node":
                    children.append(child)
                elif tag == "richcontent":
                    kind = (child.get("TYPE") or "").upper()
                    if kind == "NOTE":
                        notes.append(_richcontent_text(child))
                    elif kind == "NODE" and not title:
                        title = _richcontent_text(child)
            yield depth, title, notes, []
            stack.extend((child, depth + 1) for child in reversed(children))

    return _collect_outline(items())


def _opml_lines(data: bytes) -> list[str]:
    """一份 .opml 字节 → 大纲行；根不是 opml 回 []。

    条目标题取 text 属性（缺失取 title），
    备注取 _note/note 属性；head 的 title
    与首条不重复时作首行、条目缩进一层。
    订阅清单形（条目带 xmlUrl）标题照进，
    URL 本身不进。
    """
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) != "opml":
        return []
    head_title = ""
    body = None
    for child in root:
        tag = _local_tag(child.tag)
        if tag == "head":
            for part in child:
                if _local_tag(part.tag) == "title":
                    head_title = "".join(part.itertext()).strip()
                    break
        elif tag == "body":
            body = child
    if body is None:
        return []
    top = [child for child in body if _local_tag(child.tag) == "outline"]
    if not top:
        return []
    first_text = (top[0].get("text") or top[0].get("title") or "").strip()
    base_depth = 1 if head_title and head_title != first_text else 0

    def items():
        if base_depth:
            yield 0, head_title, [], []
        stack = [(node, base_depth) for node in reversed(top)]
        while stack:
            node, depth = stack.pop()
            title = node.get("text") or node.get("title") or ""
            note = node.get("_note") or node.get("note") or ""
            yield depth, title, [note] if note else [], []
            children = [child for child in node if _local_tag(child.tag) == "outline"]
            stack.extend((child, depth + 1) for child in reversed(children))

    return _collect_outline(items())


def _expand_outline(document: Path) -> list[tuple[str, str]]:
    """展开一个大纲/思维导图 → [(text, 抽出 txt 的 URL)]。

    与笔记本同缓存/封顶口径（ADR-882）：
    节点标题（层级缩进）与备注/标签抽成
    单个纯文本 .txt 进 typetype-import-
    outline 缓存，结构/样式/图片不进正
    文。坏文件/无节点文字/超 64MiB 回
    []，调用方按空包口径承接。
    """
    suffix = document.suffix.lower()
    if suffix not in OUTLINE_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-outline")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    if suffix == ".xmind":
        lines = _xmind_lines(document)
    else:
        try:
            data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
        except OSError:
            return []
        lines = _mm_lines(data) if suffix == ".mm" else _opml_lines(data)
    return _finish_text_extract(document, cache, "大纲", lines)


# ---- gettext 翻译展开（ADR-883） ----

# entered 是同步判定：条目数与抽出文字量
# 封顶（同大纲节点/FB2 口径，超限只取前
# 部）。
_MAX_GETTEXT_ENTRIES = 100_000
_MAX_GETTEXT_TEXT_CHARS = 16_000_000

_PO_FIELD_RE = re.compile(r"^(msgctxt|msgid_plural|msgid|msgstr(?:\[(\d+)\])?)\s+(.*)$")
_PO_STRING_RE = re.compile(r'"((?:\\.|[^"\\])*)"')
_PO_CHARSET_RE = re.compile(rb"charset=([A-Za-z0-9._-]{1,32})")
_PO_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    '"': '"',
    "\\": "\\",
    "a": "\a",
    "b": "\b",
    "f": "\f",
    "v": "\v",
}


def _po_unescape(raw: str) -> str:
    """PO 字符串内容 → 原文（C 转义还原）。

    只认 PO 规范的转义集与八进制；未知转义
    丢反斜杠留字符本身（宽容读，不因一处手
    误丢整句）。
    """
    out: list[str] = []
    index = 0
    while index < len(raw):
        char = raw[index]
        if char != "\\" or index + 1 >= len(raw):
            out.append(char)
            index += 1
            continue
        nxt = raw[index + 1]
        if nxt in _PO_ESCAPES:
            out.append(_PO_ESCAPES[nxt])
            index += 2
        elif nxt in "01234567":
            end = index + 1
            while end < len(raw) and end < index + 4 and raw[end] in "01234567":
                end += 1
            out.append(chr(int(raw[index + 1 : end], 8) & 0xFF))
            index = end
        else:
            out.append(nxt)
            index += 2
    return "".join(out)


def _po_string_parts(text: str) -> list[str]:
    """一行里的全部引号串 → 还原后的片段。"""
    return [_po_unescape(match) for match in _PO_STRING_RE.findall(text)]


def _gettext_lines(text: str) -> list[str]:
    """PO/POT 文本 → 原文与译文句子行。

    每条目按 msgid、msgid_plural、msgstr[n]
    序出句（原文译文相邻、对照着打）；文件
    头条目（msgid 为空，装元数据）不进，注
    释（含 #, fuzzy 标记本身）、msgctxt 上
    下文、已废弃 #~ 与旧译文 #| 不进，fuzzy
    条目的句子照进（译文可能不准但文字是真
    的），未译（msgstr 空）只进原文。相邻
    字符串拼接还原多行句，句内换行逐行出；
    全文逐行去重保首现（同一句在不同上下文
    重复出现只打一遍）。无 msgid 条目的普
    通文本回 []，不冒充翻译文件。
    """
    entries: list[dict] = []
    current: dict = {}
    field: str | tuple[str, int] | None = None

    def flush() -> None:
        nonlocal current, field
        if "msgid" in current:
            entries.append(current)
        current = {}
        field = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            flush()
            continue
        if line.startswith("#"):
            # 注释/标记/已废弃/旧译文整行不进；
            # 它们夹在条目之间，不切断当前条目
            # 的字段续行判定之外无副作用。
            continue
        match = _PO_FIELD_RE.match(line)
        if match:
            keyword, plural_index, rest = match.groups()
            if keyword in ("msgctxt", "msgid") and "msgid" in current:
                flush()
            if keyword.startswith("msgstr"):  # msgstr 或 msgstr[n]
                field = ("msgstr", int(plural_index) if plural_index else 0)
            else:
                field = keyword
            current.setdefault(field, []).extend(_po_string_parts(rest))
            continue
        if line.startswith('"') and field is not None:
            current.setdefault(field, []).extend(_po_string_parts(line))
            continue
        # 认不出的行（手误/异形）跳过，不拖垮
        # 其余条目；当前字段续行资格随之失效。
        field = None
    flush()

    lines: list[str] = []
    seen: set[str] = set()
    total_chars = 0
    for entry in entries[:_MAX_GETTEXT_ENTRIES]:
        if not "".join(entry["msgid"]):
            continue
        candidates = ["".join(entry["msgid"])]
        if "msgid_plural" in entry:
            candidates.append("".join(entry["msgid_plural"]))
        for key in sorted(k for k in entry if isinstance(k, tuple)):
            candidates.append("".join(entry[key]))
        for candidate in candidates:
            for piece in candidate.splitlines():
                cleaned = piece.strip()
                if not cleaned or cleaned in seen:
                    continue
                seen.add(cleaned)
                lines.append(cleaned)
                total_chars += len(cleaned) + 1
                if total_chars > _MAX_GETTEXT_TEXT_CHARS:
                    return lines
    return lines


def _decode_gettext(data: bytes) -> str:
    """PO 字节 → 文本：文件头 charset 优先。

    PO 规范在文件头 Content-Type 里声明编
    码（老文件常见 iso-8859-1/GBK），声明
    可用且严格解得动就按声明解；模板占位
    charset=CHARSET、声明不认识或解不动时
    回落 decode_local_text 本地文本单点。
    """
    match = _PO_CHARSET_RE.search(data[:8192])
    if match:
        try:
            encoding = codecs.lookup(match.group(1).decode("ascii")).name
        except (LookupError, UnicodeDecodeError):
            encoding = ""
        if encoding and encoding not in ("utf-8", "ascii"):
            try:
                return data.decode(encoding)
            except (UnicodeDecodeError, ValueError):
                pass
    return decode_local_text(data)


def _expand_gettext(document: Path) -> list[tuple[str, str]]:
    """展开一个 .po/.pot → [(text, 抽出 txt 的 URL)]。

    与大纲同缓存/封顶口径（ADR-883）：原
    文与译文句子抽成单个纯文本 .txt 进
    typetype-import-gettext 缓存，注释/上
    下文/文件头元数据不进正文。坏文件/无
    句子/超 64MiB 回 []，调用方按空包口
    径承接。
    """
    if document.suffix.lower() not in GETTEXT_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-gettext")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        text = _decode_gettext(read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES))
    except (OSError, UnicodeDecodeError):
        return []
    return _finish_text_extract(document, cache, "翻译", _gettext_lines(text))


# ---- 文献库展开（ADR-884） ----

# entered 是同步判定：条目数与抽出文字量
# 封顶（同 gettext 条目口径，超限只取前
# 部）。
_MAX_BIBLIOGRAPHY_ENTRIES = 100_000
_MAX_BIBLIOGRAPHY_TEXT_CHARS = 16_000_000

# 一条文献只抽文字字段：题名/作者/编者/
# 出处（刊名/书名/学校/机构/出版社取一）/
# 摘要/关键词。年/页码/DOI/链接是标识不
# 是练打文字，同 OPML 订阅 URL 不进。
_BIB_SOURCE_FIELDS = ("journal", "booktitle", "school", "institution", "publisher")

_LATEX_ACCENTS = {
    "'": "\u0301",
    "`": "\u0300",
    "^": "\u0302",
    '"': "\u0308",
    "~": "\u0303",
    "=": "\u0304",
    ".": "\u0307",
    "u": "\u0306",
    "v": "\u030c",
    "H": "\u030b",
    "c": "\u0327",
    "d": "\u0323",
    "b": "\u0331",
    "r": "\u030a",
    "k": "\u0328",
    "t": "\u0361",
}
_LATEX_LETTERS = {
    "aa": "å",
    "AA": "Å",
    "ae": "æ",
    "AE": "Æ",
    "oe": "œ",
    "OE": "Œ",
    "o": "ø",
    "O": "Ø",
    "ss": "ß",
    "l": "ł",
    "L": "Ł",
    "i": "ı",
    "j": "ȷ",
    "dh": "ð",
    "DH": "Ð",
    "th": "þ",
    "TH": "Þ",
    "ng": "ŋ",
    "NG": "Ŋ",
    "LaTeX": "LaTeX",
    "TeX": "TeX",
    "BibTeX": "BibTeX",
}
_LATEX_ACCENT_RE = re.compile(
    r"\\(['`^\"~=.uvHcdbrkt])\s*(?:\{\s*([A-Za-z])\s*\}|([A-Za-z]))"
)
_LATEX_COMMAND_ARG_RE = re.compile(r"\\[A-Za-z@]+\*?(?:\[[^\]]*\])?\{([^{}]*)\}")
_LATEX_COMMAND_RE = re.compile(r"\\[A-Za-z@]+\*?")


def _latex_to_text(raw: str) -> str:
    """BibTeX 字段值 → 纯文本（LaTeX 标记还原）。

    重音命令（\\'e、\\"{o}、\\c{c}）合成预
    组字、特殊字母（\\ae、\\ss、\\o）还原、
    转义符号（\\&、\\%）留字面、排版命令
    （\\emph{…}）只留参数、裸命令丢弃，花
    括号（大小写保护）去除、~ 变空格、
    --/--- 与 `` '' 变对应标点。宽容读：认
    不出的标记丢标记留文字，不因一处手误
    丢整字段。
    """
    text = raw

    def accent(match: re.Match) -> str:
        mark = _LATEX_ACCENTS.get(match.group(1), "")
        letter = match.group(2) or match.group(3)
        return unicodedata.normalize("NFC", letter + mark)

    text = _LATEX_ACCENT_RE.sub(accent, text)
    for name in sorted(_LATEX_LETTERS, key=len, reverse=True):
        text = re.sub(
            r"\\" + name + r"(?:\{\}|(?![A-Za-z]))", _LATEX_LETTERS[name], text
        )
    text = re.sub(r"\\([&%$#_{}])", r"\1", text)
    text = text.replace("\\\\", " ")
    text = re.sub(r"\\[,;: ]", " ", text)
    text = text.replace("\\-", "").replace("\\!", "")
    for _ in range(8):
        replaced = _LATEX_COMMAND_ARG_RE.sub(r"\1", text)
        if replaced == text:
            break
        text = replaced
    text = _LATEX_COMMAND_RE.sub("", text)
    text = text.replace("{", "").replace("}", "").replace("~", " ")
    text = text.replace("---", "—").replace("--", "–")
    text = text.replace("``", "“").replace("''", "”").replace("`", "‘")
    return " ".join(text.split())


def _bib_person_name(raw: str) -> str:
    """一个作者名 → 自然序（姓, 名 → 名 姓）。

    BibTeX/RIS 都是「姓, 名」序；三段形
    「姓, Jr, 名」名在后。团体作者的双花
    括号由 _latex_to_text 去壳。others 是
    「等」的意思，照译不丢。
    """
    cleaned = _latex_to_text(raw)
    if cleaned.lower() == "others":
        return "等"
    parts = [part.strip() for part in cleaned.split(",")]
    parts = [part for part in parts if part]
    if len(parts) == 2:
        return f"{parts[1]} {parts[0]}"
    if len(parts) >= 3:
        return " ".join([parts[-1], parts[0], *parts[1:-1]])
    return cleaned


def _split_bib_authors(raw: str) -> list[str]:
    """作者串按顶层 and 切分（团体名内不切）。"""
    parts: list[str] = []
    depth = 0
    start = 0
    index = 0
    while index < len(raw):
        char = raw[index]
        if char == "\\":
            index += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth = max(0, depth - 1)
        elif depth == 0 and raw.startswith(" and ", index):
            parts.append(raw[start:index])
            index += len(" and ")
            start = index
            continue
        index += 1
    parts.append(raw[start:])
    return parts


def _join_names(names: list[str]) -> str:
    """作者名单 → 一行（中文名用顿号分隔）。"""
    separator = (
        "、" if any("\u4e00" <= ch <= "\u9fff" for n in names for ch in n) else ", "
    )
    return separator.join(names)


def _bibliography_lines(records: list[dict]) -> list[str]:
    """文献条目列表 → 题名/作者/出处/摘要行。

    每条目按题名、作者（无作者才出编者）、
    出处、摘要、关键词序出，条目之间不加
    分隔行（布局即层级，R1）；全文逐行去
    重保首现（同一刊名/关键词在多条目重
    复只打一遍，同 gettext 口径）。无文字
    字段的条目不冒充。
    """
    lines: list[str] = []
    seen: set[str] = set()
    total_chars = 0
    for record in records[:_MAX_BIBLIOGRAPHY_ENTRIES]:
        candidates = [
            record.get("title", ""),
            _join_names(record["authors"]) if record.get("authors") else "",
            ""
            if record.get("authors")
            else _join_names(record["editors"])
            if record.get("editors")
            else "",
            record.get("source", ""),
            record.get("abstract", ""),
            record.get("keywords", ""),
        ]
        for candidate in candidates:
            cleaned = " ".join(candidate.split())
            if not cleaned or cleaned in seen:
                continue
            seen.add(cleaned)
            lines.append(cleaned)
            total_chars += len(cleaned) + 1
            if total_chars > _MAX_BIBLIOGRAPHY_TEXT_CHARS:
                return lines
    return lines


def _bib_value_parts(text: str, index: int, macros: dict) -> tuple[str, int]:
    """解析一个 BibTeX 字段值 → (原文, 新下标)。

    值是 # 拼接的片段：{平衡花括号}、
    "引号串（内层花括号须平衡）"、裸词
    （数字照留、宏名查 @string 表，未知
    宏丢弃不冒充文字）。
    """
    parts: list[str] = []
    length = len(text)
    while index < length:
        while index < length and text[index] in " \t\r\n":
            index += 1
        if index >= length:
            break
        char = text[index]
        if char == "{":
            depth = 0
            start = index + 1
            while index < length:
                if text[index] == "\\":
                    index += 2
                    continue
                if text[index] == "{":
                    depth += 1
                elif text[index] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                index += 1
            parts.append(text[start:index])
            index += 1
        elif char == '"':
            depth = 0
            start = index + 1
            index += 1
            while index < length:
                if text[index] == "\\":
                    index += 2
                    continue
                if text[index] == "{":
                    depth += 1
                elif text[index] == "}":
                    depth = max(0, depth - 1)
                elif text[index] == '"' and depth == 0:
                    break
                index += 1
            parts.append(text[start:index])
            index += 1
        elif char == "," or char in "})":
            break
        else:
            start = index
            while index < length and text[index] not in " \t\r\n,#})":
                index += 1
            token = text[start:index]
            if token:
                parts.append(
                    token if token.isdigit() else macros.get(token.lower(), "")
                )
        while index < length and text[index] in " \t\r\n":
            index += 1
        if index < length and text[index] == "#":
            index += 1
            continue
        break
    return "".join(parts), index


def _bib_records(text: str) -> list[dict]:
    """BibTeX 文本 → 文献条目列表。

    @string 先收宏表（刊名缩写靠它展开）、
    @comment/@preamble 不进；条目分隔符
    {} 与 () 两形都认，% 注释在条目外跳
    过。字段名大小写不敏感，只收文字字
    段。无 @条目的普通文本回 []，不冒充
    文献库。
    """
    macros: dict[str, str] = {}
    records: list[dict] = []
    index = 0
    length = len(text)
    while index < length:
        at = text.find("@", index)
        if at < 0:
            break
        match = re.match(r"@([A-Za-z]+)\s*([{(])", text[at:])
        if not match:
            index = at + 1
            continue
        entry_type = match.group(1).lower()
        opener = match.group(2)
        closer = "}" if opener == "{" else ")"
        body_start = at + match.end()
        depth = 1
        cursor = body_start
        while cursor < length and depth:
            char = text[cursor]
            if char == "\\":
                cursor += 2
                continue
            if char == opener:
                depth += 1
            elif char == closer:
                depth -= 1
            cursor += 1
        body = text[body_start : cursor - 1] if depth == 0 else text[body_start:]
        index = cursor
        if entry_type in ("comment", "preamble"):
            continue
        if entry_type == "string":
            name_match = re.match(r"\s*([A-Za-z][\w-]*)\s*=", body)
            if name_match:
                value, _ = _bib_value_parts(body, name_match.end(), macros)
                macros[name_match.group(1).lower()] = value
            continue
        comma = body.find(",")
        fields_text = body[comma + 1 :] if comma >= 0 else ""
        fields: dict[str, str] = {}
        pos = 0
        while pos < len(fields_text):
            field_match = re.compile(r"([A-Za-z][\w-]*)\s*=").search(fields_text, pos)
            if not field_match:
                break
            value, pos = _bib_value_parts(fields_text, field_match.end(), macros)
            fields[field_match.group(1).lower()] = value
        record: dict = {"authors": [], "editors": []}
        if fields.get("title"):
            record["title"] = _latex_to_text(fields["title"])
        for key, target in (("author", "authors"), ("editor", "editors")):
            if fields.get(key):
                record[target] = [
                    name
                    for name in (
                        _bib_person_name(part)
                        for part in _split_bib_authors(fields[key])
                    )
                    if name
                ]
        for key in _BIB_SOURCE_FIELDS:
            if fields.get(key):
                record["source"] = _latex_to_text(fields[key])
                break
        if fields.get("abstract"):
            record["abstract"] = _latex_to_text(fields["abstract"])
        if fields.get("keywords"):
            words = [
                _latex_to_text(word) for word in re.split(r"[;,]", fields["keywords"])
            ]
            record["keywords"] = ", ".join(word for word in words if word)
        if any(record.get(key) for key in ("title", "authors", "abstract")):
            records.append(record)
    return records


_RIS_TAG_RE = re.compile(r"^([A-Z][A-Z0-9])  - ?(.*)$")
_RIS_TITLE_TAGS = ("TI", "T1", "CT")
_RIS_AUTHOR_TAGS = ("AU", "A1")
_RIS_EDITOR_TAGS = ("ED", "A2")
_RIS_SOURCE_TAGS = ("JO", "JF", "JA", "T2")
_RIS_ABSTRACT_TAGS = ("AB", "N2")


def _ris_records(text: str) -> list[dict]:
    """RIS/NBIB 文本 → 文献条目列表。

    TY 开条、ER 收条（无 TY 但有题名/摘
    要的条目同样收，容导出工具省 TY）；
    续行（不合标签形）并回上一字段。只
    收题名/作者/编者/出处/摘要/关键词，
    链接与标识标签不进。无标签行的普通
    文本回 []，不冒充文献库。
    """
    records: list[dict] = []
    current: dict | None = None
    last_key: str | None = None

    def fresh() -> dict:
        return {"authors": [], "editors": [], "keywords_list": []}

    def flush() -> None:
        nonlocal current, last_key
        if current is not None and any(
            current.get(key) for key in ("title", "authors", "abstract")
        ):
            if current["keywords_list"]:
                current["keywords"] = ", ".join(current.pop("keywords_list"))
            else:
                current.pop("keywords_list", None)
            records.append(current)
        current = None
        last_key = None

    for raw_line in text.splitlines():
        match = _RIS_TAG_RE.match(raw_line.rstrip())
        if not match:
            if current is not None and last_key and raw_line.strip():
                if last_key in ("authors", "editors", "keywords_list"):
                    if current[last_key]:
                        current[last_key][-1] += " " + raw_line.strip()
                elif current.get(last_key):
                    current[last_key] += " " + raw_line.strip()
            continue
        tag, value = match.group(1), match.group(2).strip()
        if tag == "TY":
            flush()
            current = fresh()
            last_key = None
            continue
        if tag == "ER":
            flush()
            continue
        if current is None:
            current = fresh()
        if tag in _RIS_TITLE_TAGS:
            if not current.get("title"):
                current["title"] = value
            last_key = "title"
        elif tag in _RIS_AUTHOR_TAGS:
            current["authors"].append(_bib_person_name(value))
            last_key = "authors"
        elif tag in _RIS_EDITOR_TAGS:
            current["editors"].append(_bib_person_name(value))
            last_key = "editors"
        elif tag in _RIS_SOURCE_TAGS:
            if not current.get("source"):
                current["source"] = value
            last_key = "source"
        elif tag in _RIS_ABSTRACT_TAGS:
            current["abstract"] = (
                f"{current['abstract']} {value}" if current.get("abstract") else value
            )
            last_key = "abstract"
        elif tag == "KW":
            current["keywords_list"].append(value)
            last_key = "keywords_list"
        else:
            last_key = None
    flush()
    return records


def _expand_bibliography(document: Path) -> list[tuple[str, str]]:
    """展开一个 .bib/.ris/.nbib → [(text, URL)]。

    与翻译文件同缓存/封顶口径（ADR-884）：
    题名/作者/出处/摘要/关键词抽成单个纯
    文本 .txt 进 typetype-import-bibliography
    缓存，年/页码/DOI/链接不进正文。编码
    走 decode_local_text 本地文本单点。坏
    文件/无条目文字/超 64MiB 回 []，调用
    方按空包口径承接。
    """
    if document.suffix.lower() not in BIBLIOGRAPHY_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-bibliography")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        text = decode_local_text(read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES))
    except (OSError, UnicodeDecodeError):
        return []
    records = (
        _bib_records(text) if document.suffix.lower() == ".bib" else _ris_records(text)
    )
    return _finish_text_extract(document, cache, "文献", _bibliography_lines(records))


# ---- 日历/名片展开（ADR-885） ----

# entered 是同步判定：条目数与抽出文字量
# 封顶（同文献库条目口径，超限只取前部）。
_MAX_CALENDAR_CARD_ENTRIES = 100_000
_MAX_CALENDAR_CARD_TEXT_CHARS = 16_000_000

# 只抽文字字段：日历条目的标题/参与人姓名/
# 地点/说明/分类，名片的姓名/机构/职务/
# 备注。时间、UID、邮箱、电话、链接、地址
# 是标识与联系通道不是练打文字，同 DOI 不进。
_ICAL_EVENT_TYPES = ("VEVENT", "VTODO", "VJOURNAL")


def _ical_unfold(text: str) -> list[str]:
    """iCalendar/vCard 折行还原（续行首空白剥一层）。"""
    lines: list[str] = []
    for raw in text.splitlines():
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        elif raw.strip():
            lines.append(raw.rstrip())
    return lines


def _ical_unescape(raw: str) -> str:
    """TEXT 转义还原：\\n 断行、\\, \\; \\\\ 留字面。"""
    out: list[str] = []
    index = 0
    while index < len(raw):
        char = raw[index]
        if char == "\\" and index + 1 < len(raw):
            nxt = raw[index + 1]
            out.append("\n" if nxt in "nN" else nxt)
            index += 2
        else:
            out.append(char)
            index += 1
    return "".join(out)


def _ical_split(raw: str, separator: str) -> list[str]:
    """按未转义分隔符切分并逐段还原转义。"""
    parts: list[str] = []
    start = 0
    index = 0
    while index < len(raw):
        if raw[index] == "\\":
            index += 2
            continue
        if raw[index] == separator:
            parts.append(_ical_unescape(raw[start:index]).strip())
            start = index + 1
        index += 1
    parts.append(_ical_unescape(raw[start:]).strip())
    return parts


def _ical_property(line: str) -> tuple[str, dict, str] | None:
    """一行 → (属性名, 参数表, 原始值)，不合形回 None。

    认分组前缀（item1.EMAIL）、带引号参数
    （CN="Doe, Jane" 引号内分号/冒号不切）、
    vCard 2.1 裸参数（;HOME;VOICE）。
    """
    match = re.match(r"([A-Za-z0-9-]+)(?:\.([A-Za-z0-9-]+))?", line)
    if not match:
        return None
    name = (match.group(2) or match.group(1)).upper()
    rest = line[match.end() :]
    params: dict[str, str] = {}
    while rest.startswith(";"):
        depth_quote = False
        cursor = 1
        while cursor < len(rest):
            char = rest[cursor]
            if char == '"':
                depth_quote = not depth_quote
            elif not depth_quote and char in ";:":
                break
            cursor += 1
        token = rest[1:cursor]
        if "=" in token:
            key, value = token.split("=", 1)
            params[key.strip().upper()] = value.strip().strip('"')
        elif token.strip():
            params[token.strip().upper()] = ""
        rest = rest[cursor:]
    if not rest.startswith(":"):
        return None
    return name, params, rest[1:]


def _ical_value(params: dict, raw: str) -> str:
    """属性值 → 纯文本（QP 解码 + TEXT 转义还原）。

    vCard 2.1 常见 ENCODING=QUOTED-PRINTABLE
    配 CHARSET；折行吃掉的软断行等号在此
    按非十六进制形态清掉。字符集认不出回
    落本地文本单点口径。
    """
    if params.get("ENCODING", "").upper() == "QUOTED-PRINTABLE":
        cleaned = re.sub(r"=(?![0-9A-Fa-f]{2})", "", raw)
        data = quopri.decodestring(cleaned.encode("utf-8", "replace"))
        charset = params.get("CHARSET", "").strip() or "utf-8"
        try:
            return _ical_unescape(data.decode(charset))
        except (UnicodeDecodeError, LookupError):
            return _ical_unescape(decode_local_text(data))
    return _ical_unescape(raw)


def _ical_cn(params: dict) -> str:
    """CN 参数（组织者/参与人显示名）→ 纯文本。"""
    raw = params.get("CN", "").strip()
    raw = raw.replace("^n", "\n").replace("^'", '"').replace("^^", "^")
    return " ".join(_ical_unescape(raw).split())


def _card_name(fields: list) -> str:
    """名片姓名：FN 优先，无 FN 由 N 结构拼自然序。"""
    for name, params, raw in fields:
        if name == "FN":
            value = " ".join(_ical_value(params, raw).split())
            if value:
                return value
    for name, params, raw in fields:
        if name != "N":
            continue
        parts = _ical_split(_ical_raw_value(params, raw), ";")
        parts += [""] * (5 - len(parts))
        family, given, additional, prefix, suffix = parts[:5]
        if any("\u4e00" <= ch <= "\u9fff" for ch in family + given):
            return "".join(part for part in (family, given, additional) if part)
        return " ".join(
            part for part in (prefix, given, additional, family, suffix) if part
        )
    return ""


def _ical_raw_value(params: dict, raw: str) -> str:
    """结构值（N/ORG/CATEGORIES）解码但保留转义分隔符语义。

    QP 先解码回转义形文本，再由 _ical_split
    按未转义分隔符切；非 QP 原样。
    """
    if params.get("ENCODING", "").upper() == "QUOTED-PRINTABLE":
        cleaned = re.sub(r"=(?![0-9A-Fa-f]{2})", "", raw)
        data = quopri.decodestring(cleaned.encode("utf-8", "replace"))
        charset = params.get("CHARSET", "").strip() or "utf-8"
        try:
            return data.decode(charset)
        except (UnicodeDecodeError, LookupError):
            return decode_local_text(data)
    return raw


def _calendar_card_lines(text: str) -> list[str]:
    """iCalendar/vCard 文本 → 条目文字行。

    每条目按标题/姓名、参与人/机构、地点/
    职务、说明/备注、分类序出行，条目之间
    不加分隔行（布局即层级，R1）；全文逐行
    去重保首现。VTIMEZONE/VALARM 子组件整
    组跳过（时区规则与提醒文案不是正文，
    提醒说明多与条目说明重复）。无条目文
    字的普通文本回 []，不冒充日历/名片。
    """
    records: list[list[str]] = []
    calendar_name = ""
    stack: list[tuple[str, list]] = []
    for line in _ical_unfold(text):
        prop = _ical_property(line)
        if prop is None:
            continue
        name, params, raw = prop
        if name == "BEGIN":
            stack.append((raw.strip().upper(), []))
            continue
        if name == "END":
            component = raw.strip().upper()
            fields: list = []
            while stack:
                top_type, top_fields = stack.pop()
                if top_type == component:
                    fields = top_fields
                    break
            if component in _ICAL_EVENT_TYPES:
                records.append(_event_lines(fields))
            elif component == "VCARD":
                records.append(_card_lines(fields))
            continue
        if not stack:
            continue
        if stack[-1][0] == "VCALENDAR" and name in ("X-WR-CALNAME", "NAME"):
            if not calendar_name:
                calendar_name = " ".join(_ical_value(params, raw).split())
            continue
        stack[-1][1].append(prop)
    candidates: list[str] = []
    if any(records):
        if calendar_name:
            candidates.append(calendar_name)
        for record in records[:_MAX_CALENDAR_CARD_ENTRIES]:
            candidates.extend(record)
    lines: list[str] = []
    seen: set[str] = set()
    total_chars = 0
    for candidate in candidates:
        for piece in candidate.split("\n"):
            cleaned = " ".join(piece.split())
            if not cleaned or cleaned in seen:
                continue
            seen.add(cleaned)
            lines.append(cleaned)
            total_chars += len(cleaned) + 1
            if total_chars > _MAX_CALENDAR_CARD_TEXT_CHARS:
                return lines
    return lines


def _event_lines(fields: list) -> list[str]:
    """一个日历条目 → 标题/参与人/地点/说明/分类行。"""
    summary = location = description = comment = ""
    people: list[str] = []
    categories: list[str] = []
    resources: list[str] = []
    for name, params, raw in fields:
        if name == "SUMMARY" and not summary:
            summary = _ical_value(params, raw)
        elif name in ("ORGANIZER", "ATTENDEE"):
            person = _ical_cn(params)
            if person and person not in people:
                people.append(person)
        elif name == "LOCATION" and not location:
            location = _ical_value(params, raw)
        elif name == "DESCRIPTION" and not description:
            description = _ical_value(params, raw)
        elif name == "COMMENT" and not comment:
            comment = _ical_value(params, raw)
        elif name == "CATEGORIES":
            categories.extend(
                part for part in _ical_split(_ical_raw_value(params, raw), ",") if part
            )
        elif name == "RESOURCES":
            resources.extend(
                part for part in _ical_split(_ical_raw_value(params, raw), ",") if part
            )
    lines = [summary]
    if people:
        separator = (
            "、"
            if any("\u4e00" <= ch <= "\u9fff" for p in people for ch in p)
            else ", "
        )
        lines.append(separator.join(people))
    lines.extend([location, description, comment])
    if categories:
        lines.append(", ".join(dict.fromkeys(categories)))
    if resources:
        lines.append(", ".join(dict.fromkeys(resources)))
    return [line for line in lines if line.strip()]


def _card_lines(fields: list) -> list[str]:
    """一张名片 → 姓名/机构/职务/备注/分类行。"""
    nickname = org = title = role = note = ""
    categories: list[str] = []
    for name, params, raw in fields:
        if name == "NICKNAME" and not nickname:
            nickname = ", ".join(
                part for part in _ical_split(_ical_raw_value(params, raw), ",") if part
            )
        elif name == "ORG" and not org:
            org = " ".join(
                part for part in _ical_split(_ical_raw_value(params, raw), ";") if part
            )
        elif name == "TITLE" and not title:
            title = _ical_value(params, raw)
        elif name == "ROLE" and not role:
            role = _ical_value(params, raw)
        elif name == "NOTE" and not note:
            note = _ical_value(params, raw)
        elif name == "CATEGORIES":
            categories.extend(
                part for part in _ical_split(_ical_raw_value(params, raw), ",") if part
            )
    lines = [_card_name(fields), nickname, org, title, role, note]
    if categories:
        lines.append(", ".join(dict.fromkeys(categories)))
    return [line for line in lines if line.strip()]


def _expand_calendar_card(document: Path) -> list[tuple[str, str]]:
    """展开一个 .ics/.ical/.vcf/.vcard → [(text, URL)]。

    与文献库同缓存/封顶口径（ADR-885）：标
    题/地点/说明/姓名/机构/备注抽成单个纯
    文本 .txt 进 typetype-import-calendar-card
    缓存，时间/邮箱/电话/链接不进正文。编
    码走 decode_local_text 本地文本单点。坏
    文件/无条目文字/超 64MiB 回 []，调用方
    按空包口径承接。
    """
    if document.suffix.lower() not in CALENDAR_CARD_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-calendar-card")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        text = decode_local_text(read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES))
    except (OSError, UnicodeDecodeError):
        return []
    return _finish_text_extract(document, cache, "日历名片", _calendar_card_lines(text))


# ADR-886：标记文本（LaTeX/Org/RST/AsciiDoc）
# 抽正文。行数/抽出文字封顶与文献库同口径；
# 正文重复段落是原文，不做逐行去重。
_MAX_MARKUP_LINES = 100_000
_MAX_MARKUP_TEXT_CHARS = 16_000_000


def _markup_finish(lines: list[str]) -> list[str]:
    """标记抽出行收口：折叠空行、封顶、去首尾空。"""
    out: list[str] = []
    total = 0
    for line in lines:
        line = line.rstrip()
        if not line.strip():
            if out and out[-1]:
                out.append("")
            continue
        total += len(line) + 1
        if total > _MAX_MARKUP_TEXT_CHARS or len(out) >= _MAX_MARKUP_LINES:
            break
        out.append(line)
    while out and not out[-1]:
        out.pop()
    if not any(line.strip() for line in out):
        return []
    return out


_TEX_DROP_ARG_COMMANDS = {
    "label",
    "ref",
    "eqref",
    "pageref",
    "autoref",
    "cref",
    "Cref",
    "cite",
    "citep",
    "citet",
    "citeauthor",
    "citeyear",
    "parencite",
    "textcite",
    "includegraphics",
    "input",
    "include",
    "bibliography",
    "bibliographystyle",
    "addbibresource",
    "usepackage",
    "documentclass",
    "setlength",
    "addtolength",
    "color",
    "definecolor",
    "hypersetup",
    "addcontentsline",
    "index",
    "glsadd",
    "url",
    "path",
    "verb",
    "begin",
    "end",
    "vspace",
    "hspace",
    "rule",
    "raisebox",
}
_TEX_GREEK = {
    "alpha": "α",
    "beta": "β",
    "gamma": "γ",
    "delta": "δ",
    "epsilon": "ε",
    "theta": "θ",
    "lambda": "λ",
    "mu": "μ",
    "pi": "π",
    "sigma": "σ",
    "phi": "φ",
    "omega": "ω",
    "infty": "∞",
    "times": "×",
    "leq": "≤",
    "geq": "≥",
    "neq": "≠",
    "approx": "≈",
    "pm": "±",
    "cdot": "·",
}
_TEX_SKIP_ENVS = {
    "verbatim",
    "lstlisting",
    "minted",
    "comment",
    "equation",
    "equation*",
    "align",
    "align*",
    "gather",
    "gather*",
    "multline",
    "multline*",
    "displaymath",
    "tikzpicture",
    "thebibliography",
}


def _tex_inline(text: str) -> str:
    """LaTeX 行内标记 → 纯文本（命令取文字参数）。"""
    protected: dict[str, str] = {}

    def protect(match: re.Match) -> str:
        key = f"\x00{len(protected)}\x00"
        protected[key] = match.group(1)
        return key

    text = re.sub(r"\\([%&#_$^{}~\\])", protect, text)
    text = re.sub(r"\\href\{[^{}]*\}\{([^{}]*)\}", r"\1", text)
    for _ in range(8):
        changed = re.sub(
            r"\\([A-Za-z@]+)\*?(?:\[[^\]]*\])?\{([^{}]*)\}",
            lambda m: "" if m.group(1) in _TEX_DROP_ARG_COMMANDS else m.group(2),
            text,
        )
        if changed == text:
            break
        text = changed
    text = re.sub(
        r"\\([A-Za-z@]+)\*?",
        lambda m: _TEX_GREEK.get(m.group(1), ""),
        text,
    )
    text = text.replace("---", "—").replace("--", "–")
    text = text.replace("``", "“").replace("''", "”")
    text = text.replace("~", " ").replace("$", "")
    text = text.replace("{", "").replace("}", "")
    for key, value in protected.items():
        text = text.replace(key, " " if value == "\\" else value)
    return " ".join(text.split()) if "\t" not in text else text.strip()


def _tex_lines(text: str) -> list[str]:
    raw_lines = text.splitlines()
    has_document = any(r"\begin{document}" in line for line in raw_lines)
    lines: list[str] = []
    head: list[str] = []
    in_document = not has_document
    skip_env = ""
    in_display_math = False
    in_tabular = False
    for raw in raw_lines:
        line = re.sub(r"(?<!\\)%.*$", "", raw).rstrip()
        stripped = line.strip()
        if not in_document:
            match = re.match(r"\\(title|author)\{(.+)\}\s*$", stripped)
            if match:
                value = _tex_inline(match.group(2))
                if value:
                    head.append(value)
            if r"\begin{document}" in line:
                in_document = True
            continue
        if r"\end{document}" in line:
            break
        if skip_env:
            if f"\\end{{{skip_env}}}" in line:
                skip_env = ""
            continue
        if in_display_math:
            if "$$" in line or r"\]" in line:
                in_display_math = False
            continue
        begin = re.search(r"\\begin\{([^}]+)\}", line)
        if begin and begin.group(1) in _TEX_SKIP_ENVS:
            if f"\\end{{{begin.group(1)}}}" not in line:
                skip_env = begin.group(1)
            continue
        if stripped in ("$$", r"\["):
            in_display_math = True
            continue
        if begin and begin.group(1).startswith(("tabular", "array")):
            in_tabular = True
            line = re.sub(r"\\begin\{[^}]+\}(?:\{[^{}]*\})?", "", line)
            stripped = line.strip()
            if not stripped:
                continue
        if r"\end{tabular}" in line or r"\end{array}" in line:
            in_tabular = False
            line = re.sub(r"\\end\{(?:tabular|array)\}", "", line)
            stripped = line.strip()
            if not stripped:
                continue
        line = re.sub(r"\\(?:begin|end)\{[^}]+\}(?:\[[^\]]*\])?", "", line)
        line = re.sub(r"\\item(?:\[([^\]]*)\])?", r"\1 ", line)
        line = line.replace(r"\hline", "").replace(r"\cline", "")
        if in_tabular:
            for row in re.split(r"\\\\", line):
                cells = [_tex_inline(cell) for cell in row.split("&")]
                cells = [cell for cell in cells if cell]
                if cells:
                    lines.append("\t".join(cells))
            continue
        cleaned = _tex_inline(line.replace("\\\\", " "))
        lines.append(cleaned)
    return _markup_finish(head + lines)


def _org_inline(text: str) -> str:
    text = re.sub(r"\[\[[^\]]*\]\[([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[\[[^\]]*\]\]", "", text)
    text = re.sub(r"\[fn:[^\]]*\]", "", text)
    text = re.sub(r"[<\[]\d{4}-\d{2}-\d{2}[^>\]]*[>\]]", "", text)
    text = re.sub(r"(?<![\w*])\*([^*]+)\*(?![\w*])", r"\1", text)
    text = re.sub(r"(?<![\w/])/([^/\s][^/]*)/(?![\w/])", r"\1", text)
    text = re.sub(r"(?<![\w_])_([^_]+)_(?![\w_])", r"\1", text)
    text = re.sub(r"(?<![\w+])\+([^+]+)\+(?![\w+])", r"\1", text)
    text = re.sub(r"[~=]([^~=]+)[~=]", r"\1", text)
    return re.sub(r"\s+([，。；：！？、])", r"\1", text).strip()


def _org_lines(text: str) -> list[str]:
    lines: list[str] = []
    skip_block = ""
    in_drawer = False
    for raw in text.splitlines():
        stripped = raw.strip()
        upper = stripped.upper()
        if skip_block:
            if upper.startswith(f"#+END_{skip_block}"):
                skip_block = ""
            continue
        if in_drawer:
            if upper == ":END:":
                in_drawer = False
            continue
        begin = re.match(r"#\+BEGIN_(\w+)", upper)
        if begin:
            if begin.group(1) in ("SRC", "EXAMPLE", "EXPORT", "COMMENT"):
                skip_block = begin.group(1)
            continue
        if upper.startswith("#+END_"):
            continue
        keyword = re.match(r"#\+(TITLE|AUTHOR):\s*(.+)$", stripped, re.I)
        if keyword:
            value = _org_inline(keyword.group(2))
            if value:
                lines.append(value)
            continue
        if stripped.startswith("#+") or stripped.startswith("# "):
            continue
        if re.match(r":[A-Za-z][\w-]*:$", stripped):
            in_drawer = True
            continue
        if re.match(r"(SCHEDULED|DEADLINE|CLOSED):", stripped):
            continue
        heading = re.match(r"\*+\s+(.+)$", stripped)
        if heading:
            title = re.sub(r"^(TODO|DONE|NEXT|WAITING)\s+", "", heading.group(1))
            title = re.sub(r"\[#[A-Z]\]\s*", "", title)
            title = re.sub(r"\s+:[A-Za-z0-9_@:]+:\s*$", "", title)
            lines.append(_org_inline(title))
            continue
        if re.match(r"-{5,}$", stripped):
            continue
        if stripped.startswith("|"):
            if re.match(r"\|[-+| ]+\|?$", stripped):
                continue
            cells = [_org_inline(c) for c in stripped.strip("|").split("|")]
            cells = [c for c in cells if c]
            if cells:
                lines.append("\t".join(cells))
            continue
        item = re.sub(r"^(?:[-+]|\d+[.)])\s+", "", stripped)
        item = re.sub(r"^\[[ Xx-]\]\s+", "", item)
        item = re.sub(r"^\[fn:[^\]]+\]\s+", "", item)
        lines.append(_org_inline(item) if item else "")
    return _markup_finish(lines)


def _rst_inline(text: str) -> str:
    text = re.sub(r"``([^`]+)``", r"\1", text)
    text = re.sub(r":[\w-]+:`([^`]+)`", r"\1", text)
    text = re.sub(r"`([^`<>]+)\s*<[^`>]*>`__?", r"\1", text)
    text = re.sub(r"`([^`]+)`__?", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"\[[\w-]+\]_", "", text)
    text = re.sub(r"\|([^|]+)\|", r"\1", text)
    text = re.sub(r"\\([*_`\\])", r"\1", text)
    return re.sub(r"\s+([，。；：！？、])", r"\1", text).strip()


_RST_ADMONITIONS = {"note", "warning", "tip", "important", "caution", "attention"}


def _rst_lines(text: str) -> list[str]:
    lines: list[str] = []
    skip_indent: int | None = None
    literal_indent: int | None = None
    for raw in text.splitlines():
        stripped = raw.strip()
        indent = len(raw) - len(raw.lstrip())
        if skip_indent is not None:
            if not stripped or indent > skip_indent:
                continue
            skip_indent = None
        if literal_indent is not None:
            if not stripped or indent > literal_indent:
                continue
            literal_indent = None
        if not stripped:
            lines.append("")
            continue
        if re.match(r"([=\-~^\"'#_*+])\1{2,}$", stripped):
            continue
        if re.match(r"\+[-=+]+\+$", stripped):
            continue
        directive = re.match(r"\.\.\s+([\w-]+)::\s*(.*)$", stripped)
        if directive:
            if directive.group(1).lower() in _RST_ADMONITIONS:
                if directive.group(2):
                    lines.append(_rst_inline(directive.group(2)))
            else:
                skip_indent = indent
            continue
        footnote = re.match(r"\.\.\s+\[[\w-]+\]\s+(.+)$", stripped)
        if footnote:
            lines.append(_rst_inline(footnote.group(1)))
            continue
        if stripped.startswith(".."):
            skip_indent = indent
            continue
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [_rst_inline(c) for c in stripped.strip("|").split("|")]
            cells = [c for c in cells if c]
            if cells:
                lines.append("\t".join(cells))
            continue
        field = re.match(r":[\w -]+:\s+(.+)$", stripped)
        if field:
            lines.append(_rst_inline(field.group(1)))
            continue
        item = re.sub(r"^(?:[-*+]|\d+[.)]|#\.)\s+", "", stripped)
        if item.endswith("::"):
            item = item[:-1]
            literal_indent = indent
        lines.append(_rst_inline(item))
    return _markup_finish(lines)


def _adoc_inline(text: str) -> str:
    text = re.sub(r"(?:link|xref):[^\[]*\[([^\]]*)\]", r"\1", text)
    text = re.sub(r"https?://\S+\[([^\]]*)\]", r"\1", text)
    text = re.sub(r"<<[^,>]+,([^>]+)>>", r"\1", text)
    text = re.sub(r"<<[^>]+>>", "", text)
    text = re.sub(r"\[\[[^\]]+\]\]", "", text)
    text = re.sub(r"footnote:\[([^\]]*)\]", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"(?<![\w_])_([^_]+)_(?![\w_])", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"#([^#]+)#", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    return re.sub(r"\s+([，。；：！？、])", r"\1", text).strip()


_ADOC_SKIP_BLOCKS = {"----", "....", "++++", "////"}
_ADOC_KEEP_BLOCKS = {"____", "****", "====", "--"}


def _adoc_lines(text: str) -> list[str]:
    lines: list[str] = []
    skip_block = ""
    in_table = False
    for raw in text.splitlines():
        stripped = raw.strip()
        if skip_block:
            if stripped == skip_block:
                skip_block = ""
            continue
        if stripped in _ADOC_SKIP_BLOCKS:
            skip_block = stripped
            continue
        if stripped in _ADOC_KEEP_BLOCKS:
            continue
        if stripped == "|===":
            in_table = not in_table
            continue
        if stripped.startswith("//"):
            continue
        if re.match(r":[\w-]+:(\s.*)?$", stripped):
            continue
        if re.match(
            r"(?:image|video|audio|include|toc|ifdef|ifndef|endif)::", stripped
        ):
            continue
        if re.match(r"^\[.*\]$", stripped):
            continue
        heading = re.match(r"=+\s+(.+)$", stripped)
        if heading:
            lines.append(_adoc_inline(heading.group(1)))
            continue
        if re.match(r"\.[^\s.].*$", stripped) and not stripped.startswith(".."):
            lines.append(_adoc_inline(stripped[1:]))
            continue
        if in_table and stripped.startswith("|"):
            cells = [_adoc_inline(c) for c in stripped.lstrip("|").split("|")]
            cells = [c for c in cells if c]
            if cells:
                lines.append("\t".join(cells))
            continue
        admonition = re.match(
            r"(?:NOTE|TIP|WARNING|IMPORTANT|CAUTION):\s+(.+)$", stripped
        )
        if admonition:
            lines.append(_adoc_inline(admonition.group(1)))
            continue
        item = re.sub(r"^(?:\*+|\.+|-)\s+", "", stripped)
        item = re.sub(r"^\[[ xX*]\]\s+", "", item)
        lines.append(_adoc_inline(item) if item else "")
    return _markup_finish(lines)


def _markup_lines(suffix: str, text: str) -> list[str]:
    if suffix == ".tex":
        return _tex_lines(text)
    if suffix == ".org":
        return _org_lines(text)
    if suffix == ".rst":
        return _rst_lines(text)
    return _adoc_lines(text)


def _expand_markup(document: Path) -> list[tuple[str, str]]:
    """展开一个标记文本 → [(text, URL)]。

    与日历名片同缓存/封顶口径（ADR-886）：标
    题/段落/列表/表格单元格抽成单个纯文本
    .txt 进 typetype-import-markup 缓存，注释/
    代码块/指令目标/链接地址不进正文。编码走
    decode_local_text 本地文本单点。坏文件/无
    正文/超 64MiB 回 []，调用方按空包承接。
    """
    suffix = document.suffix.lower()
    if suffix not in MARKUP_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-markup")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        text = decode_local_text(read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES))
    except (OSError, UnicodeDecodeError):
        return []
    return _finish_text_extract(
        document, cache, "标记文本", _markup_lines(suffix, text)
    )


# ADR-887：剧本（Fountain/Final Draft）抽
# 标题/场景/动作/人物/对白。行数/抽出文字
# 封顶与标记文本同口径；对白重复是原文，
# 不做逐行去重。
_MAX_SCREENPLAY_LINES = 100_000
_MAX_SCREENPLAY_TEXT_CHARS = 16_000_000


def _screenplay_finish(lines: list[str]) -> list[str]:
    """剧本抽出行收口：折叠空行、封顶、去首尾空。"""
    out: list[str] = []
    total = 0
    for line in lines:
        line = line.rstrip()
        if not line.strip():
            if out and out[-1]:
                out.append("")
            continue
        total += len(line) + 1
        if total > _MAX_SCREENPLAY_TEXT_CHARS or len(out) >= _MAX_SCREENPLAY_LINES:
            break
        out.append(line)
    while out and not out[-1]:
        out.pop()
    if not any(line.strip() for line in out):
        return []
    return out


_FOUNTAIN_TITLE_KEYS = {
    "title",
    "credit",
    "author",
    "authors",
    "source",
    "draft date",
    "contact",
    "copyright",
    "notes",
    "revision",
}
_FOUNTAIN_KEEP_KEYS = {"title", "author", "authors"}
_FOUNTAIN_SCENE_RE = re.compile(
    r"^(?:INT|EXT|EST|INT\.?/EXT|I/E)(?:\.|\s)", re.IGNORECASE
)
_FOUNTAIN_CN_SCENE_RE = re.compile(r"^(?:内景|外景|内外景)(?:[：:·\s]|$)")


def _fountain_clean(line: str) -> str:
    """Fountain 行内强调标记剥掉，转义字面还原。"""
    line = line.replace("\\*", "\x00").replace("\\_", "\x01")
    line = re.sub(r"\*\*\*(.+?)\*\*\*", r"\1", line)
    line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
    line = re.sub(r"\*(.+?)\*", r"\1", line)
    line = re.sub(r"(?<![\w])_(.+?)_(?![\w])", r"\1", line)
    return line.replace("\x00", "*").replace("\x01", "_")


def _fountain_lines(text: str) -> list[str]:
    """Fountain 文本 → 标题/作者+场景/动作/对白行。

    标题页只取 Title/Author(s)（联系方式/日
    期不进），boneyard /* */ 与 [[注释]] 整
    段跳过，# 章节、= 梗概、=== 分页不进；
    场景标题（INT./EXT. 与强制 . 开头、中文
    内景/外景）剥场景号，> 转场与居中、~
    歌词、! 强制动作、@ 强制人物、人物行尾
    ^ 双人对白标记都还原成纯文字行，强调标
    记剥掉。只有标题页/注释没有正文回 []
    （同只有书名的电子书）。
    """
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"\[\[.*?\]\]", "", text, flags=re.DOTALL)
    raw_lines = text.splitlines()
    head: list[str] = []
    index = 0
    while index < len(raw_lines) and not raw_lines[index].strip():
        index += 1
    if index < len(raw_lines):
        match = re.match(r"^([A-Za-z][A-Za-z ]*):\s*(.*)$", raw_lines[index])
        if match and match.group(1).strip().lower() in _FOUNTAIN_TITLE_KEYS:
            keep = False
            while index < len(raw_lines) and raw_lines[index].strip():
                line = raw_lines[index]
                entry = re.match(r"^([A-Za-z][A-Za-z ]*):\s*(.*)$", line)
                if entry and not line[:1].isspace():
                    keep = entry.group(1).strip().lower() in _FOUNTAIN_KEEP_KEYS
                    if keep and entry.group(2).strip():
                        head.append(_fountain_clean(entry.group(2).strip()))
                elif keep and line[:1].isspace():
                    head.append(_fountain_clean(line.strip()))
                index += 1
    lines: list[str] = []
    for raw in raw_lines[index:]:
        line = raw.strip()
        if not line:
            lines.append("")
            continue
        if re.fullmatch(r"={3,}", line) or line.startswith("#"):
            continue
        if line.startswith("="):
            continue
        if line.startswith(".") and len(line) > 1 and not line[1].isspace():
            line = line[1:]
            line = re.sub(r"\s*#[^#]*#\s*$", "", line)
        elif _FOUNTAIN_SCENE_RE.match(line) or _FOUNTAIN_CN_SCENE_RE.match(line):
            line = re.sub(r"\s*#[^#]*#\s*$", "", line)
        elif line.startswith(">"):
            line = line[1:].strip()
            if line.endswith("<"):
                line = line[:-1].strip()
        elif line.startswith("~"):
            line = line[1:].strip()
        elif line.startswith("!"):
            line = line[1:].strip()
        elif line.startswith("@"):
            line = line[1:].strip().removesuffix("^").strip()
        elif line.endswith("^"):
            line = line[:-1].strip()
        line = _fountain_clean(line)
        if line:
            lines.append(line)
    if not any(line.strip() for line in lines):
        return []
    return _screenplay_finish(head + ([""] if head else []) + lines)


_FDX_SKIP_TYPES = {"page break", "header", "footer"}
_FDX_NO_BLANK_TYPES = {"dialogue", "parenthetical", "lyrics"}


def _fdx_paragraph_text(paragraph: ElementTree.Element) -> str:
    """一个 FDX Paragraph → 纯文字（批注子树不进）。"""
    parts: list[str] = []

    def walk(node: ElementTree.Element) -> None:
        if _local_tag(node.tag) in ("ScriptNote", "TagData"):
            return
        if node.text:
            parts.append(node.text)
        for child in node:
            walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(paragraph)
    return "".join(parts).strip()


def _fdx_lines(data: bytes) -> list[str]:
    """Final Draft 字节 → 标题页+正文行。

    根元素不是 FinalDraft 的不冒充；正文只
    取 Content 的 Paragraph（双人对白
    DualDialogue 嵌套照进），标题页取
    TitlePage 的 Paragraph 行，页眉页脚/
    批注/标签数据不进。段界空行按类型补：
    对白/括号提示紧跟人物行，其余段前空一
    行。只有标题页没有正文回 []。带 ENTITY
    声明拒绝，编码声明 expat 不认识时回落
    网页解码单点（同 fb2 口径）。
    """
    if b"<!ENTITY" in data[:65536]:
        return []
    try:
        root = ElementTree.fromstring(data)
    except (ElementTree.ParseError, ValueError):
        text = _decode_html_doc(data)
        text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text, count=1)
        try:
            root = ElementTree.fromstring(text.encode("utf-8"))
        except (ElementTree.ParseError, ValueError):
            return []
    if _local_tag(root.tag) != "FinalDraft":
        return []
    head: list[str] = []
    body: list[str] = []
    for section in root:
        tag = _local_tag(section.tag)
        if tag == "TitlePage":
            for element in section.iter():
                if _local_tag(element.tag) == "Paragraph":
                    line = _fdx_paragraph_text(element)
                    if line:
                        head.append(line)
        elif tag == "Content":
            for element in section.iter():
                if _local_tag(element.tag) != "Paragraph":
                    continue
                kind = (element.get("Type") or "").strip().lower()
                if kind in _FDX_SKIP_TYPES:
                    continue
                line = _fdx_paragraph_text(element)
                if not line:
                    continue
                if body and kind not in _FDX_NO_BLANK_TYPES:
                    body.append("")
                body.append(line)
    if not body:
        return []
    return _screenplay_finish(head + ([""] if head else []) + body)


def _expand_screenplay(document: Path) -> list[tuple[str, str]]:
    """展开一个剧本 → [(text, URL)]。

    与标记文本同缓存/封顶口径（ADR-887）：
    标题/场景/动作/人物/对白抽成单个纯文本
    .txt 进 typetype-import-screenplay 缓
    存，注释/批注/页眉页脚不进正文。Fountain
    编码走 decode_local_text 本地文本单点。
    坏文件/无正文/超 64MiB 回 []，调用方按
    空包承接。
    """
    suffix = document.suffix.lower()
    if suffix not in SCREENPLAY_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-screenplay")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    if suffix == ".fdx":
        lines = _fdx_lines(data)
    else:
        try:
            lines = _fountain_lines(decode_local_text(data))
        except UnicodeDecodeError:
            return []
    return _finish_text_extract(document, cache, "剧本", lines)


# ADR-895：MIDI 卡拉OK (.mid/.midi/.kar)
# 抽歌词。轨数/事件/行数/抽出文字封顶与
# 剧本同口径; 副歌重复是原文, 不去重。
_MAX_MIDI_TRACKS = 256
_MAX_MIDI_EVENTS = 1_000_000
_MAX_MIDI_LINES = 100_000
_MAX_MIDI_TEXT_CHARS = 16_000_000


def _midi_finish(lines: list[str]) -> list[str]:
    """MIDI 抽出行收口: 折叠空行、封顶、去首尾空。"""
    out: list[str] = []
    total = 0
    for line in lines:
        line = line.rstrip()
        if not line.strip():
            if out and out[-1]:
                out.append("")
            continue
        total += len(line) + 1
        if total > _MAX_MIDI_TEXT_CHARS or len(out) >= _MAX_MIDI_LINES:
            break
        out.append(line)
    while out and not out[-1]:
        out.pop()
    if not any(line.strip() for line in out):
        return []
    return out


def _midi_vlq(data: bytes, pos: int, end: int) -> tuple[int, int] | None:
    """SMF 变长量 (至多 4 字节) -> (值, 新位置), 坏形回 None。"""
    value = 0
    for _ in range(4):
        if pos >= end:
            return None
        byte = data[pos]
        pos += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, pos
    return None


def _midi_decode(raw: bytes) -> str:
    """歌词事件字节 -> 文字 (逐事件解码)。

    编码走 decode_local_text 本地文本单点
    (UTF-8 -> gb18030, 中文 KAR 常见 GBK);
    两者都失败回落 latin-1 保字形不丢整行。
    逐事件解码而非拼字节后解: GBK 尾字节可
    为反斜杠, 拼字节再切换段标记会切坏汉字。
    """
    try:
        return decode_local_text(raw).replace(chr(0), "")
    except UnicodeDecodeError:
        return raw.decode("latin-1").replace(chr(0), "")


def _midi_track_texts(
    data: bytes, start: int, end: int, budget: list[int]
) -> list[tuple[int, int, bytes]]:
    """一轨 -> [(tick, meta 类型, 原始字节)] (只收文本/歌词)。

    有界手写 SMF 事件解析: delta 变长量、
    running status、通道消息按类跳数据字节
    (C/D 类 1 字节、其余 2 字节)、SysEx 与
    其余 meta 按长度跳过。坏形 (变长量超 4
    字节、截断、无 running status 的数据字
    节、SMF 不该出现的系统消息) 停本轨,
    已收歌词保留不丢。事件预算全文件共享。
    """
    found: list[tuple[int, int, bytes]] = []
    pos = start
    tick = 0
    running: int | None = None
    while pos < end:
        if budget[0] <= 0:
            break
        budget[0] -= 1
        delta = _midi_vlq(data, pos, end)
        if delta is None:
            break
        tick += delta[0]
        pos = delta[1]
        if pos >= end:
            break
        byte = data[pos]
        if byte & 0x80:
            status = byte
            pos += 1
            running = status if status < 0xF0 else None
        elif running is not None:
            status = running
        else:
            break
        if status == 0xFF:
            if pos >= end:
                break
            meta_type = data[pos]
            pos += 1
            length = _midi_vlq(data, pos, end)
            if length is None or pos + length[0] > end:
                break
            pos = length[1]
            payload = data[pos : pos + length[0]]
            pos += length[0]
            if meta_type in (0x01, 0x05):
                found.append((tick, meta_type, payload))
            elif meta_type == 0x2F:
                break
        elif status in (0xF0, 0xF7):
            length = _midi_vlq(data, pos, end)
            if length is None:
                break
            pos = length[1] + length[0]
            if pos > end:
                break
        elif 0x80 <= status <= 0xEF:
            pos += 1 if status >> 4 in (0xC, 0xD) else 2
            if pos > end:
                break
        else:
            break
    return found


def _midi_lines(data: bytes) -> list[str]:
    """SMF 字节 -> 标题+歌词行。

    头不是 MThd / format 不在 0/1/2 不冒充。
    歌词事件 (meta 0x05) 优先; 全无才回落
    KAR 文本事件 (meta 0x01), 其中 @ 头跳
    过、@T 作标题行。版权/轨名/乐器名/段落
    标记 meta 不进。音节逐事件拼接: 斜杠换
    行、反斜杠换段 (空一行)、事件内换行同
    换行; 音节尾连字符是拼接标记剥掉。多
    轨按 tick 合并 (对唱两轨同序), format
    2 各轨是独立歌曲按轨序。只有标题/头没
    有歌词回 [] (纯乐器 MIDI 不冒充)。
    """
    if len(data) < 14 or data[:4] != b"MThd":
        return []
    header_len = int.from_bytes(data[4:8], "big")
    if header_len < 6:
        return []
    fmt = int.from_bytes(data[8:10], "big")
    if fmt not in (0, 1, 2):
        return []
    pos = 8 + header_len
    budget = [_MAX_MIDI_EVENTS]
    events: list[tuple[int, int, int, bytes]] = []
    tracks = 0
    chunks = 0
    while pos + 8 <= len(data) and chunks < 1024:
        chunks += 1
        chunk_type = data[pos : pos + 4]
        chunk_len = int.from_bytes(data[pos + 4 : pos + 8], "big")
        start = pos + 8
        end = min(start + chunk_len, len(data))
        if chunk_type == b"MTrk" and tracks < _MAX_MIDI_TRACKS:
            for tick, meta_type, payload in _midi_track_texts(data, start, end, budget):
                events.append((tracks, tick, meta_type, payload))
            tracks += 1
        pos = start + chunk_len
        if end >= len(data):
            break
    if fmt == 2:
        events.sort(key=lambda item: (item[0], item[1]))
    else:
        events.sort(key=lambda item: (item[1], item[0]))
    lyrics = [payload for _t, _tick, kind, payload in events if kind == 0x05]
    title = ""
    if any(_midi_decode(payload).strip(" /" + chr(92)) for payload in lyrics):
        fragments = [_midi_decode(payload) for payload in lyrics]
    else:
        fragments = []
        for _t, _tick, kind, payload in events:
            if kind != 0x01:
                continue
            text = _midi_decode(payload)
            stripped = text.strip()
            if stripped.startswith("@") and len(stripped) > 1:
                if stripped[1] in "Tt" and not title:
                    title = stripped[2:].strip()
                continue
            fragments.append(text)
    lines: list[str] = []
    current = ""
    for fragment in fragments:
        for ch in fragment:
            if ch == "/":
                lines.append(current)
                current = ""
            elif ch == chr(92):
                lines.append(current)
                lines.append("")
                current = ""
            elif ch in chr(13) + chr(10):
                if current:
                    lines.append(current)
                    current = ""
            else:
                if current.endswith("-") and not ch.isspace():
                    current = current[:-1]
                current += ch
    lines.append(current)
    body = _midi_finish(lines)
    if not body:
        return []
    head = [title] if title and title != body[0] else []
    return _midi_finish(head + ([""] if head else []) + body)


def _expand_midi(document: Path) -> list[tuple[str, str]]:
    """展开一个 MIDI -> [(text, URL)]。

    与剧本同缓存/封顶口径 (ADR-895): 歌词
    抽成单个纯文本 .txt 进
    typetype-import-midi 缓存, 乐器轨/版权/
    轨名不进正文。坏文件/无歌词/超 64MiB
    回 [], 调用方按空包承接。
    """
    if document.suffix.lower() not in MIDI_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-midi")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    return _finish_text_extract(document, cache, "歌词", _midi_lines(data))


# ADR-896：OFD 版式文档 (.ofd) 抽标题/作者
# 与逐页正文。页数/片段/行数/抽出文字封顶与
# PDF/剧本同口径；重复行（页眉页脚）是原文，
# 不做逐行去重。
_MAX_OFD_DOCS = 20
_MAX_OFD_PAGES = 2000
_MAX_OFD_FRAGMENTS = 1_000_000
_MAX_OFD_LINES = 100_000
_MAX_OFD_TEXT_CHARS = 16_000_000


def _ofd_finish(lines: list[str]) -> list[str]:
    """OFD 抽出行收口：折叠空行、封顶、去首尾空。"""
    out: list[str] = []
    total = 0
    for line in lines:
        line = line.rstrip()
        if not line.strip():
            if out and out[-1]:
                out.append("")
            continue
        total += len(line) + 1
        if total > _MAX_OFD_TEXT_CHARS or len(out) >= _MAX_OFD_LINES:
            break
        out.append(line)
    while out and not out[-1]:
        out.pop()
    if not any(line.strip() for line in out):
        return []
    return out


def _ofd_xml(
    bundle: zipfile.ZipFile, name: str, budget: list[int]
) -> ElementTree.Element | None:
    """读包内一份 XML（合计预算封顶），失败回 None。

    带 ENTITY 声明拒绝（防实体膨胀，同 fb2 口
    径）；编码声明 expat 不认识（如 gbk）时回
    落网页解码单点按声明解。
    """
    if budget[0] <= 0:
        return None
    data = _epub_member_bytes(bundle, name, min(budget[0], _MAX_ZIP_MEMBER_BYTES))
    if data is None:
        return None
    budget[0] -= len(data)
    if b"<!ENTITY" in data[:65536]:
        return None
    try:
        return ElementTree.fromstring(data)
    except (ElementTree.ParseError, ValueError):
        text = _decode_html_doc(data)
        text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text, count=1)
        try:
            return ElementTree.fromstring(text.encode("utf-8"))
        except (ElementTree.ParseError, ValueError):
            return None


def _ofd_member_path(base_dir: str, loc: str) -> str:
    """OFD 内部引用 → 包内成员名，不合口径回空串。

    DocRoot 相对包根、Page BaseLoc 相对
    Document.xml 所在目录；前导斜杠按包根解。
    ``..`` 越出包根、盘符形、空引用一律拒绝，
    百分号编码还原、片段剥掉。
    """
    loc = unquote((loc or "").strip()).split("#", 1)[0].replace(chr(92), "/")
    if not loc or re.match(r"^[A-Za-z]:", loc):
        return ""
    if loc.startswith("/"):
        joined = loc.lstrip("/")
    elif base_dir:
        joined = posixpath.join(base_dir, loc)
    else:
        joined = loc
    normalized = posixpath.normpath(joined)
    if normalized in (".", "") or normalized.startswith("../"):
        return ""
    return normalized


def _ofd_floats(value: str | None) -> list[float]:
    """空格分隔浮点属性 → 有限浮点列表（坏值丢弃）。"""
    out: list[float] = []
    for part in (value or "").split():
        try:
            number = float(part)
        except ValueError:
            continue
        if number == number and abs(number) != float("inf"):
            out.append(number)
    return out


def _ofd_text_code_text(code: ElementTree.Element) -> str:
    """一个 TextCode → 纯文字（CGTransform 字形表不进）。"""
    parts = [code.text or ""]
    for child in code:
        if child.tail:
            parts.append(child.tail)
    text = "".join(parts)
    return "".join(
        ch if ch not in chr(13) + chr(10) + chr(9) else " "
        for ch in text
        if ch.isprintable() or ch == " "
    ).strip()


def _ofd_page_lines(root: ElementTree.Element, budget: list[int]) -> list[str]:
    """一页 Content → 按版面位置排好的文字行。

    TextObject 的 Boundary 给位置、TextCode 给
    文字（X/Y 是相对 Boundary 原点的偏移）；
    片段按 y 再 x 排序，同行（y 差在半个行高
    内）按 x 拼行：大间隔（表格列）以制表符
    连、词间间隔补空格、中文片段直接相连。
    段距明显大于本页行距中位数的补空行。隐藏
    图层/对象（Visible=false、Alpha=0）不进；
    模板页不在 Pages 里、批注与附件不在页
    Content 里，天然不进。CTM 变换不参与排
    序（旋转文字按 Boundary 位置排）。
    """
    fragments: list[tuple[float, float, float, float, int, str]] = []
    order = 0
    stack: list[tuple[ElementTree.Element, bool]] = [(root, True)]
    while stack:
        node, visible = stack.pop()
        tag = _local_tag(node.tag)
        if visible and (
            (node.get("Visible") or "").strip().lower() == "false"
            or (node.get("Alpha") or "").strip() in ("0", "0.0")
        ):
            visible = False
        if visible and tag == "TextObject":
            boundary = _ofd_floats(node.get("Boundary"))
            bx, by = (boundary + [0.0, 0.0])[:2]
            bw = boundary[2] if len(boundary) > 2 else 0.0
            bh = boundary[3] if len(boundary) > 3 else 0.0
            size = _ofd_floats(node.get("Size"))
            height = bh or (size[0] if size else 4.0)
            codes = [child for child in node if _local_tag(child.tag) == "TextCode"]
            for code in codes:
                if budget[0] <= 0:
                    break
                budget[0] -= 1
                text = _ofd_text_code_text(code)
                if not text:
                    continue
                cx = _ofd_floats(code.get("X"))
                cy = _ofd_floats(code.get("Y"))
                width = bw if len(codes) == 1 else 0.0
                fragments.append(
                    (
                        by + (cy[0] if cy else 0.0),
                        bx + (cx[0] if cx else 0.0),
                        width,
                        height,
                        order,
                        text,
                    )
                )
                order += 1
            continue
        for child in reversed(list(node)):
            stack.append((child, visible))
    if not fragments:
        return []
    fragments.sort(key=lambda item: (item[0], item[1], item[4]))
    grouped: list[list] = []
    for frag in fragments:
        y, _x, _w, height, _order, _text = frag
        if grouped:
            line_y, line_h, _items = grouped[-1]
            if y - line_y <= 0.5 * max(line_h, height):
                grouped[-1][1] = max(line_h, height)
                grouped[-1][2].append(frag)
                continue
        grouped.append([y, height, [frag]])
    pitches = sorted(
        grouped[index + 1][0] - grouped[index][0]
        for index in range(len(grouped) - 1)
        if grouped[index + 1][0] > grouped[index][0]
    )
    median_pitch = pitches[len(pitches) // 2] if pitches else 0.0
    lines: list[str] = []
    previous_y: float | None = None
    for line_y, _line_h, items in grouped:
        items.sort(key=lambda item: (item[1], item[4]))
        text = ""
        previous: tuple | None = None
        for item in items:
            _y, x, _w, height, _order, fragment = item
            if previous is not None and text:
                gap = x - (previous[1] + previous[2])
                if gap > 8.0:
                    text += chr(9)
                elif (
                    gap > max(0.8, 0.3 * height)
                    and text[-1].isascii()
                    and text[-1].isalnum()
                    and fragment[0].isascii()
                    and fragment[0].isalnum()
                ):
                    text += " "
            text += fragment
            previous = item
        if (
            previous_y is not None
            and median_pitch > 0
            and line_y - previous_y > 1.6 * median_pitch
        ):
            lines.append("")
        lines.append(text)
        previous_y = line_y
    return lines


def _ofd_lines(bundle: zipfile.ZipFile) -> list[str]:
    """一份 OFD 包 → 标题/作者+逐页正文行。

    入口只认包根 OFD.xml（根元素 OFD、DocBody
    的 DocRoot 指 Document.xml）；改扩展名的
    普通 zip、无 OFD.xml 不冒充。DocInfo 只取
    Title/Author 作首行（与正文首行重复去重），
    其余元数据/大纲/签名/附件不进。页序按
    Document.xml 的 Pages 序，页间空一行；多
    DocBody 按序拼接。只有标题没有正文回 []
    （同只有书名的电子书）。
    """
    budget = [_MAX_ZIP_TOTAL_BYTES]
    entry = _ofd_xml(bundle, "OFD.xml", budget)
    if entry is None or _local_tag(entry.tag) != "OFD":
        return []
    bodies = [child for child in entry if _local_tag(child.tag) == "DocBody"][
        :_MAX_OFD_DOCS
    ]
    if not bodies:
        return []
    fragment_budget = [_MAX_OFD_FRAGMENTS]
    page_budget = [_MAX_OFD_PAGES]
    all_lines: list[str] = []
    for body in bodies:
        title = ""
        author = ""
        doc_root_loc = ""
        for child in body:
            tag = _local_tag(child.tag)
            if tag == "DocInfo":
                for field in child:
                    field_tag = _local_tag(field.tag)
                    value = "".join(field.itertext()).strip()
                    if field_tag == "Title" and not title:
                        title = value
                    elif field_tag == "Author" and not author:
                        author = value
            elif tag == "DocRoot":
                doc_root_loc = "".join(child.itertext()).strip()
        document_name = _ofd_member_path("", doc_root_loc)
        if not document_name:
            continue
        document = _ofd_xml(bundle, document_name, budget)
        if document is None or _local_tag(document.tag) != "Document":
            continue
        base_dir = posixpath.dirname(document_name)
        page_locs: list[str] = []
        for child in document:
            if _local_tag(child.tag) != "Pages":
                continue
            for page in child:
                if _local_tag(page.tag) == "Page":
                    loc = _ofd_member_path(base_dir, page.get("BaseLoc") or "")
                    if loc:
                        page_locs.append(loc)
        doc_lines: list[str] = []
        for loc in page_locs:
            if page_budget[0] <= 0:
                break
            page_budget[0] -= 1
            page_root = _ofd_xml(bundle, loc, budget)
            if page_root is None or _local_tag(page_root.tag) != "Page":
                continue
            page_lines = _ofd_page_lines(page_root, fragment_budget)
            if page_lines:
                if doc_lines:
                    doc_lines.append("")
                doc_lines.extend(page_lines)
        if not doc_lines:
            continue
        head = [value for value in (title, author) if value and value != doc_lines[0]]
        if all_lines:
            all_lines.append("")
        all_lines.extend(head + ([""] if head else []) + doc_lines)
    return _ofd_finish(all_lines)


def _expand_ofd(document: Path) -> list[tuple[str, str]]:
    """展开一个 OFD → [(text, URL)]。

    与办公文档同缓存/封顶口径（ADR-896）：
    标题/作者+逐页正文抽成单个纯文本 .txt 进
    typetype-import-ofd 缓存，模板/批注/附件/
    签名不进正文。坏包/无正文/加密回 []，调
    用方按空包承接。
    """
    if document.suffix.lower() not in OFD_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-ofd")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        return []
    with bundle:
        lines = _ofd_lines(bundle)
    return _finish_text_extract(document, cache, "文档", lines)


# ADR-897：MOBI 电子书（.mobi/.azw/.azw3/
# .prc）抽书名/作者与正文。PalmDB 记录表 +
# PalmDOC 头 + MOBI 头/EXTH 元数据，正文记
# 录逐条 PalmDOC 解压拼回 HTML 复用网页抽
# 取器。记录/行数/抽出文字封顶与电子书同
# 口径；重复行是原文，不做逐行去重。
_MAX_MOBI_RECORDS = 100_000
_MAX_MOBI_TEXT_RECORDS = 20_000
_MAX_MOBI_TEXT_BYTES = 64 * 1024 * 1024
_MAX_MOBI_LINES = 100_000
_MAX_MOBI_TEXT_CHARS = 16_000_000
_MOBI_PAGEBREAK_RE = re.compile(r"<\s*mbp:pagebreak\b[^>]*>", re.IGNORECASE)


def _mobi_u16(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 2], "big")


def _mobi_u32(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 4], "big")


def _palmdoc_decompress(data: bytes, cap: int) -> bytes:
    """一条 PalmDOC 压缩记录 → 原文字节（有界）。

    字节分四类：1–8 后跟同数直抄字节、0 与
    9–0x7F 直抄、0xC0 起是空格加异或 0x80
    的字符、0x80–0xBF 与下一字节拼回指距
    离（11 位）与长度（3 位加 3）。坏回指
    （距离为 0 或越过已输出）停在本条、已
    解出的前缀保留，坏一条不拖垮整本书。
    """
    out = bytearray()
    index = 0
    while index < len(data) and len(out) < cap:
        byte = data[index]
        index += 1
        if 1 <= byte <= 8:
            out += data[index : index + byte]
            index += byte
        elif byte <= 0x7F:
            out.append(byte)
        elif byte >= 0xC0:
            out.append(0x20)
            out.append(byte ^ 0x80)
        elif index < len(data):
            pair = (byte << 8) | data[index]
            index += 1
            distance = (pair >> 3) & 0x7FF
            length = (pair & 0x7) + 3
            if distance == 0 or distance > len(out):
                break
            for _ in range(length):
                out.append(out[-distance])
        else:
            break
    return bytes(out[:cap])


def _mobi_trailing_size(data: bytes, flags: int) -> int:
    """正文记录去掉尾部附加条目后的有效长度。

    MOBI 头 extraDataFlags：低位表示末尾有
    多字节字符重叠计数（末字节低 2 位加 1
    字节），其余每置一位对应一条附加条目，
    条目长是记录尾部的变长整数（从尾往前
    读、每字节低 7 位、高位置位为起始字节，
    值含变长整数自身）。算不合口径回原长，
    宁可多几字节尾巴不误删正文。
    """
    size = len(data)
    test_flags = flags >> 1
    while test_flags:
        if test_flags & 1:
            value = 0
            shift = 0
            pos = size - 1
            while pos >= 0 and shift < 28:
                byte = data[pos]
                value |= (byte & 0x7F) << shift
                shift += 7
                pos -= 1
                if byte & 0x80:
                    break
            if value == 0 or value > size:
                return len(data)
            size -= value
        test_flags >>= 1
    if flags & 1:
        if size == 0:
            return len(data)
        overlap = (data[size - 1] & 0x3) + 1
        if overlap > size:
            return len(data)
        size -= overlap
    return size


def _mobi_decode(raw: bytes, encoding: int) -> str:
    """正文字节 → 文本：按 MOBI 头编码字段。

    65001 是 UTF-8、1252 是西欧单字节；其
    余（含 0）回落本地文本单点（BOM/UTF-8/
    GB18030），中文旧书常见 GBK 正文。
    """
    if encoding == 65001:
        return raw.decode("utf-8", errors="replace")
    if encoding == 1252:
        return raw.decode("cp1252", errors="replace")
    try:
        return decode_local_text(raw)
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace")


def _mobi_metadata(record0: bytes, encoding: int) -> tuple[str, str, int]:
    """记录 0 → (书名, 作者, extraDataFlags)。

    书名优先 EXTH 503（更新后书名）、次 MOBI
    头 full name；作者取 EXTH 100（多位以
    顿号连）。EXTH 只在 MOBI 头标志置位且
    紧跟 MOBI 头时认，条目逐条有界校验，
    坏条目停在该条、已收的保留。其余 EXTH
    （出版者/简介/ASIN 等）不进正文。
    """
    header_len = _mobi_u32(record0, 20)
    title = ""
    authors: list[str] = []
    name_offset = _mobi_u32(record0, 84)
    name_length = _mobi_u32(record0, 88)
    if 0 < name_length <= 4096 and name_offset + name_length <= len(record0):
        title = _mobi_decode(
            record0[name_offset : name_offset + name_length], encoding
        ).strip("\x00 \t\r\n")
    flags = 0
    if header_len >= 0xE4 and len(record0) >= 0xF4:
        flags = _mobi_u16(record0, 0xF2)
    exth_flags = _mobi_u32(record0, 128) if len(record0) >= 132 else 0
    start = 16 + header_len
    if exth_flags & 0x40 and record0[start : start + 4] == b"EXTH":
        if start + 12 <= len(record0):
            total = _mobi_u32(record0, start + 4)
            count = min(_mobi_u32(record0, start + 8), 10_000)
            end = min(start + total, len(record0))
            pos = start + 12
            for _ in range(count):
                if pos + 8 > end:
                    break
                kind = _mobi_u32(record0, pos)
                length = _mobi_u32(record0, pos + 4)
                if length < 8 or pos + length > end:
                    break
                value = _mobi_decode(record0[pos + 8 : pos + length], encoding).strip(
                    "\x00 \t\r\n"
                )
                if kind == 503 and value:
                    title = value
                elif kind == 100 and value and value not in authors:
                    authors.append(value)
                pos += length
    return title, "、".join(authors), flags


def _mobi_lines(data: bytes) -> list[str]:
    """一份 MOBI/PalmDOC 电子书 → 书名/作者+正文行。

    入口只认 PalmDB 头的类型/创建者：BOOK/
    MOBI（.mobi/.azw/.azw3 与 Mobipocket
    .prc）与 TEXt/REAd（纯文本 PalmDOC
    .prc，正文不是 HTML）；改扩展名的普通
    文件不冒充。加密（DRM）与 HUFF/CDIC
    压缩无 stdlib 口径回 []，不做破解。正
    文记录按 PalmDOC 头的记录数逐条解压
    （无压缩形直抄），拼齐后按声明正文长
    截断；图片/字体/索引记录在正文记录之
    后，不进。坏记录跳过、其余照进。只有
    书名没有正文回 []（同只有书名的电子
    书）。
    """
    if len(data) < 78:
        return []
    signature = data[60:68]
    if signature not in (b"BOOKMOBI", b"TEXtREAd"):
        return []
    record_total = _mobi_u16(data, 76)
    if not 2 <= record_total <= _MAX_MOBI_RECORDS:
        return []
    table_end = 78 + 8 * record_total
    if table_end + 2 > len(data):
        return []
    offsets = [_mobi_u32(data, 78 + 8 * index) for index in range(record_total)]
    if offsets[0] < table_end or offsets[0] >= len(data):
        return []
    if any(offsets[index] > offsets[index + 1] for index in range(record_total - 1)):
        return []
    bounds = [*offsets, len(data)]
    record0 = data[bounds[0] : bounds[1]]
    if len(record0) < 16:
        return []
    compression = _mobi_u16(record0, 0)
    text_length = _mobi_u32(record0, 4)
    text_records = _mobi_u16(record0, 8)
    encryption = _mobi_u16(record0, 12)
    if encryption != 0 or compression not in (1, 2):
        return []
    if text_length == 0 or text_length > _MAX_MOBI_TEXT_BYTES:
        return []
    if not 1 <= text_records <= _MAX_MOBI_TEXT_RECORDS:
        return []
    text_records = min(text_records, record_total - 1)
    title = ""
    author = ""
    encoding = 0
    extra_flags = 0
    if signature == b"BOOKMOBI":
        if len(record0) < 132 or record0[16:20] != b"MOBI":
            return []
        encoding = _mobi_u32(record0, 28)
        title, author, extra_flags = _mobi_metadata(record0, encoding)
    chunks: list[bytes] = []
    collected = 0
    for index in range(1, text_records + 1):
        raw = data[bounds[index] : bounds[index + 1]]
        if extra_flags:
            raw = raw[: _mobi_trailing_size(raw, extra_flags)]
        remaining = text_length - collected
        if remaining <= 0:
            break
        if compression == 2:
            chunk = _palmdoc_decompress(raw, remaining)
        else:
            chunk = raw[:remaining]
        chunks.append(chunk)
        collected += len(chunk)
    if collected == 0:
        return []
    text = _mobi_decode(b"".join(chunks)[:text_length], encoding)
    if signature == b"TEXtREAd":
        lines = [line.rstrip() for line in text.splitlines()]
    else:
        extractor = _XhtmlTextExtractor()
        try:
            extractor.feed(_MOBI_PAGEBREAK_RE.sub("<hr/>", text))
            extractor.close()
        except Exception:  # noqa: BLE001 - 畸形正文不拖垮导入
            return []
        _heading, body = extractor.result()
        lines = body.split("\n") if body else []
    lines = [line for line in lines if line.strip()]
    if not lines:
        return []
    head = [value for value in (title, author) if value and value != lines[0]]
    out: list[str] = []
    total = 0
    for line in head + ([""] if head else []) + lines:
        total += len(line) + 1
        if total > _MAX_MOBI_TEXT_CHARS or len(out) >= _MAX_MOBI_LINES:
            break
        out.append(line)
    return out


def _expand_mobi(document: Path) -> list[tuple[str, str]]:
    """展开一个 MOBI 电子书 → [(text, URL)]。

    与 epub 同缓存/封顶口径（ADR-897）：书
    名/作者+正文抽成单个纯文本 .txt 进
    typetype-import-mobi 缓存，图片/索引/
    DRM 密钥记录不进正文。坏文件/加密/无
    正文回 []，调用方按空包承接。
    """
    if document.suffix.lower() not in MOBI_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-mobi")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    return _finish_text_extract(document, cache, "电子书", _mobi_lines(data))


# ---- XLIFF/TMX 翻译文件展开（ADR-900） ----

# entered 是同步判定：条目数与抽出文字量
# 封顶（同 gettext 条目口径，超限只取前
# 部）。
_MAX_XLIFF_ENTRIES = 100_000
_MAX_XLIFF_TEXT_CHARS = 16_000_000

# 行内代码标签：装的是原生格式代码/占位
# 符、不是句子文字，整段跳过（tail 照
# 进）。XLIFF 1.2 的 x/bx/ex/ph/it、2.0
# 的 ph/sc/ec/cp、TMX 的 bpt/ept/ph/it
# 同此；g/mrk/pc/hi/sub 是包文字的容器，
# 里面的文字照进。
_XLIFF_CODE_TAGS = frozenset(
    {"x", "bx", "ex", "ph", "it", "sc", "ec", "cp", "bpt", "ept"}
)


def _xliff_inline_text(element: ElementTree.Element) -> str:
    """句内行内文本（迭代收集，防深嵌套爆栈）。

    代码/占位标签整段跳过，容器标签的文字
    照进；排版空白折叠成单个空格（同 FB2
    行内口径）。
    """
    parts: list[str] = []
    stack: list[tuple[ElementTree.Element, bool]] = [(element, False)]
    while stack:
        node, exiting = stack.pop()
        if exiting:
            if node is not element and node.tail:
                parts.append(node.tail)
            continue
        if node is not element and _local_tag(node.tag) in _XLIFF_CODE_TAGS:
            stack.append((node, True))
            continue
        if node.text:
            parts.append(node.text)
        stack.append((node, True))
        stack.extend((child, False) for child in reversed(list(node)))
    return " ".join("".join(parts).split())


def _xliff_unit_candidates(unit: ElementTree.Element) -> list[str]:
    """一个翻译单元 → 原文/译文候选句（文件序）。

    XLIFF 1.2 trans-unit 与 2.0 segment 只
    取直接子项 source/target：alt-trans 备
    选译文、note/context-group 注释不进，
    无 source 时 seg-source 分段原文顶上。
    TMX tu 取每个 tuv 的直接子项 seg（多语
    言轨逐条进），prop/note 不进。
    """
    tag = _local_tag(unit.tag)
    if tag == "tu":
        candidates = []
        for tuv in unit:
            if _local_tag(tuv.tag) != "tuv":
                continue
            for child in tuv:
                if _local_tag(child.tag) == "seg":
                    candidates.append(_xliff_inline_text(child))
                    break
        return candidates
    source = ""
    segmented = ""
    target = ""
    for child in unit:
        child_tag = _local_tag(child.tag)
        if child_tag == "source" and not source:
            source = _xliff_inline_text(child)
        elif child_tag == "seg-source" and not segmented:
            segmented = _xliff_inline_text(child)
        elif child_tag == "target" and not target:
            target = _xliff_inline_text(child)
    return [source or segmented, target]


def _xliff_lines(data: bytes, *, tmx: bool) -> list[str]:
    """一份 XLIFF/TMX 字节 → 原文/译文行。

    根元素与后缀对不上不冒充（.xliff 认
    xliff 根、.tmx 认 tmx 根，改扩展名的
    XML 回 []）。只抽 trans-unit/segment/
    tu 的原文与译文句对：文件头工具信息、
    注释、上下文、备选译文、属性不进；未
    译（target 空）只进原文，原文与译文相
    同或全文重复的句子逐行去重保首现（同
    gettext 口径）。带 ENTITY 声明的拒绝
    防实体膨胀，编码声明 expat 不认识（如
    gbk）时回落网页解码单点按声明解、剥
    XML 声明再解析（同 FB2 口径）。
    """
    if b"<!ENTITY" in data[:65536]:
        return []
    try:
        root = ElementTree.fromstring(data)
    except (ElementTree.ParseError, ValueError):
        text = _decode_html_doc(data)
        text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text, count=1)
        try:
            root = ElementTree.fromstring(text.encode("utf-8"))
        except (ElementTree.ParseError, ValueError):
            return []
    if _local_tag(root.tag) != ("tmx" if tmx else "xliff"):
        return []
    unit_tags = {"tu"} if tmx else {"trans-unit", "segment"}
    lines: list[str] = []
    seen: set[str] = set()
    total_chars = 0
    units = 0
    for element in root.iter():
        if _local_tag(element.tag) not in unit_tags:
            continue
        units += 1
        if units > _MAX_XLIFF_ENTRIES:
            break
        for candidate in _xliff_unit_candidates(element):
            for piece in candidate.splitlines():
                cleaned = piece.strip()
                if not cleaned or cleaned in seen:
                    continue
                seen.add(cleaned)
                lines.append(cleaned)
                total_chars += len(cleaned) + 1
                if total_chars > _MAX_XLIFF_TEXT_CHARS:
                    return lines
    return lines


def _expand_xliff(document: Path) -> list[tuple[str, str]]:
    """展开一个 XLIFF/TMX 翻译文件 → [(text, URL)]。

    与 gettext 同缓存/封顶口径（ADR-900）：
    原文与译文句子抽成单个纯文本 .txt 进
    typetype-import-xliff 缓存，注释/上下
    文/文件头元数据不进正文。坏文件/无句
    子/超 64MiB 回 []，调用方按空包口径
    承接。
    """
    suffix = document.suffix.lower()
    if suffix not in XLIFF_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-xliff")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    return _finish_text_extract(
        document, cache, "翻译", _xliff_lines(data, tmx=suffix == ".tmx")
    )


# ---- RSS/Atom/RDF 订阅源展开（ADR-902） ----

# entered 是同步判定：条目数与抽出文字量
# 封顶（同 XLIFF 条目口径，超限只取前
# 部）。
_MAX_FEED_ENTRIES = 100_000
_MAX_FEED_TEXT_CHARS = 16_000_000

# 条目正文候选（优先序）：全文在前、摘要
# 在后——content:encoded / Atom content 在
# 场时 description/summary 只是摘录，不重
# 复进；全文为空（如 Atom content 只给
# src 外链）才回落摘要。subtitle 是
# iTunes 播客短简介，殿后。
_FEED_BODY_TAGS = ("encoded", "content", "description", "summary", "subtitle")

# 正文里像 HTML 的痕迹：description /
# content 常见 CDATA 包 HTML，纯文本里
# 的 "a < b" 不误判。
_FEED_HTML_HINT = re.compile(
    r"<(?:p|br|div|li|ul|ol|h[1-6]|blockquote|pre|table|a|span|strong|em|b|i)"
    r"(?:\s[^>]*)?/?>",
    re.IGNORECASE,
)


def _feed_child_lines(element: ElementTree.Element) -> list[str]:
    """一个标题/正文元素 → 纯文本行。

    三形同收：Atom type=xhtml 的真子元素
    按块级标签断行（script/style/隐藏元素
    整段跳过、tail 照进，迭代走防深嵌套爆
    栈）；CDATA/转义包的 HTML 片段复用网页
    抽取器；纯文本按原行。链接/日期/GUID
    等属性与兄弟元数据不在此列、不进。
    """
    if len(element):
        lines: list[str] = []
        current: list[str] = []

        def flush() -> None:
            collapsed = " ".join("".join(current).split())
            current.clear()
            if collapsed:
                lines.append(collapsed)

        stack: list[tuple[ElementTree.Element, bool]] = [(element, False)]
        while stack:
            node, exiting = stack.pop()
            tag = _local_tag(node.tag)
            if exiting:
                if tag in _EPUB_BLOCK_TAGS or tag == "br":
                    flush()
                if node is not element and node.tail:
                    current.append(node.tail)
                continue
            if node is not element:
                style = "".join(node.get("style", "").lower().split())
                hidden = (
                    "hidden" in node.attrib
                    or node.get("aria-hidden", "").lower() == "true"
                    or "display:none" in style
                    or "visibility:hidden" in style
                )
                if tag in _EPUB_SKIP_TAGS or hidden:
                    stack.append((node, True))
                    continue
            if tag in _EPUB_BLOCK_TAGS or tag == "br":
                flush()
            if node.text:
                current.append(node.text)
            stack.append((node, True))
            stack.extend((child, False) for child in reversed(list(node)))
        flush()
        return lines
    raw = element.text or ""
    type_attr = element.get("type", "").lower()
    if "html" in type_attr or _FEED_HTML_HINT.search(raw):
        return _html_fragment_lines(raw)
    return [line.strip() for line in raw.splitlines() if line.strip()]


def _feed_first_lines(parent: ElementTree.Element, tags: tuple[str, ...]) -> list[str]:
    """直接子项里按 tags 优先序取首个非空文字。"""
    for tag in tags:
        for child in parent:
            if _local_tag(child.tag) == tag:
                lines = _feed_child_lines(child)
                if lines:
                    return lines
    return []


def _feed_lines(data: bytes, suffix: str) -> list[str]:
    """一份 RSS/Atom/RDF 字节 → 标题与正文行。

    根元素与后缀对账不冒充：.atom 只认
    feed 根、.rdf 只认 RDF 根（RSS 1.0）、
    .rss 认 rss 根与 RDF 根（1.0 源常存
    .rss）。只抽频道/源标题与简介、条目
    标题与正文：链接、日期、GUID、作者、
    分类、附件（enclosure）不进；条目间
    空一行，重复段落保留不去重（同标记
    文本口径）。只有频道信息、条目只有
    链接的回 []。ENTITY 声明拒绝、GBK
    编码声明回落同大纲 XML 单点。
    """
    root = _parse_outline_xml(data)
    if root is None:
        return []
    root_tag = _local_tag(root.tag)
    expected = {
        ".atom": {"feed"},
        ".rdf": {"RDF"},
        ".rss": {"rss", "RDF"},
    }[suffix]
    if root_tag not in expected:
        return []
    if root_tag == "feed":
        header: ElementTree.Element | None = root
        entries = [c for c in root if _local_tag(c.tag) == "entry"]
    elif root_tag == "RDF":
        header = next((c for c in root if _local_tag(c.tag) == "channel"), None)
        entries = [c for c in root if _local_tag(c.tag) == "item"]
    else:
        header = next((c for c in root if _local_tag(c.tag) == "channel"), None)
        if header is None:
            return []
        entries = [c for c in header if _local_tag(c.tag) == "item"]
    blocks: list[list[str]] = []
    if header is not None:
        head_block = []
        title = " ".join(_feed_first_lines(header, ("title",)))
        if title:
            head_block.append(title)
        head_block.extend(
            _feed_first_lines(header, ("subtitle", "description", "tagline"))
        )
        if head_block:
            blocks.append(head_block)
    entry_blocks: list[list[str]] = []
    for entry in entries[:_MAX_FEED_ENTRIES]:
        block = []
        title = " ".join(_feed_first_lines(entry, ("title",)))
        if title:
            block.append(title)
        block.extend(_feed_first_lines(entry, _FEED_BODY_TAGS))
        if block:
            entry_blocks.append(block)
    if not entry_blocks:
        return []
    lines: list[str] = []
    total_chars = 0
    for block in blocks + entry_blocks:
        if lines:
            lines.append("")
            total_chars += 1
        for line in block:
            lines.append(line)
            total_chars += len(line) + 1
            if total_chars > _MAX_FEED_TEXT_CHARS:
                return lines
    return lines


def _expand_feed(document: Path) -> list[tuple[str, str]]:
    """展开一个 RSS/Atom/RDF 订阅源 → [(text, URL)]。

    与 XLIFF 同缓存/封顶口径（ADR-902）：
    标题与正文抽成单个纯文本 .txt 进
    typetype-import-feed 缓存，链接/日期/
    GUID/作者/分类/附件不进正文。坏文件/
    无条目文字/超 64MiB 回 []，调用方按
    空包口径承接。不联网抓取——只读本地
    文件（零服务器铁律）。
    """
    suffix = document.suffix.lower()
    if suffix not in FEED_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-feed")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    return _finish_text_extract(document, cache, "订阅源", _feed_lines(data, suffix))


# ---- .enex 笔记导出展开（ADR-903） ----

# entered 是同步判定：笔记数与抽出文字量
# 封顶（同订阅源条目口径，超限只取前
# 部）。附件 base64 随行使单文件常达数
# 十 MiB，64MiB 读封顶同其余展开类。
_MAX_ENEX_NOTES = 100_000
_MAX_ENEX_TEXT_CHARS = 16_000_000

# ENML 里不是正文的元素：en-crypt 是加密
# 块的密文（base64），en-media 是附件占
# 位（hash/alt 属性与回落文字都不进）。
# 进网页抽取器前整段剔除，尾巴文字照进。
_ENEX_DROP_RE = re.compile(
    r"<en-(?:crypt|media)\b[^>]*(?:/>|>.*?</en-(?:crypt|media)\s*>)",
    re.IGNORECASE | re.DOTALL,
)


def _enex_content_lines(content: ElementTree.Element) -> list[str]:
    """一篇笔记的 content 元素 → 正文行。

    标准形是 CDATA 包 ENML 文档（en-note 根
    + div/p/li 块），复用网页抽取器按块断
    行（script/style/隐藏跳过同网页口
    径）；个别工具把 en-note 写成真子元
    素，序列化后同路。纯文本 content 按
    原行，a < b 不误判 HTML。加密块密文
    与附件占位先剔（见 _ENEX_DROP_RE）。
    """
    if len(content):
        raw = (content.text or "") + "".join(
            ElementTree.tostring(child, encoding="unicode") for child in content
        )
    else:
        raw = content.text or ""
    raw = _ENEX_DROP_RE.sub("", raw)
    if "<en-note" in raw.lower() or _FEED_HTML_HINT.search(raw):
        return _html_fragment_lines(raw)
    return [line.strip() for line in raw.splitlines() if line.strip()]


def _enex_lines(data: bytes) -> list[str]:
    """一份 .enex 字节 → 笔记标题与正文行。

    根元素只认 en-export（改扩展名的 XML
    不冒充）；只抽每篇 note 的 title 与
    content 正文，笔记间空一行、重复段落
    保留不去重（同订阅源口径）。创建/更
    新时间、标签、作者、来源链接、提醒、
    附件（resource 的 base64 数据/文件名/
    类型）不进；只有附件/只有元数据的笔
    记不凑块，全文件无标题正文回 []。
    ENTITY 声明拒绝、GBK 编码声明回落同
    大纲 XML 单点（外部 DTD 声明不取）。
    """
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) != "en-export":
        return []
    blocks: list[list[str]] = []
    notes = 0
    for note in root:
        if _local_tag(note.tag) != "note":
            continue
        notes += 1
        if notes > _MAX_ENEX_NOTES:
            break
        title = ""
        body: list[str] = []
        for child in note:
            tag = _local_tag(child.tag)
            if tag == "title" and not title:
                title = " ".join("".join(child.itertext()).split())
            elif tag == "content":
                body.extend(_enex_content_lines(child))
        block = ([title] if title else []) + body
        if block:
            blocks.append(block)
    lines: list[str] = []
    total_chars = 0
    for block in blocks:
        if lines:
            lines.append("")
            total_chars += 1
        for line in block:
            lines.append(line)
            total_chars += len(line) + 1
            if total_chars > _MAX_ENEX_TEXT_CHARS:
                return lines
    return lines


def _expand_enex(document: Path) -> list[tuple[str, str]]:
    """展开一个 .enex 笔记导出 → [(text, URL)]。

    与订阅源同缓存/封顶口径（ADR-903）：
    笔记标题与正文抽成单个纯文本 .txt 进
    typetype-import-enex 缓存，时间/标签/
    作者/来源/附件不进正文。坏文件/无标
    题正文/超 64MiB 回 []，调用方按空包
    口径承接。只读本地文件，不联网。
    """
    if document.suffix.lower() not in ENEX_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-enex")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    return _finish_text_extract(document, cache, "笔记", _enex_lines(data))


# ---- .xps/.oxps 版式文档展开（ADR-904） ----

# entered 是同步判定：文档/页数/片段/行数
# 与抽出文字量封顶（同 OFD 口径，超限只取
# 前部）。
_MAX_XPS_DOCS = 20
_MAX_XPS_PAGES = 2000
_MAX_XPS_FRAGMENTS = 1_000_000
_MAX_XPS_LINES = 100_000
_MAX_XPS_TEXT_CHARS = 16_000_000


def _xps_finish(lines: list[str]) -> list[str]:
    """行列表按行数/字符封顶截断（同 OFD）。"""
    out: list[str] = []
    total = 0
    for line in lines:
        total += len(line) + 1
        if total > _MAX_XPS_TEXT_CHARS or len(out) >= _MAX_XPS_LINES:
            break
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out


def _xps_transform(value: str | None) -> tuple[float, float, float]:
    """RenderTransform 矩阵 → (平移 x, 平移 y, y 缩放)。

    只认 "a,b,c,d,tx,ty" 六数形（空格分隔同
    认）；旋转/斜切不参与排序（同 OFD CTM
    口径），坏值回恒等。
    """
    parts = _ofd_floats((value or "").replace(",", " "))
    if len(parts) != 6:
        return 0.0, 0.0, 1.0
    scale_y = parts[3] if parts[3] else 1.0
    return parts[4], parts[5], scale_y


def _xps_page_lines(root: ElementTree.Element, budget: list[int]) -> list[str]:
    """一页 FixedPage → 按版面位置排好的文字行。

    Glyphs 的 UnicodeString 给文字、OriginX/
    OriginY 给基线位置、FontRenderingEmSize
    给字号；片段按 y 再 x 排序，同行（y 差
    在半个字号内）按 x 拼行：大间隔（表格
    列）以制表符连、词间间隔补空格、中文
    片段直接相连。段距明显大于本页行距中
    位数的补空行。Canvas 的 RenderTransform
    平移累进子元素位置；Opacity=0 的子树不
    进。只有字形索引（Indices）没有
    UnicodeString 的 Glyphs 无文字可抽，跳
    过；图片/路径/字体部件不在页 XML 里，
    天然不进。
    """
    fragments: list[tuple[float, float, float, float, int, str]] = []
    order = 0
    stack: list[tuple[ElementTree.Element, bool, float, float, float]] = [
        (root, True, 0.0, 0.0, 1.0)
    ]
    while stack:
        node, visible, offset_x, offset_y, scale_y = stack.pop()
        if visible:
            opacity = _ofd_floats(node.get("Opacity"))
            if opacity and opacity[0] == 0:
                visible = False
        tag = _local_tag(node.tag)
        if visible and tag == "Glyphs":
            if budget[0] <= 0:
                break
            budget[0] -= 1
            text = "".join(
                ch if ch not in chr(13) + chr(10) + chr(9) else " "
                for ch in (node.get("UnicodeString") or "")
                if ch.isprintable() or ch == " "
            ).strip()
            if text:
                size = _ofd_floats(node.get("FontRenderingEmSize"))
                height = (size[0] if size else 12.0) * abs(scale_y) or 12.0
                origin_x = _ofd_floats(node.get("OriginX"))
                origin_y = _ofd_floats(node.get("OriginY"))
                width = height * sum(1.0 if ord(ch) > 0x2E7F else 0.5 for ch in text)
                fragments.append(
                    (
                        offset_y + (origin_y[0] if origin_y else 0.0) * scale_y,
                        offset_x + (origin_x[0] if origin_x else 0.0),
                        width,
                        height,
                        order,
                        text,
                    )
                )
                order += 1
            continue
        move_x, move_y, child_scale = _xps_transform(node.get("RenderTransform"))
        for child in reversed(list(node)):
            stack.append(
                (
                    child,
                    visible,
                    offset_x + move_x,
                    offset_y + move_y * scale_y,
                    scale_y * child_scale,
                )
            )
    if not fragments:
        return []
    fragments.sort(key=lambda item: (item[0], item[1], item[4]))
    grouped: list[list] = []
    for frag in fragments:
        y, _x, _w, height, _order, _text = frag
        if grouped:
            line_y, line_h, _items = grouped[-1]
            if y - line_y <= 0.5 * max(line_h, height):
                grouped[-1][1] = max(line_h, height)
                grouped[-1][2].append(frag)
                continue
        grouped.append([y, height, [frag]])
    pitches = sorted(
        grouped[index + 1][0] - grouped[index][0]
        for index in range(len(grouped) - 1)
        if grouped[index + 1][0] > grouped[index][0]
    )
    median_pitch = pitches[len(pitches) // 2] if pitches else 0.0
    lines: list[str] = []
    previous_y: float | None = None
    for line_y, _line_h, items in grouped:
        items.sort(key=lambda item: (item[1], item[4]))
        text = ""
        previous: tuple | None = None
        for item in items:
            _y, x, _w, height, _order, fragment = item
            if previous is not None and text:
                gap = x - (previous[1] + previous[2])
                if gap > 2.0 * height:
                    text += chr(9)
                elif (
                    gap > max(1.0, 0.25 * height)
                    and text[-1].isascii()
                    and text[-1].isalnum()
                    and fragment[0].isascii()
                    and fragment[0].isalnum()
                ):
                    text += " "
            text += fragment
            previous = item
        if (
            previous_y is not None
            and median_pitch > 0
            and line_y - previous_y > 1.6 * median_pitch
        ):
            lines.append("")
        lines.append(text)
        previous_y = line_y
    return lines


def _xps_lines(bundle: zipfile.ZipFile) -> list[str]:
    """一份 XPS 包 → 标题/作者+逐页正文行。

    入口只认 .fdseq（根 FixedDocumentSequence
    的 DocumentReference 指 .fdoc，.fdoc 的
    PageContent 指 .fpage 页序）；无 .fdseq
    时回落包内 .fdoc 自然序，改扩展名的普
    通 zip、无文档部件不冒充。docProps/
    core.xml 只取 title/creator 作首行（与
    正文首行重复去重），其余元数据/大纲/
    签名/附件不进。页间空一行；多文档按序
    拼接。只有标题没有正文回 []（同只有书
    名的电子书）。内部引用越界拒绝、ENTITY
    声明拒绝、GBK 编码声明回落同 OFD 单点。
    """
    names = [_zip_member_name(info) for info in bundle.infolist()]
    budget = [_MAX_ZIP_TOTAL_BYTES]
    doc_names: list[str] = []
    for name in sorted(n for n in names if n.lower().endswith(".fdseq")):
        sequence = _ofd_xml(bundle, name, budget)
        if sequence is None or _local_tag(sequence.tag) != "FixedDocumentSequence":
            continue
        base_dir = posixpath.dirname(name)
        for child in sequence:
            if _local_tag(child.tag) == "DocumentReference":
                loc = _ofd_member_path(base_dir, child.get("Source") or "")
                if loc and loc not in doc_names:
                    doc_names.append(loc)
    if not doc_names:
        doc_names = sorted(n for n in names if n.lower().endswith(".fdoc"))
    doc_names = doc_names[:_MAX_XPS_DOCS]
    if not doc_names:
        return []
    title = ""
    author = ""
    core = _ofd_xml(bundle, "docProps/core.xml", budget)
    if core is not None:
        for field in core:
            field_tag = _local_tag(field.tag)
            value = " ".join("".join(field.itertext()).split())
            if field_tag == "title" and not title:
                title = value
            elif field_tag == "creator" and not author:
                author = value
    fragment_budget = [_MAX_XPS_FRAGMENTS]
    page_budget = [_MAX_XPS_PAGES]
    all_lines: list[str] = []
    for doc_name in doc_names:
        document = _ofd_xml(bundle, doc_name, budget)
        if document is None or _local_tag(document.tag) != "FixedDocument":
            continue
        base_dir = posixpath.dirname(doc_name)
        doc_lines: list[str] = []
        for child in document:
            if _local_tag(child.tag) != "PageContent":
                continue
            if page_budget[0] <= 0:
                break
            loc = _ofd_member_path(base_dir, child.get("Source") or "")
            if not loc:
                continue
            page_budget[0] -= 1
            page_root = _ofd_xml(bundle, loc, budget)
            if page_root is None or _local_tag(page_root.tag) != "FixedPage":
                continue
            page_lines = _xps_page_lines(page_root, fragment_budget)
            if page_lines:
                if doc_lines:
                    doc_lines.append("")
                doc_lines.extend(page_lines)
        if doc_lines:
            if all_lines:
                all_lines.append("")
            all_lines.extend(doc_lines)
    if not all_lines:
        return []
    head = [value for value in (title, author) if value and value != all_lines[0]]
    return _xps_finish(head + ([""] if head else []) + all_lines)


def _expand_xps(document: Path) -> list[tuple[str, str]]:
    """展开一个 XPS/OXPS → [(text, URL)]。

    与 OFD 同缓存/封顶口径（ADR-904）：标题/
    作者+逐页正文抽成单个纯文本 .txt 进
    typetype-import-xps 缓存，图片/字体/签
    名/附件不进正文。坏包/无正文/加密回
    []，调用方按空包承接。
    """
    if document.suffix.lower() not in XPS_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-xps")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        return []
    with bundle:
        lines = _xps_lines(bundle)
    return _finish_text_extract(document, cache, "文档", lines)


# ---- .apkg/.colpkg Anki 卡组展开（ADR-905） ----

# entered 是同步判定：笔记数与抽出文字量
# 封顶（同 .enex 条目口径，超限只取前
# 部）。媒体文件随包使单包常达数百 MiB，
# 只读卡组数据库成员（64MiB 封顶），
# 媒体成员从不打开。
_MAX_ANKI_NOTES = 100_000
_MAX_ANKI_TEXT_CHARS = 16_000_000

# 包内卡组数据库成员（新版优先）：
# collection.anki21 是新 schema 的
# SQLite，collection.anki2 是旧版兼容
# 形；只有 collection.anki21b（zstd
# 压缩，stdlib 无解码）时回空不猜。
_ANKI_DB_MEMBERS = ("collection.anki21", "collection.anki2")

# 字段里的非正文标记：[sound:] 是音频
# 引用，整段剔除；填空 {{c1::文字::
# 提示}} 只留文字（提示是答题线索不进
# 正文）；[latex]/[$]/[$$] 包裹剥掉
# 留公式原文。
_ANKI_SOUND_RE = re.compile(r"\[sound:[^\]]*\]", re.IGNORECASE)
_ANKI_CLOZE_RE = re.compile(
    r"\{\{c\d+::((?:(?!\{\{c\d+::).)*?)(?:::[^{}]*?)?\}\}", re.DOTALL
)
_ANKI_LATEX_RE = re.compile(
    r"\[(?:latex|\$\$?)\](.*?)\[/(?:latex|\$\$?)\]",
    re.IGNORECASE | re.DOTALL,
)
# 字段像 HTML 的痕迹（比订阅源口径多认
# Anki 字段常见形：font/sub/sup/u/img/
# ruby；注音 rt 由网页抽取器跳过、img
# 无文字天然不进）。
_ANKI_HTML_HINT = re.compile(
    r"<(?:p|br|div|li|ul|ol|h[1-6]|blockquote|pre|table|a|span"
    r"|strong|em|b|i|u|sub|sup|font|img|hr|center|ruby)"
    r"(?:\s[^>]*)?/?>",
    re.IGNORECASE,
)


def _anki_field_lines(field: str) -> list[str]:
    """一个卡片字段 → 纯文本行（ADR-905）。

    字段是 HTML 片段（div/br 断行、粗斜
    体/颜色/上下标只留文字）复用网页抽
    取器；纯文本字段按原行、实体还原。
    音频引用/填空提示/LaTeX 包裹先剥
    （见上方三正则），只有图片/音频的
    字段回 []。
    """
    raw = _ANKI_SOUND_RE.sub("", field)
    for _ in range(3):
        cleaned = _ANKI_CLOZE_RE.sub(r"\1", raw)
        if cleaned == raw:
            break
        raw = cleaned
    raw = _ANKI_LATEX_RE.sub(r"\1", raw)
    if _ANKI_HTML_HINT.search(raw):
        return _html_fragment_lines(raw)
    text = _html_unescape(raw)
    return [line.strip() for line in text.splitlines() if line.strip()]


def _anki_deck_names(connection: sqlite3.Connection) -> dict[int, str]:
    """牌组 id → 牌组名（新旧两 schema）。

    新 schema 有 decks 表（层级名以
    \\x1f 分隔，显示形换 ::）；旧 schema
    的牌组表在 col.decks 的 JSON 里。都
    读不到回 {}，笔记照抽、只是无段首。
    """
    names: dict[int, str] = {}
    try:
        rows = connection.execute("SELECT id, name FROM decks").fetchall()
    except sqlite3.Error:
        rows = []
    for deck_id, name in rows:
        if isinstance(deck_id, int) and isinstance(name, str) and name.strip():
            names[deck_id] = name.replace("\x1f", "::").strip()
    if names:
        return names
    try:
        row = connection.execute("SELECT decks FROM col").fetchone()
    except sqlite3.Error:
        row = None
    if not row or not isinstance(row[0], str):
        return names
    try:
        decks = bounded_json_loads(row[0])
    except ValueError:
        return names
    if isinstance(decks, dict):
        for key, value in decks.items():
            if isinstance(value, dict):
                name = value.get("name")
                if isinstance(name, str) and name.strip():
                    try:
                        names[int(key)] = name.replace("\x1f", "::").strip()
                    except (TypeError, ValueError, OverflowError):
                        continue
    return names


def _anki_lines(data: bytes) -> list[str]:
    """一份卡组数据库字节 → 牌组名与卡片文字行。

    只认 SQLite 头 + notes 表的 flds
    （字段以 \\x1f 分隔、按字段序逐行，
    笔记间空一行、重复卡片保留不去
    重）；牌组名作段首行（同牌组笔记
    聚段、段序按首现，笔记在段内按 id
    序）。标签/到期/复习记录/模板样式
    不进；全包无卡片文字回 []。数据库
    只在内存里 deserialize 只读查询，
    VM 步数封顶， 恶意构造的库拖不死
    entered 判定。
    """
    if not data.startswith(b"SQLite format 3\x00"):
        return []
    try:
        connection = sqlite3.connect(":memory:")
        connection.deserialize(data)
    except sqlite3.Error:
        return []
    steps = [0]

    def _progress() -> int:
        steps[0] += 1
        return 1 if steps[0] > 20_000 else 0

    connection.set_progress_handler(_progress, 1000)
    try:
        deck_names = _anki_deck_names(connection)
        note_decks: dict[int, str] = {}
        try:
            card_rows = connection.execute(
                "SELECT nid, MIN(did) FROM cards GROUP BY nid ORDER BY nid LIMIT ?",
                (_MAX_ANKI_NOTES,),
            ).fetchall()
        except sqlite3.Error:
            card_rows = []
        for note_id, deck_id in card_rows:
            name = deck_names.get(deck_id) if isinstance(deck_id, int) else None
            if name and isinstance(note_id, int):
                note_decks[note_id] = name
        try:
            rows = connection.execute(
                "SELECT id, flds FROM notes ORDER BY id LIMIT ?",
                (_MAX_ANKI_NOTES,),
            ).fetchall()
        except sqlite3.Error:
            return []
    finally:
        connection.close()
    sections: dict[str, list[list[str]]] = {}
    for note_id, flds in rows:
        if isinstance(flds, bytes):
            flds = flds.decode("utf-8", "replace")
        if not isinstance(flds, str):
            continue
        block: list[str] = []
        for field in flds.split("\x1f"):
            block.extend(_anki_field_lines(field))
        if block:
            deck = note_decks.get(note_id, "") if isinstance(note_id, int) else ""
            sections.setdefault(deck, []).append(block)
    lines: list[str] = []
    total_chars = 0
    for deck, blocks in sections.items():
        section: list[str] = [deck, ""] if deck else []
        for index, block in enumerate(blocks):
            if index:
                section.append("")
            section.extend(block)
        if lines:
            lines.append("")
            total_chars += 1
        for line in section:
            lines.append(line)
            total_chars += len(line) + 1
            if total_chars > _MAX_ANKI_TEXT_CHARS:
                return lines
    return lines


def _expand_anki(document: Path) -> list[tuple[str, str]]:
    """展开一个 .apkg/.colpkg 卡组 → [(text, URL)]。

    与 .enex 同缓存/封顶口径（ADR-905）：
    牌组名与卡片字段文字抽成单个纯文本
    .txt 进 typetype-import-anki 缓存，
    媒体/标签/复习记录不进正文。坏包/
    无卡片文字/数据库成员超 64MiB 回
    []，调用方按空包口径承接。只读本地
    文件，不联网、不执行卡片模板脚本。
    """
    if document.suffix.lower() not in ANKI_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-anki")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        return []
    with bundle:
        lines: list[str] = []
        for member in _ANKI_DB_MEMBERS:
            data = _epub_member_bytes(bundle, member, _MAX_ZIP_MEMBER_BYTES)
            if data is not None:
                lines = _anki_lines(data)
                if lines:
                    break
    return _finish_text_extract(document, cache, "卡组", lines)


# 旧版 Office 封顶（ADR-906）：抽出文字同
# .enex/.apkg 口径，单元格/行数同 .xlsx
# 口径；entered 同步判定，全部有界。
_MAX_LEGACY_TEXT_CHARS = 16_000_000
_MAX_LEGACY_CELLS = 1_000_000
_CFB_SIGNATURE = bytes.fromhex("d0cf11e0a1b11ae1")
# 8 位字符串代码页（.xls CODEPAGE 记录 /
# .doc FIB lid）：中文旧文档的压缩片与
# 标签多为 GBK/Big5，不按 cp1252 猜。
_LEGACY_CODEPAGES = {
    932: "shift_jis",
    936: "gbk",
    949: "euc_kr",
    950: "big5",
    1250: "cp1250",
    1251: "cp1251",
    1252: "cp1252",
    1253: "cp1253",
    1254: "cp1254",
    1255: "cp1255",
    1256: "cp1256",
    1257: "cp1257",
    1258: "cp1258",
    874: "cp874",
    437: "cp437",
    850: "cp850",
    852: "cp852",
    866: "cp866",
    10000: "mac_roman",
    20866: "koi8_r",
    21866: "koi8_u",
    28591: "latin-1",
    28592: "latin-2",
    65001: "utf-8",
}
_LEGACY_LID_CODEPAGES = {
    0x0804: "gbk",
    0x1004: "gbk",
    0x0404: "big5",
    0x0C04: "big5",
    0x1404: "big5",
    0x0411: "shift_jis",
    0x0412: "euc_kr",
}


def _legacy_clean(text: str) -> str:
    """剥孤立代理与 NUL：落缓存 utf-8 编码不炸。"""
    return "".join(
        char for char in text if char != "\x00" and not 0xD800 <= ord(char) <= 0xDFFF
    )


def _cfb_stream_paths(data: bytes) -> dict[tuple[str, ...], bytes]:
    """OLE 复合文件 → {存储路径: 流字节}，坏回 {}。

    手写有界 MS-CFB 读取（ADR-906/907）：扇
    区链/迷你扇区链都带已访集合防环，链长
    不超过文件实际扇区数。目录红黑树
    （左/右兄弟 + 子项）决定流的存储路径，
    子存储里的同名流不与根下流混淆（.msg
    附件内嵌邮件的主题/正文与主邮件同名）；
    树缺失或走不出任何流的异形文件回落平
    铺口径（全部流按名首现）。宏流
    （_VBA_PROJECT 等）从不被上层打开。
    """
    if len(data) < 512 or data[:8] != _CFB_SIGNATURE:
        return {}
    if struct.unpack_from("<H", data, 28)[0] != 0xFFFE:
        return {}
    sector_shift = struct.unpack_from("<H", data, 30)[0]
    mini_shift = struct.unpack_from("<H", data, 32)[0]
    if not 7 <= sector_shift <= 16 or not 4 <= mini_shift <= sector_shift:
        return {}
    sector_size = 1 << sector_shift
    mini_size = 1 << mini_shift
    sector_count = (len(data) - 1) // sector_size

    def header_u32(offset: int) -> int:
        return struct.unpack_from("<I", data, offset)[0]

    first_dir = header_u32(48)
    mini_cutoff = header_u32(56)
    first_minifat = header_u32(60)
    first_difat = header_u32(68)

    def sector(sector_id: int) -> bytes:
        start = (sector_id + 1) * sector_size
        return data[start : start + sector_size].ljust(sector_size, b"\x00")

    # FAT 扇区清单：头内 DIFAT 109 项 + DIFAT 链。
    fat_ids = [header_u32(76 + 4 * index) for index in range(109)]
    fat_ids = [item for item in fat_ids if item < 0xFFFFFFFA]
    seen_difat: set[int] = set()
    difat_id = first_difat
    while difat_id < 0xFFFFFFFA and difat_id not in seen_difat:
        if difat_id >= sector_count:
            break
        seen_difat.add(difat_id)
        block = sector(difat_id)
        entries = sector_size // 4
        for index in range(entries - 1):
            item = struct.unpack_from("<I", block, 4 * index)[0]
            if item < 0xFFFFFFFA:
                fat_ids.append(item)
        difat_id = struct.unpack_from("<I", block, 4 * (entries - 1))[0]
    fat: list[int] = []
    for fat_id in fat_ids[: sector_count + 1]:
        if fat_id >= sector_count:
            continue
        block = sector(fat_id)
        fat.extend(
            struct.unpack_from("<I", block, 4 * index)[0]
            for index in range(sector_size // 4)
        )

    def chain_bytes(start: int, table: list[int], unit: int, blob: bytes) -> bytes:
        chunks: list[bytes] = []
        seen: set[int] = set()
        current = start
        while current < 0xFFFFFFFA and current not in seen:
            if current >= len(table):
                break
            seen.add(current)
            offset = current * unit
            chunks.append(blob[offset : offset + unit])
            current = table[current]
        return b"".join(chunks)

    regular_blob = data[sector_size:]
    directory = chain_bytes(first_dir, fat, sector_size, regular_blob)
    # 目录项下标即树节点 ID（空槽 type 0 也
    # 占位），左/右/子 ID 才能对上号。
    entries: list[tuple[str, int, int, int, int, int, int] | None] = []
    for offset in range(0, len(directory) - 127, 128):
        entry = directory[offset : offset + 128]
        name_length = struct.unpack_from("<H", entry, 64)[0]
        entry_type = entry[66]
        if entry_type not in (1, 2, 5) or not 2 <= name_length <= 64:
            entries.append(None)
            continue
        name = entry[: name_length - 2].decode("utf-16le", "replace")
        left, right, child = struct.unpack_from("<III", entry, 68)
        start = struct.unpack_from("<I", entry, 116)[0]
        size = struct.unpack_from("<Q", entry, 120)[0]
        entries.append((name, entry_type, start, size, left, right, child))
    if not any(entries):
        return {}

    minifat: list[int] = []
    minifat_blob = chain_bytes(first_minifat, fat, sector_size, regular_blob)
    minifat.extend(
        struct.unpack_from("<I", minifat_blob, 4 * index)[0]
        for index in range(len(minifat_blob) // 4)
    )
    mini_blob = b""
    root_child = 0xFFFFFFFF
    for item in entries:
        if item is not None and item[1] == 5:
            mini_blob = chain_bytes(item[2], fat, sector_size, regular_blob)[: item[3]]
            root_child = item[6]
            break

    def stream_bytes(item: tuple[str, int, int, int, int, int, int]) -> bytes:
        _name, _type, start, size, _left, _right, _child = item
        if size < mini_cutoff and mini_blob:
            blob = chain_bytes(start, minifat, mini_size, mini_blob)
        else:
            blob = chain_bytes(start, fat, sector_size, regular_blob)
        return blob[:size]

    paths: dict[tuple[str, ...], bytes] = {}
    if root_child != 0xFFFFFFFF:
        visited: set[int] = set()
        stack: list[tuple[int, tuple[str, ...]]] = [(root_child, ())]
        while stack:
            entry_id, prefix = stack.pop()
            if entry_id in visited or not 0 <= entry_id < len(entries):
                continue
            visited.add(entry_id)
            item = entries[entry_id]
            if item is None:
                continue
            name, entry_type, _start, _size, left, right, child = item
            path = (*prefix, name)
            if entry_type == 2 and path not in paths:
                paths[path] = stream_bytes(item)
            stack.append((left, prefix))
            stack.append((right, prefix))
            if entry_type == 1 and len(path) < 32:
                stack.append((child, path))
    if not paths:
        # 树缺失/损坏的异形文件回落平铺口径。
        for item in entries:
            if item is None or item[1] != 2:
                continue
            if (item[0],) not in paths:
                paths[(item[0],)] = stream_bytes(item)
    return paths


def _cfb_streams(data: bytes) -> dict[str, bytes]:
    """OLE 复合文件 → {根下流名: 字节}（ADR-906）。

    子存储里的流不进（宏存储/附件存储同名
    流不冒充根下正文流）；树缺失的异形文
    件由 _cfb_stream_paths 平铺回落承接。
    """
    return {
        path[0]: blob
        for path, blob in _cfb_stream_paths(data).items()
        if len(path) == 1
    }


def _legacy_doc_lines(streams: dict[str, bytes]) -> list[str]:
    """Word 97–2003 .doc → 正文行（只抽主故事）。

    FIB 定位表流 CLX 的 piece table：压缩片
    按文档语言代码页解 8 位字，未压缩片是
    UTF-16LE。域指令（0x13…0x14 之间，如
    HYPERLINK 地址）不进、域结果进；页眉/
    页脚/脚注/文本框是别的故事，不进正文。
    加密/混淆文档回 []，不破解。
    """
    word = streams.get("WordDocument")
    if word is None or len(word) < 0x200:
        return []
    if struct.unpack_from("<H", word, 0)[0] != 0xA5EC:
        return []
    if struct.unpack_from("<H", word, 2)[0] < 0x00C1:
        return []  # Word 6/95 的 FIB 布局不同，不猜
    flags = struct.unpack_from("<H", word, 0x0A)[0]
    if flags & 0x0100 or flags & 0x8000:
        return []  # fEncrypted / fObfuscated
    table = streams.get("1Table" if flags & 0x0200 else "0Table")
    if table is None:
        table = streams.get("0Table" if flags & 0x0200 else "1Table")
    if table is None:
        return []
    if struct.unpack_from("<H", word, 0x98)[0] < 34:
        return []  # fibRgFcLcb 装不下 fcClx 一对
    ccp_text = struct.unpack_from("<i", word, 0x4C)[0]
    fc_clx, lcb_clx = struct.unpack_from("<II", word, 0x1A2)
    if ccp_text <= 0 or lcb_clx <= 0 or fc_clx >= len(table):
        return []
    clx = table[fc_clx : fc_clx + lcb_clx]
    plc = b""
    pos = 0
    while pos < len(clx):
        tag = clx[pos]
        if tag == 0x01:  # Prc：跳过属性组
            if pos + 3 > len(clx):
                return []
            pos += 3 + struct.unpack_from("<H", clx, pos + 1)[0]
        elif tag == 0x02:  # Pcdt：piece table 本体
            if pos + 5 > len(clx):
                return []
            length = struct.unpack_from("<I", clx, pos + 1)[0]
            plc = clx[pos + 5 : pos + 5 + length]
            break
        else:
            return []
    if len(plc) < 16 or (len(plc) - 4) % 12:
        return []
    pieces = (len(plc) - 4) // 12
    lid = struct.unpack_from("<H", word, 6)[0]
    codec = _LEGACY_LID_CODEPAGES.get(lid, "cp1252")
    parts: list[str] = []
    total = 0
    for index in range(pieces):
        cp_start, cp_end = struct.unpack_from("<II", plc, 4 * index)
        take_start = max(cp_start, 0)
        take_end = min(cp_end, ccp_text)
        if take_end <= take_start:
            continue
        pcd = 4 * (pieces + 1) + 8 * index
        fc_raw = struct.unpack_from("<I", plc, pcd + 2)[0]
        count = take_end - take_start
        skip = take_start - cp_start
        if fc_raw & 0x40000000:
            offset = (fc_raw & 0x3FFFFFFF) // 2 + skip
            raw = word[offset : offset + count]
            text = raw.decode(codec, "replace")
        else:
            offset = (fc_raw & 0x3FFFFFFF) + 2 * skip
            raw = word[offset : offset + 2 * count]
            text = raw.decode("utf-16le", "replace")
        parts.append(text)
        total += len(text)
        if total > _MAX_LEGACY_TEXT_CHARS:
            break
    return _legacy_doc_text_lines("".join(parts))


def _legacy_doc_text_lines(text: str) -> list[str]:
    """主故事字符流 → 行：段落/表格/域口径。

    0x0D 段落、0x0B 换行、0x0C 分页、0x0E
    分栏都断行；0x07 单元格标记作制表符、
    行尾双 0x07 断行（词表两列同 .xlsx
    对齐）；图片/脚注引用等占位
    控制符剥掉。
    """
    out: list[str] = []
    field_stack: list[bool] = []  # 每层域是否已过分隔符
    chars = _legacy_clean(text)
    index = 0
    while index < len(chars):
        char = chars[index]
        index += 1
        if char == "\x13":
            field_stack.append(False)
            continue
        if char == "\x14":
            if field_stack:
                field_stack[-1] = True
            continue
        if char == "\x15":
            if field_stack:
                field_stack.pop()
            continue
        if field_stack and not all(field_stack):
            continue  # 域指令不进正文
        if char in "\r\x0b\x0c\x0e":
            out.append("\n")
        elif char == "\x07":
            if index < len(chars) and chars[index] == "\x07":
                index += 1
                out.append("\n")  # 双标记是行尾
            else:
                out.append("\t")
        elif char == "\xa0":
            out.append(" ")
        elif char == "\x1e":
            out.append("-")
        elif char == "\t" or ord(char) >= 0x20:
            out.append(char)
    lines = []
    for line in "".join(out).split("\n"):
        cleaned = line.strip(" \t")
        if cleaned.strip("\t"):
            lines.append(cleaned)
    return lines


class _SstReader:
    """SST+CONTINUE 段游标（BIFF8 共享字符串）。

    字符串跨 CONTINUE 时，只有切在字符区
    里下一段首字节才是新 grbit（剩余字符
    压缩与否）；切在长度/富文本运行区则无
    此字节。逐字区读、其余按字节读。
    """

    def __init__(self, segments: list[bytes], codec: str) -> None:
        self._segments = segments
        self._codec = codec
        self._segment = 0
        self._pos = 0

    def _advance(self) -> bool:
        while self._segment < len(self._segments):
            if self._pos < len(self._segments[self._segment]):
                return True
            self._segment += 1
            self._pos = 0
        return False

    def read(self, count: int) -> bytes:
        chunks: list[bytes] = []
        while count > 0 and self._advance():
            segment = self._segments[self._segment]
            take = min(count, len(segment) - self._pos)
            chunks.append(segment[self._pos : self._pos + take])
            self._pos += take
            count -= take
        return b"".join(chunks)

    def read_chars(self, count: int, high_byte: bool) -> str:
        parts: list[str] = []
        pending = b""  # 被段界切开的 UTF-16 半字
        while count > 0:
            if self._segment >= len(self._segments):
                break
            segment = self._segments[self._segment]
            available = len(segment) - self._pos
            if available <= 0:
                # 跨段：下一段首字节是剩余字符的
                # grbit（段界恰在字符边界也一样）。
                self._segment += 1
                self._pos = 0
                if not self._advance():
                    break
                grbit = self._segments[self._segment][self._pos]
                self._pos += 1
                high_byte = bool(grbit & 0x01)
                if pending and not high_byte:
                    pending = b""
                continue
            width = 2 if high_byte else 1
            want = count * width - len(pending)
            take = min(want, available)
            if high_byte and take == available < want and (take + len(pending)) % 2:
                take -= 1  # 半字留给跨段拼接
            if take <= 0:
                pending += segment[self._pos :]
                self._pos = len(segment)
                continue
            raw = pending + segment[self._pos : self._pos + take]
            pending = b""
            self._pos += take
            chars = len(raw) // width
            pending = raw[chars * width :]
            count -= chars
            parts.append(
                raw[: chars * width].decode(
                    "utf-16le" if high_byte else self._codec,
                    "replace",
                )
            )
        return _legacy_clean("".join(parts))


def _legacy_xls_number(value: float) -> str:
    """数字单元格 → 显示文本（同 .xlsx 口径）。"""
    if not math.isfinite(value):
        return ""
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return repr(value)


def _legacy_xls_lines(streams: dict[str, bytes]) -> list[str]:
    """Excel 97–2003 .xls → 表格行（BIFF8）。

    表序/表名/隐藏取 BOUNDSHEET（按其字节
    偏移认子流，不数 BOF，嵌入图表不串
    表）；共享字符串查 SST，公式只取缓存
    值，错误值不进，数字格式不解读按原值
    （同 .xlsx 已知局限）。FILEPASS 加密
    回 []。多表时表名作段首、单表不标，
    行内制表符连、列对齐同 .xlsx 口径。
    """
    workbook = streams.get("Workbook") or streams.get("Book")
    if workbook is None:
        return []
    records: list[tuple[int, int, bytes]] = []
    pos = 0
    while pos + 4 <= len(workbook):
        record_id, length = struct.unpack_from("<HH", workbook, pos)
        payload = workbook[pos + 4 : pos + 4 + length]
        records.append((pos, record_id, payload))
        pos += 4 + length
        if length > len(payload):
            break
    codec = "cp1252"
    sheets: list[tuple[str, bool]] = []  # (表名, 是否隐藏)
    sheet_at: dict[int, int] = {}
    shared: list[str] = []
    cells: dict[int, dict[tuple[int, int], str]] = {}
    current: int | None = None
    pending_formula: tuple[int, int] | None = None
    total_cells = 0
    index = 0
    while index < len(records):
        offset, record_id, payload = records[index]
        index += 1
        if offset in sheet_at:
            current = sheet_at[offset]
            pending_formula = None
        if record_id == 0x002F:  # FILEPASS：加密不破解
            return []
        if record_id == 0x0042 and len(payload) >= 2:
            codepage = struct.unpack_from("<H", payload, 0)[0]
            codec = _LEGACY_CODEPAGES.get(codepage, codec)
        elif record_id == 0x0085 and len(payload) >= 8:
            sheet_offset = struct.unpack_from("<I", payload, 0)[0]
            hidden = payload[4] != 0
            name_length = payload[6]
            high_byte = payload[7] & 0x01
            raw = payload[8:]
            name = raw.decode("utf-16le" if high_byte else codec, "replace")[
                :name_length
            ]
            sheet_at[sheet_offset] = len(sheets)
            sheets.append((_legacy_clean(name).strip(), hidden))
        elif record_id == 0x00FC and len(payload) >= 8:
            segments = [payload]
            while index < len(records) and records[index][1] == 0x003C:
                segments.append(records[index][2])
                index += 1
            reader = _SstReader(segments, codec)
            reader.read(8)
            unique = struct.unpack_from("<I", payload, 4)[0]
            for _ in range(min(unique, _MAX_LEGACY_CELLS)):
                header = reader.read(3)
                if len(header) < 3:
                    break
                char_count = struct.unpack_from("<H", header, 0)[0]
                flag = header[2]
                runs = 0
                ext_size = 0
                if flag & 0x08:
                    raw = reader.read(2)
                    runs = struct.unpack_from("<H", raw, 0)[0] if len(raw) == 2 else 0
                if flag & 0x04:
                    raw = reader.read(4)
                    ext_size = (
                        struct.unpack_from("<I", raw, 0)[0] if len(raw) == 4 else 0
                    )
                shared.append(reader.read_chars(char_count, bool(flag & 0x01)))
                reader.read(runs * 4 + ext_size)
        elif current is not None and record_id in (
            0x00FD,
            0x0204,
            0x00D6,
            0x0203,
            0x027E,
            0x00BD,
            0x0205,
            0x0006,
            0x0207,
        ):
            if total_cells > _MAX_LEGACY_CELLS:
                continue
            sheet_cells = cells.setdefault(current, {})
            if record_id == 0x0207:  # STRING：公式字符串缓存
                if pending_formula is not None and len(payload) >= 3:
                    char_count = struct.unpack_from("<H", payload, 0)[0]
                    high_byte = payload[2] & 0x01
                    raw = payload[3:]
                    text = raw.decode("utf-16le" if high_byte else codec, "replace")[
                        :char_count
                    ]
                    sheet_cells[pending_formula] = _legacy_clean(text).strip()
                pending_formula = None
                continue
            if len(payload) < 6:
                continue
            pending_formula = None
            row, column = struct.unpack_from("<HH", payload, 0)
            if column >= _MAX_SHEET_COLUMNS:
                continue
            text = ""
            if record_id == 0x00FD and len(payload) >= 10:
                shared_index = struct.unpack_from("<I", payload, 6)[0]
                if shared_index < len(shared):
                    text = shared[shared_index]
            elif record_id in (0x0204, 0x00D6) and len(payload) >= 9:
                char_count = struct.unpack_from("<H", payload, 6)[0]
                high_byte = payload[8] & 0x01
                raw = payload[9:]
                text = raw.decode("utf-16le" if high_byte else codec, "replace")[
                    :char_count
                ]
            elif record_id == 0x0203 and len(payload) >= 14:
                text = _legacy_xls_number(struct.unpack_from("<d", payload, 6)[0])
            elif record_id == 0x027E and len(payload) >= 10:
                text = _legacy_xls_number(
                    _legacy_rk_value(struct.unpack_from("<I", payload, 6)[0])
                )
            elif record_id == 0x00BD and len(payload) >= 6:
                last_column = struct.unpack_from("<H", payload, len(payload) - 2)[0]
                rk_pos = 4
                rk_column = column
                while rk_pos + 6 <= len(payload) - 2 and rk_column <= last_column:
                    if rk_column < _MAX_SHEET_COLUMNS:
                        rk_text = _legacy_xls_number(
                            _legacy_rk_value(
                                struct.unpack_from("<I", payload, rk_pos + 2)[0]
                            )
                        ).strip()
                        if rk_text:
                            sheet_cells[(row, rk_column)] = rk_text
                            total_cells += 1
                    rk_pos += 6
                    rk_column += 1
                continue
            elif record_id == 0x0205 and len(payload) >= 8:
                if payload[7] == 0:  # 布尔；错误值不进
                    text = "TRUE" if payload[6] else "FALSE"
            elif record_id == 0x0006 and len(payload) >= 14:
                result = payload[6:14]
                if result[6] == 0xFF and result[7] == 0xFF:
                    if result[0] == 0:
                        pending_formula = (row, column)
                        continue
                    if result[0] == 1:
                        text = "TRUE" if result[2] else "FALSE"
                else:
                    text = _legacy_xls_number(struct.unpack_from("<d", result, 0)[0])
            text = _legacy_clean(text).strip()
            # 单元格内换行压成空格（同 .csv 口径），
            # 制表符同压，免得串列。
            text = " ".join(text.split())
            if text:
                sheet_cells[(row, column)] = text
                total_cells += 1
    lines: list[str] = []
    visible = [
        (name, cells.get(sheet_index, {}))
        for sheet_index, (name, hidden) in enumerate(sheets)
        if not hidden and cells.get(sheet_index)
    ]
    named = len(visible) > 1
    total_chars = 0
    for name, sheet_cells in visible:
        rows: dict[int, dict[int, str]] = {}
        for (row, column), text in sheet_cells.items():
            rows.setdefault(row, {})[column] = text
        sheet_lines = []
        for row in sorted(rows):
            row_cells = rows[row]
            width = max(row_cells) + 1
            sheet_lines.append(
                "\t".join(row_cells.get(column, "") for column in range(width))
            )
        if not sheet_lines:
            continue
        if named and name:
            lines.append(name)
        lines.extend(sheet_lines)
        total_chars += sum(len(line) for line in sheet_lines)
        if len(lines) >= _MAX_OFFICE_LINES or total_chars > _MAX_LEGACY_TEXT_CHARS:
            break
    return lines[:_MAX_OFFICE_LINES]


def _legacy_rk_value(rk: int) -> float:
    """RK 编码数字 → float（BIFF8 压缩数字）。"""
    if rk & 0x02:
        value = float(struct.unpack("<i", struct.pack("<I", rk))[0] >> 2)
    else:
        bits = (rk & 0xFFFFFFFC) << 32
        value = struct.unpack("<d", struct.pack("<Q", bits))[0]
    if rk & 0x01:
        value /= 100
    return value


def _legacy_ppt_text_atoms(data: bytes, start: int, end: int, depth: int) -> list[str]:
    """记录区间 → 文本原子原文（递归容器）。

    TextCharsAtom(0x0FA0) 是 UTF-16LE，
    TextBytesAtom(0x0FA8) 是 8 位字（按本
    地文本单点解，中文旧稿多 GBK）。记录
    头 8 字节：版本/实例、类型、长度；容
    器版本 0xF。深度与区间双封顶，坏长
    度截断不越界。
    """
    texts: list[str] = []
    pos = start
    while pos + 8 <= end and len(texts) <= _MAX_OFFICE_LINES:
        version_instance, record_type, length = struct.unpack_from("<HHI", data, pos)
        body_start = pos + 8
        body_end = min(end, body_start + length)
        if record_type == 0x0FA0:
            texts.append(
                _legacy_clean(data[body_start:body_end].decode("utf-16le", "replace"))
            )
        elif record_type == 0x0FA8:
            raw = data[body_start:body_end]
            try:
                texts.append(_legacy_clean(decode_local_text(raw)))
            except UnicodeDecodeError:
                texts.append(_legacy_clean(raw.decode("cp1252", "replace")))
        elif version_instance & 0x000F == 0x000F and depth < 64:
            texts.extend(_legacy_ppt_text_atoms(data, body_start, body_end, depth + 1))
        if body_end <= pos:
            break
        pos = body_start + length
        if pos > end:
            break
    return texts


def _legacy_ppt_lines(streams: dict[str, bytes]) -> list[str]:
    """PowerPoint 97–2003 .ppt → 幻灯片文字行。

    只抽顶层 SlideContainer(0x03EE) 内的文
    本原子（播放序即流内序）：大纲
    SlideListWithText 里的同文副本、母版
    占位、演讲者备注都不进（同 .pptx 口
    径）。无 SlideContainer 的异形文件回
    落全流文本原子。段落 0x0D/换行 0x0B
    断行，空行不进。
    """
    data = streams.get("PowerPoint Document")
    if data is None:
        return []
    texts: list[str] = []
    found_slide = False
    pos = 0
    while pos + 8 <= len(data):
        _version_instance, record_type, length = struct.unpack_from("<HHI", data, pos)
        body_start = pos + 8
        body_end = min(len(data), body_start + length)
        if record_type == 0x03EE:
            found_slide = True
            texts.extend(_legacy_ppt_text_atoms(data, body_start, body_end, 0))
        if body_start + length <= pos:
            break
        pos = body_start + length
    if not found_slide:
        texts = _legacy_ppt_text_atoms(data, 0, len(data), 0)
    lines: list[str] = []
    total_chars = 0
    for text in texts:
        for line in re.split(r"[\r\x0b]", text):
            cleaned = line.strip()
            if cleaned:
                lines.append(cleaned)
                total_chars += len(cleaned)
        if len(lines) >= _MAX_OFFICE_LINES or total_chars > _MAX_LEGACY_TEXT_CHARS:
            break
    return lines[:_MAX_OFFICE_LINES]


def _expand_legacy_office(document: Path) -> list[tuple[str, str]]:
    """展开一个旧版 Office 文档 → [(text, URL)]。

    与办公文档同缓存/封顶口径（ADR-906）：
    .doc/.dot 抽正文、.xls/.xlt 抽单元格、
    .ppt/.pps 抽幻灯片文字，单个纯文本
    .txt 进 typetype-import-legacy-office
    缓存。后缀与流名对账（.doc 里装表格流
    不冒充）；坏文件/加密/无文字/超
    64MiB 回 []，调用方按空包口径承接。
    宏流从不打开、不执行。
    """
    suffix = document.suffix.lower()
    if suffix not in LEGACY_OFFICE_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-legacy-office")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    streams = _cfb_streams(data)
    if suffix in (".doc", ".dot"):
        lines = _legacy_doc_lines(streams)
        fallback = "文档"
    elif suffix in (".xls", ".xlt"):
        lines = _legacy_xls_lines(streams)
        fallback = "表格"
    else:
        lines = _legacy_ppt_lines(streams)
        fallback = "演示文稿"
    return _finish_text_extract(document, cache, fallback, lines)


# ---- Outlook .msg 邮件展开（ADR-907） ----

# 抽出文字封顶（同 .eml/旧版 Office 口径）；
# 内嵌邮件（附件里的 .msg 存储）递归封顶。
_MAX_MSG_TEXT_CHARS = 16_000_000
_MAX_MSG_EMBEDDED = 20
_MAX_MSG_DEPTH = 4
# LZFu 压缩 RTF 的初始字典（MS-OXRTFCP
# 固定 207 字节，环形字典 4096 字节）。
_RTF_LZFU_DICT = (
    b"{\\rtf1\\ansi\\mac\\deff0\\deftab720{\\fonttbl;}"
    b"{\\f0\\fnil \\froman \\fswiss \\fmodern \\fscript "
    b"\\fdecor MS Sans SerifSymbolArialTimes New Roman"
    b"Courier{\\colortbl\\red0\\green0\\blue0\r\n"
    b"\\par \\pard\\plain\\f0\\fs20\\b\\i\\u\\tab\\tx"
)


def _msg_codepage(root: dict[str, bytes]) -> int:
    """属性流里的消息代码页（缺失/坏回 0）。

    __properties_version1.0 头 32 字节后是
    16 字节定长属性项（标签/标志/值）：只
    认 PidTagMessageCodepage(0x3FFD) 与
    PidTagInternetCodepage(0x3FDE) 两个
    PT_LONG，8 位字符串按它解（中文旧邮件
    多 936=GBK，不按 cp1252 猜）。
    """
    data = root.get("__properties_version1.0", b"")
    found: dict[int, int] = {}
    for offset in range(32, len(data) - 15, 16):
        tag = struct.unpack_from("<I", data, offset)[0]
        prop_id, prop_type = tag >> 16, tag & 0xFFFF
        if prop_type == 0x0003 and prop_id in (0x3FFD, 0x3FDE):
            found[prop_id] = struct.unpack_from("<I", data, offset + 8)[0]
    return found.get(0x3FFD) or found.get(0x3FDE) or 0


def _msg_ansi_text(raw: bytes, codepage: int) -> str:
    """8 位属性字符串 → 文本（尾 NUL 剥掉）。"""
    raw = raw.rstrip(b"\x00")
    codec = _LEGACY_CODEPAGES.get(codepage, "")
    if codec == "gbk":
        codec = "gb18030"  # 同邮件字符集口径：超集解
    if codec:
        return _legacy_clean(raw.decode(codec, "replace"))
    try:
        return _legacy_clean(decode_local_text(raw))
    except UnicodeDecodeError:
        return _legacy_clean(raw.decode("cp1252", "replace"))


def _msg_property_text(root: dict[str, bytes], prop_id: int, codepage: int) -> str:
    """一个字符串属性 → 文本（Unicode 优先）。

    属性流命名 __substg1.0_<ID><类型>：001F
    是 UTF-16LE，001E 是 8 位字按消息代码
    页解。两种都在时认 Unicode 形（Outlook
    双写时 8 位形常是截断/乱码副本）。
    """
    unicode_raw = root.get(f"__substg1.0_{prop_id:04X}001F")
    if unicode_raw is not None:
        return _legacy_clean(unicode_raw.decode("utf-16le", "replace")).rstrip("\x00")
    ansi_raw = root.get(f"__substg1.0_{prop_id:04X}001E")
    if ansi_raw is not None:
        return _msg_ansi_text(ansi_raw, codepage)
    return ""


def _msg_html_text(root: dict[str, bytes], codepage: int) -> str:
    """PidTagHtml(0x1013) → 纯文本（无回空串）。

    常见形是 PT_BINARY(0102) 字节：BOM/meta
    charset 声明优先（网页解码单点），无声
    明按消息代码页解。抽取复用网页抽取器
    （script/style/隐藏元素跳过）。
    """
    text = _msg_property_text(root, 0x1013, codepage)
    if not text:
        raw = root.get("__substg1.0_10130102", b"").rstrip(b"\x00")
        if not raw:
            return ""
        if raw.startswith((b"\xff\xfe", b"\xfe\xff", b"\xef\xbb\xbf")) or re.search(
            rb"(?:charset|encoding)\s*=", raw[:4096], re.IGNORECASE
        ):
            text = _decode_html_doc(raw)
        else:
            text = _msg_ansi_text(raw, codepage)
    extractor = _XhtmlTextExtractor()
    try:
        extractor.feed(text)
        extractor.close()
    except Exception:  # noqa: BLE001 - 畸形 HTML 不拖垮整封
        return ""
    _title, extracted = extractor.result()
    return extracted


def _msg_rtf_text(root: dict[str, bytes]) -> str:
    """PidTagRtfCompressed(0x1009) → 纯文本。

    MS-OXRTFCP：16 字节头（压缩长/原始长/
    魔数/CRC）后是 LZFu 压缩流或 MELA 未
    压缩 RTF。LZFu 是 4096 环形字典的
    LZ77：控制字节逐位（低位先）0 为字面
    字节、1 为 (偏移, 长度) 引用，引用偏
    移恰等于当前写位置是结束标记。解压有
    界（原始长封顶 64MiB），坏流回空串；
    还原的 RTF 复用富文本抽取器。
    """
    raw = root.get("__substg1.0_10090102", b"")
    if len(raw) < 16:
        return ""
    _compressed_size, raw_size = struct.unpack_from("<II", raw, 0)
    magic = raw[8:12]
    if magic == b"MELA":
        return _rtf_text(raw[16 : 16 + raw_size] if raw_size else raw[16:])
    if magic != b"LZFu" or raw_size > _MAX_ZIP_MEMBER_BYTES:
        return ""
    dictionary = bytearray(4096)
    dictionary[: len(_RTF_LZFU_DICT)] = _RTF_LZFU_DICT
    write_pos = len(_RTF_LZFU_DICT)
    out = bytearray()
    pos = 16
    while pos < len(raw) and len(out) < raw_size:
        control = raw[pos]
        pos += 1
        for bit in range(8):
            if len(out) >= raw_size or pos >= len(raw):
                break
            if not control & (1 << bit):
                byte = raw[pos]
                pos += 1
                out.append(byte)
                dictionary[write_pos] = byte
                write_pos = (write_pos + 1) % 4096
                continue
            if pos + 2 > len(raw):
                return _rtf_text(bytes(out))
            reference = (raw[pos] << 8) | raw[pos + 1]
            pos += 2
            offset, length = reference >> 4, (reference & 0x0F) + 2
            if offset == write_pos:
                return _rtf_text(bytes(out))
            for _ in range(length):
                if len(out) >= raw_size:
                    break
                byte = dictionary[offset]
                out.append(byte)
                dictionary[write_pos] = byte
                write_pos = (write_pos + 1) % 4096
                offset = (offset + 1) % 4096
    return _rtf_text(bytes(out))


def _msg_lines(
    paths: dict[tuple[str, ...], bytes],
    prefix: tuple[str, ...],
    depth: int,
    budget: list[int],
) -> list[str]:
    """一个消息存储 → 主题+正文行（无正文回 []）。

    只抽主题（0x0037）与正文：纯文本正文
    （0x1000）优先，HTML 正文（0x1013）与
    压缩 RTF 正文（0x1009）只在无纯文本时
    顶上（同 .eml alternative 不重复口径）。
    发件人/收件人/日期等元数据不进正文（同
    .eml 邮件头口径）；附件数据流从不打开，
    只有附件里的内嵌邮件存储
    （__substg1.0_3701000D）递归抽主题与
    正文（同 .eml 转发内嵌口径，深度与封
    数封顶）。根下无属性流也无属性字符串
    流的不是 .msg（改扩展名的 .doc 不冒
    充）；只有主题没有正文的回 []。
    """
    root = {
        path[len(prefix)]: blob
        for path, blob in paths.items()
        if len(path) == len(prefix) + 1 and path[: len(prefix)] == prefix
    }
    if "__properties_version1.0" not in root and not any(
        name.startswith("__substg1.0_") for name in root
    ):
        return []
    codepage = _msg_codepage(root)
    subject = " ".join(_msg_property_text(root, 0x0037, codepage).split())
    body = _msg_property_text(root, 0x1000, codepage)
    if not body.strip():
        body = _msg_html_text(root, codepage)
    if not body.strip():
        body = _msg_rtf_text(root)
    lines = [subject] if subject else []
    body_lines = [line.strip() for line in body.splitlines() if line.strip()]
    lines.extend(body_lines)
    has_body = bool(body_lines)
    if depth < _MAX_MSG_DEPTH:
        embedded_prefixes = sorted(
            {
                path[: len(prefix) + 2]
                for path in paths
                if len(path) > len(prefix) + 2
                and path[: len(prefix)] == prefix
                and path[len(prefix)].startswith("__attach_version1.0_")
                and path[len(prefix) + 1] == "__substg1.0_3701000D"
            }
        )
        for embedded in embedded_prefixes:
            if budget[0] <= 0:
                break
            budget[0] -= 1
            sub_lines = _msg_lines(paths, embedded, depth + 1, budget)
            if not sub_lines:
                continue
            has_body = True
            if lines:
                lines.append("")
            lines.extend(sub_lines)
    if not has_body:
        return []
    total = 0
    capped: list[str] = []
    for line in lines:
        capped.append(line[: _MAX_MSG_TEXT_CHARS - total])
        total += len(capped[-1])
        if total >= _MAX_MSG_TEXT_CHARS:
            break
    return capped


def _expand_msg(document: Path) -> list[tuple[str, str]]:
    """展开一个 .msg → [(text, 抽出 txt 的 URL)]。

    与邮件同缓存/封顶口径（ADR-907）：主题
    +正文抽成单个纯文本 .txt 进
    typetype-import-msg 缓存，元数据/附件
    不进正文。坏文件/无正文/超 64MiB 回
    []，调用方按空包口径承接。只读本地文
    件，不执行附件与内嵌对象。
    """
    if document.suffix.lower() not in MSG_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-msg")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    lines = _msg_lines(_cfb_stream_paths(data), (), 0, [_MAX_MSG_EMBEDDED])
    return _finish_text_extract(document, cache, "邮件", lines)


# ---- Visio 绘图展开（ADR-911） ----

# entered 是同步判定：页数/形状数/抽出文字
# 量封顶（同 XPS 口径，超限只取前部）。
_MAX_VISIO_PAGES = 2000
_MAX_VISIO_SHAPES = 100_000
_MAX_VISIO_LINES = 100_000
_MAX_VISIO_TEXT_CHARS = 16_000_000
_VISIO_DEFAULT_PAGE_RE = re.compile(r"^(?:Page|页)[- ]?\d+$")


def _visio_finish(lines: list[str]) -> list[str]:
    """行列表按行数/字符封顶截断（同 XPS）。"""
    out: list[str] = []
    total = 0
    for line in lines:
        total += len(line) + 1
        if total > _MAX_VISIO_TEXT_CHARS or len(out) >= _MAX_VISIO_LINES:
            break
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out


def _visio_shape_lines(root: ElementTree.Element, budget: list[int]) -> list[str]:
    """一页/一个母版的形状文字行（文档序）。

    Shape 的直接 Text 子元素是形状文字（混排
    cp/pp/tp/fld 格式与域标记只留文字，域的
    显示结果在标记后的文本节点里照进）；组合
    形状的嵌套 Shapes 按文档序随后。Del=1
    的已删形状、NoShow=1 的隐藏形状整棵不
    进；形状名/连接点/数据字段/图层名是标识
    不是正文，不进。形状总数封顶（budget）。
    """
    lines: list[str] = []
    stack = [root]
    while stack:
        node = stack.pop()
        if _local_tag(node.tag) == "Shape":
            if budget[0] <= 0:
                break
            budget[0] -= 1
            hidden = node.get("Del") == "1" or any(
                _local_tag(cell.tag) == "Cell"
                and cell.get("N") == "NoShow"
                and (cell.get("V") or "").strip() in ("1", "true")
                for cell in node
            )
            if hidden:
                continue
            for child in node:
                if _local_tag(child.tag) == "Text":
                    text = "".join(child.itertext())
                    text = text.replace(chr(11), chr(10)).replace(chr(13), "")
                    lines.extend(
                        line.strip() for line in text.split(chr(10)) if line.strip()
                    )
                    break
        stack.extend(reversed(list(node)))
    return lines


def _visio_part_order(
    bundle: zipfile.ZipFile,
    names: list[str],
    index_name: str,
    rels_name: str,
    part_re: "re.Pattern[str]",
    budget: list[int],
) -> list[tuple[str, str]]:
    """pages.xml/masters.xml → [(部件名, 显示名)] 页序。

    索引的 Page/Master 元素按文档序，Name 作
    显示名，r:id 经 _rels 指到部件（外部引用
    不跟、越界拒绝同 OFD 单点）；索引缺失/
    坏/指不到部件时回落包内部件自然序、显
    示名为空。重复部件只留一份。
    """
    rels: dict[str, str] = {}
    rels_root = _ofd_xml(bundle, rels_name, budget)
    if rels_root is not None:
        base_dir = posixpath.dirname(posixpath.dirname(rels_name))
        for rel in rels_root:
            if _local_tag(rel.tag) != "Relationship":
                continue
            if rel.get("TargetMode") == "External":
                continue
            rel_id = rel.get("Id") or ""
            target = _ofd_member_path(base_dir, rel.get("Target") or "")
            if rel_id and target:
                rels[rel_id] = target
    ordered: list[tuple[str, str]] = []
    index_root = _ofd_xml(bundle, index_name, budget)
    if index_root is not None:
        for entry in index_root:
            if _local_tag(entry.tag) not in ("Page", "Master"):
                continue
            rel_id = ""
            for key, value in entry.attrib.items():
                if _local_tag(key) == "id":
                    rel_id = value
                    break
            part = rels.get(rel_id, "")
            if part and part in names and part not in [p for p, _n in ordered]:
                name = " ".join((entry.get("Name") or "").split())
                ordered.append((part, name))
    if not ordered:
        ordered = [
            (name, "")
            for name in sorted(
                (n for n in names if part_re.match(n)), key=natural_sort_key
            )
        ]
    return ordered[:_MAX_VISIO_PAGES]


def _visio_lines(bundle: zipfile.ZipFile) -> list[str]:
    """一份 Visio 包 → 标题/作者+逐页形状文字行。

    入口只认 visio/document.xml（根须
    VisioDocument）+ 页部件或母版部件，改扩
    展名的普通 zip/docx 不冒充。页序/页名走
    pages.xml+rels（回落自然序），页名作段
    首（多页必带、单页默认名 Page-1/页-1 不
    带）；无页文字时回落母版（模具 .vssx 的
    内容在母版里，母版名作段首）。批注部件
    visio/comments/*.xml 的 Comment 文字殿
    后。docProps/core.xml 只取 title/creator
    作首行（与正文首行重复去重）。宏部件
    （.vsdm 的 vbaProject.bin）/图片/外部引
    用从不读、不执行。只有标题/页名没有形
    状文字回 []。内部引用越界拒绝、ENTITY
    声明拒绝同 OFD 单点。
    """
    names = [_zip_member_name(info) for info in bundle.infolist()]
    if "visio/document.xml" not in names:
        return []
    budget = [_MAX_ZIP_TOTAL_BYTES]
    document = _ofd_xml(bundle, "visio/document.xml", budget)
    if document is None or _local_tag(document.tag) != "VisioDocument":
        return []
    shape_budget = [_MAX_VISIO_SHAPES]
    sections: list[tuple[str, list[str]]] = []
    for part, page_name in _visio_part_order(
        bundle,
        names,
        "visio/pages/pages.xml",
        "visio/pages/_rels/pages.xml.rels",
        re.compile(r"^visio/pages/page\d+\.xml$"),
        budget,
    ):
        root = _ofd_xml(bundle, part, budget)
        if root is None or _local_tag(root.tag) != "PageContents":
            continue
        lines = _visio_shape_lines(root, shape_budget)
        if lines:
            sections.append((page_name, lines))
    if not sections:
        for part, master_name in _visio_part_order(
            bundle,
            names,
            "visio/masters/masters.xml",
            "visio/masters/_rels/masters.xml.rels",
            re.compile(r"^visio/masters/master\d+\.xml$"),
            budget,
        ):
            root = _ofd_xml(bundle, part, budget)
            if root is None or _local_tag(root.tag) != "MasterContents":
                continue
            lines = _visio_shape_lines(root, shape_budget)
            if lines:
                sections.append((master_name, lines))
    if not sections:
        return []
    all_lines: list[str] = []
    for name, lines in sections:
        head = name
        if head and len(sections) == 1 and _VISIO_DEFAULT_PAGE_RE.match(head):
            head = ""
        if head == lines[0]:
            head = ""
        if all_lines:
            all_lines.append("")
        if head:
            all_lines.append(head)
            all_lines.append("")
        all_lines.extend(lines)
    comments: list[str] = []
    for name in sorted(
        (n for n in names if re.match(r"^visio/comments/[^/]+\.xml$", n)),
        key=natural_sort_key,
    ):
        root = _ofd_xml(bundle, name, budget)
        if root is None:
            continue
        for node in root.iter():
            if _local_tag(node.tag) != "Comment":
                continue
            text = node.get("Text") or "".join(node.itertext())
            comments.extend(
                line.strip()
                for line in text.replace(chr(13), "").split(chr(10))
                if line.strip()
            )
    if comments:
        all_lines.append("")
        all_lines.extend(comments)
    title = ""
    author = ""
    core = _ofd_xml(bundle, "docProps/core.xml", budget)
    if core is not None:
        for field in core:
            field_tag = _local_tag(field.tag)
            value = " ".join("".join(field.itertext()).split())
            if field_tag == "title" and not title:
                title = value
            elif field_tag == "creator" and not author:
                author = value
    head = [value for value in (title, author) if value and value != all_lines[0]]
    return _visio_finish(head + ([""] if head else []) + all_lines)


def _expand_visio(document: Path) -> list[tuple[str, str]]:
    """展开一个 Visio 绘图 → [(text, URL)]。

    与 XPS 同缓存/封顶口径（ADR-911）：标题/
    作者+逐页形状文字抽成单个纯文本 .txt 进
    typetype-import-visio 缓存，图片/宏/外部
    引用不进正文。坏包/无形状文字/加密回
    []，调用方按空包承接。只读本地文件，
    不执行宏与内嵌对象。
    """
    if document.suffix.lower() not in VISIO_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-visio")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        return []
    with bundle:
        lines = _visio_lines(bundle)
    return _finish_text_extract(document, cache, "绘图", lines)


# ---- 图表展开（ADR-912） ----

# entered 是同步判定：页数/元素数/抽出文字
# 量封顶（同 Visio 口径，超限只取前部）。
_MAX_DIAGRAM_PAGES = 2000
_MAX_DIAGRAM_ELEMENTS = 100_000
_MAX_DIAGRAM_LINES = 100_000
_MAX_DIAGRAM_TEXT_CHARS = 16_000_000
_DIAGRAM_DEFAULT_PAGE_RE = re.compile(r"^(?:Page|页)[- ]?\d+$")


def _diagram_finish(lines: list[str]) -> list[str]:
    """行列表按行数/字符封顶截断（同 Visio）。"""
    out: list[str] = []
    total = 0
    for line in lines:
        total += len(line) + 1
        if total > _MAX_DIAGRAM_TEXT_CHARS or len(out) >= _MAX_DIAGRAM_LINES:
            break
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out


def _diagram_label_lines(value: str) -> list[str]:
    """一个标签值 → 纯文本行。

    draw.io 标签是 HTML 片段（div/br 分行、
    font/b 只留文字），复用网页抽取器；纯文
    本标签同路。占位符 %name% 是 draw.io 的
    属性引用、不是正文，整段占位不进。
    """
    lines = []
    for line in _html_fragment_lines(value):
        cleaned = line.strip()
        if cleaned and not re.fullmatch(r"%[^%]+%", cleaned):
            lines.append(cleaned)
    return lines


def _drawio_model_lines(model: ElementTree.Element, budget: list[int]) -> list[str]:
    """一页 mxGraphModel → 形状/连线标签行。

    mxCell 的 value 是标签（顶点与连线同
    口径）；object/UserObject 包裹时 label
    属性是标签、与 value 不同时随后。隐藏
    层/隐藏形状（visible=0）连同其子孙整
    棵不进；样式/几何/链接/自定义属性不是
    正文，不进。元素总数封顶（budget）。
    """
    cells: list[tuple[ElementTree.Element, str]] = []
    wrapped: set[int] = set()
    for node in model.iter():
        if _local_tag(node.tag) in ("object", "UserObject"):
            label = node.get("label") or ""
            for child in node:
                if _local_tag(child.tag) == "mxCell":
                    cells.append((child, label))
                    wrapped.add(id(child))
        elif _local_tag(node.tag) == "mxCell" and id(node) not in wrapped:
            cells.append((node, ""))
    hidden: set[str] = set()
    changed = True
    while changed:
        changed = False
        for cell, _label in cells:
            cell_id = cell.get("id") or ""
            if not cell_id or cell_id in hidden:
                continue
            if cell.get("visible") == "0" or (cell.get("parent") or "") in hidden:
                hidden.add(cell_id)
                changed = True
    lines: list[str] = []
    for cell, label in cells:
        if budget[0] <= 0:
            break
        budget[0] -= 1
        if (cell.get("id") or "") in hidden:
            continue
        seen: list[str] = []
        for value in (label, cell.get("value") or ""):
            for line in _diagram_label_lines(value):
                if line not in seen:
                    seen.append(line)
                    lines.append(line)
    return lines


def _drawio_page_model(diagram: ElementTree.Element) -> ElementTree.Element | None:
    """一个 diagram 页 → mxGraphModel 根。

    未压缩形是子元素；压缩形是文本内容：
    base64(raw deflate(url 编码的 XML))，
    stdlib 有界解（解出量封顶 64MiB，防
    膨胀）。解不开回 None。
    """
    for child in diagram:
        if _local_tag(child.tag) == "mxGraphModel":
            return child
    payload = "".join(diagram.itertext()).strip()
    if not payload:
        return None
    try:
        compressed = base64.b64decode(payload, validate=True)
        inflater = zlib.decompressobj(-15)
        raw = inflater.decompress(compressed, _MAX_ZIP_MEMBER_BYTES + 1)
    except (ValueError, zlib.error):
        return None
    if len(raw) > _MAX_ZIP_MEMBER_BYTES:
        return None
    try:
        text = unquote(raw.decode("utf-8"))
    except UnicodeDecodeError:
        return None
    return _parse_outline_xml(text.encode("utf-8"))


def _drawio_lines(data: bytes) -> list[str]:
    """一份 draw.io 文件 → 逐页标签行。

    入口只认 mxfile 根（diagram 页）或裸
    mxGraphModel 根，改扩展名的普通 XML
    不冒充。页名作段首（多页必带、单页默
    认名 Page-1/页-1 不带，同 Visio）。只有
    页名没有标签回 []。ENTITY 声明拒绝、
    GBK 编码声明回落同大纲单点。
    """
    root = _parse_outline_xml(data)
    if root is None:
        return []
    budget = [_MAX_DIAGRAM_ELEMENTS]
    sections: list[tuple[str, list[str]]] = []
    if _local_tag(root.tag) == "mxGraphModel":
        lines = _drawio_model_lines(root, budget)
        if lines:
            sections.append(("", lines))
    elif _local_tag(root.tag) == "mxfile":
        for diagram in root:
            if _local_tag(diagram.tag) != "diagram":
                continue
            if len(sections) >= _MAX_DIAGRAM_PAGES:
                break
            model = _drawio_page_model(diagram)
            if model is None or _local_tag(model.tag) != "mxGraphModel":
                continue
            lines = _drawio_model_lines(model, budget)
            if lines:
                name = " ".join((diagram.get("name") or "").split())
                sections.append((name, lines))
    else:
        return []
    if not sections:
        return []
    all_lines: list[str] = []
    for name, lines in sections:
        head = name
        if head and len(sections) == 1 and _DIAGRAM_DEFAULT_PAGE_RE.match(head):
            head = ""
        if head == lines[0]:
            head = ""
        if all_lines:
            all_lines.append("")
        if head:
            all_lines.append(head)
            all_lines.append("")
        all_lines.extend(lines)
    return _diagram_finish(all_lines)


def _excalidraw_lines(data: bytes) -> list[str]:
    """一份 Excalidraw 文件 → 文字元素行。

    入口只认 type=excalidraw + elements 列
    表，普通 JSON 不冒充。文字元素按元素
    序（画布层叠序）取 text（容器标签也
    是独立文字元素，照进），frame 名是可
    见标题照进；已删元素（isDeleted）不
    进，图片/文件数据与样式不读。只有
    frame 名没有文字回 []。
    """
    try:
        document = bounded_json_loads(decode_local_text(data))
    except (ValueError, UnicodeDecodeError):
        return []
    if not isinstance(document, dict) or document.get("type") != "excalidraw":
        return []
    elements = document.get("elements")
    if not isinstance(elements, list):
        return []
    lines: list[str] = []
    has_text = False
    for element in elements[:_MAX_DIAGRAM_ELEMENTS]:
        if not isinstance(element, dict) or element.get("isDeleted"):
            continue
        kind = element.get("type")
        if kind == "text":
            value = element.get("text")
            if not isinstance(value, str) or not value.strip():
                value = element.get("originalText")
            if isinstance(value, str):
                cleaned = [line.strip() for line in value.splitlines() if line.strip()]
                if cleaned:
                    has_text = True
                    lines.extend(cleaned)
        elif kind == "frame":
            name = element.get("name")
            if isinstance(name, str) and name.strip():
                lines.append(" ".join(name.split()))
    if not has_text:
        return []
    return _diagram_finish(lines)


def _svg_hidden(node: ElementTree.Element) -> bool:
    """SVG 元素是否隐藏（display/visibility）。"""
    if node.get("display") == "none" or node.get("visibility") == "hidden":
        return True
    style = re.sub(r"\s+", "", (node.get("style") or "").lower())
    return "display:none" in style or "visibility:hidden" in style


def _svg_text_lines(node: ElementTree.Element) -> list[str]:
    """一个 SVG text 元素 → 行。

    tspan 带 x/y/dy 定位是新行（导出工具的
    逐行形），行内 tspan 拼接；title/desc/
    script/style 子树是提示与代码，不进。
    """
    segments: list[str] = [""]
    stack: list[tuple[ElementTree.Element, bool]] = [(node, False)]
    order: list[tuple[str, bool]] = []
    while stack:
        current, is_tail = stack.pop()
        if is_tail:
            order.append((current.tail or "", False))
            continue
        tag = _local_tag(current.tag)
        if current is not node and tag in ("title", "desc", "script", "style"):
            order.append((current.tail or "", False))
            continue
        starts_line = (
            current is not node
            and tag in ("tspan", "textPath")
            and any(current.get(attr) for attr in ("x", "y", "dy"))
        )
        order.append((current.text or "", starts_line))
        stack.append((current, True))
        stack.extend((child, False) for child in reversed(list(current)))
    for text, starts_line in order:
        if starts_line and segments[-1].strip():
            segments.append("")
        segments[-1] += text
    return [" ".join(segment.split()) for segment in segments if segment.split()]


def _svg_lines(data: bytes) -> list[str]:
    """一份 SVG 文件 → 标题/说明+文字行。

    入口只认 svg 根，改扩展名的普通 XML
    不冒充。根级 title/desc 作首行（与正
    文首行重复去重），text 元素按文档序，
    foreignObject 的 HTML 文字照进；defs/
    script/style/metadata 与隐藏子树整棵
    不进，图片/链接地址不读。只有标题/
    说明没有文字回 []。
    """
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) != "svg":
        return []
    head: list[str] = []
    for child in root:
        if _local_tag(child.tag) in ("title", "desc"):
            value = " ".join("".join(child.itertext()).split())
            if value and value not in head:
                head.append(value)
    lines: list[str] = []
    budget = [_MAX_DIAGRAM_ELEMENTS]
    stack = [root]
    while stack:
        node = stack.pop()
        if budget[0] <= 0:
            break
        budget[0] -= 1
        tag = _local_tag(node.tag)
        if node is not root and (
            tag in ("defs", "script", "style", "metadata", "title", "desc")
            or _svg_hidden(node)
        ):
            continue
        if tag == "text":
            lines.extend(_svg_text_lines(node))
            continue
        if tag == "foreignObject":
            for line in _html_fragment_lines("".join(node.itertext())):
                if line.strip():
                    lines.append(line.strip())
            continue
        stack.extend(reversed(list(node)))
    if not lines:
        return []
    head = [value for value in head if value != lines[0]]
    return _diagram_finish(head + ([""] if head else []) + lines)


def _expand_diagram(document: Path) -> list[tuple[str, str]]:
    """展开一个图表 → [(text, URL)]。

    与 Visio 同缓存/封顶口径（ADR-912）：
    draw.io/Excalidraw/SVG 的标签文字抽成
    单个纯文本 .txt 进 typetype-import-
    diagram 缓存，脚本/样式/图片数据不进
    正文。.svgz 先有界 gzip 解。坏文件/无
    标签文字回 []，调用方按空包承接。只读
    本地文件，不执行脚本与内嵌对象。
    """
    suffix = document.suffix.lower()
    if suffix not in DIAGRAM_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-diagram")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    if suffix == ".svgz":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as source:
                data = source.read(_MAX_ZIP_MEMBER_BYTES + 1)
        except (OSError, EOFError, zlib.error):
            return []
        if len(data) > _MAX_ZIP_MEMBER_BYTES:
            return []
        lines = _svg_lines(data)
    elif suffix in (".drawio", ".dio"):
        lines = _drawio_lines(data)
    elif suffix == ".excalidraw":
        lines = _excalidraw_lines(data)
    else:
        lines = _svg_lines(data)
    return _finish_text_extract(document, cache, "图表", lines)


_MAX_DXF_PAIRS = 4_000_000
_MAX_DXF_ENTITIES = 100_000
_MAX_DXF_LINES = 100_000
_MAX_DXF_TEXT_CHARS = 16_000_000
# $DWGCODEPAGE → Python 编解码名（ADR-913）：
# R2007 前的 DXF 按图纸代码页存字节，中文图
# 纸常见 ANSI_936；未登记/缺失回落 gb18030
# （decode_local_text 同口径）。
_DXF_CODEPAGES = {
    "ANSI_874": "cp874",
    "ANSI_932": "cp932",
    "ANSI_936": "gb18030",
    "ANSI_949": "cp949",
    "ANSI_950": "big5",
    "ANSI_1250": "cp1250",
    "ANSI_1251": "cp1251",
    "ANSI_1252": "cp1252",
    "ANSI_1253": "cp1253",
    "ANSI_1254": "cp1254",
    "ANSI_1255": "cp1255",
    "ANSI_1256": "cp1256",
    "ANSI_1257": "cp1257",
    "ANSI_1258": "cp1258",
}
_DXF_TEXT_ENTITIES = {"TEXT", "MTEXT", "ATTRIB", "DIMENSION", "MLEADER"}
_DXF_COLLECT = _DXF_TEXT_ENTITIES | {"SECTION", "TABLE", "LAYER", "BLOCK"}
_DXF_PERCENT_RE = re.compile(r"%%(\d{3}|.)")
_DXF_CODEPAGE_RE = re.compile(rb"\$DWGCODEPAGE[^\n]*\n\s*3\s*\n\s*([A-Za-z0-9_-]+)")


def _dxf_finish(lines: list[str]) -> list[str]:
    """行列表按行数/字符封顶截断（同图表）。"""
    out: list[str] = []
    total = 0
    for line in lines:
        total += len(line) + 1
        if total > _MAX_DXF_TEXT_CHARS or len(out) >= _MAX_DXF_LINES:
            break
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out


def _dxf_decode(data: bytes) -> str | None:
    """DXF 字节 → 文本；二进制 DXF/解不出回 None。

    二进制 DXF 有固定哨兵头，不认（同 .dwg
    专有二进制，无 stdlib 解码）。UTF-16/32
    BOM 走本地文本单点；其余先严格 UTF-8
    （R2007 起 DXF 恒 UTF-8），失败按
    $DWGCODEPAGE 声明的代码页解、坏字节替
    换不拖垮整图。解出 NUL 视为改名二进制，
    不冒充图纸。
    """
    if data.startswith(b"AutoCAD Binary DXF"):
        return None
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            text = decode_local_text(data)
        except UnicodeDecodeError:
            return None
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            match = _DXF_CODEPAGE_RE.search(data)
            declared = (
                match.group(1).decode("ascii", "replace").upper() if match else ""
            )
            codec = _DXF_CODEPAGES.get(declared, "gb18030")
            text = data.decode(codec, errors="replace")
    if "\x00" in text:
        return None
    return text


def _dxf_strip_fields(value: str) -> str:
    """字段表达式 %<...>% 整段剥（可嵌套）。

    显示值不在文件里（须 CAD 求值），剥掉
    不冒充；嵌套按 %< 与 >% 配对计数，未闭
    合的尾段一并剥。
    """
    out: list[str] = []
    index = 0
    while True:
        start = value.find("%<", index)
        if start < 0:
            out.append(value[index:])
            break
        out.append(value[index:start])
        depth = 1
        cursor = start + 2
        while cursor < len(value) and depth:
            if value.startswith("%<", cursor):
                depth += 1
                cursor += 2
            elif value.startswith(">%", cursor):
                depth -= 1
                cursor += 2
            else:
                cursor += 1
        index = cursor
    return "".join(out)


def _dxf_percent(match: re.Match) -> str:
    """%% 控制码 → 显示字符（ADR-913）。

    %%c 直径、%%d 度、%%p 正负号、%%% 百分
    号本身、%%nnn 三位十进制字符码；%%u/
    %%o/%%k 是下划线/上划线/删除线开关，不
    是正文；其余未知码原样留。
    """
    code = match.group(1)
    if code.isdigit():
        value = int(code)
        return chr(value) if 32 <= value < 256 else ""
    return {
        "c": "⌀",
        "C": "⌀",
        "d": "°",
        "D": "°",
        "p": "±",
        "P": "±",
        "%": "%",
        "u": "",
        "U": "",
        "o": "",
        "O": "",
        "k": "",
        "K": "",
    }.get(code, "%%" + code)


def _dxf_clean_line(value: str) -> str:
    """一行标注文字清洗：%% 码展开、控制符去。

    字段表达式 %<...>% 在调用方先剥（其内含
    反斜杠，须在格式扫描前去掉）。
    """
    cleaned = _DXF_PERCENT_RE.sub(_dxf_percent, value)
    return "".join(ch for ch in cleaned if ch.isprintable() or ch == " ").strip()


def _dxf_inline_lines(value: str) -> list[str]:
    """TEXT/ATTRIB 单行文字 → 0/1 行。

    \\U+XXXX 是旧图纸的 Unicode 转义、\\M+nXXXX
    是 MIF 转义（代码页索引不可靠，整段剥）；
    字段表达式的显示值不在文件里，剥掉不冒
    充。%% 码同 _dxf_clean_line。
    """
    value = _dxf_strip_fields(value)
    value = re.sub(
        r"\\U\+([0-9A-Fa-f]{4})",
        lambda m: chr(int(m.group(1), 16)) if int(m.group(1), 16) >= 32 else "",
        value,
    )
    value = re.sub(r"\\M\+[0-9A-Fa-f]{5}", "", value)
    line = _dxf_clean_line(value)
    return [line] if line else []


def _dxf_mtext_lines(value: str) -> list[str]:
    """MTEXT 格式串 → 纯文本行（ADR-913）。

    \\P/\\X 分行、\\~ 空格、\\\\/\\{/\\} 字面、
    \\L/\\O/\\K 等开关剥、\\S 分式/公差堆叠写
    成 a/b、带参格式（字体/字高/颜色/对齐/
    段落等 \\f…; 形）整段剥、分组花括号剥
    壳留字、\\U+XXXX 转义展开、字段表达式
    先剥。未知转义留字符本身。
    """
    value = _dxf_strip_fields(value)
    out: list[str] = []
    index = 0
    while index < len(value):
        char = value[index]
        if char in "{}":
            index += 1
            continue
        if char != "\\" or index + 1 >= len(value):
            out.append(char)
            index += 1
            continue
        code = value[index + 1]
        if code in "PX":
            out.append("\n")
            index += 2
        elif code == "~":
            out.append(" ")
            index += 2
        elif code in "\\{}":
            out.append(code)
            index += 2
        elif code in "LlOoKk":
            index += 2
        elif code == "S":
            end = value.find(";", index + 2)
            stacked = value[index + 2 : end if end >= 0 else len(value)]
            for separator in "^#/":
                if separator in stacked:
                    head, _, tail = stacked.partition(separator)
                    stacked = f"{head}/{tail}"
                    break
            out.append(stacked)
            index = end + 1 if end >= 0 else len(value)
        elif code == "U" and re.match(
            r"\+[0-9A-Fa-f]{4}", value[index + 2 : index + 7]
        ):
            point = int(value[index + 3 : index + 7], 16)
            if point >= 32:
                out.append(chr(point))
            index += 7
        elif code == "M" and re.match(
            r"\+[0-9A-Fa-f]{5}", value[index + 2 : index + 8]
        ):
            index += 8
        elif code in "fFHWQTCcAp":
            end = value.find(";", index + 2)
            index = end + 1 if end >= 0 else len(value)
        else:
            out.append(code)
            index += 2
    lines = []
    for line in "".join(out).split("\n"):
        cleaned = _dxf_clean_line(line)
        if cleaned:
            lines.append(cleaned)
    return lines


def _dxf_entity_lines(entity_type: str, codes: list[tuple[int, str]]) -> list[str]:
    """一个标注实体 → 纯文本行（ADR-913）。

    TEXT/ATTRIB 取组码 1（ATTRIB 隐形标志
    70 位 1 不进、标签名组码 2 不是正文）；
    MTEXT 组码 3 分片与组码 1 按序拼接后剥
    格式；DIMENSION 只认组码 1 覆盖文字，
    空/<> 是实测值不在文件里、不冒充，覆盖
    串里的 <> 占位去掉；MLEADER 引线文字在
    组码 304。ATTDEF 默认值是模板占位、实
    际值在 ATTRIB，不在此列。
    """
    values: dict[int, list[str]] = {}
    for code, value in codes:
        values.setdefault(code, []).append(value)
    if entity_type == "ATTRIB":
        flags = values.get(70, ["0"])[0].strip()
        if flags.lstrip("-").isdigit() and int(flags) & 1:
            return []
    if entity_type in ("TEXT", "ATTRIB"):
        return _dxf_inline_lines(values.get(1, [""])[0])
    if entity_type == "MTEXT":
        joined = "".join(value for code, value in codes if code in (1, 3))
        return _dxf_mtext_lines(joined)
    if entity_type == "DIMENSION":
        override = values.get(1, [""])[0]
        if override.strip() in ("", "<>"):
            return []
        return _dxf_mtext_lines(override.replace("<>", ""))
    if entity_type == "MLEADER":
        lines: list[str] = []
        for value in values.get(304, []):
            lines.extend(_dxf_mtext_lines(value))
        return lines
    return []


def _dxf_lines(data: bytes) -> list[str]:
    """DXF 字节 → 标注文字行（ADR-913）。

    组码/值成对流式扫：TABLES 的 LAYER 表先
    登记关闭（颜色负）/冻结（标志位 1）的
    图层，其上标注与隐形实体（组码 60=1）
    整棵不进（同图表隐藏层口径）；BLOCKS 只
    取具名块定义里的标注（图框标签/图章文
    字），匿名块（*Model_Space/*D 尺寸块等）
    与外部参照块不进、免与 ENTITIES 重复；
    ENTITIES 按文件序取模型/图纸空间标注。
    没有 BLOCKS/ENTITIES 段不认是图纸；组
    码对/实体/行/字符封顶，超限只取前部。
    """
    text = _dxf_decode(data)
    if text is None:
        return []
    raw_lines = re.split(r"\r\n|\r|\n", text)
    hidden_layers: set[str] = set()
    lines: list[str] = []
    total_chars = 0
    section: str | None = None
    table_name: str | None = None
    block_ok = False
    saw_drawing_section = False
    entity_type: str | None = None
    entity_codes: list[tuple[int, str]] | None = None
    entities_seen = 0

    def first_value(codes: list[tuple[int, str]], wanted: int) -> str:
        for code, value in codes:
            if code == wanted:
                return value
        return ""

    def flush() -> None:
        nonlocal section, table_name, block_ok, saw_drawing_section
        nonlocal total_chars, entities_seen
        if entity_type is None:
            return
        codes = entity_codes or []
        if entity_type == "SECTION":
            section = first_value(codes, 2).strip().upper() or None
            if section in ("BLOCKS", "ENTITIES"):
                saw_drawing_section = True
            return
        if entity_type == "ENDSEC":
            section = None
            table_name = None
            block_ok = False
            return
        if section == "TABLES" and entity_type == "TABLE":
            table_name = first_value(codes, 2).strip().upper() or None
            return
        if section == "TABLES" and entity_type == "ENDTAB":
            table_name = None
            return
        if section == "TABLES" and table_name == "LAYER":
            if entity_type == "LAYER":
                name = first_value(codes, 2).strip()
                flags = first_value(codes, 70).strip()
                color = first_value(codes, 62).strip()
                frozen = flags.lstrip("-").isdigit() and int(flags) & 1
                off = color.lstrip("-").isdigit() and int(color) < 0
                if name and (frozen or off):
                    hidden_layers.add(name)
            return
        if section == "BLOCKS" and entity_type == "BLOCK":
            name = first_value(codes, 2).strip()
            flags = first_value(codes, 70).strip()
            xref = flags.lstrip("-").isdigit() and int(flags) & 0x0C
            block_ok = bool(name) and not name.startswith("*") and not xref
            return
        if section == "BLOCKS" and entity_type == "ENDBLK":
            block_ok = False
            return
        if entity_type not in _DXF_TEXT_ENTITIES:
            return
        if section == "BLOCKS" and not block_ok:
            return
        if section not in ("BLOCKS", "ENTITIES"):
            return
        entities_seen += 1
        if entities_seen > _MAX_DXF_ENTITIES:
            return
        layer = first_value(codes, 8).strip() or "0"
        if layer in hidden_layers:
            return
        visibility = first_value(codes, 60).strip()
        if visibility == "1":
            return
        for line in _dxf_entity_lines(entity_type, codes):
            lines.append(line)
            total_chars += len(line) + 1

    pair_count = 0
    index = 0
    while index + 1 < len(raw_lines):
        if pair_count >= _MAX_DXF_PAIRS:
            break
        if len(lines) >= _MAX_DXF_LINES or total_chars > _MAX_DXF_TEXT_CHARS:
            break
        code_text = raw_lines[index].strip()
        value = raw_lines[index + 1]
        index += 2
        pair_count += 1
        if not code_text.lstrip("-").isdigit():
            # 组码行不是整数：结构已坏，停在已
            # 收集部分（无图纸段时下方回空）。
            break
        code = int(code_text)
        if code == 0:
            flush()
            entity_type = value.strip().upper()
            entity_codes = [] if entity_type in _DXF_COLLECT else None
            if entity_type == "EOF":
                break
            continue
        if entity_codes is not None:
            entity_codes.append((code, value))
    flush()
    if not saw_drawing_section:
        return []
    return _dxf_finish(lines)


def _expand_dxf(document: Path) -> list[tuple[str, str]]:
    """展开一个 .dxf → [(text, URL)]。

    与图表同缓存/封顶口径（ADR-913）：CAD
    图纸标注文字抽成单个纯文本 .txt 进
    typetype-import-dxf 缓存，几何/样式/图
    块引用不进正文。二进制 DXF/坏文件/无标
    注文字回 []，调用方按空包承接。只读本
    地文件，不执行内嵌对象与字段表达式。
    """
    if document.suffix.lower() not in DXF_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-dxf")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    return _finish_text_extract(document, cache, "图纸", _dxf_lines(data))


# ---- 地理标注展开（ADR-914） ----

# entered 是同步判定：地标/航点数与抽出
# 文字量封顶（同 CAD 图纸实体口径，超限
# 只取前部）。坐标点再多也不进正文，封顶
# 只数带文字的要素。
_MAX_GEO_FEATURES = 100_000
_MAX_GEO_TEXT_CHARS = 16_000_000

# KML 要素：带名称/说明的地理对象。
# NetworkLink 只取本地写下的名称与说明，
# 其 href 从不抓取（零服务器铁律）。
_KML_FEATURE_TAGS = {
    "Placemark",
    "GroundOverlay",
    "PhotoOverlay",
    "ScreenOverlay",
    "NetworkLink",
}
_KML_CONTAINER_TAGS = {"Document", "Folder"}
# KML 里不是正文的子树：样式模板（含气球
# 模板文字）、视角、区域、时间、巡游脚本
# 与几何坐标整棵不进。
_KML_SKIP_TAGS = {
    "Style",
    "StyleMap",
    "Schema",
    "LookAt",
    "Camera",
    "Region",
    "TimeSpan",
    "TimeStamp",
    "Tour",
    "Playlist",
    "Point",
    "LineString",
    "LinearRing",
    "Polygon",
    "MultiGeometry",
    "Model",
    "Track",
    "MultiTrack",
    "Icon",
    "Link",
    "Url",
    "hotSpot",
    "ViewVolume",
    "ImagePyramid",
    "LatLonBox",
    "LatLonQuad",
}


def _geo_child_text(elem: ElementTree.Element, tag: str) -> str:
    """直属子元素文字（同名取首个），无则空串。"""
    for child in elem:
        if _local_tag(child.tag) == tag:
            return "".join(child.itertext())
    return ""


def _geo_name_line(elem: ElementTree.Element) -> str:
    return " ".join(_geo_child_text(elem, "name").split())


def _geo_visible(elem: ElementTree.Element) -> bool:
    """visibility=0/false 的要素与容器整棵不进。

    文件夹 open=0 只是折叠、不是隐藏，照进。
    """
    value = _geo_child_text(elem, "visibility").strip().lower()
    return value not in {"0", "false"}


def _geo_desc_lines(text: str) -> list[str]:
    """说明文字 → 行：HTML 说明走网页抽取器。

    KML description 常是 CDATA 包的 HTML 片
    段（表格/链接/图片），抽纯文本行、链接
    地址与图片不进；纯文本说明按行保留。
    """
    if "<" in text and ">" in text:
        return [line.strip() for line in _html_fragment_lines(text) if line.strip()]
    return [line.strip() for line in text.splitlines() if line.strip()]


def _kml_extended_lines(elem: ElementTree.Element) -> list[str]:
    """ExtendedData 属性 → 「名：值」行。

    Data 取 displayName（无则 name 属性）配
    value；SchemaData/SimpleData 取 name 属
    性配文字。无值的属性不进。
    """
    lines: list[str] = []
    for child in elem:
        if _local_tag(child.tag) != "ExtendedData":
            continue
        for item in child:
            tag = _local_tag(item.tag)
            if tag == "Data":
                label = " ".join(
                    _geo_child_text(item, "displayName").split()
                ) or " ".join((item.get("name") or "").split())
                value = " ".join(_geo_child_text(item, "value").split())
            elif tag == "SchemaData":
                for simple in item:
                    if _local_tag(simple.tag) != "SimpleData":
                        continue
                    label = " ".join((simple.get("name") or "").split())
                    value = " ".join("".join(simple.itertext()).split())
                    if value:
                        lines.append(f"{label}：{value}" if label else value)
                continue
            else:
                continue
            if value:
                lines.append(f"{label}：{value}" if label else value)
    return lines


def _kml_feature_block(elem: ElementTree.Element) -> list[str]:
    """一个 KML 要素 → 名称/地址/说明/属性行。"""
    block: list[str] = []
    name = _geo_name_line(elem)
    if name:
        block.append(name)
    for tag in ("address", "phoneNumber"):
        value = " ".join(_geo_child_text(elem, tag).split())
        if value:
            block.append(value)
    desc = _geo_desc_lines(_geo_child_text(elem, "description"))
    if not desc:
        # snippet 是说明的预览摘要：无说明时
        # 才进，避免与说明重复。
        desc = _geo_desc_lines(_geo_child_text(elem, "snippet"))
    block.extend(desc)
    block.extend(_kml_extended_lines(elem))
    return block


def _geo_flatten(blocks: list[list[str]]) -> list[str]:
    """块列表 → 行（块间空一行，文字量封顶）。"""
    lines: list[str] = []
    total = 0
    for block in blocks:
        if lines:
            lines.append("")
            total += 1
        for line in block:
            lines.append(line)
            total += len(line) + 1
            if total > _MAX_GEO_TEXT_CHARS:
                return lines
    return lines


def _kml_lines(data: bytes) -> list[str]:
    """一份 KML 字节 → 地标名称与说明行。

    只认 kml 根（改扩展名的 XML 不冒充）；
    Document/Folder 名称与说明作段首、其下
    无可见要素时不留孤标题；要素按文件序
    进，隐藏（visibility=0）整棵不进；样
    式/视角/坐标/网络链接不进。只有容器
    标题、要素只有坐标的回 []。ENTITY 声
    明拒绝、GBK 编码声明回落同大纲 XML
    单点。
    """
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) != "kml":
        return []
    blocks: list[list[str]] = []
    features = [0]

    def walk(elem: ElementTree.Element) -> bool:
        found = False
        for child in elem:
            tag = _local_tag(child.tag)
            if tag in _KML_SKIP_TAGS:
                continue
            if tag in _KML_CONTAINER_TAGS:
                if not _geo_visible(child):
                    continue
                mark = len(blocks)
                heading: list[str] = []
                name = _geo_name_line(child)
                if name:
                    heading.append(name)
                heading.extend(_geo_desc_lines(_geo_child_text(child, "description")))
                if heading:
                    blocks.append(heading)
                if walk(child):
                    found = True
                else:
                    del blocks[mark:]
                continue
            if tag in _KML_FEATURE_TAGS:
                if features[0] >= _MAX_GEO_FEATURES:
                    continue
                if not _geo_visible(child):
                    continue
                block = _kml_feature_block(child)
                if block:
                    blocks.append(block)
                    features[0] += 1
                    found = True
                continue
            if walk(child):
                found = True
        return found

    if not walk(root) or not features[0]:
        return []
    return _geo_flatten(blocks)


def _gpx_point_block(elem: ElementTree.Element) -> list[str]:
    """一个 GPX 航点/路线/轨迹 → 名称说明行。

    取 name/cmt/desc 与 link 的文字标签；
    坐标/高程/时间/符号/类型/来源与
    extensions 厂商扩展不进。
    """
    block: list[str] = []
    name = _geo_name_line(elem)
    if name:
        block.append(name)
    for tag in ("cmt", "desc"):
        block.extend(_geo_desc_lines(_geo_child_text(elem, tag)))
    for child in elem:
        if _local_tag(child.tag) == "link":
            label = " ".join(_geo_child_text(child, "text").split())
            if label:
                block.append(label)
    return block


def _gpx_lines(data: bytes) -> list[str]:
    """一份 GPX 字节 → 航点/路线/轨迹文字行。

    只认 gpx 根；metadata 名称与说明作段
    首（无航点文字时不冒充）；wpt 按文件
    序、rte 后跟其 rtept、trk 后跟各
    trkseg 的 trkpt（无文字的轨迹点不进，
    坐标串不冒充正文）。只有 metadata、
    只有坐标的回 []。
    """
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) != "gpx":
        return []
    header: list[str] = []
    blocks: list[list[str]] = []
    features = 0
    for child in root:
        tag = _local_tag(child.tag)
        if tag == "metadata":
            name = _geo_name_line(child)
            if name:
                header.append(name)
            header.extend(_geo_desc_lines(_geo_child_text(child, "desc")))
            continue
        if tag == "wpt":
            if features >= _MAX_GEO_FEATURES:
                continue
            block = _gpx_point_block(child)
            if block:
                blocks.append(block)
                features += 1
            continue
        if tag in {"rte", "trk"}:
            if features >= _MAX_GEO_FEATURES:
                continue
            block = _gpx_point_block(child)
            if block:
                blocks.append(block)
                features += 1
            points: list[ElementTree.Element] = []
            if tag == "rte":
                points = [c for c in child if _local_tag(c.tag) == "rtept"]
            else:
                for seg in child:
                    if _local_tag(seg.tag) == "trkseg":
                        points.extend(c for c in seg if _local_tag(c.tag) == "trkpt")
            for point in points:
                if features >= _MAX_GEO_FEATURES:
                    break
                point_block = _gpx_point_block(point)
                if point_block:
                    blocks.append(point_block)
                    features += 1
            continue
    if not blocks:
        return []
    if header:
        blocks.insert(0, header)
    return _geo_flatten(blocks)


def _kmz_kml_bytes(document: Path) -> bytes | None:
    """KMZ 包 → 主 KML 字节（doc.kml 优先）。

    无 doc.kml 时取自然序首个 .kml 成员；
    隐藏段与 __MACOSX 资源叉不算，加密/
    超 64MiB 成员不读，图片等其余成员从
    不打开。
    """
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        return None
    with bundle:
        names = []
        for info in bundle.infolist():
            name = _zip_member_name(info)
            parts = name.replace("\\", "/").split("/")
            if name.endswith("/") or any(
                part.startswith(".") or part == "__MACOSX" for part in parts
            ):
                continue
            if name.lower().endswith(".kml"):
                names.append(name)
        if not names:
            return None
        main = next(
            (n for n in names if n.replace("\\", "/").lower() == "doc.kml"),
            None,
        )
        chosen = main or sorted(names, key=natural_sort_key)[0]
        return _epub_member_bytes(bundle, chosen, _MAX_ZIP_MEMBER_BYTES)


def _expand_geo(document: Path) -> list[tuple[str, str]]:
    """展开一个 .kml/.kmz/.gpx → [(text, URL)]。

    与 CAD 图纸同缓存/封顶口径（ADR-914）：
    地标与航点名称说明抽成单个纯文本 .txt
    进 typetype-import-geo 缓存，坐标/样式/
    网络链接不进正文。坏文件/无名称说明回
    []，调用方按空包承接。只读本地文件，
    不抓取 NetworkLink 等远程地址。
    """
    suffix = document.suffix.lower()
    if suffix not in GEO_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-geo")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    if suffix == ".kmz":
        data = _kmz_kml_bytes(document)
        if data is None:
            return []
        lines = _kml_lines(data)
    else:
        try:
            data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
        except OSError:
            return []
        lines = _kml_lines(data) if suffix == ".kml" else _gpx_lines(data)
    return _finish_text_extract(document, cache, "地理标注", lines)


# ---- 播放列表展开（ADR-915） ----

# entered 是同步判定：曲目数与抽出文字量
# 封顶（同地理标注要素口径，超限只取前
# 部）。时长/路径/链接再多也不进正文，封
# 顶只数带文字的曲目。
_MAX_PLAYLIST_TRACKS = 100_000
_MAX_PLAYLIST_TEXT_CHARS = 16_000_000

# 无标题时可用文件主干顶替的媒体后缀：播
# 放器同样以文件名显示无标签曲目。主干不
# 是媒体文件的行不冒充曲目（改扩展名的
# 纯文本清单读不出曲目），嵌套播放列表不
# 递归（同压缩包内成员口径）。
_PLAYLIST_MEDIA_SUFFIXES = (
    ".mp3",
    ".flac",
    ".wav",
    ".wave",
    ".ogg",
    ".oga",
    ".opus",
    ".m4a",
    ".m4b",
    ".aac",
    ".wma",
    ".ape",
    ".aif",
    ".aiff",
    ".alac",
    ".dsf",
    ".dff",
    ".mp4",
    ".m4v",
    ".mkv",
    ".avi",
    ".mov",
    ".webm",
    ".wmv",
    ".flv",
    ".mpg",
    ".mpeg",
    ".ts",
    ".m2ts",
    ".rm",
    ".rmvb",
    ".3gp",
)


def _playlist_clean(value: str) -> str:
    return " ".join(value.split())


def _playlist_block(title: str, extras: list[str]) -> list[str]:
    """一个曲目 → 标题行 + 补充行。

    艺人/专辑已写进标题（如「艺人 - 曲名」）
    时不重复；说明按原行保留。标题与说明
    都没有的曲目回 []，不拿路径冒充。
    """
    block: list[str] = []
    title = _playlist_clean(title)
    if title:
        block.append(title)
    # 标题已按「艺人 - 曲名」写明的一段不重
    # 复；只是标题子串的补充（如电台名）照
    # 进，不误杀。
    title_parts = {part.strip() for part in re.split(r"\s[-–—]\s", title)}
    for extra in extras:
        for line in extra.splitlines():
            line = _playlist_clean(line)
            if line and line not in block and line not in title_parts:
                block.append(line)
    return block


def _playlist_flatten(header: list[str], blocks: list[list[str]]) -> list[str]:
    """段首 + 曲目块 → 行（块间空一行）。

    没有曲目文字时回 []：只有列表名/专辑
    名不冒充正文（同地理标注只有标题口
    径）。
    """
    if not blocks:
        return []
    all_blocks = ([header] if header else []) + blocks
    lines: list[str] = []
    total = 0
    for block in all_blocks:
        if lines:
            lines.append("")
            total += 1
        for line in block:
            lines.append(line)
            total += len(line) + 1
            if total > _MAX_PLAYLIST_TEXT_CHARS:
                return lines
    return lines


def _playlist_entry_stem(entry: str) -> str:
    """条目路径/链接 → 文件主干；非媒体回空。

    只留最后一段主干（本地目录与链接地址
    不进正文），百分号编码还原；查询串与
    片段先剥。HLS 分片名不走这里（调用方
    在流媒体清单里禁用回落）。
    """
    cleaned = entry.strip().strip('"')
    cleaned = cleaned.split("#", 1)[0].split("?", 1)[0]
    name = cleaned.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    name = unquote(name)
    lowered = name.lower()
    for suffix in _PLAYLIST_MEDIA_SUFFIXES:
        if lowered.endswith(suffix):
            return _playlist_clean(name[: -len(suffix)])
    return ""


def _m3u_extinf(line: str) -> tuple[str, dict[str, str]]:
    """#EXTINF 行 → (标题, 属性表)。

    形如 ``#EXTINF:213 tvg-name="…" group-
    title="…",艺人 - 曲名``（IPTV 清单）：
    标题是引号外首个逗号之后的部分，标题
    内的逗号照留；属性只取带引号的键值。
    """
    rest = line[len("#EXTINF:") :]
    attrs = {
        key.lower(): value
        for key, value in re.findall(r'([A-Za-z0-9_-]+)="([^"]*)"', rest)
    }
    in_quotes = False
    for index, char in enumerate(rest):
        if char == '"':
            in_quotes = not in_quotes
        elif char == "," and not in_quotes:
            return rest[index + 1 :].strip(), attrs
    return "", attrs


def _m3u_attr_value(line: str, key: str) -> str:
    match = re.search(rf'{key}="([^"]*)"', line, re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _m3u_lines(text: str) -> list[str]:
    """一份 M3U/M3U8 文本 → 曲目行。

    #PLAYLIST 作段首、#EXTGRP 与 group-
    title 作分组段首（分组下无曲目不留孤
    标题）；#EXTINF 标题（无则 tvg-name）
    配 #EXTART/#EXTALB 补充；无标题条目
    以媒体文件主干顶替。HLS 流清单（带
    #EXT-X- 指令）只取 EXTINF 章节标题与
    EXT-X-MEDIA 音轨名，分片文件名不冒充
    曲目、``no desc`` 占位标题跳过。链接
    只读本地清单、从不抓取（零服务器铁
    律）。
    """
    header: list[str] = []
    blocks: list[list[str]] = []
    pending_title = ""
    pending_extras: list[str] = []
    pending_group = ""
    shown_group = ""
    is_hls = "#EXT-X-" in text

    def add_block(block: list[str], group: str) -> None:
        nonlocal shown_group
        if not block or len(blocks) >= _MAX_PLAYLIST_TRACKS:
            return
        if group and group != shown_group:
            blocks.append([group])
            shown_group = group
        blocks.append(block)

    for raw in text.splitlines():
        if len(blocks) >= _MAX_PLAYLIST_TRACKS:
            break
        line = raw.strip()
        if not line:
            continue
        upper = line.upper()
        if upper.startswith("#PLAYLIST:"):
            title = _playlist_clean(line.split(":", 1)[1])
            if title and not header:
                header.append(title)
            continue
        if upper.startswith("#EXTGRP:"):
            pending_group = _playlist_clean(line.split(":", 1)[1])
            continue
        if upper.startswith("#EXTINF:"):
            pending_title, attrs = _m3u_extinf(line)
            if not pending_title:
                pending_title = attrs.get("tvg-name") or attrs.get("name", "")
            if attrs.get("group-title"):
                pending_group = _playlist_clean(attrs["group-title"])
            continue
        if upper.startswith(("#EXTART:", "#EXTALB:")):
            pending_extras.append(line.split(":", 1)[1].strip())
            continue
        if upper.startswith("#EXT-X-MEDIA:"):
            name = _m3u_attr_value(line, "NAME")
            if name:
                add_block(_playlist_block(name, []), pending_group)
            continue
        if line.startswith("#"):
            continue
        # 条目行：嵌套播放列表不递归。
        if line.lower().split("?", 1)[0].endswith(PLAYLIST_SUFFIXES):
            pending_title, pending_extras = "", []
            continue
        title = pending_title
        if title.strip().lower() == "no desc":
            title = ""
        if not title and not is_hls:
            title = _playlist_entry_stem(line)
        add_block(_playlist_block(title, pending_extras), pending_group)
        pending_title, pending_extras = "", []
    return _playlist_flatten(header, blocks)


def _pls_lines(text: str) -> list[str]:
    """一份 PLS 文本 → 曲目行。

    只认 [playlist] 段（改扩展名的 INI 不
    冒充）；FileN/TitleN 按编号序进，无标
    题以媒体文件主干顶替，Length/Version/
    NumberOfEntries 不进。
    """
    entries: dict[int, dict[str, str]] = {}
    in_playlist = False
    saw_playlist = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            in_playlist = line[1:-1].strip().lower() == "playlist"
            saw_playlist = saw_playlist or in_playlist
            continue
        if not in_playlist or "=" not in line:
            continue
        key, value = line.split("=", 1)
        match = re.fullmatch(r"(file|title)(\d+)", key.strip().lower())
        if match:
            entries.setdefault(int(match.group(2)), {})[match.group(1)] = value.strip()
    if not saw_playlist:
        return []
    blocks: list[list[str]] = []
    for number in sorted(entries)[:_MAX_PLAYLIST_TRACKS]:
        entry = entries[number]
        title = entry.get("title", "")
        if not title:
            title = _playlist_entry_stem(entry.get("file", ""))
        block = _playlist_block(title, [])
        if block:
            blocks.append(block)
    return _playlist_flatten([], blocks)


def _cue_value(rest: str) -> str:
    """CUE 键后值：引号串取引号内，无引号取整段。"""
    rest = rest.strip()
    if rest.startswith('"'):
        end = rest.find('"', 1)
        if end > 0:
            return rest[1:end].strip()
    return rest


def _cue_lines(text: str) -> list[str]:
    """一份 CUE 分轨表 → 专辑与曲目行。

    首个 TRACK 之前的 TITLE/PERFORMER/
    SONGWRITER 与 REM GENRE/DATE/COMMENT
    作段首；每轨取 TITLE/PERFORMER/
    SONGWRITER/REM COMMENT（与段首相同
    的艺人/词曲不重复）。FILE 文件名、
    INDEX 时间、ISRC/CATALOG/FLAGS 不进；
    非 AUDIO 轨与无标题轨不进；只有段首
    无曲目回 []。
    """
    header_fields: dict[str, str] = {}
    tracks: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    saw_track = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        key = parts[0].upper()
        rest = parts[1] if len(parts) > 1 else ""
        if key == "TRACK":
            saw_track = True
            fields = rest.split()
            if len(fields) > 1 and fields[1].upper() != "AUDIO":
                current = None
                continue
            current = {}
            tracks.append(current)
            continue
        if key == "FILE":
            current = None
            continue
        if key == "REM":
            rem_parts = rest.split(None, 1)
            if not rem_parts:
                continue
            rem_key = rem_parts[0].upper()
            rem_rest = rem_parts[1] if len(rem_parts) > 1 else ""
            field = {
                "GENRE": "genre",
                "DATE": "date",
                "COMMENT": "comment",
                "COMPOSER": "songwriter",
            }.get(rem_key)
            if field:
                target = current if current is not None else header_fields
                target.setdefault(field, _cue_value(rem_rest))
            continue
        field = {
            "TITLE": "title",
            "PERFORMER": "performer",
            "SONGWRITER": "songwriter",
        }.get(key)
        if field:
            target = current if current is not None else header_fields
            if current is None and saw_track and field in header_fields:
                continue
            target.setdefault(field, _cue_value(rest))
    if not saw_track:
        return []
    header = _playlist_block(
        header_fields.get("title", ""),
        [
            header_fields.get("performer", ""),
            header_fields.get("songwriter", ""),
            header_fields.get("genre", ""),
            header_fields.get("date", ""),
            header_fields.get("comment", ""),
        ],
    )
    blocks: list[list[str]] = []
    for track in tracks[:_MAX_PLAYLIST_TRACKS]:
        extras = []
        for field in ("performer", "songwriter"):
            value = track.get(field, "")
            if value and value != header_fields.get(field):
                extras.append(value)
        extras.append(track.get("comment", ""))
        block = _playlist_block(track.get("title", ""), extras)
        if block:
            blocks.append(block)
    return _playlist_flatten(header, blocks)


def _playlist_child_text(elem: ElementTree.Element, tag: str) -> str:
    for child in elem:
        if _local_tag(child.tag).lower() == tag:
            return "".join(child.itertext())
    return ""


def _xspf_lines(data: bytes) -> list[str]:
    """一份 XSPF 字节 → 曲目行。

    只认 playlist 根与 trackList/track；
    段首取 title/creator/annotation，曲
    目取 title/creator/album/annotation；
    location/identifier/image/link/meta/
    extension 不进、链接从不抓取。
    """
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag).lower() != "playlist":
        return []
    header = _playlist_block(
        _playlist_child_text(root, "title"),
        [
            _playlist_child_text(root, "creator"),
            _playlist_child_text(root, "annotation"),
        ],
    )
    blocks: list[list[str]] = []
    for child in root:
        if _local_tag(child.tag).lower() != "tracklist":
            continue
        for track in child:
            if _local_tag(track.tag).lower() != "track":
                continue
            if len(blocks) >= _MAX_PLAYLIST_TRACKS:
                break
            block = _playlist_block(
                _playlist_child_text(track, "title"),
                [
                    _playlist_child_text(track, "creator"),
                    _playlist_child_text(track, "album"),
                    _playlist_child_text(track, "annotation"),
                ],
            )
            if block:
                blocks.append(block)
    return _playlist_flatten(header, blocks)


def _asx_lines(data: bytes) -> list[str]:
    """一份 ASX 字节 → 曲目行。

    只认 ASX 根（.asx/.wax/.wvx/.wmx 同
    容器）；段首与条目取 TITLE/AUTHOR/
    ABSTRACT，REPEAT 内的 ENTRY 照进；
    REF/ENTRYREF 链接与 PARAM/BANNER
    不进、链接从不抓取。版权行不进。
    """
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag).lower() != "asx":
        return []
    header = _playlist_block(
        _playlist_child_text(root, "title"),
        [
            _playlist_child_text(root, "author"),
            _playlist_child_text(root, "abstract"),
        ],
    )
    blocks: list[list[str]] = []

    def walk(elem: ElementTree.Element) -> None:
        for child in elem:
            if len(blocks) >= _MAX_PLAYLIST_TRACKS:
                return
            if _local_tag(child.tag).lower() == "entry":
                block = _playlist_block(
                    _playlist_child_text(child, "title"),
                    [
                        _playlist_child_text(child, "author"),
                        _playlist_child_text(child, "abstract"),
                    ],
                )
                if block:
                    blocks.append(block)
                continue
            walk(child)

    walk(root)
    return _playlist_flatten(header, blocks)


def _expand_playlist(document: Path) -> list[tuple[str, str]]:
    """展开播放列表/分轨表 → [(text, URL)]。

    与地理标注同缓存/封顶口径（ADR-915）：
    曲目文字抽成单个纯文本 .txt 进
    typetype-import-playlist 缓存，路径/
    链接/时长不进正文。文本形编码走本地
    文本单点 decode_local_text（中文
    .m3u/.cue 常见 GBK）；坏文件/无曲目
    文字回 []，调用方按空包承接。只读本
    地文件，不抓取清单里的远程地址。
    """
    suffix = document.suffix.lower()
    if suffix not in PLAYLIST_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-playlist")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    if suffix == ".xspf":
        lines = _xspf_lines(data)
    elif suffix in (".asx", ".wax", ".wvx", ".wmx"):
        lines = _asx_lines(data)
    else:
        try:
            text = decode_local_text(data)
        except UnicodeDecodeError:
            return []
        if suffix in (".m3u", ".m3u8"):
            lines = _m3u_lines(text)
        elif suffix == ".pls":
            lines = _pls_lines(text)
        else:
            lines = _cue_lines(text)
    return _finish_text_extract(document, cache, "播放列表", lines)


# ---- 乐谱展开（ADR-916） ----

# entered 是同步判定：歌词音节与文字条目
# 数、抽出文字量封顶（同播放列表曲目口
# 径，超限只取前部）。音高/时值/排版再多
# 也不进正文，封顶只数带文字的条目。
_MAX_SCORE_ITEMS = 100_000
_MAX_SCORE_TEXT_CHARS = 16_000_000

# MuseScore 里装乐谱文字的元素：框架文本/
# 谱表文本/系统文本/排练标记/速度文字/
# 跳转与标记文字。和弦符号（Harmony）、
# 力度（Dynamic）、指法（Fingering）、
# 跳房子（Volta）是记号不是正文，不进；
# Spanner 子树是跨小节线条的副本，不进。
_MUSESCORE_WORD_TAGS = frozenset(
    {
        "Text",
        "StaffText",
        "SystemText",
        "RehearsalMark",
        "Tempo",
        "Jump",
        "Marker",
        "Expression",
    }
)
_MUSESCORE_SKIP_TAGS = frozenset(
    {"Spanner", "Harmony", "Dynamic", "Fingering", "Volta", "Tuplet"}
)

# MuseScore 元数据里作段首的字段（曲名/乐
# 章/作曲/编曲/作词/译配）；版权与来源是
# 文件元数据不是谱面文字，不进。
_MUSESCORE_META_HEADER = (
    "workTitle",
    "movementTitle",
    "composer",
    "arranger",
    "lyricist",
    "poet",
    "translator",
)


def _score_clean(value: str) -> str:
    return " ".join(value.split())


def _score_child_text(elem: ElementTree.Element, tag: str) -> str:
    """直属子元素文字（同名取首个），无则空串。"""
    for child in elem:
        if _local_tag(child.tag) == tag:
            return "".join(child.itertext())
    return ""


def _score_text_lines(value: str) -> list[str]:
    """谱面文字 → 行：HTML 形剥标签、按行保留。

    MuseScore 带格式的文本在 .mscx 里是
    HTML 片段（或转义后的标签串），抽纯文
    本行同地理标注说明口径；纯文本按行保
    留。链接地址与图片不进正文。
    """
    if "<" in value and ">" in value:
        return [
            _score_clean(line)
            for line in _html_fragment_lines(value)
            if _score_clean(line)
        ]
    return [_score_clean(line) for line in value.splitlines() if _score_clean(line)]


def _score_verse_key(value: str) -> tuple[int, str]:
    """歌词段号 → 排序键：数字段号按数值序。"""
    cleaned = value.strip()
    return (int(cleaned), "") if cleaned.isdigit() else (1 << 30, cleaned)


def _score_lyric_lines(measures: list[list[tuple[str, bool]]]) -> list[str]:
    """一段歌词的小节音节表 → 行（一小节一行）。

    音节按 syllabic 拼词：begin/middle 与
    下一音节连写不加连字符（打的是词本
    身），single/end 后是词界——两侧都是
    ASCII 字母数字才补空格，中文逐字连写
    不插空格。无音节的小节不留空行。
    """
    lines: list[str] = []
    for tokens in measures:
        line = ""
        join_next = False
        for text, token_join in tokens:
            if (
                line
                and not join_next
                and line[-1].isascii()
                and line[-1].isalnum()
                and text[0].isascii()
                and text[0].isalnum()
            ):
                line += " "
            line += text
            join_next = token_join
        if line:
            lines.append(line)
    return lines


def _score_assemble(
    header: list[str],
    words: list[str],
    parts: list[tuple[str, list[list[str]]]],
) -> list[str]:
    """段首 + 谱面文字 + 各声部歌词段 → 行。

    只有标题/作者、没有歌词也没有谱面文字
    时回 []（同播放列表只有段首口径）。
    多个声部有歌词时声部名作该声部首段的
    段首，单声部不加（标题已说明）。块间
    空一行，抽出文字量封顶同播放列表。
    """
    lyric_parts = [(name, verses) for name, verses in parts if verses]
    if not words and not lyric_parts:
        return []
    blocks: list[list[str]] = []
    if header:
        blocks.append(header)
    if words:
        blocks.append(words)
    multi = len(lyric_parts) > 1
    for name, verses in lyric_parts:
        for index, verse_lines in enumerate(verses):
            block = list(verse_lines)
            if multi and name and index == 0:
                block.insert(0, name)
            blocks.append(block)
    lines: list[str] = []
    total = 0
    for block in blocks:
        if lines:
            lines.append("")
            total += 1
        for line in block:
            lines.append(line)
            total += len(line) + 1
            if total > _MAX_SCORE_TEXT_CHARS:
                return lines
    return lines


def _musicxml_lyric_token(lyric: ElementTree.Element) -> tuple[str, bool] | None:
    """一个 MusicXML lyric → (音节文字, 与下音节连写)。

    text 与 elision 按文件序拼（省音记号如
    l'amour 的撇号照留）；连写与否看末个
    syllabic（省音形首个是 begin、末个才
    是词界），begin/middle 时与下一音节连
    写。纯下划线/连字符的拖腔占位不冒充
    歌词。
    """
    syllabic = ""
    for child in lyric:
        if _local_tag(child.tag) == "syllabic":
            syllabic = "".join(child.itertext()).strip().lower()
    pieces = [
        "".join(child.itertext())
        for child in lyric
        if _local_tag(child.tag) in ("text", "elision")
    ]
    text = _score_clean("".join(pieces))
    if not text or not any(ch.isalnum() for ch in text):
        return None
    return text, syllabic in ("begin", "middle")


def _musicxml_lines(data: bytes) -> list[str]:
    """一份 MusicXML 字节 → 标题/文字/歌词行。

    只认 score-partwise/score-timewise 根
    （改扩展名的 XML 不冒充）；段首取曲名/
    乐章名/作者/credit-words（页码类纯数
    字不进、重复只出一次），谱面文字取
    direction 的 words/rehearsal，歌词按
    声部与段号（lyric number）分段、一小
    节一行。和弦符号/力度/指法/排版不进。
    ENTITY 声明拒绝、编码声明回落同大纲
    XML 单点；外部 DTD 从不抓取。
    """
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) not in (
        "score-partwise",
        "score-timewise",
    ):
        return []
    header: list[str] = []
    part_names: dict[str, str] = {}
    for child in root:
        tag = _local_tag(child.tag)
        if tag == "work":
            title = _score_clean(_score_child_text(child, "work-title"))
            if title and title not in header:
                header.append(title)
        elif tag == "movement-title":
            title = _score_clean("".join(child.itertext()))
            if title and title not in header:
                header.append(title)
        elif tag == "identification":
            for creator in child:
                if _local_tag(creator.tag) != "creator":
                    continue
                name = _score_clean("".join(creator.itertext()))
                if name and name not in header:
                    header.append(name)
        elif tag == "credit":
            for words in child:
                if _local_tag(words.tag) != "credit-words":
                    continue
                line = _score_clean("".join(words.itertext()))
                if line and any(ch.isalpha() for ch in line) and line not in header:
                    header.append(line)
        elif tag == "part-list":
            for score_part in child:
                if _local_tag(score_part.tag) != "score-part":
                    continue
                part_id = score_part.get("id") or ""
                name = _score_clean(_score_child_text(score_part, "part-name"))
                if part_id and name:
                    part_names[part_id] = name
    words_block: list[str] = []
    # 声部 id → 段号 → 小节音节表（文件序）。
    part_verses: dict[str, dict[str, list[list[tuple[str, bool]]]]] = {}
    part_order: list[str] = []
    items = [0]

    def process_measure(part_id: str, measure: ElementTree.Element) -> None:
        verses = part_verses.setdefault(part_id, {})
        if part_id not in part_order:
            part_order.append(part_id)
        measure_tokens: dict[str, list[tuple[str, bool]]] = {}
        for elem in measure.iter():
            if items[0] >= _MAX_SCORE_ITEMS:
                break
            tag = _local_tag(elem.tag)
            if tag == "direction":
                for direction_type in elem:
                    if _local_tag(direction_type.tag) != "direction-type":
                        continue
                    for item in direction_type:
                        if _local_tag(item.tag) not in ("words", "rehearsal"):
                            continue
                        for line in _score_text_lines("".join(item.itertext())):
                            if line not in header and line not in words_block:
                                words_block.append(line)
                                items[0] += 1
            elif tag == "lyric":
                token = _musicxml_lyric_token(elem)
                if token is None:
                    continue
                verse = (elem.get("number") or "1").strip() or "1"
                measure_tokens.setdefault(verse, []).append(token)
                items[0] += 1
        for verse, tokens in measure_tokens.items():
            verses.setdefault(verse, []).append(tokens)

    if _local_tag(root.tag) == "score-partwise":
        for part in root:
            if _local_tag(part.tag) != "part":
                continue
            for measure in part:
                if _local_tag(measure.tag) == "measure":
                    process_measure(part.get("id") or "", measure)
    else:
        for measure in root:
            if _local_tag(measure.tag) != "measure":
                continue
            for part in measure:
                if _local_tag(part.tag) == "part":
                    process_measure(part.get("id") or "", part)
    parts: list[tuple[str, list[list[str]]]] = []
    for part_id in part_order:
        verses = part_verses.get(part_id, {})
        verse_lines = [
            _score_lyric_lines(verses[key])
            for key in sorted(verses, key=_score_verse_key)
        ]
        parts.append((part_names.get(part_id, ""), [v for v in verse_lines if v]))
    return _score_assemble(header, words_block, parts)


def _musescore_lyric_token(lyric: ElementTree.Element) -> tuple[str, bool] | None:
    """一个 MuseScore Lyrics → (音节文字, 与下音节连写)。

    口径同 MusicXML：syllabic 为 begin/
    middle 连写，纯标点拖腔占位不冒充。
    """
    syllabic = _score_child_text(lyric, "syllabic").strip().lower()
    text = _score_clean(_score_child_text(lyric, "text"))
    if not text or not any(ch.isalnum() for ch in text):
        return None
    return text, syllabic in ("begin", "middle")


def _musescore_lines(data: bytes) -> list[str]:
    """一份 MuseScore .mscx 字节 → 标题/文字/歌词行。

    只认 museScore 根与主 Score（Excerpt
    分谱副本整棵不进，免得歌词重复）；段首
    取 metaTag 曲名/作者，谱面文字取框架/
    谱表/系统文本与排练/速度/跳转标记，
    歌词按谱表与段号（Lyrics verse）分
    段、一小节一行，多谱表有歌词时声部名
    作段首。和弦符号/力度/指法/跳房子与
    Spanner 副本不进。ENTITY 声明拒绝同大
    纲 XML 单点。
    """
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) != "museScore":
        return []
    score = next((child for child in root if _local_tag(child.tag) == "Score"), None)
    if score is None:
        return []
    meta: dict[str, str] = {}
    staff_names: dict[str, str] = {}
    for child in score:
        tag = _local_tag(child.tag)
        if tag == "metaTag":
            name = child.get("name") or ""
            value = _score_clean("".join(child.itertext()))
            if name and value and name not in meta:
                meta[name] = value
        elif tag == "Part":
            part_name = _score_clean(
                _score_child_text(child, "longName")
                or _score_child_text(child, "trackName")
            )
            for staff in child:
                if _local_tag(staff.tag) != "Staff":
                    continue
                staff_id = (staff.get("id") or "").strip() or _score_clean(
                    _score_child_text(staff, "id")
                )
                if staff_id and part_name:
                    staff_names[staff_id] = part_name
    header: list[str] = []
    for field in _MUSESCORE_META_HEADER:
        value = meta.get(field, "")
        if value and value not in header:
            header.append(value)
    words_block: list[str] = []
    # 谱表 id → 段号 → 小节音节表（文件序）。
    staff_verses: dict[str, dict[str, list[list[tuple[str, bool]]]]] = {}
    staff_order: list[str] = []
    items = [0]

    def add_words(raw: str) -> None:
        for line in _score_text_lines(raw):
            if items[0] >= _MAX_SCORE_ITEMS:
                return
            if line not in header and line not in words_block:
                words_block.append(line)
                items[0] += 1

    def walk_measure(
        elem: ElementTree.Element,
        measure_tokens: dict[str, list[tuple[str, bool]]],
    ) -> None:
        for child in elem:
            if items[0] >= _MAX_SCORE_ITEMS:
                return
            tag = _local_tag(child.tag)
            if tag in _MUSESCORE_SKIP_TAGS:
                continue
            if tag == "Lyrics":
                token = _musescore_lyric_token(child)
                if token is not None:
                    verse = _score_child_text(child, "verse").strip() or "0"
                    measure_tokens.setdefault(verse, []).append(token)
                    items[0] += 1
                continue
            if tag in _MUSESCORE_WORD_TAGS:
                add_words(_score_child_text(child, "text"))
                continue
            walk_measure(child, measure_tokens)

    for staff in score:
        if _local_tag(staff.tag) != "Staff":
            continue
        staff_id = staff.get("id") or ""
        if staff_id not in staff_order:
            staff_order.append(staff_id)
        verses = staff_verses.setdefault(staff_id, {})
        for child in staff:
            tag = _local_tag(child.tag)
            if tag == "Measure":
                measure_tokens: dict[str, list[tuple[str, bool]]] = {}
                walk_measure(child, measure_tokens)
                for verse, tokens in measure_tokens.items():
                    verses.setdefault(verse, []).append(tokens)
            elif tag in ("VBox", "HBox"):
                for item in child:
                    if _local_tag(item.tag) in _MUSESCORE_WORD_TAGS:
                        add_words(_score_child_text(item, "text"))
    parts: list[tuple[str, list[list[str]]]] = []
    for staff_id in staff_order:
        verses = staff_verses.get(staff_id, {})
        verse_lines = [
            _score_lyric_lines(verses[key])
            for key in sorted(verses, key=_score_verse_key)
        ]
        parts.append((staff_names.get(staff_id, ""), [v for v in verse_lines if v]))
    return _score_assemble(header, words_block, parts)


def _score_container_bytes(
    document: Path, member_suffixes: tuple[str, ...]
) -> bytes | None:
    """乐谱压缩包 → 主乐谱成员字节。

    .mxl/.mscz 都是 zip + META-INF/
    container.xml 指主文件（rootfile），
    照指认；指认失败回落自然序首个乐谱成
    员。隐藏段与 __MACOSX 资源叉不算，加密/
    超 64MiB 成员不读，图片/音频等其余成
    员从不打开。
    """
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        return None
    with bundle:
        names = []
        for info in bundle.infolist():
            name = _zip_member_name(info)
            parts = name.replace("\\", "/").split("/")
            if name.endswith("/") or any(
                part.startswith(".") or part == "__MACOSX" for part in parts
            ):
                continue
            names.append(name)
        chosen = None
        container = next(
            (
                n
                for n in names
                if n.replace("\\", "/").lower() == "meta-inf/container.xml"
            ),
            None,
        )
        if container is not None:
            raw = _epub_member_bytes(bundle, container, _MAX_ZIP_MEMBER_BYTES)
            root = _parse_outline_xml(raw) if raw is not None else None
            if root is not None:
                for elem in root.iter():
                    if _local_tag(elem.tag) != "rootfile":
                        continue
                    full_path = (elem.get("full-path") or "").replace("\\", "/")
                    match = next(
                        (n for n in names if n.replace("\\", "/") == full_path),
                        None,
                    )
                    if match is not None:
                        chosen = match
                        break
        if chosen is None:
            candidates = [n for n in names if n.lower().endswith(member_suffixes)]
            if not candidates:
                return None
            chosen = sorted(candidates, key=natural_sort_key)[0]
        return _epub_member_bytes(bundle, chosen, _MAX_ZIP_MEMBER_BYTES)


def _expand_score(document: Path) -> list[tuple[str, str]]:
    """展开乐谱 → [(text, URL)]。

    与播放列表同缓存/封顶口径（ADR-916）：
    歌词与谱面文字抽成单个纯文本 .txt 进
    typetype-import-score 缓存，音高/时值/
    排版不进正文。.musicxml/.mscx 是 XML
    单文件，.mxl/.mscz 是 zip 容器认主乐谱
    成员；坏文件/无歌词文字回 []，调用方
    按空包承接。只读本地文件。
    """
    suffix = document.suffix.lower()
    if suffix not in SCORE_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-score")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    if suffix == ".mxl":
        data = _score_container_bytes(document, (".musicxml", ".xml"))
        lines = _musicxml_lines(data) if data is not None else []
    elif suffix == ".mscz":
        data = _score_container_bytes(document, (".mscx",))
        lines = _musescore_lines(data) if data is not None else []
    else:
        try:
            data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
        except OSError:
            return []
        lines = (
            _musicxml_lines(data) if suffix == ".musicxml" else _musescore_lines(data)
        )
    return _finish_text_extract(document, cache, "乐谱", lines)


# ---- 本地化翻译展开（ADR-917） ----

# entered 是同步判定：条目数与抽出文字
# 量封顶（同 gettext 条目口径，超限只取
# 前部）。键名/元数据再多也不进正文，
# 封顶只数带文案的条目。
_MAX_LOCALIZATION_ENTRIES = 100_000
_MAX_LOCALIZATION_TEXT_CHARS = 16_000_000

# 标识符形键名（hello_world / app.title
# 之类）是代码标识不是练打文字；键本身
# 是原文句（.strings 常见）才与译文成
# 对进，同 gettext 原文译文相邻口径。
_LOCALIZATION_IDENT_RE = re.compile(r"[A-Za-z0-9_.\-]+")


def _localization_lines(candidates: list[str]) -> list[str]:
    """文案候选串 → 行：逐行去重保首现。

    同 gettext 口径：句内换行逐行出、全
    文逐行去重（同一句在不同键下重复只
    打一遍），抽出文字量封顶。
    """
    lines: list[str] = []
    seen: set[str] = set()
    total_chars = 0
    for candidate in candidates:
        for piece in candidate.splitlines():
            cleaned = piece.strip()
            if not cleaned or cleaned in seen:
                continue
            seen.add(cleaned)
            lines.append(cleaned)
            total_chars += len(cleaned) + 1
            if total_chars > _MAX_LOCALIZATION_TEXT_CHARS:
                return lines
    return lines


def _localization_key_is_ident(key: str) -> bool:
    """键名是不是代码标识（hello_world 形）。

    含 _.-、全小写、驼峰或全大写的单串
    是标识；带空格的句子与首字母大写的
    单词（Quit/Save）是原文文案。
    """
    if not _LOCALIZATION_IDENT_RE.fullmatch(key):
        return False
    if any(char in key for char in "_.-"):
        return True
    if key == key.lower() or key.isupper():
        return True
    return any(a.islower() and b.isupper() for a, b in zip(key, key[1:]))


def _localization_pair(candidates: list[str], key: str, value: str) -> None:
    """一对键值进候选：键是原文句才进。

    键与值相同只进一份；标识符形键名不
    进（代码标识不是文案），值照进。
    """
    key = key.strip()
    if key and key != value.strip() and not _localization_key_is_ident(key):
        candidates.append(key)
    if value.strip():
        candidates.append(value)


def _resx_lines(data: bytes) -> list[str]:
    """一份 .resx 字节 → 文案行。

    只认 root 根（改扩展名的 XML 不冒
    充）；只取直属 data 的 value，带
    type/mimetype 的是二进制/序列化资
    源（base64）不进，resheader 与
    metadata 与 comment 不进，>> 开头
    的设计器元数据不进。键名是标识不
    进。ENTITY 声明拒绝同大纲 XML 单
    点；外部引用从不抓取。
    """
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) != "root":
        return []
    candidates: list[str] = []
    entries = 0
    for child in root:
        if _local_tag(child.tag) != "data" or entries >= _MAX_LOCALIZATION_ENTRIES:
            continue
        name = child.get("name") or ""
        if name.startswith(">>") or child.get("type") or child.get("mimetype"):
            continue
        value = ""
        for item in child:
            if _local_tag(item.tag) == "value":
                value = "".join(item.itertext())
                break
        if not value.strip():
            continue
        entries += 1
        candidates.append(value)
    return _localization_lines(candidates)


def _strings_unescape(raw: str) -> str:
    """旧式 .strings 引号串内容 → 还原文字。

    认 \\" \\\\ \\n \\r \\t 与 \\Uxxxx
    （Apple 形）；其余转义保留被转义字
    符本身，坏 \\U 形原样保留不猜。
    """
    out: list[str] = []
    index = 0
    while index < len(raw):
        char = raw[index]
        if char != "\\" or index + 1 >= len(raw):
            out.append(char)
            index += 1
            continue
        nxt = raw[index + 1]
        if nxt in ("U", "u") and index + 5 < len(raw) + 1:
            digits = raw[index + 2 : index + 6]
            if len(digits) == 4 and all(c in "0123456789abcdefABCDEF" for c in digits):
                out.append(chr(int(digits, 16)))
                index += 6
                continue
        out.append({"n": "\n", "r": "\r", "t": "\t"}.get(nxt, nxt))
        index += 2
    return "".join(out)


def _strings_pairs(text: str) -> list[tuple[str, str]]:
    """旧式 .strings 文本 → (键, 值) 对。

    扫描器只认 "键" = "值"; 形（键值可
    为裸词），/* */ 与 // 注释跳过，
    外层花括号可有可无；认不出的字符逐
    个跳过不拖垮其余条目。无键值对的普
    通文本回 []，不冒充本地化文件。
    """
    pairs: list[tuple[str, str]] = []
    index = 0
    length = len(text)

    def skip_space(pos: int) -> int:
        while pos < length:
            if text[pos].isspace() or text[pos] in "{}":
                pos += 1
            elif text.startswith("/*", pos):
                end = text.find("*/", pos + 2)
                pos = length if end < 0 else end + 2
            elif text.startswith("//", pos):
                end = text.find("\n", pos + 2)
                pos = length if end < 0 else end + 1
            else:
                break
        return pos

    def read_token(pos: int) -> tuple[str, int] | None:
        if pos >= length:
            return None
        if text[pos] == '"':
            cursor = pos + 1
            raw: list[str] = []
            while cursor < length:
                char = text[cursor]
                if char == "\\" and cursor + 1 < length:
                    raw.append(text[cursor : cursor + 2])
                    cursor += 2
                    continue
                if char == '"':
                    return _strings_unescape("".join(raw)), cursor + 1
                raw.append(char)
                cursor += 1
            return None
        match = re.match(r"[^\s=;{}]+", text[pos:])
        if match:
            return match.group(0), pos + match.end()
        return None

    while len(pairs) < _MAX_LOCALIZATION_ENTRIES:
        index = skip_space(index)
        if index >= length:
            break
        first = read_token(index)
        if first is None:
            index += 1
            continue
        key, index = first
        index = skip_space(index)
        if index >= length or text[index] != "=":
            continue
        index = skip_space(index + 1)
        second = read_token(index)
        if second is None:
            continue
        value, index = second
        index = skip_space(index)
        if index < length and text[index] == ";":
            index += 1
        pairs.append((key, value))
    return pairs


def _strings_lines(data: bytes) -> list[str]:
    """一份 .strings 字节 → 文案行。

    二进制/XML plist 形走 plistlib 只认
    顶层 dict 的字符串值；旧式文本形走
    键值对扫描。编码走 decode_local_text
    （.strings 常见 UTF-16 带 BOM）。键
    是原文句才与译文成对进。
    """
    pairs: list[tuple[str, str]] = []
    if data.startswith(b"bplist00") or data.lstrip().startswith(b"<?xml"):
        try:
            document = plistlib.loads(data)
        except Exception:
            return []
        if not isinstance(document, dict):
            return []
        pairs = [
            (str(key), value)
            for key, value in list(document.items())[:_MAX_LOCALIZATION_ENTRIES]
            if isinstance(value, str)
        ]
    else:
        try:
            text = decode_local_text(data)
        except UnicodeDecodeError:
            return []
        pairs = _strings_pairs(text)
    candidates: list[str] = []
    for key, value in pairs:
        _localization_pair(candidates, key, value)
    return _localization_lines(candidates)


def _arb_lines(data: bytes) -> list[str]:
    """一份 .arb 字节 → 文案行。

    只认带 @ 元数据（@@locale 或 @键描
    述）的 JSON dict（普通 JSON 不冒
    充）；不带 @ 的字符串值是文案，@
    描述/占位符元数据不进。ICU 占位符
    {name} 是文案的一部分照留。JSON 解
    析走 bounded_json_loads 有界单点。
    """
    try:
        document = bounded_json_loads(decode_local_text(data))
    except (ValueError, UnicodeDecodeError):
        return []
    if not isinstance(document, dict):
        return []
    if not any(isinstance(key, str) and key.startswith("@") for key in document):
        return []
    candidates: list[str] = []
    entries = 0
    for key, value in document.items():
        if entries >= _MAX_LOCALIZATION_ENTRIES:
            break
        if not isinstance(key, str) or key.startswith("@"):
            continue
        if isinstance(value, str) and value.strip():
            entries += 1
            candidates.append(value)
    return _localization_lines(candidates)


def _ftl_placeable_end(pattern: str, start: int) -> int:
    """pattern[start] 为 { 时匹配的 } 下标。

    引号串内的花括号不计数；无匹配回
    -1（调用方按普通文字承接）。
    """
    depth = 0
    index = start
    while index < len(pattern):
        char = pattern[index]
        if char == '"':
            index += 1
            while index < len(pattern) and pattern[index] != '"':
                if pattern[index] == "\\":
                    index += 1
                index += 1
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    return -1


def _ftl_clean_pattern(pattern: str, depth: int = 0) -> list[str]:
    """Fluent 模式 → 文案行。

    placeable（{ $变量 }、{ -术语 }、
    { 消息 }、函数调用）不进正文，字符
    串字面量 placeable 留字面文字；
    select 表达式逐变体展开成行，前后
    文与每个变体拼成完整句。嵌套封顶
    防自引用式膨胀。
    """
    if depth > 8:
        return []
    start = pattern.find("{")
    if start < 0:
        return [pattern]
    end = _ftl_placeable_end(pattern, start)
    if end < 0:
        return [pattern]
    prefix = pattern[:start]
    suffix = pattern[end + 1 :]
    inner = pattern[start + 1 : end]
    arrow = inner.find("->")
    middles: list[str] = []
    if arrow >= 0:
        variants = inner[arrow + 2 :]
        marks = list(re.finditer(r"\*?\[[^\]]*\]", variants))
        for pos, mark in enumerate(marks):
            stop = marks[pos + 1].start() if pos + 1 < len(marks) else len(variants)
            middles.append(variants[mark.end() : stop])
        if not middles:
            middles = [""]
    else:
        literal = re.fullmatch(r'\s*"((?:[^"\\]|\\.)*)"\s*', inner, re.DOTALL)
        middles = [_strings_unescape(literal.group(1)) if literal else ""]
    lines: list[str] = []
    for middle in middles:
        for piece in _ftl_clean_pattern(middle, depth + 1):
            for tail in _ftl_clean_pattern(suffix, depth + 1):
                lines.append(prefix + piece + tail)
    return lines


_FTL_ENTRY_RE = re.compile(r"^(-?[A-Za-z][A-Za-z0-9_-]*)\s*=\s?(.*)$")
_FTL_ATTRIBUTE_RE = re.compile(r"^\s+\.([A-Za-z][A-Za-z0-9_-]*)\s*=\s?(.*)$")


def _ftl_lines(text: str) -> list[str]:
    """Fluent 文本 → 文案行。

    消息与属性（.attr）的值照进，术语
    （-term）是被引用的片段同样照进；
    # 注释不进，缩进续行并回当前值。
    无消息条目的普通文本回 []，不冒充
    本地化文件。
    """
    patterns: list[str] = []
    current: list[str] | None = None
    for raw_line in text.splitlines():
        if raw_line.lstrip().startswith("#"):
            continue
        # select 表达式未闭合时续行不看缩进
        # （收尾 } 常在第 0 列），花括号平衡
        # 前整段都属当前值。
        if current is not None:
            joined = "\n".join(current)
            if joined.count("{") > joined.count("}"):
                current.append(raw_line.strip())
                continue
        entry = _FTL_ENTRY_RE.match(raw_line)
        attribute = _FTL_ATTRIBUTE_RE.match(raw_line)
        if entry or attribute:
            if current is not None:
                patterns.append("\n".join(current))
            current = [(entry or attribute).group(2)]
            if len(patterns) >= _MAX_LOCALIZATION_ENTRIES:
                break
            continue
        if current is not None and raw_line[:1] in (" ", "\t") and raw_line.strip():
            current.append(raw_line.strip())
            continue
        if not raw_line.strip():
            continue
        if current is not None:
            patterns.append("\n".join(current))
            current = None
    if current is not None:
        patterns.append("\n".join(current))
    candidates: list[str] = []
    for pattern in patterns[:_MAX_LOCALIZATION_ENTRIES]:
        for line in _ftl_clean_pattern(pattern):
            cleaned = " ".join(line.split())
            if cleaned:
                candidates.append(cleaned)
    return _localization_lines(candidates)


_MO_CHARSET_RE = re.compile(rb"charset=([A-Za-z0-9_.\-]+)")


def _mo_lines(data: bytes) -> list[str]:
    """一份 .mo 字节 → 原文与译文行。

    只认魔数对账的 gettext 编译目录
    （大小端两形）；文件头条目（msgid
    空，装元数据）不进，msgctxt 上下文
    剥掉，复数 msgid/msgstr 逐形进，未
    译只进原文，同 .po 口径。编码按文
    件头 charset 声明解（gbk 按
    gb18030），声明缺失/解不动回落
    utf-8 替换解。表偏移逐项校验，越
    界条目跳过不拖垮其余。
    """
    if len(data) < 28:
        return []
    if data[:4] == b"\xde\x12\x04\x95":
        endian = "<"
    elif data[:4] == b"\x95\x04\x12\xde":
        endian = ">"
    else:
        return []
    try:
        _magic, _revision, count, orig_offset, trans_offset = struct.unpack_from(
            endian + "IIIII", data, 0
        )
    except struct.error:
        return []

    def table(offset: int) -> list[bytes] | None:
        if offset < 0 or offset + count * 8 > len(data):
            return None
        strings: list[bytes] = []
        for index in range(count):
            size, position = struct.unpack_from(endian + "II", data, offset + index * 8)
            if position + size > len(data):
                strings.append(b"")
            else:
                strings.append(data[position : position + size])
        return strings

    originals = table(orig_offset)
    translations = table(trans_offset)
    if originals is None or translations is None:
        return []
    encoding = "utf-8"
    for original, translation in zip(originals, translations):
        if not original:
            match = _MO_CHARSET_RE.search(translation)
            if match:
                try:
                    encoding = codecs.lookup(match.group(1).decode("ascii")).name
                except (LookupError, UnicodeDecodeError):
                    encoding = "utf-8"
                if encoding == "gbk":
                    encoding = "gb18030"
            break

    def decode(raw: bytes) -> str:
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            return raw.decode("utf-8", errors="replace")

    candidates: list[str] = []
    entries = 0
    for original, translation in zip(originals, translations):
        if entries >= _MAX_LOCALIZATION_ENTRIES:
            break
        if not original:
            continue
        entries += 1
        source = decode(original)
        if "\x04" in source:
            source = source.split("\x04", 1)[1]
        for piece in source.split("\x00"):
            if piece.strip():
                candidates.append(piece)
        for piece in decode(translation).split("\x00"):
            if piece.strip():
                candidates.append(piece)
    return _localization_lines(candidates)


def _expand_localization(document: Path) -> list[tuple[str, str]]:
    """展开本地化翻译 → [(text, URL)]。

    与乐谱同缓存/封顶口径（ADR-917）：
    文案抽成单个纯文本 .txt 进
    typetype-import-localization 缓存，
    键名/元数据/二进制资源不进正文。文
    本形编码走 decode_local_text（中文
    .strings/.ftl 常见 UTF-16/GBK）；坏
    文件/无文案回 []，调用方按空包承
    接。只读本地文件。
    """
    suffix = document.suffix.lower()
    if suffix not in LOCALIZATION_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-localization")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    if suffix == ".resx":
        lines = _resx_lines(data)
    elif suffix == ".strings":
        lines = _strings_lines(data)
    elif suffix == ".arb":
        lines = _arb_lines(data)
    elif suffix == ".mo":
        lines = _mo_lines(data)
    else:
        try:
            text = decode_local_text(data)
        except UnicodeDecodeError:
            return []
        lines = _ftl_lines(text)
    return _finish_text_extract(document, cache, "翻译", lines)


# ---- PostScript 展开（ADR-918） ----

# entered 是同步判定：show 次数与抽出
# 文字量封顶（同本地化条目口径，超限只
# 取前部）。只认 show 家族操作数，绝不
# 执行 PostScript：字体程序/图片数据/
# 未显示的字符串从不进正文。
_MAX_POSTSCRIPT_SHOWS = 100_000
_MAX_POSTSCRIPT_TEXT_CHARS = 16_000_000
_MAX_POSTSCRIPT_TOKENS = 4_000_000

_PS_SHOW_OPS = frozenset(
    {
        "show",
        "Tj",
        "ashow",
        "widthshow",
        "awidthshow",
        "xshow",
        "yshow",
        "xyshow",
        "kshow",
        # ADR-962：Illustrator 旧版
        # 形文本算子（点文字/路径
        # 文字 (串) Tx、段末 TX）。
        "Tx",
        "TX",
    }
)
_PS_DELIMITERS = b"()<>[]{}/%"
_PS_WHITESPACE = b"\x00\t\n\x0c\r "


def _ps_decode(raw: bytes) -> str:
    """show 字符串字节 → 文本（不可信回空）。

    顺序：UTF-16 BOM、UTF-16BE 无 BOM
    （CID UniGB-UCS2 常见形）、UTF-8、
    GB18030（中文 PS 字面串常见）、
    cp1252（WinAnsi）。控制字符占比过高
    视为子集字体字形码/二进制，不冒充
    正文。
    """
    if not raw:
        return ""
    if all(0x09 <= byte <= 0x0D or 0x20 <= byte <= 0x7E for byte in raw):
        # 纯可打印 ASCII 就是 ASCII，不按
        # UTF-16BE 双字节码误读。
        return raw.decode("ascii")
    text = ""
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = raw.decode("utf-16", errors="replace")
    elif len(raw) >= 4 and len(raw) % 2 == 0:
        pairs = list(zip(raw[::2], raw[1::2]))
        zero_high = sum(1 for high, _low in pairs if high == 0)
        cjk_high = sum(1 for high, _low in pairs if 0x4E <= high <= 0x9F)
        if zero_high + cjk_high >= len(pairs) * 0.8 and cjk_high:
            try:
                candidate = raw.decode("utf-16-be")
            except UnicodeDecodeError:
                candidate = ""
            if candidate and all(
                char.isprintable() or char in "\t " for char in candidate
            ):
                text = candidate
    if not text:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = ""
    if not text:
        try:
            candidate = raw.decode("gb18030")
        except UnicodeDecodeError:
            candidate = ""
        cjk = sum(1 for char in candidate if "\u4e00" <= char <= "\u9fff")
        if candidate and cjk >= 2 and cjk * 2 >= len(candidate.strip()):
            text = candidate
    if not text:
        text = raw.decode("cp1252", errors="replace")
    bad = sum(
        1
        for char in text
        if (not char.isprintable() and char not in "\t\n\r ") or char == "\ufffd"
    )
    if bad > max(1, len(text) // 10):
        return ""
    cleaned = "".join(
        char if char.isprintable() or char in "\t\n " else "" for char in text
    )
    return cleaned


class _PsTokenizer:
    """PostScript 字节 → token 流（有界）。

    token 形：("str", bytes) / ("name", s)
    / ("num", float) / ("op", s) /
    ("[", None) 等单字形。注释跳过；字
    面串嵌套括号与转义、十六进制串、
    ASCII85 串三形都认。只分词不执行。
    """

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0
        self.count = 0
        self._peeked: tuple[str, object] | None = None

    def peek(self) -> tuple[str, object] | None:
        if self._peeked is None:
            self._peeked = self._next()
        return self._peeked

    def next(self) -> tuple[str, object] | None:
        if self._peeked is not None:
            token, self._peeked = self._peeked, None
            return token
        return self._next()

    def skip_bytes(self, count: int) -> None:
        """跳过 RD/-| 后的二进制段（+1 空白）。"""
        self._peeked = None
        self.pos = min(len(self.data), self.pos + max(0, count) + 1)

    def skip_until_word(self, word: bytes) -> None:
        """跳到某词之后（eexec 加密段收尾）。"""
        self._peeked = None
        index = self.data.find(word, self.pos)
        self.pos = len(self.data) if index < 0 else index + len(word)

    def skip_inline_image(self) -> None:
        """跳过 ID 后的内联图片数据到 EI。"""
        self._peeked = None
        if self.pos < len(self.data) and self.data[self.pos] in _PS_WHITESPACE:
            self.pos += 1
        index = self.pos
        while True:
            index = self.data.find(b"EI", index)
            if index < 0:
                self.pos = len(self.data)
                return
            before = self.data[index - 1] if index else 0x20
            after_at = index + 2
            after = self.data[after_at] if after_at < len(self.data) else 0x20
            if before in _PS_WHITESPACE and (
                after in _PS_WHITESPACE or after in _PS_DELIMITERS
            ):
                self.pos = after_at
                return
            index += 2

    def _next(self) -> tuple[str, object] | None:
        data = self.data
        size = len(data)
        while self.pos < size:
            byte = data[self.pos]
            if byte in _PS_WHITESPACE:
                self.pos += 1
                continue
            if byte == 0x25:  # % 注释到行尾
                end = data.find(b"\n", self.pos)
                self.pos = size if end < 0 else end + 1
                continue
            break
        if self.pos >= size or self.count >= _MAX_POSTSCRIPT_TOKENS:
            return None
        self.count += 1
        byte = data[self.pos]
        if byte == 0x28:  # ( 字面串
            return ("str", self._literal_string())
        if byte == 0x3C:  # < 十六进制/ASCII85/字典
            if data[self.pos : self.pos + 2] == b"<<":
                self.pos += 2
                return ("<<", None)
            if data[self.pos : self.pos + 2] == b"<~":
                return ("str", self._ascii85_string())
            return ("str", self._hex_string())
        if data[self.pos : self.pos + 2] == b">>":
            self.pos += 2
            return (">>", None)
        if byte in b"[]{}":
            self.pos += 1
            return (chr(byte), None)
        if byte == 0x2F:  # /名字
            self.pos += 1
            return ("name", self._word())
        word = self._word()
        if not word:
            self.pos += 1
            return self._next()
        try:
            return ("num", float(word))
        except ValueError:
            return ("op", word)

    def _word(self) -> str:
        data = self.data
        start = self.pos
        while self.pos < len(data):
            byte = data[self.pos]
            if byte in _PS_WHITESPACE or byte in _PS_DELIMITERS:
                break
            self.pos += 1
        raw = data[start : self.pos]
        # 名字里的 #xx 十六进制转义还原。
        if b"#" in raw:
            raw = re.sub(
                rb"#([0-9A-Fa-f]{2})",
                lambda match: bytes([int(match.group(1), 16)]),
                raw,
            )
        return raw.decode("latin-1")

    def _literal_string(self) -> bytes:
        data = self.data
        self.pos += 1
        depth = 1
        out = bytearray()
        escapes = {
            0x6E: 0x0A,
            0x72: 0x0D,
            0x74: 0x09,
            0x62: 0x08,
            0x66: 0x0C,
            0x28: 0x28,
            0x29: 0x29,
            0x5C: 0x5C,
        }
        while self.pos < len(data) and depth:
            byte = data[self.pos]
            self.pos += 1
            if byte == 0x5C:  # 反斜杠转义
                if self.pos >= len(data):
                    break
                nxt = data[self.pos]
                if nxt in b"\r\n":  # 续行不进串
                    if nxt == 0x0D and data[self.pos + 1 : self.pos + 2] == b"\n":
                        self.pos += 1
                    self.pos += 1
                elif 0x30 <= nxt <= 0x37:  # 八进制至多三位
                    value = 0
                    for _ in range(3):
                        if self.pos < len(data) and 0x30 <= data[self.pos] <= 0x37:
                            value = value * 8 + data[self.pos] - 0x30
                            self.pos += 1
                        else:
                            break
                    out.append(value & 0xFF)
                elif nxt in escapes:
                    out.append(escapes[nxt])
                    self.pos += 1
                else:
                    out.append(nxt)
                    self.pos += 1
            elif byte == 0x28:
                depth += 1
                out.append(byte)
            elif byte == 0x29:
                depth -= 1
                if depth:
                    out.append(byte)
            else:
                out.append(byte)
        return bytes(out)

    def _hex_string(self) -> bytes:
        end = self.data.find(b">", self.pos)
        if end < 0:
            end = len(self.data)
        digits = re.sub(rb"[^0-9A-Fa-f]", b"", self.data[self.pos + 1 : end])
        self.pos = min(len(self.data), end + 1)
        if len(digits) % 2:
            digits += b"0"
        try:
            return bytes.fromhex(digits.decode("ascii"))
        except ValueError:
            return b""

    def _ascii85_string(self) -> bytes:
        end = self.data.find(b"~>", self.pos)
        if end < 0:
            end = len(self.data)
        chunk = self.data[self.pos : end + 2]
        self.pos = min(len(self.data), end + 2)
        try:
            return base64.a85decode(chunk, adobe=True)
        except ValueError:
            return b""


def _ps_strip_binary_sections(data: bytes) -> bytes:
    """剥 DSC 二进制段与字体程序段。

    %%BeginBinary/%%BeginData/%%BeginFont
    到对应 %%End* 整段不分词：图片数据与
    CharStrings 二进制里偶然的括号/Tj 不
    得冒充正文。段外逐字保留。ADR-962：
    %%BeginPrivate 私有段与 Illustrator
    %AI*_PrivateDataBegin/End 私有编辑
    数据段同剥，%%EOF 之后（Illustrator
    EPS 私有副本所在处）整段不扫——私有
    副本与页面正文同文，扫了必重复；
    %%BeginDocument 内嵌文档的 %%EOF
    不截断外层。
    """
    lines = data.split(b"\n")
    kept: list[bytes] = []
    skipping = ""
    document_depth = 0
    for line in lines:
        stripped = line.strip()
        if skipping:
            if stripped.startswith(b"%%End" + skipping.encode()) or (
                skipping == "AIPrivate" and b"PrivateDataEnd" in stripped
            ):
                skipping = ""
            continue
        if stripped.startswith(b"%%BeginDocument"):
            document_depth += 1
        elif stripped.startswith(b"%%EndDocument"):
            document_depth = max(0, document_depth - 1)
        elif not document_depth and (
            stripped == b"%%EOF" or stripped.startswith(b"%%EOF ")
        ):
            break
        if stripped.startswith(b"%AI") and b"PrivateDataBegin" in stripped:
            skipping = "AIPrivate"
            continue
        matched = False
        for section in ("Binary", "Data", "Font", "Preview", "Private"):
            if stripped.startswith(b"%%Begin" + section.encode()):
                skipping = section
                matched = True
                break
        if not matched:
            kept.append(line)
    return b"\n".join(kept)


def _ps_glyph_text(name: str) -> str:
    """glyphshow 字形名 → 字符（认不准回空）。"""
    if len(name) == 1:
        return name
    if name == "space":
        return " "
    for prefix in ("uni", "u"):
        if name.startswith(prefix):
            digits = name[len(prefix) :]
            if len(digits) >= 4 and len(digits) % 4 == 0:
                try:
                    return "".join(
                        chr(int(digits[i : i + 4], 16))
                        for i in range(0, len(digits), 4)
                    )
                except ValueError:
                    return ""
    return ""


def _postscript_lines(data: bytes) -> list[str]:
    """一份 .ps/.eps 字节 → 正文行。

    只认 %!PS 头（DOS EPS 二进制预览头按
    其偏移取 PostScript 段、预览图不读）；
    正文只取 show 家族/TJ/'/"/glyphshow
    的操作数与别名/字符串变量的实参，
    DSC %%Title 与 pdfmark DOCINFO 的
    Title/Author 作首行（无正文不冒充）。
    行界由 T*/'/"、Td/TD 纵移、Tm、BT/ET、
    moveto 纵移与 showpage 给出；TJ 大间
    距调整补空格。绝不执行：eexec 加密
    段、内联图片、RD 二进制段整段跳过。
    """
    if data.startswith(b"\xc5\xd0\xd3\xc6") and len(data) >= 30:
        # DOS EPS：头里是 PS 段偏移/长度与
        # TIFF/WMF 预览段，预览从不读。
        offset, length = struct.unpack_from("<II", data, 4)
        if offset + length > len(data) or not length:
            return []
        data = data[offset : offset + length]
    data = data.removeprefix(codecs.BOM_UTF8).lstrip()
    if not data.startswith(b"%!PS"):
        return []
    title = ""
    for line in data.split(b"\n", 64)[:64]:
        match = re.match(rb"%%Title:\s*(.+?)\s*$", line.strip())
        if match:
            raw_title = match.group(1)
            if raw_title.startswith(b"(") and raw_title.endswith(b")"):
                raw_title = raw_title[1:-1]
            title = _ps_decode(raw_title).strip()
            break
    tokenizer = _PsTokenizer(_ps_strip_binary_sections(data))
    lines: list[str] = []
    buffer: list[str] = []
    total_chars = 0
    shows = 0
    stack: list[tuple[str, object]] = []
    aliases: dict[str, str] = {}
    variables: dict[str, tuple[str, object]] = {}
    docinfo: list[str] = []
    last_move_y: float | None = None
    # ADR-962：缓冲是否由逐字 show
    # 攒成（路径文字/竖排），Tm 断
    # 行判定用。
    glyph_run = False

    def flush() -> None:
        nonlocal total_chars, glyph_run
        text = "".join(buffer).strip()
        buffer.clear()
        glyph_run = False
        for piece in text.splitlines():
            piece = piece.strip()
            if piece:
                lines.append(piece)
                total_chars += len(piece) + 1

    def emit(raw: bytes) -> None:
        nonlocal shows, glyph_run
        shows += 1
        text = _ps_decode(raw)
        if text and (any(char.isalnum() for char in text) or buffer):
            glyph_run = len(text) == 1 and (glyph_run or not buffer)
            buffer.append(text)

    def operand_text(token: tuple[str, object]) -> None:
        kind, value = token
        if kind == "str":
            emit(value)  # type: ignore[arg-type]
        elif kind == "name" and value in variables:
            operand_text(variables[value])  # type: ignore[index]
        elif kind == "array":
            for item in value:  # type: ignore[union-attr]
                if item[0] == "num":
                    # TJ 调整为负且大 = 词间
                    # 距，补一个空格。
                    if item[1] <= -250 and buffer and not buffer[-1].endswith(" "):
                        buffer.append(" ")
                else:
                    operand_text(item)

    def show_from_stack() -> None:
        for token in reversed(stack[-3:]):
            if token[0] in ("str", "array") or (
                token[0] == "name" and token[1] in variables
            ):
                operand_text(token)
                return

    def process(tokens: list[tuple[str, object]]) -> None:
        nonlocal shows, last_move_y, glyph_run
        index = 0
        while index < len(tokens):
            if shows >= _MAX_POSTSCRIPT_SHOWS or (
                total_chars > _MAX_POSTSCRIPT_TEXT_CHARS
            ):
                return
            kind, value = tokens[index]
            index += 1
            if kind != "op":
                stack.append((kind, value))
                del stack[:-64]
                continue
            op = aliases.get(value, value)  # type: ignore[arg-type]
            if value in variables and op == value:
                # 裸词引用字符串变量：把值压
                # 回栈，等 show 家族消费。
                stack.append(variables[value])  # type: ignore[index]
                continue
            if op in _PS_SHOW_OPS or op == "TJ":
                show_from_stack()
            elif op in ("'", '"'):
                flush()
                show_from_stack()
            elif op == "glyphshow":
                if stack and stack[-1][0] == "name":
                    text = _ps_glyph_text(stack[-1][1])  # type: ignore[arg-type]
                    if text:
                        shows += 1
                        glyph_run = len(text) == 1 and (glyph_run or not buffer)
                        buffer.append(text)
            elif op in ("T*", "BT", "ET", "showpage", "copypage"):
                flush()
            elif op in ("Td", "TD"):
                numbers = [item[1] for item in stack if item[0] == "num"]
                if len(numbers) >= 2 and numbers[-1] != 0:
                    flush()
                elif buffer and not buffer[-1].endswith(" "):
                    buffer.append(" ")
            elif op == "Tm":
                # ADR-962：路径文字逐字
                # Tm 定位（Illustrator 旧
                # 版形），逐字攒成的缓冲不
                # 因 Tm 断行否则一词碎成
                # 逐字行；竖排逐字同口径。
                if not glyph_run:
                    flush()
            elif op in ("moveto", "rmoveto"):
                numbers = [item[1] for item in stack if item[0] == "num"]
                if len(numbers) >= 2:
                    move_y = numbers[-1] if op == "moveto" else None
                    if (
                        move_y is not None
                        and last_move_y is not None
                        and move_y != last_move_y
                    ):
                        flush()
                    if move_y is not None:
                        last_move_y = move_y
            elif op == "pdfmark":
                flat: list[tuple[str, object]] = []
                for item in stack:
                    if item[0] == "array":
                        flat.extend(item[1])  # type: ignore[arg-type]
                    else:
                        flat.append(item)
                for at in range(len(flat) - 1):
                    name_token, value_token = flat[at], flat[at + 1]
                    if (
                        name_token[0] == "name"
                        and name_token[1] in ("Title", "Author")
                        and value_token[0] == "str"
                    ):
                        text = _ps_decode(value_token[1]).strip()  # type: ignore[arg-type]
                        if text and text not in docinfo:
                            docinfo.append(text)
            elif op == "dup":
                if stack:
                    stack.append(stack[-1])
                continue
            elif op == "pop":
                if stack:
                    stack.pop()
                continue
            elif op == "exch":
                if len(stack) >= 2:
                    stack[-1], stack[-2] = stack[-2], stack[-1]
                continue
            stack.clear()

    pdfmark_pending = [False]

    def collect_until(close: str) -> list[tuple[str, object]]:
        """收 [ ]/{ } 内 token（嵌套同形计数）。

        pdfmark 的 [ 是 mark 没有配对 ]：
        撞到 pdfmark 就停，交回主循环按
        mark 内容处理，不吞后续正文。
        """
        collected: list[tuple[str, object]] = []
        depth = 1
        open_kind = "[" if close == "]" else "{"
        while True:
            token = tokenizer.next()
            if token is None:
                break
            if close == "]" and depth == 1 and token == ("op", "pdfmark"):
                pdfmark_pending[0] = True
                break
            if token[0] == open_kind:
                depth += 1
            elif token[0] == close:
                depth -= 1
                if not depth:
                    break
            collected.append(token)
        return collected

    def resolve_arrays(
        tokens: list[tuple[str, object]],
    ) -> list[tuple[str, object]]:
        """[ ... ] 收成 array token（嵌套递归）。"""
        resolved: list[tuple[str, object]] = []
        index = 0
        while index < len(tokens):
            if tokens[index][0] == "[":
                depth = 1
                end = index + 1
                while end < len(tokens) and depth:
                    if tokens[end][0] == "[":
                        depth += 1
                    elif tokens[end][0] == "]":
                        depth -= 1
                    end += 1
                inner = resolve_arrays(tokens[index + 1 : end - 1])
                resolved.append(("array", inner))
                index = end
            else:
                resolved.append(tokens[index])
                index += 1
        return resolved

    while shows < _MAX_POSTSCRIPT_SHOWS and total_chars <= _MAX_POSTSCRIPT_TEXT_CHARS:
        token = tokenizer.next()
        if token is None:
            break
        kind, value = token
        if kind == "[":
            collected = resolve_arrays(collect_until("]"))
            if pdfmark_pending[0]:
                pdfmark_pending[0] = False
                stack.extend(collected)
                del stack[:-64]
                process([("op", "pdfmark")])
            else:
                stack.append(("array", collected))
                del stack[:-64]
            continue
        if kind == "{":
            body = resolve_arrays(collect_until("}"))
            following = tokenizer.peek()
            defined_name = stack[-1][1] if stack and stack[-1][0] == "name" else None
            if (
                defined_name is not None
                and following is not None
                and (following == ("op", "def") or following == ("op", "bind"))
            ):
                # /名 { ... } def：过程定义不
                # 执行；体内恰一个 show 家族
                # 操作且无字面串时记作别名
                # （dvips 的 /s {show} 形），
                # 调用处才抽实参。
                tokenizer.next()
                if following == ("op", "bind"):
                    after_bind = tokenizer.peek()
                    if after_bind == ("op", "def"):
                        tokenizer.next()
                ops = [item[1] for item in body if item[0] == "op"]
                has_string = any(item[0] == "str" for item in body)
                show_ops = [
                    item
                    for item in ops
                    if item in _PS_SHOW_OPS or item in ("TJ", "'", '"')
                ]
                if len(show_ops) == 1 and not has_string:
                    aliases[defined_name] = show_ops[0]  # type: ignore[assignment]
                stack.clear()
            else:
                # 非定义过程（exec/if/for 体）
                # 照常扫：show 操作数照抽。
                process(body)
            continue
        if kind == "op":
            if value == "eexec":
                tokenizer.skip_until_word(b"cleartomark")
                stack.clear()
                continue
            if value == "ID":
                tokenizer.skip_inline_image()
                stack.clear()
                continue
            if value in ("RD", "-|"):
                numbers = [item[1] for item in stack if item[0] == "num"]
                if numbers:
                    tokenizer.skip_bytes(int(numbers[-1]))
                stack.clear()
                continue
            if value == "def":
                if len(stack) >= 2 and stack[-2][0] == "name":
                    if stack[-1][0] in ("str", "array"):
                        variables[stack[-2][1]] = stack[-1]  # type: ignore[index]
                stack.clear()
                continue
            process([token])
            continue
        stack.append(token)
        del stack[:-64]
    flush()
    if not lines:
        return []
    head = [text for text in ([title] if title else []) + docinfo if text]
    for text in reversed(head):
        if text not in lines[: len(head) + 1]:
            lines.insert(0, text)
    return lines


def _expand_postscript(document: Path) -> list[tuple[str, str]]:
    """展开 PostScript → [(text, URL)]。

    与本地化翻译同缓存/封顶口径
    （ADR-918）：正文抽成单个纯文本
    .txt 进 typetype-import-postscript
    缓存，字体/图片/未显示字符串不进正
    文。坏文件/无正文回 []，调用方按空
    包承接。只读本地文件、绝不执行。
    """
    if document.suffix.lower() not in POSTSCRIPT_SUFFIXES + ILLUSTRATOR_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-postscript")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    return _finish_text_extract(document, cache, "PostScript", _postscript_lines(data))


# ---- 音频内嵌歌词展开（ADR-919） ----

# entered 是同步判定：只 seek 读标签区（文件头/
# 尾、FLAC 元数据块、MP4 moov、ASF 头对象），
# 音频数据从不读入，整文件大小不设限（FLAC/WAV
# 常超 64MiB）；单个标签区与抽出文字量封顶。封
# 面图/私有帧/编码器信息从不进正文，只有歌名歌
# 手、没有歌词/章节/简介时不冒充正文。
_MAX_AUDIO_TAG_BYTES = 32 * 1024 * 1024
_MAX_AUDIO_TEXT_CHARS = 16_000_000
_MAX_AUDIO_ENTRIES = 100_000


class _AudioTag:
    """一处标签抽出的文字（多处标签按优先级合并）。"""

    __slots__ = ("artist", "chapters", "description", "lyrics", "title")

    def __init__(self) -> None:
        self.title = ""
        self.artist = ""
        self.lyrics: list[str] = []
        self.chapters: list[str] = []
        self.description: list[str] = []

    def absorb(self, other: "_AudioTag") -> None:
        """把低优先级标签填进本标签的空缺字段。"""
        if not self.title:
            self.title = other.title
        if not self.artist:
            self.artist = other.artist
        if not self.lyrics:
            self.lyrics = other.lyrics
        if not self.chapters:
            self.chapters = other.chapters
        if not self.description:
            self.description = other.description


class _AudioReader:
    """有界 seek 读：只读标签区，越界回短读。"""

    __slots__ = ("_handle", "size")

    def __init__(self, handle, size: int) -> None:
        self._handle = handle
        self.size = size

    def read_at(self, offset: int, length: int) -> bytes:
        if offset < 0 or length <= 0 or offset >= self.size:
            return b""
        length = min(length, self.size - offset, _MAX_AUDIO_TAG_BYTES)
        self._handle.seek(offset)
        chunks: list[bytes] = []
        remaining = length
        while remaining > 0:
            chunk = self._handle.read(remaining)
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)


def _audio_plain_lines(text: str) -> list[str]:
    """简介/章节等纯文本 → 行（去空行、封顶）。"""
    lines: list[str] = []
    total = 0
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip().strip("\x00").strip()
        if not line:
            continue
        lines.append(line)
        total += len(line)
        if len(lines) >= _MAX_AUDIO_ENTRIES or total >= _MAX_AUDIO_TEXT_CHARS:
            break
    return lines


def _audio_lyrics_lines(text: str) -> list[str]:
    """内嵌歌词 → 行：LRC 时间戳形同 .lrc 口径。"""
    lines = _lrc_lines(text)
    capped: list[str] = []
    total = 0
    for line in lines[:_MAX_AUDIO_ENTRIES]:
        capped.append(line)
        total += len(line)
        if total >= _MAX_AUDIO_TEXT_CHARS:
            break
    return capped


def _audio_decode(raw: bytes) -> str:
    """标签字节 → 文本（中文标签常见 GBK 形）。"""
    try:
        return decode_local_text(raw)
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _id3_decode(raw: bytes, encoding: int) -> str:
    """ID3 文本帧字节按编码字节解码。"""
    raw = raw.rstrip(b"\x00")
    if not raw:
        return ""
    if encoding == 1:
        if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            return raw.decode("utf-16", errors="replace")
        return raw.decode("utf-16-le", errors="replace")
    if encoding == 2:
        return raw.decode("utf-16-be", errors="replace")
    # 0 是 ISO-8859-1、3 是 UTF-8；中文标签常把
    # GBK 塞进 0 号槽，同本地文本口径先试 UTF-8
    # 与 GB18030，解不开再回 Latin-1。
    return _audio_decode(raw)


def _id3_terminated(raw: bytes, pos: int, encoding: int) -> tuple[str, int]:
    """读一段以终止符结尾的 ID3 文本，返回 (文本, 次位)。"""
    if encoding in (1, 2):
        index = pos
        while index + 1 < len(raw) + 1:
            if raw[index : index + 2] == b"\x00\x00" and (index - pos) % 2 == 0:
                return _id3_decode(raw[pos:index], encoding), index + 2
            index += 1
        return _id3_decode(raw[pos:], encoding), len(raw)
    end = raw.find(b"\x00", pos)
    if end < 0:
        return _id3_decode(raw[pos:], encoding), len(raw)
    return _id3_decode(raw[pos:end], encoding), end + 1


def _id3_text_values(payload: bytes) -> list[str]:
    """ID3 文本帧 → 值列表（多值以终止符分隔）。"""
    if not payload:
        return []
    encoding = payload[0]
    values: list[str] = []
    pos = 1
    while pos < len(payload) and len(values) < _MAX_AUDIO_ENTRIES:
        value, pos = _id3_terminated(payload, pos, encoding)
        value = value.strip()
        if value:
            values.append(value)
        elif pos >= len(payload):
            break
    return values


def _id3_synchsafe(raw: bytes) -> int:
    value = 0
    for byte in raw:
        value = (value << 7) | (byte & 0x7F)
    return value


def _id3_frame_payload(payload: bytes, version: int, flags: int) -> bytes | None:
    """帧载荷去压缩/去 unsync；加密帧回 None。"""
    if version == 4:
        # 第二标志字节 %0h00kmnp：k=压缩 m=加密
        # n=unsync p=数据长度指示。
        if flags & 0x0004:  # 加密
            return None
        if flags & 0x0002:  # unsync
            payload = payload.replace(b"\xff\x00", b"\xff")
        if flags & 0x0001:  # 数据长度指示（synchsafe）
            if len(payload) < 4:
                return None
            payload = payload[4:]
        if flags & 0x0008:  # 压缩
            try:
                return zlib.decompress(payload, bufsize=_MAX_AUDIO_TAG_BYTES)[
                    :_MAX_AUDIO_TAG_BYTES
                ]
            except zlib.error:
                return None
        return payload
    # v2.3：第二标志字节 i=压缩 j=加密
    if flags & 0x0040:
        return None
    if flags & 0x0080:
        if len(payload) < 4:
            return None
        try:
            return zlib.decompress(payload[4:], bufsize=_MAX_AUDIO_TAG_BYTES)[
                :_MAX_AUDIO_TAG_BYTES
            ]
        except zlib.error:
            return None
    return payload


_ID3_V22_NAMES = {"TT2": "TIT2", "TP1": "TPE1", "ULT": "USLT", "SLT": "SYLT"}


def _id3_frames_tag(body: bytes, version: int) -> _AudioTag:
    """ID3v2 帧区 → 标签文字（封面/私有帧不读）。"""
    tag = _AudioTag()
    lyrics_candidates: list[list[str]] = []
    pos = 0
    frames = 0
    while frames < _MAX_AUDIO_ENTRIES:
        frames += 1
        if version == 2:
            if pos + 6 > len(body):
                break
            frame_id = body[pos : pos + 3].decode("latin-1")
            size = int.from_bytes(body[pos + 3 : pos + 6], "big")
            flags = 0
            header = 6
        else:
            if pos + 10 > len(body):
                break
            frame_id = body[pos : pos + 4].decode("latin-1")
            if version == 4:
                size = _id3_synchsafe(body[pos + 4 : pos + 8])
            else:
                size = int.from_bytes(body[pos + 4 : pos + 8], "big")
            flags = int.from_bytes(body[pos + 8 : pos + 10], "big")
            header = 10
        if not frame_id.strip("\x00") or size < 0:
            break
        start = pos + header
        end = min(start + size, len(body))
        payload = body[start:end]
        pos = start + size
        if size > len(body):
            break
        frame_id = _ID3_V22_NAMES.get(frame_id, frame_id)
        if frame_id not in ("TIT2", "TPE1", "USLT", "SYLT", "CHAP"):
            continue
        decoded = _id3_frame_payload(payload, version, flags)
        if decoded is None:
            continue
        payload = decoded
        if frame_id in ("TIT2", "TPE1"):
            values = _id3_text_values(payload)
            if values:
                joined = " / ".join(values)
                if frame_id == "TIT2" and not tag.title:
                    tag.title = values[0]
                elif frame_id == "TPE1" and not tag.artist:
                    tag.artist = joined
        elif frame_id == "USLT" and len(payload) > 4:
            encoding = payload[0]
            _desc, text_pos = _id3_terminated(payload, 4, encoding)
            lines = _audio_lyrics_lines(_id3_decode(payload[text_pos:], encoding))
            if lines:
                lyrics_candidates.append(lines)
        elif frame_id == "SYLT" and len(payload) > 6:
            encoding = payload[0]
            content_type = payload[5]
            if content_type not in (0, 1, 2):
                continue
            _desc, entry_pos = _id3_terminated(payload, 6, encoding)
            timed: list[tuple[int, int, str]] = []
            sequence = 0
            while entry_pos < len(payload) and sequence < _MAX_AUDIO_ENTRIES:
                text, entry_pos = _id3_terminated(payload, entry_pos, encoding)
                if entry_pos + 4 > len(payload):
                    break
                stamp = int.from_bytes(payload[entry_pos : entry_pos + 4], "big")
                entry_pos += 4
                text = text.strip()
                if text:
                    timed.append((stamp, sequence, text))
                sequence += 1
            timed.sort(key=lambda item: (item[0], item[1]))
            lines = [text for _stamp, _seq, text in timed]
            if lines:
                lyrics_candidates.append(lines)
        elif frame_id == "CHAP" and version in (3, 4):
            _element, sub_pos = _id3_terminated(payload, 0, 0)
            sub_pos += 16  # 起止时间与偏移
            if sub_pos < len(payload):
                sub = _id3_frames_tag(payload[sub_pos:], version)
                if sub.title:
                    tag.chapters.append(sub.title)
    if lyrics_candidates:
        # 多语言/多份歌词取最长一份，不拼凑。
        tag.lyrics = max(lyrics_candidates, key=lambda lines: sum(map(len, lines)))
    return tag


def _id3v2_at(reader: _AudioReader, offset: int) -> tuple[_AudioTag, int] | None:
    """指定偏移的 ID3v2 标签 → (标签, 标签总字节)。"""
    header = reader.read_at(offset, 10)
    if len(header) < 10 or header[:3] != b"ID3":
        return None
    version = header[3]
    if version not in (2, 3, 4):
        return None
    flags = header[5]
    size = _id3_synchsafe(header[6:10])
    if size > _MAX_AUDIO_TAG_BYTES:
        return None
    body = reader.read_at(offset + 10, size)
    total = 10 + size + (10 if version == 4 and flags & 0x10 else 0)
    if flags & 0x80:
        # 全标签 unsynchronisation：帧大小按解码后计。
        body = body.replace(b"\xff\x00", b"\xff")
    if version in (3, 4) and flags & 0x40 and len(body) >= 4:
        if version == 4:
            body = body[_id3_synchsafe(body[:4]) :]
        else:
            body = body[4 + int.from_bytes(body[:4], "big") :]
    return _id3_frames_tag(body, version), total


def _id3v2_bytes(data: bytes) -> _AudioTag | None:
    """内存中的 ID3v2 字节（WAV/AIFF 的 id3 块）。"""
    if len(data) < 10 or data[:3] != b"ID3":
        return None
    version = data[3]
    if version not in (2, 3, 4):
        return None
    flags = data[5]
    size = min(_id3_synchsafe(data[6:10]), len(data) - 10)
    body = data[10 : 10 + size]
    if flags & 0x80:
        body = body.replace(b"\xff\x00", b"\xff")
    if version in (3, 4) and flags & 0x40 and len(body) >= 4:
        if version == 4:
            body = body[_id3_synchsafe(body[:4]) :]
        else:
            body = body[4 + int.from_bytes(body[:4], "big") :]
    return _id3_frames_tag(body, version)


def _vorbis_comment_tag(data: bytes) -> _AudioTag:
    """Vorbis comment 字节 → 标签文字。"""
    tag = _AudioTag()
    if len(data) < 8:
        return tag
    pos = 0
    vendor_len = int.from_bytes(data[pos : pos + 4], "little")
    pos += 4 + vendor_len
    if pos + 4 > len(data):
        return tag
    count = int.from_bytes(data[pos : pos + 4], "little")
    pos += 4
    lyrics_candidates: list[list[str]] = []
    for _ in range(min(count, _MAX_AUDIO_ENTRIES)):
        if pos + 4 > len(data):
            break
        length = int.from_bytes(data[pos : pos + 4], "little")
        pos += 4
        entry = data[pos : pos + length]
        pos += length
        if length > _MAX_AUDIO_TAG_BYTES or b"=" not in entry:
            continue
        key, _eq, value = entry.partition(b"=")
        key_text = key.decode("ascii", errors="ignore").strip().upper()
        if key_text in ("METADATA_BLOCK_PICTURE", "COVERART"):
            continue
        value_text = _audio_decode(value)
        if key_text == "TITLE" and not tag.title:
            tag.title = value_text.strip()
        elif key_text in ("ARTIST", "PERFORMER") and not tag.artist:
            tag.artist = value_text.strip()
        elif key_text in ("LYRICS", "UNSYNCEDLYRICS", "UNSYNCED LYRICS"):
            lines = _audio_lyrics_lines(value_text)
            if lines:
                lyrics_candidates.append(lines)
        elif key_text == "DESCRIPTION" and not tag.description:
            tag.description = _audio_plain_lines(value_text)
    if lyrics_candidates:
        tag.lyrics = max(lyrics_candidates, key=lambda lines: sum(map(len, lines)))
    return tag


def _flac_tag(reader: _AudioReader, offset: int) -> _AudioTag | None:
    """原生 FLAC 元数据块 → 标签（图片块 seek 跳过）。"""
    if reader.read_at(offset, 4) != b"fLaC":
        return None
    pos = offset + 4
    for _ in range(128):
        header = reader.read_at(pos, 4)
        if len(header) < 4:
            return None
        last = bool(header[0] & 0x80)
        block_type = header[0] & 0x7F
        length = int.from_bytes(header[1:4], "big")
        if block_type == 4:
            if length > _MAX_AUDIO_TAG_BYTES:
                return None
            return _vorbis_comment_tag(reader.read_at(pos + 4, length))
        pos += 4 + length
        if last or pos >= reader.size:
            return None
    return None


def _ogg_flac_tag(data: bytes) -> _AudioTag | None:
    """Ogg FLAC 已组装字节里的元数据块 → 标签。"""
    start = data.find(b"fLaC")
    if start < 0:
        return None
    pos = start + 4
    for _ in range(128):
        if pos + 4 > len(data):
            return None
        last = bool(data[pos] & 0x80)
        block_type = data[pos] & 0x7F
        length = int.from_bytes(data[pos + 1 : pos + 4], "big")
        if block_type == 4:
            if pos + 4 + length > len(data):
                return None
            return _vorbis_comment_tag(data[pos + 4 : pos + 4 + length])
        pos += 4 + length
        if last:
            return None
    return None


def _ogg_tag(reader: _AudioReader, offset: int) -> _AudioTag | None:
    """Ogg 页组装首批包 → Vorbis/Opus/Speex/FLAC 标签。"""
    pos = offset
    packets: dict[int, bytearray] = {}
    speex_serials: set[int] = set()
    flac_serials: set[int] = set()
    read_bytes = 0
    for _ in range(1024):
        header = reader.read_at(pos, 27)
        if len(header) < 27 or header[:4] != b"OggS":
            return None
        serial = int.from_bytes(header[14:18], "little")
        segment_count = header[26]
        table = reader.read_at(pos + 27, segment_count)
        if len(table) < segment_count:
            return None
        page_size = sum(table)
        read_bytes += 27 + segment_count + page_size
        if read_bytes > _MAX_AUDIO_TAG_BYTES:
            return None
        data = reader.read_at(pos + 27 + segment_count, page_size)
        pos += 27 + segment_count + page_size
        packet = packets.setdefault(serial, bytearray())
        cursor = 0
        for segment in table:
            packet += data[cursor : cursor + segment]
            cursor += segment
            if len(packet) > _MAX_AUDIO_TAG_BYTES:
                return None
            if segment < 255:
                complete = bytes(packet)
                packet.clear()
                if complete.startswith(b"\x03vorbis"):
                    return _vorbis_comment_tag(complete[7:])
                if complete.startswith(b"OpusTags"):
                    return _vorbis_comment_tag(complete[8:])
                if complete.startswith(b"Speex"):
                    speex_serials.add(serial)
                    continue
                if serial in speex_serials:
                    return _vorbis_comment_tag(complete)
                if complete.startswith(b"\x7fFLAC"):
                    flac_serials.add(serial)
                    tag = _ogg_flac_tag(complete)
                    if tag is not None:
                        return tag
                    packet += complete
                    continue
                if serial in flac_serials:
                    packet += complete
                    tag = _ogg_flac_tag(bytes(packet))
                    if tag is not None:
                        return tag
                    continue
    return None


def _mp4_atom_walk(data: bytes, start: int, end: int) -> list[tuple[bytes, int, int]]:
    """MP4 原子表 [(类型, 载荷起, 载荷止)]，有界。"""
    atoms: list[tuple[bytes, int, int]] = []
    pos = start
    while pos + 8 <= end and len(atoms) < _MAX_AUDIO_ENTRIES:
        size = int.from_bytes(data[pos : pos + 4], "big")
        atom_type = data[pos + 4 : pos + 8]
        header = 8
        if size == 1:
            if pos + 16 > end:
                break
            size = int.from_bytes(data[pos + 8 : pos + 16], "big")
            header = 16
        elif size == 0:
            size = end - pos
        if size < header:
            break
        atoms.append((atom_type, pos + header, min(pos + size, end)))
        pos += size
    return atoms


def _mp4_data_text(data: bytes, start: int, end: int) -> str:
    """ilst 的 data 原子 → 文本（UTF-8/UTF-16）。"""
    if end - start < 8:
        return ""
    data_type = int.from_bytes(data[start : start + 4], "big") & 0xFFFFFF
    payload = data[start + 8 : end]
    if data_type == 2:
        if payload.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            return payload.decode("utf-16", errors="replace")
        return payload.decode("utf-16-be", errors="replace")
    return _audio_decode(payload)


def _mp4_ilst_tag(data: bytes, start: int, end: int, tag: _AudioTag) -> None:
    for atom_type, payload_start, payload_end in _mp4_atom_walk(data, start, end):
        for child_type, child_start, child_end in _mp4_atom_walk(
            data, payload_start, payload_end
        ):
            if child_type != b"data":
                continue
            text = _mp4_data_text(data, child_start, child_end)
            if atom_type == b"\xa9nam" and not tag.title:
                tag.title = text.strip()
            elif atom_type in (b"\xa9ART", b"aART") and not tag.artist:
                tag.artist = text.strip()
            elif atom_type == b"\xa9lyr" and not tag.lyrics:
                tag.lyrics = _audio_lyrics_lines(text)
            elif atom_type in (b"desc", b"ldes") and not tag.description:
                tag.description = _audio_plain_lines(text)


def _mp4_chpl_tag(data: bytes, start: int, end: int, tag: _AudioTag) -> None:
    """Nero chpl 章节表 → 章节标题。"""
    pos = start + 5  # 版本/标志 + 保留字节
    if pos + 4 > end:
        return
    count = int.from_bytes(data[pos : pos + 4], "big")
    pos += 4
    for _ in range(min(count, _MAX_AUDIO_ENTRIES)):
        if pos + 9 > end:
            break
        pos += 8  # 时间戳（100ns）
        title_len = data[pos]
        pos += 1
        title = _audio_decode(data[pos : pos + title_len]).strip()
        pos += title_len
        if title:
            tag.chapters.append(title)


def _mp4_tag(reader: _AudioReader) -> _AudioTag | None:
    """MP4/M4A：seek 走顶层原子，只读 moov。"""
    pos = 0
    moov: bytes | None = None
    for _ in range(_MAX_AUDIO_ENTRIES):
        header = reader.read_at(pos, 16)
        if len(header) < 8:
            break
        size = int.from_bytes(header[:4], "big")
        atom_type = header[4:8]
        header_len = 8
        if size == 1:
            if len(header) < 16:
                break
            size = int.from_bytes(header[8:16], "big")
            header_len = 16
        elif size == 0:
            size = reader.size - pos
        if size < header_len:
            break
        if atom_type == b"moov":
            moov = reader.read_at(pos + header_len, size - header_len)
            break
        pos += size
        if pos >= reader.size:
            break
    if moov is None:
        return None
    tag = _AudioTag()
    for atom_type, start, end in _mp4_atom_walk(moov, 0, len(moov)):
        if atom_type == b"udta":
            for child_type, child_start, child_end in _mp4_atom_walk(moov, start, end):
                if child_type == b"meta":
                    for meta_type, meta_start, meta_end in _mp4_atom_walk(
                        moov, child_start + 4, child_end
                    ):
                        if meta_type == b"ilst":
                            _mp4_ilst_tag(moov, meta_start, meta_end, tag)
                elif child_type == b"chpl":
                    _mp4_chpl_tag(moov, child_start, child_end, tag)
        elif atom_type == b"meta":
            for meta_type, meta_start, meta_end in _mp4_atom_walk(moov, start + 4, end):
                if meta_type == b"ilst":
                    _mp4_ilst_tag(moov, meta_start, meta_end, tag)
    return tag


def _riff_tag(reader: _AudioReader) -> _AudioTag | None:
    """WAV：seek 走 RIFF 块，读 id3 块与 LIST INFO。"""
    header = reader.read_at(0, 12)
    if len(header) < 12 or header[:4] not in (b"RIFF", b"RF64"):
        return None
    if header[8:12] != b"WAVE":
        return None
    tag = _AudioTag()
    pos = 12
    for _ in range(10_000):
        chunk_header = reader.read_at(pos, 8)
        if len(chunk_header) < 8:
            break
        chunk_id = chunk_header[:4]
        size = int.from_bytes(chunk_header[4:8], "little")
        payload = pos + 8
        if size == 0xFFFFFFFF:
            break
        if chunk_id in (b"id3 ", b"ID3 ") and size <= _MAX_AUDIO_TAG_BYTES:
            found = _id3v2_bytes(reader.read_at(payload, size))
            if found is not None:
                tag.absorb(found)
        elif chunk_id == b"LIST" and size <= _MAX_AUDIO_TAG_BYTES:
            data = reader.read_at(payload, size)
            if data[:4] == b"INFO":
                sub = 4
                while sub + 8 <= len(data):
                    sub_id = data[sub : sub + 4]
                    sub_size = int.from_bytes(data[sub + 4 : sub + 8], "little")
                    value = _audio_decode(data[sub + 8 : sub + 8 + sub_size]).strip(
                        "\x00 "
                    )
                    if sub_id == b"INAM" and value and not tag.title:
                        tag.title = value
                    elif sub_id == b"IART" and value and not tag.artist:
                        tag.artist = value
                    elif sub_id == b"ILYR" and value and not tag.lyrics:
                        tag.lyrics = _audio_lyrics_lines(value)
                    sub += 8 + sub_size + (sub_size & 1)
        pos = payload + size + (size & 1)
        if pos >= reader.size:
            break
    return tag


def _aiff_tag(reader: _AudioReader) -> _AudioTag | None:
    """AIFF/AIFC：seek 走 FORM 块，读 ID3 与名称块。"""
    header = reader.read_at(0, 12)
    if len(header) < 12 or header[:4] != b"FORM":
        return None
    if header[8:12] not in (b"AIFF", b"AIFC"):
        return None
    tag = _AudioTag()
    pos = 12
    for _ in range(10_000):
        chunk_header = reader.read_at(pos, 8)
        if len(chunk_header) < 8:
            break
        chunk_id = chunk_header[:4]
        size = int.from_bytes(chunk_header[4:8], "big")
        payload = pos + 8
        if chunk_id in (b"ID3 ", b"id3 ") and size <= _MAX_AUDIO_TAG_BYTES:
            found = _id3v2_bytes(reader.read_at(payload, size))
            if found is not None:
                tag.absorb(found)
        elif chunk_id in (b"NAME", b"AUTH", b"ANNO") and size <= 1_048_576:
            value = _audio_decode(reader.read_at(payload, size)).strip("\x00 ")
            if chunk_id == b"NAME" and value and not tag.title:
                tag.title = value
            elif chunk_id == b"AUTH" and value and not tag.artist:
                tag.artist = value
            elif chunk_id == b"ANNO" and value and not tag.description:
                tag.description = _audio_plain_lines(value)
        pos = payload + size + (size & 1)
        if pos >= reader.size:
            break
    return tag


_ASF_CONTENT_DESC = bytes.fromhex("3326b2758e66cf11a6d900aa0062ce6c")
_ASF_EXT_CONTENT_DESC = bytes.fromhex("4026b2758e66cf11a6d900aa0062ce6c")


def _asf_utf16(raw: bytes) -> str:
    return raw.decode("utf-16-le", errors="replace").strip("\x00 ")


def _asf_synced_lyrics(raw: bytes) -> list[str]:
    """WM/Lyrics_Synchronised → 按时间排序的歌词行。"""
    pos = 0
    while pos + 1 < len(raw) and raw[pos : pos + 2] != b"\x00\x00":
        pos += 2
    pos += 2  # 语言串终止符
    if pos + 5 > len(raw):
        return []
    pos += 1  # 歌词类型（1=同步）
    count = int.from_bytes(raw[pos : pos + 4], "little")
    pos += 4
    timed: list[tuple[int, int, str]] = []
    for sequence in range(min(count, _MAX_AUDIO_ENTRIES)):
        if pos + 4 > len(raw):
            break
        stamp = int.from_bytes(raw[pos : pos + 4], "little")
        pos += 4
        end = pos
        while end + 1 < len(raw) + 1 and raw[end : end + 2] != b"\x00\x00":
            end += 2
        text = _asf_utf16(raw[pos:end])
        pos = end + 2
        if text:
            timed.append((stamp, sequence, text))
    timed.sort(key=lambda item: (item[0], item[1]))
    return [text for _stamp, _seq, text in timed]


def _asf_tag(reader: _AudioReader) -> _AudioTag | None:
    """WMA/ASF：只走头对象，读内容描述对象。"""
    header = reader.read_at(0, 30)
    if len(header) < 30 or header[:16] != bytes.fromhex(
        "3026b2758e66cf11a6d900aa0062ce6c"
    ):
        return None
    header_size = int.from_bytes(header[16:24], "little")
    if header_size > _MAX_AUDIO_TAG_BYTES:
        return None
    data = reader.read_at(30, header_size - 30)
    tag = _AudioTag()
    pos = 0
    while pos + 24 <= len(data):
        guid = data[pos : pos + 16]
        size = int.from_bytes(data[pos + 16 : pos + 24], "little")
        if size < 24:
            break
        payload = data[pos + 24 : pos + size]
        if guid == _ASF_CONTENT_DESC and len(payload) >= 10:
            lengths = [
                int.from_bytes(payload[i : i + 2], "little") for i in range(0, 10, 2)
            ]
            cursor = 10
            fields: list[str] = []
            for length in lengths:
                fields.append(_asf_utf16(payload[cursor : cursor + length]))
                cursor += length
            if fields and fields[0] and not tag.title:
                tag.title = fields[0]
            if len(fields) > 1 and fields[1] and not tag.artist:
                tag.artist = fields[1]
            if len(fields) > 3 and fields[3] and not tag.description:
                # ADR-920：内容描述的 Description
                # 字段作简介兜底（音频/视频同口径）。
                tag.description = _audio_plain_lines(fields[3])
        elif guid == _ASF_EXT_CONTENT_DESC and len(payload) >= 2:
            count = int.from_bytes(payload[:2], "little")
            cursor = 2
            for _ in range(min(count, _MAX_AUDIO_ENTRIES)):
                if cursor + 2 > len(payload):
                    break
                name_len = int.from_bytes(payload[cursor : cursor + 2], "little")
                cursor += 2
                name = _asf_utf16(payload[cursor : cursor + name_len])
                cursor += name_len
                if cursor + 4 > len(payload):
                    break
                value_type = int.from_bytes(payload[cursor : cursor + 2], "little")
                value_len = int.from_bytes(payload[cursor + 2 : cursor + 4], "little")
                cursor += 4
                value = payload[cursor : cursor + value_len]
                cursor += value_len
                if name == "WM/Lyrics" and value_type == 0 and not tag.lyrics:
                    tag.lyrics = _audio_lyrics_lines(_asf_utf16(value))
                elif name == "WM/Lyrics_Synchronised" and not tag.lyrics:
                    tag.lyrics = _asf_synced_lyrics(value)
        pos += size
    return tag


def _ape_items_tag(data: bytes, count: int) -> _AudioTag:
    tag = _AudioTag()
    pos = 0
    for _ in range(min(count, _MAX_AUDIO_ENTRIES)):
        if pos + 8 > len(data):
            break
        value_size = int.from_bytes(data[pos : pos + 4], "little")
        flags = int.from_bytes(data[pos + 4 : pos + 8], "little")
        key_end = data.find(b"\x00", pos + 8)
        if key_end < 0:
            break
        key = data[pos + 8 : key_end].decode("ascii", errors="ignore")
        value_start = key_end + 1
        value = data[value_start : value_start + value_size]
        pos = value_start + value_size
        if (flags >> 1) & 0x3:  # 二进制/外链条目不读
            continue
        key_text = key.strip().upper()
        value_text = _audio_decode(value)
        if key_text == "TITLE" and not tag.title:
            tag.title = value_text.strip()
        elif key_text == "ARTIST" and not tag.artist:
            tag.artist = value_text.strip()
        elif key_text in ("LYRICS", "UNSYNCEDLYRICS", "UNSYNCED LYRICS"):
            if not tag.lyrics:
                tag.lyrics = _audio_lyrics_lines(value_text)
    return tag


def _ape_tag(reader: _AudioReader) -> _AudioTag | None:
    """APEv2 标签（文件尾 footer 或文件头 header）。"""
    for footer_pos in (reader.size - 32, reader.size - 32 - 128):
        footer = reader.read_at(footer_pos, 32)
        if len(footer) == 32 and footer[:8] == b"APETAGEX":
            tag_size = int.from_bytes(footer[12:16], "little")
            count = int.from_bytes(footer[16:20], "little")
            items_size = tag_size - 32
            if 0 <= items_size <= _MAX_AUDIO_TAG_BYTES:
                data = reader.read_at(footer_pos - items_size, items_size)
                return _ape_items_tag(data, count)
    header = reader.read_at(0, 32)
    if len(header) == 32 and header[:8] == b"APETAGEX":
        tag_size = int.from_bytes(header[12:16], "little")
        count = int.from_bytes(header[16:20], "little")
        items_size = tag_size - 32
        if 0 <= items_size <= _MAX_AUDIO_TAG_BYTES:
            return _ape_items_tag(reader.read_at(32, items_size), count)
    return None


def _lyrics3_tag(reader: _AudioReader) -> _AudioTag | None:
    """Lyrics3v2（文件尾，ID3v1 之前）→ 标签。"""
    for end in (reader.size, reader.size - 128):
        marker = reader.read_at(end - 9, 9)
        if marker != b"LYRICS200":
            continue
        size_field = reader.read_at(end - 15, 6)
        if not size_field.isdigit():
            return None
        total = int(size_field)
        if total > _MAX_AUDIO_TAG_BYTES:
            return None
        data = reader.read_at(end - 15 - total, total)
        if not data.startswith(b"LYRICSBEGIN"):
            return None
        tag = _AudioTag()
        pos = len(b"LYRICSBEGIN")
        while pos + 8 <= len(data):
            field_id = data[pos : pos + 3].decode("latin-1")
            size_field = data[pos + 3 : pos + 8]
            if not size_field.isdigit():
                break
            size = int(size_field)
            value = _audio_decode(data[pos + 8 : pos + 8 + size])
            pos += 8 + size
            if field_id == "LYR" and not tag.lyrics:
                tag.lyrics = _audio_lyrics_lines(value)
            elif field_id == "ETT" and not tag.title:
                tag.title = value.strip()
            elif field_id == "EAR" and not tag.artist:
                tag.artist = value.strip()
        return tag
    return None


def _id3v1_tag(reader: _AudioReader) -> _AudioTag | None:
    """ID3v1 尾标签：只有歌名歌手，作首行补位。"""
    data = reader.read_at(reader.size - 128, 128)
    if len(data) < 128 or data[:3] != b"TAG":
        return None
    tag = _AudioTag()
    tag.title = _audio_decode(data[3:33]).strip("\x00 ")
    tag.artist = _audio_decode(data[33:63]).strip("\x00 ")
    return tag


def _dsf_tag(reader: _AudioReader) -> _AudioTag | None:
    """DSF：头里元数据偏移指向 ID3v2。"""
    header = reader.read_at(0, 28)
    if len(header) < 28 or header[:4] != b"DSD ":
        return None
    metadata_offset = int.from_bytes(header[20:28], "little")
    if metadata_offset <= 0 or metadata_offset >= reader.size:
        return None
    found = _id3v2_at(reader, metadata_offset)
    return found[0] if found else None


def _dff_tag(reader: _AudioReader) -> _AudioTag | None:
    """DFF：FRM8 块表里的 ID3 块。"""
    header = reader.read_at(0, 16)
    if len(header) < 16 or header[:4] != b"FRM8" or header[12:16] != b"DSD ":
        return None
    pos = 16
    for _ in range(10_000):
        chunk_header = reader.read_at(pos, 12)
        if len(chunk_header) < 12:
            break
        chunk_id = chunk_header[:4]
        size = int.from_bytes(chunk_header[4:12], "big")
        payload = pos + 12
        if chunk_id in (b"ID3 ", b"id3 ") and size <= _MAX_AUDIO_TAG_BYTES:
            return _id3v2_bytes(reader.read_at(payload, size))
        pos = payload + size + (size & 1)
        if pos >= reader.size:
            break
    return None


def _audio_tag(document: Path, suffix: str) -> _AudioTag:
    """按后缀分发到容器标签解析，多处标签合并。"""
    tag = _AudioTag()
    try:
        handle = open_regular_file(document, "rb")
    except OSError:
        return tag
    with handle:
        reader = _AudioReader(handle, os.fstat(handle.fileno()).st_size)
        found: list[_AudioTag | None] = []
        if suffix in (".m4a", ".m4b"):
            found.append(_mp4_tag(reader))
        elif suffix in (".wav", ".wave"):
            found.append(_riff_tag(reader))
        elif suffix in (".aif", ".aiff", ".aifc"):
            found.append(_aiff_tag(reader))
        elif suffix == ".wma":
            found.append(_asf_tag(reader))
        elif suffix == ".dsf":
            found.append(_dsf_tag(reader))
        elif suffix == ".dff":
            found.append(_dff_tag(reader))
        elif suffix == ".flac":
            head = _id3v2_at(reader, 0)
            if head is not None:
                found.append(head[0])
                found.append(_flac_tag(reader, head[1]))
            else:
                found.append(_flac_tag(reader, 0))
            found.append(_ape_tag(reader))
        elif suffix in (".ogg", ".oga", ".opus", ".spx"):
            head = _id3v2_at(reader, 0)
            if head is not None:
                found.append(head[0])
                found.append(_ogg_tag(reader, head[1]))
            else:
                found.append(_ogg_tag(reader, 0))
        elif suffix in (".ape", ".mpc", ".wv", ".tta", ".ofr", ".ofs", ".tak"):
            head = _id3v2_at(reader, 0)
            if head is not None:
                found.append(head[0])
            found.append(_ape_tag(reader))
            found.append(_id3v1_tag(reader))
        else:  # .mp3/.aac
            head = _id3v2_at(reader, 0)
            if head is not None:
                found.append(head[0])
            if suffix == ".mp3":
                found.append(_ape_tag(reader))
                found.append(_lyrics3_tag(reader))
                found.append(_id3v1_tag(reader))
        for item in found:
            if item is not None:
                tag.absorb(item)
    return tag


def _audio_lines(document: Path) -> list[str]:
    """音频标签 → 正文行：歌词优先，章节/简介兜底。"""
    tag = _audio_tag(document, document.suffix.lower())
    body = tag.lyrics or tag.chapters or tag.description
    if not body:
        return []
    header = " - ".join(part for part in (tag.title, tag.artist) if part)
    lines = [header, *body] if header and header != body[0] else list(body)
    capped: list[str] = []
    total = 0
    for line in lines[: _MAX_AUDIO_ENTRIES + 1]:
        capped.append(line)
        total += len(line)
        if total >= _MAX_AUDIO_TEXT_CHARS:
            break
    return capped


def _expand_audio(document: Path) -> list[tuple[str, str]]:
    """展开音频内嵌歌词 → [(text, URL)]。

    与 PostScript 同缓存口径（ADR-919）：歌词抽
    成单个纯文本 .txt 进 typetype-import-audio
    缓存；只 seek 读标签区、音频数据从不读入，
    封面图/私有帧不进正文。坏文件/无歌词章节简
    介回 []，调用方按空包承接。只读本地文件。
    """
    if document.suffix.lower() not in AUDIO_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-audio")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "音频", _audio_lines(document))


# ---- 视频内嵌字幕展开（ADR-920） ----

# entered 是同步判定：只 seek 走容器结构
# （MP4 原子/样本表、MKV EBML 元素、AVI
# 块表、FLV 标签头、ASF 头对象），音视频
# 数据一律按尺寸跳过不读入，整文件大小不
# 设限；单个结构区/单条字幕与抽出文字量
# 封顶，扫描的块/标签数封顶。位图字幕
# （PGS/VobSub/DVB）无文字层不抽；只有
# 片名、没有字幕/章节/简介时不冒充正文。
_MAX_VIDEO_TEXT_CHARS = 16_000_000
_MAX_VIDEO_ENTRIES = 100_000
_MAX_VIDEO_SCAN = 1_000_000
_MAX_VIDEO_CUE_BYTES = 256 * 1024
_MAX_VIDEO_META_BYTES = 16 * 1024 * 1024


class _VideoText:
    """一处视频容器抽出的文字。"""

    __slots__ = ("chapters", "description", "header", "subtitles")

    def __init__(self) -> None:
        self.header = ""
        self.subtitles: list[str] = []
        self.chapters: list[str] = []
        self.description: list[str] = []


def _video_cue_lines(text: str) -> list[str]:
    """一条字幕文本 → 台词行（ASS 换行/标签剥净）。"""
    cue = (
        text.replace("\\N", "\n")
        .replace("\\n", "\n")
        .replace("\\h", " ")
        .strip("\x00 ")
    )
    if cue.lower().startswith("dialogue:"):
        return _ass_lines("[Events]\n" + cue)
    return _clean_cue_text(cue)


def _video_add_lines(target: list[str], lines: list[str]) -> bool:
    """台词行并入 target（相邻重复只留一条）。

    回 False 表示已达条目/字数封顶，调用方停扫。
    """
    if lines and target[-len(lines) :] == lines:
        # 整条 cue 与上一条相同（样本重复）只留一条。
        return True
    total = sum(len(line) for line in target)
    for line in lines:
        if target and target[-1] == line:
            continue
        target.append(line)
        total += len(line)
        if len(target) >= _MAX_VIDEO_ENTRIES or total >= _MAX_VIDEO_TEXT_CHARS:
            return False
    return True


def _video_pick_track(
    tracks: list[tuple[bool, bool, list[str]]],
) -> list[str]:
    """多条字幕轨选一条：非强制默认轨优先，
    其次台词字数最多的一条（强制轨多是招牌
    字幕，双语轨不拼凑以免逐句重复）。"""
    candidates = [track for track in tracks if track[2]]
    if not candidates:
        return []
    for forced, default, lines in candidates:
        if default and not forced:
            return lines
    return max(candidates, key=lambda track: sum(len(line) for line in track[2]))[2]


def _video_body(video: _VideoText) -> list[str]:
    """字幕优先，章节、简介兜底；片名作首行。"""
    body = video.subtitles or video.chapters or video.description
    if not body:
        return []
    lines = [video.header, *body] if video.header and video.header != body[0] else body
    capped: list[str] = []
    total = 0
    for line in lines[: _MAX_VIDEO_ENTRIES + 1]:
        capped.append(line)
        total += len(line)
        if total >= _MAX_VIDEO_TEXT_CHARS:
            break
    return capped


def _mp4_top_atoms(reader: _AudioReader) -> list[tuple[bytes, int, int]]:
    """顶层原子 [(类型, 载荷起, 载荷止)]，seek 走。"""
    atoms: list[tuple[bytes, int, int]] = []
    pos = 0
    while pos + 8 <= reader.size and len(atoms) < _MAX_VIDEO_SCAN:
        header = reader.read_at(pos, 16)
        if len(header) < 8:
            break
        size = int.from_bytes(header[:4], "big")
        atom_type = header[4:8]
        header_len = 8
        if size == 1:
            if len(header) < 16:
                break
            size = int.from_bytes(header[8:16], "big")
            header_len = 16
        elif size == 0:
            size = reader.size - pos
        if size < header_len:
            break
        atoms.append((atom_type, pos + header_len, min(pos + size, reader.size)))
        pos += size
    return atoms


def _mp4_sample_text(fmt: bytes, payload: bytes) -> list[str]:
    """一个字幕样本 → 台词行（tx3g/text/stpp/wvtt）。"""
    if fmt == b"stpp":
        try:
            root = ElementTree.fromstring(payload)
        except ElementTree.ParseError:
            return []
        lines: list[str] = []
        for node in root.iter():
            if node.tag.rsplit("}", 1)[-1] == "p":
                text = "".join(node.itertext())
                lines.extend(_video_cue_lines(text))
        return lines
    if fmt == b"wvtt":
        lines = []
        for box_type, start, end in _mp4_atom_walk(payload, 0, len(payload)):
            if box_type != b"vttc":
                continue
            for child_type, child_start, child_end in _mp4_atom_walk(
                payload, start, end
            ):
                if child_type == b"payl":
                    lines.extend(
                        _video_cue_lines(_audio_decode(payload[child_start:child_end]))
                    )
        return lines
    # tx3g/text/sbtl/subt：uint16 长度 + 文本，
    # 其后是样式盒；个别 QuickTime text 样本无
    # 长度前缀，长度对不上就整段当文本。
    raw = payload
    if len(payload) >= 2:
        declared = int.from_bytes(payload[:2], "big")
        if declared <= len(payload) - 2:
            raw = payload[2 : 2 + declared]
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = raw.decode("utf-16", errors="replace")
    elif len(raw) >= 4 and raw[0] == 0 and raw[2] == 0 and raw[1] and raw[3]:
        # 无 BOM 的 UTF-16BE（tx3g 常见形）。
        text = raw.decode("utf-16-be", errors="replace")
    else:
        text = _audio_decode(raw)
    return _video_cue_lines(text)


def _mp4_track_info(
    moov: bytes, start: int, end: int
) -> tuple[int, bytes, bytes, list[tuple[int, int]]]:
    """一条 trak → (轨号, handler, 样本格式, 样本表)。

    样本表 [(文件偏移, 尺寸)] 由 stsc/stco(co64)/
    stsz 三表拼出；表不全回空表。
    """
    track_id = 0
    handler = b""
    fmt = b""
    sizes: list[int] = []
    chunk_offsets: list[int] = []
    stsc: list[tuple[int, int, int]] = []
    for atom_type, atom_start, atom_end in _mp4_atom_walk(moov, start, end):
        if atom_type == b"tkhd" and atom_end - atom_start >= 24:
            version = moov[atom_start]
            id_pos = atom_start + (20 if version == 1 else 12)
            track_id = int.from_bytes(moov[id_pos : id_pos + 4], "big")
        elif atom_type == b"mdia":
            for mdia_type, mdia_start, mdia_end in _mp4_atom_walk(
                moov, atom_start, atom_end
            ):
                if mdia_type == b"hdlr" and mdia_end - mdia_start >= 12:
                    handler = moov[mdia_start + 8 : mdia_start + 12]
                elif mdia_type == b"minf":
                    for minf_type, minf_start, minf_end in _mp4_atom_walk(
                        moov, mdia_start, mdia_end
                    ):
                        if minf_type != b"stbl":
                            continue
                        for st_type, st_start, st_end in _mp4_atom_walk(
                            moov, minf_start, minf_end
                        ):
                            payload = moov[st_start:st_end]
                            if st_type == b"stsd" and len(payload) >= 16:
                                fmt = payload[12:16]
                            elif st_type == b"stsz" and len(payload) >= 12:
                                sample_size = int.from_bytes(payload[4:8], "big")
                                count = int.from_bytes(payload[8:12], "big")
                                count = min(count, _MAX_VIDEO_ENTRIES)
                                if sample_size:
                                    sizes = [sample_size] * count
                                else:
                                    sizes = [
                                        int.from_bytes(
                                            payload[12 + i * 4 : 16 + i * 4], "big"
                                        )
                                        for i in range(count)
                                        if 16 + i * 4 <= len(payload)
                                    ]
                            elif st_type in (b"stco", b"co64") and len(payload) >= 8:
                                width = 4 if st_type == b"stco" else 8
                                count = int.from_bytes(payload[4:8], "big")
                                count = min(count, _MAX_VIDEO_ENTRIES)
                                chunk_offsets = [
                                    int.from_bytes(
                                        payload[8 + i * width : 8 + (i + 1) * width],
                                        "big",
                                    )
                                    for i in range(count)
                                    if 8 + (i + 1) * width <= len(payload)
                                ]
                            elif st_type == b"stsc" and len(payload) >= 8:
                                count = int.from_bytes(payload[4:8], "big")
                                count = min(count, _MAX_VIDEO_ENTRIES)
                                stsc = [
                                    (
                                        int.from_bytes(
                                            payload[8 + i * 12 : 12 + i * 12], "big"
                                        ),
                                        int.from_bytes(
                                            payload[12 + i * 12 : 16 + i * 12], "big"
                                        ),
                                        int.from_bytes(
                                            payload[16 + i * 12 : 20 + i * 12], "big"
                                        ),
                                    )
                                    for i in range(count)
                                    if 20 + i * 12 <= len(payload)
                                ]
    samples: list[tuple[int, int]] = []
    if sizes and chunk_offsets and stsc:
        index = 0
        for chunk_number, chunk_offset in enumerate(chunk_offsets, start=1):
            per_chunk = 0
            for first_chunk, samples_per_chunk, _desc in stsc:
                if first_chunk <= chunk_number:
                    per_chunk = samples_per_chunk
            offset = chunk_offset
            for _ in range(per_chunk):
                if index >= len(sizes):
                    break
                samples.append((offset, sizes[index]))
                offset += sizes[index]
                index += 1
            if index >= len(sizes):
                break
    return track_id, handler, fmt, samples


def _mp4_fragment_samples(
    reader: _AudioReader, top: list[tuple[bytes, int, int]]
) -> dict[int, list[tuple[int, int]]]:
    """碎片 MP4 的 moof/trun → {轨号: 样本表}。

    只认带 data-offset 的 trun（DASH/录屏常形）；
    样本尺寸取 trun 或 tfhd 默认值。
    """
    by_track: dict[int, list[tuple[int, int]]] = {}
    for atom_type, atom_start, atom_end in top:
        if atom_type != b"moof" or atom_end - atom_start > _MAX_VIDEO_META_BYTES:
            continue
        moof = reader.read_at(atom_start, atom_end - atom_start)
        moof_pos = atom_start - 8
        for traf_type, traf_start, traf_end in _mp4_atom_walk(moof, 0, len(moof)):
            if traf_type != b"traf":
                continue
            track_id = 0
            base_offset = moof_pos
            default_size = 0
            for child_type, child_start, child_end in _mp4_atom_walk(
                moof, traf_start, traf_end
            ):
                payload = moof[child_start:child_end]
                if child_type == b"tfhd" and len(payload) >= 8:
                    flags = int.from_bytes(payload[1:4], "big")
                    track_id = int.from_bytes(payload[4:8], "big")
                    cursor = 8
                    if flags & 0x000001:
                        if cursor + 8 <= len(payload):
                            base_offset = int.from_bytes(
                                payload[cursor : cursor + 8], "big"
                            )
                        cursor += 8
                    if flags & 0x000002:
                        cursor += 4
                    if flags & 0x000008:
                        cursor += 4
                    if flags & 0x000010:
                        if cursor + 4 <= len(payload):
                            default_size = int.from_bytes(
                                payload[cursor : cursor + 4], "big"
                            )
                        cursor += 4
                elif child_type == b"trun" and track_id and len(payload) >= 8:
                    flags = int.from_bytes(payload[1:4], "big")
                    count = int.from_bytes(payload[4:8], "big")
                    cursor = 8
                    data_offset = None
                    if flags & 0x000001:
                        if cursor + 4 <= len(payload):
                            data_offset = int.from_bytes(
                                payload[cursor : cursor + 4], "big", signed=True
                            )
                        cursor += 4
                    if flags & 0x000004:
                        cursor += 4
                    if data_offset is None:
                        continue
                    offset = base_offset + data_offset
                    samples = by_track.setdefault(track_id, [])
                    for _ in range(min(count, _MAX_VIDEO_ENTRIES)):
                        size = default_size
                        if flags & 0x000100:
                            cursor += 4
                        if flags & 0x000200:
                            if cursor + 4 <= len(payload):
                                size = int.from_bytes(
                                    payload[cursor : cursor + 4], "big"
                                )
                            cursor += 4
                        if flags & 0x000400:
                            cursor += 4
                        if flags & 0x000800:
                            cursor += 4
                        if size:
                            samples.append((offset, size))
                        offset += size
    return by_track


def _mp4_video(reader: _AudioReader) -> _VideoText:
    """MP4/MOV 家族：字幕轨样本 + ilst/chpl 标签。"""
    video = _VideoText()
    tag = _mp4_tag(reader)
    if tag is not None:
        video.header = " - ".join(part for part in (tag.title, tag.artist) if part)
        video.chapters = tag.chapters
        video.description = tag.lyrics or tag.description
    top = _mp4_top_atoms(reader)
    moov: bytes | None = None
    for atom_type, atom_start, atom_end in top:
        if atom_type == b"moov":
            if atom_end - atom_start <= _MAX_AUDIO_TAG_BYTES:
                moov = reader.read_at(atom_start, atom_end - atom_start)
            break
    if moov is None:
        return video
    tracks: list[tuple[int, bytes, list[tuple[int, int]]]] = []
    for atom_type, atom_start, atom_end in _mp4_atom_walk(moov, 0, len(moov)):
        if atom_type != b"trak":
            continue
        track_id, handler, fmt, samples = _mp4_track_info(moov, atom_start, atom_end)
        # 只认文本样本格式：handler 是 sbtl 但
        # 格式是 c608/c708 闭路字幕二进制的不抽。
        if fmt in (b"tx3g", b"text", b"sbtl", b"subt", b"stpp", b"wvtt"):
            tracks.append((track_id, fmt, samples))
    if any(not samples for _tid, _fmt, samples in tracks):
        fragments = _mp4_fragment_samples(reader, top)
        tracks = [
            (track_id, fmt, samples or fragments.get(track_id, []))
            for track_id, fmt, samples in tracks
        ]
    candidates: list[tuple[bool, bool, list[str]]] = []
    for _track_id, fmt, samples in tracks:
        lines: list[str] = []
        for offset, size in samples[:_MAX_VIDEO_ENTRIES]:
            if size <= 0 or size > _MAX_VIDEO_CUE_BYTES:
                continue
            payload = reader.read_at(offset, size)
            if not _video_add_lines(lines, _mp4_sample_text(fmt, payload)):
                break
        candidates.append((False, False, lines))
    video.subtitles = _video_pick_track(candidates)
    return video


def _ebml_vint(data: bytes, pos: int, *, keep_marker: bool) -> tuple[int, int]:
    """EBML 变长整数 → (值, 次位)；坏形回 (-1, pos)。"""
    if pos >= len(data) or data[pos] == 0:
        return -1, pos
    length = 1
    mask = 0x80
    while length <= 8 and not data[pos] & mask:
        length += 1
        mask >>= 1
    if length > 8 or pos + length > len(data):
        return -1, pos
    value = int.from_bytes(data[pos : pos + length], "big")
    if not keep_marker:
        value &= (1 << (7 * length)) - 1
    return value, pos + length


def _ebml_children(data: bytes, start: int, end: int) -> list[tuple[int, int, int]]:
    """内存 EBML 元素表 [(ID, 载荷起, 载荷止)]。"""
    elements: list[tuple[int, int, int]] = []
    pos = start
    while pos < end and len(elements) < _MAX_VIDEO_SCAN:
        element_id, after_id = _ebml_vint(data, pos, keep_marker=True)
        if element_id < 0:
            break
        size, after_size = _ebml_vint(data, after_id, keep_marker=False)
        if size < 0:
            break
        unknown = size == (1 << (7 * (after_size - after_id))) - 1
        payload_end = end if unknown else min(after_size + size, end)
        elements.append((element_id, after_size, payload_end))
        if unknown:
            break
        pos = after_size + size
    return elements


def _ebml_uint(data: bytes, start: int, end: int) -> int:
    return int.from_bytes(data[start:end], "big") if end > start else 0


def _ebml_string(data: bytes, start: int, end: int) -> str:
    return data[start:end].decode("utf-8", errors="replace").strip("\x00 ")


def _mkv_block_frames(
    reader: _AudioReader, start: int, end: int, text_tracks: dict[int, dict]
) -> tuple[int, int, list[bytes]] | None:
    """一个 Block/SimpleBlock → (轨号, 时间码, 帧表)。

    非字幕轨只读块头、不读载荷，回 None。
    """
    head = reader.read_at(start, min(16, end - start))
    track_number, after_track = _ebml_vint(head, 0, keep_marker=False)
    if track_number not in text_tracks or after_track + 3 > len(head):
        return None
    timecode = int.from_bytes(head[after_track : after_track + 2], "big", signed=True)
    flags = head[after_track + 2]
    payload_start = start + after_track + 3
    if end - payload_start > _MAX_VIDEO_CUE_BYTES * 4:
        return None
    payload = reader.read_at(payload_start, end - payload_start)
    lacing = (flags >> 1) & 0x03
    if not lacing:
        return track_number, timecode, [payload]
    if not payload:
        return None
    frame_count = payload[0] + 1
    cursor = 1
    sizes: list[int] = []
    if lacing == 1:  # Xiph
        for _ in range(frame_count - 1):
            size = 0
            while cursor < len(payload):
                size += payload[cursor]
                cursor += 1
                if payload[cursor - 1] < 255:
                    break
            sizes.append(size)
    elif lacing == 2:  # fixed
        frame_size = (len(payload) - 1) // frame_count
        sizes = [frame_size] * (frame_count - 1)
    else:  # EBML
        size, cursor = _ebml_vint(payload, cursor, keep_marker=False)
        if size < 0:
            return None
        sizes.append(size)
        for _ in range(frame_count - 2):
            width = 1
            while cursor + width <= len(payload) and not payload[cursor] & (
                0x80 >> (width - 1)
            ):
                width += 1
            if width > 8:
                return None
            diff, cursor = _ebml_vint(payload, cursor, keep_marker=False)
            if diff < 0:
                return None
            diff -= (1 << (7 * width - 1)) - 1
            sizes.append(sizes[-1] + diff)
    frames: list[bytes] = []
    for size in sizes:
        if size < 0 or cursor + size > len(payload):
            return None
        frames.append(payload[cursor : cursor + size])
        cursor += size
    frames.append(payload[cursor:])
    return track_number, timecode, frames


def _mkv_cue_lines(track: dict, frame: bytes) -> list[str]:
    """MKV 字幕帧 → 台词行（按 CodecID 口径）。"""
    codec = track["codec"]
    text = frame.decode("utf-8", errors="replace")
    if codec in ("S_TEXT/ASS", "S_TEXT/SSA"):
        parts = text.split(",")
        index = track["text_index"]
        if len(parts) <= index:
            return []
        cue = ",".join(parts[index:])
        return _video_cue_lines(cue)
    return _video_cue_lines(text)


def _mkv_video(reader: _AudioReader) -> _VideoText:
    """MKV/WebM：EBML 轨道表 + Cluster 字幕块。"""
    video = _VideoText()
    head = reader.read_at(0, min(reader.size, 4096))
    segment_start = -1
    segment_end = reader.size
    for element_id, start, end in _ebml_children(head, 0, len(head)):
        if element_id == 0x18538067:  # Segment
            segment_start = start
            break
        segment_start = end
    if segment_start < 0:
        return video
    # 第一趟走 Segment 顶层：收元数据与 Cluster
    # 位置，Cluster 载荷 seek 跳过。
    clusters: list[tuple[int, int]] = []
    tracks_data = b""
    pos = segment_start
    scanned = 0
    while pos < segment_end and scanned < _MAX_VIDEO_SCAN:
        scanned += 1
        header = reader.read_at(pos, 16)
        element_id, after_id = _ebml_vint(header, 0, keep_marker=True)
        if element_id < 0:
            break
        size, after_size = _ebml_vint(header, after_id, keep_marker=False)
        if size < 0:
            break
        unknown = size == (1 << (7 * (after_size - after_id))) - 1
        payload_start = pos + after_size
        payload_end = segment_end if unknown else min(payload_start + size, segment_end)
        if element_id == 0x1F43B675:  # Cluster
            clusters.append((payload_start, payload_end))
        elif element_id in (0x1654AE6B, 0x1549A966, 0x1043A770, 0x1254C367):
            if payload_end - payload_start <= _MAX_VIDEO_META_BYTES:
                data = reader.read_at(payload_start, payload_end - payload_start)
                if element_id == 0x1654AE6B:
                    tracks_data = data
                elif element_id == 0x1549A966:  # Info
                    for child_id, child_start, child_end in _ebml_children(
                        data, 0, len(data)
                    ):
                        if child_id == 0x7BA9:  # Title
                            video.header = _ebml_string(data, child_start, child_end)
                elif element_id == 0x1043A770:  # Chapters
                    stack = [(0, len(data))]
                    while stack and len(video.chapters) < _MAX_VIDEO_ENTRIES:
                        range_start, range_end = stack.pop()
                        for child_id, child_start, child_end in _ebml_children(
                            data, range_start, range_end
                        ):
                            if child_id in (0x45B9, 0xB6, 0x80):
                                if child_id == 0x80:
                                    for name_id, name_start, name_end in _ebml_children(
                                        data, child_start, child_end
                                    ):
                                        if name_id == 0x85:  # ChapString
                                            title = _ebml_string(
                                                data, name_start, name_end
                                            )
                                            if title:
                                                video.chapters.append(title)
                                else:
                                    stack.append((child_start, child_end))
                else:  # Tags
                    for tag_id, tag_start, tag_end in _ebml_children(
                        data, 0, len(data)
                    ):
                        if tag_id != 0x7373:
                            continue
                        for simple_id, simple_start, simple_end in _ebml_children(
                            data, tag_start, tag_end
                        ):
                            if simple_id != 0x67C8:
                                continue
                            name = ""
                            value = ""
                            for field_id, field_start, field_end in _ebml_children(
                                data, simple_start, simple_end
                            ):
                                if field_id == 0x45A3:
                                    name = _ebml_string(data, field_start, field_end)
                                elif field_id == 0x4487:
                                    value = _ebml_string(data, field_start, field_end)
                            if name.upper() == "TITLE" and value and not video.header:
                                video.header = value
                            elif name.upper() in ("DESCRIPTION", "SYNOPSIS") and value:
                                if not video.description:
                                    video.description = _audio_plain_lines(value)
        if unknown:
            break
        pos = payload_end
    text_tracks: dict[int, dict] = {}
    for entry_id, entry_start, entry_end in _ebml_children(
        tracks_data, 0, len(tracks_data)
    ):
        if entry_id != 0xAE:  # TrackEntry
            continue
        track: dict = {
            "number": 0,
            "type": 0,
            "codec": "",
            "private": b"",
            "forced": False,
            "default": True,
            "text_index": 8,
        }
        for field_id, field_start, field_end in _ebml_children(
            tracks_data, entry_start, entry_end
        ):
            if field_id == 0xD7:
                track["number"] = _ebml_uint(tracks_data, field_start, field_end)
            elif field_id == 0x83:
                track["type"] = _ebml_uint(tracks_data, field_start, field_end)
            elif field_id == 0x86:
                track["codec"] = _ebml_string(tracks_data, field_start, field_end)
            elif field_id == 0x63A2:
                track["private"] = tracks_data[field_start:field_end]
            elif field_id == 0x55AA:
                track["forced"] = bool(_ebml_uint(tracks_data, field_start, field_end))
            elif field_id == 0x88:
                track["default"] = bool(_ebml_uint(tracks_data, field_start, field_end))
        if track["codec"] in (
            "S_TEXT/UTF8",
            "S_TEXT/ASCII",
            "S_TEXT/ASS",
            "S_TEXT/SSA",
            "S_TEXT/WEBVTT",
        ):
            private = track["private"].decode("utf-8", errors="replace")
            for raw_line in private.splitlines():
                if raw_line.strip().lower().startswith("format:"):
                    fields = [
                        field.strip().lower()
                        for field in raw_line.split(":", 1)[1].split(",")
                    ]
                    block_fields = [f for f in fields if f not in ("start", "end")]
                    if "text" in block_fields:
                        # 块内首列是 ReadOrder，Text 列后移一。
                        track["text_index"] = block_fields.index("text") + 1
            text_tracks[track["number"]] = track
    if not text_tracks:
        return video
    timed: dict[int, list[tuple[int, int, list[str]]]] = {
        number: [] for number in text_tracks
    }
    sequence = 0
    scanned = 0
    for cluster_start, cluster_end in clusters:
        cluster_time = 0
        pos = cluster_start
        while pos < cluster_end and scanned < _MAX_VIDEO_SCAN:
            scanned += 1
            header = reader.read_at(pos, 16)
            element_id, after_id = _ebml_vint(header, 0, keep_marker=True)
            if element_id < 0:
                break
            size, after_size = _ebml_vint(header, after_id, keep_marker=False)
            if size < 0:
                break
            unknown = size == (1 << (7 * (after_size - after_id))) - 1
            payload_start = pos + after_size
            payload_end = (
                cluster_end if unknown else min(payload_start + size, cluster_end)
            )
            blocks: list[tuple[int, int]] = []
            if element_id == 0xA3:  # SimpleBlock
                blocks.append((payload_start, payload_end))
            elif element_id == 0xA0:  # BlockGroup
                inner = payload_start
                while inner < payload_end:
                    inner_header = reader.read_at(inner, 16)
                    inner_id, inner_after = _ebml_vint(
                        inner_header, 0, keep_marker=True
                    )
                    if inner_id < 0:
                        break
                    inner_size, inner_after_size = _ebml_vint(
                        inner_header, inner_after, keep_marker=False
                    )
                    if inner_size < 0:
                        break
                    inner_start = inner + inner_after_size
                    inner_end = min(inner_start + inner_size, payload_end)
                    if inner_id == 0xA1:  # Block
                        blocks.append((inner_start, inner_end))
                    inner = inner_end
            elif element_id == 0xE7:  # Timestamp
                raw = reader.read_at(payload_start, min(8, payload_end - payload_start))
                cluster_time = int.from_bytes(raw, "big") if raw else 0
            for block_start, block_end in blocks:
                parsed = _mkv_block_frames(reader, block_start, block_end, text_tracks)
                if parsed is None:
                    continue
                track_number, timecode, frames = parsed
                lines: list[str] = []
                for frame in frames:
                    if len(frame) <= _MAX_VIDEO_CUE_BYTES:
                        lines.extend(_mkv_cue_lines(text_tracks[track_number], frame))
                if lines:
                    sequence += 1
                    timed[track_number].append(
                        (cluster_time + timecode, sequence, lines)
                    )
            if unknown:
                break
            pos = payload_end
    candidates: list[tuple[bool, bool, list[str]]] = []
    for number, track in text_tracks.items():
        lines = []
        for _stamp, _seq, cue_lines in sorted(timed[number]):
            if not _video_add_lines(lines, cue_lines):
                break
        candidates.append((track["forced"], track["default"], lines))
    video.subtitles = _video_pick_track(candidates)
    return video


def _avi_video(reader: _AudioReader) -> _VideoText:
    """AVI/DivX：RIFF 块表 seek，文本流块抽台词。"""
    video = _VideoText()
    stream_types: list[bytes] = []
    timed: dict[int, list[str]] = {}
    scanned = [0]

    def walk(start: int, end: int, depth: int) -> None:
        pos = start
        while pos + 8 <= end and scanned[0] < _MAX_VIDEO_SCAN and depth <= 6:
            scanned[0] += 1
            header = reader.read_at(pos, 12)
            if len(header) < 8:
                return
            chunk_id = header[:4]
            size = int.from_bytes(header[4:8], "little")
            payload = pos + 8
            payload_end = min(payload + size, end)
            if chunk_id in (b"RIFF", b"LIST") and len(header) >= 12:
                form = header[8:12]
                if form in (b"AVI ", b"AVIX", b"hdrl", b"movi", b"rec "):
                    walk(payload + 4, payload_end, depth + 1)
                elif form == b"strl":
                    walk(payload + 4, payload_end, depth + 1)
                elif form == b"INFO" and size <= _MAX_VIDEO_META_BYTES:
                    data = reader.read_at(payload + 4, size - 4)
                    sub = 0
                    while sub + 8 <= len(data):
                        sub_id = data[sub : sub + 4]
                        sub_size = int.from_bytes(data[sub + 4 : sub + 8], "little")
                        value = _audio_decode(data[sub + 8 : sub + 8 + sub_size]).strip(
                            "\x00 "
                        )
                        if sub_id == b"INAM" and value and not video.header:
                            video.header = value
                        elif sub_id == b"ICMT" and value and not video.description:
                            video.description = _audio_plain_lines(value)
                        sub += 8 + sub_size + (sub_size & 1)
            elif chunk_id == b"strh" and size >= 8:
                stream_types.append(reader.read_at(payload, 4))
            elif (
                len(chunk_id) == 4
                and chunk_id[:2].isdigit()
                and chunk_id[2:] in (b"tx", b"st")
                and size <= _MAX_VIDEO_CUE_BYTES
            ):
                index = int(chunk_id[:2])
                if index >= len(stream_types) or stream_types[index] == b"txts":
                    text = _audio_decode(reader.read_at(payload, size))
                    lines = timed.setdefault(index, [])
                    _video_add_lines(lines, _video_cue_lines(text))
            pos = payload + size + (size & 1)

    walk(0, reader.size, 0)
    video.subtitles = _video_pick_track(
        [(False, False, lines) for lines in timed.values()]
    )
    return video


def _amf0_value(data: bytes, pos: int, depth: int = 0) -> tuple[object, int]:
    """AMF0 值 → (值, 次位)；坏形回 (None, len)。"""
    if pos >= len(data) or depth > 8:
        return None, len(data)
    kind = data[pos]
    pos += 1
    if kind == 0 and pos + 8 <= len(data):
        return struct.unpack(">d", data[pos : pos + 8])[0], pos + 8
    if kind == 1 and pos < len(data):
        return bool(data[pos]), pos + 1
    if kind in (2, 15) and pos + 2 <= len(data):
        length = int.from_bytes(data[pos : pos + 2], "big")
        pos += 2
        return _audio_decode(data[pos : pos + length]), pos + length
    if kind == 12 and pos + 4 <= len(data):
        length = int.from_bytes(data[pos : pos + 4], "big")
        pos += 4
        return _audio_decode(data[pos : pos + length]), pos + length
    if kind in (3, 8, 16):
        if kind == 8:
            pos += 4
        elif kind == 16:
            if pos + 2 > len(data):
                return None, len(data)
            pos += 2 + int.from_bytes(data[pos : pos + 2], "big")
        result: dict[str, object] = {}
        while pos + 2 <= len(data) and len(result) < _MAX_VIDEO_ENTRIES:
            key_len = int.from_bytes(data[pos : pos + 2], "big")
            pos += 2
            if key_len == 0:
                return result, pos + 1
            key = _audio_decode(data[pos : pos + key_len])
            pos += key_len
            value, pos = _amf0_value(data, pos, depth + 1)
            result[key] = value
        return result, pos
    if kind == 10 and pos + 4 <= len(data):
        count = int.from_bytes(data[pos : pos + 4], "big")
        pos += 4
        items: list[object] = []
        for _ in range(min(count, _MAX_VIDEO_ENTRIES)):
            value, pos = _amf0_value(data, pos, depth + 1)
            items.append(value)
        return items, pos
    if kind == 11 and pos + 10 <= len(data):
        return None, pos + 10
    if kind == 7 and pos + 2 <= len(data):
        return None, pos + 2
    return None, pos


def _flv_video(reader: _AudioReader) -> _VideoText:
    """FLV：标签头 seek，脚本标签 AMF0 抽字幕。"""
    video = _VideoText()
    header = reader.read_at(0, 13)
    if len(header) < 13 or header[:3] != b"FLV":
        return video
    data_offset = int.from_bytes(header[5:9], "big")
    pos = max(data_offset, 9) + 4
    scanned = 0
    while pos + 11 <= reader.size and scanned < _MAX_VIDEO_SCAN:
        scanned += 1
        tag_header = reader.read_at(pos, 11)
        if len(tag_header) < 11:
            break
        tag_type = tag_header[0] & 0x1F
        size = int.from_bytes(tag_header[1:4], "big")
        payload = pos + 11
        if tag_type == 18 and size <= _MAX_VIDEO_META_BYTES:
            data = reader.read_at(payload, size)
            event, cursor = _amf0_value(data, 0)
            value, _cursor = _amf0_value(data, cursor)
            if isinstance(event, str) and isinstance(value, dict):
                if event == "onMetaData":
                    title = value.get("title")
                    if isinstance(title, str) and title.strip():
                        video.header = title.strip()
                    description = value.get("description")
                    if isinstance(description, str) and description.strip():
                        if not video.description:
                            video.description = _audio_plain_lines(description)
                elif event in ("onTextData", "onCaption", "onCaptions"):
                    text = value.get("text") or value.get("caption")
                    if isinstance(text, str):
                        _video_add_lines(video.subtitles, _video_cue_lines(text))
                elif event == "onCuePoint":
                    name = value.get("name")
                    if isinstance(name, str) and name.strip():
                        video.chapters.append(name.strip())
        pos = payload + size + 4
    return video


_ASF_SCRIPT_COMMAND = bytes.fromhex("301afb1e620bd011a39b00a0c90348f6")


def _asf_video(reader: _AudioReader) -> _VideoText:
    """WMV/ASF：头对象脚本命令 CAPTION 抽字幕，
    内容描述/WM/Lyrics 兜底（同音频口径）。"""
    video = _VideoText()
    tag = _asf_tag(reader)
    if tag is not None:
        video.header = " - ".join(part for part in (tag.title, tag.artist) if part)
        video.description = tag.lyrics or tag.description
    header = reader.read_at(0, 30)
    if len(header) < 30 or header[:16] != bytes.fromhex(
        "3026b2758e66cf11a6d900aa0062ce6c"
    ):
        return video
    header_size = int.from_bytes(header[16:24], "little")
    if header_size > _MAX_AUDIO_TAG_BYTES:
        return video
    data = reader.read_at(30, header_size - 30)
    pos = 0
    while pos + 24 <= len(data):
        guid = data[pos : pos + 16]
        size = int.from_bytes(data[pos + 16 : pos + 24], "little")
        if size < 24:
            break
        payload = data[pos + 24 : pos + size]
        if guid == _ASF_SCRIPT_COMMAND and len(payload) >= 24:
            cursor = 20  # 保留 GUID + 保留 DWORD
            if cursor + 4 <= len(payload):
                command_count = int.from_bytes(payload[cursor : cursor + 2], "little")
                type_count = int.from_bytes(payload[cursor + 2 : cursor + 4], "little")
                cursor += 4
                types: list[str] = []
                for _ in range(min(type_count, _MAX_VIDEO_ENTRIES)):
                    if cursor + 2 > len(payload):
                        break
                    name_len = int.from_bytes(payload[cursor : cursor + 2], "little")
                    cursor += 2
                    types.append(_asf_utf16(payload[cursor : cursor + name_len]))
                    cursor += name_len
                timed: list[tuple[int, int, str]] = []
                for sequence in range(min(command_count, _MAX_VIDEO_ENTRIES)):
                    if cursor + 8 > len(payload):
                        break
                    stamp = int.from_bytes(payload[cursor : cursor + 4], "little")
                    type_index = int.from_bytes(
                        payload[cursor + 4 : cursor + 6], "little"
                    )
                    command_len = int.from_bytes(
                        payload[cursor + 6 : cursor + 8], "little"
                    )
                    cursor += 8
                    command = _asf_utf16(payload[cursor : cursor + command_len])
                    cursor += command_len
                    if (
                        type_index < len(types)
                        and types[type_index].upper() == "CAPTION"
                        and command
                    ):
                        timed.append((stamp, sequence, command))
                timed.sort(key=lambda item: (item[0], item[1]))
                for _stamp, _seq, command in timed:
                    if not _video_add_lines(video.subtitles, _video_cue_lines(command)):
                        break
        pos += size
    return video


def _video_lines(document: Path) -> list[str]:
    """按后缀分发到视频容器解析 → 正文行。"""
    suffix = document.suffix.lower()
    try:
        handle = open_regular_file(document, "rb")
    except OSError:
        return []
    with handle:
        reader = _AudioReader(handle, os.fstat(handle.fileno()).st_size)
        if suffix in (".mp4", ".m4v", ".mov", ".qt", ".f4v", ".3gp", ".3g2"):
            video = _mp4_video(reader)
        elif suffix in (".mkv", ".webm"):
            video = _mkv_video(reader)
        elif suffix in (".avi", ".divx"):
            video = _avi_video(reader)
        elif suffix == ".flv":
            video = _flv_video(reader)
        elif suffix in (".wmv", ".asf"):
            video = _asf_video(reader)
        else:
            return []
    return _video_body(video)


def _expand_video(document: Path) -> list[tuple[str, str]]:
    """展开视频内嵌字幕 → [(text, URL)]。

    与音频同缓存口径（ADR-920）：字幕抽成单
    个纯文本 .txt 进 typetype-import-video
    缓存；只 seek 走容器结构、音视频数据从
    不读入，位图字幕/私有数据不进正文。坏文
    件/无字幕章节简介回 []，调用方按空包承
    接。只读本地文件。
    """
    if document.suffix.lower() not in VIDEO_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-video")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "视频", _video_lines(document))


# ---- 图片内嵌文字展开（ADR-921） ----

# entered 是同步判定：只 seek 走容器结构
# （JPEG 段、PNG/GIF/WebP 块、TIFF IFD、
# PSD 资源段、ISOBMFF meta 项表），像素
# 数据一律按尺寸跳过不读入，整文件大小
# 不设限；单个元数据区与抽出文字量封顶，
# 扫描的块/条目数封顶。只抽人写的文字
# （标题/说明/注释/关键词/署名），相机
# 型号、软件、日期与 GPS 位置从不进正
# 文；只有标题、没有说明/注释/关键词时
# 不冒充正文。不做 OCR、不联网识图。
_MAX_IMAGE_META_BYTES = 32 * 1024 * 1024
_MAX_IMAGE_TEXT_CHARS = 16_000_000
_MAX_IMAGE_ENTRIES = 100_000
_MAX_IMAGE_SCAN = 1_000_000


class _ImageText:
    """一处元数据抽出的文字（多处合并去重）。"""

    __slots__ = (
        "author",
        "captions",
        "comments",
        "copyright",
        "credit",
        "headline",
        "keywords",
        "title",
    )

    def __init__(self) -> None:
        self.title = ""
        self.headline = ""
        self.captions: list[str] = []
        self.comments: list[str] = []
        self.keywords: list[str] = []
        self.author = ""
        self.credit = ""
        self.copyright = ""

    def absorb(self, other: "_ImageText") -> None:
        """把另一处元数据的文字并进来（去重）。"""
        if not self.title:
            self.title = other.title
        if not self.headline:
            self.headline = other.headline
        for target, source in (
            (self.captions, other.captions),
            (self.comments, other.comments),
            (self.keywords, other.keywords),
        ):
            for item in source:
                if item and item not in target:
                    target.append(item)
        if not self.author:
            self.author = other.author
        if not self.credit:
            self.credit = other.credit
        if not self.copyright:
            self.copyright = other.copyright


def _image_clean(text: str) -> str:
    """元数据文字清洗：去空字符与首尾空白。"""
    return text.replace("\x00", " ").strip()


def _image_decode(raw: bytes) -> str:
    """元数据字节 → 文字（UTF-8 优先、GBK 兜底）。"""
    raw = raw.strip(b"\x00 \t\r\n")
    if not raw:
        return ""
    try:
        return _image_clean(decode_local_text(raw))
    except (UnicodeDecodeError, ValueError):
        return _image_clean(raw.decode("utf-8", "replace"))


def _image_lines_of(text: str) -> list[str]:
    """多行说明 → 行（去空行、封顶）。"""
    lines: list[str] = []
    total = 0
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    for raw in normalized.split("\n"):
        line = _image_clean(raw)
        if not line:
            continue
        lines.append(line)
        total += len(line)
        if len(lines) >= _MAX_IMAGE_ENTRIES:
            break
        if total >= _MAX_IMAGE_TEXT_CHARS:
            break
    return lines


def _image_add(target: list[str], text: str) -> None:
    for line in _image_lines_of(text):
        if line not in target:
            target.append(line)


def _image_body(image: _ImageText) -> list[str]:
    """图片文字 → 正文行；只有标题时回空。"""
    if not (image.captions or image.comments or image.headline or image.keywords):
        return []
    lines: list[str] = []

    def push(text: str) -> None:
        for line in _image_lines_of(text):
            if line not in lines:
                lines.append(line)

    push(image.title)
    push(image.headline)
    for caption in image.captions:
        push(caption)
    for comment in image.comments:
        push(comment)
    for keyword in image.keywords:
        push(keyword)
    push(image.author)
    push(image.credit)
    push(image.copyright)
    total = 0
    capped: list[str] = []
    for line in lines:
        capped.append(line)
        total += len(line)
        if len(capped) >= _MAX_IMAGE_ENTRIES:
            break
        if total >= _MAX_IMAGE_TEXT_CHARS:
            break
    return capped


def _xmp_alt_text(element) -> str:
    """rdf:Alt/Bag/Seq 或纯文本元素 → 选定文字。"""
    items = []
    for node in element.iter():
        local = node.tag.rsplit("}", 1)[-1]
        if local == "li" and node.text and node.text.strip():
            lang = ""
            for key, value in node.attrib.items():
                if key.rsplit("}", 1)[-1] == "lang":
                    lang = value
            items.append((lang, node.text.strip()))
    if items:
        for wanted in ("x-default", "zh", "zh-cn", "zh-hans"):
            for lang, text in items:
                if lang.lower() == wanted:
                    return text
        return items[0][1]
    if element.text and element.text.strip():
        return element.text.strip()
    return ""


def _xmp_list(element) -> list[str]:
    values = []
    for node in element.iter():
        local = node.tag.rsplit("}", 1)[-1]
        if local == "li" and node.text and node.text.strip():
            values.append(node.text.strip())
    if not values and element.text and element.text.strip():
        values.append(element.text.strip())
    return values


def _image_xmp(raw: bytes) -> _ImageText:
    """XMP 包 → 图片文字（dc/photoshop 字段）。"""
    image = _ImageText()
    if not raw or len(raw) > _MAX_IMAGE_META_BYTES:
        return image
    start = raw.find(b"<")
    if start < 0:
        return image
    try:
        root = ElementTree.fromstring(raw[start:])
    except ElementTree.ParseError:
        return image
    dc = "http://purl.org/dc/elements/1.1/"
    photoshop = "http://ns.adobe.com/photoshop/1.0/"
    for element in root.iter():
        tag = element.tag
        if not isinstance(tag, str):
            continue
        namespace, _, local = tag.partition("}")
        namespace = namespace.lstrip("{")
        # rdf:Description 属性形（photoshop:Headline 等）。
        for key, value in element.attrib.items():
            attr_ns, _, attr_local = key.partition("}")
            attr_ns = attr_ns.lstrip("{")
            if not value.strip():
                continue
            if attr_ns == photoshop and attr_local == "Headline":
                image.headline = image.headline or value.strip()
            elif attr_ns == photoshop and attr_local == "Credit":
                image.credit = image.credit or value.strip()
            elif attr_ns == photoshop and attr_local == "Source":
                image.credit = image.credit or value.strip()
        if namespace == dc and local == "title":
            image.title = image.title or _xmp_alt_text(element)
        elif namespace == dc and local == "description":
            _image_add(image.captions, _xmp_alt_text(element))
        elif namespace == dc and local == "subject":
            for keyword in _xmp_list(element):
                if keyword not in image.keywords:
                    image.keywords.append(keyword)
        elif namespace == dc and local == "creator":
            creators = _xmp_list(element)
            if creators and not image.author:
                image.author = creators[0]
        elif namespace == dc and local == "rights":
            image.copyright = image.copyright or _xmp_alt_text(element)
        elif namespace == photoshop and local == "Headline":
            image.headline = image.headline or _xmp_alt_text(element)
        elif namespace == photoshop and local == "Credit":
            image.credit = image.credit or _xmp_alt_text(element)
        elif namespace == photoshop and local == "Source":
            image.credit = image.credit or _xmp_alt_text(element)
        elif namespace == photoshop and local == "Instructions":
            _image_add(image.comments, _xmp_alt_text(element))
    return image


def _image_iptc(raw: bytes) -> _ImageText:
    """IPTC IIM 数据集 → 图片文字。"""
    image = _ImageText()
    utf8 = False
    pos = 0
    scanned = 0
    while pos + 5 <= len(raw) and scanned < _MAX_IMAGE_SCAN:
        scanned += 1
        if raw[pos] != 0x1C:
            pos += 1
            continue
        record, dataset = raw[pos + 1], raw[pos + 2]
        length = int.from_bytes(raw[pos + 3 : pos + 5], "big")
        cursor = pos + 5
        if length & 0x8000:
            width = length & 0x7FFF
            if width > 4 or cursor + width > len(raw):
                break
            length = int.from_bytes(raw[cursor : cursor + width], "big")
            cursor += width
        if length > _MAX_IMAGE_META_BYTES or cursor + length > len(raw):
            break
        payload = raw[cursor : cursor + length]
        pos = cursor + length
        if record == 1 and dataset == 90:
            utf8 = payload.startswith(b"\x1b%G")
            continue
        if record != 2:
            continue
        if utf8:
            text = _image_clean(payload.decode("utf-8", "replace"))
        else:
            text = _image_decode(payload)
        if not text:
            continue
        if dataset == 5:
            image.title = image.title or text
        elif dataset == 25:
            if text not in image.keywords:
                image.keywords.append(text)
        elif dataset == 80:
            image.author = image.author or text
        elif dataset == 105:
            image.headline = image.headline or text
        elif dataset == 110:
            image.credit = image.credit or text
        elif dataset == 115:
            image.credit = image.credit or text
        elif dataset == 116:
            image.copyright = image.copyright or text
        elif dataset == 120:
            _image_add(image.captions, text)
    return image


class _BytesReader:
    """内存字节的有界读（与 _AudioReader 同形）。"""

    __slots__ = ("_data", "size")

    def __init__(self, data: bytes) -> None:
        self._data = data
        self.size = len(data)

    def read_at(self, offset: int, length: int) -> bytes:
        if offset < 0 or length <= 0 or offset >= self.size:
            return b""
        return self._data[offset : offset + length]


_TIFF_TYPE_SIZES = {
    1: 1,
    2: 1,
    3: 2,
    4: 4,
    5: 8,
    6: 1,
    7: 1,
    8: 2,
    9: 4,
    10: 8,
    11: 4,
    12: 8,
    13: 4,
    16: 8,
    17: 8,
    18: 8,
}


def _tiff_image_text(reader, base: int, end: int) -> _ImageText:
    """TIFF/EXIF IFD 链 → 图片文字（GPS 不跟）。"""
    image = _ImageText()
    header = reader.read_at(base, 8)
    if len(header) < 8:
        return image
    if header[:2] == b"II":
        endian = "little"
    elif header[:2] == b"MM":
        endian = "big"
    else:
        return image
    magic = int.from_bytes(header[2:4], endian)
    # 42 标准 TIFF；0x4F52 ORF；0x0055 RW2。
    if magic not in (42, 0x4F52, 0x0055):
        return image
    first_ifd = int.from_bytes(header[4:8], endian)
    pending = [first_ifd]
    visited: set[int] = set()
    scanned = 0
    while pending and len(visited) < 32:
        ifd_offset = pending.pop(0)
        if ifd_offset in visited or ifd_offset <= 0:
            continue
        visited.add(ifd_offset)
        count_raw = reader.read_at(base + ifd_offset, 2)
        if len(count_raw) < 2:
            continue
        count = int.from_bytes(count_raw, endian)
        if count > 4096:
            continue
        entries = reader.read_at(base + ifd_offset + 2, count * 12 + 4)
        if len(entries) < count * 12:
            continue
        for index in range(count):
            scanned += 1
            if scanned > _MAX_IMAGE_SCAN:
                return image
            entry = entries[index * 12 : index * 12 + 12]
            tag = int.from_bytes(entry[0:2], endian)
            field_type = int.from_bytes(entry[2:4], endian)
            value_count = int.from_bytes(entry[4:8], endian)
            unit = _TIFF_TYPE_SIZES.get(field_type, 0)
            if not unit or value_count > _MAX_IMAGE_META_BYTES:
                continue
            total = unit * value_count
            if total > _MAX_IMAGE_META_BYTES:
                continue
            if total <= 4:
                value = entry[8 : 8 + total]
            else:
                value_offset = int.from_bytes(entry[8:12], endian)
                if base + value_offset + total > end:
                    continue
                value = reader.read_at(base + value_offset, total)
                if len(value) < total:
                    continue
            if tag in (330, 34665, 40965):
                # SubIFD / ExifIFD / InteropIFD 跟进；
                # 34853 GPS IFD 故意不跟（位置不进正文）。
                for step in range(0, len(value) - 3, 4):
                    pending.append(int.from_bytes(value[step : step + 4], endian))
                continue
            if tag == 700:
                image.absorb(_image_xmp(value))
                continue
            if tag == 33723:
                image.absorb(_image_iptc(value))
                continue
            if tag in (40091, 40092, 40093, 40094, 40095):
                text = _image_clean(value.decode("utf-16-le", "replace"))
            elif tag == 37510:
                text = _user_comment_text(value)
            elif field_type == 2:
                text = _image_decode(value)
            else:
                continue
            if not text:
                continue
            if tag in (269, 40091):
                image.title = image.title or text
            elif tag in (270, 40095):
                _image_add(image.captions, text)
            elif tag in (37510, 40092):
                _image_add(image.comments, text)
            elif tag == 40094:
                for keyword in re.split(r"[;,]", text):
                    keyword = keyword.strip()
                    if keyword and keyword not in image.keywords:
                        image.keywords.append(keyword)
            elif tag in (315, 40093):
                image.author = image.author or text
            elif tag == 33432:
                image.copyright = image.copyright or text
        next_raw = entries[count * 12 : count * 12 + 4]
        if len(next_raw) == 4:
            next_ifd = int.from_bytes(next_raw, endian)
            if next_ifd:
                pending.append(next_ifd)
    return image


def _user_comment_text(value: bytes) -> str:
    """EXIF UserComment 字符集前缀 → 文字。"""
    if len(value) >= 8:
        charset = value[:8]
        rest = value[8:]
        if charset.startswith(b"UNICODE"):
            for encoding in ("utf-16", "utf-16-le", "utf-16-be"):
                try:
                    return _image_clean(rest.decode(encoding))
                except UnicodeDecodeError:
                    continue
            return _image_clean(rest.decode("utf-16-le", "replace"))
        if charset.startswith(b"JIS"):
            return _image_clean(rest.decode("shift_jis", "replace"))
        if charset.startswith(b"ASCII") or not charset.strip(b"\x00"):
            return _image_decode(rest)
    return _image_decode(value)


def _jpeg_image_text(reader, base: int, end: int) -> _ImageText:
    """JPEG 段表 → 图片文字（扫描数据不读）。"""
    image = _ImageText()
    if reader.read_at(base, 2) != b"\xff\xd8":
        return image
    pos = base + 2
    extended: list[tuple[int, bytes]] = []
    extended_total = 0
    scanned = 0
    while pos + 4 <= end and scanned < _MAX_IMAGE_SCAN:
        scanned += 1
        marker_head = reader.read_at(pos, 2)
        if len(marker_head) < 2 or marker_head[0] != 0xFF:
            break
        marker = marker_head[1]
        if marker in (0xD9, 0xDA):
            break
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        length_raw = reader.read_at(pos + 2, 2)
        if len(length_raw) < 2:
            break
        length = int.from_bytes(length_raw, "big")
        if length < 2 or pos + 2 + length > end:
            break
        payload_size = length - 2
        if marker in (0xE1, 0xED, 0xFE) and (payload_size <= _MAX_IMAGE_META_BYTES):
            payload = reader.read_at(pos + 4, payload_size)
            if marker == 0xFE:
                _image_add(image.comments, _image_decode(payload))
            elif payload.startswith(b"Exif\x00\x00"):
                image.absorb(
                    _tiff_image_text(_BytesReader(payload[6:]), 0, len(payload) - 6)
                )
            elif payload.startswith(b"http://ns.adobe.com/xap/1.0/\x00"):
                image.absorb(_image_xmp(payload[29:]))
            elif payload.startswith(b"http://ns.adobe.com/xmp/extension/\x00"):
                rest = payload[35:]
                if len(rest) > 40:
                    offset = int.from_bytes(rest[36:40], "big")
                    chunk = rest[40:]
                    extended_total += len(chunk)
                    if extended_total <= _MAX_IMAGE_META_BYTES:
                        extended.append((offset, chunk))
            elif payload.startswith(b"Photoshop 3.0\x00"):
                image.absorb(_photoshop_irb(payload[14:]))
        pos += 2 + length
    if extended:
        joined = b"".join(chunk for _offset, chunk in sorted(extended))
        image.absorb(_image_xmp(joined))
    return image


def _photoshop_irb(raw: bytes) -> _ImageText:
    """Photoshop Image Resource Blocks → 文字。"""
    image = _ImageText()
    pos = 0
    scanned = 0
    while pos + 7 <= len(raw) and scanned < _MAX_IMAGE_SCAN:
        scanned += 1
        if raw[pos : pos + 4] not in (b"8BIM", b"PHUT"):
            break
        resource_id = int.from_bytes(raw[pos + 4 : pos + 6], "big")
        cursor = pos + 6
        name_size = raw[cursor]
        cursor += 1 + name_size
        if (name_size + 1) % 2:
            cursor += 1
        if cursor + 4 > len(raw):
            break
        size = int.from_bytes(raw[cursor : cursor + 4], "big")
        cursor += 4
        if size > _MAX_IMAGE_META_BYTES or cursor + size > len(raw):
            break
        payload = raw[cursor : cursor + size]
        if resource_id == 0x0404:
            image.absorb(_image_iptc(payload))
        elif resource_id == 0x0424:
            image.absorb(_image_xmp(payload))
        pos = cursor + size + (size % 2)
    return image


def _png_image_text(reader, end: int) -> _ImageText:
    """PNG 块表 → 图片文字（IDAT 按尺寸跳过）。"""
    image = _ImageText()
    if reader.read_at(0, 8) != b"\x89PNG\r\n\x1a\n":
        return image
    pos = 8
    scanned = 0
    while pos + 8 <= end and scanned < _MAX_IMAGE_SCAN:
        scanned += 1
        head = reader.read_at(pos, 8)
        size = int.from_bytes(head[:4], "big")
        chunk_type = head[4:8]
        if pos + 12 + size > end:
            break
        if chunk_type in (b"tEXt", b"zTXt", b"iTXt", b"eXIf") and (
            size <= _MAX_IMAGE_META_BYTES
        ):
            payload = reader.read_at(pos + 8, size)
            if chunk_type == b"eXIf":
                image.absorb(_tiff_image_text(_BytesReader(payload), 0, len(payload)))
            else:
                _png_text_chunk(image, chunk_type, payload)
        pos += 12 + size
        if chunk_type == b"IEND":
            break
    return image


def _png_text_chunk(image: _ImageText, chunk_type: bytes, payload: bytes) -> None:
    keyword_raw, sep, rest = payload.partition(b"\x00")
    if not sep:
        return
    keyword = _image_decode(keyword_raw).lower()
    if chunk_type == b"tEXt":
        text = _image_decode(rest)
    elif chunk_type == b"zTXt":
        if not rest:
            return
        try:
            raw = zlib.decompress(rest[1:], bufsize=_MAX_IMAGE_META_BYTES)[
                :_MAX_IMAGE_META_BYTES
            ]
        except zlib.error:
            return
        text = _image_decode(raw)
    else:
        if len(rest) < 2:
            return
        compressed = rest[0] == 1
        _lang, sep1, tail = rest[2:].partition(b"\x00")
        if not sep1:
            return
        _translated, sep2, raw = tail.partition(b"\x00")
        if not sep2:
            return
        if compressed:
            try:
                raw = zlib.decompress(raw, bufsize=_MAX_IMAGE_META_BYTES)[
                    :_MAX_IMAGE_META_BYTES
                ]
            except zlib.error:
                return
        text = _image_clean(raw.decode("utf-8", "replace"))
    if not text:
        return
    if keyword in ("title",):
        image.title = image.title or text
    elif keyword in ("description", "caption"):
        _image_add(image.captions, text)
    elif keyword in ("comment",):
        _image_add(image.comments, text)
    elif keyword in ("author",):
        image.author = image.author or text
    elif keyword in ("copyright",):
        image.copyright = image.copyright or text
    elif keyword in ("keywords",):
        for item in re.split(r"[;,]", text):
            item = item.strip()
            if item and item not in image.keywords:
                image.keywords.append(item)


def _gif_sub_blocks(reader, pos: int, end: int) -> tuple[bytes, int]:
    """GIF 子块链 → 拼接字节与结束位置。"""
    chunks: list[bytes] = []
    total = 0
    scanned = 0
    while pos < end and scanned < _MAX_IMAGE_SCAN:
        scanned += 1
        size_raw = reader.read_at(pos, 1)
        if not size_raw:
            break
        size = size_raw[0]
        pos += 1
        if size == 0:
            break
        if pos + size > end:
            break
        if total + size <= _MAX_IMAGE_META_BYTES:
            chunks.append(reader.read_at(pos, size))
            total += size
        pos += size
    return b"".join(chunks), pos


def _gif_image_text(reader, end: int) -> _ImageText:
    """GIF 块表 → 图片文字（图像数据子块跳过）。"""
    image = _ImageText()
    header = reader.read_at(0, 13)
    if len(header) < 13 or header[:6] not in (b"GIF87a", b"GIF89a"):
        return image
    packed = header[10]
    pos = 13
    if packed & 0x80:
        pos += 3 * (2 ** ((packed & 0x07) + 1))
    scanned = 0
    while pos < end and scanned < _MAX_IMAGE_SCAN:
        scanned += 1
        introducer = reader.read_at(pos, 1)
        if not introducer:
            break
        kind = introducer[0]
        pos += 1
        if kind == 0x3B:
            break
        if kind == 0x21:
            label_raw = reader.read_at(pos, 1)
            if not label_raw:
                break
            label = label_raw[0]
            pos += 1
            if label == 0xFE:
                payload, pos = _gif_sub_blocks(reader, pos, end)
                _image_add(image.comments, _image_decode(payload))
            elif label == 0x01:
                block = reader.read_at(pos, 1)
                if not block:
                    break
                pos += 1 + block[0]
                payload, pos = _gif_sub_blocks(reader, pos, end)
                _image_add(image.captions, _image_decode(payload))
            elif label == 0xFF:
                block = reader.read_at(pos, 1)
                if not block:
                    break
                app = reader.read_at(pos + 1, block[0])
                pos += 1 + block[0]
                payload, pos = _gif_sub_blocks(reader, pos, end)
                if app.startswith(b"XMP DataXMP"):
                    image.absorb(_image_xmp(payload))
            else:
                _payload, pos = _gif_sub_blocks(reader, pos, end)
        elif kind == 0x2C:
            descriptor = reader.read_at(pos, 9)
            if len(descriptor) < 9:
                break
            pos += 9
            if descriptor[8] & 0x80:
                pos += 3 * (2 ** ((descriptor[8] & 0x07) + 1))
            pos += 1  # LZW 最小码长
            _payload, pos = _gif_sub_blocks(reader, pos, end)
        else:
            break
    return image


def _webp_image_text(reader, end: int) -> _ImageText:
    """WebP RIFF 块表 → 图片文字（像素块跳过）。"""
    image = _ImageText()
    head = reader.read_at(0, 12)
    if head[:4] != b"RIFF" or head[8:12] != b"WEBP":
        return image
    pos = 12
    scanned = 0
    while pos + 8 <= end and scanned < _MAX_IMAGE_SCAN:
        scanned += 1
        chunk_head = reader.read_at(pos, 8)
        chunk_type = chunk_head[:4]
        size = int.from_bytes(chunk_head[4:8], "little")
        if pos + 8 + size > end:
            break
        if chunk_type in (b"EXIF", b"XMP ") and (size <= _MAX_IMAGE_META_BYTES):
            payload = reader.read_at(pos + 8, size)
            if chunk_type == b"EXIF":
                image.absorb(_tiff_image_text(_BytesReader(payload), 0, len(payload)))
            else:
                image.absorb(_image_xmp(payload))
        pos += 8 + size + (size % 2)
    return image


def _psd_image_text(reader, end: int) -> _ImageText:
    """PSD/PSB 资源段 → 图片文字（图层不读）。"""
    image = _ImageText()
    header = reader.read_at(0, 26)
    if len(header) < 26 or header[:4] != b"8BPS":
        return image
    pos = 26
    for _section in range(2):
        length_raw = reader.read_at(pos, 4)
        if len(length_raw) < 4:
            return image
        length = int.from_bytes(length_raw, "big")
        pos += 4
        if _section == 1:
            if length > _MAX_IMAGE_META_BYTES or pos + length > end:
                return image
            return _photoshop_irb(reader.read_at(pos, length))
        pos += length
        if pos > end:
            return image
    return image


def _isobmff_boxes(reader, start: int, end: int):
    """ISOBMFF 盒表 → (类型, 数据起, 数据止)。"""
    pos = start
    scanned = 0
    while pos + 8 <= end and scanned < _MAX_IMAGE_SCAN:
        scanned += 1
        head = reader.read_at(pos, 16)
        if len(head) < 8:
            return
        size = int.from_bytes(head[:4], "big")
        box_type = head[4:8]
        header_size = 8
        if size == 1:
            if len(head) < 16:
                return
            size = int.from_bytes(head[8:16], "big")
            header_size = 16
        elif size == 0:
            size = end - pos
        if size < header_size or pos + size > end:
            return
        yield box_type, pos + header_size, pos + size
        pos += size


def _isobmff_image_text(reader, end: int) -> _ImageText:
    """HEIF/AVIF/JXL/JP2 盒表 → 图片文字。

    认 meta 的 Exif/XMP 项（iloc 定位，含
    idat 构造法）、顶层 Exif/xml 盒与 JP2
    的 XMP uuid 盒；mdat 像素数据不读。
    """
    image = _ImageText()
    for box_type, data_start, data_end in _isobmff_boxes(reader, 0, end):
        size = data_end - data_start
        if box_type == b"meta":
            image.absorb(_isobmff_meta_text(reader, data_start + 4, data_end))
        elif box_type == b"Exif" and size <= _MAX_IMAGE_META_BYTES:
            payload = reader.read_at(data_start, size)
            image.absorb(_exif_item_text(payload))
        elif box_type in (b"xml ", b"xml\x00") and (size <= _MAX_IMAGE_META_BYTES):
            image.absorb(_image_xmp(reader.read_at(data_start, size)))
        elif box_type == b"uuid" and size <= _MAX_IMAGE_META_BYTES:
            payload = reader.read_at(data_start, size)
            xmp_uuid = bytes.fromhex("be7acfcb97a942e89c71999491e3afac")
            if payload[:16] == xmp_uuid:
                image.absorb(_image_xmp(payload[16:]))
    return image


def _exif_item_text(payload: bytes) -> _ImageText:
    """Exif 项数据（4 字节偏移 + TIFF）→ 文字。"""
    if len(payload) > 4:
        offset = int.from_bytes(payload[:4], "big")
        start = 4 + offset
        if 4 <= start < len(payload):
            return _tiff_image_text(
                _BytesReader(payload[start:]),
                0,
                len(payload) - start,
            )
    return _tiff_image_text(_BytesReader(payload), 0, len(payload))


def _isobmff_meta_text(reader, start: int, end: int) -> _ImageText:
    image = _ImageText()
    item_types: dict[int, bytes] = {}
    item_mimes: dict[int, bytes] = {}
    locations: dict[int, tuple[int, list[tuple[int, int]]]] = {}
    idat = b""
    for box_type, data_start, data_end in _isobmff_boxes(reader, start, end):
        if box_type == b"idat":
            size = data_end - data_start
            if size <= _MAX_IMAGE_META_BYTES:
                idat = reader.read_at(data_start, size)
        elif box_type == b"iinf":
            raw = reader.read_at(data_start, min(data_end - data_start, 4))
            if len(raw) < 4:
                continue
            version = raw[0]
            cursor = data_start + (6 if version == 0 else 8)
            for child_type, child_start, child_end in _isobmff_boxes(
                reader, cursor, data_end
            ):
                if child_type != b"infe":
                    continue
                payload = reader.read_at(
                    child_start,
                    min(child_end - child_start, 4096),
                )
                if len(payload) < 8:
                    continue
                infe_version = payload[0]
                if infe_version >= 2:
                    if infe_version == 3:
                        if len(payload) < 12:
                            continue
                        item_id = int.from_bytes(payload[4:8], "big")
                        item_type = payload[10:14]
                        rest = payload[14:]
                    else:
                        item_id = int.from_bytes(payload[4:6], "big")
                        item_type = payload[8:12]
                        rest = payload[12:]
                    item_types[item_id] = item_type
                    if item_type == b"mime":
                        _name, _sep, mime = rest.partition(b"\x00")
                        item_mimes[item_id] = mime.split(b"\x00")[0]
        elif box_type == b"iloc":
            locations = _isobmff_iloc(reader, data_start, data_end)
    for item_id, item_type in item_types.items():
        is_exif = item_type == b"Exif"
        is_xmp = item_type == b"mime" and (b"rdf+xml" in item_mimes.get(item_id, b""))
        if not (is_exif or is_xmp):
            continue
        location = locations.get(item_id)
        if location is None:
            continue
        method, extents = location
        chunks: list[bytes] = []
        total = 0
        for offset, length in extents:
            if length > _MAX_IMAGE_META_BYTES:
                chunks = []
                break
            total += length
            if total > _MAX_IMAGE_META_BYTES:
                chunks = []
                break
            if method == 1:
                chunks.append(idat[offset : offset + length])
            else:
                chunks.append(reader.read_at(offset, length))
        payload = b"".join(chunks)
        if not payload:
            continue
        if is_exif:
            image.absorb(_exif_item_text(payload))
        else:
            image.absorb(_image_xmp(payload))
    return image


def _isobmff_iloc(
    reader, start: int, end: int
) -> dict[int, tuple[int, list[tuple[int, int]]]]:
    """iloc 盒 → 项号 → (构造法, [(偏移, 长度)])。"""
    locations: dict[int, tuple[int, list[tuple[int, int]]]] = {}
    size = end - start
    if size <= 0 or size > _MAX_IMAGE_META_BYTES:
        return locations
    raw = reader.read_at(start, size)
    if len(raw) < 6:
        return locations
    version = raw[0]
    offset_size = raw[4] >> 4
    length_size = raw[4] & 0x0F
    base_offset_size = raw[5] >> 4
    index_size = raw[5] & 0x0F if version in (1, 2) else 0
    cursor = 6
    if version < 2:
        if cursor + 2 > len(raw):
            return locations
        item_count = int.from_bytes(raw[cursor : cursor + 2], "big")
        cursor += 2
    else:
        if cursor + 4 > len(raw):
            return locations
        item_count = int.from_bytes(raw[cursor : cursor + 4], "big")
        cursor += 4
    for _item in range(min(item_count, _MAX_IMAGE_ENTRIES)):
        if version < 2:
            if cursor + 2 > len(raw):
                break
            item_id = int.from_bytes(raw[cursor : cursor + 2], "big")
            cursor += 2
        else:
            if cursor + 4 > len(raw):
                break
            item_id = int.from_bytes(raw[cursor : cursor + 4], "big")
            cursor += 4
        method = 0
        if version in (1, 2):
            if cursor + 2 > len(raw):
                break
            method = int.from_bytes(raw[cursor : cursor + 2], "big")
            cursor += 2
        cursor += 2  # data_reference_index
        if cursor + base_offset_size + 2 > len(raw):
            break
        base_offset = int.from_bytes(raw[cursor : cursor + base_offset_size], "big")
        cursor += base_offset_size
        extent_count = int.from_bytes(raw[cursor : cursor + 2], "big")
        cursor += 2
        extents: list[tuple[int, int]] = []
        valid = True
        for _extent in range(min(extent_count, 1024)):
            cursor += index_size
            if cursor + offset_size + length_size > len(raw):
                valid = False
                break
            offset = int.from_bytes(raw[cursor : cursor + offset_size], "big")
            cursor += offset_size
            length = int.from_bytes(raw[cursor : cursor + length_size], "big")
            cursor += length_size
            extents.append((base_offset + offset, length))
        if valid and extents:
            locations[item_id] = (method, extents)
    return locations


def _raf_image_text(reader, end: int) -> _ImageText:
    """富士 RAF 内嵌 JPEG 预览的 EXIF → 文字。"""
    header = reader.read_at(0, 92)
    if len(header) < 92 or not header.startswith(b"FUJIFILMCCD-RAW"):
        return _ImageText()
    offset = int.from_bytes(header[84:88], "big")
    length = int.from_bytes(header[88:92], "big")
    if offset <= 0 or length <= 0 or offset + length > end:
        return _ImageText()
    return _jpeg_image_text(reader, offset, offset + length)


def _image_lines(document: Path) -> list[str]:
    """按后缀分发到图片容器解析 → 正文行。"""
    suffix = document.suffix.lower()
    try:
        handle = open_regular_file(document, "rb")
    except OSError:
        return []
    with handle:
        size = os.fstat(handle.fileno()).st_size
        reader = _AudioReader(handle, size)
        if suffix in (".jpg", ".jpeg", ".jpe", ".jfif"):
            image = _jpeg_image_text(reader, 0, size)
        elif suffix == ".png":
            image = _png_image_text(reader, size)
        elif suffix == ".gif":
            image = _gif_image_text(reader, size)
        elif suffix == ".webp":
            image = _webp_image_text(reader, size)
        elif suffix in (".psd", ".psb"):
            image = _psd_image_text(reader, size)
        elif suffix in (
            ".heic",
            ".heif",
            ".hif",
            ".avif",
            ".jxl",
            ".jp2",
            ".j2k",
        ):
            image = _isobmff_image_text(reader, size)
        elif suffix == ".raf":
            image = _raf_image_text(reader, size)
        elif suffix in (
            ".tif",
            ".tiff",
            ".dng",
            ".cr2",
            ".nef",
            ".nrw",
            ".arw",
            ".srf",
            ".sr2",
            ".pef",
            ".srw",
            ".orf",
            ".rw2",
        ):
            image = _tiff_image_text(reader, 0, size)
        else:
            return []
    return _image_body(image)


def _expand_image(document: Path) -> list[tuple[str, str]]:
    """展开图片内嵌文字 → [(text, URL)]。

    与视频同缓存口径（ADR-921）：说明/注释
    抽成单个纯文本 .txt 进
    typetype-import-image 缓存；只 seek 走
    容器结构、像素数据从不读入，相机参数/
    GPS/私有数据不进正文。坏文件/无说明注
    释关键词回 []，调用方按空包承接。只读
    本地文件，不做 OCR。
    """
    if document.suffix.lower() not in IMAGE_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-image")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "图片", _image_lines(document))


# ---- 3D 模型内嵌文字展开（ADR-922） ----

# entered 是同步判定：文本形模型（OBJ/
# glTF/DAE/AMF/X3D/VRML/STEP/IGES/
# USDA）整读封顶 64MiB 同 DXF 口径；二
# 进制形（GLB/3DS/LWO/二进制 STL/PLY
# 头）只 seek 走块结构，顶点/面片数据一
# 律按尺寸跳过不读入，整文件大小不设
# 限；3MF/USDZ 是 zip 容器，成员合计封
# 顶 64MiB。只抽人写的文字（标题/说明/
# 注释/对象·节点·材质名称），坐标、软
# 件名、日期与文件名从不进正文；只有标
# 题、没有任何名称/说明/注释时不冒充。
_MAX_MODEL_META_BYTES = 32 * 1024 * 1024
_MAX_MODEL_HEADER_BYTES = 8 * 1024 * 1024
_MAX_MODEL_TEXT_CHARS = 16_000_000
_MAX_MODEL_ENTRIES = 100_000
_MAX_MODEL_SCAN = 1_000_000

# 注释里的导出器自述不是正文（同图片机
# 型/软件口径）：OBJ/PLY/USDA/VRML 注释
# 命中即跳过，其余注释照收。
_MODEL_EXPORTER_COMMENT = re.compile(
    r"(?i)\b(obj file|created by|exported (from|by)|generated by)\b"
)


class _ModelText:
    """一处模型抽出的文字（多处合并去重）。"""

    __slots__ = ("body", "seen", "tail", "title")

    def __init__(self) -> None:
        self.title = ""
        self.body: list[str] = []
        self.tail: list[str] = []
        self.seen: set[str] = set()

    def _add(self, target: list[str], text: str) -> None:
        for line in _model_lines_of(text):
            if line not in self.seen:
                self.seen.add(line)
                target.append(line)

    def add_body(self, text: str) -> None:
        self._add(self.body, text)

    def add_tail(self, text: str) -> None:
        self._add(self.tail, text)

    def absorb(self, other: "_ModelText") -> None:
        """把另一处模型的文字并进来（去重）。"""
        if not self.title:
            self.title = other.title
        for line in other.body:
            self.add_body(line)
        for line in other.tail:
            self.add_tail(line)


def _model_clean(text: str) -> str:
    """模型文字清洗：去空字符与首尾空白。"""
    return text.replace("\x00", " ").strip()


def _model_decode(raw: bytes) -> str:
    """名称字节 → 文字（UTF-8 优先、GBK 兜底）。"""
    raw = raw.strip(b"\x00 \t\r\n")
    if not raw:
        return ""
    try:
        return _model_clean(decode_local_text(raw))
    except (UnicodeDecodeError, ValueError):
        return _model_clean(raw.decode("utf-8", "replace"))


def _model_lines_of(text: str) -> list[str]:
    """多行说明 → 行（去空行、封顶）。"""
    lines: list[str] = []
    total = 0
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    for raw in normalized.split("\n"):
        line = _model_clean(raw)
        if not line:
            continue
        lines.append(line)
        total += len(line)
        if len(lines) >= _MAX_MODEL_ENTRIES:
            break
        if total >= _MAX_MODEL_TEXT_CHARS:
            break
    return lines


def _model_comment(model: _ModelText, text: str) -> None:
    """注释进正文；导出器自述与纯符号行跳过。"""
    cleaned = _model_clean(text)
    if not cleaned or not any(ch.isalnum() for ch in cleaned):
        return
    if _MODEL_EXPORTER_COMMENT.search(cleaned):
        return
    model.add_body(cleaned)


def _model_body(model: _ModelText) -> list[str]:
    """模型文字 → 正文行；只有标题时回空。"""
    if not model.body:
        return []
    lines: list[str] = []
    seen: set[str] = set()
    total = 0
    for text in [model.title, *model.body, *model.tail]:
        for line in _model_lines_of(text):
            if line in seen:
                continue
            seen.add(line)
            lines.append(line)
            total += len(line)
            if len(lines) >= _MAX_MODEL_ENTRIES:
                return lines
            if total >= _MAX_MODEL_TEXT_CHARS:
                return lines
    return lines


def _model_text_of(data: bytes) -> str:
    """文本形模型字节 → 文本（GBK 名称兜底）。"""
    try:
        return decode_local_text(data)
    except (UnicodeDecodeError, ValueError):
        return data.decode("utf-8", "replace")


def _obj_model(text: str) -> _ModelText:
    """OBJ：注释、对象/组名、材质名。"""
    model = _ModelText()
    scanned = 0
    for raw in text.splitlines():
        scanned += 1
        if scanned > _MAX_MODEL_SCAN:
            break
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            _model_comment(model, line[1:])
            continue
        keyword, _, rest = line.partition(" ")
        rest = rest.strip()
        if not rest:
            continue
        if keyword == "o":
            model.add_body(rest)
        elif keyword == "g":
            for name in rest.split():
                model.add_body(name)
        elif keyword == "usemtl":
            model.add_body(rest)
        # mtllib 是材质库文件名、v/vn/vt/f 是
        # 几何数据，均不进正文。
    return model


def _stl_model(document: Path) -> _ModelText:
    """STL：ASCII 的 solid 名 / 二进制头文字。"""
    model = _ModelText()
    try:
        handle = open_regular_file(document, "rb")
    except OSError:
        return model
    with handle:
        size = os.fstat(handle.fileno()).st_size
        reader = _AudioReader(handle, size)
        head = reader.read_at(0, 84)
        if len(head) == 84:
            count = struct.unpack("<I", head[80:84])[0]
            if count and 84 + 50 * count == size:
                # 二进制形：80 字节头是唯一文字
                # 区（面片数据不读）；头里若是打
                # 印文字就收，纯二进制/全零跳过。
                text = _model_decode(head[:80])
                if (
                    text
                    and "�" not in text
                    and any(ch.isalnum() for ch in text)
                    and all(ch.isprintable() for ch in text)
                ):
                    model.add_body(text)
                return model
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return model
    text = _model_text_of(data)
    scanned = 0
    for raw in text.splitlines():
        scanned += 1
        if scanned > _MAX_MODEL_SCAN:
            break
        line = raw.strip()
        lowered = line.lower()
        if lowered.startswith("solid "):
            model.add_body(line[6:])
        elif lowered.startswith("endsolid "):
            model.add_body(line[9:])
    return model


def _ply_model(document: Path) -> _ModelText:
    """PLY：只读文件头 comment/obj_info。"""
    model = _ModelText()
    try:
        handle = open_regular_file(document, "rb")
    except OSError:
        return model
    with handle:
        size = os.fstat(handle.fileno()).st_size
        reader = _AudioReader(handle, size)
        head = reader.read_at(0, min(size, _MAX_MODEL_HEADER_BYTES))
    marker = head.find(b"end_header")
    if marker < 0:
        return model
    text = _model_text_of(head[:marker])
    lines = text.splitlines()
    if not lines or lines[0].strip().lower() != "ply":
        return model
    for raw in lines[1:]:
        line = raw.strip()
        keyword, _, rest = line.partition(" ")
        if keyword == "comment":
            _model_comment(model, rest)
        elif keyword == "obj_info":
            model.add_body(rest)
        # element/property 是结构声明，不进正文。
    return model


def _gltf_model(data: bytes) -> _ModelText:
    """glTF JSON：场景/节点/网格/材质等名称。"""
    model = _ModelText()
    try:
        root = bounded_json_loads(data.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        return model
    if not isinstance(root, dict):
        return model
    asset = root.get("asset")
    if isinstance(asset, dict):
        copyright_text = asset.get("copyright")
        if isinstance(copyright_text, str):
            model.add_tail(copyright_text)
        # generator 是软件名，不进正文。
    for key in (
        "scenes",
        "nodes",
        "meshes",
        "materials",
        "cameras",
        "skins",
        "animations",
    ):
        items = root.get(key)
        if not isinstance(items, list):
            continue
        for item in items[:_MAX_MODEL_ENTRIES]:
            if isinstance(item, dict):
                name = item.get("name")
                if isinstance(name, str):
                    model.add_body(name)
    # images/textures/accessors/buffers 的名
    # 称是文件名与技术标识，不进正文。
    return model


def _glb_model(document: Path) -> _ModelText:
    """GLB：只读 JSON 块，BIN 块不读入。"""
    model = _ModelText()
    try:
        handle = open_regular_file(document, "rb")
    except OSError:
        return model
    with handle:
        size = os.fstat(handle.fileno()).st_size
        reader = _AudioReader(handle, size)
        head = reader.read_at(0, 20)
        if len(head) < 20 or head[:4] != b"glTF":
            return model
        chunk_len = struct.unpack("<I", head[12:16])[0]
        if head[16:20] != b"JSON" or chunk_len > _MAX_MODEL_META_BYTES:
            return model
        payload = reader.read_at(20, chunk_len)
    if len(payload) < chunk_len:
        return model
    return _gltf_model(payload)


def _model_xml_root(data: bytes) -> ElementTree.Element | None:
    """XML 模型根元素；带 ENTITY 声明拒绝。"""
    if b"<!ENTITY" in data[:65536]:
        return None
    stripped = re.sub(rb"<!DOCTYPE[^>\[]*(\[[^\]]*\])?\s*>", b"", data, count=1)
    try:
        return ElementTree.fromstring(stripped)
    except ElementTree.ParseError:
        return None


_DAE_NAME_TAGS = {
    "geometry",
    "material",
    "effect",
    "camera",
    "light",
    "visual_scene",
    "node",
    "animation",
    "controller",
}


def _dae_model(data: bytes) -> _ModelText:
    """COLLADA：asset 元数据 + 库元素名称。"""
    model = _ModelText()
    root = _model_xml_root(data)
    if root is None or _local_tag(root.tag) != "COLLADA":
        return model
    scanned = 0
    for element in root.iter():
        scanned += 1
        if scanned > _MAX_MODEL_SCAN:
            break
        tag = _local_tag(element.tag)
        if tag == "asset":
            for child in element:
                child_tag = _local_tag(child.tag)
                text = "".join(child.itertext())
                if child_tag == "title":
                    if not model.title:
                        model.title = _model_clean(text)
                elif child_tag in ("subject", "keywords", "comments"):
                    model.add_body(text)
                elif child_tag == "contributor":
                    for sub in child:
                        if _local_tag(sub.tag) == "author":
                            model.add_tail("".join(sub.itertext()))
                # created/modified/unit/up_axis 与
                # authoring_tool 不进正文。
            continue
        if tag in _DAE_NAME_TAGS:
            name = element.get("name")
            if name:
                model.add_body(name)
    return model


def _3mf_model(bundle: zipfile.ZipFile) -> _ModelText:
    """3MF：.model 成员的元数据与对象名称。"""
    model = _ModelText()
    budget = _MAX_ZIP_TOTAL_BYTES
    names = sorted(
        (
            _zip_member_name(info)
            for info in bundle.infolist()
            if _zip_member_name(info).lower().endswith(".model")
        ),
        key=natural_sort_key,
    )
    for name in names:
        if budget <= 0:
            break
        data = _epub_member_bytes(bundle, name, budget)
        if data is None:
            continue
        budget -= len(data)
        root = _model_xml_root(data)
        if root is None:
            continue
        scanned = 0
        for element in root.iter():
            scanned += 1
            if scanned > _MAX_MODEL_SCAN:
                break
            tag = _local_tag(element.tag)
            if tag == "metadata":
                key = (element.get("name") or "").strip().lower()
                text = "".join(element.itertext())
                if key == "title":
                    if not model.title:
                        model.title = _model_clean(text)
                elif key in ("description", "licenseterms"):
                    model.add_body(text)
                elif key in ("designer", "copyright"):
                    model.add_tail(text)
                # Application 是软件名、日期与
                # Rating 不进正文。
            elif tag in ("object", "material"):
                name_attr = element.get("name")
                if name_attr:
                    model.add_body(name_attr)
    return model


def _amf_model(data: bytes) -> _ModelText:
    """AMF：文件/对象/材质的 metadata。"""
    model = _ModelText()
    root = _model_xml_root(data)
    if root is None or _local_tag(root.tag) != "amf":
        return model

    def walk(element: ElementTree.Element, context: str) -> None:
        for child in element:
            tag = _local_tag(child.tag)
            if tag == "metadata":
                kind = (child.get("type") or "").strip().lower()
                text = "".join(child.itertext())
                if kind == "name":
                    if context == "file":
                        if not model.title:
                            model.title = _model_clean(text)
                    else:
                        model.add_body(text)
                elif kind == "description":
                    model.add_body(text)
                elif kind in ("author", "company"):
                    model.add_tail(text)
                # producer/url/creation 不进正文。
            elif tag in ("object", "material", "constellation"):
                walk(child, tag)
            elif tag in ("mesh", "vertices", "volume", "texture"):
                continue
            else:
                walk(child, context)

    walk(root, "file")
    return model


def _mfstring_values(raw: str) -> list[str]:
    """X3D/VRML MFString 属性 → 字符串列表。"""
    values = re.findall(r'"((?:[^"\\]|\\.)*)"', raw)
    if not values:
        cleaned = _model_clean(raw)
        return [cleaned] if cleaned else []
    return [value.replace('\\"', '"').replace("\\\\", "\\") for value in values]


def _x3d_model(data: bytes) -> _ModelText:
    """X3D：head meta、WorldInfo 与 Text 文字。"""
    model = _ModelText()
    root = _model_xml_root(data)
    if root is None or _local_tag(root.tag) != "X3D":
        return model
    scanned = 0
    for element in root.iter():
        scanned += 1
        if scanned > _MAX_MODEL_SCAN:
            break
        tag = _local_tag(element.tag)
        if tag == "meta":
            key = (element.get("name") or "").strip().lower()
            content = element.get("content") or ""
            if key == "title":
                if not model.title:
                    model.title = _model_clean(content)
            elif key in ("description", "keywords", "subject"):
                model.add_body(content)
            elif key in ("creator", "copyright"):
                model.add_tail(content)
            # generator/created/modified 不进正文。
        elif tag == "WorldInfo":
            title = element.get("title") or ""
            if title and not model.title:
                model.title = _model_clean(title)
            elif title:
                model.add_body(title)
            for value in _mfstring_values(element.get("info") or ""):
                model.add_body(value)
        elif tag == "Text":
            for value in _mfstring_values(element.get("string") or ""):
                model.add_body(value)
        elif tag == "MetadataString":
            for value in _mfstring_values(element.get("value") or ""):
                model.add_body(value)
        # DEF 是标识符、坐标与脚本不进正文。
    return model


def _wrl_model(text: str) -> _ModelText:
    """VRML：注释、WorldInfo 与 Text 文字。"""
    model = _ModelText()
    scanned = 0
    for raw in text.splitlines():
        scanned += 1
        if scanned > _MAX_MODEL_SCAN:
            break
        line = raw.strip()
        if line.startswith("#") and not line.startswith("#VRML"):
            _model_comment(model, line[1:])
    for match in re.finditer(r"WorldInfo\s*\{([^{}]*)\}", text):
        block = match.group(1)
        title = re.search(r'title\s+"((?:[^"\\]|\\.)*)"', block)
        if title and not model.title:
            model.title = _model_clean(
                title.group(1).replace('\\"', '"').replace("\\\\", "\\")
            )
        info = re.search(r"info\s*\[([^\]]*)\]", block)
        if info:
            for value in _mfstring_values(info.group(1)):
                model.add_body(value)
    for match in re.finditer(r"\bText\s*\{([^{}]*)\}", text):
        block = match.group(1)
        strings = re.search(r"string\s*(\[[^\]]*\]|\"(?:[^\"\\]|\\.)*\")", block)
        if strings:
            for value in _mfstring_values(strings.group(1)):
                model.add_body(value)
    return model


def _step_string(raw: str) -> str:
    """Part21 字符串字面量 → 文字（转义解码）。"""
    content = raw[1:-1].replace("''", "'")

    def hex_decode(match: re.Match) -> str:
        kind, hex_digits = match.group(1), match.group(2)
        try:
            if kind == "2":
                return bytes.fromhex(hex_digits).decode("utf-16-be", "replace")
            return bytes.fromhex(hex_digits).decode("utf-32-be", "replace")
        except ValueError:
            return ""

    content = re.sub(r"\\X([24])\\([0-9A-Fa-f]+)\\X0\\", hex_decode, content)
    content = re.sub(
        r"\\X\\([0-9A-Fa-f]{2})",
        lambda m: chr(int(m.group(1), 16)),
        content,
    )
    content = re.sub(
        r"\\S\\(.)",
        lambda m: chr(ord(m.group(1)) + 128),
        content,
    )
    return _model_clean(content)


def _step_args(raw: str) -> list:
    """Part21 参数表 → 值列表（字符串/列表/其他）。"""
    args: list = []
    depth = 0
    in_string = False
    start = 0
    index = 0
    parts: list[str] = []
    while index < len(raw):
        ch = raw[index]
        if in_string:
            if ch == "'":
                if index + 1 < len(raw) and raw[index + 1] == "'":
                    index += 1
                else:
                    in_string = False
        elif ch == "'":
            in_string = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(raw[start:index])
            start = index + 1
        index += 1
    parts.append(raw[start:])
    for part in parts:
        value = part.strip()
        if value.startswith("'") and value.endswith("'") and len(value) >= 2:
            args.append(_step_string(value))
        elif value.startswith("(") and value.endswith(")"):
            args.append(_step_args(value[1:-1]) if value[1:-1].strip() else [])
        else:
            args.append(None)
    return args


def _step_raw_args(text: str, paren: int) -> tuple[str, int]:
    """从左括号处扫到配对右括号 → (参数原文, 末位)。"""
    depth = 0
    in_string = False
    index = paren
    while index < len(text):
        ch = text[index]
        if in_string:
            if ch == "'":
                if index + 1 < len(text) and text[index + 1] == "'":
                    index += 1
                else:
                    in_string = False
        elif ch == "'":
            in_string = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[paren + 1 : index], index + 1
        index += 1
    return text[paren + 1 :], len(text)


# IFC 属性类实体：首参即名称、次参说明。
_IFC_PROPERTY_TYPES = {
    "IFCPROPERTYSINGLEVALUE",
    "IFCPROPERTYENUMERATEDVALUE",
    "IFCPROPERTYLISTVALUE",
    "IFCPROPERTYBOUNDEDVALUE",
    "IFCPROPERTYTABLEVALUE",
    "IFCPROPERTYREFERENCEVALUE",
}


def _step_model(text: str) -> _ModelText:
    """STEP/IFC Part21：文件头与命名实体。"""
    model = _ModelText()
    header = re.search(r"FILE_DESCRIPTION\s*\(", text)
    if header:
        raw, _end = _step_raw_args(text, header.end() - 1)
        args = _step_args(raw)
        if args and isinstance(args[0], list):
            for item in args[0]:
                if isinstance(item, str):
                    model.add_body(item)
    header = re.search(r"FILE_NAME\s*\(", text)
    if header:
        raw, _end = _step_raw_args(text, header.end() - 1)
        args = _step_args(raw)
        # 首参是文件名，不作标题（同 mtllib 口径）。
        for position in (2, 3):
            if position < len(args) and isinstance(args[position], list):
                for item in args[position]:
                    if isinstance(item, str):
                        model.add_tail(item)
        # 时间戳与预处理/系统软件名不进正文。
    scanned = 0
    for match in re.finditer(r"#\d+\s*=\s*([A-Z][A-Z0-9_]*)\s*\(", text):
        scanned += 1
        if scanned > _MAX_MODEL_SCAN:
            break
        entity = match.group(1)
        raw, _end = _step_raw_args(text, match.end() - 1)
        args = _step_args(raw)

        def text_at(position: int) -> str:
            if position < len(args) and isinstance(args[position], str):
                return args[position]
            return ""

        if entity == "PRODUCT":
            name, description = text_at(1), text_at(2)
            if name and name != text_at(0):
                model.add_body(name)
            model.add_body(description)
        elif entity in ("ORGANIZATION", "IFCORGANIZATION"):
            model.add_body(text_at(1))
            model.add_body(text_at(2))
        elif entity in ("PERSON", "IFCPERSON"):
            person = " ".join(part for part in (text_at(2), text_at(1)) if part)
            model.add_tail(person)
        elif entity in ("IFCLABEL", "IFCTEXT"):
            model.add_body(text_at(0))
        elif entity in _IFC_PROPERTY_TYPES:
            model.add_body(text_at(0))
            model.add_body(text_at(1))
        elif entity == "IFCMATERIAL":
            model.add_body(text_at(0))
            model.add_body(text_at(1))
        elif entity.startswith("IFC"):
            # IfcRoot 布局：GlobalId（22 字符）、
            # OwnerHistory、Name、Description。
            if len(text_at(0)) == 22 and text_at(2):
                model.add_body(text_at(2))
                model.add_body(text_at(3))
        # 坐标/几何/关系实体不进正文。
    # 属性值里的 IFCLABEL/IFCTEXT 是人写的
    # 文字（嵌套在属性实体参数里也算）。
    for match in re.finditer(r"IFC(?:LABEL|TEXT)\s*\(\s*'((?:[^']|'')*)'", text):
        model.add_body(_step_string("'" + match.group(1) + "'"))
    return model


def _iges_global_params(section: str) -> list:
    """IGES Global 段 → 参数表（Hollerith 字符串）。"""
    params: list = []
    index = 0
    while index < len(section):
        if section[index] in " \t":
            index += 1
            continue
        match = re.match(r"(\d+)H", section[index:])
        if match:
            length = int(match.group(1))
            start = index + match.end()
            params.append(section[start : start + length])
            index = start + length
        else:
            end = section.find(",", index)
            if end < 0:
                end = len(section)
            params.append(None)
            index = end
        if index < len(section) and section[index] == ",":
            index += 1
        elif index < len(section) and section[index] == ";":
            break
    return params


def _iges_model(text: str) -> _ModelText:
    """IGES：Start 段散文、Global 署名、实体标签。"""
    model = _ModelText()
    global_parts: list[str] = []
    directory: list[str] = []
    scanned = 0
    for raw in text.splitlines():
        scanned += 1
        if scanned > _MAX_MODEL_SCAN:
            break
        line = raw.rstrip("\r\n")
        if len(line) < 73:
            continue
        section = line[72]
        content = line[:72]
        if section == "S":
            cleaned = _model_clean(content)
            if cleaned and any(ch.isalnum() for ch in cleaned):
                model.add_body(cleaned)
        elif section == "G":
            global_parts.append(content.rstrip())
        elif section == "D":
            directory.append(line)
        # P 参数段与 T 结束段不进正文。
    if global_parts:
        params = _iges_global_params("".join(global_parts))
        # 参数序（1 起）：3 发送方产品标识、
        # 21 作者、22 机构；文件名/系统/预处
        # 理软件/日期/单位不进正文。
        if len(params) > 2 and isinstance(params[2], str):
            if not model.title:
                model.title = _model_clean(params[2])
        for position in (20, 21):
            if position < len(params) and isinstance(params[position], str):
                model.add_tail(params[position])
    for index in range(1, len(directory), 2):
        label = _model_clean(directory[index][56:64])
        if label:
            model.add_body(label)
    return model


# 3DS 容器块：子块在其内继续走。
_3DS_CONTAINERS = {
    0x4D4D,
    0x3D3D,
    0xB000,
    0xB002,
    0xB003,
    0xB004,
    0xB005,
    0xB006,
    0xB007,
    0xAFFF,
}


def _3ds_name(reader, start: int, end: int) -> tuple[str, int]:
    """asciiz 名称 → (文字, 名称后位置)。"""
    raw = reader.read_at(start, min(end - start, 4096))
    zero = raw.find(b"\x00")
    if zero < 0:
        return "", end
    return _model_decode(raw[:zero]), start + zero + 1


def _3ds_model(document: Path) -> _ModelText:
    """3DS：对象/材质/关键帧节点名称（块树）。"""
    model = _ModelText()
    try:
        handle = open_regular_file(document, "rb")
    except OSError:
        return model
    with handle:
        size = os.fstat(handle.fileno()).st_size
        reader = _AudioReader(handle, size)
        stack: list[tuple[int, int]] = [(0, size)]
        scanned = 0
        while stack:
            pos, end = stack.pop()
            while pos + 6 <= end:
                scanned += 1
                if scanned > _MAX_MODEL_SCAN:
                    return model
                head = reader.read_at(pos, 6)
                if len(head) < 6:
                    break
                chunk_id, chunk_len = struct.unpack("<HI", head)
                if chunk_len < 6 or pos + chunk_len > end:
                    break
                chunk_end = pos + chunk_len
                if chunk_id == 0x4000:
                    name, after = _3ds_name(reader, pos + 6, chunk_end)
                    model.add_body(name)
                    stack.append((pos + chunk_len, end))
                    pos, end = after, chunk_end
                    continue
                if chunk_id in (0xA000, 0xB010):
                    name, _after = _3ds_name(reader, pos + 6, chunk_end)
                    model.add_body(name)
                elif chunk_id in _3DS_CONTAINERS:
                    stack.append((pos + chunk_len, end))
                    pos, end = pos + 6, chunk_end
                    continue
                pos += chunk_len
    return model


def _lwo_strings(raw: bytes) -> list[str]:
    """asciiz 串表 → 文字列表。"""
    values = []
    for part in raw.split(b"\x00"):
        text = _model_decode(part)
        if text:
            values.append(text)
    return values


def _lwo_model(document: Path) -> _ModelText:
    """LWO IFF：标签/表面/图层名称与注释块。"""
    model = _ModelText()
    try:
        handle = open_regular_file(document, "rb")
    except OSError:
        return model
    with handle:
        size = os.fstat(handle.fileno()).st_size
        reader = _AudioReader(handle, size)
        head = reader.read_at(0, 12)
        if len(head) < 12 or head[:4] != b"FORM":
            return model
        if head[8:12] not in (b"LWO2", b"LWOB", b"LWO3"):
            return model
        pos = 12
        scanned = 0
        while pos + 8 <= size:
            scanned += 1
            if scanned > _MAX_MODEL_SCAN:
                break
            head = reader.read_at(pos, 8)
            if len(head) < 8:
                break
            chunk_id = head[:4]
            chunk_len = struct.unpack(">I", head[4:8])[0]
            chunk_end = pos + 8 + chunk_len
            if chunk_end > size:
                break
            if chunk_id in (b"TAGS", b"SRFS"):
                raw = reader.read_at(pos + 8, min(chunk_len, _MAX_MODEL_META_BYTES))
                for value in _lwo_strings(raw):
                    model.add_body(value)
            elif chunk_id == b"SURF":
                name, _after = _3ds_name(reader, pos + 8, chunk_end)
                model.add_body(name)
            elif chunk_id == b"LAYR" and chunk_len > 16:
                name, _after = _3ds_name(reader, pos + 8 + 16, chunk_end)
                model.add_body(name)
            elif chunk_id in (b"VMAP", b"VMAD") and chunk_len > 6:
                name, _after = _3ds_name(reader, pos + 8 + 6, chunk_end)
                model.add_body(name)
            elif chunk_id in (b"DESC", b"TEXT", b"ANNO", b"NAME"):
                raw = reader.read_at(pos + 8, min(chunk_len, _MAX_MODEL_META_BYTES))
                model.add_body(_model_decode(raw))
            elif chunk_id == b"AUTH":
                raw = reader.read_at(pos + 8, min(chunk_len, _MAX_MODEL_META_BYTES))
                model.add_tail(_model_decode(raw))
            # PNTS/POLS/CLIP 等几何与文件名不读。
            pos = chunk_end + (chunk_len & 1)
    return model


def _usda_model(text: str) -> _ModelText:
    """USDA：注释、prim 名称、doc/displayName。"""
    model = _ModelText()
    comments = _ModelText()
    scanned = 0
    for raw in text.splitlines():
        scanned += 1
        if scanned > _MAX_MODEL_SCAN:
            break
        line = raw.strip()
        if line.startswith("#") and not line.startswith("#usda"):
            _model_comment(comments, line[1:])
    docs: list[str] = []
    for match in re.finditer(r'\bdoc\s*=\s*"""(.*?)"""', text, re.DOTALL):
        docs.append(match.group(1))
    for match in re.finditer(r'\bdoc\s*=\s*"((?:[^"\\]|\\.)*)"', text):
        docs.append(match.group(1).replace('\\"', '"').replace("\\\\", "\\"))
    names = [
        match.group(1)
        for match in re.finditer(
            r'^\s*(?:def|class|over)\s+(?:[A-Za-z_][\w]*\s+)?"([^"]+)"',
            text,
            re.MULTILINE,
        )
    ]
    # doc 说明在前、注释与 prim 名称在后
    # （同标题/正文层级）。
    for doc in docs:
        model.add_body(doc)
    for comment in comments.body:
        model.add_body(comment)
    for name in names:
        model.add_body(name)
    for match in re.finditer(r'\bdisplayName\s*=\s*"((?:[^"\\]|\\.)*)"', text):
        model.add_body(match.group(1).replace('\\"', '"').replace("\\\\", "\\"))
    return model


def _model_lines(document: Path) -> list[str]:
    """按后缀分发到模型容器解析 → 正文行。"""
    suffix = document.suffix.lower()
    if suffix == ".stl":
        return _model_body(_stl_model(document))
    if suffix == ".ply":
        return _model_body(_ply_model(document))
    if suffix == ".glb":
        return _model_body(_glb_model(document))
    if suffix == ".3ds":
        return _model_body(_3ds_model(document))
    if suffix == ".lwo":
        return _model_body(_lwo_model(document))
    if suffix in (".3mf", ".usdz"):
        try:
            bundle = zipfile.ZipFile(document)
        except (OSError, zipfile.BadZipFile):
            return []
        with bundle:
            if suffix == ".3mf":
                return _model_body(_3mf_model(bundle))
            model = _ModelText()
            budget = _MAX_ZIP_TOTAL_BYTES
            names = sorted(
                (
                    _zip_member_name(info)
                    for info in bundle.infolist()
                    if _zip_member_name(info).lower().endswith(".usda")
                ),
                key=natural_sort_key,
            )
            for name in names:
                if budget <= 0:
                    break
                data = _epub_member_bytes(bundle, name, budget)
                if data is None:
                    continue
                budget -= len(data)
                model.absorb(_usda_model(_model_text_of(data)))
            # .usdc 二进制 crate 不认、不引入依赖。
            return _model_body(model)
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    if suffix == ".obj":
        model = _obj_model(_model_text_of(data))
    elif suffix == ".gltf":
        model = _gltf_model(data)
    elif suffix == ".dae":
        model = _dae_model(data)
    elif suffix == ".amf":
        model = _amf_model(data)
    elif suffix == ".x3d":
        model = _x3d_model(data)
    elif suffix in (".wrl", ".vrml"):
        model = _wrl_model(_model_text_of(data))
    elif suffix in (".step", ".stp", ".ifc"):
        model = _step_model(_model_text_of(data))
    elif suffix in (".iges", ".igs"):
        model = _iges_model(_model_text_of(data))
    elif suffix == ".usda":
        model = _usda_model(_model_text_of(data))
    else:
        return []
    return _model_body(model)


def _expand_model(document: Path) -> list[tuple[str, str]]:
    """展开 3D 模型内嵌文字 → [(text, URL)]。

    与图片同缓存口径（ADR-922）：名称/说
    明/注释抽成单个纯文本 .txt 进
    typetype-import-model 缓存；顶点/面片
    数据从不读入，软件名/日期/文件名不进
    正文。坏文件/只有标题回 []，调用方按
    空包承接。只读本地文件。
    """
    if document.suffix.lower() not in MODEL_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-model")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "模型", _model_lines(document))


# ---- 设计稿文字展开（ADR-923） ----

# entered 是同步判定：.sketch/.xd 是 zip 容
# 器装 JSON 图层树，页面/画板成员合计封顶
# 64MiB，图片/预览成员从不读；.bmml 是
# XML 线框图整读封顶 64MiB。只抽人写的界
# 面文字（Sketch attributedString 与文字
# 覆盖、XD rawText、Balsamiq 控件 text），
# 页面/画板名作小节行；图层名（Rectangle
# 12 之类自动名）、样式/坐标/字体名从不进
# 正文，隐藏图层不进；只有页面/画板名、
# 没有界面文字时不冒充。
_MAX_DESIGN_TEXT_CHARS = 16_000_000
_MAX_DESIGN_ENTRIES = 100_000
_MAX_DESIGN_SCAN = 1_000_000

# 软件自动生成的页面/画板名不是内容（同图
# 表 frame 默认名口径）：命中即跳过小节行。
_DESIGN_GENERIC_NAME = re.compile(
    r"(?i)^(page|artboard|symbols|页面|画板)[\s\-\u2013\u2014]*\d*$"
)


class _DesignText:
    """一处设计稿抽出的文字（多处合并去重）。"""

    __slots__ = ("has_text", "lines", "seen", "total")

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.seen: set[str] = set()
        self.has_text = False
        self.total = 0

    def _add(self, text: str, *, is_text: bool) -> None:
        for line in _design_lines_of(text):
            if is_text:
                self.has_text = True
            if line in self.seen:
                continue
            if len(self.lines) >= _MAX_DESIGN_ENTRIES:
                return
            if self.total >= _MAX_DESIGN_TEXT_CHARS:
                return
            self.seen.add(line)
            self.lines.append(line)
            self.total += len(line)

    def add_heading(self, name: object) -> None:
        if not isinstance(name, str):
            return
        cleaned = name.replace("\x00", " ").strip()
        if not cleaned or _DESIGN_GENERIC_NAME.match(cleaned):
            return
        self._add(cleaned, is_text=False)

    def add_text(self, text: object) -> None:
        if isinstance(text, str):
            self._add(text, is_text=True)

    def body(self) -> list[str]:
        """设计稿文字 → 正文行；只有小节行回空。"""
        return self.lines if self.has_text else []


def _design_lines_of(text: str) -> list[str]:
    """多行界面文字 → 行（去空行、封顶）。"""
    lines: list[str] = []
    total = 0
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    for raw in normalized.split("\n"):
        line = raw.replace("\x00", " ").strip()
        if not line:
            continue
        lines.append(line)
        total += len(line)
        if len(lines) >= _MAX_DESIGN_ENTRIES:
            break
        if total >= _MAX_DESIGN_TEXT_CHARS:
            break
    return lines


def _design_json(data: bytes) -> object:
    """设计稿 JSON 成员 → 对象，坏了回 None。"""
    try:
        return bounded_json_loads(data.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        return None


def _sketch_walk(design: _DesignText, root: object, budget: list[int]) -> None:
    """Sketch 页面图层树 → 文字（迭代前序）。

    page/artboard/symbolMaster 名作小节行，
    text 图层的 attributedString.string 与
    symbolInstance 的文字覆盖（overrideName
    带 string、value 是字符串）作正文；隐藏
    图层整棵跳过，图层名本身不进正文。
    """
    stack = [root]
    while stack:
        if budget[0] <= 0:
            return
        budget[0] -= 1
        node = stack.pop()
        if not isinstance(node, dict):
            continue
        if node.get("isVisible") is False:
            continue
        kind = node.get("_class")
        if kind in ("page", "artboard", "symbolMaster"):
            design.add_heading(node.get("name"))
        attributed = node.get("attributedString")
        if isinstance(attributed, dict):
            design.add_text(attributed.get("string"))
        overrides = node.get("overrides")
        if isinstance(overrides, list):
            for override in overrides:
                if not isinstance(override, dict):
                    continue
                name = override.get("overrideName")
                if isinstance(name, str) and "string" in name.lower():
                    design.add_text(override.get("value"))
        layers = node.get("layers")
        if isinstance(layers, list):
            stack.extend(reversed(layers))


def _sketch_design(bundle: zipfile.ZipFile) -> _DesignText:
    """Sketch 包 → 文字（document.json 页面序）。

    页面序按 document.json 的 pages 引用，
    缺失/损坏时回落 pages/*.json 自然序；
    images/previews 等成员从不读。
    """
    design = _DesignText()
    budget = _MAX_ZIP_TOTAL_BYTES
    names: list[str] = []
    document_data = _epub_member_bytes(bundle, "document.json", budget)
    if document_data is not None:
        budget -= len(document_data)
        document = _design_json(document_data)
        if isinstance(document, dict):
            pages = document.get("pages")
            if isinstance(pages, list):
                for page in pages:
                    if isinstance(page, dict):
                        ref = page.get("_ref")
                        if isinstance(ref, str) and ref:
                            names.append(ref + ".json")
    if not names:
        names = sorted(
            (
                _zip_member_name(info)
                for info in bundle.infolist()
                if _zip_member_name(info).startswith("pages/")
                and _zip_member_name(info).lower().endswith(".json")
            ),
            key=natural_sort_key,
        )
    scan = [_MAX_DESIGN_SCAN]
    for name in names:
        if budget <= 0:
            break
        data = _epub_member_bytes(bundle, name, budget)
        if data is None:
            continue
        budget -= len(data)
        _sketch_walk(design, _design_json(data), scan)
    return design


def _xd_walk(design: _DesignText, root: object, budget: list[int]) -> None:
    """XD graphicContent 节点树 → 文字。

    artboard 名作小节行，text 节点的
    text.rawText 作正文；隐藏节点整棵跳
    过，节点名/样式/坐标不进正文。
    """
    stack = [root]
    while stack:
        if budget[0] <= 0:
            return
        budget[0] -= 1
        node = stack.pop()
        if not isinstance(node, dict):
            continue
        if node.get("visible") is False:
            continue
        if node.get("type") == "artboard":
            design.add_heading(node.get("name"))
        text = node.get("text")
        if isinstance(text, dict):
            design.add_text(text.get("rawText"))
        elif isinstance(text, str) and node.get("type") == "text":
            design.add_text(text)
        children = node.get("children")
        if isinstance(children, list):
            stack.extend(reversed(children))


def _xd_design(bundle: zipfile.ZipFile) -> _DesignText:
    """XD 包 → 文字（画板序 + 组件库殿后）。

    artwork/*/graphics/graphicContent.agc
    按自然序，resources 的组件库同口径殿
    后（去重合并）；图片/交互成员从不读。
    """
    design = _DesignText()
    budget = _MAX_ZIP_TOTAL_BYTES
    members = sorted(
        (
            _zip_member_name(info)
            for info in bundle.infolist()
            if _zip_member_name(info).lower().endswith("/graphiccontent.agc")
        ),
        key=lambda name: (name.startswith("resources/"), natural_sort_key(name)),
    )
    scan = [_MAX_DESIGN_SCAN]
    for name in members:
        if budget <= 0:
            break
        data = _epub_member_bytes(bundle, name, budget)
        if data is None:
            continue
        budget -= len(data)
        _xd_walk(design, _design_json(data), scan)
    return design


def _bmml_design(data: bytes) -> _DesignText:
    """Balsamiq .bmml 线框图 → 控件文字。

    controlProperties 的 text/label 作正
    文；Balsamiq 把换行等写成 %0A 形百分号
    编码，命中才解（字面 % 不动）。带
    DOCTYPE 拒绝（防实体膨胀，同办公口径）。
    """
    design = _DesignText()
    if b"<!DOCTYPE" in data[:4096]:
        return design
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        return design
    scanned = 0
    for element in root.iter():
        scanned += 1
        if scanned > _MAX_DESIGN_SCAN:
            break
        if _local_tag(element.tag) not in ("text", "label"):
            continue
        value = "".join(element.itertext())
        if re.search(r"%0[0-9A-Fa-f]|%20", value):
            value = unquote(value)
        design.add_text(value)
    return design


def _design_lines(document: Path) -> list[str]:
    """一份设计稿 → 界面文字行（坏文件回空）。"""
    suffix = document.suffix.lower()
    if suffix == ".bmml":
        try:
            data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
        except OSError:
            return []
        return _bmml_design(data).body()
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        return []
    with bundle:
        if suffix == ".sketch":
            return _sketch_design(bundle).body()
        if suffix == ".xd":
            return _xd_design(bundle).body()
    return []


def _expand_design(document: Path) -> list[tuple[str, str]]:
    """展开设计稿界面文字 → [(text, URL)]。

    与模型同缓存口径（ADR-923）：页面/画
    板名与界面文字抽成单个纯文本 .txt 进
    typetype-import-design 缓存；图层名/
    样式/图片数据从不读入。坏文件/只有小
    节行回 []，调用方按空包承接。只读本
    地文件。
    """
    if document.suffix.lower() not in DESIGN_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-design")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "设计稿", _design_lines(document))


# ---- 白板文字展开（ADR-924） ----

# entered 是同步判定：.canvas/.tldr 都是
# JSON 容器整读封顶 64MiB，只抽人写在白
# 板上的文字（Canvas 文本节点与连线标
# 签、tldraw 形状 text/richText），分组/
# 页面/画框名作小节行；文件/链接节点指
# 向的路径与 URL、图片资产数据、坐标/
# 样式从不进正文，软件自动名不作小节
# 行；只有小节行、没有白板文字时不冒
# 充。普通 JSON 改扩展名不冒充：.canvas
# 只认带 nodes 列表的根、.tldr 只认带
# records 列表或 store 记录表的根。
_MAX_BOARD_SCAN = 1_000_000

# 软件自动生成的分组/画框名不是内容（同
# 设计稿页面名口径）：命中即跳过小节行。
_BOARD_GENERIC_NAME = re.compile(r"(?i)^(group|frame|分组|画框)[\s\-–—]*\d*$")


def _board_heading(board: _DesignText, name: object) -> None:
    """白板小节行（自动名跳过，同设计稿）。"""
    if isinstance(name, str) and _BOARD_GENERIC_NAME.match(name.strip()):
        return
    board.add_heading(name)


def _canvas_board(root: object) -> _DesignText:
    """Obsidian Canvas → 文字（节点文件序）。

    text 节点的 markdown 原文作正文（同
    .md 直拖口径不剥标记）、group 节点
    label 作小节行、连线 label 殿后作正
    文；file/link 节点的路径与 URL 不是
    白板上写的字，不进正文。
    """
    board = _DesignText()
    if not isinstance(root, dict):
        return board
    nodes = root.get("nodes")
    if not isinstance(nodes, list):
        return board
    scanned = 0
    for node in nodes:
        scanned += 1
        if scanned > _MAX_BOARD_SCAN:
            break
        if not isinstance(node, dict):
            continue
        kind = node.get("type")
        if kind == "text":
            board.add_text(node.get("text"))
        elif kind == "group":
            _board_heading(board, node.get("label"))
    edges = root.get("edges")
    if isinstance(edges, list):
        for edge in edges:
            scanned += 1
            if scanned > _MAX_BOARD_SCAN:
                break
            if isinstance(edge, dict):
                board.add_text(edge.get("label"))
    return board


def _rich_text_lines(node: object, budget: list[int]) -> list[str]:
    """tldraw richText（ProseMirror 文档）→ 行。

    段落/标题等块级节点各成一行、hardBreak
    断行、text 节点拼进当前行；标记与属性
    不进正文。迭代走、预算封顶防深嵌套。
    """
    lines: list[str] = []
    current: list[str] = []

    def flush() -> None:
        text = "".join(current).strip()
        current.clear()
        if text:
            lines.append(text)

    stack: list[object] = [node]
    while stack:
        if budget[0] <= 0:
            break
        budget[0] -= 1
        item = stack.pop()
        if item is None:  # 块级节点收尾标记
            flush()
            continue
        if not isinstance(item, dict):
            continue
        kind = item.get("type")
        if kind == "text":
            value = item.get("text")
            if isinstance(value, str):
                current.append(value)
            continue
        if kind == "hardBreak":
            flush()
            continue
        content = item.get("content")
        if isinstance(content, list):
            if kind in ("paragraph", "heading", "blockquote", "listItem"):
                stack.append(None)
            stack.extend(reversed(content))
    flush()
    return lines


def _tldraw_shape_text(board: _DesignText, shape: dict, budget: list[int]) -> None:
    """一个 tldraw 形状 → 文字（画框名作小节行）。

    frame 形状 props.name 作小节行；其余形
    状 props.text（旧形）或 props.richText
    （新形）作正文。图片/视频形状无文字属
    性自然不进，资产数据从不读。
    """
    props = shape.get("props")
    if not isinstance(props, dict):
        return
    if shape.get("type") == "frame":
        _board_heading(board, props.get("name"))
        return
    text = props.get("text")
    if isinstance(text, str) and text.strip():
        board.add_text(text)
        return
    rich = props.get("richText")
    if isinstance(rich, dict):
        for line in _rich_text_lines(rich, budget):
            board.add_text(line)


def _tldraw_board(root: object) -> _DesignText:
    """tldraw .tldr → 文字（页面序分组形状）。

    只认 records 列表（.tldr 文件形）或
    store 记录表（快照形）两根；page 记录
    名作小节行、其下形状（parentId 指向该
    页或页内画框）按记录序进，无页归属的
    形状殿后。asset/instance 等非形状记录
    不进。
    """
    board = _DesignText()
    if not isinstance(root, dict):
        return board
    records = root.get("records")
    if not isinstance(records, list):
        store = root.get("store")
        if isinstance(store, dict):
            records = list(store.values())
        else:
            return board
    pages: list[dict] = []
    shapes: list[dict] = []
    for record in records[:_MAX_BOARD_SCAN]:
        if not isinstance(record, dict):
            continue
        if record.get("typeName") == "page":
            pages.append(record)
        elif record.get("typeName") == "shape":
            shapes.append(record)
    budget = [_MAX_BOARD_SCAN]
    placed: set[int] = set()
    for page in pages:
        board.add_heading(page.get("name"))
        page_id = page.get("id")
        # 页内画框里的形状 parentId 指向画框，
        # 先收本页直属与画框 id，再按记录序进。
        frame_ids = {
            shape.get("id")
            for shape in shapes
            if shape.get("parentId") == page_id and shape.get("type") == "frame"
        }
        for index, shape in enumerate(shapes):
            if index in placed:
                continue
            if shape.get("parentId") == page_id or shape.get("parentId") in frame_ids:
                placed.add(index)
                _tldraw_shape_text(board, shape, budget)
    for index, shape in enumerate(shapes):
        if index not in placed:
            _tldraw_shape_text(board, shape, budget)
    return board


def _board_lines(document: Path) -> list[str]:
    """一份白板 → 文字行（坏文件回空）。"""
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    try:
        root = bounded_json_loads(decode_local_text(data))
    except ValueError:
        return []
    suffix = document.suffix.lower()
    if suffix == ".canvas":
        return _canvas_board(root).body()
    if suffix == ".tldr":
        return _tldraw_board(root).body()
    return []


def _expand_board(document: Path) -> list[tuple[str, str]]:
    """展开白板文字 → [(text, URL)]。

    与设计稿同缓存口径（ADR-924）：分组/
    页面/画框名与白板文字抽成单个纯文本
    .txt 进 typetype-import-board 缓存；
    路径/URL/资产数据从不读入。坏文件/只
    有小节行回 []，调用方按空包承接。只
    读本地文件。
    """
    if document.suffix.lower() not in BOARD_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-board")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "白板", _board_lines(document))


# ---- 数据库文字展开（ADR-925） ----

# entered 是同步判定：只读不可变连接
# （mode=ro&immutable=1，不写源文件、
# 不建 -shm/-wal、不读 WAL 侧车，主文
# 件即全部口径）逐表扫文本单元格，表
# 数/列数/扫描行数/单格字数与抽出文
# 字（同设计稿 1600 万/10 万条）全封
# 顶，VM 步数封顶防恶意构造库拖死判
# 定。只抽 typeof='text' 的单元格，
# 二进制/数值/空值不进；sqlite_ 内部
# 表、虚拟表（全文索引）与其影子表不
# 进（影子表装分词碎片、与原文重复）；
# 口令/令牌/密钥类敏感表名列名整列跳
# 过（库里常混凭据，导入跟打素材不该
# 把它带出来）；纯 URL/纯 UUID 单元格
# 不是人写的句子，不进。表名作小节
# 行，无文本单元格的表不留小节行，只
# 有表名不冒充；文件头魔数不对（普通
# 文件改后缀、加密库）回空。
_MAX_DATABASE_TABLES = 1000
_MAX_DATABASE_COLUMNS = 256
_MAX_DATABASE_ROWS = 1_000_000
_MAX_DATABASE_CELL_CHARS = 1_000_000
_DATABASE_SENSITIVE_SUBSTRINGS = (
    "password",
    "passwd",
    "token",
    "secret",
    "credential",
    "api_key",
    "apikey",
    "private_key",
    "privatekey",
    "access_key",
    "密码",
    "令牌",
    "密钥",
    "凭证",
)
_DATABASE_SENSITIVE_PARTS = frozenset(
    {"pwd", "hash", "salt", "session", "cookie", "checksum", "digest", "signature"}
)
_DATABASE_UUID_RE = re.compile(
    r"(?i)^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
_DATABASE_URL_RE = re.compile(r"(?i)^(https?|ftp)://\S+$")
_DATABASE_FTS_SHADOW_SUFFIXES = (
    "_data",
    "_idx",
    "_content",
    "_docsize",
    "_config",
    "_segments",
    "_segdir",
    "_stat",
)


def _database_sensitive_name(name: str) -> bool:
    """表名/列名是否口令令牌类敏感名。"""
    lowered = name.lower()
    if any(part in lowered for part in _DATABASE_SENSITIVE_SUBSTRINGS):
        return True
    parts = re.split(r"[^0-9a-z]+", lowered)
    return any(part in _DATABASE_SENSITIVE_PARTS for part in parts)


def _database_quote(name: str) -> str:
    """SQLite 标识符引用（双引号转义）。"""
    return '"' + name.replace('"', '""') + '"'


def _database_table_lines(
    connection: sqlite3.Connection,
    table: str,
    row_budget: list[int],
) -> list[str]:
    """一张表 → 文本单元格行（无文字回空）。

    列取 table_xinfo 的可见列（隐藏列与
    敏感列跳过），单元格在 SQL 侧以
    typeof 守卫 + substr 封顶，只把文本
    值带进 Python；行扫描吃全局预算。
    坏表（视图引用失效、文本编码损坏）
    只丢本表已扫部分之后的行，不拖垮
    整库。
    """
    try:
        columns = connection.execute(
            f"PRAGMA table_xinfo({_database_quote(table)})"
        ).fetchall()
    except sqlite3.Error:
        return []
    names = [
        row[1]
        for row in columns
        if isinstance(row[1], str)
        and row[1]
        and (len(row) < 7 or not row[6])
        and not _database_sensitive_name(row[1])
    ][:_MAX_DATABASE_COLUMNS]
    if not names or row_budget[0] <= 0:
        return []
    select = ", ".join(
        f"CASE WHEN typeof({_database_quote(name)}) = 'text' "
        f"THEN substr({_database_quote(name)}, 1, ?) END"
        for name in names
    )
    collector = _DesignText()
    try:
        cursor = connection.execute(
            f"SELECT {select} FROM {_database_quote(table)} LIMIT ?",
            (*([_MAX_DATABASE_CELL_CHARS] * len(names)), row_budget[0]),
        )
        for row in cursor:
            row_budget[0] -= 1
            for value in row:
                if not isinstance(value, str):
                    continue
                stripped = value.strip()
                if not stripped:
                    continue
                if _DATABASE_URL_RE.match(stripped):
                    continue
                if _DATABASE_UUID_RE.match(stripped):
                    continue
                collector.add_text(value)
            if len(collector.lines) >= _MAX_DESIGN_ENTRIES:
                break
            if collector.total >= _MAX_DESIGN_TEXT_CHARS:
                break
    except (sqlite3.Error, UnicodeDecodeError):
        pass
    return collector.body()


def _database_lines(document: Path) -> list[str]:
    """一份数据库 → 表名与文本单元格行。

    文件头魔数先守卫；只读不可变连接，
    表/视图按创建序，内部表、虚拟表与
    其影子表、敏感表跳过。坏库回空。
    """
    try:
        with open_regular_file(document, "rb") as source:
            header = source.read(16)
    except (OSError, ValueError):
        return []
    if header != b"SQLite format 3\x00":
        return []
    try:
        ensure_regular_file(document)
    except (OSError, ValueError):
        return []
    uri = (
        "file:"
        + quote(document.resolve().as_posix(), safe="/:")
        + "?mode=ro&immutable=1"
    )
    try:
        connection = sqlite3.connect(uri, uri=True)
    except sqlite3.Error:
        return []
    steps = [0]

    def _progress() -> int:
        steps[0] += 1
        return 1 if steps[0] > 100_000 else 0

    connection.set_progress_handler(_progress, 1000)
    database = _DesignText()
    try:
        connection.execute("PRAGMA query_only = ON")
        try:
            objects = connection.execute(
                "SELECT type, name, sql FROM sqlite_master "
                "WHERE type IN ('table', 'view') ORDER BY rowid LIMIT ?",
                (_MAX_DATABASE_TABLES,),
            ).fetchall()
        except sqlite3.Error:
            return []
        virtual = {
            name
            for _kind, name, sql in objects
            if isinstance(name, str)
            and isinstance(sql, str)
            and sql.lstrip().upper().startswith("CREATE VIRTUAL TABLE")
        }
        row_budget = [_MAX_DATABASE_ROWS]
        for _kind, name, _sql in objects:
            if row_budget[0] <= 0:
                break
            if not isinstance(name, str) or not name:
                continue
            if name.lower().startswith("sqlite_") or name in virtual:
                continue
            if any(
                name.startswith(f"{table}{suffix}")
                for table in virtual
                for suffix in _DATABASE_FTS_SHADOW_SUFFIXES
            ):
                continue
            if _database_sensitive_name(name):
                continue
            lines = _database_table_lines(connection, name, row_budget)
            fresh = [line for line in lines if line not in database.seen]
            if not fresh:
                continue
            database.add_heading(name)
            for line in fresh:
                database.add_text(line)
            if len(database.lines) >= _MAX_DESIGN_ENTRIES:
                break
            if database.total >= _MAX_DESIGN_TEXT_CHARS:
                break
    finally:
        connection.close()
    return database.body()


def _expand_database(document: Path) -> list[tuple[str, str]]:
    """展开数据库文字 → [(text, URL)]。

    与白板同缓存口径（ADR-925）：表名
    与文本单元格抽成单个纯文本 .txt 进
    typetype-import-database 缓存；二进
    制/数值/敏感列从不进正文。坏文件/
    只有表名回 []，调用方按空包承接。
    只读本地文件，不写源库。
    """
    if document.suffix.lower() not in DATABASE_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-database")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "数据库", _database_lines(document))


# ---- 结构化数据文字展开（ADR-926） ----

# entered 是同步判定：整读 64MiB 封顶，
# 节点/行扫描 100 万、抽出文字（同设计
# 稿 1600 万/10 万条）全封顶。只抽人写
# 的字符串值：键名/标签名本身不进正文
# （INI 节名作小节行除外），数值/布尔/
# 空值不进；口令/令牌类敏感键（同数据
# 库口径）与 id/role/url 等元数据键整棵
# 跳过——结构化文件常混凭据与机器字段，
# 导入跟打素材不该把它们带出来（author
# 不误伤）；纯 URL/纯 UUID 值不是人写的
# 句子，不进。XML 带 ENTITY 声明整份拒
# 绝（防实体膨胀，同 FB2 口径），script/
# style 子树不进；YAML 只认标量值与块标
# 量（锚点/别名/标签不展开），INI 只认
# 节内键值。坏行/坏节只丢本行本节，只有
# 键名/节名没有字符串值时回空不冒充。
_MAX_STRUCTURED_SCAN = 1_000_000
_STRUCTURED_XML_ATTRS = frozenset(
    {
        "title",
        "name",
        "description",
        "label",
        "alt",
        "summary",
        "caption",
        "placeholder",
    }
)
_STRUCTURED_SKIP_TAGS = frozenset({"script", "style"})
_STRUCTURED_META_KEYS = frozenset(
    {
        "id",
        "uuid",
        "guid",
        "role",
        "type",
        "kind",
        "model",
        "url",
        "href",
        "src",
        "path",
        "file",
        "filename",
        "created_at",
        "updated_at",
        "timestamp",
        "date",
        "time",
        "lang",
        "language",
        "format",
        "version",
        "status",
        "state",
    }
)
_STRUCTURED_EXTRA_SENSITIVE_PARTS = frozenset(
    {"auth", "authorization", "bearer", "jwt", "otp"}
)
_STRUCTURED_PLAIN_NON_TEXT = re.compile(
    r"(?i)^(true|false|null|~|yes|no|on|off|"
    r"[-+]?(\d[\d_]*(\.\d*)?|\.\d+)([eE][-+]?\d+)?|"
    r"0x[0-9a-f_]+|\d{4}-\d{2}-\d{2}([ t].*)?)$"
)
_STRUCTURED_YAML_KEY = re.compile(r"^(.{1,64}?):(?:\s+(.*))?$")
_STRUCTURED_BLOCK_SCALAR = re.compile(r"^[|>][+-]?\d*\s*(#.*)?$")
_STRUCTURED_INI_SECTION = re.compile(r"^\[(.+)\]\s*$")
_STRUCTURED_INI_PAIR = re.compile(r"^([^=:]+)[=:](.*)$")


def _structured_skip_key(name: str) -> bool:
    """键名是否敏感/元数据键（整棵跳过）。"""
    lowered = name.strip().lower()
    if lowered in _STRUCTURED_META_KEYS:
        return True
    if _database_sensitive_name(name):
        return True
    parts = re.split(r"[^0-9a-z]+", lowered)
    return any(part in _STRUCTURED_EXTRA_SENSITIVE_PARTS for part in parts)


def _structured_add(collector: _DesignText, value: object) -> None:
    """一个字符串值 → 正文（纯 URL/UUID 不进）。"""
    if not isinstance(value, str):
        return
    stripped = value.strip()
    if not stripped:
        return
    if _DATABASE_URL_RE.match(stripped):
        return
    if _DATABASE_UUID_RE.match(stripped):
        return
    collector.add_text(value)


def _structured_walk(collector: _DesignText, root: object, budget: list[int]) -> None:
    """JSON/TOML 值树 → 字符串值（迭代前序）。

    字典按文档序，敏感/元数据键整棵跳过；
    列表逐项；字符串作正文，数值/布尔/空
    值不进。预算封顶防深嵌套拖死判定。
    """
    stack: list[object] = [root]
    while stack:
        if budget[0] <= 0:
            return
        budget[0] -= 1
        node = stack.pop()
        if isinstance(node, dict):
            values = [
                value
                for key, value in node.items()
                if not (isinstance(key, str) and _structured_skip_key(key))
            ]
            stack.extend(reversed(values))
        elif isinstance(node, (list, tuple)):
            stack.extend(reversed(node))
        elif isinstance(node, str):
            _structured_add(collector, node)


def _structured_xml_lines(data: bytes) -> list[str]:
    """一份 XML → 元素文字与说明属性行。

    带 ENTITY 声明整份拒绝；编码声明解析
    器不认识（如 gbk）时回落本地文本解码
    单点。script/style 与敏感/元数据标签
    子树不进（其尾文本属父级，照进），属
    性只认 title/name/description 等说明
    类，id/href/class 等机器属性不进。
    """
    if b"<!ENTITY" in data:
        return []
    try:
        root = ElementTree.fromstring(data)
    except (ElementTree.ParseError, ValueError):
        try:
            text = decode_local_text(data)
        except (UnicodeDecodeError, ValueError):
            return []
        text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text, count=1)
        try:
            root = ElementTree.fromstring(text.encode("utf-8"))
        except (ElementTree.ParseError, ValueError):
            return []
    collector = _DesignText()
    budget = [_MAX_STRUCTURED_SCAN]
    # (元素, 是否只处理尾文本)：迭代前序，
    # 深嵌套不靠递归。
    stack: list[tuple[ElementTree.Element, bool]] = [(root, False)]
    while stack:
        if budget[0] <= 0:
            break
        budget[0] -= 1
        node, tail_only = stack.pop()
        if tail_only:
            _structured_add(collector, node.tail)
            continue
        tag = node.tag.rsplit("}", 1)[-1].lower() if isinstance(node.tag, str) else ""
        stack.append((node, True))
        if tag in _STRUCTURED_SKIP_TAGS or _structured_skip_key(tag):
            continue
        for attr, value in node.attrib.items():
            local = attr.rsplit("}", 1)[-1].lower()
            if local in _STRUCTURED_XML_ATTRS and not _structured_skip_key(local):
                _structured_add(collector, value)
        _structured_add(collector, node.text)
        stack.extend((child, False) for child in reversed(list(node)))
    return collector.body()


def _structured_jsonl_lines(text: str) -> list[str]:
    """一份 JSONL/NDJSON → 每行字符串值行。

    逐行有界 JSON 解析，坏行只丢本行；行
    本身是字符串、或对象/数组里的字符串
    值作正文，敏感/元数据键整棵跳过。
    """
    collector = _DesignText()
    budget = [_MAX_STRUCTURED_SCAN]
    for raw in text.splitlines()[:_MAX_STRUCTURED_SCAN]:
        stripped = raw.strip()
        if not stripped:
            continue
        try:
            value = bounded_json_loads(stripped)
        except ValueError:
            continue
        _structured_walk(collector, value, budget)
        if budget[0] <= 0:
            break
    return collector.body()


def _structured_toml_lines(text: str) -> list[str]:
    """一份 TOML → 字符串值行（stdlib tomllib）。

    表名/键名不进正文，字符串值按文档序
    进，敏感/元数据键整棵跳过；解析失败
    回空（不猜半份）。
    """
    try:
        root = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError):
        return []
    collector = _DesignText()
    _structured_walk(collector, root, [_MAX_STRUCTURED_SCAN])
    return collector.body()


def _structured_yaml_unquote(value: str) -> str:
    """YAML 引号标量 → 原文（坏引号原样去壳）。"""
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        try:
            parsed = bounded_json_loads(value)
        except ValueError:
            parsed = None
        if isinstance(parsed, str):
            return parsed
        return value[1:-1]
    if len(value) >= 2 and value[0] == "'" and value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


def _structured_yaml_value(collector: _DesignText, value: str) -> None:
    """一个 YAML 标量/流式值 → 正文。

    锚点/标签前缀剥掉（别名不展开）；引号
    标量还原；流式列表/映射逐项取标量；
    纯标量去行尾注释，数值/布尔/空值/日
    期形不进。
    """
    cleaned = value.strip()
    while cleaned.startswith(("&", "!")):
        _token, _sep, rest = cleaned.partition(" ")
        if not rest:
            return
        cleaned = rest.strip()
    if not cleaned or cleaned.startswith("*"):
        return
    if cleaned[0] in "\"'":
        _structured_add(collector, _structured_yaml_unquote(cleaned))
        return
    if cleaned[0] in "[{" and cleaned[-1] in "]}":
        inner = cleaned[1:-1].strip()
        if not inner:
            return
        for part in inner.split(","):
            item = part.strip()
            if cleaned[0] == "{":
                key, sep, item_value = item.partition(":")
                if sep:
                    if _structured_skip_key(_structured_yaml_unquote(key.strip())):
                        continue
                    item = item_value.strip()
            _structured_yaml_value(collector, item)
        return
    plain = cleaned.split(" #", 1)[0].strip()
    if not plain or _STRUCTURED_PLAIN_NON_TEXT.match(plain):
        return
    _structured_add(collector, plain)


def _structured_yaml_lines(text: str) -> list[str]:
    """一份 YAML → 标量值行（手写有界解析）。

    只认键值标量、列表标量与块标量（|/>，
    折叠/保留同按行进）；键名不进正文，敏
    感/元数据键连同其嵌套块整棵跳过；注
    释、文档标记、锚点/别名不进。锚点引
    用展开、复杂键、合并键不在口径内。
    """
    collector = _DesignText()
    skip_indent: int | None = None
    block_indent: int | None = None
    block_lines: list[str] = []

    def flush_block() -> None:
        if block_lines:
            _structured_add(collector, "\n".join(block_lines))
            block_lines.clear()

    for raw in text.splitlines()[:_MAX_STRUCTURED_SCAN]:
        stripped = raw.strip()
        indent = len(raw) - len(raw.lstrip(" "))
        if block_indent is not None:
            if not stripped:
                continue
            if indent > block_indent:
                block_lines.append(stripped)
                continue
            flush_block()
            block_indent = None
        if not stripped or stripped.startswith("#"):
            continue
        if stripped in ("---", "..."):
            continue
        if skip_indent is not None:
            if indent > skip_indent:
                continue
            skip_indent = None
        content = stripped
        if content.startswith("- "):
            content = content[2:].strip()
        elif content == "-":
            continue
        match = _STRUCTURED_YAML_KEY.match(content)
        key = match.group(1).strip() if match else ""
        if (
            match
            and key.lower() not in ("http", "https", "ftp")
            and not any(mark in key for mark in "。！？；")
        ):
            value = (match.group(2) or "").strip()
            if _structured_skip_key(_structured_yaml_unquote(key)):
                if not value or _STRUCTURED_BLOCK_SCALAR.match(value):
                    skip_indent = indent
                continue
            if _STRUCTURED_BLOCK_SCALAR.match(value):
                block_indent = indent
                continue
            if value:
                _structured_yaml_value(collector, value)
            continue
        _structured_yaml_value(collector, content)
    flush_block()
    return collector.body()


def _structured_ini_lines(text: str) -> list[str]:
    """一份 INI/CFG → 节名小节行与键值行。

    节名作小节行（整节无新文不留孤立小节
    行，同数据库口径）；键名不进正文，敏
    感/元数据键与敏感节整节跳过；注释行
    不进，缩进续行接上一值，数值/布尔形
    值不进。
    """
    collector = _DesignText()
    section: str | None = None
    section_sensitive = False
    buffer = _DesignText()
    previous_accepted = False

    def flush_section() -> None:
        fresh = [line for line in buffer.lines if line not in collector.seen]
        if fresh:
            if section:
                collector.add_heading(section)
            for line in fresh:
                collector.add_text(line)

    for raw in text.splitlines()[:_MAX_STRUCTURED_SCAN]:
        stripped = raw.strip()
        if not stripped or stripped.startswith((";", "#")):
            previous_accepted = False
            continue
        section_match = _STRUCTURED_INI_SECTION.match(stripped)
        if section_match:
            flush_section()
            section = section_match.group(1).strip()
            section_sensitive = _structured_skip_key(section)
            buffer = _DesignText()
            previous_accepted = False
            continue
        pair = _STRUCTURED_INI_PAIR.match(stripped)
        if pair and not raw[:1].isspace():
            key = pair.group(1).strip()
            value = pair.group(2).strip()
            previous_accepted = False
            if section_sensitive or _structured_skip_key(key):
                continue
            value = _structured_yaml_unquote(value)
            if not value or _STRUCTURED_PLAIN_NON_TEXT.match(value):
                continue
            before = len(buffer.lines)
            _structured_add(buffer, value)
            previous_accepted = len(buffer.lines) > before
            continue
        if raw[:1].isspace() and previous_accepted and not section_sensitive:
            _structured_add(buffer, stripped)
            continue
        previous_accepted = False
    flush_section()
    return collector.body()


def _structured_lines(document: Path) -> list[str]:
    """一份结构化数据 → 文字行（坏文件回空）。"""
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    suffix = document.suffix.lower()
    if suffix == ".xml":
        return _structured_xml_lines(data)
    try:
        text = decode_local_text(data)
    except (UnicodeDecodeError, ValueError):
        return []
    if suffix in (".jsonl", ".ndjson"):
        return _structured_jsonl_lines(text)
    if suffix == ".toml":
        return _structured_toml_lines(text)
    if suffix in (".yaml", ".yml"):
        return _structured_yaml_lines(text)
    if suffix in (".ini", ".cfg"):
        return _structured_ini_lines(text)
    return []


def _expand_structured(document: Path) -> list[tuple[str, str]]:
    """展开结构化数据文字 → [(text, URL)]。

    与数据库同缓存口径（ADR-926）：字符串
    值抽成单个纯文本 .txt 进
    typetype-import-structured 缓存；键
    名/数值/敏感与元数据字段从不进正文。
    坏文件/只有键名回 []，调用方按空包承
    接。只读本地文件。
    """
    if document.suffix.lower() not in STRUCTURED_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-structured")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(
        document, cache, "结构化数据", _structured_lines(document)
    )


# ---- 平台条目文字展开（ADR-927） ----

# entered 是同步判定：整读 64MiB 封顶，
# 行扫描 100 万、抽出文字（同设计稿
# 1600 万/10 万条）全封顶。各平台把人
# 写的名称/说明/文案装在自家条目容器
# 里：.plist 是 Apple 属性表（XML/二进
# 制两形）、.properties 是 Java 资源
# 表、.desktop/.directory 是 freedesktop
# 条目、.reg 是 Windows 注册表导出、
# .inf 是 Windows 安装信息、.service 是
# systemd 单元。只抽人写的字符串值：
# 键名/节名/注册表路径不进正文，数值/
# 布尔/二进制数据（dword/hex/data 形）
# 不进；口令/令牌类敏感键与 id/url 等
# 元数据键整棵跳过（同结构化数据口径，
# 点分键逐段判），纯 URL/UUID 值不进。
# .desktop 只认 Name/GenericName/
# Comment/Keywords（含本地化变体），
# Exec/Icon/Categories 等机器键不进；
# .service 只认 Description；.inf 只
# 认 [Strings] 节的字符串表（其余节多
# 是文件名与注册表路径），%变量% 占位
# 剥掉；.reg 须有注册表导出文件头，
# 删除键/删除值/dword/hex 不进，敏感
# 路径整节跳过。坏行只丢本行，只有键
# 名没有字符串值时回空不冒充。只读本
# 地文件、不联网（零服务器铁律）。
_PLATFORM_DESKTOP_KEYS = frozenset({"name", "genericname", "comment", "keywords"})
_PLATFORM_REG_SECTION = re.compile(r"^\[(-?)(.+)\]\s*$")
_PLATFORM_REG_VALUE = re.compile(r'^("(?:\\.|[^"\\])*"|@)\s*=\s*(.*)$')
_PLATFORM_INF_PLACEHOLDER = re.compile(r"%[A-Za-z0-9_.-]+%")


def _platform_skip_key(name: str) -> bool:
    """键名是否敏感/元数据键（点分逐段判）。"""
    if _structured_skip_key(name):
        return True
    parts = re.split(r"[^0-9a-z]+", name.strip().lower())
    return any(
        part in _STRUCTURED_META_KEYS or part in _STRUCTURED_EXTRA_SENSITIVE_PARTS
        for part in parts
        if part
    )


def _platform_add(collector: _DesignText, value: str) -> None:
    """一个平台条目字符串值 → 正文。

    数值/布尔/日期形不进（同结构化数据
    口径），纯 URL/UUID 由 _structured_add
    拦下。
    """
    stripped = value.strip()
    if not stripped or _STRUCTURED_PLAIN_NON_TEXT.match(stripped):
        return
    _structured_add(collector, value)


def _platform_plist_lines(data: bytes) -> list[str]:
    """一份 .plist → 字符串值行（XML/二进制）。

    stdlib plistlib 两形同认；XML 形带
    ENTITY 声明整份拒绝（防实体膨胀，
    同结构化数据口径）。字典按文档序，
    敏感/元数据键整棵跳过；data/日期/
    数值/布尔不进（值树遍历同结构化数
    据单点）。
    """
    if b"<!ENTITY" in data:
        return []
    try:
        root = plistlib.loads(data)
    except (
        plistlib.InvalidFileException,
        ValueError,
        OverflowError,
        RecursionError,
    ):
        return []
    collector = _DesignText()
    _structured_walk(collector, root, [_MAX_STRUCTURED_SCAN])
    return collector.body()


def _properties_unescape(value: str) -> str:
    """Java properties 转义 → 原文。

    认 \\uXXXX（多 u 形同认）、\\n/\\t/
    \\r/\\f 与任意 \\x 取 x 本身（\\=/
    \\:/\\#/\\! 与转义空格）；坏 \\u 序
    列原样保留，不猜。
    """
    out: list[str] = []
    index = 0
    while index < len(value):
        char = value[index]
        if char != "\\" or index + 1 >= len(value):
            out.append(char)
            index += 1
            continue
        nxt = value[index + 1]
        if nxt == "u":
            end = index + 1
            while end < len(value) and value[end] == "u":
                end += 1
            digits = value[end : end + 4]
            if len(digits) == 4 and all(
                digit in "0123456789abcdefABCDEF" for digit in digits
            ):
                out.append(chr(int(digits, 16)))
                index = end + 4
            else:
                out.append(value[index:end])
                index = end
            continue
        out.append({"n": "\n", "t": "\t", "r": "\r", "f": "\f"}.get(nxt, nxt))
        index += 2
    return "".join(out)


def _platform_properties_lines(text: str) -> list[str]:
    """一份 .properties → 值行（手写有界解析）。

    认 #/! 注释、=/: /空白分隔、奇数反
    斜杠续行与转义；键名不进正文，敏感/
    元数据键（点分逐段判）与数值/布尔值
    不进。无分隔符的行整行是键、值为空，
    不冒充。
    """
    collector = _DesignText()
    logical: list[str] = []
    pending = ""
    for raw in text.splitlines()[:_MAX_STRUCTURED_SCAN]:
        line = pending + raw.lstrip() if pending else raw
        trailing = len(line) - len(line.rstrip("\\"))
        if trailing % 2 == 1:
            pending = line[:-1]
            continue
        logical.append(line)
        pending = ""
    if pending:
        logical.append(pending)
    for line in logical:
        stripped = line.lstrip()
        if not stripped or stripped[0] in "#!":
            continue
        index = 0
        while index < len(stripped):
            char = stripped[index]
            if char == "\\":
                index += 2
                continue
            if char in "=:" or char.isspace():
                break
            index += 1
        key = _properties_unescape(stripped[:index])
        rest = stripped[index:].lstrip()
        if rest[:1] in ("=", ":"):
            rest = rest[1:].lstrip()
        if not rest or _platform_skip_key(key):
            continue
        _platform_add(collector, _properties_unescape(rest))
    return collector.body()


def _desktop_unescape(value: str) -> str:
    """freedesktop 条目值转义 → 原文。"""
    out: list[str] = []
    index = 0
    while index < len(value):
        char = value[index]
        if char == "\\" and index + 1 < len(value):
            nxt = value[index + 1]
            out.append({"s": " ", "n": "\n", "t": "\t", "r": "\r"}.get(nxt, nxt))
            index += 2
        else:
            out.append(char)
            index += 1
    return "".join(out)


def _platform_entry_lines(text: str, *, service: bool) -> list[str]:
    """一份 .desktop/.directory/.service → 文字行。

    .desktop/.directory 只认 Name/
    GenericName/Comment/Keywords（含
    Name[zh_CN] 本地化变体，Keywords
    分号逐词进），Exec/Icon/Categories/
    Type/URL 等机器键不进；.service 只
    认 Description。节名不进正文，注释
    行不进；名称类值不按数值形过滤
    （游戏名可以是 2048），纯 URL 仍拦。
    """
    collector = _DesignText()
    for raw in text.splitlines()[:_MAX_STRUCTURED_SCAN]:
        stripped = raw.strip()
        if not stripped or stripped.startswith(("#", ";", "[")):
            continue
        key, sep, value = stripped.partition("=")
        if not sep:
            continue
        base = key.strip().split("[", 1)[0].strip().lower()
        if service:
            if base != "description":
                continue
        elif base not in _PLATFORM_DESKTOP_KEYS:
            continue
        value = _desktop_unescape(value.strip())
        if base == "keywords":
            for word in value.split(";"):
                _structured_add(collector, word)
        else:
            _structured_add(collector, value)
    return collector.body()


def _reg_unquote(value: str) -> str | None:
    """注册表引号字符串 → 原文（坏引号回 None）。"""
    if len(value) < 2 or value[0] != '"':
        return None
    out: list[str] = []
    index = 1
    while index < len(value):
        char = value[index]
        if char == "\\" and index + 1 < len(value):
            out.append(value[index + 1])
            index += 2
        elif char == '"':
            return "".join(out)
        else:
            out.append(char)
            index += 1
    return None


def _platform_reg_lines(text: str) -> list[str]:
    """一份 .reg → 字符串值行（手写有界解析）。

    须有注册表导出文件头（Version 5.00
    或 REGEDIT4），无头不认（改后缀的普
    通文本不冒充）。只认 "名"="字符串"
    与 @ 默认值；dword/hex/hex(2) 等二
    进制形、删除键/删除值不进；敏感路
    径整节、敏感/元数据值名跳过；注册
    表路径本身不进正文。
    """
    lines = text.splitlines()[:_MAX_STRUCTURED_SCAN]
    header = next((line.strip() for line in lines if line.strip()), "")
    if not (
        header.startswith("Windows Registry Editor Version")
        or header.upper().startswith("REGEDIT4")
    ):
        return []
    collector = _DesignText()
    section_skip = False
    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith(";"):
            continue
        section = _PLATFORM_REG_SECTION.match(stripped)
        if section:
            path = section.group(2)
            section_skip = bool(section.group(1)) or any(
                _platform_skip_key(segment) for segment in path.split("\\")
            )
            continue
        if section_skip:
            continue
        match = _PLATFORM_REG_VALUE.match(stripped)
        if not match:
            continue
        name = match.group(1)
        if name != "@":
            name = _reg_unquote(name) or ""
            if _platform_skip_key(name):
                continue
        value = _reg_unquote(match.group(2).strip())
        if value is None:
            continue
        _platform_add(collector, value)
    return collector.body()


def _platform_inf_lines(text: str) -> list[str]:
    """一份 .inf → [Strings] 字符串表行。

    只认 [Strings] 与 [Strings.<语言>] 节
    （其余节多是文件名/注册表路径/设备
    ID）；认引号值（双引号转义）、行尾
    分号注释与反斜杠续行；%变量% 占位
    剥掉，剥完为空不进；敏感/元数据键
    与数值/布尔值不进。
    """
    collector = _DesignText()
    in_strings = False
    pending = ""
    for raw in text.splitlines()[:_MAX_STRUCTURED_SCAN]:
        line = pending + raw.strip() if pending else raw
        if line.rstrip().endswith("\\") and not line.rstrip().endswith("\\\\"):
            pending = line.rstrip()[:-1]
            continue
        pending = ""
        stripped = line.strip()
        if not stripped or stripped.startswith(";"):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1].strip().lower()
            in_strings = section == "strings" or section.startswith("strings.")
            continue
        if not in_strings:
            continue
        key, sep, value = stripped.partition("=")
        if not sep or _platform_skip_key(key.strip()):
            continue
        value = value.strip()
        if value.startswith('"'):
            end = 1
            chars: list[str] = []
            while end < len(value):
                if value[end] == '"':
                    if value[end + 1 : end + 2] == '"':
                        chars.append('"')
                        end += 2
                        continue
                    break
                chars.append(value[end])
                end += 1
            value = "".join(chars)
        else:
            value = value.split(";", 1)[0].strip()
        value = _PLATFORM_INF_PLACEHOLDER.sub("", value)
        value = " ".join(value.split())
        if value.startswith(("\\", "/")):
            # %SystemRoot%\\drivers 一类路径
            # 残片不是人写的句子，不进。
            continue
        _platform_add(collector, value)
    return collector.body()


def _platform_lines(document: Path) -> list[str]:
    """一份平台条目 → 文字行（坏文件回空）。"""
    try:
        data = read_bytes_limited(document, _MAX_ZIP_MEMBER_BYTES)
    except OSError:
        return []
    suffix = document.suffix.lower()
    if suffix == ".plist":
        return _platform_plist_lines(data)
    try:
        text = decode_local_text(data)
    except (UnicodeDecodeError, ValueError):
        return []
    if suffix == ".properties":
        return _platform_properties_lines(text)
    if suffix in (".desktop", ".directory"):
        return _platform_entry_lines(text, service=False)
    if suffix == ".service":
        return _platform_entry_lines(text, service=True)
    if suffix == ".reg":
        return _platform_reg_lines(text)
    if suffix == ".inf":
        return _platform_inf_lines(text)
    return []


def _expand_platform(document: Path) -> list[tuple[str, str]]:
    """展开平台条目文字 → [(text, URL)]。

    与结构化数据同缓存口径（ADR-927）：
    字符串值抽成单个纯文本 .txt 进
    typetype-import-platform 缓存；键
    名/路径/数值/敏感与元数据字段从不
    进正文。坏文件/只有键名回 []，调用
    方按空包承接。只读本地文件。
    """
    if document.suffix.lower() not in PLATFORM_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-platform")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "平台条目", _platform_lines(document))


# ---- MDict 词典展开（ADR-936） ----

# entered 是同步判定：只 seek 读头/索引/
# 块，词条、行、字数与解压扫描字节全封
# 顶（同设计稿 10 万条/1600 万字，解压扫
# 描同压缩包 64MiB），大词典只取前部词
# 条、不整读文件。只抽人写的词条与释义：
# 词典名/说明作卷首行（只有卷首没有词条
# 释义不冒充），词条序保真不去重（同电子
# 书章节口径），释义 HTML 复用网页抽取器
# （script/style/链接地址不进正文），
# @@@LINK 跳转条（释义只是指向另一词条）
# 与 StyleSheet 样式标记（`1` 一类）不进
# 正文。加密词典整份不认（不绕加密），
# LZO/加密块跳过该块（其余块照抽），
# v3.0 分块布局与 .mdd 资源包不认。普通
# 文件改扩展名不冒充：头须是带版本号的
# Dictionary XML，索引对账（块数/词条数/
# 压缩总量）不过整份拒绝。
_MAX_MDICT_HEADER_BYTES = 16 * 1024 * 1024
_MAX_MDICT_ENTRIES = 100_000
_MAX_MDICT_LINES = 100_000
_MAX_MDICT_TEXT_CHARS = 16_000_000
_MAX_MDICT_SCAN_BYTES = 64 * 1024 * 1024
_MDICT_ATTR = re.compile(r'([A-Za-z]+)\s*=\s*"([^"]*)"')
_MDICT_STYLE_MARKER = re.compile(r"`\d+`")
_MDICT_CODECS = {
    "UTF-8": "utf-8",
    "UTF8": "utf-8",
    "UTF-16": "utf-16-le",
    "UTF16": "utf-16-le",
    "GBK": "gb18030",
    "GB2312": "gb18030",
    "GB18030": "gb18030",
    "BIG5": "big5",
}


def _mdict_block_data(block: bytes, decomp_size: int) -> bytes | None:
    """一块（4 字节类型标记 + 可选 adler）→ 解压字节。

    类型标记小端低半字节：0 无压缩、1 LZO、
    2 zlib；高半字节非 0 是加密块。LZO 无
    stdlib 解码、加密块不绕，均回 None 跳
    过该块。adler 段有无两形都试，以解压
    长度恰等于声明大小对账（写出方变体
    不靠猜）。
    """
    if len(block) < 4 or decomp_size < 0:
        return None
    info = int.from_bytes(block[:4], "little")
    if info & 0xF0:
        return None
    kind = info & 0x0F
    if kind == 0:
        for start in (8, 4):
            if len(block) - start == decomp_size:
                return block[start:]
        return None
    if kind != 2:
        return None
    for start in (8, 4):
        if start >= len(block):
            continue
        try:
            data = zlib.decompressobj().decompress(block[start:], decomp_size + 1)
        except zlib.error:
            continue
        if len(data) == decomp_size:
            return data
    return None


def _mdict_key_block_infos(
    info: bytes,
    *,
    width: int,
    version2: bool,
    utf16: bool,
    num_blocks: int,
    num_entries: int,
    total_comp: int,
) -> list[tuple[int, int, int]] | None:
    """词条索引 → [(块内词条数, 压缩大小, 解压大小)]。

    每条：词条数 + 首词长度/首词 + 尾词长
    度/尾词 + 压缩/解压大小。首尾词长度的
    单位写出方有变体（字符数不含终止符 /
    字节数不含终止符 / 字节数含终止符），
    三种跳过口径逐一试，以块数、词条总数、
    压缩总量与索引长度恰好对账为准，任一
    不符整份拒绝不猜。
    """
    term = 2 if utf16 else 1
    size_width = 2 if version2 else 1

    def skip(stored: int, rule: int) -> int:
        if rule == 0:
            return (stored + 1) * term
        if rule == 1:
            return stored + term
        return stored

    for rule in (0, 1, 2):
        blocks: list[tuple[int, int, int]] = []
        pos = 0
        ok = True
        while pos < len(info):
            if pos + width > len(info):
                ok = False
                break
            count = int.from_bytes(info[pos : pos + width], "big")
            pos += width
            for _ in range(2):
                if pos + size_width > len(info):
                    ok = False
                    break
                stored = int.from_bytes(info[pos : pos + size_width], "big")
                pos += size_width + skip(stored, rule)
                if pos > len(info):
                    ok = False
                    break
            if not ok or pos + 2 * width > len(info):
                ok = False
                break
            comp = int.from_bytes(info[pos : pos + width], "big")
            decomp = int.from_bytes(info[pos + width : pos + 2 * width], "big")
            pos += 2 * width
            blocks.append((count, comp, decomp))
        if not ok or pos != len(info):
            continue
        if len(blocks) != num_blocks:
            continue
        if sum(item[0] for item in blocks) != num_entries:
            continue
        if sum(item[1] for item in blocks) != total_comp:
            continue
        return blocks
    return None


def _mdict_split_keys(
    block: bytes, *, width: int, codec: str, utf16: bool, want: int
) -> list[tuple[int, str]]:
    """词条块 → [(释义偏移, 词条)]（坏尾截断保前部）。"""
    entries: list[tuple[int, str]] = []
    pos = 0
    while len(entries) < want and pos + width <= len(block):
        offset = int.from_bytes(block[pos : pos + width], "big")
        pos += width
        if utf16:
            end = pos
            while end + 2 <= len(block) and block[end : end + 2] != b"\x00\x00":
                end += 2
            if end + 2 > len(block):
                break
            raw = block[pos:end]
            pos = end + 2
        else:
            end = block.find(b"\x00", pos)
            if end < 0:
                break
            raw = block[pos:end]
            pos = end + 1
        headword = raw.decode(codec, errors="replace").strip()
        headword = headword.replace("\x00", " ").strip()
        if headword:
            entries.append((offset, headword))
    return entries


def _mdict_definition_lines(text: str) -> list[str]:
    """一条释义 → 纯文本行（HTML 复用网页抽取器）。"""
    text = _MDICT_STYLE_MARKER.sub("", text).strip()
    if not text or text.startswith("@@@LINK="):
        return []
    if "<" in text:
        raw_lines = _html_fragment_lines(text)
    else:
        raw_lines = text.splitlines()
    lines = []
    for raw in raw_lines:
        line = " ".join(raw.replace("\x00", " ").split())
        if line:
            lines.append(line)
    return lines


def _mdict_lines(document: Path) -> list[str]:
    """一份 MDict 词典 → 词条与释义行（坏文件回空）。"""
    try:
        raw_file = open_regular_file(document, "rb")
    except OSError:
        return []
    with raw_file as stream:
        try:
            file_size = os.fstat(stream.fileno()).st_size
        except OSError:
            return []

        def read_exact(size: int) -> bytes | None:
            if size < 0 or stream.tell() + size > file_size:
                return None
            data = stream.read(size)
            return data if len(data) == size else None

        def read_numbers(width: int, count: int) -> list[int] | None:
            data = read_exact(width * count)
            if data is None:
                return None
            return [
                int.from_bytes(data[i * width : (i + 1) * width], "big")
                for i in range(count)
            ]

        head = read_exact(4)
        if head is None:
            return []
        header_size = int.from_bytes(head, "big")
        if not 0 < header_size <= _MAX_MDICT_HEADER_BYTES:
            return []
        header_bytes = read_exact(header_size)
        if header_bytes is None or read_exact(4) is None:
            return []
        header_text = header_bytes.decode("utf-16-le", errors="replace")
        if "<Dictionary" not in header_text:
            return []
        attrs = {
            name: _html_unescape(value)
            for name, value in _MDICT_ATTR.findall(header_text)
        }
        version = attrs.get("GeneratedByEngineVersion", "")
        if version.startswith("1."):
            width, version2 = 4, False
        elif version.startswith("2."):
            width, version2 = 8, True
        else:
            # v3.0 是另一套分块布局、未知版本
            # 不猜，整份不认。
            return []
        if attrs.get("Encrypted", "0").strip().lower() not in (
            "",
            "0",
            "no",
            "false",
        ):
            return []
        encoding = attrs.get("Encoding", "UTF-8").strip().upper()
        codec = _MDICT_CODECS.get(encoding, "utf-8")
        utf16 = codec == "utf-16-le"

        if version2:
            preamble = read_numbers(8, 5)
            if preamble is None or read_exact(4) is None:
                return []
            num_blocks, num_entries, info_decomp, info_comp, blocks_size = preamble
        else:
            preamble = read_numbers(4, 4)
            if preamble is None:
                return []
            num_blocks, num_entries, info_comp, blocks_size = preamble
            info_decomp = info_comp
        if not 0 < num_blocks <= 1_000_000:
            return []
        if not 0 < num_entries <= 100_000_000:
            return []
        if not 0 < info_comp <= _MAX_MDICT_SCAN_BYTES:
            return []
        if not 0 < info_decomp <= _MAX_MDICT_SCAN_BYTES:
            return []
        info_bytes = read_exact(info_comp)
        if info_bytes is None:
            return []
        if version2:
            info_data = _mdict_block_data(info_bytes, info_decomp)
            if info_data is None:
                return []
        else:
            info_data = info_bytes
        block_infos = _mdict_key_block_infos(
            info_data,
            width=width,
            version2=version2,
            utf16=utf16,
            num_blocks=num_blocks,
            num_entries=num_entries,
            total_comp=blocks_size,
        )
        if block_infos is None:
            return []

        # 词条块：多收一条作释义终点哨兵，
        # 封顶后其余块只 seek 跳过不读。
        entries: list[tuple[int, str]] = []
        budget = _MAX_MDICT_SCAN_BYTES
        blocks_start = stream.tell()
        for block_entries, comp, decomp in block_infos:
            if len(entries) > _MAX_MDICT_ENTRIES or budget <= 0:
                break
            if comp > budget + 8 or decomp > budget:
                break
            block = read_exact(comp)
            if block is None:
                break
            budget -= decomp
            data = _mdict_block_data(block, decomp)
            if data is None:
                continue
            entries.extend(
                _mdict_split_keys(
                    data,
                    width=width,
                    codec=codec,
                    utf16=utf16,
                    want=_MAX_MDICT_ENTRIES + 1 - len(entries),
                )
            )
        if not entries:
            return []
        sentinel = None
        if len(entries) > _MAX_MDICT_ENTRIES:
            sentinel = entries[_MAX_MDICT_ENTRIES][0]
            entries = entries[:_MAX_MDICT_ENTRIES]
        needed = max(offset for offset, _ in entries)
        if sentinel is not None:
            needed = max(needed, sentinel)
        else:
            needed += _MAX_MDICT_SCAN_BYTES

        # 释义记录段：块序解压拼流，拼到够
        # 覆盖已收词条为止；坏块/LZO 块之后
        # 的释义不可达，保前部。
        stream.seek(blocks_start + blocks_size)
        record_preamble = read_numbers(width, 4)
        if record_preamble is None:
            return []
        num_record_blocks, _record_entries, record_info_size, _size = record_preamble
        if not 0 < num_record_blocks <= 1_000_000:
            return []
        if record_info_size != num_record_blocks * width * 2:
            return []
        record_infos = read_numbers(width, num_record_blocks * 2)
        if record_infos is None:
            return []
        record_stream = bytearray()
        for index in range(num_record_blocks):
            if len(record_stream) >= needed or budget <= 0:
                break
            comp = record_infos[2 * index]
            decomp = record_infos[2 * index + 1]
            if comp > budget + 8 or decomp > budget:
                break
            block = read_exact(comp)
            if block is None:
                break
            budget -= decomp
            data = _mdict_block_data(block, decomp)
            if data is None:
                break
            record_stream.extend(data)
        if not record_stream:
            return []

    lines: list[str] = []
    total = 0
    has_entry = False

    def add(line: str) -> bool:
        nonlocal total
        if len(lines) >= _MAX_MDICT_LINES:
            return False
        if total + len(line) > _MAX_MDICT_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        return True

    front = 0
    for key in ("Title", "Description"):
        value = attrs.get(key, "").strip()
        if value:
            for line in _mdict_definition_lines(value):
                if front >= 100 or not add(line):
                    break
                front += 1
    offsets = [offset for offset, _ in entries]
    for index, (offset, headword) in enumerate(entries):
        if index + 1 < len(offsets):
            end = offsets[index + 1]
        elif sentinel is not None:
            end = sentinel
        else:
            end = len(record_stream)
        if offset >= end or offset >= len(record_stream):
            continue
        raw = bytes(record_stream[offset : min(end, len(record_stream))])
        if utf16:
            raw = raw.removesuffix(b"\x00\x00")
        else:
            raw = raw.removesuffix(b"\x00")
        definition = _mdict_definition_lines(raw.decode(codec, errors="replace"))
        if not definition:
            continue
        if not add(headword):
            break
        stop = False
        for line in definition:
            if not add(line):
                stop = True
                break
            has_entry = True
        if stop:
            break
    return lines if has_entry else []


def _expand_mdict(document: Path) -> list[tuple[str, str]]:
    """展开 MDict 词典 → [(text, URL)]。

    与平台条目同缓存口径（ADR-936）：词
    条与释义抽成单个纯文本 .txt 进
    typetype-import-mdict 缓存；加密/LZO/
    v3.0 词典与只有词条没有释义回 []，调
    用方按空包承接。只读本地文件。
    """
    if document.suffix.lower() not in MDICT_SUFFIXES:
        return []
    cache = _zip_cache_dir(document, "typetype-import-mdict")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "词典", _mdict_lines(document))


# ---- StarDict 词典展开（ADR-937） ----

# entered 是同步判定：.ifo 头 + .idx 索引
# + .dict/.dict.dz 释义三件套同目录同主干，
# 词条、行、字数与扫描字节全封顶（同
# MDict 10 万条/1600 万字/64MiB），大词
# 典只取前部词条、不整读。只抽人写的词
# 条与释义：词典名/说明作卷首行（只有卷
# 首没有词条释义不冒充），词条序保真不
# 去重（同电子书章节口径），释义按字段
# 类型分流（HTML/XDXF/KingSoft/Pango 复
# 用网页抽取器，纯文本/音标/MediaWiki 原
# 行），资源清单与图片/音频二进制字段不
# 进正文；.syn 同义词表在位时同义词作词
# 条行、共用目标释义。普通文件改扩展名
# 不冒充：.ifo 首行须是 StarDict 标记、
# 版本须 2.x/3.x，.idx 长度与 ifo 声明
# 的 idxfilesize 对账、词条数与 wordcount
# 对账（封顶截断时只验前部），对不上整
# 份拒绝不猜。缺 .idx/.dict 兄弟文件整
# 份不认（压缩包内 .ifo 同理不递归）。
_MAX_STARDICT_IFO_BYTES = 1 * 1024 * 1024
_MAX_STARDICT_ENTRIES = 100_000
_MAX_STARDICT_LINES = 100_000
_MAX_STARDICT_TEXT_CHARS = 16_000_000
_MAX_STARDICT_SCAN_BYTES = 64 * 1024 * 1024
_MAX_STARDICT_ENTRY_BYTES = 4 * 1024 * 1024
_STARDICT_HTML_TYPES = frozenset("hgkx")
_STARDICT_TEXT_TYPES = frozenset("mltynw")


def _stardict_sibling(document: Path, suffixes: tuple[str, ...]) -> Path | None:
    """同目录同主干的兄弟文件（后缀大小写两形）。"""
    base = document.name[: -len(document.suffix)]
    for suffix in suffixes:
        for name in (base + suffix, base + suffix.upper()):
            candidate = document.parent / name
            try:
                ensure_regular_file(candidate)
            except OSError:
                continue
            return candidate
    return None


def _stardict_ifo(document: Path) -> dict[str, str] | None:
    """.ifo 头 → 字段表（标记/版本不对回 None）。"""
    try:
        raw = read_bytes_limited(document, _MAX_STARDICT_IFO_BYTES)
    except OSError:
        return None
    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    if not lines or not lines[0].startswith("StarDict's dict ifo file"):
        return None
    fields: dict[str, str] = {}
    for line in lines[1:]:
        key, sep, value = line.partition("=")
        if sep and key.strip():
            fields[key.strip()] = value.strip()
    version = fields.get("version", "")
    if not (version.startswith("2.") or version.startswith("3.")):
        return None
    return fields


def _stardict_int(fields: dict[str, str], key: str) -> int | None:
    try:
        return int(fields.get(key, ""))
    except ValueError:
        return None


def _stardict_idx_entries(
    idx_path: Path, *, idx_size: int, offset_bits: int, wordcount: int
) -> list[tuple[str, int, int]] | None:
    """.idx/.idx.gz → [(词条, 释义偏移, 释义长度)]。

    索引长度与 ifo 声明对账：未压缩形文件
    大小须恰等、压缩形解压后须恰等（超扫
    描封顶只读前部、对账跳过）；全读时词
    条数须恰等 wordcount。坏尾截断保前部，
    一条都读不出回 None。
    """
    width = 8 if offset_bits == 64 else 4
    budget = _MAX_STARDICT_SCAN_BYTES
    try:
        if idx_path.name.lower().endswith(".gz"):
            with open_regular_file(idx_path, "rb") as raw_file:
                with gzip.GzipFile(fileobj=raw_file) as stream:
                    data = stream.read(min(idx_size, budget) + 1)
        else:
            if idx_path.stat().st_size != idx_size:
                return None
            with open_regular_file(idx_path, "rb") as stream:
                data = stream.read(min(idx_size, budget) + 1)
    except (OSError, EOFError):
        return None
    full = len(data) == idx_size
    if len(data) > idx_size:
        return None
    entries: list[tuple[str, int, int]] = []
    pos = 0
    while pos < len(data) and len(entries) < _MAX_STARDICT_ENTRIES:
        end = data.find(b"\x00", pos)
        if end < 0 or end + 1 + width + 4 > len(data):
            break
        headword = data[pos:end].decode("utf-8", errors="replace").strip()
        offset = int.from_bytes(data[end + 1 : end + 1 + width], "big")
        size = int.from_bytes(data[end + 1 + width : end + 5 + width], "big")
        pos = end + 5 + width
        if headword and 0 < size <= _MAX_STARDICT_ENTRY_BYTES:
            entries.append((headword, offset, size))
    if not entries:
        return None
    if full and pos == len(data) and len(entries) != wordcount:
        # 全索引读完却与声明词条数对不上：
        # 不是这份 ifo 的索引，整份拒绝。
        # （含超大释义条目被跳过时同样对不
        # 上——那种词典释义单条超 4MiB 极罕
        # 见，宁可整份不认不猜。）
        return None
    return entries


def _stardict_field_lines(kind: str, raw: bytes) -> list[str]:
    """一个释义字段 → 纯文本行（按类型分流）。"""
    if kind not in _STARDICT_HTML_TYPES and kind not in _STARDICT_TEXT_TYPES:
        return []
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return []
    if kind in _STARDICT_HTML_TYPES:
        raw_lines = _html_fragment_lines(text)
    else:
        raw_lines = text.splitlines()
    lines = []
    for raw_line in raw_lines:
        line = " ".join(raw_line.replace("\x00", " ").split())
        if line:
            lines.append(line)
    return lines


def _stardict_entry_lines(data: bytes, same_types: str) -> list[str]:
    """一条释义记录 → 纯文本行。

    sametypesequence 在位时字段类型由它定
    序：小写字段 NUL 分隔、大写字段 4 字
    节长度前缀，末字段占余量。缺席时每字
    段自带类型字节，同分隔口径，末字段可
    省终止符。资源/二进制/未知类型跳过内
    容但按规则推进，不拖垮整条。
    """
    lines: list[str] = []
    pos = 0
    if same_types:
        for index, kind in enumerate(same_types):
            last = index == len(same_types) - 1
            if kind.isupper():
                if last:
                    raw, pos = data[pos:], len(data)
                elif pos + 4 <= len(data):
                    size = int.from_bytes(data[pos : pos + 4], "big")
                    raw = data[pos + 4 : pos + 4 + size]
                    pos += 4 + size
                else:
                    break
            elif last:
                raw, pos = data[pos:], len(data)
            else:
                end = data.find(b"\x00", pos)
                if end < 0:
                    break
                raw, pos = data[pos:end], end + 1
            lines.extend(_stardict_field_lines(kind, raw))
            if pos > len(data):
                break
        return lines
    while pos < len(data):
        kind = chr(data[pos])
        pos += 1
        if kind.isupper():
            if pos + 4 > len(data):
                break
            size = int.from_bytes(data[pos : pos + 4], "big")
            raw = data[pos + 4 : pos + 4 + size]
            pos += 4 + size
        else:
            end = data.find(b"\x00", pos)
            if end < 0:
                raw, pos = data[pos:], len(data)
            else:
                raw, pos = data[pos:end], end + 1
        lines.extend(_stardict_field_lines(kind, raw))
        if pos > len(data):
            break
    return lines


def _stardict_synonyms(document: Path, syn_count: int | None) -> list[tuple[str, int]]:
    """.syn 同义词表 → [(同义词, 目标词条序号)]。

    缺席/坏表回空不拖垮整份；全读时条数
    与 ifo 声明的 synwordcount 对账，对
    不上整表不用。
    """
    syn_path = _stardict_sibling(document, (".syn",))
    if syn_path is None:
        return []
    try:
        if syn_path.stat().st_size > _MAX_STARDICT_SCAN_BYTES:
            return []
        data = read_bytes_limited(syn_path, _MAX_STARDICT_SCAN_BYTES)
    except OSError:
        return []
    synonyms: list[tuple[str, int]] = []
    pos = 0
    while pos < len(data) and len(synonyms) < _MAX_STARDICT_ENTRIES:
        end = data.find(b"\x00", pos)
        if end < 0 or end + 5 > len(data):
            break
        word = data[pos:end].decode("utf-8", errors="replace").strip()
        target = int.from_bytes(data[end + 1 : end + 5], "big")
        pos = end + 5
        if word:
            synonyms.append((word, target))
    if syn_count is not None and pos == len(data) and len(synonyms) != syn_count:
        return []
    return synonyms


def _stardict_lines(document: Path) -> list[str]:
    """一份 StarDict 词典 → 词条与释义行（坏文件回空）。"""
    fields = _stardict_ifo(document)
    if fields is None:
        return []
    wordcount = _stardict_int(fields, "wordcount")
    idx_size = _stardict_int(fields, "idxfilesize")
    if not wordcount or wordcount <= 0 or not idx_size or idx_size <= 0:
        return []
    offset_bits = _stardict_int(fields, "idxoffsetbits") or 32
    if offset_bits not in (32, 64):
        return []
    idx_path = _stardict_sibling(document, (".idx", ".idx.gz"))
    dict_path = _stardict_sibling(document, (".dict", ".dict.dz", ".dict.gz"))
    if idx_path is None or dict_path is None:
        return []
    entries = _stardict_idx_entries(
        idx_path, idx_size=idx_size, offset_bits=offset_bits, wordcount=wordcount
    )
    if entries is None:
        return []
    same_types = fields.get("sametypesequence", "").strip()

    # 释义数据面：未压缩形 seek 逐条读；
    # dictzip/gzip 形顺序解压拼到覆盖已收
    # 词条为止（扫描封顶），超出的词条跳
    # 过、保前部。
    dict_stream = None
    dict_blob = b""
    budget = _MAX_STARDICT_SCAN_BYTES
    if dict_path.name.lower().endswith((".dz", ".gz")):
        needed = max(offset + size for _word, offset, size in entries)
        try:
            with open_regular_file(dict_path, "rb") as raw_file:
                with gzip.GzipFile(fileobj=raw_file) as stream:
                    dict_blob = stream.read(min(needed, budget))
        except (OSError, EOFError):
            return []
        if not dict_blob:
            return []
    else:
        try:
            dict_stream = open_regular_file(dict_path, "rb")
        except OSError:
            return []

    def entry_data(offset: int, size: int) -> bytes | None:
        if dict_stream is not None:
            try:
                dict_stream.seek(offset)
                data = dict_stream.read(size)
            except OSError:
                return None
            return data if len(data) == size else None
        if offset + size > len(dict_blob):
            return None
        return dict_blob[offset : offset + size]

    lines: list[str] = []
    total = 0
    has_entry = False
    definitions: dict[int, list[str]] = {}

    def add(line: str) -> bool:
        nonlocal total
        if len(lines) >= _MAX_STARDICT_LINES:
            return False
        if total + len(line) > _MAX_STARDICT_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        return True

    try:
        front = 0
        for key in ("bookname", "description"):
            value = fields.get(key, "").strip()
            if value:
                for line in _stardict_field_lines("h", value.encode("utf-8")):
                    if front >= 100 or not add(line):
                        break
                    front += 1
        scanned = 0
        for index, (headword, offset, size) in enumerate(entries):
            if scanned > budget:
                break
            scanned += size
            data = entry_data(offset, size)
            if data is None:
                continue
            definition = _stardict_entry_lines(data, same_types)
            if not definition:
                continue
            definitions[index] = definition
            if not add(headword):
                break
            stop = False
            for line in definition:
                if not add(line):
                    stop = True
                    break
                has_entry = True
            if stop:
                break
        if has_entry:
            # 同义词殿后：同义词作词条行、共
            # 用目标释义；目标不在已收词条内
            # （封顶外/坏序号）跳过。
            for word, target in _stardict_synonyms(
                document, _stardict_int(fields, "synwordcount")
            ):
                definition = definitions.get(target)
                if not definition:
                    continue
                if not add(word):
                    break
                stop = False
                for line in definition:
                    if not add(line):
                        stop = True
                        break
                if stop:
                    break
    finally:
        if dict_stream is not None:
            dict_stream.close()
    return lines if has_entry else []


def _stardict_cache_dir(document: Path) -> Path | None:
    """三件套共同作键的缓存目录（任一变即新缓存）。"""
    parts = [document]
    for suffixes in ((".idx", ".idx.gz"), (".dict", ".dict.dz", ".dict.gz"), (".syn",)):
        sibling = _stardict_sibling(document, suffixes)
        if sibling is not None:
            parts.append(sibling)
    key_parts = []
    for part in parts:
        try:
            info = part.stat()
        except OSError:
            return None
        key_parts.append(f"{part.resolve()}|{info.st_mtime_ns}|{info.st_size}")
    key = hashlib.sha256("\n".join(key_parts).encode("utf-8")).hexdigest()[:32]
    return Path(tempfile.gettempdir()) / "typetype-import-stardict" / key


def _expand_stardict(document: Path) -> list[tuple[str, str]]:
    """展开 StarDict 词典 → [(text, URL)]。

    与 MDict 同缓存口径（ADR-937）：词条
    与释义抽成单个纯文本 .txt 进
    typetype-import-stardict 缓存（键含三
    件套）；缺兄弟文件/对账不过/只有词条
    没有释义回 []，调用方按空包承接。只
    读本地文件。
    """
    if document.suffix.lower() not in STARDICT_SUFFIXES:
        return []
    cache = _stardict_cache_dir(document)
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "词典", _stardict_lines(document))


# ---- DSL 词典展开（ADR-938） ----

# entered 是同步判定：.dsl 是 ABBYY
# Lingvo / GoldenDict 的词典源文本（通
# 常 UTF-16LE 带 BOM，GoldenDict 形
# UTF-8），.dsl.dz 是 dictzip 压缩形
# （gzip 容器）。顶格行是词头（连续多
# 行同义词共用同一释义体），释义行以
# tab 缩进（空格缩进兼容收下，防手写/
# 转换形整份读不出；无词头在前的缩进
# 行按词头收）。头部 # 指令只取 #NAME
# 作卷首行，其余（语言/#INCLUDE 等）
# 不进正文、不跟随包含文件。词头花括
# 号可选部分去括号留字（不展开变体，
# 跟打素材保原词形序），转义还原；释
# 义 [m1]/[b]/[i]/[c]/[p]/[trn]/[ex]/
# [ref]/[t]/['] 等标记剥掉留文字、未知
# 标记同口径，[s] 资源文件名、{{}} 注
# 释、[*] 隐藏注释整段跳过，~ 还原为
# 首词头。词条/行/字数/扫描字节全封
# 顶（同 MDict/StarDict 10 万条/1600
# 万字/64MiB），超限只取前部、不整读
# 大文件；只有词头没有释义不冒充。
_MAX_DSL_ENTRIES = 100_000
_MAX_DSL_LINES = 100_000
_MAX_DSL_TEXT_CHARS = 16_000_000
_MAX_DSL_SCAN_BYTES = 64 * 1024 * 1024
_MAX_DSL_SCAN_LINES = 2_000_000
_MAX_DSL_HEADWORDS = 1_000
_DSL_NAME_RE = re.compile(r'^#NAME\s+(?:"([^"]*)"|(.+?))\s*$', re.IGNORECASE)
_DSL_TAG_RE = re.compile(r"\[/?(?:[A-Za-z][A-Za-z0-9]*|')(?:\s[^\]]*)?\]")
_DSL_TOKEN_RE = re.compile(
    r"\{\{|\[\*\]|\[s(?:\s[^\]]*)?\]"
    r"|\\[{}[\]\\~<>]|~"
    r"|\[/?(?:[A-Za-z][A-Za-z0-9]*|')(?:\s[^\]]*)?\]",
    re.IGNORECASE,
)
_DSL_SOUND_RE = re.compile(r"\[s(?:\s[^\]]*)?\]", re.IGNORECASE)


def _dsl_decode(data: bytes) -> str:
    """DSL 字节 → 文本：BOM 嗅探、无 BOM 试探。

    与 decode_local_text 同口径（UTF-16
    带 BOM 是 Lingvo 形、UTF-8 是
    GoldenDict 形、无 BOM 中文词典常
    GB18030），但封顶截断的前部可能切在
    多字节中间，严格解码会整份丢弃，故
    这里 errors="replace" 兜底保前部；
    无 BOM 的 UTF-16 按 NUL 分布嗅探。
    """
    if data.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        return data.decode("utf-32", errors="replace")
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    if data.startswith(codecs.BOM_UTF8):
        return data.decode("utf-8-sig", errors="replace")
    sample = data[:4096]
    if len(sample) >= 64:
        even, odd = sample[0::2], sample[1::2]
        if odd.count(0) > len(odd) * 0.3 and even.count(0) < len(even) * 0.05:
            return data.decode("utf-16-le", errors="replace")
        if even.count(0) > len(even) * 0.3 and odd.count(0) < len(odd) * 0.05:
            return data.decode("utf-16-be", errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("gb18030", errors="replace")


def _dsl_read(document: Path) -> str:
    """有界读 DSL 全文（.dsl.dz 走 gzip 解压）。

    只取封顶前部字节，超限截断处丢掉残
    行；解压中途损坏保已读前部，整份读
    不出回空串。
    """
    chunks: list[bytes] = []
    total = 0
    try:
        with open_regular_file(document, "rb") as raw_file:
            stream = (
                gzip.GzipFile(fileobj=raw_file)
                if document.name.lower().endswith(".dsl.dz")
                else raw_file
            )
            try:
                while total <= _MAX_DSL_SCAN_BYTES:
                    chunk = stream.read(
                        min(1024 * 1024, _MAX_DSL_SCAN_BYTES + 1 - total)
                    )
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
            except (OSError, EOFError, zlib.error):
                pass
            finally:
                if stream is not raw_file:
                    stream.close()
    except OSError:
        return ""
    data = b"".join(chunks)
    truncated = len(data) > _MAX_DSL_SCAN_BYTES
    text = _dsl_decode(data[:_MAX_DSL_SCAN_BYTES])
    if truncated:
        text = text.rsplit("\n", 1)[0] if "\n" in text else ""
    return text


def _dsl_clean_headword(raw: str) -> str:
    """词头清洗：可选部分去括号留字、转义还原、标记剥掉。"""
    out: list[str] = []
    index = 0
    while index < len(raw):
        char = raw[index]
        if char == "\\" and index + 1 < len(raw) and raw[index + 1] in "{}[]\\~<>":
            out.append(raw[index + 1])
            index += 2
            continue
        if char in "{}":
            index += 1
            continue
        if char == "[":
            match = _DSL_TAG_RE.match(raw, index)
            if match:
                index = match.end()
                continue
        out.append(char)
        index += 1
    return " ".join("".join(out).split())


def _dsl_definition_lines(raw_lines: list[str], headword: str) -> list[str]:
    """释义行清洗：剥标记留文字，资源/注释整段跳过，~ 还原词头。

    {{}} 注释、[*] 隐藏注释与 [s] 资源段
    可跨行，跳过状态在词条内延续。
    """
    lines: list[str] = []
    skip_until = ""
    for raw in raw_lines:
        text = raw
        out: list[str] = []
        while text:
            if skip_until:
                match = re.search(re.escape(skip_until), text, re.IGNORECASE)
                if match is None:
                    text = ""
                    break
                text = text[match.end() :]
                skip_until = ""
                continue
            match = _DSL_TOKEN_RE.search(text)
            if match is None:
                out.append(text)
                break
            out.append(text[: match.start()])
            token = match.group()
            text = text[match.end() :]
            if token == "{{":
                skip_until = "}}"
            elif token == "[*]":
                skip_until = "[/*]"
            elif _DSL_SOUND_RE.fullmatch(token):
                skip_until = "[/s]"
            elif token == "~":
                out.append(headword)
            elif token.startswith("\\"):
                out.append(token[1])
            # 其余 [xxx] 标记剥掉、文字留下。
        cleaned = " ".join("".join(out).split())
        if cleaned:
            lines.append(cleaned)
    return lines


def _dsl_lines(document: Path) -> list[str]:
    """一份 DSL 词典 → 词条与释义行（坏文件回空）。"""
    text = _dsl_read(document)
    if not text:
        return []
    raw_lines = text.splitlines()
    lines: list[str] = []
    total = 0
    has_entry = False
    entries = 0

    def add(line: str) -> bool:
        nonlocal total
        if len(lines) >= _MAX_DSL_LINES:
            return False
        if total + len(line) > _MAX_DSL_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        return True

    # 头部指令区：空行与 # 行，#NAME 作卷首行。
    index = 0
    while index < len(raw_lines):
        stripped = raw_lines[index].strip()
        if stripped and not stripped.startswith("#"):
            break
        match = _DSL_NAME_RE.match(stripped)
        if match:
            name = _dsl_clean_headword(match.group(1) or match.group(2) or "")
            if name:
                add(name)
        index += 1

    headwords: list[str] = []
    raw_defs: list[str] = []

    def flush() -> bool:
        """收一个词条；封顶命中回 False 停扫。"""
        nonlocal has_entry, entries
        stop = False
        if headwords and raw_defs:
            definitions = _dsl_definition_lines(raw_defs, headwords[0])
            if definitions:
                for headword in headwords:
                    if not add(headword):
                        stop = True
                        break
                if not stop:
                    for line in definitions:
                        if not add(line):
                            stop = True
                            break
                        has_entry = True
                    entries += 1
        headwords.clear()
        raw_defs.clear()
        return not stop and entries < _MAX_DSL_ENTRIES

    scanned = 0
    for raw in raw_lines[index:]:
        scanned += 1
        if scanned > _MAX_DSL_SCAN_LINES:
            break
        if not raw.strip():
            if not flush():
                break
            continue
        if raw[0] in "\t ":
            if headwords:
                raw_defs.append(raw.strip())
            else:
                headword = _dsl_clean_headword(raw.strip())
                if headword:
                    headwords.append(headword)
            continue
        if raw_defs and not flush():
            break
        headword = _dsl_clean_headword(raw.strip())
        if headword and len(headwords) < _MAX_DSL_HEADWORDS:
            headwords.append(headword)
    else:
        flush()
    return lines if has_entry else []


def _expand_dsl(document: Path) -> list[tuple[str, str]]:
    """展开 DSL 词典 → [(text, URL)]。

    与 StarDict 同缓存口径（ADR-938）：
    词条与释义抽成单个纯文本 .txt 进
    typetype-import-dsl 缓存；坏文件/只
    有词头没有释义回 []，调用方按空包承
    接。只读本地文件。
    """
    if not document.name.lower().endswith(DSL_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-dsl")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "词典", _dsl_lines(document))


# ---- dictd 词典展开（ADR-939） ----

# entered 是同步判定：.index 索引头 +
# .dict/.dict.dz 释义两件套同目录同主
# 干，词条、行、字数与扫描字节全封顶
# （同 StarDict/DSL 10 万条/1600 万字/
# 64MiB），大词典只取前部词条、不整
# 读。索引行形：词头 + tab + dictd
# base64 偏移 + tab + dictd base64 长
# 度（字母表 A-Za-z0-9+/、高位在前、
# 无填充、零写作 A，非规范前导零位不
# 认）。只抽人写的词条与释义：00data-
# base-short 作卷首行、00database-info
# 说明随卷首（封顶），其余 00database-
# 元数据（url/utf8 等）不进正文；词条
# 序保真不去重（同电子书章节口径），释
# 义体首行与词头相同只留一份、不同则词
# 头行在前释义行随后。普通文件改扩展名
# 不冒充：缺 .dict 兄弟文件、索引任一非
# 空行行形不对、偏移越界读不出释义整份
# 不认（压缩包内 .index 同理不递归）。
_MAX_DICTD_ENTRIES = 100_000
_MAX_DICTD_LINES = 100_000
_MAX_DICTD_TEXT_CHARS = 16_000_000
_MAX_DICTD_SCAN_BYTES = 64 * 1024 * 1024
_MAX_DICTD_ENTRY_BYTES = 4 * 1024 * 1024
_DICTD_B64_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
_DICTD_B64_VALUES = {char: index for index, char in enumerate(_DICTD_B64_ALPHABET)}


def _dictd_b64_decode(text: str) -> int | None:
    """dictd base64 整数 → int（行形不对回 None）。"""
    if not text or len(text) > 12:
        return None
    if len(text) > 1 and text[0] == "A":
        return None
    value = 0
    for char in text:
        digit = _DICTD_B64_VALUES.get(char)
        if digit is None:
            return None
        value = value * 64 + digit
    return value


def _dictd_index_entries(
    document: Path,
) -> list[tuple[str, int, int]] | None:
    """.index → [(词头, 释义偏移, 释义长度)]。

    扫描封顶只读前部、截断处丢残行；任一
    非空行不是「词头 tab 偏移 tab 长度」
    三段行形整份回 None（.index 是泛用后
    缀，不猜）。单条释义超封顶的词条跳过
    不拖垮整份；一条都读不出回 None。
    """
    try:
        with open_regular_file(document, "rb") as stream:
            data = stream.read(_MAX_DICTD_SCAN_BYTES + 1)
    except OSError:
        return None
    truncated = len(data) > _MAX_DICTD_SCAN_BYTES
    text = _dsl_decode(data[:_MAX_DICTD_SCAN_BYTES])
    if truncated:
        text = text.rsplit("\n", 1)[0] if "\n" in text else ""
    entries: list[tuple[str, int, int]] = []
    for raw_line in text.splitlines():
        if not raw_line.strip():
            continue
        parts = raw_line.split("\t")
        if len(parts) != 3:
            return None
        headword = parts[0].strip()
        offset = _dictd_b64_decode(parts[1].strip())
        size = _dictd_b64_decode(parts[2].strip())
        if not headword or offset is None or size is None:
            return None
        if 0 < size <= _MAX_DICTD_ENTRY_BYTES:
            entries.append((headword, offset, size))
            if len(entries) >= _MAX_DICTD_ENTRIES:
                break
    return entries or None


def _dictd_entry_lines(headword: str, data: bytes) -> list[str]:
    """一条释义记录 → 纯文本行（只有词头回空）。"""
    lines = []
    for raw_line in _dsl_decode(data).splitlines():
        line = " ".join(raw_line.replace("\x00", " ").split())
        if line:
            lines.append(line)
    if lines and lines[0] == headword:
        lines = lines[1:]
    if not lines:
        return []
    return [headword, *lines]


def _dictd_lines(document: Path) -> list[str]:
    """一份 dictd 词典 → 词条与释义行（坏文件回空）。"""
    dict_path = _stardict_sibling(document, (".dict", ".dict.dz"))
    if dict_path is None:
        return []
    entries = _dictd_index_entries(document)
    if entries is None:
        return []

    # 释义数据面：未压缩形 seek 逐条读；
    # dictzip 形顺序解压拼到覆盖已收词条
    # 为止（扫描封顶），解压中途损坏保已
    # 读前部，超出的词条跳过、保前部。
    dict_stream = None
    dict_blob = b""
    budget = _MAX_DICTD_SCAN_BYTES
    if dict_path.name.lower().endswith(".dz"):
        needed = min(max(offset + size for _word, offset, size in entries), budget)
        chunks: list[bytes] = []
        total = 0
        try:
            with open_regular_file(dict_path, "rb") as raw_file:
                stream = gzip.GzipFile(fileobj=raw_file)
                try:
                    while total < needed:
                        chunk = stream.read(min(1024 * 1024, needed - total))
                        if not chunk:
                            break
                        chunks.append(chunk)
                        total += len(chunk)
                except (OSError, EOFError, zlib.error):
                    pass
                finally:
                    stream.close()
        except OSError:
            return []
        dict_blob = b"".join(chunks)
        if not dict_blob:
            return []
    else:
        try:
            dict_stream = open_regular_file(dict_path, "rb")
        except OSError:
            return []

    def entry_data(offset: int, size: int) -> bytes | None:
        if dict_stream is not None:
            try:
                dict_stream.seek(offset)
                data = dict_stream.read(size)
            except OSError:
                return None
            return data if len(data) == size else None
        if offset + size > len(dict_blob):
            return None
        return dict_blob[offset : offset + size]

    lines: list[str] = []
    total_chars = 0
    has_entry = False

    def add(line: str) -> bool:
        nonlocal total_chars
        if len(lines) >= _MAX_DICTD_LINES:
            return False
        if total_chars + len(line) > _MAX_DICTD_TEXT_CHARS:
            return False
        lines.append(line)
        total_chars += len(line)
        return True

    try:
        # 卷首：00database-short 短名 +
        # 00database-info 说明（合计封顶
        # 100 行，同 StarDict 卷首口径）；
        # 其余 00database- 元数据不进正文。
        front = 0
        for wanted in ("00database-short", "00database-info"):
            for headword, offset, size in entries:
                if headword != wanted:
                    continue
                data = entry_data(offset, size)
                if data is None:
                    break
                for line in _dictd_entry_lines(headword, data)[1:]:
                    if front >= 100 or not add(line):
                        break
                    front += 1
                break
        scanned = 0
        for headword, offset, size in entries:
            if headword.startswith("00database-"):
                continue
            if scanned > budget:
                break
            scanned += size
            data = entry_data(offset, size)
            if data is None:
                continue
            entry_lines = _dictd_entry_lines(headword, data)
            if not entry_lines:
                continue
            stop = False
            for line in entry_lines:
                if not add(line):
                    stop = True
                    break
                has_entry = True
            if stop:
                break
    finally:
        if dict_stream is not None:
            dict_stream.close()
    return lines if has_entry else []


def _dictd_cache_dir(document: Path) -> Path | None:
    """两件套共同作键的缓存目录（任一变即新缓存）。"""
    dict_path = _stardict_sibling(document, (".dict", ".dict.dz"))
    if dict_path is None:
        return None
    key_parts = []
    for part in (document, dict_path):
        try:
            info = part.stat()
        except OSError:
            return None
        key_parts.append(f"{part.resolve()}|{info.st_mtime_ns}|{info.st_size}")
    key = hashlib.sha256("\n".join(key_parts).encode("utf-8")).hexdigest()[:32]
    return Path(tempfile.gettempdir()) / "typetype-import-dictd" / key


def _expand_dictd(document: Path) -> list[tuple[str, str]]:
    """展开 dictd 词典 → [(text, URL)]。

    与 StarDict 同缓存口径（ADR-939）：
    词条与释义抽成单个纯文本 .txt 进
    typetype-import-dictd 缓存（键含两件
    套）；缺兄弟文件/索引行形不对/只有
    词头没有释义回 []，调用方按空包承
    接。只读本地文件。
    """
    if document.suffix.lower() not in DICTD_SUFFIXES:
        return []
    cache = _dictd_cache_dir(document)
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "词典", _dictd_lines(document))


# ---- XDXF 词典展开（ADR-940） ----

# entered 是同步判定：词条、行、字数与
# 扫描字节全封顶（同 dictd/DSL 10 万条/
# 1600 万字/64MiB），大词典只取前部词
# 条。XML 整份解析，超封顶整份拒绝不猜
# （同大纲口径，截断的 XML 无从解析）；
# 根不是 xdxf、ENTITY 声明拒绝（同大
# 纲口径防实体膨胀）。visual 形释义直
# 接装在 def 里（br 分行、ex 例句独
# 行），logical 形 def 里装 dtrn 译文/
# ex 例句（ex_orig/ex_transl 分行）/sr
# 参见等结构行；tr 音标/gr 语法/kref·
# iref 参见/co 注释/abb 缩略/opt 可选
# 部分等行内标记剥掉留文字，iref 的
# href 不进正文。full_name 作卷首行，
# description 与 abbreviations 缩略语
# 全称表是元数据不进正文。词条序保真
# 不去重，多 k 同义词词头共用释义；只
# 有词头没有释义不冒充，整份回空（同
# MDict/StarDict/DSL/dictd）。
_MAX_XDXF_ENTRIES = 100_000
_MAX_XDXF_LINES = 100_000
_MAX_XDXF_TEXT_CHARS = 16_000_000
_MAX_XDXF_SCAN_BYTES = 64 * 1024 * 1024
_XDXF_LINE_TAGS = frozenset(
    {"def", "dtrn", "ex", "ex_orig", "ex_transl", "blockquote", "sr"}
)


def _xdxf_read(document: Path) -> bytes | None:
    """有界读 XDXF 全文（.xdxf.dz 走 gzip 解压）。

    超封顶/损坏回 None 整份拒绝：XML 截
    断无从解析，不保前部（同大纲口径）。
    """
    if not document.name.lower().endswith(".xdxf.dz"):
        try:
            return read_bytes_limited(document, _MAX_XDXF_SCAN_BYTES)
        except OSError:
            return None
    chunks: list[bytes] = []
    total = 0
    try:
        with open_regular_file(document, "rb") as raw_file:
            stream = gzip.GzipFile(fileobj=raw_file)
            try:
                while total <= _MAX_XDXF_SCAN_BYTES:
                    chunk = stream.read(
                        min(1024 * 1024, _MAX_XDXF_SCAN_BYTES + 1 - total)
                    )
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
            finally:
                stream.close()
    except (OSError, EOFError, zlib.error):
        return None
    if total > _MAX_XDXF_SCAN_BYTES:
        return None
    return b"".join(chunks)


def _xdxf_def_lines(definition: ElementTree.Element) -> list[str]:
    """一个 def → 释义行（结构标签分行、行内标记留文字）。"""
    lines: list[str] = []
    parts: list[str] = []

    def flush() -> None:
        cleaned = " ".join("".join(parts).split())
        parts.clear()
        if cleaned:
            lines.append(cleaned)

    def walk(node: ElementTree.Element, is_root: bool = False) -> None:
        tag = _local_tag(node.tag).lower()
        if tag == "br":
            flush()
            return
        own_line = tag in _XDXF_LINE_TAGS and not is_root
        if own_line:
            flush()
        if node.text:
            parts.append(node.text)
        for child in node:
            walk(child)
            if child.tail:
                parts.append(child.tail)
        if own_line:
            flush()

    walk(definition, is_root=True)
    flush()
    return lines


def _xdxf_lines(document: Path) -> list[str]:
    """一份 XDXF 词典 → 词条与释义行（坏文件回空）。"""
    data = _xdxf_read(document)
    if data is None:
        return []
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag).lower() != "xdxf":
        return []
    lines: list[str] = []
    total = 0
    has_entry = False

    def add(line: str) -> bool:
        nonlocal total
        if len(lines) >= _MAX_XDXF_LINES:
            return False
        if total + len(line) > _MAX_XDXF_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        return True

    lexicon = None
    for child in root:
        tag = _local_tag(child.tag).lower()
        if tag == "full_name":
            name = " ".join("".join(child.itertext()).split())
            if name:
                add(name)
        elif tag == "lexicon":
            lexicon = child
    container = lexicon if lexicon is not None else root
    entries = 0
    for article in container:
        if _local_tag(article.tag).lower() != "ar":
            continue
        if entries >= _MAX_XDXF_ENTRIES:
            break
        headwords: list[str] = []
        definitions: list[str] = []
        for child in article:
            tag = _local_tag(child.tag).lower()
            if tag == "k":
                headword = " ".join("".join(child.itertext()).split())
                if headword:
                    headwords.append(headword)
            elif tag == "def":
                definitions.extend(_xdxf_def_lines(child))
        if not headwords or not definitions:
            continue
        stop = False
        for line in headwords + definitions:
            if not add(line):
                stop = True
                break
            has_entry = True
        entries += 1
        if stop:
            break
    return lines if has_entry else []


def _expand_xdxf(document: Path) -> list[tuple[str, str]]:
    """展开 XDXF 词典 → [(text, URL)]。

    与 dictd 同缓存口径（ADR-940）：词条
    与释义抽成单个纯文本 .txt 进
    typetype-import-xdxf 缓存；坏文件/只
    有词头没有释义回 []，调用方按空包承
    接。只读本地文件。
    """
    if not document.name.lower().endswith(XDXF_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-xdxf")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "词典", _xdxf_lines(document))


# ---- TBX 术语库展开（ADR-941） ----

# entered 是同步判定：概念、行、字数与
# 扫描字节全封顶（同 XDXF 10 万条/
# 1600 万字/64MiB），大术语库只取前部
# 概念。XML 整份解析，超封顶整份拒绝不
# 猜（同 XDXF 口径）；根不是 martif/tbx、
# ENTITY 声明拒绝（同大纲口径防实体膨
# 胀）。两代方言同认：旧代 martif/
# termEntry/langSet/tig·ntig、新代 tbx/
# conceptEntry/langSec/termSec（带命名
# 空间亦认，标签一律取 local 名）。文件
# 头 title 作卷首行，其余元数据（来源、
# 出版、修订记录）不进正文。每概念按语
# 言组序输出：术语行在前（termNote 词
# 性等附在术语行后，administrativeStatus
# 管理状态不进正文）、该语言组与术语级
# 的 descrip 定义/语境/例句与 note 在
# 后，概念级定义殿后；descrip 的
# subjectField/source 等元数据类型不进
# 正文，hi/ref 行内标记剥掉留文字、目标
# 属性不进正文。概念序保真不去重；只有
# 单个术语、没有释义也没有对应语术语的
# 概念跳过不冒充，整份无一概念合格回空
# （同 XDXF）；多语术语互为对应语本身
# 即释义，照收。
_MAX_TBX_ENTRIES = 100_000
_MAX_TBX_LINES = 100_000
_MAX_TBX_TEXT_CHARS = 16_000_000
_MAX_TBX_SCAN_BYTES = 64 * 1024 * 1024
_TBX_DESCRIP_TYPES = frozenset({"definition", "context", "example", "explanation"})
_TBX_SKIP_TERMNOTE_TYPES = frozenset({"administrativeStatus", "source", "termType"})


def _tbx_text(node: ElementTree.Element) -> str:
    """元素内全部文字压成一行（行内标记留文字）。"""
    return " ".join("".join(node.itertext()).split())


def _tbx_note_lines(container: ElementTree.Element) -> list[str]:
    """容器直属 descrip/note → 释义行（元数据类型跳过）。"""
    lines: list[str] = []
    for child in container:
        tag = _local_tag(child.tag).lower()
        if tag == "descripgrp":
            lines.extend(_tbx_note_lines(child))
        elif tag == "descrip":
            kind = (child.get("type") or "").strip()
            if kind and kind not in _TBX_DESCRIP_TYPES:
                continue
            text = _tbx_text(child)
            if text:
                lines.append(text)
        elif tag == "note":
            text = _tbx_text(child)
            if text:
                lines.append(text)
    return lines


def _tbx_entry_lines(entry: ElementTree.Element) -> list[str]:
    """一个概念 → 术语与释义行（不合格回空）。"""
    lines: list[str] = []
    terms = 0
    for lang in entry:
        if _local_tag(lang.tag).lower() not in ("langset", "langsec"):
            continue
        for group in lang:
            if _local_tag(group.tag).lower() not in ("tig", "ntig", "termsec"):
                continue
            term_node = None
            notes: list[str] = []
            for node in group.iter():
                tag = _local_tag(node.tag).lower()
                if tag == "term" and term_node is None:
                    term_node = node
                elif tag == "termnote":
                    kind = (node.get("type") or "").strip()
                    if kind in _TBX_SKIP_TERMNOTE_TYPES:
                        continue
                    text = _tbx_text(node)
                    if text:
                        notes.append(text)
            if term_node is None:
                continue
            term = _tbx_text(term_node)
            if not term:
                continue
            if notes:
                term = term + " · " + " · ".join(notes)
            lines.append(term)
            terms += 1
            lines.extend(_tbx_note_lines(group))
        lines.extend(_tbx_note_lines(lang))
    lines.extend(_tbx_note_lines(entry))
    if not terms or len(lines) < 2:
        return []
    return lines


def _tbx_lines(document: Path) -> list[str]:
    """一份 TBX 术语库 → 术语与释义行（坏文件回空）。"""
    try:
        data = read_bytes_limited(document, _MAX_TBX_SCAN_BYTES)
    except OSError:
        return []
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag).lower() not in ("martif", "tbx"):
        return []
    lines: list[str] = []
    total = 0
    has_entry = False

    def add(line: str) -> bool:
        nonlocal total
        if len(lines) >= _MAX_TBX_LINES:
            return False
        if total + len(line) > _MAX_TBX_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        return True

    for node in root.iter():
        if _local_tag(node.tag).lower() in ("martifheader", "tbxheader"):
            for sub in node.iter():
                if _local_tag(sub.tag).lower() == "title":
                    title = _tbx_text(sub)
                    if title:
                        add(title)
                    break
            break
    entries = 0
    for node in root.iter():
        if _local_tag(node.tag).lower() not in ("termentry", "conceptentry"):
            continue
        if entries >= _MAX_TBX_ENTRIES:
            break
        entry_lines = _tbx_entry_lines(node)
        if not entry_lines:
            continue
        stop = False
        for line in entry_lines:
            if not add(line):
                stop = True
                break
            has_entry = True
        entries += 1
        if stop:
            break
    return lines if has_entry else []


def _expand_tbx(document: Path) -> list[tuple[str, str]]:
    """展开 TBX 术语库 → [(text, URL)]。

    与 XDXF 同缓存口径（ADR-941）：术语
    与释义抽成单个纯文本 .txt 进
    typetype-import-tbx 缓存；坏文件/只
    有单个术语没有释义与对应语回 []，调
    用方按空包承接。只读本地文件。
    """
    if not document.name.lower().endswith(TBX_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-tbx")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "术语库", _tbx_lines(document))


# ---- TEI 学术文本展开（ADR-942） ----

# entered 是同步判定：行、字数与扫描字
# 节全封顶（同 TBX 10 万行/1600 万字/
# 64MiB），大语料只取前部。XML 整份解
# 析，超封顶整份拒绝不猜（同 TBX 口
# 径）；根不是 TEI/teiCorpus、ENTITY
# 声明拒绝（同大纲口径防实体膨胀）。
# teiHeader 只取 fileDesc 题名作卷首，
# 来源/版本/编码说明等其余元数据不进正
# 文。正文按 front/body/back 文档序走
# 块元素（head/p/l/ab/item/speaker/
# stage 等各成一行，表格 row 的 cell
# 以制表符连），行内标记剥掉留文字、
# ref 目标属性不进正文；编辑层不进正
# 文：note 注释、del 删除、fw 页眉页
# 脚、figDesc 图注说明跳过，choice 取
# 规范形（reg/corr/expan 优先）、app
# 校勘只取 lem 底本读法、subst 只剩
# add，lb/pb 版面里程碑作空格后按中文
# 无空格口径清洗（汉字/假名/谚文与中文
# 标点旁的空格去掉，英文词间空格保
# 留）。只有题名没有正文不认（同
# TBX）；块序保真不去重。
_MAX_TEI_LINES = 100_000
_MAX_TEI_TEXT_CHARS = 16_000_000
_MAX_TEI_SCAN_BYTES = 64 * 1024 * 1024
_TEI_BLOCKS = frozenset(
    {
        "head",
        "p",
        "l",
        "ab",
        "item",
        "speaker",
        "stage",
        "byline",
        "dateline",
        "salutation",
        "signed",
        "trailer",
        "titlepart",
    }
)
_TEI_SKIP = frozenset(
    {
        "note",
        "del",
        "fw",
        "figdesc",
        "graphic",
        "media",
        "binaryobject",
        "metamark",
        "index",
        "rdg",
        "witdetail",
        "teiheader",
    }
)
_TEI_CHOICE_PREFERRED = ("reg", "corr", "expan")


def _tei_clean(text: str) -> str:
    """空白压成单空格，中文相邻空格去掉。"""
    collapsed = " ".join(text.split())
    out: list[str] = []
    for index, char in enumerate(collapsed):
        if char == " " and out and index + 1 < len(collapsed):
            before, after = out[-1], collapsed[index + 1]

            def cjk(value: str) -> bool:
                return (
                    "\u3400" <= value <= "\u9fff"
                    or "\uf900" <= value <= "\ufaff"
                    or "\u3040" <= value <= "\u30ff"
                    or "\uac00" <= value <= "\ud7af"
                )

            if (
                cjk(before)
                or cjk(after)
                or after in "，。；：、？！）】」』·…"
                or before in "（【「『"
            ):
                continue
        out.append(char)
    return "".join(out)


def _tei_inline(node: ElementTree.Element) -> str:
    """块内行内文字（编辑层与嵌套块不进）。"""
    parts: list[str] = []

    def collect(current: ElementTree.Element) -> None:
        if current.text:
            parts.append(current.text)
        for child in current:
            tag = _local_tag(child.tag).lower()
            if tag in _TEI_SKIP or tag in _TEI_BLOCKS or tag == "row":
                pass
            elif tag == "choice":
                picked = None
                for wanted in _TEI_CHOICE_PREFERRED:
                    for candidate in child:
                        if _local_tag(candidate.tag).lower() == wanted:
                            picked = candidate
                            break
                    if picked is not None:
                        break
                if picked is None and len(child):
                    picked = child[0]
                if picked is not None:
                    collect(picked)
            elif tag == "app":
                for candidate in child:
                    if _local_tag(candidate.tag).lower() == "lem":
                        collect(candidate)
                        break
            elif tag in ("lb", "pb", "cb", "milestone"):
                parts.append(" ")
            elif tag in ("gap", "ptr", "anchor"):
                pass
            else:
                collect(child)
            if child.tail:
                parts.append(child.tail)

    collect(node)
    return _tei_clean("".join(parts))


def _tei_has_block(node: ElementTree.Element) -> bool:
    """子树里有没有块/表格行（跳过编辑层）。"""
    for child in node:
        tag = _local_tag(child.tag).lower()
        if tag in _TEI_SKIP:
            continue
        if tag in _TEI_BLOCKS or tag == "row" or _tei_has_block(child):
            return True
    return False


def _tei_lines(document: Path) -> list[str]:
    """一份 TEI 文本 → 题名与正文行（坏文件回空）。"""
    try:
        data = read_bytes_limited(document, _MAX_TEI_SCAN_BYTES)
    except OSError:
        return []
    root = _parse_outline_xml(data)
    if root is None:
        return []
    root_tag = _local_tag(root.tag).lower()
    if root_tag not in ("tei", "teicorpus"):
        return []
    lines: list[str] = []
    total = 0
    has_body = False

    def add(line: str, *, body: bool) -> bool:
        nonlocal total, has_body
        if not line:
            return True
        if len(lines) >= _MAX_TEI_LINES:
            return False
        if total + len(line) > _MAX_TEI_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        has_body = has_body or body
        return True

    def header_title(container: ElementTree.Element) -> str:
        for node in container:
            if _local_tag(node.tag).lower() != "teiheader":
                continue
            for sub in node.iter():
                if _local_tag(sub.tag).lower() == "titlestmt":
                    for title in sub:
                        if _local_tag(title.tag).lower() == "title":
                            return _tei_inline(title)
                    return ""
            return ""
        return ""

    def walk(node: ElementTree.Element) -> bool:
        tag = _local_tag(node.tag).lower()
        if tag in _TEI_SKIP:
            return True
        if tag == "row":
            cells = [
                _tei_inline(cell)
                for cell in node
                if _local_tag(cell.tag).lower() == "cell"
            ]
            return add("\t".join(cell for cell in cells if cell), body=True)
        if tag in _TEI_BLOCKS:
            if not add(_tei_inline(node), body=True):
                return False
            for child in node:
                child_tag = _local_tag(child.tag).lower()
                if (
                    child_tag in _TEI_BLOCKS
                    or child_tag == "row"
                    or _tei_has_block(child)
                ) and not walk(child):
                    return False
            return True
        if not _tei_has_block(node):
            return add(_tei_inline(node), body=True)
        for child in node:
            if not walk(child):
                return False
        return True

    def emit_unit(unit: ElementTree.Element) -> bool:
        if not add(header_title(unit), body=False):
            return False
        text_node = None
        for child in unit:
            if _local_tag(child.tag).lower() == "text":
                text_node = child
                break
        if text_node is None:
            for child in unit:
                if _local_tag(child.tag).lower() == "teiheader":
                    continue
                if not walk(child):
                    return False
            return True
        for child in text_node:
            if not walk(child):
                return False
        return True

    if root_tag == "tei":
        emit_unit(root)
    else:
        add(header_title(root), body=False)
        for child in root:
            if _local_tag(child.tag).lower() == "tei" and not emit_unit(child):
                break
    return lines if has_body else []


def _expand_tei(document: Path) -> list[tuple[str, str]]:
    """展开 TEI 学术文本 → [(text, URL)]。

    与 TBX 同缓存口径（ADR-942）：题名与
    正文抽成单个纯文本 .txt 进
    typetype-import-tei 缓存；坏文件/只
    有题名没有正文回 []，调用方按空包承
    接。只读本地文件。
    """
    if not document.name.lower().endswith(TEI_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-tei")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "学术文本", _tei_lines(document))


# ---- DITA 技术文档展开（ADR-943） ----

# entered 是同步判定：行、字数与扫描字
# 节全封顶（同 TEI 10 万行/1600 万字/
# 64MiB），大文档只取前部。XML 整份解
# 析，超封顶整份拒绝不猜（同 TEI 口
# 径）；根不是 DITA 主题/地图、ENTITY
# 声明拒绝（同大纲口径防实体膨胀）。
# 主题形（topic/concept/task/
# reference/glossentry/glossgroup/
# troubleshooting 等，含 class 带
# topic/topic 的特化根）：根 title 作
# 卷首，shortdesc/abstract 与 body 各
# 块（p/li/note/cmd/info/dt/dd/
# glossdef 等各成一行，表格 row 的
# entry 以制表符连，codeblock/pre/
# lines 保行）按文档序出，嵌套主题同
# 口径续走；prolog 元数据、titlealts
# 备选题名、related-links 导航、
# indexterm 索引词、draft-comment/
# required-cleanup 编辑标记、fn 脚
# 注、foreign/unknown 外来内容、图片
# 与 alt 不进正文，xref/link 只留链
# 文不带 href，menucascade 菜单链以
# 「 > 」连。地图形（map/bookmap，含
# class 带 map/map 的特化根）：根
# title/booktitle 作卷首，topicref/
# topichead/chapter 等引用只出
# navtitle 与 topicmeta 的 shortdesc
# （外链主题文件不跟随、不递归，同包
# 内不递归口径），keydef 键定义与
# reltable 关系表、bookmeta 与书单不
# 进正文。只有卷首题名没有正文/引用题
# 名不认（同 TEI）；块序保真不去重。
_MAX_DITA_LINES = 100_000
_MAX_DITA_TEXT_CHARS = 16_000_000
_MAX_DITA_SCAN_BYTES = 64 * 1024 * 1024
_DITA_TOPIC_ROOTS = frozenset(
    {
        "topic",
        "concept",
        "task",
        "reference",
        "glossentry",
        "glossgroup",
        "troubleshooting",
        "machinerytask",
        "learningcontent",
        "learningoverview",
        "learningassessment",
        "learningsummary",
        "learningplan",
    }
)
_DITA_MAP_ROOTS = frozenset({"map", "bookmap", "subjectscheme", "classificationmap"})
_DITA_BLOCKS = frozenset(
    {
        "title",
        "shortdesc",
        "abstract",
        "p",
        "li",
        "note",
        "cmd",
        "info",
        "stepresult",
        "choice",
        "dt",
        "dd",
        "pt",
        "pd",
        "glossterm",
        "glossdef",
        "desc",
        "lq",
    }
)
_DITA_PRE = frozenset({"codeblock", "pre", "lines", "msgblock", "screen"})
_DITA_REFS = frozenset(
    {
        "topicref",
        "topichead",
        "topicgroup",
        "chapter",
        "appendix",
        "part",
        "mapref",
        "glossref",
        "subjectdef",
    }
)
_DITA_SKIP = frozenset(
    {
        "prolog",
        "titlealts",
        "related-links",
        "indexterm",
        "indextermref",
        "draft-comment",
        "required-cleanup",
        "fn",
        "foreign",
        "unknown",
        "image",
        "object",
        "data",
        "data-about",
        "glossalt",
        "bookmeta",
        "reltable",
        "keydef",
        "topicmeta",
        "toc",
        "indexlist",
        "glossarylist",
        "tablelist",
        "figurelist",
        "booklist",
        "abbrevlist",
        "bibliolist",
        "trademarklist",
        "anchorref",
        "navref",
    }
)


def _dita_clean(text: str, *, attr: bool = False) -> str:
    """空白压成单空格；正文里汉字间折行空格去掉。

    属性值（navtitle）与汉字/英文间的作者
    空格保留（同 TEI 清洗的收窄口径：
    DITA 是作者排版源，空格多为有意）。
    """
    collapsed = " ".join(text.split())
    if attr:
        return collapsed
    out: list[str] = []
    for index, char in enumerate(collapsed):
        if char == " " and out and index + 1 < len(collapsed):
            before, after = out[-1], collapsed[index + 1]

            def cjk(value: str) -> bool:
                return (
                    "\u3400" <= value <= "\u9fff"
                    or "\uf900" <= value <= "\ufaff"
                    or "\u3040" <= value <= "\u30ff"
                    or "\uac00" <= value <= "\ud7af"
                )

            if (
                (cjk(before) and cjk(after))
                or after in "，。；：、？！）】」』·…"
                or before in "（【「『"
            ):
                continue
        out.append(char)
    return "".join(out)


def _dita_inline(node: ElementTree.Element) -> str:
    """块内行内文字（元数据/导航/嵌套块不进）。"""
    parts: list[str] = []

    def collect(current: ElementTree.Element) -> None:
        if current.text:
            parts.append(current.text)
        for child in current:
            tag = _local_tag(child.tag).lower()
            if (
                tag in _DITA_SKIP
                or tag in _DITA_BLOCKS
                or tag in _DITA_PRE
                or tag in _DITA_REFS
                or tag in ("row", "strow", "sthead")
            ):
                pass
            elif tag == "menucascade":
                labels = [
                    _dita_inline(item)
                    for item in child
                    if _local_tag(item.tag).lower() == "uicontrol"
                ]
                parts.append(" > ".join(label for label in labels if label))
            else:
                collect(child)
            if child.tail:
                parts.append(child.tail)

    collect(node)
    return _dita_clean("".join(parts))


def _dita_cell_text(node: ElementTree.Element) -> str:
    """表格格文字（格内块以空格连，不丢段）。"""
    parts = [_dita_inline(node)]
    for child in node:
        tag = _local_tag(child.tag).lower()
        if tag in _DITA_SKIP:
            continue
        if tag in _DITA_BLOCKS or tag in _DITA_PRE or _dita_has_block(child):
            parts.append(_dita_cell_text(child))
    return _dita_clean(" ".join(part for part in parts if part))


def _dita_has_block(node: ElementTree.Element) -> bool:
    """子树里有没有块/表格行/引用（跳过元数据）。"""
    for child in node:
        tag = _local_tag(child.tag).lower()
        if tag in _DITA_SKIP:
            continue
        if (
            tag in _DITA_BLOCKS
            or tag in _DITA_PRE
            or tag in _DITA_REFS
            or tag in ("row", "strow", "sthead")
            or _dita_has_block(child)
        ):
            return True
    return False


def _dita_lines(document: Path) -> list[str]:
    """一份 DITA 文档 → 题名与正文行（坏文件回空）。"""
    try:
        data = read_bytes_limited(document, _MAX_DITA_SCAN_BYTES)
    except OSError:
        return []
    root = _parse_outline_xml(data)
    if root is None:
        return []
    root_tag = _local_tag(root.tag).lower()
    class_tokens = (root.get("class") or "").split()
    is_map = root_tag in _DITA_MAP_ROOTS or "map/map" in class_tokens
    if not is_map and root_tag not in _DITA_TOPIC_ROOTS:
        if "topic/topic" not in class_tokens:
            return []
    lines: list[str] = []
    total = 0
    has_body = False

    def add(line: str, *, body: bool) -> bool:
        nonlocal total, has_body
        if not line:
            return True
        if len(lines) >= _MAX_DITA_LINES:
            return False
        if total + len(line) > _MAX_DITA_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        has_body = has_body or body
        return True

    def ref_lines(node: ElementTree.Element) -> bool:
        nav = _dita_clean(node.get("navtitle") or "", attr=True)
        short = ""
        for child in node:
            if _local_tag(child.tag).lower() != "topicmeta":
                continue
            for meta in child:
                meta_tag = _local_tag(meta.tag).lower()
                if meta_tag == "navtitle" and not nav:
                    nav = _dita_inline(meta)
                elif meta_tag == "linktext" and not nav:
                    nav = _dita_inline(meta)
                elif meta_tag == "shortdesc" and not short:
                    short = _dita_inline(meta)
        if not add(nav, body=True):
            return False
        if short and short != nav and not add(short, body=True):
            return False
        for child in node:
            if not walk(child):
                return False
        return True

    def walk(node: ElementTree.Element) -> bool:
        tag = _local_tag(node.tag).lower()
        if tag in _DITA_SKIP:
            return True
        if tag in _DITA_REFS:
            return ref_lines(node)
        if tag in ("row", "strow", "sthead"):
            cells = [
                _dita_cell_text(cell)
                for cell in node
                if _local_tag(cell.tag).lower() in ("entry", "stentry")
            ]
            return add("\t".join(cell for cell in cells if cell), body=True)
        if tag in _DITA_PRE:
            for raw in "".join(node.itertext()).splitlines():
                if not add(raw.strip(), body=True):
                    return False
            return True
        if tag in _DITA_BLOCKS:
            if not add(_dita_inline(node), body=tag != "glossterm"):
                return False
            for child in node:
                child_tag = _local_tag(child.tag).lower()
                if (
                    child_tag in _DITA_BLOCKS
                    or child_tag in _DITA_PRE
                    or child_tag in _DITA_REFS
                    or child_tag in ("row", "strow", "sthead")
                    or _dita_has_block(child)
                ) and not walk(child):
                    return False
            return True
        if not _dita_has_block(node):
            return add(_dita_inline(node), body=True)
        for child in node:
            if not walk(child):
                return False
        return True

    for child in root:
        tag = _local_tag(child.tag).lower()
        if tag == "title":
            add(_dita_inline(child), body=False)
            break
        if tag == "booktitle":
            for sub in child:
                if _local_tag(sub.tag).lower() == "mainbooktitle":
                    add(_dita_inline(sub), body=False)
                    break
            break
    for child in root:
        if _local_tag(child.tag).lower() in ("title", "booktitle"):
            continue
        if not walk(child):
            break
    return lines if has_body else []


def _expand_dita(document: Path) -> list[tuple[str, str]]:
    """展开 DITA 技术文档 → [(text, URL)]。

    与 TEI 同缓存口径（ADR-943）：题名与
    正文抽成单个纯文本 .txt 进
    typetype-import-dita 缓存；坏文件/只
    有题名没有正文回 []，调用方按空包承
    接。只读本地文件，地图外链主题不跟
    随。
    """
    if not document.name.lower().endswith(DITA_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-dita")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "技术文档", _dita_lines(document))


# ---- JATS 期刊论文展开（ADR-944） ----

# entered 是同步判定：行、字数与扫描字
# 节全封顶（同 DITA 10 万行/1600 万字/
# 64MiB），大论文只取前部。XML 整份解
# 析，超封顶整份拒绝不猜（同 DITA 口
# 径）；根不是 article/book、ENTITY
# 声明拒绝（同大纲口径防实体膨胀）。
# front 只取 article-title/book-title
# 作卷首与 abstract 摘要块，journal-
# meta/contrib-group/aff/history/
# permissions/kwd-group 等期刊作者元
# 数据不进正文。正文按 body/back 文档
# 序走块元素（sec title/p/list-item/
# label/term/def/引文 citation 等各成
# 一行，表格 tr 的 td/th 以制表符连，
# preformat/code 保行），行内标记剥掉
# 留文字、xref/ext-link 只留链文不带
# href；fn 脚注、graphic/media 图与
# 媒体、tex-math/MathML 公式源、
# supplementary-material 附件说明不进
# 正文，sub-article/response 附属篇
# 同口径续走。只有题名/标题没有正文段
# 落不认（同 DITA）；块序保真不去重。
_MAX_JATS_LINES = 100_000
_MAX_JATS_TEXT_CHARS = 16_000_000
_MAX_JATS_SCAN_BYTES = 64 * 1024 * 1024
_JATS_BLOCKS = frozenset(
    {
        "title",
        "subtitle",
        "p",
        "label",
        "list-item",
        "term",
        "def",
        "mixed-citation",
        "element-citation",
        "nlm-citation",
        "speech",
        "verse-line",
    }
)
_JATS_PRE = frozenset({"preformat", "code"})
_JATS_SKIP = frozenset(
    {
        "journal-meta",
        "contrib-group",
        "aff",
        "author-notes",
        "history",
        "permissions",
        "kwd-group",
        "funding-group",
        "counts",
        "custom-meta-group",
        "conference",
        "fn",
        "graphic",
        "inline-graphic",
        "media",
        "inline-media",
        "tex-math",
        "math",
        "inline-formula",
        "disp-formula",
        "supplementary-material",
        "related-article",
        "related-object",
        "self-uri",
        "product",
        "trans-title-group",
        "article-categories",
        "pub-date",
        "volume",
        "issue",
        "fpage",
        "lpage",
        "elocation-id",
        "article-id",
        "book-id",
        "isbn",
        "issn",
        "publisher",
    }
)
_JATS_META = frozenset(
    {"front", "article-meta", "book-meta", "front-stub", "book-part-meta"}
)


def _jats_clean(text: str) -> str:
    """空白压成单空格；汉字间折行空格去掉。

    汉字与英文间的作者空格保留（同 DITA
    清洗口径：JATS 是作者排版源）。
    """
    collapsed = " ".join(text.split())
    out: list[str] = []
    for index, char in enumerate(collapsed):
        if char == " " and out and index + 1 < len(collapsed):
            before, after = out[-1], collapsed[index + 1]

            def cjk(value: str) -> bool:
                return (
                    "\u3400" <= value <= "\u9fff"
                    or "\uf900" <= value <= "\ufaff"
                    or "\u3040" <= value <= "\u30ff"
                    or "\uac00" <= value <= "\ud7af"
                )

            if (
                (cjk(before) and cjk(after))
                or after in "，。；：、？！）】」』·…"
                or before in "（【「『"
            ):
                continue
        out.append(char)
    return "".join(out)


def _jats_inline(node: ElementTree.Element) -> str:
    """块内行内文字（元数据/公式/嵌套块不进）。"""
    parts: list[str] = []

    def collect(current: ElementTree.Element) -> None:
        if current.text:
            parts.append(current.text)
        for child in current:
            tag = _local_tag(child.tag).lower()
            if (
                tag in _JATS_SKIP
                or tag in _JATS_BLOCKS
                or tag in _JATS_PRE
                or tag == "tr"
            ):
                pass
            elif tag == "break":
                parts.append(" ")
            else:
                collect(child)
            if child.tail:
                parts.append(child.tail)

    collect(node)
    return _jats_clean("".join(parts))


def _jats_cell_text(node: ElementTree.Element) -> str:
    """表格格文字（格内块以空格连，不丢段）。"""
    parts = [_jats_inline(node)]
    for child in node:
        tag = _local_tag(child.tag).lower()
        if tag in _JATS_SKIP:
            continue
        if tag in _JATS_BLOCKS or tag in _JATS_PRE or _jats_has_block(child):
            parts.append(_jats_cell_text(child))
    return _jats_clean(" ".join(part for part in parts if part))


def _jats_has_block(node: ElementTree.Element) -> bool:
    """子树里有没有块/表格行（跳过元数据）。"""
    for child in node:
        tag = _local_tag(child.tag).lower()
        if tag in _JATS_SKIP or tag in _JATS_META:
            continue
        if (
            tag in _JATS_BLOCKS
            or tag in _JATS_PRE
            or tag == "tr"
            or _jats_has_block(child)
        ):
            return True
    return False


def _jats_lines(document: Path) -> list[str]:
    """一份 JATS 论文 → 题名与正文行（坏文件回空）。"""
    try:
        data = read_bytes_limited(document, _MAX_JATS_SCAN_BYTES)
    except OSError:
        return []
    root = _parse_outline_xml(data)
    if root is None:
        return []
    if _local_tag(root.tag).lower() not in ("article", "book"):
        return []
    lines: list[str] = []
    total = 0
    has_body = False

    def add(line: str, *, body: bool) -> bool:
        nonlocal total, has_body
        if not line:
            return True
        if len(lines) >= _MAX_JATS_LINES:
            return False
        if total + len(line) > _MAX_JATS_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        has_body = has_body or body
        return True

    def walk(node: ElementTree.Element) -> bool:
        tag = _local_tag(node.tag).lower()
        if tag in _JATS_SKIP:
            return True
        if tag in _JATS_META:
            return meta_lines(node)
        if tag == "tr":
            cells = [
                _jats_cell_text(cell)
                for cell in node
                if _local_tag(cell.tag).lower() in ("td", "th")
            ]
            return add("\t".join(cell for cell in cells if cell), body=True)
        if tag in _JATS_PRE:
            for raw in "".join(node.itertext()).splitlines():
                if not add(raw.strip(), body=True):
                    return False
            return True
        if tag in _JATS_BLOCKS:
            if not add(
                _jats_inline(node),
                body=tag not in ("title", "subtitle", "label", "term"),
            ):
                return False
            for child in node:
                child_tag = _local_tag(child.tag).lower()
                if (
                    child_tag in _JATS_BLOCKS
                    or child_tag in _JATS_PRE
                    or child_tag == "tr"
                    or _jats_has_block(child)
                ) and not walk(child):
                    return False
            return True
        if not _jats_has_block(node):
            return add(_jats_inline(node), body=True)
        for child in node:
            if not walk(child):
                return False
        return True

    def meta_lines(node: ElementTree.Element) -> bool:
        for child in node:
            tag = _local_tag(child.tag).lower()
            if tag in ("article-meta", "book-meta", "front-stub", "book-part-meta"):
                if not meta_lines(child):
                    return False
            elif tag in ("title-group", "book-title-group"):
                for sub in child:
                    if _local_tag(sub.tag).lower() in (
                        "article-title",
                        "book-title",
                        "title",
                    ) and not add(_jats_inline(sub), body=False):
                        return False
            elif tag in ("abstract", "trans-abstract"):
                for sub in child:
                    if not walk(sub):
                        return False
                if not len(child) and not add(_jats_inline(child), body=True):
                    return False
        return True

    for child in root:
        if not walk(child):
            break
    return lines if has_body else []


def _expand_jats(document: Path) -> list[tuple[str, str]]:
    """展开 JATS 期刊论文 → [(text, URL)]。

    与 DITA 同缓存口径（ADR-944）：题名
    与正文抽成单个纯文本 .txt 进
    typetype-import-jats 缓存；坏文件/只
    有题名没有正文回 []，调用方按空包承
    接。只读本地文件。
    """
    if not document.name.lower().endswith(JATS_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-jats")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "期刊论文", _jats_lines(document))


# ---- DocBook 文档展开（ADR-945） ----

# entered 是同步判定：行、字数与扫描字
# 节全封顶（同 JATS 10 万行/1600 万字/
# 64MiB），大文档只取前部。XML 整份解
# 析，超封顶整份拒绝不猜（同 JATS 口
# 径）；根不是 DocBook 文档根（book/
# article/chapter/section/part/
# preface/appendix/refentry/set/
# bibliography/glossary 等）、ENTITY
# 声明拒绝（同大纲口径防实体膨胀）。
# DocBook 5 命名空间形与 DocBook 4 无
# 命名空间形同认，标签一律取 local
# 名。info（及 DocBook 4 的 *info）只
# 取 title/subtitle 作卷首与 abstract
# 摘要块，authorgroup/author/editor/
# copyright/keywordset 等作者出版元数
# 据不进正文。正文按文档序走块元素
# （title/para/simpara/listitem/
# term/member 等各成一行，表格 row
# 的 entry（及 HTML 形 tr 的 td/th）
# 以制表符连、格内段落空格连，
# programlisting/screen/
# literallayout/synopsis 保行，note/
# warning 等提示框题名与段落同口径
# 走），行内标记（emphasis/literal/
# code 等）剥掉留文字、link/ulink/
# xref 只留链文不带 href；footnote
# 脚注、indexterm 索引词、remark 编
# 者注、graphic/mediaobject 图与媒
# 体、equation 公式源、toc 目录不进
# 正文。只有题名/标题没有正文段落不
# 认（同 JATS）；块序保真不去重。
_MAX_DOCBOOK_LINES = 100_000
_MAX_DOCBOOK_TEXT_CHARS = 16_000_000
_MAX_DOCBOOK_SCAN_BYTES = 64 * 1024 * 1024
_DOCBOOK_ROOTS = frozenset(
    {
        "book",
        "set",
        "article",
        "chapter",
        "part",
        "preface",
        "appendix",
        "section",
        "sect1",
        "sect2",
        "sect3",
        "sect4",
        "sect5",
        "simplesect",
        "refentry",
        "bibliography",
        "glossary",
        "index",
        "dedication",
        "colophon",
        "acknowledgements",
    }
)
_DOCBOOK_BLOCKS = frozenset(
    {
        "title",
        "subtitle",
        "bridgehead",
        "para",
        "simpara",
        "listitem",
        "term",
        "member",
        "seg",
        "segtitle",
        "glossterm",
        "refname",
        "refpurpose",
        "attribution",
        "line",
    }
)
_DOCBOOK_HEADINGS = frozenset(
    {"title", "subtitle", "bridgehead", "term", "segtitle", "glossterm", "refname"}
)
_DOCBOOK_PRE = frozenset({"programlisting", "screen", "literallayout", "synopsis"})
_DOCBOOK_SKIP = frozenset(
    {
        "footnote",
        "indexterm",
        "remark",
        "comment",
        "graphic",
        "inlinegraphic",
        "imagedata",
        "mediaobject",
        "inlinemediaobject",
        "equation",
        "informalequation",
        "inlineequation",
        "toc",
        "lot",
        "authorgroup",
        "author",
        "editor",
        "othercredit",
        "affiliation",
        "revhistory",
        "keywordset",
        "subjectset",
        "copyright",
        "biblioset",
        "titleabbrev",
        "objectinfo",
    }
)
_DOCBOOK_META = frozenset(
    {
        "info",
        "bookinfo",
        "articleinfo",
        "chapterinfo",
        "sectioninfo",
        "partinfo",
        "prefaceinfo",
        "appendixinfo",
        "refentryinfo",
        "setinfo",
        "docinfo",
        "bibliographyinfo",
        "glossaryinfo",
        "indexinfo",
        "dedicationinfo",
        "colophoninfo",
        "sect1info",
        "sect2info",
        "sect3info",
        "sect4info",
        "sect5info",
        "simplesectinfo",
    }
)


def _docbook_clean(text: str) -> str:
    """空白压成单空格；汉字间折行空格去掉。

    汉字与英文间的作者空格保留（同 JATS
    清洗口径：DocBook 是作者排版源）。
    """
    collapsed = " ".join(text.split())
    out: list[str] = []
    for index, char in enumerate(collapsed):
        if char == " " and out and index + 1 < len(collapsed):
            before, after = out[-1], collapsed[index + 1]

            def cjk(value: str) -> bool:
                return (
                    "\u3400" <= value <= "\u9fff"
                    or "\uf900" <= value <= "\ufaff"
                    or "\u3040" <= value <= "\u30ff"
                    or "\uac00" <= value <= "\ud7af"
                )

            if (
                (cjk(before) and cjk(after))
                or after in "，。；：、？！）】」』·…"
                or before in "（【「『"
            ):
                continue
        out.append(char)
    return "".join(out)


def _docbook_inline(node: ElementTree.Element) -> str:
    """块内行内文字（元数据/脚注/嵌套块不进）。"""
    parts: list[str] = []

    def collect(current: ElementTree.Element) -> None:
        if current.text:
            parts.append(current.text)
        for child in current:
            tag = _local_tag(child.tag).lower()
            if (
                tag in _DOCBOOK_SKIP
                or tag in _DOCBOOK_META
                or tag in _DOCBOOK_BLOCKS
                or tag in _DOCBOOK_PRE
                or tag in ("row", "tr")
            ):
                pass
            else:
                collect(child)
            if child.tail:
                parts.append(child.tail)

    collect(node)
    return _docbook_clean("".join(parts))


def _docbook_cell_text(node: ElementTree.Element) -> str:
    """表格格文字（格内块以空格连，不丢段）。"""
    parts = [_docbook_inline(node)]
    for child in node:
        tag = _local_tag(child.tag).lower()
        if tag in _DOCBOOK_SKIP or tag in _DOCBOOK_META:
            continue
        if tag in _DOCBOOK_BLOCKS or tag in _DOCBOOK_PRE or _docbook_has_block(child):
            parts.append(_docbook_cell_text(child))
    return _docbook_clean(" ".join(part for part in parts if part))


def _docbook_has_block(node: ElementTree.Element) -> bool:
    """子树里有没有块/表格行（跳过元数据）。"""
    for child in node:
        tag = _local_tag(child.tag).lower()
        if tag in _DOCBOOK_SKIP or tag in _DOCBOOK_META:
            continue
        if (
            tag in _DOCBOOK_BLOCKS
            or tag in _DOCBOOK_PRE
            or tag in ("row", "tr")
            or _docbook_has_block(child)
        ):
            return True
    return False


def _docbook_lines(document: Path) -> list[str]:
    """一份 DocBook 文档 → 题名与正文行（坏文件回空）。"""
    try:
        data = read_bytes_limited(document, _MAX_DOCBOOK_SCAN_BYTES)
    except OSError:
        return []
    root = _parse_outline_xml(data)
    if root is None:
        return []
    if _local_tag(root.tag).lower() not in _DOCBOOK_ROOTS:
        return []
    lines: list[str] = []
    total = 0
    has_body = False

    def add(line: str, *, body: bool) -> bool:
        nonlocal total, has_body
        if not line:
            return True
        if len(lines) >= _MAX_DOCBOOK_LINES:
            return False
        if total + len(line) > _MAX_DOCBOOK_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        has_body = has_body or body
        return True

    def walk(node: ElementTree.Element) -> bool:
        tag = _local_tag(node.tag).lower()
        if tag in _DOCBOOK_SKIP:
            return True
        if tag in _DOCBOOK_META:
            return meta_lines(node)
        if tag in ("row", "tr"):
            cells = [
                _docbook_cell_text(cell)
                for cell in node
                if _local_tag(cell.tag).lower() in ("entry", "td", "th")
            ]
            return add("\t".join(cell for cell in cells if cell), body=True)
        if tag in _DOCBOOK_PRE:
            for raw in "".join(node.itertext()).splitlines():
                if not add(raw.strip(), body=True):
                    return False
            return True
        if tag in _DOCBOOK_BLOCKS:
            if not add(
                _docbook_inline(node),
                body=tag not in _DOCBOOK_HEADINGS,
            ):
                return False
            for child in node:
                child_tag = _local_tag(child.tag).lower()
                if (
                    child_tag in _DOCBOOK_BLOCKS
                    or child_tag in _DOCBOOK_PRE
                    or child_tag in ("row", "tr")
                    or _docbook_has_block(child)
                ) and not walk(child):
                    return False
            return True
        if not _docbook_has_block(node):
            return add(_docbook_inline(node), body=True)
        for child in node:
            if not walk(child):
                return False
        return True

    def meta_lines(node: ElementTree.Element) -> bool:
        for child in node:
            tag = _local_tag(child.tag).lower()
            if tag in ("title", "subtitle"):
                if not add(_docbook_inline(child), body=False):
                    return False
            elif tag == "abstract":
                for sub in child:
                    if not walk(sub):
                        return False
                if not len(child) and not add(_docbook_inline(child), body=True):
                    return False
        return True

    for child in root:
        if not walk(child):
            break
    return lines if has_body else []


def _expand_docbook(document: Path) -> list[tuple[str, str]]:
    """展开 DocBook 文档 → [(text, URL)]。

    与 JATS 同缓存口径（ADR-945）：题名
    与正文抽成单个纯文本 .txt 进
    typetype-import-docbook 缓存；坏文
    件/只有题名没有正文回 []，调用方按
    空包承接。只读本地文件。
    """
    if not document.name.lower().endswith(DOCBOOK_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-docbook")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(
        document, cache, "DocBook 文档", _docbook_lines(document)
    )


# ---- AbiWord 文档展开（ADR-946） ----

# entered 是同步判定：行、字数与扫描字
# 节全封顶（同 DocBook 10 万行/1600 万
# 字/64MiB），大文档只取前部。XML 整份
# 解析，超封顶整份拒绝不猜；.zabw 先
# gzip 有界解压（解出超封顶整份拒绝，
# 防解压膨胀）。根不是 abiword、ENTITY
# 声明拒绝（同大纲口径防实体膨胀）。
# metadata 只取 dc.title 作卷首，
# dc.creator 等作者元数据不进正文；
# styles/lists/pagesize/data（图片
# base64）/history 不进正文。正文按文
# 档序走 section 里的 p 段落（c 字符
# 运行、a 链接只留链文、br 断行），表
# 格 table 的 cell 按 props 的
# top-attach 分行、格内段落空格连、行
# 内格以制表符连；footnote/endnote
# 脚注尾注、field 页码域、bookmark
# 书签、image/math 图与公式不进正文；
# 页眉页脚 section 不进正文。汉字间折
# 行空格去掉而作者空格保留（复用
# DocBook 清洗单点）。只有题名没有正文
# 段落不认；块序保真不去重。
_MAX_ABIWORD_LINES = 100_000
_MAX_ABIWORD_TEXT_CHARS = 16_000_000
_MAX_ABIWORD_SCAN_BYTES = 64 * 1024 * 1024
_ABIWORD_SKIP = frozenset(
    {
        "styles",
        "lists",
        "pagesize",
        "data",
        "history",
        "footnote",
        "endnote",
        "field",
        "bookmark",
        "image",
        "math",
        "embed",
        "revision",
        "metadata",
    }
)


def _abiword_inline(node: ElementTree.Element) -> str:
    """段内行内文字（脚注/域/嵌套表不进，br 断行）。"""
    parts: list[str] = []

    def collect(current: ElementTree.Element) -> None:
        if current.text:
            parts.append(current.text)
        for child in current:
            tag = _local_tag(child.tag).lower()
            if tag == "br":
                parts.append("\n")
            elif tag in _ABIWORD_SKIP or tag in ("table", "cell", "p"):
                pass
            else:
                collect(child)
            if child.tail:
                parts.append(child.tail)

    collect(node)
    lines = [_docbook_clean(part) for part in "".join(parts).split("\n")]
    return "\n".join(line for line in lines if line)


def _abiword_cell_text(node: ElementTree.Element) -> str:
    """表格格文字（格内段落/嵌套表行空格连，不丢段）。"""
    parts: list[str] = []
    for child in node:
        tag = _local_tag(child.tag).lower()
        if tag in _ABIWORD_SKIP:
            continue
        if tag == "p":
            parts.append(_abiword_inline(child).replace("\n", " "))
        elif tag == "table":
            parts.extend(_abiword_table_rows(child))
        elif _abiword_has_block(child):
            parts.append(_abiword_cell_text(child))
    if not parts:
        parts.append(_abiword_inline(node).replace("\n", " "))
    return _docbook_clean(" ".join(part for part in parts if part))


def _abiword_top_attach(cell: ElementTree.Element) -> int | None:
    """cell 的行号（props 的 top-attach；没有回 None）。"""
    for part in cell.get("props", "").split(";"):
        key, sep, value = part.partition(":")
        if sep and key.strip() == "top-attach":
            try:
                return int(value.strip())
            except ValueError:
                return None
    return None


def _abiword_table_rows(node: ElementTree.Element) -> list[str]:
    """表格 → 行文本（同 top-attach 的格制表符连）。"""
    rows: list[str] = []
    current: list[str] = []
    current_top: int | None = None
    for cell in node:
        if _local_tag(cell.tag).lower() != "cell":
            continue
        top = _abiword_top_attach(cell)
        if current and (top is None or top != current_top):
            rows.append("\t".join(part for part in current if part))
            current = []
        current_top = top
        current.append(_abiword_cell_text(cell))
    if current:
        rows.append("\t".join(part for part in current if part))
    return [row for row in rows if row]


def _abiword_has_block(node: ElementTree.Element) -> bool:
    """子树里有没有段落/表格（跳过元数据与脚注）。"""
    for child in node:
        tag = _local_tag(child.tag).lower()
        if tag in _ABIWORD_SKIP:
            continue
        if tag in ("p", "table") or _abiword_has_block(child):
            return True
    return False


def _abiword_lines(document: Path) -> list[str]:
    """一份 AbiWord 文档 → 题名与正文行（坏文件回空）。"""
    try:
        data = read_bytes_limited(document, _MAX_ABIWORD_SCAN_BYTES)
    except OSError:
        return []
    if document.name.lower().endswith(".zabw"):
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as source:
                data = source.read(_MAX_ABIWORD_SCAN_BYTES + 1)
        except (OSError, EOFError, zlib.error):
            return []
        if len(data) > _MAX_ABIWORD_SCAN_BYTES:
            return []
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag).lower() != "abiword":
        return []
    lines: list[str] = []
    total = 0
    has_body = False

    def add(line: str, *, body: bool) -> bool:
        nonlocal total, has_body
        if not line:
            return True
        if len(lines) >= _MAX_ABIWORD_LINES:
            return False
        if total + len(line) > _MAX_ABIWORD_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        has_body = has_body or body
        return True

    for child in root:
        if _local_tag(child.tag).lower() != "metadata":
            continue
        for entry in child:
            if _local_tag(entry.tag).lower() == "m" and (
                entry.get("key", "").strip().lower() == "dc.title"
            ):
                add(_docbook_clean("".join(entry.itertext())), body=False)

    def walk(node: ElementTree.Element) -> bool:
        tag = _local_tag(node.tag).lower()
        if tag in _ABIWORD_SKIP:
            return True
        if tag == "section" and node.get("type", "").strip().lower() in (
            "header",
            "footer",
            "hdrftr",
        ):
            return True
        if tag == "table":
            for row in _abiword_table_rows(node):
                if not add(row, body=True):
                    return False
            return True
        if tag == "p":
            for line in _abiword_inline(node).splitlines():
                if not add(line, body=True):
                    return False
            for child in node:
                if _local_tag(child.tag).lower() == "table" and not walk(child):
                    return False
            return True
        if not _abiword_has_block(node):
            if tag == "section":
                return True
            return add(_abiword_inline(node).replace("\n", " "), body=True)
        for child in node:
            if not walk(child):
                return False
        return True

    for child in root:
        if not walk(child):
            break
    return lines if has_body else []


def _expand_abiword(document: Path) -> list[tuple[str, str]]:
    """展开 AbiWord 文档 → [(text, URL)]。

    与 DocBook 同缓存口径（ADR-946）：题
    名与正文抽成单个纯文本 .txt 进
    typetype-import-abiword 缓存；坏文
    件/只有题名没有正文回 []，调用方按
    空包承接。只读本地文件。
    """
    if not document.name.lower().endswith(ABIWORD_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-abiword")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(
        document, cache, "AbiWord 文档", _abiword_lines(document)
    )


# ---- GraphML 图展开（ADR-947） ----

# entered 是同步判定：行、字数与扫描字
# 节全封顶（同 AbiWord 10 万行/1600 万
# 字/64MiB），大图只取前部。XML 整份解
# 析，超封顶整份拒绝不猜；根不是
# graphml、ENTITY 声明拒绝（同大纲口
# 径防实体膨胀）。key 声明把 data 的
# key 映射到 attr.name：图级 title/
# name 作卷首，节点 label/name/title
# 作节点行、description/comment/note
# 随节点行之后，边 label/name/title
# 与两端节点标签拼关系行；yEd 的
# y:NodeLabel/y:EdgeLabel 同认（无
# key 声明也认）。数值/布尔类型属性、
# 颜色坐标等非文本属性、未声明 key 的
# data、locator 外链不进正文；key 的
# default 值在元素缺该 data 时作回落。
# 嵌套图（node 里的 graph）按文档序
# 走，hyperedge 端点标签顿号连。汉字
# 间折行空格去掉而作者空格保留（复用
# DocBook 清洗单点）。只有图题没有节
# 点/边标签不认；文档序保真不去重。
_MAX_GRAPHML_LINES = 100_000
_MAX_GRAPHML_TEXT_CHARS = 16_000_000
_MAX_GRAPHML_SCAN_BYTES = 64 * 1024 * 1024
_GRAPHML_LABEL_NAMES = frozenset({"label", "name", "title", "text"})
_GRAPHML_NOTE_NAMES = frozenset({"description", "comment", "note", "desc"})
_GRAPHML_NON_TEXT_TYPES = frozenset({"int", "long", "float", "double", "boolean"})


def _graphml_data_values(
    node: ElementTree.Element,
    keys: dict[str, tuple[str, str, str]],
    names: frozenset,
) -> list[str]:
    """元素 data 里 attr.name 在 names 内的文本值（文档序）。"""
    values: list[str] = []
    seen_keys: set[str] = set()
    for child in node:
        if _local_tag(child.tag).lower() != "data":
            continue
        key_id = child.get("key", "")
        seen_keys.add(key_id)
        _scope, attr_name, attr_type = keys.get(key_id, ("", "", ""))
        # data 里嵌 yEd 图形元素时只取标签子元素，不取坐标等；
        # 图形 key 无 attr.name，标签子元素本身即认（只进 label 组）。
        label_parts = [
            "".join(desc.itertext())
            for desc in child.iter()
            if _local_tag(desc.tag).lower() in ("nodelabel", "edgelabel")
        ]
        if label_parts:
            if names is not _GRAPHML_LABEL_NAMES:
                continue
        elif attr_name not in names or attr_type in _GRAPHML_NON_TEXT_TYPES:
            continue
        raw = " ".join(label_parts) if label_parts else "".join(child.itertext())
        value = _docbook_clean(raw)
        if value:
            values.append(value)
    for key_id, (_scope, attr_name, attr_type) in keys.items():
        if key_id in seen_keys or attr_name not in names:
            continue
        if attr_type in _GRAPHML_NON_TEXT_TYPES:
            continue
        # default 回落只认与元素同 scope 的声明，调用方按 scope 过滤。
        values.append("\x00default:" + key_id)
    return values


def _graphml_lines(document: Path) -> list[str]:
    """一份 GraphML 图 → 图题与节点/边标签行（坏文件回空）。"""
    try:
        data = read_bytes_limited(document, _MAX_GRAPHML_SCAN_BYTES)
    except OSError:
        return []
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag).lower() != "graphml":
        return []
    # key id → (for, attr.name, attr.type)；default 值另存。
    keys: dict[str, tuple[str, str, str]] = {}
    defaults: dict[str, str] = {}
    for child in root:
        if _local_tag(child.tag).lower() != "key":
            continue
        key_id = child.get("id", "")
        if not key_id:
            continue
        keys[key_id] = (
            child.get("for", "").strip().lower(),
            child.get("attr.name", "").strip().lower(),
            child.get("attr.type", "").strip().lower(),
        )
        for sub in child:
            if _local_tag(sub.tag).lower() == "default":
                defaults[key_id] = _docbook_clean("".join(sub.itertext()))

    def values(node: ElementTree.Element, scope: str, names: frozenset) -> list[str]:
        scoped = {
            key_id: meta
            for key_id, meta in keys.items()
            if meta[0] in (scope, "all", "")
        }
        raw_values = _graphml_data_values(node, scoped, names)
        present = [v for v in raw_values if not v.startswith("\x00default:")]
        if present:
            return present
        out: list[str] = []
        for value in raw_values:
            fallback = defaults.get(value[len("\x00default:") :], "")
            if fallback:
                out.append(fallback)
        # yEd 标签也可能直接挂在 node/edge 的 data 外层图形里，
        # _graphml_data_values 已覆盖 data 内层；此处不重复扫。
        return out

    # 节点 id → 首个标签（边关系行拼两端用；嵌套图节点同表）。
    node_labels: dict[str, str] = {}
    for node in root.iter():
        if _local_tag(node.tag).lower() != "node":
            continue
        labels = values(node, "node", _GRAPHML_LABEL_NAMES)
        if labels and node.get("id"):
            node_labels.setdefault(node.get("id", ""), labels[0])

    lines: list[str] = []
    total = 0
    has_body = False

    def add(line: str, *, body: bool) -> bool:
        nonlocal total, has_body
        if not line:
            return True
        if len(lines) >= _MAX_GRAPHML_LINES:
            return False
        if total + len(line) > _MAX_GRAPHML_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        has_body = has_body or body
        return True

    def endpoint(node_id: str) -> str:
        return node_labels.get(node_id, "")

    def walk(node: ElementTree.Element) -> bool:
        tag = _local_tag(node.tag).lower()
        if tag == "graph":
            for title in values(node, "graph", _GRAPHML_LABEL_NAMES):
                if not add(title, body=False):
                    return False
            for note in values(node, "graph", _GRAPHML_NOTE_NAMES):
                if not add(note, body=False):
                    return False
            for child in node:
                if not walk(child):
                    return False
            return True
        if tag == "node":
            for label in values(node, "node", _GRAPHML_LABEL_NAMES):
                if not add(label, body=True):
                    return False
            for note in values(node, "node", _GRAPHML_NOTE_NAMES):
                if not add(note, body=True):
                    return False
            for child in node:
                if _local_tag(child.tag).lower() == "graph" and not walk(child):
                    return False
            return True
        if tag == "edge":
            labels = values(node, "edge", _GRAPHML_LABEL_NAMES)
            notes = values(node, "edge", _GRAPHML_NOTE_NAMES)
            source = endpoint(node.get("source", ""))
            target = endpoint(node.get("target", ""))
            if source and target:
                relation = f"{source} \u2192 {target}"
                if labels:
                    relation = f"{relation}\uff1a{labels[0]}"
                if not add(relation, body=True):
                    return False
                for extra in labels[1:]:
                    if not add(extra, body=True):
                        return False
            else:
                for label in labels:
                    if not add(label, body=True):
                        return False
            for note in notes:
                if not add(note, body=True):
                    return False
            return True
        if tag == "hyperedge":
            labels = values(node, "hyperedge", _GRAPHML_LABEL_NAMES)
            ends = [
                endpoint(child.get("node", ""))
                for child in node
                if _local_tag(child.tag).lower() == "endpoint"
            ]
            ends = [end for end in ends if end]
            if ends:
                relation = "\u3001".join(ends)
                if labels:
                    relation = f"{relation}\uff1a{labels[0]}"
                if not add(relation, body=True):
                    return False
                for extra in labels[1:]:
                    if not add(extra, body=True):
                        return False
            else:
                for label in labels:
                    if not add(label, body=True):
                        return False
            return True
        return True

    for child in root:
        if _local_tag(child.tag).lower() == "graph" and not walk(child):
            break
    return lines if has_body else []


def _expand_graphml(document: Path) -> list[tuple[str, str]]:
    """展开 GraphML 图 → [(text, URL)]。

    与 AbiWord 同缓存口径（ADR-947）：
    图题与节点/边标签抽成单个纯文本
    .txt 进 typetype-import-graphml 缓
    存；坏文件/只有图题没有标签回 []，
    调用方按空包承接。只读本地文件。
    """
    if not document.name.lower().endswith(GRAPHML_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-graphml")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "GraphML 图", _graphml_lines(document))


# ---- GEDCOM 家谱展开（ADR-948） ----

# entered 是同步判定：行、字数与扫描字
# 节全封顶（同 GraphML 10 万行/1600 万
# 字/64MiB），大家谱只取前部。行格式
# 「层级 [@引用@] 标签 值」有界解析：
# 首条记录不是 HEAD 整份拒绝；INDI
# 姓名（斜杠姓氏去斜杠）作人物行、事
# 件（出生/逝世/结婚等）拼「姓名 ·
# 事件：日期，地点」行、头衔/职业同
# 形，FAM 拼配偶与子女关系行，NOTE
# 记录与内联备注（CONT 续行/CONC 续
# 接、指针备注就地展开不重复）作正文
# 行，SOUR 题名/作者/原文、OBJE 题
# 名同认。HEAD 软件信息、SUBM 提交
# 者、REPO 馆藏、性别/引用指针等非
# 文本不进正文。编码走本地文本单点
# （BOM/UTF-8/GB18030）；CHAR ANSEL
# 按 latin-1 近似（变音组合字节
# 0xE0–0xFE 在基字之前、去掉保基
# 字），CHAR UNICODE 无 BOM 按 NUL
# 分布判端序。汉字间折行空格去掉而作
# 者空格保留（复用 DocBook 清洗单
# 点）。只有题名没有人物/备注不认；
# 文档序保真不去重。
_MAX_GEDCOM_LINES = 100_000
_MAX_GEDCOM_TEXT_CHARS = 16_000_000
_MAX_GEDCOM_SCAN_BYTES = 64 * 1024 * 1024
_GEDCOM_LINE_RE = re.compile(
    r"^(\d+)\s+(?:@([^@\s]+)@\s+)?([A-Za-z0-9_]+)(?:[ \t](.*))?$"
)
_GEDCOM_POINTER_RE = re.compile(r"^@([^@\s]+)@$")
_GEDCOM_EVENT_LABELS = {
    "BIRT": "出生",
    "CHR": "洗礼",
    "BAPM": "洗礼",
    "DEAT": "逝世",
    "BURI": "安葬",
    "CREM": "火化",
    "MARR": "结婚",
    "DIV": "离婚",
    "ENGA": "订婚",
    "GRAD": "毕业",
    "RETI": "退休",
    "EMIG": "移出",
    "IMMI": "移入",
    "NATU": "入籍",
    "CENS": "人口普查",
    "RESI": "居住",
    "EVEN": "事件",
}
_GEDCOM_DATE_PREFIXES = {
    "ABT": "约",
    "EST": "约",
    "CAL": "约",
    "BEF": "早于",
    "AFT": "晚于",
}


def _gedcom_decode(data: bytes) -> str:
    """GEDCOM 字节 → 文本（ANSEL/无 BOM UNICODE 特判）。"""
    sample = data[:2000]
    if sample.count(b"\x00") > 20:
        # CHAR UNICODE 无 BOM：奇数位 NUL 多为小端。
        odd = sum(1 for i in range(1, len(sample), 2) if sample[i] == 0)
        even = sum(1 for i in range(0, len(sample), 2) if sample[i] == 0)
        return data.decode("utf-16-le" if odd >= even else "utf-16-be")
    if b"CHAR ANSEL" in data[:8192].upper():
        stripped = bytes(b for b in data if not 0xE0 <= b <= 0xFE)
        return stripped.decode("latin-1")
    return decode_local_text(data)


def _gedcom_value_lines(node: tuple) -> list[str]:
    """节点值 + CONT/CONC 续接 → 清洗后的行列表。"""
    _tag, value, children = node
    segments = [value]
    for child in children:
        if child[0] == "CONT":
            segments.append(child[1])
        elif child[0] == "CONC":
            segments[-1] += child[1]
    lines = []
    for segment in segments:
        cleaned = _docbook_clean(segment.replace("@@", "@"))
        if cleaned:
            lines.append(cleaned)
    return lines


def _gedcom_name(node: tuple) -> str:
    """NAME 节点 → 人名（斜杠姓氏去斜杠；无值拼子字段）。"""
    _tag, value, children = node
    raw = re.sub(r"/([^/]*)/", r"\1", value).replace("/", " ")
    name = _docbook_clean(raw.replace("@@", "@"))
    if name:
        return name
    parts = []
    for wanted in ("NPFX", "GIVN", "SURN", "NSFX"):
        for child in children:
            if child[0] == wanted:
                cleaned = _docbook_clean(child[1].replace("@@", "@"))
                if cleaned:
                    parts.append(cleaned)
                break
    return _docbook_clean(" ".join(parts))


def _gedcom_date(raw: str) -> str:
    """DATE 值清洗：ABT/BEF 等前缀译中文，其余保真。"""
    cleaned = _docbook_clean(raw)
    head, _, rest = cleaned.partition(" ")
    prefix = _GEDCOM_DATE_PREFIXES.get(head.upper())
    if prefix and rest:
        return prefix + rest
    return cleaned


def _gedcom_lines(document: Path) -> list[str]:
    """一份 GEDCOM 家谱 → 人物/关系/备注行（坏文件回空）。"""
    try:
        data = read_bytes_limited(document, _MAX_GEDCOM_SCAN_BYTES)
        text = _gedcom_decode(data)
    except (OSError, UnicodeDecodeError):
        return []
    # 记录树：(xref, tag, value, children)，children 同为
    # (tag, value, children) 三元组。
    records: list[tuple] = []
    stack: list[tuple[int, tuple]] = []
    for raw_line in text.splitlines():
        match = _GEDCOM_LINE_RE.match(raw_line.rstrip())
        if match is None:
            continue
        level = int(match.group(1))
        xref, tag, value = (
            match.group(2) or "",
            match.group(3).upper(),
            (match.group(4) or ""),
        )
        node = (tag, value, [])
        if level == 0:
            records.append((xref, node))
            stack = [(0, node)]
            continue
        while stack and stack[-1][0] >= level:
            stack.pop()
        if not stack:
            continue
        stack[-1][1][2].append(node)
        stack.append((level, node))
    if not records or records[0][1][0] != "HEAD":
        return []

    # 人名表（FAM 关系行拼配偶/子女用）与备注表。
    indi_names: dict[str, str] = {}
    note_records: dict[str, tuple] = {}
    for xref, node in records:
        if node[0] == "INDI" and xref:
            for child in node[2]:
                if child[0] == "NAME":
                    name = _gedcom_name(child)
                    if name:
                        indi_names.setdefault(xref, name)
                    break
        elif node[0] == "NOTE" and xref:
            note_records[xref] = node
    referenced_notes: set[str] = set()
    for _xref, node in records:
        pending = list(node[2])
        while pending:
            child = pending.pop()
            pending.extend(child[2])
            if child[0] == "NOTE":
                pointer = _GEDCOM_POINTER_RE.match(child[1].strip())
                if pointer:
                    referenced_notes.add(pointer.group(1))

    lines: list[str] = []
    total = 0
    has_body = False

    def add(line: str, *, body: bool) -> bool:
        nonlocal total, has_body
        if not line:
            return True
        if len(lines) >= _MAX_GEDCOM_LINES:
            return False
        if total + len(line) > _MAX_GEDCOM_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        has_body = has_body or body
        return True

    def add_notes(node: tuple) -> bool:
        """NOTE 子节点（内联/指针）→ 正文行。"""
        for child in node[2]:
            if child[0] != "NOTE":
                continue
            pointer = _GEDCOM_POINTER_RE.match(child[1].strip())
            target = note_records.get(pointer.group(1)) if pointer else child
            if target is None:
                continue
            for line in _gedcom_value_lines(target):
                if not add(line, body=True):
                    return False
        return True

    def add_event(node: tuple, who: str) -> bool:
        label = _GEDCOM_EVENT_LABELS[node[0]]
        date = place = ""
        for child in node[2]:
            if child[0] == "DATE" and not date:
                date = _gedcom_date(child[1])
            elif child[0] == "PLAC" and not place:
                place = _docbook_clean(child[1].replace("@@", "@"))
            elif child[0] == "TYPE" and node[0] == "EVEN":
                label = _docbook_clean(child[1]) or label
        detail = "，".join(part for part in (date, place) if part)
        value = _docbook_clean(node[1].replace("@@", "@"))
        if value and value != "Y":
            detail = "，".join(part for part in (detail, value) if part)
        if detail:
            head = f"{who} · " if who else ""
            if not add(f"{head}{label}：{detail}", body=True):
                return False
        return add_notes(node)

    for xref, node in records:
        tag = node[0]
        if tag == "INDI":
            who = indi_names.get(xref, "")
            for child in node[2]:
                if child[0] == "NAME":
                    if not add(_gedcom_name(child), body=True):
                        return lines if has_body else []
                elif child[0] in ("TITL", "OCCU"):
                    label = "头衔" if child[0] == "TITL" else "职业"
                    for value in _gedcom_value_lines(child):
                        head = f"{who} · " if who else ""
                        if not add(f"{head}{label}：{value}", body=True):
                            return lines if has_body else []
                elif child[0] in _GEDCOM_EVENT_LABELS:
                    if not add_event(child, who):
                        return lines if has_body else []
            if not add_notes(node):
                return lines if has_body else []
        elif tag == "FAM":
            spouses: list[str] = []
            children_names: list[str] = []
            for child in node[2]:
                pointer = _GEDCOM_POINTER_RE.match(child[1].strip())
                name = indi_names.get(pointer.group(1), "") if pointer else ""
                if not name:
                    continue
                if child[0] in ("HUSB", "WIFE"):
                    spouses.append(name)
                elif child[0] == "CHIL":
                    children_names.append(name)
            who = " 与 ".join(spouses)
            if len(spouses) >= 2 and not add(who, body=True):
                return lines if has_body else []
            if children_names and not add(
                "子女：" + "、".join(children_names), body=True
            ):
                return lines if has_body else []
            for child in node[2]:
                if child[0] in _GEDCOM_EVENT_LABELS:
                    if not add_event(child, who):
                        return lines if has_body else []
            if not add_notes(node):
                return lines if has_body else []
        elif tag == "NOTE":
            if xref in referenced_notes:
                continue
            for line in _gedcom_value_lines(node):
                if not add(line, body=True):
                    return lines if has_body else []
        elif tag == "SOUR":
            for child in node[2]:
                if child[0] == "TITL":
                    for value in _gedcom_value_lines(child):
                        if not add(value, body=False):
                            return lines if has_body else []
                elif child[0] == "AUTH":
                    for value in _gedcom_value_lines(child):
                        if not add(f"作者：{value}", body=False):
                            return lines if has_body else []
                elif child[0] == "TEXT":
                    for value in _gedcom_value_lines(child):
                        if not add(value, body=True):
                            return lines if has_body else []
            if not add_notes(node):
                return lines if has_body else []
        elif tag == "OBJE":
            for child in node[2]:
                if child[0] == "TITL":
                    for value in _gedcom_value_lines(child):
                        if not add(value, body=False):
                            return lines if has_body else []
            if not add_notes(node):
                return lines if has_body else []
        if len(lines) >= _MAX_GEDCOM_LINES:
            break
    return lines if has_body else []


def _expand_gedcom(document: Path) -> list[tuple[str, str]]:
    """展开 GEDCOM 家谱 → [(text, URL)]。

    与 GraphML 同缓存口径（ADR-948）：
    人物/关系/备注抽成单个纯文本 .txt
    进 typetype-import-gedcom 缓存；坏
    文件/只有题名没有人物回 []，调用
    方按空包承接。只读本地文件。
    """
    if not document.name.lower().endswith(GEDCOM_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-gedcom")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "GEDCOM 家谱", _gedcom_lines(document))


# ---- GeoJSON/TopoJSON 地理数据展开（ADR-949） ----
# .geojson 是地理数据交换标准格式
# （FeatureCollection/Feature 的
# properties 载地名与说明、geometry
# 载坐标，QGIS/地图平台/开放数据门
# 户都导出），.topojson 是其拓扑压
# 缩形（Topology 的 objects 里各图
# 层 geometries 同样以 properties
# 载名称）。坐标/样式/机器 id 不进
# 正文，地名/说明/其余字符串属性抽
# 成行；只有集合题名没有要素文字不
# 认（同 GraphML）。JSON 解析走
# bounded_json_loads 有界单点，编码
# 走 decode_local_text（中文地名数
# 据常见 GBK）。只读本地文件、不联
# 网（零服务器铁律）。
_MAX_GEOJSON_LINES = 100_000
_MAX_GEOJSON_TEXT_CHARS = 16_000_000
_MAX_GEOJSON_SCAN_BYTES = 64 * 1024 * 1024
_MAX_GEOJSON_SCAN_OBJECTS = 400_000
_GEOJSON_NAME_KEYS = ("name", "title", "label")
_GEOJSON_DESC_KEYS = (
    "description",
    "desc",
    "comment",
    "notes",
    "note",
    "remark",
    "remarks",
    "address",
)
# simplestyle-spec 与常见样式键：颜色/
# 图标/线宽是渲染指令，不是地名说明。
_GEOJSON_STYLE_KEYS = frozenset(
    {
        "marker-color",
        "marker-size",
        "marker-symbol",
        "stroke",
        "stroke-width",
        "stroke-opacity",
        "fill",
        "fill-opacity",
        "color",
        "colour",
        "fillcolor",
        "fill-color",
        "icon",
        "iconurl",
        "icon-url",
        "opacity",
        "weight",
        "radius",
    }
)
_GEOJSON_GEOMETRY_TYPES = frozenset(
    {
        "Point",
        "MultiPoint",
        "LineString",
        "MultiLineString",
        "Polygon",
        "MultiPolygon",
        "GeometryCollection",
    }
)


def _geojson_clean_lines(raw: str) -> list[str]:
    """说明文字 → 清洗行（HTML 说明走网页抽取器）。"""
    return [
        cleaned
        for cleaned in (_docbook_clean(line) for line in _geo_desc_lines(raw))
        if cleaned
    ]


def _geojson_value_lines(
    key: str, value: object, budget: list[int], depth: int = 0
) -> list[str]:
    """一个属性值 → 「名：值」行（嵌套有界展开）。

    字符串作值（纯 URL/UUID 不进，同结构
    化口径）；字符串列表顿号连；字典与
    字典列表按「名.子名」展开；数值/布
    尔/空值是量测与开关，不进正文。
    """
    if budget[0] <= 0 or depth > 8:
        return []
    budget[0] -= 1
    if isinstance(value, str):
        lines = _geojson_clean_lines(value)
        if not lines:
            return []
        if len(lines) == 1 and (
            _DATABASE_URL_RE.match(lines[0]) or _DATABASE_UUID_RE.match(lines[0])
        ):
            return []
        return [f"{key}：{lines[0]}", *lines[1:]]
    if isinstance(value, list):
        items = [
            _docbook_clean(item)
            for item in value
            if isinstance(item, str) and _docbook_clean(item)
        ]
        lines = [f"{key}：{'、'.join(items)}"] if items else []
        for item in value:
            if isinstance(item, (dict, list)):
                lines.extend(_geojson_value_lines(key, item, budget, depth + 1))
        return lines
    if isinstance(value, dict):
        lines = []
        for sub_key, sub_value in value.items():
            if not isinstance(sub_key, str):
                continue
            lowered = sub_key.strip().lower()
            if lowered in _GEOJSON_STYLE_KEYS or _structured_skip_key(sub_key):
                continue
            lines.extend(
                _geojson_value_lines(
                    f"{key}.{sub_key.strip()}", sub_value, budget, depth + 1
                )
            )
        return lines
    return []


def _geojson_property_lines(
    properties: object, budget: list[int]
) -> tuple[list[str], bool, bool]:
    """properties → (行, 有名称, 有说明)。

    名称键（name/title/label）先行、说明
    键随后、其余字符串属性按文档序写
    「名：值」；样式键与敏感/元数据键整
    个跳过。键名大小写不敏感认名称/说明
    （Name/DESCRIPTION 同认）。
    """
    if not isinstance(properties, dict):
        return [], False, False
    lowered_map: dict[str, tuple[str, object]] = {}
    for key, value in properties.items():
        if isinstance(key, str):
            lowered_map.setdefault(key.strip().lower(), (key.strip(), value))
    lines: list[str] = []
    has_name = False
    has_desc = False
    consumed: set[str] = set()
    for name_key in _GEOJSON_NAME_KEYS:
        entry = lowered_map.get(name_key)
        if entry is None or not isinstance(entry[1], str):
            continue
        consumed.add(name_key)
        cleaned = _docbook_clean(entry[1])
        if cleaned:
            lines.append(cleaned)
            has_name = True
    for desc_key in _GEOJSON_DESC_KEYS:
        entry = lowered_map.get(desc_key)
        if entry is None or not isinstance(entry[1], str):
            continue
        consumed.add(desc_key)
        desc_lines = _geojson_clean_lines(entry[1])
        if desc_lines:
            lines.extend(desc_lines)
            has_desc = True
    for key, value in properties.items():
        if budget[0] <= 0:
            break
        budget[0] -= 1
        if not isinstance(key, str):
            continue
        lowered = key.strip().lower()
        if (
            lowered in consumed
            or lowered in _GEOJSON_STYLE_KEYS
            or _structured_skip_key(key)
        ):
            continue
        lines.extend(_geojson_value_lines(key.strip(), value, budget))
    return lines, has_name, has_desc


def _geojson_foreign_lines(
    node: dict, *, want_name: bool, want_desc: bool
) -> list[str]:
    """要素/几何的外来成员 name/description → 行。

    部分生产者把名称说明挂在 properties
    之外；properties 已有同类时不重复。
    """
    lines: list[str] = []
    if want_name:
        for name_key in _GEOJSON_NAME_KEYS:
            value = node.get(name_key)
            if isinstance(value, str) and _docbook_clean(value):
                lines.append(_docbook_clean(value))
                break
    if want_desc:
        for desc_key in _GEOJSON_DESC_KEYS:
            value = node.get(desc_key)
            if isinstance(value, str):
                desc_lines = _geojson_clean_lines(value)
                if desc_lines:
                    lines.extend(desc_lines)
                    break
    return lines


def _geojson_feature_lines(feature: dict, budget: list[int]) -> list[str]:
    """一个 Feature → 名称/说明/属性行。"""
    lines, has_name, has_desc = _geojson_property_lines(
        feature.get("properties"), budget
    )
    foreign_name = _geojson_foreign_lines(
        feature, want_name=not has_name, want_desc=False
    )
    foreign_desc = _geojson_foreign_lines(
        feature, want_name=False, want_desc=not has_desc
    )
    return foreign_name + lines + foreign_desc


def _geojson_geometry_lines(
    geometry: object, budget: list[int], depth: int = 0
) -> list[str]:
    """一个几何/TopoJSON 图形 → 名称说明行。

    GeoJSON 几何本无 properties，只认外
    来成员名称说明；TopoJSON 图形的
    properties 同 Feature 口径，字符串
    id 在无名称时作名称（纯数字 id 是编
    码，不进）。坐标/arcs 永不进正文。
    """
    if not isinstance(geometry, dict) or budget[0] <= 0 or depth > 64:
        return []
    budget[0] -= 1
    lines, has_name, has_desc = _geojson_property_lines(
        geometry.get("properties"), budget
    )
    if not has_name:
        foreign = _geojson_foreign_lines(geometry, want_name=True, want_desc=False)
        if foreign:
            lines = foreign + lines
            has_name = True
    if not has_name:
        ident = geometry.get("id")
        if isinstance(ident, str):
            cleaned = _docbook_clean(ident)
            if cleaned and not cleaned.replace(".", "").replace("-", "").isdigit():
                lines = [cleaned, *lines]
    if not has_desc:
        lines.extend(_geojson_foreign_lines(geometry, want_name=False, want_desc=True))
    if geometry.get("type") == "GeometryCollection":
        children = geometry.get("geometries")
        if isinstance(children, list):
            for child in children:
                lines.extend(_geojson_geometry_lines(child, budget, depth + 1))
    return lines


def _geojson_lines(document: Path) -> list[str]:
    """一份 GeoJSON/TopoJSON → 地名说明行（坏文件回空）。"""
    try:
        data = read_bytes_limited(document, _MAX_GEOJSON_SCAN_BYTES)
        root = bounded_json_loads(decode_local_text(data))
    except (OSError, ValueError, UnicodeDecodeError):
        return []
    if not isinstance(root, dict):
        return []
    root_type = root.get("type")
    is_topo = document.name.lower().endswith(".topojson")
    if is_topo != (root_type == "Topology"):
        # 后缀与内容形不符不冒充（同 KML 根判定）。
        return []
    budget = [_MAX_GEOJSON_SCAN_OBJECTS]
    blocks: list[tuple[list[str], bool]] = []
    heading = (
        _geojson_foreign_lines(root, want_name=True, want_desc=True)
        if root_type in ("FeatureCollection", "Topology")
        else []
    )
    if heading:
        blocks.append((heading, False))
    if root_type == "FeatureCollection":
        features = root.get("features")
        if isinstance(features, list):
            for feature in features:
                if budget[0] <= 0:
                    break
                budget[0] -= 1
                if not isinstance(feature, dict):
                    continue
                if feature.get("type") not in (None, "Feature"):
                    continue
                block = _geojson_feature_lines(feature, budget)
                if block:
                    blocks.append((block, True))
    elif root_type == "Feature":
        block = _geojson_feature_lines(root, budget)
        if block:
            blocks.append((block, True))
    elif root_type in _GEOJSON_GEOMETRY_TYPES:
        block = _geojson_geometry_lines(root, budget)
        if block:
            blocks.append((block, True))
    elif root_type == "Topology":
        objects = root.get("objects")
        if isinstance(objects, dict):
            for layer_name, layer in objects.items():
                if budget[0] <= 0:
                    break
                block = _geojson_geometry_lines(layer, budget)
                if block:
                    cleaned = (
                        _docbook_clean(layer_name)
                        if isinstance(layer_name, str)
                        else ""
                    )
                    if cleaned:
                        blocks.append(([cleaned], False))
                    blocks.append((block, True))
    else:
        return []
    lines: list[str] = []
    total = 0
    has_body = False
    for block, body in blocks:
        for line in block:
            if len(lines) >= _MAX_GEOJSON_LINES:
                return lines if has_body else []
            if total + len(line) > _MAX_GEOJSON_TEXT_CHARS:
                return lines if has_body else []
            lines.append(line)
            total += len(line)
            has_body = has_body or body
    return lines if has_body else []


def _expand_geojson(document: Path) -> list[tuple[str, str]]:
    """展开 GeoJSON/TopoJSON → [(text, URL)]。

    与 GEDCOM 同缓存口径（ADR-949）：
    地名与说明抽成单个纯文本 .txt 进
    typetype-import-geojson 缓存；坏文
    件/只有坐标没有名称说明回 []，调用
    方按空包承接。只读本地文件。
    """
    if not document.name.lower().endswith(GEOJSON_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-geojson")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(
        document, cache, "GeoJSON 地理数据", _geojson_lines(document)
    )


# ---- OSM 地图数据展开（ADR-950） ----
# .osm 是 OpenStreetMap 地图数据
# 交换格式（node/way/relation 三类
# 要素以 tag 键值对载地名与说明、
# lat/lon 与 nd/member 载几何引用，
# JOSM/iD/Overpass 都导出），地名
# 与说明正是跟打素材。坐标/引用/
# 分类代码/编辑元数据不进正文，名
# 称/说明/人读标签抽成行；只有坐
# 标与分类代码没有名称说明不认
# （同 GeoJSON）。XML 解析走大纲
# XML 单点（ENTITY 拒绝、GBK 编
# 码声明回落）。只读本地文件、不
# 联网（零服务器铁律）。
_MAX_OSM_LINES = 100_000
_MAX_OSM_TEXT_CHARS = 16_000_000
_MAX_OSM_SCAN_BYTES = 64 * 1024 * 1024
_MAX_OSM_SCAN_ELEMENTS = 400_000
_OSM_ELEMENT_TAGS = frozenset({"node", "way", "relation"})
_OSM_NAME_KEYS = frozenset(
    {
        "official_name",
        "alt_name",
        "short_name",
        "loc_name",
        "old_name",
        "int_name",
        "nat_name",
        "reg_name",
    }
)
_OSM_DESC_KEYS = frozenset({"note", "inscription", "comment"})
# 人读标签键：值是给人看的名称类文
# 字（单英文词也算），不按分类代码
# 丢弃口径处理。
_OSM_HUMAN_KEYS = frozenset(
    {
        "operator",
        "brand",
        "cuisine",
        "religion",
        "denomination",
        "artist_name",
        "architect",
        "manufacturer",
        "network",
        "from",
        "to",
        "via",
        "destination",
    }
)
# 机器/编辑元数据键前缀：来源、引
# 用编码、外链与核查标记不是地名说
# 明，整键跳过。
_OSM_SKIP_PREFIXES = (
    "source",
    "created_by",
    "import",
    "ref",
    "wikidata",
    "wikipedia",
    "website",
    "url",
    "contact:",
    "phone",
    "email",
    "image",
    "mapillary",
    "check_date",
    "survey",
    "fixme",
    "todo",
    "opening_hours",
    "addr:postcode",
    "addr:country",
)


def _osm_clean_lines(raw: str) -> list[str]:
    """说明文字 → 清洗行（HTML 说明走网页抽取器）。"""
    return [
        cleaned
        for cleaned in (_docbook_clean(line) for line in _geo_desc_lines(raw))
        if cleaned
    ]


def _osm_has_cjk(value: str) -> bool:
    """值是否含汉字/假名/谚文（人读文字而非分类代码）。"""
    return any(
        "\u3400" <= char <= "\u9fff"
        or "\uf900" <= char <= "\ufaff"
        or "\u3040" <= char <= "\u30ff"
        or "\uac00" <= char <= "\ud7af"
        for char in value
    )


def _osm_element_lines(elem: ElementTree.Element, budget: list[int]) -> list[str]:
    """一个 node/way/relation → 名称/说明/人读标签行。

    name 先行、其余名称键（official_
    name/name:zh 等）随后、说明键
    （description/note/inscription）
    再后、其余人读标签按文档序写
    「键：值」；同一要素内同名不重
    复。分类代码值（amenity=cafe
    一类单英文词）、数值/纯 URL/UUID
    值、机器元数据键与敏感键不进正
    文；含汉字的值与人读键的值进。
    """
    names: list[str] = []
    other_names: list[str] = []
    descs: list[str] = []
    others: list[str] = []
    seen: set[str] = set()
    for child in elem:
        if budget[0] <= 0:
            break
        budget[0] -= 1
        if _local_tag(child.tag) != "tag":
            continue
        key = (child.get("k") or "").strip()
        raw = child.get("v") or ""
        if not key or not raw.strip():
            continue
        lowered = key.lower()
        if lowered.startswith(_OSM_SKIP_PREFIXES) or _structured_skip_key(key):
            continue
        if lowered == "name":
            cleaned = _docbook_clean(raw)
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                names.append(cleaned)
            continue
        if lowered in _OSM_NAME_KEYS or lowered.startswith("name:"):
            cleaned = _docbook_clean(raw)
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                other_names.append(cleaned)
            continue
        if lowered == "description" or lowered.startswith("description:"):
            for line in _osm_clean_lines(raw):
                if line not in seen:
                    seen.add(line)
                    descs.append(line)
            continue
        if lowered in _OSM_DESC_KEYS:
            for line in _osm_clean_lines(raw):
                if line not in seen:
                    seen.add(line)
                    descs.append(line)
            continue
        cleaned = _docbook_clean(raw)
        if not cleaned:
            continue
        if _DATABASE_URL_RE.match(cleaned) or _DATABASE_UUID_RE.match(cleaned):
            continue
        human = (
            lowered in _OSM_HUMAN_KEYS
            or lowered.startswith("addr:")
            or _osm_has_cjk(cleaned)
            or (" " in cleaned and any(char.isalpha() for char in cleaned))
        )
        if not human:
            continue
        line = f"{key}：{cleaned}"
        if line not in seen:
            seen.add(line)
            others.append(line)
    return names + other_names + descs + others


def _osm_lines(document: Path) -> list[str]:
    """一份 OSM → 地名说明行（坏文件回空）。

    只认 osm/osmChange 根（改扩展名
    的 XML 不冒充）；osmChange 只取
    create/modify，delete 与
    visible=false/action=delete 要
    素不进。bounds/note/changeset
    是范围与编辑元数据，不进正文。
    要素按文档序，行/字数/扫描全封
    顶，大数据只取前部。
    """
    try:
        data = read_bytes_limited(document, _MAX_OSM_SCAN_BYTES)
    except OSError:
        return []
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) not in ("osm", "osmChange"):
        return []
    budget = [_MAX_OSM_SCAN_ELEMENTS]
    lines: list[str] = []
    total = 0
    # 迭代前序遍历（文档序）：delete
    # 子树整棵跳过，其余容器下钻找要
    # 素，要素本身不下钻（nd/member
    # 只是引用）。
    stack: list[ElementTree.Element] = list(reversed(list(root)))
    while stack and budget[0] > 0:
        elem = stack.pop()
        budget[0] -= 1
        tag = _local_tag(elem.tag)
        if tag == "delete":
            continue
        if tag in _OSM_ELEMENT_TAGS:
            if elem.get("visible") == "false" or elem.get("action") == "delete":
                continue
            for line in _osm_element_lines(elem, budget):
                if len(lines) >= _MAX_OSM_LINES:
                    return lines
                if total + len(line) > _MAX_OSM_TEXT_CHARS:
                    return lines
                lines.append(line)
                total += len(line)
            continue
        stack.extend(reversed(list(elem)))
    return lines


def _expand_osm(document: Path) -> list[tuple[str, str]]:
    """展开 OSM 地图数据 → [(text, URL)]。

    与 GeoJSON 同缓存口径（ADR-950）：
    地名与说明抽成单个纯文本 .txt 进
    typetype-import-osm 缓存；坏文
    件/只有坐标分类没有名称说明回
    []，调用方按空包承接。只读本地
    文件。
    """
    if not document.name.lower().endswith(OSM_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-osm")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "OSM 地图数据", _osm_lines(document))


# ---- GML 地理标记展开（ADR-951） ----
# .gml 是 OGC 地理标记交换格式
# （gml/wfs/ogr FeatureCollection
# 以 featureMember/featureMembers/
# member 包要素，要素以 gml:name/
# gml:description 与应用 schema
# 属性元素载地名说明、几何元素载
# 坐标，QGIS/GDAL/开放数据门户
# 都导出），地名与说明正是跟打素
# 材。坐标/几何/机器 id/样式元数
# 据不进正文，名称/说明/人读属性
# 抽成行；只有几何或只有集合题名
# 没有要素文字不认（同 GeoJSON/
# OSM）。XML 解析走大纲 XML 单点
# （ENTITY 拒绝、GBK 编码声明回
# 落）。只读本地文件、不联网（零
# 服务器铁律）。
_MAX_GML_LINES = 100_000
_MAX_GML_TEXT_CHARS = 16_000_000
_MAX_GML_SCAN_BYTES = 64 * 1024 * 1024
_MAX_GML_SCAN_ELEMENTS = 400_000
_GML_MEMBER_TAGS = frozenset({"featuremember", "featuremembers", "member"})
# 几何子树整棵跳过：坐标载体与几何
# 类型本身都不是地名说明，任意命名
# 的几何属性元素靠子元素几何形认。
_GML_GEOMETRY_TAGS = frozenset(
    {
        "point",
        "multipoint",
        "linestring",
        "multilinestring",
        "polygon",
        "multipolygon",
        "geometrycollection",
        "multigeometry",
        "curve",
        "multicurve",
        "surface",
        "multisurface",
        "ring",
        "linearring",
        "envelope",
        "boundedby",
        "pos",
        "poslist",
        "coordinates",
        "coord",
        "geometry",
        "geom",
        "the_geom",
        "shape",
        "geometryproperty",
        "pointproperty",
        "curveproperty",
        "surfaceproperty",
        "exterior",
        "interior",
        "outerboundaryis",
        "innerboundaryis",
        "polygonpatch",
        "triangle",
        "tin",
        "solid",
        "multisolid",
        "orientablecurve",
        "orientablesurface",
        "directposition",
        "position",
        "vector",
        "offsetvector",
        "x",
        "y",
        "z",
    }
)
_GML_DESC_KEYS = frozenset(
    {"description", "desc", "comment", "notes", "note", "remark", "remarks"}
)
_GML_OTHER_NAME_KEYS = _OSM_NAME_KEYS | {"title", "label"}
# 人读属性键：值是给人看的名称类文
# 字（单英文词也算），不按分类代码
# 丢弃口径处理（同 OSM 人读标签）。
_GML_HUMAN_KEYS = _OSM_HUMAN_KEYS | frozenset(
    {
        "city",
        "province",
        "district",
        "county",
        "town",
        "village",
        "country",
        "address",
        "street",
        "road",
        "building",
        "owner",
        "manager",
    }
)
# 机器 id 与元数据元素：要素编号、
# 范围与样式不是地名说明，整棵跳
# 过（敏感/元数据键另走结构化单
# 点，样式键同 GeoJSON）。
_GML_SKIP_TAGS = frozenset(
    {
        "fid",
        "gid",
        "oid",
        "uid",
        "objectid",
        "object_id",
        "featureid",
        "feature_id",
        "metadata",
        "metadataproperty",
        "descriptionreference",
        "codespace",
        "srs",
        "crs",
    }
)


def _gml_namespace(tag: str) -> str:
    """元素/属性名 → 命名空间 URI（无则空串）。"""
    if tag.startswith("{"):
        return tag[1:].split("}", 1)[0]
    return ""


def _gml_geo_namespace(namespace: str) -> bool:
    """命名空间是否 GML/WFS/GDAL 地理形。"""
    return (
        "opengis.net/gml" in namespace
        or "opengis.net/wfs" in namespace
        or "ogr.maptools.org" in namespace
    )


def _gml_is_machine_code(value: str) -> bool:
    """identifier 是否机器码（编号/URN/URL/UUID）。

    含汉字或空格的标识是人读文字，不
    按机器码丢弃；单串字母数字与分隔
    符（places.1、urn:ogc:…、A123）
    是编码，不进正文。
    """
    if (
        _DATABASE_URL_RE.match(value)
        or _DATABASE_UUID_RE.match(value)
        or _STRUCTURED_PLAIN_NON_TEXT.match(value)
    ):
        return True
    if _osm_has_cjk(value) or " " in value:
        return False
    return re.fullmatch(r"[A-Za-z0-9._:/+\-]+", value) is not None


def _gml_is_numeric_value(value: str) -> bool:
    """值是否纯数值/日期串（量测与坐标对不进正文）。"""
    tokens = value.replace(",", " ").split()
    return bool(tokens) and all(
        _STRUCTURED_PLAIN_NON_TEXT.match(token) for token in tokens
    )


def _gml_other_lines(
    label: str, elem: ElementTree.Element, budget: list[int], depth: int = 0
) -> list[str]:
    """一个属性元素 → 「名：值」行（嵌套有界展开）。

    叶元素文字作值（纯 URL/UUID/纯数
    值与分类代码值不进，同 OSM 人读
    标签口径：含汉字/假名/谚文的值、
    人读键的值、含空格的字母值进）；
    复合属性按「名.子名」展开，几何
    与敏感/元数据子元素整棵跳过。
    """
    if depth > 8:
        return []
    children = list(elem)
    if children:
        lines: list[str] = []
        for child in children:
            if budget[0] <= 0:
                break
            budget[0] -= 1
            local = _local_tag(child.tag)
            lowered = local.lower()
            if (
                lowered in _GML_GEOMETRY_TAGS
                or lowered in _GML_SKIP_TAGS
                or lowered in _GEOJSON_STYLE_KEYS
                or lowered.startswith(_OSM_SKIP_PREFIXES)
                or _structured_skip_key(local)
            ):
                continue
            if any(
                _local_tag(grand.tag).lower() in _GML_GEOMETRY_TAGS for grand in child
            ):
                continue
            lines.extend(_gml_other_lines(f"{label}.{local}", child, budget, depth + 1))
        return lines
    cleaned = _docbook_clean("".join(elem.itertext()))
    if not cleaned:
        return []
    if (
        _DATABASE_URL_RE.match(cleaned)
        or _DATABASE_UUID_RE.match(cleaned)
        or _gml_is_numeric_value(cleaned)
    ):
        return []
    segment = label.rsplit(".", 1)[-1]
    lowered = segment.lower()
    human = (
        lowered in _GML_HUMAN_KEYS
        or lowered == "name"
        or lowered in _GML_OTHER_NAME_KEYS
        or lowered in _GML_DESC_KEYS
        or _osm_has_cjk(segment)
        or _osm_has_cjk(cleaned)
        or (" " in cleaned and any(char.isalpha() for char in cleaned))
    )
    if not human:
        return []
    return [f"{label}：{cleaned}"]


def _gml_feature_lines(elem: ElementTree.Element, budget: list[int]) -> list[str]:
    """一个要素 → 名称/说明/人读属性行。

    name 先行、其余名称元素（title/
    label/official_name/name_en/
    park_name 等）随后、说明元素
    （description/note/remark 等，
    HTML 说明走网页抽取器）再后、其
    余人读属性按文档序写「名：值」；
    同一要素内同名不重复。几何子树、
    机器 id（gml:id/fid 与机器码
    identifier）、样式/元数据/敏感
    键、纯 URL/纯数值不进正文。
    """
    names: list[str] = []
    other_names: list[str] = []
    descs: list[str] = []
    others: list[str] = []
    identifiers: list[str] = []
    seen: set[str] = set()
    for child in elem:
        if budget[0] <= 0:
            break
        budget[0] -= 1
        local = _local_tag(child.tag)
        lowered = local.lower()
        if lowered in _GML_GEOMETRY_TAGS:
            continue
        if any(_local_tag(grand.tag).lower() in _GML_GEOMETRY_TAGS for grand in child):
            # 任意命名的几何属性元素（geom/
            # shape/location 等包 gml:Point
            # 一类几何）整棵不进。
            continue
        if lowered == "name":
            cleaned = _docbook_clean("".join(child.itertext()))
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                names.append(cleaned)
            continue
        if (
            lowered in _GML_OTHER_NAME_KEYS
            or lowered.startswith("name_")
            or lowered.endswith("_name")
        ):
            cleaned = _docbook_clean("".join(child.itertext()))
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                other_names.append(cleaned)
            continue
        if lowered in _GML_DESC_KEYS:
            for line in _osm_clean_lines("".join(child.itertext())):
                if line not in seen:
                    seen.add(line)
                    descs.append(line)
            continue
        if lowered == "identifier":
            cleaned = _docbook_clean("".join(child.itertext()))
            if cleaned and not _gml_is_machine_code(cleaned):
                identifiers.append(cleaned)
            continue
        if (
            lowered in _GML_SKIP_TAGS
            or lowered in _GEOJSON_STYLE_KEYS
            or lowered.startswith(_OSM_SKIP_PREFIXES)
            or _structured_skip_key(local)
        ):
            continue
        for line in _gml_other_lines(local, child, budget):
            if line not in seen:
                seen.add(line)
                others.append(line)
    for cleaned in identifiers:
        line = f"identifier：{cleaned}"
        if cleaned not in seen and line not in seen:
            seen.add(line)
            others.append(line)
    return names + other_names + descs + others


def _gml_collect(
    elem: ElementTree.Element,
    budget: list[int],
    blocks: list[tuple[list[str], bool]],
    depth: int = 0,
) -> None:
    """集合/成员容器/要素 → (行块, 是否要素正文) 列表。

    FeatureCollection 的 name/
    description 作集合题名块（非正
    文，只有题名不认）；featureMember/
    featureMembers/member 包的要素与
    直接挂的要素按文档序收；boundedBy
    与元数据元素不进。调用方已为 elem
    本身计过预算。
    """
    if budget[0] <= 0 or depth > 32:
        return
    lowered = _local_tag(elem.tag).lower()
    if lowered == "featurecollection":
        heading: list[str] = []
        seen: set[str] = set()
        body_blocks: list[tuple[list[str], bool]] = []
        for child in elem:
            if budget[0] <= 0:
                break
            budget[0] -= 1
            child_lowered = _local_tag(child.tag).lower()
            if child_lowered == "name" or child_lowered in _GML_OTHER_NAME_KEYS:
                cleaned = _docbook_clean("".join(child.itertext()))
                if cleaned and cleaned not in seen:
                    seen.add(cleaned)
                    heading.append(cleaned)
                continue
            if child_lowered in _GML_DESC_KEYS:
                for line in _osm_clean_lines("".join(child.itertext())):
                    if line not in seen:
                        seen.add(line)
                        heading.append(line)
                continue
            if (
                child_lowered in _GML_GEOMETRY_TAGS
                or child_lowered in _GML_SKIP_TAGS
                or _structured_skip_key(_local_tag(child.tag))
            ):
                continue
            _gml_collect(child, budget, body_blocks, depth + 1)
        if heading:
            blocks.append((heading, False))
        blocks.extend(body_blocks)
        return
    if lowered in _GML_MEMBER_TAGS:
        for child in elem:
            if budget[0] <= 0:
                break
            budget[0] -= 1
            _gml_collect(child, budget, blocks, depth + 1)
        return
    block = _gml_feature_lines(elem, budget)
    if block:
        blocks.append((block, True))


def _gml_is_single_feature(root: ElementTree.Element) -> bool:
    """根是否单个要素形（改扩展名的普通 XML 不冒充）。

    要素形证据：根或直属子/孙元素在
    GML/WFS/GDAL 命名空间（gml:name/
    gml:boundedBy/ogr:geom 包几何
    等），或根带 gml:id/fid 要素编号
    属性。只有应用 schema 属性、无任
    何地理形证据的普通 XML 不认。
    """
    if _gml_geo_namespace(_gml_namespace(root.tag)):
        return True
    for attr in root.attrib:
        if _gml_geo_namespace(_gml_namespace(attr)) and _local_tag(attr) in (
            "id",
            "identifier",
        ):
            return True
        if _local_tag(attr).lower() == "fid":
            return True
    for child in root:
        if _gml_geo_namespace(_gml_namespace(child.tag)):
            return True
        for grand in child:
            if _gml_geo_namespace(_gml_namespace(grand.tag)):
                return True
    return False


def _gml_lines(document: Path) -> list[str]:
    """一份 GML → 地名说明行（坏文件回空）。

    只认 FeatureCollection/成员容器
    根与单个要素形根（后缀与内容形不
    符整份拒绝）；集合题名先行、要素
    按文档序，只有集合题名或只有几何
    没有要素文字不认。行/字数/扫描
    全封顶，大数据只取前部。
    """
    try:
        data = read_bytes_limited(document, _MAX_GML_SCAN_BYTES)
    except OSError:
        return []
    root = _parse_outline_xml(data)
    if root is None:
        return []
    lowered = _local_tag(root.tag).lower()
    if lowered != "featurecollection" and lowered not in _GML_MEMBER_TAGS:
        if not _gml_is_single_feature(root):
            return []
    budget = [_MAX_GML_SCAN_ELEMENTS]
    blocks: list[tuple[list[str], bool]] = []
    _gml_collect(root, budget, blocks)
    lines: list[str] = []
    total = 0
    has_body = False
    for block, body in blocks:
        for line in block:
            if len(lines) >= _MAX_GML_LINES:
                return lines if has_body else []
            if total + len(line) > _MAX_GML_TEXT_CHARS:
                return lines if has_body else []
            lines.append(line)
            total += len(line)
            has_body = has_body or body
    return lines if has_body else []


def _expand_gml(document: Path) -> list[tuple[str, str]]:
    """展开 GML 地理标记 → [(text, URL)]。

    与 OSM 同缓存口径（ADR-951）：
    地名与说明抽成单个纯文本 .txt 进
    typetype-import-gml 缓存；坏文
    件/只有几何没有名称说明回 []，
    调用方按空包承接。只读本地文件。
    """
    if not document.name.lower().endswith(GML_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-gml")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "GML 地理标记", _gml_lines(document))


# ---- DBF 属性表展开（ADR-952） ----
# .dbf 是 dBASE 表格、也是
# Shapefile 的属性表（.shp 几何
# 旁的同名 .dbf 以定宽字段记录
# 载地名说明，QGIS/GDAL/开放数
# 据门户都导出），地名与说明正
# 是跟打素材。数值/日期/逻辑/
# 备注指针/二进制字段与机器 id
# 不进正文，名称/说明/人读字段
# 抽成行；只有数值字段或只有分
# 类代码不认（同 GML）。编码认
# 同名 .cpg 与表头语言驱动号，
# 无标记时 UTF-8 优先、GB18030
# 回落。只读本地文件、不联网
# （零服务器铁律），备注伴随文
# 件（.dbt/.fpt）不跟随。
_MAX_DBF_LINES = 100_000
_MAX_DBF_TEXT_CHARS = 16_000_000
_MAX_DBF_SCAN_BYTES = 64 * 1024 * 1024
_MAX_DBF_SCAN_RECORDS = 400_000
# 已知 dBASE/FoxPro 表版本字节：
# III/IV/V、Visual FoxPro 与带
# 备注形；不在表内整份拒绝，改
# 扩展名的普通二进制不冒充。
_DBF_VERSIONS = frozenset(
    {
        0x02,
        0x03,
        0x04,
        0x05,
        0x30,
        0x31,
        0x32,
        0x43,
        0x63,
        0x7B,
        0x83,
        0x8B,
        0x8E,
        0xCB,
        0xF5,
        0xFB,
    }
)
# 已知字段类型字母（字符/数值/
# 浮点/日期/逻辑/备注/整数/双
# 精度/货币/日期时间与 FoxPro
# 变长/二进制/通用/图片形）；
# 只抽字符字段 C，其余类型是量
# 测/开关/指针，不进正文。
_DBF_FIELD_TYPES = frozenset("CNFDLMIBYT") | frozenset("VGWQP+O@")
# 说明字段名：Shapefile 字段名
# 截断到 10 字符，description
# 常写作 DESCRIPTIO，一并认。
_DBF_DESC_KEYS = _GML_DESC_KEYS | frozenset(
    {"descriptio", "descript", "descr", "inscription", "inscriptio"}
)
# 机器 id 与编码字段：要素编号
# 与行政/分类编码不是名称说明，
# 整字段跳过（敏感/元数据字段
# 另走结构化单点，样式字段同
# GeoJSON）。
_DBF_SKIP_KEYS = _GML_SKIP_TAGS | frozenset(
    {"id", "code", "codes", "typecode", "classcode", "adcode", "gbcode"}
)
# 表头语言驱动号（LDID）→ 编码：
# 只登记确知映射，中文三形
# （GBK/Big5/韩文/日文）与常用
# 西文代码页；不在表内走无标记
# 回落，不猜。
_DBF_LDID_CODECS = {
    0x01: "cp437",
    0x02: "cp850",
    0x03: "cp1252",
    0x13: "shift_jis",
    0x4D: "gbk",
    0x4E: "euc_kr",
    0x4F: "big5",
    0x50: "cp874",
    0x57: "cp1252",
    0x58: "cp1252",
    0x59: "cp1252",
    0x64: "cp852",
    0x65: "cp866",
    0x66: "cp865",
    0x67: "cp861",
    0x6A: "cp737",
    0x6B: "cp857",
    0x78: "big5",
    0x79: "euc_kr",
    0x7A: "gbk",
    0x7B: "shift_jis",
    0x7C: "cp874",
    0x88: "cp857",
    0x96: "cp866",
    0x97: "cp852",
    0x98: "cp737",
    0xC8: "cp1250",
    0xC9: "cp1251",
    0xCA: "cp1254",
    0xCB: "cp1253",
    0xCC: "cp1257",
}
# 同名 .cpg 编码声明 → 编码：
# Shapefile 标准伴随文件，内容
# 是代码页号（936/65001 等）或
# 编码名（UTF-8/GBK 等）；只认
# 白名单，不把文件内容当任意
# codec 名透传。
_DBF_CPG_CODECS = {
    "936": "gbk",
    "950": "big5",
    "932": "shift_jis",
    "949": "euc_kr",
    "874": "cp874",
    "65001": "utf-8",
    "1250": "cp1250",
    "1251": "cp1251",
    "1252": "cp1252",
    "1253": "cp1253",
    "1254": "cp1254",
    "1257": "cp1257",
    "437": "cp437",
    "850": "cp850",
    "852": "cp852",
    "866": "cp866",
    "utf-8": "utf-8",
    "utf8": "utf-8",
    "gbk": "gbk",
    "gb2312": "gbk",
    "gb18030": "gb18030",
    "big5": "big5",
    "shift_jis": "shift_jis",
    "shift-jis": "shift_jis",
    "sjis": "shift_jis",
    "euc-kr": "euc_kr",
    "euc_kr": "euc_kr",
    "windows-1252": "cp1252",
    "iso-8859-1": "latin-1",
    "latin1": "latin-1",
    "latin-1": "latin-1",
    "ascii": "ascii",
}


def _dbf_cpg_codec(document: Path) -> str | None:
    """同名 .cpg 声明 → 编码（无/不认回 None）。

    只读同目录同主干的 .cpg/.CPG
    小文件（Shapefile 编码伴随），
    内容不在白名单内不猜。
    """
    for suffix in (".cpg", ".CPG"):
        try:
            raw = read_bytes_limited(document.with_suffix(suffix), 256)
        except OSError:
            continue
        declared = raw.decode("ascii", errors="ignore").strip().lower()
        codec = _DBF_CPG_CODECS.get(declared)
        if codec is not None:
            return codec
    return None


def _dbf_decode_values(document: Path, ldid: int, raws: list[bytes]) -> list[str]:
    """字符字段字节 → 文字（编码判定单点）。

    顺序：.cpg 声明优先；无声明时
    全部字段能按 UTF-8 严格解且含
    多字节就按 UTF-8（QGIS 导出的
    UTF-8 表常带 ANSI 语言号，不
    让它把中文解成乱码）；再认表头
    语言驱动号；都没有时 GB18030
    严格解、失败回落 cp1252。
    """
    codec = _dbf_cpg_codec(document)
    if codec is not None:
        return [raw.decode(codec, errors="replace") for raw in raws]
    if any(any(byte >= 0x80 for byte in raw) for raw in raws):
        try:
            return [raw.decode("utf-8") for raw in raws]
        except UnicodeDecodeError:
            pass
    else:
        return [raw.decode("ascii", errors="replace") for raw in raws]
    codec = _DBF_LDID_CODECS.get(ldid)
    if codec is not None:
        return [raw.decode(codec, errors="replace") for raw in raws]
    try:
        return [raw.decode("gb18030") for raw in raws]
    except UnicodeDecodeError:
        return [raw.decode("cp1252", errors="replace") for raw in raws]


def _dbf_record_lines(record: list[tuple[str, str]]) -> list[str]:
    """一条记录 → 名称/说明/人读字段行。

    NAME 先行、其余名称字段
    （TITLE/LABEL/OFFICIAL_N/
    NAME_EN/*_NAME 等，含 10 字
    符截断形）随后、说明字段
    （DESCRIPTION/DESCRIPTIO/
    NOTE/REMARK 等，HTML 说明走
    网页抽取器）再后、其余人读字
    段按字段序写「名：值」；同一
    记录内同名不重复。机器 id/编
    码字段、样式/元数据/敏感字
    段、分类代码值（单英文词）、
    纯 URL/UUID/纯数值/纯日期值
    不进正文（同 GML 人读口径：
    含汉字/假名/谚文的值、人读字
    段的值、含空格的字母值进）。
    """
    names: list[str] = []
    other_names: list[str] = []
    descs: list[str] = []
    others: list[str] = []
    seen: set[str] = set()
    for field, raw in record:
        lowered = field.lower()
        if lowered in _DBF_SKIP_KEYS:
            continue
        if lowered == "name":
            cleaned = _docbook_clean(raw)
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                names.append(cleaned)
            continue
        if lowered in _DBF_DESC_KEYS:
            for line in _osm_clean_lines(raw):
                if line not in seen:
                    seen.add(line)
                    descs.append(line)
            continue
        if _structured_skip_key(field):
            continue
        if (
            lowered in _GML_OTHER_NAME_KEYS
            or lowered == "official_n"
            or lowered.startswith("name_")
            or lowered.endswith("_name")
        ):
            cleaned = _docbook_clean(raw)
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                other_names.append(cleaned)
            continue
        if lowered in _GEOJSON_STYLE_KEYS or lowered.startswith(_OSM_SKIP_PREFIXES):
            continue
        cleaned = _docbook_clean(raw)
        if not cleaned:
            continue
        if (
            _DATABASE_URL_RE.match(cleaned)
            or _DATABASE_UUID_RE.match(cleaned)
            or _gml_is_numeric_value(cleaned)
        ):
            continue
        human = (
            lowered in _GML_HUMAN_KEYS
            or _osm_has_cjk(cleaned)
            or (" " in cleaned and any(char.isalpha() for char in cleaned))
        )
        if not human:
            continue
        line = f"{field}：{cleaned}"
        if line not in seen:
            seen.add(line)
            others.append(line)
    return names + other_names + descs + others


def _dbf_lines(document: Path) -> list[str]:
    """一份 DBF → 名称说明行（坏文件回空）。

    表头版本字节、字段描述（名/
    类型/长度）、0x0D 终止符与记
    录长度逐项校验，任一不合
    dBASE 形整份拒绝；已删记录
    （0x2A 标记）不进，截断的尾
    记录不读。字符字段按编码判定
    单点解码。行/字数/扫描全封
    顶，大表只取前部。
    """
    try:
        data = read_bytes_limited(document, _MAX_DBF_SCAN_BYTES)
    except OSError:
        return []
    if len(data) < 33 or data[0] not in _DBF_VERSIONS:
        return []
    record_count = int.from_bytes(data[4:8], "little")
    header_len = int.from_bytes(data[8:10], "little")
    record_len = int.from_bytes(data[10:12], "little")
    if record_count == 0 or header_len < 33 or header_len > len(data) or record_len < 2:
        return []
    fields: list[tuple[str, str, int, int]] = []
    offset = 32
    while offset + 32 <= header_len and data[offset] != 0x0D:
        desc = data[offset : offset + 32]
        try:
            field = desc[:11].split(b"\x00", 1)[0].decode("ascii").strip()
        except UnicodeDecodeError:
            return []
        field_type = chr(desc[11]).upper()
        if (
            re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", field) is None
            or field_type not in _DBF_FIELD_TYPES
            or desc[16] == 0
        ):
            return []
        # 字符字段长度扩展形：个别写
        # 入方把小数位字节当长度高字
        # 节（长度 = 低字节 + 高字节
        # ×256），与普通形靠记录长度
        # 精确匹配区分，下方判定。
        extended = desc[16] + desc[17] * 256 if field_type == "C" else desc[16]
        fields.append((field, field_type, desc[16], extended))
        offset += 32
    if not fields or offset >= header_len or data[offset] != 0x0D:
        return []
    plain_total = 1 + sum(item[2] for item in fields)
    extended_total = 1 + sum(item[3] for item in fields)
    if record_len == extended_total and extended_total != plain_total:
        widths = [item[3] for item in fields]
    elif record_len >= plain_total:
        widths = [item[2] for item in fields]
    else:
        return []
    if not any(item[1] == "C" for item in fields):
        return []
    available = (len(data) - header_len) // record_len
    count = min(record_count, available, _MAX_DBF_SCAN_RECORDS)
    if count == 0:
        return []
    rows: list[list[tuple[str, bytes]]] = []
    raws: list[bytes] = []
    for index in range(count):
        start = header_len + index * record_len
        flag = data[start]
        if flag not in (0x20, 0x00):
            # 0x2A 已删记录与其余标记的
            # 坏记录都不进正文。
            continue
        row: list[tuple[str, bytes]] = []
        pos = start + 1
        for (field, field_type, _plain, _ext), width in zip(
            fields, widths, strict=True
        ):
            if field_type == "C":
                raw = data[pos : pos + width].split(b"\x00", 1)[0].strip()
                row.append((field, raw))
                raws.append(raw)
            pos += width
        rows.append(row)
    values = iter(_dbf_decode_values(document, data[29], raws))
    lines: list[str] = []
    total = 0
    for row in rows:
        record = [(field, next(values)) for field, _raw in row]
        for line in _dbf_record_lines(record):
            if len(lines) >= _MAX_DBF_LINES:
                return lines
            if total + len(line) > _MAX_DBF_TEXT_CHARS:
                return lines
            lines.append(line)
            total += len(line)
    return lines


def _expand_dbf(document: Path) -> list[tuple[str, str]]:
    """展开 DBF 属性表 → [(text, URL)]。

    与 GML 同缓存口径（ADR-952）：
    名称与说明抽成单个纯文本 .txt
    进 typetype-import-dbf 缓存；
    坏文件/只有数值分类没有名称说
    明回 []，调用方按空包承接。只
    读本地文件（同名 .cpg 编码声
    明除外，不跟随备注伴随文件）。
    """
    if not document.name.lower().endswith(DBF_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-dbf")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "DBF 属性表", _dbf_lines(document))


# ---- TCX 运动记录展开（ADR-953） ----
# .tcx 是 Garmin Training Center
# 运动记录交换格式（Garmin/Strava/
# 佳明手表与运动应用都导出）：活
# 动备注、课程名称与航点、训练课
# 程步骤名正是跟打素材。轨迹点数
# 值（坐标/心率/配速）、运动分类
# 代码（Sport/PointType/Intensity
# 等枚举）、设备与作者元数据
# （Creator/Author）、厂商扩展
# （Extensions）不进正文；名称备
# 注抽成行。只有轨迹数值或只有设
# 备作者元数据不认（同 DBF）。只
# 读本地文件、不联网（零服务器铁
# 律），备注里的外链不跟随。
_MAX_TCX_LINES = 100_000
_MAX_TCX_TEXT_CHARS = 16_000_000
_MAX_TCX_SCAN_BYTES = 64 * 1024 * 1024
_MAX_TCX_SCAN_ELEMENTS = 400_000


def _tcx_child_text(elem: ElementTree.Element, tag: str) -> str:
    """直属子元素文字（同名取首个），无则空串。"""
    for child in elem:
        if _local_tag(child.tag) == tag:
            return "".join(child.itertext())
    return ""


def _tcx_name_line(elem: ElementTree.Element) -> str:
    return " ".join(_tcx_child_text(elem, "Name").split())


def _tcx_notes_lines(elem: ElementTree.Element) -> list[str]:
    return _geo_desc_lines(_tcx_child_text(elem, "Notes"))


def _tcx_dedupe(block: list[str]) -> list[str]:
    """同块内重复行只留首个（Lap 备注复述活动备注）。"""
    seen: set[str] = set()
    out: list[str] = []
    for line in block:
        if line not in seen:
            seen.add(line)
            out.append(line)
    return out


def _tcx_activity_block(elem: ElementTree.Element) -> list[str]:
    """一个 Activity → 名称/备注/Lap 备注行。

    标准 Activity 无 Name（部分导出
    器自加，照收）；Sport 分类代码、
    Id 时间、Creator 设备、Track 轨
    迹点数值、Extensions 不进。
    """
    block: list[str] = []
    name = _tcx_name_line(elem)
    if name:
        block.append(name)
    block.extend(_tcx_notes_lines(elem))
    for child in elem:
        if _local_tag(child.tag) == "Lap":
            block.extend(_tcx_notes_lines(child))
    return _tcx_dedupe(block)


def _tcx_course_blocks(elem: ElementTree.Element) -> list[list[str]]:
    """一个 Course → 课程块 + 各 CoursePoint 块。

    课程 Name/Notes 先行，航点
    Name/Notes 逐个成块；PointType
    分类代码、位置时间、Creator、
    Track 轨迹点、Extensions 不进。
    """
    blocks: list[list[str]] = []
    block: list[str] = []
    name = _tcx_name_line(elem)
    if name:
        block.append(name)
    block.extend(_tcx_notes_lines(elem))
    if block:
        blocks.append(_tcx_dedupe(block))
    for child in elem:
        if _local_tag(child.tag) != "CoursePoint":
            continue
        point: list[str] = []
        point_name = _tcx_name_line(child)
        if point_name:
            point.append(point_name)
        point.extend(_tcx_notes_lines(child))
        if point:
            blocks.append(_tcx_dedupe(point))
    return blocks


def _tcx_step_names(elem: ElementTree.Element, budget: list[int]) -> list[str]:
    """Workout 步骤名（嵌套 Child/Repeat 步骤按文档序）。"""
    names: list[str] = []
    for child in elem:
        if budget[0] <= 0:
            break
        budget[0] -= 1
        tag = _local_tag(child.tag)
        if tag in {"Extensions", "Creator"}:
            continue
        if tag == "Step":
            name = _tcx_name_line(child)
            if name:
                names.append(name)
        names.extend(_tcx_step_names(child, budget))
    return names


def _tcx_workout_block(elem: ElementTree.Element, budget: list[int]) -> list[str]:
    """一个 Workout → 名称/备注/步骤名行。

    Sport 分类代码、ScheduledOn 日
    期、Creator 设备、步骤时长目标
    数值、Extensions 不进；步骤名
    重复照留（间歇课同名步骤是课
    程结构本身）。
    """
    block: list[str] = []
    name = _tcx_name_line(elem)
    if name:
        block.append(name)
    block.extend(_tcx_notes_lines(elem))
    block.extend(_tcx_step_names(elem, budget))
    return block


def _tcx_collect(
    elem: ElementTree.Element, budget: list[int], blocks: list[list[str]]
) -> None:
    """文档序收集 Activity/Course/Workout 块。

    MultiSportSession 的嵌套活动照
    收；Author/Extensions 整棵跳
    过；已收实体不再向下找（其内
    部 Lap/Step 不是独立实体）。扫
    描元素封顶，大轨迹只取前部。
    """
    for child in elem:
        if budget[0] <= 0:
            return
        budget[0] -= 1
        tag = _local_tag(child.tag)
        if tag in {"Author", "Extensions", "Creator"}:
            continue
        if tag == "Activity":
            block = _tcx_activity_block(child)
            if block:
                blocks.append(block)
            continue
        if tag == "Course":
            blocks.extend(_tcx_course_blocks(child))
            continue
        if tag == "Workout":
            block = _tcx_workout_block(child, budget)
            if block:
                blocks.append(block)
            continue
        _tcx_collect(child, budget, blocks)


def _tcx_lines(document: Path) -> list[str]:
    """一份 TCX → 名称备注行（坏文件回空）。

    只认 TrainingCenterDatabase 根
    （后缀与内容形不符整份拒绝）；
    活动/课程/训练按文档序，块间
    空一行。只有轨迹数值、只有设
    备作者元数据不认。行/字数/扫
    描全封顶，大记录只取前部。
    """
    try:
        data = read_bytes_limited(document, _MAX_TCX_SCAN_BYTES)
    except OSError:
        return []
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) != "TrainingCenterDatabase":
        return []
    budget = [_MAX_TCX_SCAN_ELEMENTS]
    blocks: list[list[str]] = []
    _tcx_collect(root, budget, blocks)
    lines: list[str] = []
    total = 0
    for block in blocks:
        if lines:
            if len(lines) >= _MAX_TCX_LINES:
                return lines
            lines.append("")
            total += 1
        for line in block:
            if len(lines) >= _MAX_TCX_LINES:
                return lines
            if total + len(line) > _MAX_TCX_TEXT_CHARS:
                return lines
            lines.append(line)
            total += len(line)
    return lines


def _expand_tcx(document: Path) -> list[tuple[str, str]]:
    """展开 TCX 运动记录 → [(text, URL)]。

    与 DBF 同缓存口径（ADR-953）：
    名称与备注抽成单个纯文本 .txt
    进 typetype-import-tcx 缓存；
    坏文件/只有轨迹数值没有名称备
    注回 []，调用方按空包承接。只
    读本地文件，不跟随备注外链。
    """
    if not document.name.lower().endswith(TCX_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-tcx")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "TCX 运动记录", _tcx_lines(document))


# ---- HWPX 文档展开（ADR-954） ----
# .hwpx 是 Hancom Hangul 的 OWPML
# 文档（韩国办公软件的开放格式，
# zip 容器）：Contents/section*.xml
# 的 hp:p/hp:t 载正文，表格 hp:tbl
# 行列、题注、图形文字同在节内，
# Contents/content.hpf 载题名与节
# 序，正是跟打素材。样式
# header.xml、预览
# Preview/PrvText.txt（截断预览，
# 不是全文，拿它冒充正文会缺字）、
# BinData 图片、页眉页脚/脚注尾
# 注/公式脚本/控件参数（超链接地
# 址、书签、域参数）不进正文；韩
# 文词间空格有意义，清洗只压连续
# 空白、不删词间空格（与汉字折行
# 清洗口径不同）。只有题名没有正
# 文不认（同 AbiWord）。只读本地
# 文件、不联网（零服务器铁律），
# 域里的外链不跟随。
_MAX_HWPX_LINES = 100_000
_MAX_HWPX_TEXT_CHARS = 16_000_000
_MAX_HWPX_SECTIONS = 1_000
_MAX_HWPX_DEPTH = 200
_HWPX_SECTION_RE = re.compile(r"Contents/section(\d+)\.xml")
_HWPX_SKIP = frozenset(
    {
        "secPr",
        "linesegarray",
        "header",
        "footer",
        "footNote",
        "endNote",
        "equation",
        "ctrl",
    }
)


def _hwpx_clean(text: str) -> str:
    """连续空白压单空格；制表符分格保留。

    韩文词间空格是分词本身，只压不
    删；格内空白同口径。
    """
    cells = [" ".join(cell.split()) for cell in text.split("\t")]
    return "\t".join(cells).strip("\t")


def _hwpx_inline(node: ElementTree.Element, depth: int) -> list[str]:
    """段内行内文字（hp:t 拼接，tab/换行照留）。

    嵌套表格/图形文字/题注不是段内
    文字，由块收集另行收；页眉页
    脚/脚注/公式/控件整棵跳过。
    """
    parts: list[str] = []

    def collect(current: ElementTree.Element, level: int) -> None:
        if level > _MAX_HWPX_DEPTH:
            return
        for child in current:
            tag = _local_tag(child.tag)
            if tag == "t":
                parts.append("".join(child.itertext()))
            elif tag == "tab":
                parts.append("\t")
            elif tag == "lineBreak":
                parts.append("\n")
            elif tag in _HWPX_SKIP or tag in ("tbl", "drawText", "caption"):
                continue
            else:
                collect(child, level + 1)

    collect(node, depth)
    lines = [_hwpx_clean(part) for part in "".join(parts).split("\n")]
    return [line for line in lines if line]


def _hwpx_cell_text(node: ElementTree.Element, depth: int) -> str:
    """表格格文字（格内段落/嵌套表行空格连，不丢段）。"""
    parts: list[str] = []
    _hwpx_collect(node, parts, depth)
    return " ".join(" ".join(part.replace("\t", " ") for part in parts).split())


def _hwpx_table_rows(node: ElementTree.Element, depth: int) -> list[str]:
    """表格 → 题注行 + 行文本（同行格制表符连，空格照留）。"""
    rows: list[str] = []
    for child in node:
        tag = _local_tag(child.tag)
        if tag == "caption":
            _hwpx_collect(child, rows, depth + 1)
        elif tag == "tr":
            cells = [
                _hwpx_cell_text(cell, depth + 1)
                for cell in child
                if _local_tag(cell.tag) == "tc"
            ]
            row = "\t".join(cells)
            if row.strip("\t"):
                rows.append(row)
    return rows


def _hwpx_nested(node: ElementTree.Element, out: list[str], depth: int) -> None:
    """段内嵌套块（表格/图形文字/题注）按文档序收。"""
    if depth > _MAX_HWPX_DEPTH:
        return
    for child in node:
        tag = _local_tag(child.tag)
        if tag in _HWPX_SKIP:
            continue
        if tag in ("tbl", "drawText", "caption"):
            _hwpx_collect(child, out, depth + 1)
        elif tag != "p":
            _hwpx_nested(child, out, depth + 1)


def _hwpx_collect(node: ElementTree.Element, out: list[str], depth: int = 0) -> None:
    """文档序收集段落/表格行（深度与行数封顶）。"""
    if depth > _MAX_HWPX_DEPTH or len(out) >= _MAX_HWPX_LINES:
        return
    tag = _local_tag(node.tag)
    if tag in _HWPX_SKIP:
        return
    if tag == "tbl":
        out.extend(_hwpx_table_rows(node, depth))
    elif tag == "p":
        out.extend(_hwpx_inline(node, depth))
        _hwpx_nested(node, out, depth)
    else:
        for child in node:
            _hwpx_collect(child, out, depth + 1)
            if len(out) >= _MAX_HWPX_LINES:
                break
    if len(out) > _MAX_HWPX_LINES:
        del out[_MAX_HWPX_LINES:]


def _hwpx_section_names(
    bundle: zipfile.ZipFile, budget: list[int]
) -> tuple[list[str], str]:
    """节成员序 + 题名（content.hpf spine 优先）。

    spine 的 itemref 经 manifest 指
    向节成员（文件名序号不等于阅读
    序，删节后更对不上，同 pptx 口
    径）；content.hpf 缺失/坏/指不
    上时回落 section 序号自然序。
    只认 Contents/section<序号>.xml
    形，包外路径不跟随。
    """
    fallback: list[tuple[int, str]] = []
    has_hpf = False
    for info in bundle.infolist():
        if info.filename == "Contents/content.hpf":
            has_hpf = True
        match = _HWPX_SECTION_RE.fullmatch(info.filename)
        if match:
            fallback.append((int(match.group(1)), info.filename))
    fallback_names = [name for _num, name in sorted(set(fallback))]
    title = ""
    ordered: list[str] = []
    if has_hpf:
        root = _office_xml(bundle, "Contents/content.hpf", budget)
        if root is not None and _local_tag(root.tag) == "package":
            manifest: dict[str, str] = {}
            spine: list[str] = []
            for element in root.iter():
                tag = _local_tag(element.tag)
                if tag == "title" and not title:
                    title = _hwpx_clean("".join(element.itertext()))
                elif tag == "item":
                    manifest[element.get("id", "")] = element.get("href", "")
                elif tag == "itemref":
                    spine.append(element.get("idref", ""))
            known = set(fallback_names)
            seen: set[str] = set()
            for idref in spine:
                href = manifest.get(idref, "").split("#", 1)[0].lstrip("/")
                if not href:
                    continue
                resolved = posixpath.normpath(
                    href
                    if href.startswith("Contents/")
                    else posixpath.join("Contents", href)
                )
                if (
                    _HWPX_SECTION_RE.fullmatch(resolved)
                    and resolved in known
                    and resolved not in seen
                ):
                    seen.add(resolved)
                    ordered.append(resolved)
    names = ordered or fallback_names
    return names[:_MAX_HWPX_SECTIONS], title


def _hwpx_lines(document: Path) -> list[str]:
    """一份 HWPX 文档 → 题名与正文行（坏文件回空）。

    题名先行（content.hpf 的
    title），正文按节序、段落序；
    包内无 section 成员、节根不是
    sec、只有题名没有正文回空。正
    文 XML 合计封顶 64MiB、带
    DOCTYPE 的成员拒绝（同办公文
    档口径，防实体膨胀）；行/字数
    封顶，大文档只取前部。
    """
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        return []
    budget = [_MAX_ZIP_TOTAL_BYTES]
    lines: list[str] = []
    total = 0
    has_body = False

    def add(line: str, *, body: bool) -> bool:
        nonlocal total, has_body
        if not line:
            return True
        if len(lines) >= _MAX_HWPX_LINES:
            return False
        if total + len(line) > _MAX_HWPX_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        has_body = has_body or body
        return True

    with bundle:
        names, title = _hwpx_section_names(bundle, budget)
        if not names:
            return []
        if title:
            add(title, body=False)
        for name in names:
            root = _office_xml(bundle, name, budget)
            if root is None or _local_tag(root.tag) != "sec":
                continue
            collected: list[str] = []
            _hwpx_collect(root, collected)
            for line in collected:
                if not add(line, body=True):
                    return lines if has_body else []
    return lines if has_body else []


def _expand_hwpx(document: Path) -> list[tuple[str, str]]:
    """展开 HWPX 文档 → [(text, URL)]。

    与 TCX 同缓存口径（ADR-954）：
    题名与正文抽成单个纯文本 .txt
    进 typetype-import-hwpx 缓存；
    坏文件/只有题名没有正文回 []，
    调用方按空包承接。只读本地文
    件，不跟随域外链。
    """
    if not document.name.lower().endswith(HWPX_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-hwpx")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "HWPX 文档", _hwpx_lines(document))


# ---- Scribus 文档展开（ADR-956） ----
# .sla/.scd 是 Scribus 桌面排版的
# XML 文档：根 SCRIBUSUTF8NEW
# （1.3 起）/SCRIBUSUTF8/SCRIBUS
# （更早），DOCUMENT 下 PAGEOBJECT
# 是页上对象，文本框正文在
# StoryText 子树的 ITEXT CH 属性
# （1.5 起，para/breakline 分段分
# 行）或 PAGEOBJECT 直属 ITEXT
# （1.4 及以前，段落分隔是 CH 里
# 的控制符）。母版页 MASTEROBJECT
# 是每页重复的版式件，同页眉页脚
# 口径不进正文；样式/颜色/字体/
# 图片路径等定义不进。组/表格的
# 嵌套 PAGEOBJECT 各自成框照收。
_MAX_SCRIBUS_LINES = 100_000
_MAX_SCRIBUS_TEXT_CHARS = 16_000_000
_MAX_SCRIBUS_SCAN_BYTES = 64 * 1024 * 1024
_MAX_SCRIBUS_SCAN_ELEMENTS = 400_000
_SCRIBUS_ROOTS = frozenset({"SCRIBUS", "SCRIBUSUTF8", "SCRIBUSUTF8NEW"})
_SCRIBUS_BREAK_TAGS = frozenset({"para", "breakline", "breakframe", "breakcol"})
_SCRIBUS_SKIP_SUBTREES = frozenset({"MASTEROBJECT", "MASTERPAGE"})


def _scribus_clean_line(line: str) -> str:
    """一行清洗：压连续空格、去首尾空白，制表符保留。"""
    return re.sub(r" {2,}", " ", line).strip(" \t")


def _scribus_ch_text(raw: str) -> str:
    """ITEXT CH → 纯文本（段落/行分隔控制符归一为换行）。

    旧版段落分隔是 CH 里的 \x05，
    2028/2029 与 CR/LF 同为分行；
    其余 C0 控制符是版式标记不进
    正文，制表符保留。
    """
    out = []
    for char in raw:
        if char in "\x05\u2028\u2029\r\n":
            out.append("\n")
        elif char == "\t" or ord(char) >= 0x20:
            out.append(char)
    return "".join(out)


def _scribus_frame_lines(frame: ElementTree.Element) -> list[str]:
    """一个 PAGEOBJECT 文本框 → 行（无正文回空）。

    只取直属 StoryText（1.5 起）或
    直属 ITEXT（1.4 及以前），嵌套
    PAGEOBJECT 由外层遍历各自成框，
    不在此重复收。para/breakline
    分段分行、tab 元素成制表符，
    其余子元素（样式引用/标记）跳
    过。
    """
    story = None
    for child in frame:
        if _local_tag(child.tag) == "StoryText":
            story = child
            break
    parts: list[str] = []
    children = list(story) if story is not None else list(frame)
    for child in children:
        tag = _local_tag(child.tag)
        if tag == "ITEXT":
            parts.append(_scribus_ch_text(child.get("CH") or ""))
        elif tag in _SCRIBUS_BREAK_TAGS:
            parts.append("\n")
        elif tag == "tab":
            parts.append("\t")
    lines = [_scribus_clean_line(line) for line in "".join(parts).split("\n")]
    return [line for line in lines if line]


def _scribus_collect(
    elem: ElementTree.Element, budget: list[int], blocks: list[list[str]]
) -> None:
    """文档序收集 PAGEOBJECT 文本框块。

    MASTEROBJECT/MASTERPAGE 整棵跳
    过（母版重复件）；PAGEOBJECT 收
    本框后仍向下找嵌套框（组/表格
    单元格）。扫描元素封顶，大排版
    只取前部。
    """
    for child in elem:
        if budget[0] <= 0:
            return
        budget[0] -= 1
        tag = _local_tag(child.tag)
        if tag in _SCRIBUS_SKIP_SUBTREES:
            continue
        if tag == "PAGEOBJECT":
            block = _scribus_frame_lines(child)
            if block:
                blocks.append(block)
        _scribus_collect(child, budget, blocks)


def _scribus_lines(document: Path) -> list[str]:
    """一份 Scribus 文档 → 题名与正文行（坏文件回空）。

    只认 Scribus 三形根 + DOCUMENT
    （后缀与内容形不符整份拒绝）；
    题名（DOCUMENT TITLE）先行，
    文本框按文档序、框间空一行。
    只有题名/只有母版件不认。行/
    字数/扫描全封顶。
    """
    try:
        data = read_bytes_limited(document, _MAX_SCRIBUS_SCAN_BYTES)
    except OSError:
        return []

    # 旧版段落分隔以 &#x5; 字符引用写
    # 进 CH，expat 拒 <0x20 的字符引
    # 用（制表/换行除外）；解析前把这
    # 类引用归一为换行引用，字面控制
    # 字节同口径。
    def _control_ref(match: re.Match[bytes]) -> bytes:
        code = int(match.group(1), 16) if match.group(1) else int(match.group(2))
        return b"&#10;" if code < 0x20 and code not in (9, 10, 13) else match.group(0)

    data = re.sub(rb"&#x([0-9a-fA-F]+);|&#(\d+);", _control_ref, data)
    data = re.sub(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]", b"\n", data)
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) not in _SCRIBUS_ROOTS:
        return []
    document_elem = None
    for child in root:
        if _local_tag(child.tag) == "DOCUMENT":
            document_elem = child
            break
    if document_elem is None:
        return []
    budget = [_MAX_SCRIBUS_SCAN_ELEMENTS]
    blocks: list[list[str]] = []
    _scribus_collect(document_elem, budget, blocks)
    if not blocks:
        return []
    lines: list[str] = []
    total = 0
    title = _scribus_clean_line(document_elem.get("TITLE") or "")
    if title and title != blocks[0][0]:
        lines.append(title)
        total += len(title)
    for block in blocks:
        if lines and lines[-1] != "" and len(lines) > (1 if title else 0):
            if len(lines) >= _MAX_SCRIBUS_LINES:
                return lines
            lines.append("")
            total += 1
        for line in block:
            if len(lines) >= _MAX_SCRIBUS_LINES:
                return lines
            if total + len(line) > _MAX_SCRIBUS_TEXT_CHARS:
                return lines
            lines.append(line)
            total += len(line)
    return lines


def _expand_scribus(document: Path) -> list[tuple[str, str]]:
    """展开 Scribus 文档 → [(text, URL)]。

    与 HWPX 同缓存口径（ADR-956）：
    题名与正文抽成单个纯文本 .txt
    进 typetype-import-scribus 缓
    存；坏文件/只有题名没有正文回
    []，调用方按空包承接。只读本
    地文件，不跟随图片外链。
    """
    if not document.name.lower().endswith(SCRIBUS_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-scribus")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(
        document, cache, "Scribus 文档", _scribus_lines(document)
    )


# ---- Krita 文档展开（ADR-957） ----
# .kra/.krz 是 Krita 绘画的原生
# 文档（zip 容器）：maindoc.xml
# 根 DOC 下 IMAGE 载画布与图层
# 树，documentinfo.xml 的 about
# 载题名/摘要/说明，文字形状存
# 在形状/矢量图层目录的
# content.svg 里（SVG text 元
# 素）。图层名是组织标记、像素
# 与 mergedimage 合并预览是图
# 像，都不进正文；没有文字形状
# 的纯绘画文档读不出文字不认。
_MAX_KRITA_LINES = 100_000
_MAX_KRITA_TEXT_CHARS = 16_000_000
_MAX_KRITA_SVG_MEMBERS = 2000
_MAX_KRITA_ELEMENTS = 400_000
_KRITA_SVG_RE = re.compile(r"layers/[^/]+\.(?:shapelayer|vectorlayer)/content\.svg")
_KRITA_SKIP = frozenset({"defs", "script", "style", "metadata", "title", "desc"})


def _krita_clean(text: str) -> str:
    """一行清洗：压连续空白、去首尾空白。"""
    return " ".join(text.split())


def _krita_svg_lines(root: ElementTree.Element, budget: list[int]) -> list[str]:
    """一个形状图层 content.svg → 文字行。

    text 元素按文档序（tspan 定位
    分行同 SVG 图表口径 ADR-912），
    defs/script/style/metadata 与
    隐藏子树整棵不进，图片/链接地
    址不读。元素预算全文档共享。
    """
    lines: list[str] = []
    stack = [root]
    while stack:
        if budget[0] <= 0:
            break
        node = stack.pop()
        budget[0] -= 1
        tag = _local_tag(node.tag)
        if node is not root and (tag in _KRITA_SKIP or _svg_hidden(node)):
            continue
        if tag == "text":
            lines.extend(_svg_text_lines(node))
            continue
        stack.extend(reversed(list(node)))
    return lines


def _krita_head(
    bundle: zipfile.ZipFile, names: set[str], budget: list[int]
) -> tuple[str, list[str]]:
    """documentinfo.xml → (题名, 摘要/说明行)。

    about 的 title 先行，abstract
    与 description 随后（同文去
    重）；subject/keyword/作者/
    日期是元数据不进。成员缺失/
    坏/根形不符回空，调用方回落
    IMAGE name。
    """
    if "documentinfo.xml" not in names:
        return "", []
    root = _office_xml(bundle, "documentinfo.xml", budget)
    if root is None or _local_tag(root.tag) != "document-info":
        return "", []
    about = None
    for child in root:
        if _local_tag(child.tag) == "about":
            about = child
            break
    if about is None:
        return "", []
    title = ""
    extra: list[str] = []
    for child in about:
        tag = _local_tag(child.tag)
        if tag == "title" and not title:
            title = _krita_clean("".join(child.itertext()))
        elif tag in ("abstract", "description"):
            for raw in "".join(child.itertext()).splitlines():
                line = _krita_clean(raw)
                if line and line not in extra:
                    extra.append(line)
    return title, extra


def _krita_lines(document: Path) -> list[str]:
    """一份 Krita 文档 → 题名与文字形状行（坏文件回空）。

    只认 zip 容器 + maindoc.xml
    根 DOC/IMAGE（后缀与内容形不
    符整份拒绝）；题名
    （documentinfo title，缺时
    IMAGE name）与摘要先行，形状/
    矢量图层 content.svg 按成员自
    然序、块间空一行。没有文字形
    状不认。成员 XML 合计封顶
    64MiB、带 ENTITY 的成员拒绝
    （同办公文档口径）；行/字数/
    元素全封顶，大画布只取前部。
    """
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        return []
    budget = [_MAX_ZIP_TOTAL_BYTES]
    with bundle:
        names = {info.filename for info in bundle.infolist()}
        if "maindoc.xml" not in names:
            return []
        root = _office_xml(bundle, "maindoc.xml", budget)
        if root is None or _local_tag(root.tag) != "DOC":
            return []
        image = None
        for child in root:
            if _local_tag(child.tag) == "IMAGE":
                image = child
                break
        if image is None:
            return []
        svg_names = sorted(
            (name for name in names if _KRITA_SVG_RE.fullmatch(name)),
            key=lambda name: [
                (0, int(part)) if part.isdigit() else (1, part)
                for part in re.split(r"(\d+)", name)
            ],
        )[:_MAX_KRITA_SVG_MEMBERS]
        elements = [_MAX_KRITA_ELEMENTS]
        blocks: list[list[str]] = []
        for name in svg_names:
            svg_root = _office_xml(bundle, name, budget)
            if svg_root is None or _local_tag(svg_root.tag) != "svg":
                continue
            block = _krita_svg_lines(svg_root, elements)
            if block:
                blocks.append(block)
        if not blocks:
            return []
        title, extra = _krita_head(bundle, names, budget)
        if not title:
            title = _krita_clean(image.get("name") or "")
        head = ([title] if title else []) + [line for line in extra if line != title]
        head = [line for line in head if line != blocks[0][0]]
    lines: list[str] = []
    total = 0

    def add(line: str) -> bool:
        nonlocal total
        if len(lines) >= _MAX_KRITA_LINES:
            return False
        if total + len(line) > _MAX_KRITA_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        return True

    for line in head:
        if not add(line):
            return lines
    for index, block in enumerate(blocks):
        if index and not add(""):
            return lines
        for line in block:
            if not add(line):
                return lines
    return lines


def _expand_krita(document: Path) -> list[tuple[str, str]]:
    """展开 Krita 文档 → [(text, URL)]。

    与 Scribus 同缓存口径
    （ADR-957）：题名与文字形状抽
    成单个纯文本 .txt 进
    typetype-import-krita 缓存；
    坏文件/没有文字形状回 []，调
    用方按空包承接。只读本地文
    件，不跟随图片外链。
    """
    if not document.name.lower().endswith(KRITA_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-krita")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "Krita 文档", _krita_lines(document))


# ---- KiCad 设计文件展开（ADR-958） ----
# .kicad_sch/.kicad_pcb/.kicad_sym/
# .kicad_mod 是 KiCad 电子设计文
# 件（S 表达式纯文本）：原理图/
# PCB 的标题栏、文字与标签、元件
# 值与说明，符号库的符号名与说
# 明，封装的说明与用户文字。库
# 定义（lib_symbols）、位号/封装
# 路径/数据手册等属性、坐标/层/
# 几何不进正文；只有标题栏没有
# 正文不认。
_MAX_KICAD_LINES = 100_000
_MAX_KICAD_TEXT_CHARS = 16_000_000
_MAX_KICAD_SCAN_BYTES = 64 * 1024 * 1024
_MAX_KICAD_NODES = 2_000_000
_MAX_KICAD_DEPTH = 256
_KICAD_ROOTS = {
    ".kicad_sch": frozenset({"kicad_sch"}),
    ".kicad_pcb": frozenset({"kicad_pcb"}),
    ".kicad_sym": frozenset({"kicad_symbol_lib"}),
    ".kicad_mod": frozenset({"footprint", "module"}),
}
_KICAD_TEXT_NODES = frozenset(
    {"text", "label", "global_label", "hierarchical_label", "gr_text", "descr"}
)
_KICAD_SKIP_SUBTREES = frozenset({"lib_symbols", "embedded_fonts"})


def _kicad_clean(text: str) -> str:
    """一行清洗：压连续空白、去首尾空白。"""
    return " ".join(text.split())


def _kicad_parse(text: str) -> list | None:
    """S 表达式 → 嵌套 list（坏形回 None）。

    引号串记 ("s", 值) 与裸原子区
    分；转义只认 KiCad 写出的
    \\" \\\\ \\n \\r \\t，其余反斜杠
    原样保留。节点数/嵌套深度封
    顶，括号不配平、串未闭合、根
    外有残余一律回 None（整份拒
    绝，不猜半份）。
    """
    root: list = []
    stack: list[list] = [root]
    nodes = 0
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char in " \t\r\n":
            index += 1
            continue
        nodes += 1
        if nodes > _MAX_KICAD_NODES:
            return None
        if char == "(":
            if len(stack) > _MAX_KICAD_DEPTH:
                return None
            node: list = []
            stack[-1].append(node)
            stack.append(node)
            index += 1
        elif char == ")":
            if len(stack) == 1:
                return None
            stack.pop()
            index += 1
        elif char == '"':
            index += 1
            parts: list[str] = []
            closed = False
            while index < length:
                current = text[index]
                if current == '"':
                    closed = True
                    index += 1
                    break
                if current == "\\" and index + 1 < length:
                    escaped = text[index + 1]
                    parts.append(
                        {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}.get(
                            escaped, "\\" + escaped
                        )
                    )
                    index += 2
                    continue
                parts.append(current)
                index += 1
            if not closed:
                return None
            stack[-1].append(("s", "".join(parts)))
        else:
            start = index
            while index < length and text[index] not in ' \t\r\n()"':
                index += 1
            stack[-1].append(text[start:index])
    if len(stack) != 1 or len(root) != 1 or not isinstance(root[0], list):
        return None
    return root[0]


def _kicad_head(node: list) -> str:
    """节点首元素原子（无则空串）。"""
    if node and isinstance(node[0], str):
        return node[0]
    return ""


def _kicad_string_arg(node: list, position: int) -> str:
    """节点第 position 个元素是引号串则取其值。"""
    if len(node) > position and isinstance(node[position], tuple):
        return node[position][1]
    return ""


def _kicad_lines(document: Path) -> list[str]:
    """一份 KiCad 设计文件 → 题名与文字行（坏文件回空）。

    后缀与根节点对账（.kicad_sch
    认 kicad_sch、.kicad_pcb 认
    kicad_pcb、.kicad_sym 认
    kicad_symbol_lib、.kicad_mod
    认 footprint/module），不符整
    份拒绝。标题栏题名与注释先
    行；正文按文档序收文字/标签/
    元件值与说明/符号名/封装说明
    与用户文字，同文去重。没有正
    文（只有标题栏/只有几何）不
    认。行/字数/扫描全封顶。
    """
    suffix = next((s for s in KICAD_SUFFIXES if document.name.lower().endswith(s)), "")
    if not suffix:
        return []
    try:
        data = read_bytes_limited(document, _MAX_KICAD_SCAN_BYTES)
    except OSError:
        return []
    tree = _kicad_parse(data.decode("utf-8-sig", errors="replace"))
    if tree is None or _kicad_head(tree) not in _KICAD_ROOTS[suffix]:
        return []
    head: list[str] = []
    body: list[str] = []
    seen: set[str] = set()

    def add(lines: list[str], raw: str) -> None:
        for part in raw.splitlines():
            line = _kicad_clean(part)
            if line and line not in seen:
                seen.add(line)
                lines.append(line)

    def walk(node: list, top_symbol: bool) -> None:
        name = _kicad_head(node)
        if name in _KICAD_SKIP_SUBTREES:
            return
        if name == "title_block":
            for child in node[1:]:
                if not isinstance(child, list):
                    continue
                child_name = _kicad_head(child)
                if child_name == "title":
                    add(head, _kicad_string_arg(child, 1))
                elif child_name == "comment":
                    add(head, _kicad_string_arg(child, 2))
            return
        if name in _KICAD_TEXT_NODES:
            add(body, _kicad_string_arg(node, 1))
            return
        if name == "fp_text":
            if len(node) > 1 and node[1] == "user":
                add(body, _kicad_string_arg(node, 2))
            return
        if name == "property":
            prop = _kicad_string_arg(node, 1)
            if prop == "Description" or (
                prop in ("Value", "Sheet name") and suffix != ".kicad_sym"
            ):
                add(body, _kicad_string_arg(node, 2))
            return
        if name == "symbol" and top_symbol:
            add(body, _kicad_string_arg(node, 1))
        for child in node[1:]:
            if isinstance(child, list):
                walk(child, suffix == ".kicad_sym" and node is tree)

    if suffix == ".kicad_mod":
        add(body, _kicad_string_arg(tree, 1))
    walk(tree, False)
    if not body:
        return []
    lines: list[str] = []
    total = 0
    for line in head + body:
        if len(lines) >= _MAX_KICAD_LINES:
            return lines
        if total + len(line) > _MAX_KICAD_TEXT_CHARS:
            return lines
        lines.append(line)
        total += len(line)
    return lines


def _expand_kicad(document: Path) -> list[tuple[str, str]]:
    """展开 KiCad 设计文件 → [(text, URL)]。

    与 Krita 同缓存口径
    （ADR-958）：题名与文字/标签
    抽成单个纯文本 .txt 进
    typetype-import-kicad 缓存；
    坏文件/没有正文回 []，调用方
    按空包承接。只读本地文件，不
    跟随数据手册/封装外链。
    """
    if not document.name.lower().endswith(KICAD_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-kicad")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(
        document, cache, "KiCad 设计文件", _kicad_lines(document)
    )


# ---- FreeCAD 文档展开（ADR-959） ----
# .FCStd 是 FreeCAD 三维建模的原
# 生文档（zip 容器）：Document.xml
# 载对象树与属性——文档标签与注
# 释、对象改名标签、注释/说明、
# 标注文字（Text 字符串表）、电
# 子表格文字格。自动标签（与对
# 象内部名相同）是组织标记、公
# 式与纯数字格是数据、形状 .brp
# 与视图 GuiDocument.xml 不读；
# 只有几何没有文字不认。
_MAX_FREECAD_LINES = 100_000
_MAX_FREECAD_TEXT_CHARS = 16_000_000
_MAX_FREECAD_ELEMENTS = 400_000
_FREECAD_TEXT_PROPS = frozenset({"Comment", "Description", "Text", "Title"})


def _freecad_clean(text: str) -> str:
    """一行清洗：压连续空白、去首尾空白。"""
    return " ".join(text.split())


def _freecad_prop_lines(prop: ElementTree.Element) -> list[str]:
    """一个字符串/字符串表属性 → 文字行。

    String 取 value，StringList 逐
    项取 value；多行值按行拆。其
    他类型（长度/枚举/链接等）不
    是文字，回空。
    """
    lines: list[str] = []
    for child in prop:
        tag = _local_tag(child.tag)
        if tag == "String":
            values = [child.get("value") or ""]
        elif tag == "StringList":
            values = [
                item.get("value") or ""
                for item in child
                if _local_tag(item.tag) == "String"
            ]
        else:
            continue
        for value in values:
            for part in value.splitlines():
                line = _freecad_clean(part)
                if line:
                    lines.append(line)
    return lines


def _freecad_cell_line(content: str) -> str:
    """电子表格格 content → 文字行（公式/纯数字回空）。

    公式以 = 开头、纯数字（含小
    数/正负号）是数据不进正文；
    文字格原样（FreeCAD 存文字格
    时可能带前导单引号标记，去掉
    一层）。
    """
    text = content.strip()
    if text.startswith("'"):
        text = text[1:].strip()
    if not text or text.startswith("="):
        return ""
    try:
        float(text.replace(",", ""))
    except ValueError:
        return _freecad_clean(text)
    return ""


def _freecad_lines(document: Path) -> list[str]:
    """一份 FreeCAD 文档 → 题名与文字行（坏文件回空）。

    只认 zip 容器 + Document.xml
    根 Document（后缀与内容形不
    符整份拒绝）；文档标签与注释
    先行，正文按对象文档序收改名
    标签（与内部名不同才算用户命
    名）、注释/说明/标题、标注文
    字与电子表格文字格，同文去
    重。没有正文（只有几何/只有
    自动标签）不认。成员 XML 合
    计封顶 64MiB、带 ENTITY 的成
    员拒绝（同办公文档口径）；
    行/字数/元素全封顶，大模型只
    取前部。
    """
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        return []
    budget = [_MAX_ZIP_TOTAL_BYTES]
    with bundle:
        names = {info.filename for info in bundle.infolist()}
        if "Document.xml" not in names:
            return []
        root = _office_xml(bundle, "Document.xml", budget)
        if root is None or _local_tag(root.tag) != "Document":
            return []
        head: list[str] = []
        body: list[str] = []
        seen: set[str] = set()
        elements = [_MAX_FREECAD_ELEMENTS]

        def add(lines: list[str], line: str) -> None:
            if line and line not in seen:
                seen.add(line)
                lines.append(line)

        def take_props(
            props: ElementTree.Element, lines: list[str], object_name: str
        ) -> None:
            for prop in props:
                if elements[0] <= 0:
                    return
                elements[0] -= 1
                if _local_tag(prop.tag) != "Property":
                    continue
                name = prop.get("name") or ""
                if name == "Label":
                    for line in _freecad_prop_lines(prop):
                        if line != object_name:
                            add(lines, line)
                elif name in _FREECAD_TEXT_PROPS:
                    for line in _freecad_prop_lines(prop):
                        add(lines, line)
                elif name == "cells":
                    for cell in prop.iter():
                        if elements[0] <= 0:
                            return
                        elements[0] -= 1
                        if _local_tag(cell.tag) == "Cell":
                            add(body, _freecad_cell_line(cell.get("content") or ""))

        for child in root:
            if elements[0] <= 0:
                break
            elements[0] -= 1
            tag = _local_tag(child.tag)
            if tag == "Properties":
                take_props(child, head, "")
            elif tag == "Objects":
                for obj in child:
                    if elements[0] <= 0:
                        break
                    elements[0] -= 1
                    if _local_tag(obj.tag) != "Object":
                        continue
                    for part in obj:
                        if _local_tag(part.tag) == "Properties":
                            take_props(part, body, obj.get("name") or "")
        if not body:
            return []
    lines: list[str] = []
    total = 0
    for line in head + body:
        if len(lines) >= _MAX_FREECAD_LINES:
            return lines
        if total + len(line) > _MAX_FREECAD_TEXT_CHARS:
            return lines
        lines.append(line)
        total += len(line)
    return lines


def _expand_freecad(document: Path) -> list[tuple[str, str]]:
    """展开 FreeCAD 文档 → [(text, URL)]。

    与 KiCad 同缓存口径
    （ADR-959）：标签与标注文字
    抽成单个纯文本 .txt 进
    typetype-import-freecad 缓
    存；坏文件/没有正文回 []，调
    用方按空包承接。只读本地文
    件，不跟随外部链接对象。
    """
    if not document.name.lower().endswith(FREECAD_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-freecad")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(
        document, cache, "FreeCAD 文档", _freecad_lines(document)
    )


# ---- GIMP 文档展开（ADR-960） ----
# .xcf 是 GIMP 的原生图像文档：
# 头 + 属性表 + 图层指针表，文
# 字图层把文字与排版存进
# gimp-text-layer 寄生虫（序列化
# 的 text/markup），图像注释存
# gimp-comment 寄生虫。像素瓦
# 片/通道/路径/选区/色彩配置不
# 读，图层名是组织标记（文字图
# 层名由文字自动生成）不进正
# 文；没有文字图层不认。只
# seek 读头/属性/图层结构，大
# 文件不全量进内存。
_MAX_GIMP_LINES = 100_000
_MAX_GIMP_TEXT_CHARS = 16_000_000
_MAX_GIMP_LAYERS = 4096
_MAX_GIMP_PROPS = 4096
_MAX_GIMP_PARASITES = 1024
_MAX_GIMP_PARASITE_BYTES = 16 * 1024 * 1024
_GIMP_PROP_END = 0
_GIMP_PROP_COLORMAP = 1
_GIMP_PROP_PARASITES = 21
_GIMP_TAG_RE = re.compile(r"<[^>]*>")


def _gimp_u32(raw, offset: int, size: int) -> int | None:
    """有界读大端 uint32，越界回 None。"""
    if offset < 0 or offset + 4 > size:
        return None
    raw.seek(offset)
    data = raw.read(4)
    if len(data) != 4:
        return None
    return struct.unpack(">I", data)[0]


def _gimp_string(raw, offset: int, size: int, cap: int = 1 << 20):
    """有界读 XCF 字符串 → (文本, 下一偏移) 或 None。

    长度含结尾零字节，0 是空串；
    不以零字节结尾或超封顶是损坏
    形状，整串拒绝。
    """
    length = _gimp_u32(raw, offset, size)
    if length is None:
        return None
    if length == 0:
        return "", offset + 4
    if length > cap or offset + 4 + length > size:
        return None
    raw.seek(offset + 4)
    data = raw.read(length)
    if len(data) != length or not data.endswith(b"\x00"):
        return None
    return data[:-1].decode("utf-8", "replace"), offset + 4 + length


def _gimp_parasites(raw, start: int, end: int, wanted: set[str]):
    """属性负载区间 → {寄生虫名: 数据}（只收 wanted）。

    逐条按名/标志/长度跳读，不收
    的寄生虫（色彩配置/元数据等）
    只 seek 跳过不进内存；收的数
    据封顶只取前部。区间内形状坏
    掉就停，已收的照用。
    """
    found: dict[str, bytes] = {}
    offset = start
    for _ in range(_MAX_GIMP_PARASITES):
        if offset >= end:
            break
        named = _gimp_string(raw, offset, end, cap=4096)
        if named is None:
            break
        name, offset = named
        flags = _gimp_u32(raw, offset, end)
        length = _gimp_u32(raw, offset + 4, end)
        if flags is None or length is None or offset + 8 + length > end:
            break
        offset += 8
        if name in wanted and name not in found:
            raw.seek(offset)
            found[name] = raw.read(min(length, _MAX_GIMP_PARASITE_BYTES))
        offset += length
    return found


def _gimp_props(raw, offset: int, size: int, wanted: set[str]):
    """属性表 → ({寄生虫名: 数据}, 表后偏移) 或 None。

    每条 type/length/负载，负载只
    seek 跳过，唯寄生虫表逐条看；
    PROP_END 收尾。长度越界/表不
    收尾是损坏形状，整表拒绝。
    """
    found: dict[str, bytes] = {}
    for _ in range(_MAX_GIMP_PROPS):
        prop_type = _gimp_u32(raw, offset, size)
        length = _gimp_u32(raw, offset + 4, size)
        if prop_type is None or length is None:
            return None
        offset += 8
        if prop_type == _GIMP_PROP_END:
            return found, offset
        if offset + length > size:
            return None
        if prop_type == _GIMP_PROP_COLORMAP and length >= 4:
            # 历史版本长度词误写 n+4 而
            # 非 3n+4，负载实际仍是
            # 3n+4：按实际长度跳，不让
            # 后面的属性错位。
            count = _gimp_u32(raw, offset, size)
            if count is not None and length == count + 4 != 4 + 3 * count:
                length = 4 + 3 * count
                if offset + length > size:
                    return None
        if prop_type == _GIMP_PROP_PARASITES:
            for name, data in _gimp_parasites(
                raw, offset, offset + length, wanted
            ).items():
                found.setdefault(name, data)
        offset += length
    return None


def _gimp_config_string(data: bytes, key: bytes) -> str:
    """序列化文本里 (key "…") 的字符串值（无则空串）。

    按字节解转义：\\n/\\t/\\r、
    \\"、\\\\ 与八进制字节（非
    ASCII 的 UTF-8 字节常被写成八
    进制），解完再按 UTF-8 还原；
    字符串没收尾（数据封顶截断）
    就取已读到的前部。
    """
    marker = b"(" + key + b' "'
    start = data.find(marker)
    if start < 0:
        return ""
    index = start + len(marker)
    out = bytearray()
    while index < len(data):
        byte = data[index]
        index += 1
        if byte == 0x22:  # 收尾引号
            break
        if byte != 0x5C:  # 非反斜杠原样
            out.append(byte)
            continue
        if index >= len(data):
            break
        esc = data[index]
        index += 1
        if 0x30 <= esc <= 0x37:  # 八进制字节，至多三位
            value = esc - 0x30
            digits = 1
            while digits < 3 and index < len(data) and 0x30 <= data[index] <= 0x37:
                value = value * 8 + data[index] - 0x30
                index += 1
                digits += 1
            out.append(value & 0xFF)
        elif esc == ord("n"):
            out.append(0x0A)
        elif esc == ord("t"):
            out.append(0x09)
        elif esc == ord("r"):
            out.append(0x0D)
        else:
            out.append(esc)
    return bytes(out).decode("utf-8", "replace")


def _gimp_clean_lines(text: str) -> list[str]:
    """多行文本 → 清洗后的非空行（压连续空白）。"""
    return [
        line for line in (" ".join(part.split()) for part in text.splitlines()) if line
    ]


def _gimp_text_lines(data: bytes) -> list[str]:
    """一个 gimp-text-layer 寄生虫 → 文字行。

    纯文本 text 先行；只有排版
    markup 时剥 Pango 标签再解实
    体（标签先剥、&lt; 一类后解，
    正文里的尖括号不误删）。字体/
    字号/颜色等排版键不进正文。
    """
    lines = _gimp_clean_lines(_gimp_config_string(data, b"text"))
    if lines:
        return lines
    markup = _gimp_config_string(data, b"markup")
    if not markup:
        return []
    return _gimp_clean_lines(_html_unescape(_GIMP_TAG_RE.sub("", markup)))


def _gimp_lines(document: Path) -> list[str]:
    """一份 GIMP 文档 → 注释与文字图层行（坏文件回空）。

    只认 gimp xcf 头（file/vNNN，
    CinePaint 的 v100 起不认）与
    画布/图层结构对账；图像注释
    先行，文字图层按图层表序（面
    板自上而下）、块间空一行、同
    文去重。没有文字图层（只有像
    素/图层名/注释）不认。图层/
    属性/寄生虫/行/字数全封顶，
    大画布只取前部。
    """
    try:
        raw = open_regular_file(document, "rb")
    except OSError:
        return []
    with raw:
        try:
            size = os.fstat(raw.fileno()).st_size
        except OSError:
            return []
        if size < 26:
            return []
        raw.seek(0)
        header = raw.read(14)
        if len(header) != 14 or not header.startswith(b"gimp xcf ") or header[13] != 0:
            return []
        token = header[9:13]
        if token == b"file":
            version = 0
        elif token[:1] == b"v" and token[1:].isdigit():
            version = int(token[1:])
        else:
            return []
        if version >= 100:
            return []
        width = _gimp_u32(raw, 14, size)
        height = _gimp_u32(raw, 18, size)
        base_type = _gimp_u32(raw, 22, size)
        if not width or not height or base_type not in (0, 1, 2):
            return []
        # 精度字段 v4 起才有；指针 v11
        # 起 64 位，此前 32 位。
        offset = 30 if version >= 4 else 26
        props = _gimp_props(raw, offset, size, {"gimp-comment"})
        if props is None:
            return []
        image_parasites, offset = props
        pointer_size = 8 if version >= 11 else 4
        layer_offsets: list[int] = []
        while len(layer_offsets) < _MAX_GIMP_LAYERS:
            if offset + pointer_size > size:
                return []
            raw.seek(offset)
            data = raw.read(pointer_size)
            offset += pointer_size
            if len(data) != pointer_size:
                return []
            pointer = int.from_bytes(data, "big")
            if pointer == 0:
                break
            if pointer >= size:
                return []
            layer_offsets.append(pointer)
        blocks: list[list[str]] = []
        for layer_offset in layer_offsets:
            layer_width = _gimp_u32(raw, layer_offset, size)
            layer_height = _gimp_u32(raw, layer_offset + 4, size)
            layer_type = _gimp_u32(raw, layer_offset + 8, size)
            if (
                layer_width is None
                or layer_height is None
                or layer_type is None
                or layer_type > 5
            ):
                continue
            named = _gimp_string(raw, layer_offset + 12, size)
            if named is None:
                continue
            _name, props_offset = named
            props = _gimp_props(raw, props_offset, size, {"gimp-text-layer"})
            if props is None:
                continue
            data = props[0].get("gimp-text-layer")
            if data:
                lines = _gimp_text_lines(data)
                if lines:
                    blocks.append(lines)
        if not blocks:
            return []
        comment = image_parasites.get("gimp-comment", b"")
        head = _gimp_clean_lines(comment.decode("utf-8", "replace"))
    lines: list[str] = []
    seen: set[str] = set()
    total = 0

    def add(line: str) -> bool:
        nonlocal total
        if len(lines) >= _MAX_GIMP_LINES:
            return False
        if total + len(line) > _MAX_GIMP_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        return True

    for line in head:
        if line not in seen:
            seen.add(line)
            if not add(line):
                return lines
    for block in blocks:
        fresh = []
        for line in block:
            if line not in seen:
                seen.add(line)
                fresh.append(line)
        if not fresh:
            continue
        if lines and not add(""):
            return lines
        for line in fresh:
            if not add(line):
                return lines
    return lines


def _expand_gimp(document: Path) -> list[tuple[str, str]]:
    """展开 GIMP 文档 → [(text, URL)]。

    与 FreeCAD 同缓存口径
    （ADR-960）：注释与文字图层抽
    成单个纯文本 .txt 进
    typetype-import-gimp 缓存；坏
    文件/没有文字图层回 []，调用
    方按空包承接。只读本地文件，
    不跟随链接图层的外链文件。
    """
    if not document.name.lower().endswith(GIMP_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-gimp")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "GIMP 文档", _gimp_lines(document))


# ---- InDesign IDML 文档展开（ADR-961） ----
# .idml 是 InDesign 的开放交换包
# （zip 容器）：mimetype 定类、
# designmap.xml 索引跨页/母版/故
# 事，正文在 Stories/Story_*.xml
# 的 ParagraphStyleRange/
# CharacterStyleRange/Content 里。
# 跨页 TextFrame 的 ParentStory 定
# 阅读序（文件名序号不是页序），
# 只挂母版页的故事是页眉页脚组
# 织文字不进正文；样式/字体/颜
# 色/几何/链接图不读，XML/
# BackingStory 是标记副本不收，
# Resources 的样式名不进正文。
_MAX_IDML_LINES = 100_000
_MAX_IDML_TEXT_CHARS = 16_000_000
_MAX_IDML_ELEMENTS = 400_000
_MAX_IDML_STORIES = 4096
_IDML_MIMETYPE = b"application/vnd.adobe.indesign-idml-package"
_IDML_SKIP_SUBTREES = frozenset({"StoryPreference", "InCopyExportOption"})


def _idml_clean(text: str) -> str:
    """一行清洗：去软连字符、压连续空白、去首尾空白。"""
    return " ".join(text.replace("\u00ad", "").split())


def _idml_paragraph_lines(node: ElementTree.Element, elements: list[int]) -> list[str]:
    """一个 ParagraphStyleRange → 行。

    Content 运行按文档序直接拼接
    （运行常在词中切分，不补空
    格），Br 是段内换行；表格与脚
    注/注释随段出现的位置展开，
    前后文字不被表格吞掉。
    """
    lines: list[str] = []
    parts: list[str] = []

    def flush() -> None:
        for part in "".join(parts).splitlines():
            line = _idml_clean(part)
            if line:
                lines.append(line)
        parts.clear()

    def walk(current: ElementTree.Element) -> None:
        for child in current:
            if elements[0] <= 0:
                return
            elements[0] -= 1
            tag = _local_tag(child.tag)
            if tag == "Content":
                parts.append("".join(child.itertext()))
            elif tag == "Br":
                parts.append("\n")
            elif tag == "Table":
                flush()
                lines.extend(_idml_table_lines(child, elements))
            elif tag in ("Footnote", "Note"):
                flush()
                lines.extend(_idml_block_lines(child, elements))
            elif tag in _IDML_SKIP_SUBTREES:
                continue
            else:
                walk(child)

    walk(node)
    flush()
    return lines


def _idml_table_lines(node: ElementTree.Element, elements: list[int]) -> list[str]:
    """一个 Table → 行（格以制表符分隔，同表格口径）。"""
    lines: list[str] = []
    for row in node:
        if elements[0] <= 0:
            break
        elements[0] -= 1
        if _local_tag(row.tag) != "Row":
            continue
        cells: list[str] = []
        for cell in row:
            if elements[0] <= 0:
                break
            elements[0] -= 1
            if _local_tag(cell.tag) != "Cell":
                continue
            cell_lines = _idml_block_lines(cell, elements)
            cells.append(" ".join(line.replace("\t", " ") for line in cell_lines))
        while cells and not cells[-1]:
            cells.pop()
        if any(cells):
            lines.append("\t".join(cells))
    return lines


def _idml_block_lines(node: ElementTree.Element, elements: list[int]) -> list[str]:
    """故事/格/脚注容器 → 段落行（文档序）。"""
    lines: list[str] = []

    def walk(current: ElementTree.Element) -> None:
        for child in current:
            if elements[0] <= 0:
                return
            elements[0] -= 1
            tag = _local_tag(child.tag)
            if tag == "ParagraphStyleRange":
                lines.extend(_idml_paragraph_lines(child, elements))
            elif tag == "Table":
                lines.extend(_idml_table_lines(child, elements))
            elif tag in _IDML_SKIP_SUBTREES:
                continue
            else:
                walk(child)

    walk(node)
    return lines


def _idml_story_lines(root: ElementTree.Element, elements: list[int]) -> list[str]:
    """一个故事成员根 → 正文行（根形不符回空）。"""
    if _local_tag(root.tag) == "Story":
        return _idml_block_lines(root, elements)
    for child in root:
        if _local_tag(child.tag) == "Story":
            return _idml_block_lines(child, elements)
    return []


def _idml_title(bundle: zipfile.ZipFile, names: set[str], budget: list[int]) -> str:
    """META-INF/metadata.xml 的 XMP dc:title → 题名。"""
    if "META-INF/metadata.xml" not in names:
        return ""
    root = _office_xml(bundle, "META-INF/metadata.xml", budget)
    if root is None:
        return ""
    for element in root.iter():
        if _local_tag(element.tag) != "title":
            continue
        for sub in element.iter():
            if _local_tag(sub.tag) == "li" and sub.text:
                return _idml_clean(sub.text)
        if element.text:
            return _idml_clean(element.text)
    return ""


def _idml_lines(document: Path) -> list[str]:
    """一份 IDML 文档 → 题名与故事正文行（坏包回空）。

    只认 zip 容器 + mimetype 定类
    + designmap.xml 根 Document +
    Stories 故事成员（后缀与内容
    形不符整份拒绝）；XMP 题名先
    行，正文按跨页 TextFrame 的
    ParentStory 阅读序收故事，块
    间空一行，未上版故事随后，只
    挂母版页的故事不收。同文段落
    是正文（副歌/重复标题）不去
    重。没有故事正文不认。成员
    XML 合计封顶 64MiB、带
    ENTITY 的成员拒绝（同办公文
    档口径）；故事/行/字数/元素
    全封顶，大文档只取前部。
    """
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        return []
    budget = [_MAX_ZIP_TOTAL_BYTES]
    elements = [_MAX_IDML_ELEMENTS]
    with bundle:
        names = {info.filename for info in bundle.infolist()}
        if "mimetype" not in names or "designmap.xml" not in names:
            return []
        mime = _epub_member_bytes(bundle, "mimetype", 4096)
        if mime is None or mime.strip() != _IDML_MIMETYPE:
            return []
        designmap = _office_xml(bundle, "designmap.xml", budget)
        if designmap is None or _local_tag(designmap.tag) != "Document":
            return []
        story_members = [
            name
            for name in names
            if name.startswith("Stories/") and name.lower().endswith(".xml")
        ]
        if not story_members:
            return []
        by_id: dict[str, str] = {}
        for name in story_members:
            stem = name.rsplit("/", 1)[-1][:-4]
            if stem.startswith("Story_"):
                by_id[stem[len("Story_") :]] = name
        spread_srcs: list[str] = []
        master_srcs: list[str] = []
        story_srcs: list[str] = []
        for child in designmap:
            src = child.get("src") or ""
            if not src:
                continue
            tag = _local_tag(child.tag)
            if tag == "Spread":
                spread_srcs.append(src)
            elif tag == "MasterSpread":
                master_srcs.append(src)
            elif tag == "Story":
                story_srcs.append(src)

        def frame_story_ids(srcs: list[str]) -> list[str]:
            ids: list[str] = []
            for src in srcs[:_MAX_IDML_STORIES]:
                if src not in names:
                    continue
                root = _office_xml(bundle, src, budget)
                if root is None:
                    continue
                for element in root.iter():
                    if elements[0] <= 0:
                        break
                    elements[0] -= 1
                    if _local_tag(element.tag) == "TextFrame":
                        parent = element.get("ParentStory") or ""
                        if parent:
                            ids.append(parent)
            return ids

        ordered: list[str] = []
        seen_members: set[str] = set()
        for story_id in frame_story_ids(spread_srcs):
            member = by_id.get(story_id)
            if member and member not in seen_members:
                seen_members.add(member)
                ordered.append(member)
        master_members = {
            by_id[story_id]
            for story_id in frame_story_ids(master_srcs)
            if story_id in by_id
        }
        for src in story_srcs:
            if src in names and src not in seen_members and src not in master_members:
                seen_members.add(src)
                ordered.append(src)
        for name in sorted(story_members, key=natural_sort_key):
            if name not in seen_members and name not in master_members:
                seen_members.add(name)
                ordered.append(name)
        blocks: list[list[str]] = []
        for member in ordered[:_MAX_IDML_STORIES]:
            root = _office_xml(bundle, member, budget)
            if root is None:
                continue
            block = _idml_story_lines(root, elements)
            if block:
                blocks.append(block)
            if elements[0] <= 0:
                break
        if not blocks:
            return []
        title = _idml_title(bundle, names, budget)
    lines: list[str] = []
    total = 0

    def add(line: str) -> bool:
        nonlocal total
        if len(lines) >= _MAX_IDML_LINES:
            return False
        if total + len(line) > _MAX_IDML_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        return True

    if title and all(title not in block for block in blocks):
        if not add(title):
            return lines
    for index, block in enumerate(blocks):
        if index and not add(""):
            return lines
        for line in block:
            if not add(line):
                return lines
    return lines


def _expand_idml(document: Path) -> list[tuple[str, str]]:
    """展开 IDML 文档 → [(text, URL)]。

    与 GIMP 同缓存口径
    （ADR-961）：题名与故事正文
    抽成单个纯文本 .txt 进
    typetype-import-idml 缓存；坏
    包/没有故事正文回 []，调用方
    按空包承接。只读本地文件，不
    跟随链接图与外链。
    """
    if not document.name.lower().endswith(IDML_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-idml")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(
        document, cache, "InDesign IDML 文档", _idml_lines(document)
    )


# ---- Illustrator 文档展开（ADR-962） ----


def _expand_illustrator(document: Path) -> list[tuple[str, str]]:
    """展开 Illustrator 文档 → [(text, URL)]。

    只看文件头分发（ADR-962）：现代形
    %PDF- 头走 PDF 展开单点（ADR-873，
    画板即 PDF 页逐页抽文字层，PieceInfo
    私有编辑数据流从不读）；旧版形 %!PS
    头（或 DOS EPS 二进制预览头）走
    PostScript 展开单点（ADR-918，Tx/TX
    文本算子、私有段与 %%EOF 后私有副
    本不扫）。头形不符、未勾 PDF 兼容
    （页上无文字层）、文字已转曲、损坏
    一律回 []，调用方按空包承接。缓存/
    封顶与两单点同口径。
    """
    if not document.name.lower().endswith(ILLUSTRATOR_SUFFIXES):
        return []
    try:
        with open_regular_file(document, "rb") as handle:
            head = handle.read(1024)
    except OSError:
        return []
    stripped = head.removeprefix(codecs.BOM_UTF8).lstrip()
    if stripped.startswith(b"%PDF-"):
        return _expand_pdf(document)
    if stripped.startswith(b"%!PS") or head.startswith(b"\xc5\xd0\xd3\xc6"):
        return _expand_postscript(document)
    return []


# ---- MindManager 导图展开（ADR-963） ----

_MAX_MMAP_ELEMENTS = 400_000
_MMAP_SKIP_SUBTREES = frozenset(
    {
        "Styles",
        "Style",
        "Markers",
        "IconMarkers",
        "Legend",
        "DocumentProperties",
        "Attachments",
        "Attachment",
    }
)
_MMAP_NOTE_BLOCKS = frozenset(
    {"p", "li", "div", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "tr"}
)


def _mmap_clean(text: str) -> str:
    """一行清洗：去软连字符、压连续空白、去首尾空白。"""
    return " ".join(text.replace("\u00ad", "").split())


def _mmap_direct_text(node: ElementTree.Element) -> str:
    """主题/关系/边界的直接 Text 子元素 → 纯文本。

    PlainText 属性是显示文字的单点；
    缺失时退到 Text 元素内文本（字体
    子元素无文本，不会混入）。
    """
    for child in node:
        if _local_tag(child.tag) != "Text":
            continue
        plain = child.get("PlainText") or ""
        if plain.strip():
            return plain
        return "".join(child.itertext())
    return ""


def _mmap_notes_lines(topic: ElementTree.Element) -> list[str]:
    """主题 Notes → 备注行（XHTML 块序/纯文本）。

    备注是 XHTML 文档：段落/列表/标题
    逐块成行、表格行以制表符分格；
    无 XHTML 元素时退到元素文本，文本
    本身是转义标记时走网页片段抽取。
    同一备注只取一种表示，不重复。
    """
    notes = None
    for child in topic:
        if _local_tag(child.tag) == "Notes":
            notes = child
            break
    if notes is None:
        return []
    plain_attr = notes.get("PlainText") or ""
    if plain_attr.strip():
        return [
            line
            for line in (_mmap_clean(part) for part in plain_attr.splitlines())
            if line
        ]
    html_root = None
    for element in notes.iter():
        if _local_tag(element.tag).lower() == "html":
            html_root = element
            break
    if html_root is not None:
        lines: list[str] = []
        stack = list(reversed(list(html_root)))
        while stack:
            element = stack.pop()
            tag = _local_tag(element.tag).lower()
            if tag in ("script", "style", "head"):
                continue
            if tag == "tr":
                cells = [
                    _mmap_clean("".join(cell.itertext()))
                    for cell in element
                    if _local_tag(cell.tag).lower() in ("td", "th")
                ]
                while cells and not cells[-1]:
                    cells.pop()
                if any(cells):
                    lines.append("\t".join(cells))
                continue
            if tag in _MMAP_NOTE_BLOCKS and not any(
                _local_tag(sub.tag).lower() in _MMAP_NOTE_BLOCKS
                for sub in element.iter()
                if sub is not element
            ):
                line = _mmap_clean("".join(element.itertext()))
                if line:
                    lines.append(line)
                continue
            stack.extend(reversed(list(element)))
        if lines:
            return lines
    raw = "".join(notes.itertext())
    if "<" in raw and ">" in raw:
        lines = [
            line
            for line in (_mmap_clean(part) for part in _html_fragment_lines(raw))
            if line
        ]
        if lines:
            return lines
    return [line for line in (_mmap_clean(part) for part in raw.splitlines()) if line]


def _mmap_items(root: ElementTree.Element) -> list[tuple[int, str, list[str], list]]:
    """导图根 → 节点流 (深度, 主题, 备注, 标签)。

    中心主题在前，子主题递归、标注
    主题随后（同缩进一层），浮动主
    题回顶层殿后；关系/边界标签作
    顶层节点、其标注主题缩进一层。
    样式/图例/附件等非正文子树不进。
    迭代栈走树，深嵌套不爆递归；
    元素封顶，大图只取前部。
    """
    items: list[tuple[int, str, list[str], list]] = []
    elements = _MAX_MMAP_ELEMENTS
    stack: list[tuple[ElementTree.Element, int]] = [
        (child, 0) for child in reversed(list(root))
    ]
    while stack:
        if elements <= 0:
            break
        node, depth = stack.pop()
        elements -= 1
        tag = _local_tag(node.tag)
        if tag in _MMAP_SKIP_SUBTREES:
            continue
        if tag == "Topic":
            items.append((depth, _mmap_direct_text(node), _mmap_notes_lines(node), []))
            containers = [
                child for child in node if _local_tag(child.tag).endswith("Topics")
            ]
            order = {"SubTopics": 0, "CalloutTopics": 1, "FloatingTopics": 3}
            containers.sort(key=lambda c: order.get(_local_tag(c.tag), 2))
            for container in reversed(containers):
                child_depth = (
                    0 if _local_tag(container.tag) == "FloatingTopics" else depth + 1
                )
                stack.append((container, child_depth))
            continue
        if tag in ("Relationship", "Boundary"):
            label = _mmap_direct_text(node)
            if label.strip():
                items.append((depth, label, _mmap_notes_lines(node), []))
            for child in reversed(list(node)):
                child_depth = (
                    depth + 1 if _local_tag(child.tag) == "CalloutTopics" else depth
                )
                stack.append((child, child_depth))
            continue
        if tag == "FloatingTopics":
            for child in reversed(list(node)):
                stack.append((child, 0))
            continue
        for child in reversed(list(node)):
            stack.append((child, depth))
    return items


def _mmap_lines(document: Path) -> list[str]:
    """一份 MindManager 导图 → 主题与备注行（坏包回空）。

    .mmap/.mmat 是 zip 包、Document.xml
    是导图本体；.xmmap/.xmmat 是同一
    XML 裸存。根须是 Map 且带 Mindjet
    命名空间或 OneTopic 中心主题
    （后缀与内容形不符整份拒绝）。
    层级由缩进表达（同大纲口径，
    ADR-882），备注缩进一层跟在主题
    后；图标/任务/链接/附件/样式不
    进正文。成员 XML 封顶 64MiB、带
    ENTITY 的拒绝（同办公文档口径）；
    节点/字数封顶同大纲。没有主题
    文字与备注不认。
    """
    root = None
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        bundle = None
    if bundle is not None:
        budget = [_MAX_ZIP_TOTAL_BYTES]
        with bundle:
            names = {info.filename for info in bundle.infolist()}
            member = next(
                (name for name in names if name.lower() == "document.xml"),
                "",
            )
            if not member:
                return []
            root = _office_xml(bundle, member, budget)
    else:
        try:
            data = read_bytes_limited(document, _MAX_ZIP_TOTAL_BYTES)
        except OSError:
            return []
        root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag) != "Map":
        return []
    namespace = root.tag[1:].split("}", 1)[0] if root.tag.startswith("{") else ""
    has_center = any(_local_tag(child.tag) == "OneTopic" for child in root)
    if "mindjet" not in namespace.lower() and not has_center:
        return []
    items = _mmap_items(root)
    if not any(title.strip() or notes for _d, title, notes, _l in items):
        return []
    return _collect_outline(items)


def _expand_mmap(document: Path) -> list[tuple[str, str]]:
    """展开 MindManager 导图 → [(text, URL)]。

    与 IDML 同缓存口径（ADR-963）：
    主题与备注抽成单个纯文本 .txt
    进 typetype-import-mmap 缓存；
    坏包/没有主题文字回 []，调用方
    按空包承接。只读本地文件，不跟
    随链接与附件。
    """
    if not document.name.lower().endswith(MMAP_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-mmap")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(
        document, cache, "MindManager 导图", _mmap_lines(document)
    )


# ---- SimpleMind 导图展开（ADR-964） ----

_MAX_SMMX_TOPICS = 100_000
_SMMX_RTF_MARKER = re.compile(r"\\([*/~_^`])(.*?)\\\1", re.DOTALL)


def _smmx_decode(text: str, textfmt: str) -> str:
    """SimpleMind 主题/备注文字 → 纯文本。

    textfmt=rtf1 时反斜杠 N 是换行、
    成对星号一类标记是粗斜删下划线
    等行内格式，只留文字本身；普通
    形原样。软连字符去掉（同
    MindManager 口径）。
    """
    text = text.replace("\u00ad", "")
    if textfmt != "rtf1":
        return text
    text = text.replace("\\N", "\n")
    for _ in range(8):
        stripped = _SMMX_RTF_MARKER.sub(r"\2", text)
        if stripped == text:
            break
        text = stripped
    return text


def _smmx_element_text(element: ElementTree.Element) -> str:
    """子元素文字：@text 优先，退到元素内文本。"""
    raw = element.get("text") or ""
    if raw.strip():
        return _smmx_decode(raw, element.get("textfmt") or "")
    return _smmx_decode("".join(element.itertext()), element.get("textfmt") or "")


def _smmx_topic_parts(
    topic: ElementTree.Element,
) -> tuple[str, list[str], list[str]]:
    """一个 topic → (标题, 备注行, 标签)。

    标题在 @text（缺失退到 text 子
    元素）；备注在 @note 或 note/
    notes 子元素，标签在 label 子
    元素（或 labels 容器内）；样式/
    图标/位置子元素不进正文。
    """
    title = _smmx_decode(topic.get("text") or "", topic.get("textfmt") or "")
    notes: list[str] = []
    labels: list[str] = []
    raw_note = topic.get("note") or ""
    if raw_note.strip():
        notes.extend(
            line
            for line in _smmx_decode(raw_note, topic.get("textfmt") or "").splitlines()
            if line.strip()
        )
    for child in topic:
        tag = _local_tag(child.tag).lower()
        if tag == "text" and not title.strip():
            title = _smmx_element_text(child)
        elif tag in ("note", "notes"):
            notes.extend(
                line for line in _smmx_element_text(child).splitlines() if line.strip()
            )
        elif tag == "label":
            label = _smmx_element_text(child).strip()
            if label:
                labels.append(label)
        elif tag == "labels":
            for sub in child:
                if _local_tag(sub.tag).lower() == "label":
                    label = _smmx_element_text(sub).strip()
                    if label:
                        labels.append(label)
    return title, notes, labels


def _smmx_relation_labels(mindmap: ElementTree.Element) -> list[str]:
    """跨连线标签 → 顶层节点文字（无标签不进）。

    relation/crosslink 的 @text/@label
    或 label/text 子元素是连线说明；
    连线本身的端点/样式不进正文。
    """
    labels: list[str] = []
    for element in mindmap.iter():
        if _local_tag(element.tag).lower() not in ("relation", "crosslink"):
            continue
        raw = element.get("text") or element.get("label") or ""
        label = _smmx_decode(raw, element.get("textfmt") or "").strip()
        if not label:
            for child in element:
                if _local_tag(child.tag).lower() in ("label", "text"):
                    label = _smmx_element_text(child).strip()
                    if label:
                        break
        if label:
            labels.append(label)
    return labels


def _smmx_items(root: ElementTree.Element) -> list[tuple[int, str, list[str], list]]:
    """导图根 → 节点流 (深度, 主题, 备注, 标签)。

    topics 是扁平列表、层级由
    @parent 指回 @id（中心主题
    parent=-1，可多个）；按文档序
    深度优先，父缺失的孤儿回顶层，
    环形引用靠已访集断开不死循环。
    多个 mindmap 依次展开，跨连线
    标签作顶层节点殿后。主题封顶。
    """
    if _local_tag(root.tag).lower() == "mindmap":
        mindmaps = [root]
    else:
        mindmaps = [
            child for child in root if _local_tag(child.tag).lower() == "mindmap"
        ] or [root]
    items: list[tuple[int, str, list[str], list]] = []
    for mindmap in mindmaps:
        topics: list[ElementTree.Element] = []
        for element in mindmap.iter():
            if _local_tag(element.tag).lower() == "topics":
                topics.extend(
                    child
                    for child in element
                    if _local_tag(child.tag).lower() == "topic"
                )
        topics = topics[:_MAX_SMMX_TOPICS]
        ids = {topic.get("id") for topic in topics if topic.get("id") not in (None, "")}
        children: dict[str, list[ElementTree.Element]] = {}
        roots: list[ElementTree.Element] = []
        for topic in topics:
            parent = topic.get("parent")
            if parent in (None, "", "-1") or parent not in ids:
                roots.append(topic)
            else:
                children.setdefault(parent, []).append(topic)
        visited: set[int] = set()
        stack: list[tuple[ElementTree.Element, int]] = [
            (topic, 0) for topic in reversed(roots)
        ]
        while stack:
            topic, depth = stack.pop()
            if id(topic) in visited:
                continue
            visited.add(id(topic))
            title, notes, labels = _smmx_topic_parts(topic)
            items.append((depth, title, notes, labels))
            for child in reversed(children.get(topic.get("id") or "", [])):
                stack.append((child, depth + 1))
        # 环里够不着的主题回顶层，不丢正文。
        for topic in topics:
            if id(topic) not in visited:
                title, notes, labels = _smmx_topic_parts(topic)
                items.append((0, title, notes, labels))
        for label in _smmx_relation_labels(mindmap):
            items.append((0, label, [], []))
    return items


def _smmx_lines(document: Path) -> list[str]:
    """一份 SimpleMind 导图 → 主题与备注行（坏包回空）。

    .smmx 是 zip 包（document/
    mindmap.xml 是导图本体）或同一
    XML 裸存双形。根须是
    simplemind-mindmaps（或带
    topics 的 mindmap），后缀与内
    容形不符整份拒绝。层级由缩进
    表达（同大纲口径，ADR-882），
    备注缩进一层跟在主题后、标签
    并到标题行尾；样式/图标/位置/
    附件不进正文。成员 XML 封顶
    64MiB、带 ENTITY 的拒绝（同办
    公文档口径）；节点/字数封顶同
    大纲。没有主题文字与备注不认。
    """
    root = None
    try:
        bundle = zipfile.ZipFile(document)
    except (OSError, zipfile.BadZipFile):
        bundle = None
    if bundle is not None:
        budget = [_MAX_ZIP_TOTAL_BYTES]
        with bundle:
            names = [info.filename for info in bundle.infolist()]
            member = next(
                (n for n in names if n.lower() == "document/mindmap.xml"),
                "",
            ) or next(
                (
                    n
                    for n in names
                    if n.lower() == "mindmap.xml" or n.lower().endswith("/mindmap.xml")
                ),
                "",
            )
            if not member:
                return []
            root = _office_xml(bundle, member, budget)
    else:
        try:
            data = read_bytes_limited(document, _MAX_ZIP_TOTAL_BYTES)
        except OSError:
            return []
        root = _parse_outline_xml(data)
    if root is None:
        return []
    root_tag = _local_tag(root.tag).lower()
    if root_tag == "mindmap":
        if not any(
            _local_tag(element.tag).lower() == "topics" for element in root.iter()
        ):
            return []
    elif root_tag != "simplemind-mindmaps":
        return []
    items = _smmx_items(root)
    if not any(title.strip() or notes for _d, title, notes, _l in items):
        return []
    return _collect_outline(items)


def _expand_smmx(document: Path) -> list[tuple[str, str]]:
    """展开 SimpleMind 导图 → [(text, URL)]。

    与 MindManager 同缓存口径
    （ADR-964）：主题与备注抽成单
    个纯文本 .txt 进
    typetype-import-smmx 缓存；坏
    包/没有主题文字回 []，调用方按
    空包承接。只读本地文件，不跟随
    链接与附件。
    """
    if not document.name.lower().endswith(SMMX_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-smmx")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(
        document, cache, "SimpleMind 导图", _smmx_lines(document)
    )


# ---- CmapTools 概念图展开（ADR-965） ----
_MAX_CXL_NODES = 100_000


def _cxl_label(element: ElementTree.Element) -> str:
    """概念/连接词文字：@label 优先，缺失退到元素文本。"""
    raw = element.get("label") or ""
    if not raw.strip():
        raw = "".join(element.itertext())
    return raw.strip()


def _cxl_table(
    cmap_map: ElementTree.Element, list_tag: str, item_tag: str
) -> list[tuple[str, str]]:
    """map 内一张表 → [(id, label)] 文档序（重 id 首个胜）。"""
    rows: list[tuple[str, str]] = []
    seen: set[str] = set()
    for container in cmap_map:
        if _local_tag(container.tag).lower() != list_tag:
            continue
        for element in container:
            if _local_tag(element.tag).lower() != item_tag:
                continue
            node_id = element.get("id") or ""
            if not node_id or node_id in seen:
                continue
            seen.add(node_id)
            rows.append((node_id, _cxl_label(element)))
            if len(rows) >= _MAX_CXL_NODES:
                return rows
    return rows


def _cxl_lines(document: Path) -> list[str]:
    """一份 CmapTools 概念图 → 命题与概念行（坏文件回空）。

    .cxl 是 XML：根 cmap、map 内
    concept/linking-phrase/
    connection 三表靠 id 互指。
    命题链（概念—连接词—概念）
    成行：proposition-list 在场
    时按其 prop-conn 序串链，缺
    席时由连接表把概念→连接词→
    概念配对、概念直连概念成箭
    头行；没进任何命题的孤立概
    念殿后逐行，res-meta 题名居
    首。样式/位置/资源链接/嵌套
    容器不进正文。文件封顶
    64MiB、带 ENTITY 的拒绝（同
    大纲口径）；节点/字数封顶同
    大纲。没有概念文字不认。
    """
    try:
        data = read_bytes_limited(document, _MAX_ZIP_TOTAL_BYTES)
    except OSError:
        return []
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag).lower() != "cmap":
        return []
    cmap_map = next(
        (c for c in root if _local_tag(c.tag).lower() == "map"),
        None,
    )
    if cmap_map is None:
        return []
    concepts = _cxl_table(cmap_map, "concept-list", "concept")
    phrases = _cxl_table(cmap_map, "linking-phrase-list", "linking-phrase")
    labels = dict(concepts)
    labels.update(dict(phrases))
    if not any(label for _node_id, label in concepts):
        return []
    connections: dict[str, tuple[str, str]] = {}
    ordered: list[tuple[str, str]] = []
    for container in cmap_map:
        if _local_tag(container.tag).lower() != "connection-list":
            continue
        for element in container:
            if _local_tag(element.tag).lower() != "connection":
                continue
            from_id = element.get("from-id") or ""
            to_id = element.get("to-id") or ""
            if not from_id or not to_id:
                continue
            conn_id = element.get("id") or ""
            if conn_id and conn_id not in connections:
                connections[conn_id] = (from_id, to_id)
            ordered.append((from_id, to_id))
            if len(ordered) >= _MAX_CXL_NODES:
                break
    used: set[str] = set()
    lines: list[str] = []

    def emit(node_ids: list[str], separator: str) -> None:
        parts = [labels.get(node_id, "") for node_id in node_ids]
        if len(parts) < 2 or not all(parts):
            return
        used.update(node_ids)
        if len(lines) < _MAX_CXL_NODES:
            lines.append(separator.join(parts))

    for container in cmap_map:
        if _local_tag(container.tag).lower() != "proposition-list":
            continue
        for proposition in container:
            if _local_tag(proposition.tag).lower() != "proposition":
                continue
            chain: list[str] = []
            for prop_conn in proposition:
                if _local_tag(prop_conn.tag).lower() != "prop-conn":
                    continue
                pair = connections.get(prop_conn.get("conn-id") or "")
                if pair is None:
                    continue
                if not chain:
                    chain.append(pair[0])
                chain.append(pair[1])
            emit(chain, " — ")
    if not lines:
        phrase_ids = {node_id for node_id, _label in phrases}
        incoming: dict[str, list[str]] = {}
        outgoing: dict[str, list[str]] = {}
        for from_id, to_id in ordered:
            if to_id in phrase_ids and from_id not in phrase_ids:
                incoming.setdefault(to_id, []).append(from_id)
            elif from_id in phrase_ids and to_id not in phrase_ids:
                outgoing.setdefault(from_id, []).append(to_id)
            elif from_id not in phrase_ids and to_id not in phrase_ids:
                emit([from_id, to_id], " → ")
        for phrase_id, _label in phrases:
            for source in incoming.get(phrase_id, []):
                for target in outgoing.get(phrase_id, []):
                    emit([source, phrase_id, target], " — ")
    items: list[tuple[int, str, list[str], list[str]]] = []
    for container in root:
        if _local_tag(container.tag).lower() != "res-meta":
            continue
        for element in container.iter():
            if _local_tag(element.tag).lower() == "title":
                title = "".join(element.itertext()).strip()
                if title:
                    items.append((0, title, [], []))
                break
        break
    items.extend((0, line, [], []) for line in lines)
    items.extend(
        (0, label, [], [])
        for node_id, label in concepts
        if label and node_id not in used
    )
    return _collect_outline(items)


def _expand_cxl(document: Path) -> list[tuple[str, str]]:
    """展开 CmapTools 概念图 → [(text, URL)]。

    与 SimpleMind 同缓存口径
    （ADR-965）：命题与概念抽成
    单个纯文本 .txt 进
    typetype-import-cxl 缓存；坏
    文件/没有概念文字回 []，调
    用方按空包承接。只读本地文
    件，不跟随资源链接。
    """
    if not document.name.lower().endswith(CXL_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-cxl")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(
        document, cache, "CmapTools 概念图", _cxl_lines(document)
    )


# ---- GEXF 图展开（ADR-966） ----
_MAX_GEXF_LINES = 100_000
_MAX_GEXF_TEXT_CHARS = 16_000_000
_GEXF_TEXT_TYPES = frozenset({"string", "liststring", "anyuri"})
_GEXF_LABEL_TITLES = frozenset({"label", "name", "title", "text"})


def _gexf_attvalues(
    element: ElementTree.Element,
    declared: dict[str, tuple[str, str]],
) -> list[tuple[str, str]]:
    """元素 attvalues → [(属性题, 文本值)]，只认声明过的文本型。"""
    rows: list[tuple[str, str]] = []
    for container in element:
        if _local_tag(container.tag).lower() != "attvalues":
            continue
        for attvalue in container:
            if _local_tag(attvalue.tag).lower() != "attvalue":
                continue
            title, attr_type = declared.get(attvalue.get("for") or "", ("", ""))
            if attr_type not in _GEXF_TEXT_TYPES:
                continue
            raw = attvalue.get("value") or ""
            if attr_type == "liststring":
                raw = "、".join(part.strip() for part in raw.split("|") if part.strip())
            value = _docbook_clean(raw)
            if value:
                rows.append((title, value))
    return rows


def _gexf_lines(document: Path) -> list[str]:
    """一份 GEXF 图 → 说明与节点/边标签行（坏文件回空）。

    .gexf 是 Gephi 图交换 XML：根
    gexf、graph 内 nodes/edges 靠
    id 互指，文字在 node/edge 的
    @label 与 attributes 声明的
    attvalues。meta 说明居首、节
    点标签逐行（嵌套 nodes 同
    走、@label 缺失退题为
    label/name/title/text 的文本
    型 attvalue）、边按方向拼关系
    行（有向箭头、无向横线、双向
    双箭头，边标签缀后；端点无标
    签时只出边标签），文本型
    attvalues 作「题：值」行随节
    点/边。数值/布尔/日期型属性、
    颜色/坐标/viz/权重/spells/
    creator/keywords 不进正文，
    未声明的 attvalue 与属性
    default（模式而非正文）不
    取。文件封顶 64MiB、带 ENTITY
    拒绝（同大纲口径）；行/字数
    封顶同 GraphML。没有节点与边
    文字不认，同文不去重。
    """
    try:
        data = read_bytes_limited(document, _MAX_ZIP_TOTAL_BYTES)
    except OSError:
        return []
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag).lower() != "gexf":
        return []
    graph = next(
        (c for c in root if _local_tag(c.tag).lower() == "graph"),
        None,
    )
    if graph is None:
        return []
    declared: dict[str, dict[str, tuple[str, str]]] = {"node": {}, "edge": {}}
    for container in graph:
        if _local_tag(container.tag).lower() != "attributes":
            continue
        scope = (container.get("class") or "").strip().lower()
        if scope not in declared:
            continue
        for attribute in container:
            if _local_tag(attribute.tag).lower() != "attribute":
                continue
            attr_id = attribute.get("id") or ""
            if attr_id and attr_id not in declared[scope]:
                declared[scope][attr_id] = (
                    _docbook_clean(attribute.get("title") or ""),
                    (attribute.get("type") or "").strip().lower(),
                )

    def node_label(element: ElementTree.Element) -> str:
        label = _docbook_clean(element.get("label") or "")
        if label:
            return label
        for title, value in _gexf_attvalues(element, declared["node"]):
            if title.lower() in _GEXF_LABEL_TITLES:
                return value
        return ""

    node_labels: dict[str, str] = {}
    for element in graph.iter():
        if _local_tag(element.tag).lower() != "node":
            continue
        node_id = element.get("id") or ""
        label = node_label(element)
        if node_id and label and node_id not in node_labels:
            node_labels[node_id] = label

    lines: list[str] = []
    total = 0
    has_body = False

    def add(line: str, *, body: bool) -> bool:
        nonlocal total, has_body
        if not line:
            return True
        if len(lines) >= _MAX_GEXF_LINES or total + len(line) > _MAX_GEXF_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        has_body = has_body or body
        return True

    for container in root:
        if _local_tag(container.tag).lower() != "meta":
            continue
        for element in container:
            if _local_tag(element.tag).lower() == "description":
                if not add(_docbook_clean("".join(element.itertext())), body=False):
                    return lines if has_body else []
                break
        break

    default_type = (graph.get("defaultedgetype") or "undirected").strip().lower()

    def walk_nodes(container: ElementTree.Element) -> bool:
        for element in container:
            if _local_tag(element.tag).lower() != "node":
                continue
            label = node_label(element)
            if label and not add(label, body=True):
                return False
            label_from_attvalue = not _docbook_clean(element.get("label") or "")
            for title, value in _gexf_attvalues(element, declared["node"]):
                if (
                    label_from_attvalue
                    and title.lower() in _GEXF_LABEL_TITLES
                    and value == label
                ):
                    label_from_attvalue = False
                    continue
                line = f"{title}：{value}" if title else value
                if not add(line, body=True):
                    return False
            for child in element:
                if _local_tag(child.tag).lower() == "nodes" and not walk_nodes(child):
                    return False
        return True

    for container in graph:
        tag = _local_tag(container.tag).lower()
        if tag == "nodes":
            if not walk_nodes(container):
                return lines if has_body else []
        elif tag == "edges":
            for element in container:
                if _local_tag(element.tag).lower() != "edge":
                    continue
                label = _docbook_clean(element.get("label") or "")
                source = node_labels.get(element.get("source") or "", "")
                target = node_labels.get(element.get("target") or "", "")
                if source and target:
                    edge_type = (
                        element.get("type") or ""
                    ).strip().lower() or default_type
                    arrow = (
                        " → "
                        if edge_type == "directed"
                        else " ↔ "
                        if edge_type == "mutual"
                        else " — "
                    )
                    relation = f"{source}{arrow}{target}"
                    if label:
                        relation = f"{relation}：{label}"
                    if not add(relation, body=True):
                        return lines if has_body else []
                elif label and not add(label, body=True):
                    return lines if has_body else []
                for title, value in _gexf_attvalues(element, declared["edge"]):
                    line = f"{title}：{value}" if title else value
                    if not add(line, body=True):
                        return lines if has_body else []
    return lines if has_body else []


def _expand_gexf(document: Path) -> list[tuple[str, str]]:
    """展开 GEXF 图 → [(text, URL)]。

    与 CmapTools 同缓存口径
    （ADR-966）：节点与边抽成单
    个纯文本 .txt 进
    typetype-import-gexf 缓存；坏
    文件/没有节点与边文字回 []，
    调用方按空包承接。只读本地文
    件。
    """
    if not document.name.lower().endswith(GEXF_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-gexf")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "GEXF 图", _gexf_lines(document))


# ---- XGMML 图展开（ADR-967） ----
_MAX_XGMML_LINES = 100_000
_MAX_XGMML_TEXT_CHARS = 16_000_000
_XGMML_LABEL_NAMES = frozenset({"label", "name", "title", "text"})


def _xgmml_atts(element: ElementTree.Element) -> list[tuple[str, str]]:
    """元素 att 子项 → [(属性名, 文本值)]，只认文本型。

    att 的 @type 缺省按 string；
    list 型取其 string 子项以顿号
    连；嵌套命名 att（子属性）同
    走。数值/布尔型与无值 att
    （如 networkMetadata 的 RDF
    容器）不进正文。
    """
    rows: list[tuple[str, str]] = []

    def walk(parent: ElementTree.Element) -> None:
        for att in parent:
            if _local_tag(att.tag).lower() != "att":
                continue
            name = _docbook_clean(att.get("name") or "")
            att_type = (att.get("type") or "string").strip().lower()
            if att_type == "list":
                values = [
                    _docbook_clean(child.get("value") or "")
                    for child in att
                    if _local_tag(child.tag).lower() == "att"
                    and (child.get("type") or "string").strip().lower() == "string"
                ]
                value = "、".join(v for v in values if v)
                if name and value:
                    rows.append((name, value))
                continue
            if att_type == "string":
                value = _docbook_clean(att.get("value") or "")
                if name and value:
                    rows.append((name, value))
            walk(att)

    walk(element)
    return rows


def _xgmml_lines(document: Path) -> list[str]:
    """一份 XGMML 图 → 图题与节点/边标签行（坏文件回空）。

    .xgmml 是 Cytoscape 图交换
    XML：根 graph 带 @label 与
    @directed，node/edge 靠 id 互
    指，文字在 @label 与 att 属
    性。图题与图级文本 att 居
    首、节点标签逐行（子图 graph
    同走，@label 缺失退名为
    label/name/title/text 的文本
    att 且不重复出行）、边按
    @directed 拼关系行（有向箭
    头、无向横线，边标签缀后；
    端点无标签时只出边标签），
    文本型 att 作「名：值」行随
    节点/边。数值/布尔型 att、
    graphics 坐标颜色、RDF 元数
    据容器不进正文。文件封顶
    64MiB、带 ENTITY 拒绝（同大
    纲口径）；行/字数封顶同
    GEXF。没有节点与边文字不
    认，同文不去重。
    """
    try:
        data = read_bytes_limited(document, _MAX_ZIP_TOTAL_BYTES)
    except OSError:
        return []
    root = _parse_outline_xml(data)
    if root is None or _local_tag(root.tag).lower() != "graph":
        return []

    def node_label(element: ElementTree.Element) -> str:
        label = _docbook_clean(element.get("label") or "")
        if label:
            return label
        for name, value in _xgmml_atts(element):
            if name.lower() in _XGMML_LABEL_NAMES:
                return value
        return ""

    node_labels: dict[str, str] = {}
    for element in root.iter():
        if _local_tag(element.tag).lower() != "node":
            continue
        node_id = element.get("id") or ""
        label = node_label(element)
        if node_id and label and node_id not in node_labels:
            node_labels[node_id] = label

    lines: list[str] = []
    total = 0
    has_body = False

    def add(line: str, *, body: bool) -> bool:
        nonlocal total, has_body
        if not line:
            return True
        if len(lines) >= _MAX_XGMML_LINES or total + len(line) > _MAX_XGMML_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        has_body = has_body or body
        return True

    def add_atts(element: ElementTree.Element, skip: tuple[str, str] | None) -> bool:
        for name, value in _xgmml_atts(element):
            if skip is not None and (name.lower(), value) == skip:
                skip = None
                continue
            if not add(f"{name}：{value}", body=True):
                return False
        return True

    def walk_graph(graph: ElementTree.Element, *, top: bool) -> bool:
        directed = (graph.get("directed") or "").strip().lower() in ("1", "true")
        if not add(_docbook_clean(graph.get("label") or ""), body=False):
            return False
        for name, value in _xgmml_atts(graph):
            if not add(f"{name}：{value}", body=not top):
                return False
        for element in graph:
            tag = _local_tag(element.tag).lower()
            if tag == "node":
                label = node_label(element)
                if label and not add(label, body=True):
                    return False
                skip = None
                if label and not _docbook_clean(element.get("label") or ""):
                    for name, value in _xgmml_atts(element):
                        if name.lower() in _XGMML_LABEL_NAMES and value == label:
                            skip = (name.lower(), value)
                            break
                if not add_atts(element, skip):
                    return False
                for child in element:
                    if _local_tag(child.tag).lower() == "graph" and not walk_graph(
                        child, top=False
                    ):
                        return False
            elif tag == "edge":
                label = _docbook_clean(element.get("label") or "")
                source = node_labels.get(element.get("source") or "", "")
                target = node_labels.get(element.get("target") or "", "")
                if source and target:
                    relation = f"{source}{' → ' if directed else ' — '}{target}"
                    if label:
                        relation = f"{relation}：{label}"
                    if not add(relation, body=True):
                        return False
                elif label and not add(label, body=True):
                    return False
                if not add_atts(element, None):
                    return False
        return True

    walk_graph(root, top=True)
    return lines if has_body else []


def _expand_xgmml(document: Path) -> list[tuple[str, str]]:
    """展开 XGMML 图 → [(text, URL)]。

    与 GEXF 同缓存口径
    （ADR-967）：节点与边抽成单
    个纯文本 .txt 进
    typetype-import-xgmml 缓存；
    坏文件/没有节点与边文字回
    []，调用方按空包承接。只读
    本地文件。
    """
    if not document.name.lower().endswith(XGMML_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-xgmml")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "XGMML 图", _xgmml_lines(document))


# ---- TGF 图展开（ADR-968） ----
_MAX_TGF_LINES = 100_000
_MAX_TGF_TEXT_CHARS = 16_000_000


def _tgf_label(raw: str) -> str:
    """TGF 标签清洗：剥成对双引号后同 DocBook 口径压空白。"""
    label = raw.strip()
    if len(label) >= 2 and label[0] == label[-1] == '"':
        label = label[1:-1]
    return _docbook_clean(label)


def _tgf_lines(document: Path) -> list[str]:
    """一份 TGF 图 → 节点/边标签行（坏文件回空）。

    .tgf 是 Trivial Graph Format
    纯文本图：单独一行的 # 分隔
    节点表与边表，节点行「id 标
    签」、边行「源id 目标id 标
    签」，标签可含空格、可加双引
    号。节点标签逐行（同 id 重复
    定义逐行出、边互指取首个标
    签），边按无向拼关系行（横
    线，边标签缀后；端点无标签
    或未定义时只出边标签）。#
    开头的其余行作注释跳过，缺
    分隔行时整份按节点表。id 本
    身不进正文。编码走本地文本
    单点（BOM/UTF-8/GB18030）；
    文件封顶 64MiB，行/字数封
    顶同 XGMML。没有节点行、没
    有节点与边文字不认，同文不
    去重。
    """
    try:
        text = decode_local_text(read_bytes_limited(document, _MAX_ZIP_TOTAL_BYTES))
    except (OSError, UnicodeDecodeError, ValueError):
        return []
    node_labels: dict[str, str] = {}
    node_lines: list[str] = []
    edge_rows: list[tuple[str, str, str]] = []
    in_edges = False
    seen_node = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line == "#":
            in_edges = True
            continue
        if line.startswith("#"):
            continue
        if in_edges:
            parts = line.split(None, 2)
            if len(parts) < 2:
                continue
            label = _tgf_label(parts[2]) if len(parts) > 2 else ""
            edge_rows.append((parts[0], parts[1], label))
        else:
            seen_node = True
            parts = line.split(None, 1)
            label = _tgf_label(parts[1]) if len(parts) > 1 else ""
            if parts[0] not in node_labels:
                node_labels[parts[0]] = label
            if label:
                node_lines.append(label)
    if not seen_node:
        return []
    lines: list[str] = []
    total = 0

    def add(line: str) -> bool:
        nonlocal total
        if not line:
            return True
        if len(lines) >= _MAX_TGF_LINES or total + len(line) > _MAX_TGF_TEXT_CHARS:
            return False
        lines.append(line)
        total += len(line)
        return True

    for label in node_lines:
        if not add(label):
            return lines
    for source_id, target_id, label in edge_rows:
        source = node_labels.get(source_id, "")
        target = node_labels.get(target_id, "")
        if source and target:
            relation = f"{source} — {target}"
            if label:
                relation = f"{relation}：{label}"
            if not add(relation):
                return lines
        elif label and not add(label):
            return lines
    return lines


def _expand_tgf(document: Path) -> list[tuple[str, str]]:
    """展开 TGF 图 → [(text, URL)]。

    与 XGMML 同缓存口径
    （ADR-968）：节点与边抽成单
    个纯文本 .txt 进
    typetype-import-tgf 缓存；坏
    文件/没有节点与边文字回 []，
    调用方按空包承接。只读本地
    文件。
    """
    if not document.name.lower().endswith(TGF_SUFFIXES):
        return []
    cache = _zip_cache_dir(document, "typetype-import-tgf")
    if cache is None:
        return []
    cached = _cached_archive_members(cache)
    if cached is not None:
        return cached
    return _finish_text_extract(document, cache, "TGF 图", _tgf_lines(document))


def classify_import_urls(urls: object) -> list[tuple[str, list[str]]]:
    """file: URL 列表 → [(kind, urls)] 分组（文件夹展开）。

    组序按各类型首次出现序、组内保持用户排列序（展开
    内容占文件夹的位置、夹内深度+自然序）。无可认文件
    回 []。只分类与扫目录、不读文件内容——路由与成败
    承接在 QML/桥接既有拖放路上。
    """
    if not isinstance(urls, (list, tuple)):
        return []
    groups: dict[str, list[str]] = {}
    accepted_paths: set[str] = set()
    budget = [_MAX_SCAN_ENTRIES]

    def accept(kind: str, url: str, *, expanded: bool) -> None:
        bucket = groups.setdefault(kind, [])
        if len(bucket) >= IMPORT_KIND_CAPS[kind]:
            return
        path_key = os.path.normcase(os.path.abspath(file_url_to_path(url) or url))
        if expanded and path_key in accepted_paths:
            return
        accepted_paths.add(path_key)
        bucket.append(url)

    def all_full() -> bool:
        return all(
            len(groups.get(kind, [])) >= cap for kind, cap in IMPORT_KIND_CAPS.items()
        )

    for url in urls[:_MAX_INPUT_URLS]:
        if all_full():
            break
        if not isinstance(url, str) or not url:
            continue
        path = file_url_to_path(url)
        if not path:
            continue
        try:
            mode = os.stat(path).st_mode
        except OSError:
            mode = None
        if mode is not None and stat.S_ISDIR(mode):
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_folder(Path(path), budget):
                accept(kind, expanded_url, expanded=True)
                if all_full():
                    break
            continue
        if mode is not None and not stat.S_ISREG(mode):
            continue
        if mode is not None and path.lower().endswith(ARCHIVE_SUFFIXES):
            # ADR-865/866：压缩包与文件夹同口径展开
            # （解压缓存文件占压缩包在队列中的位置）；
            # 不存在的包无从展开、不按后缀照收。
            if not os.path.isabs(path):
                continue
            expand = _expand_zip if path.lower().endswith(ZIP_SUFFIXES) else _expand_tar
            for kind, expanded_url in expand(Path(path), budget):
                accept(kind, expanded_url, expanded=True)
                if all_full():
                    break
            continue
        if mode is not None and path.lower().endswith(EPUB_SUFFIXES):
            # ADR-870：电子书章节展开进文本组（占电子
            # 书在队列中的位置）；不存在的无从展开。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_epub(Path(path), budget):
                accept(kind, expanded_url, expanded=True)
                if all_full():
                    break
            continue
        if mode is not None and path.lower().endswith(OFFICE_SUFFIXES):
            # ADR-871：办公文档正文抽成单个文本进文本
            # 组（占文档在队列中的位置）；不存在的无
            # 从展开、不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_office(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(RICH_TEXT_SUFFIXES):
            # ADR-872：网页/RTF 正文抽成单个文本进文本
            # 组（占原文件在队列中的位置）；不存在的无
            # 从展开、不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_rich_text(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(PDF_SUFFIXES):
            # ADR-873：PDF 正文抽成单个文本进文本组
            # （占原文件在队列中的位置）；不存在的无
            # 从展开、不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_pdf(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(SUBTITLE_SUFFIXES):
            # ADR-874：字幕台词抽成单个文本进文本组
            # （占原文件在队列中的位置）；不存在的无
            # 从展开、不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_subtitle(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(LYRICS_SUFFIXES):
            # ADR-876：歌词抽成单个文本进文本组
            # （占原文件在队列中的位置）；不存在的无
            # 从展开、不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_lyrics(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(TABLE_SUFFIXES):
            # ADR-876：表格单元格抽成单个文本进文本
            # 组（占原文件在队列中的位置）；不存在的
            # 无从展开、不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_table(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(MAIL_SUFFIXES):
            # ADR-877：邮件主题+正文抽成单个文本进
            # 文本组（占原文件在队列中的位置）；不
            # 存在的无从展开、不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_mail(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(FB2_SUFFIXES):
            # ADR-878：FictionBook 书名+正文抽成
            # 单个文本进文本组（占原文件在队列中
            # 的位置）；不存在的无从展开、不按后
            # 缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_fb2(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(WEB_ARCHIVE_SUFFIXES):
            # ADR-879：网页存档标题+正文抽成单个
            # 文本进文本组（占原文件在队列中的位
            # 置）；不存在的无从展开、不按后缀照
            # 收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_web_archive(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(NOTEBOOK_SUFFIXES):
            # ADR-880：笔记本单元正文抽成单个文
            # 本进文本组（占原文件在队列中的位
            # 置）；不存在的无从展开、不按后缀照
            # 收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_notebook(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(OUTLINE_SUFFIXES):
            # ADR-882：大纲/思维导图节点文字抽
            # 成单个文本进文本组（占原文件在队
            # 列中的位置）；不存在的无从展开、
            # 不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_outline(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(GETTEXT_SUFFIXES):
            # ADR-883：gettext 翻译文件原文与
            # 译文抽成单个文本进文本组（占原
            # 文件在队列中的位置）；不存在的
            # 无从展开、不按后缀照收（同电子
            # 书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_gettext(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(BIBLIOGRAPHY_SUFFIXES):
            # ADR-884：文献库题名/作者/出处/
            # 摘要抽成单个文本进文本组（占原
            # 文件在队列中的位置）；不存在的
            # 无从展开、不按后缀照收（同电子
            # 书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_bibliography(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(CALENDAR_CARD_SUFFIXES):
            # ADR-885：日历/名片标题/地点/说
            # 明/姓名/机构抽成单个文本进文本
            # 组（占原文件在队列中的位置）；
            # 不存在的无从展开、不按后缀照收
            # （同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_calendar_card(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(MARKUP_SUFFIXES):
            # ADR-886：标记文本标题/段落/列表
            # 抽成单个文本进文本组（占原文件在
            # 队列中的位置）；不存在的无从展开、
            # 不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_markup(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(SCREENPLAY_SUFFIXES):
            # ADR-887：剧本场景/动作/对白抽成
            # 单个文本进文本组（占原文件在队
            # 列中的位置）；不存在的无从展开、
            # 不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_screenplay(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(MIDI_SUFFIXES):
            # ADR-895：MIDI 歌词抽成单个文本
            # 进文本组（占原文件在队列中的位
            # 置）；不存在的无从展开、不按后
            # 缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_midi(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(OFD_SUFFIXES):
            # ADR-896：OFD 正文抽成单个文本进文本
            # 组（占原文件在队列中的位置）；不存
            # 在的无从展开、不按后缀照收（同电子
            # 书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_ofd(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(MOBI_SUFFIXES):
            # ADR-897：MOBI 正文抽成单个文本进文本
            # 组（占原文件在队列中的位置）；不存
            # 在的无从展开、不按后缀照收（同电子
            # 书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_mobi(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(XLIFF_SUFFIXES):
            # ADR-900：XLIFF/TMX 原文与译文抽成单
            # 个文本进文本组（占原文件在队列中
            # 的位置）；不存在的无从展开、不按
            # 后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_xliff(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(FEED_SUFFIXES):
            # ADR-902：RSS/Atom/RDF 标题与正文抽
            # 成单个文本进文本组（占原文件在队
            # 列中的位置）；不存在的无从展开、
            # 不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_feed(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(ENEX_SUFFIXES):
            # ADR-903：.enex 笔记标题与正文抽成
            # 单个文本进文本组（占原文件在队列
            # 中的位置）；不存在的无从展开、不
            # 按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_enex(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(XPS_SUFFIXES):
            # ADR-904：.xps/.oxps 逐页正文抽成
            # 单个文本进文本组（占原文件在队列
            # 中的位置）；不存在的无从展开、不
            # 按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_xps(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(ANKI_SUFFIXES):
            # ADR-905：.apkg/.colpkg 卡片字段
            # 文字抽成单个文本进文本组（占原
            # 文件在队列中的位置）；不存在的
            # 无从展开、不按后缀照收（同电子
            # 书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_anki(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(LEGACY_OFFICE_SUFFIXES):
            # ADR-906：旧版 Office 正文抽成单个
            # 文本进文本组（占原文件在队列中
            # 的位置）；不存在的无从展开、不
            # 按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_legacy_office(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(MSG_SUFFIXES):
            # ADR-907：Outlook 邮件主题与正文
            # 抽成单个文本进文本组（占原文件
            # 在队列中的位置）；不存在的无从
            # 展开、不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_msg(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(VISIO_SUFFIXES):
            # ADR-911：Visio 绘图形状文字抽成
            # 单个文本进文本组（占原文件在队
            # 列中的位置）；不存在的无从展开、
            # 不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_visio(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(DIAGRAM_SUFFIXES):
            # ADR-912：图表标签文字抽成单个文
            # 本进文本组（占原文件在队列中的
            # 位置）；不存在的无从展开、不按
            # 后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_diagram(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(DXF_SUFFIXES):
            # ADR-913：CAD 图纸标注文字抽成单
            # 个文本进文本组（占原文件在队列
            # 中的位置）；不存在的无从展开、
            # 不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_dxf(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(GEO_SUFFIXES):
            # ADR-914：地理标注名称与说明抽成
            # 单个文本进文本组（占原文件在队
            # 列中的位置）；不存在的无从展开、
            # 不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_geo(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(PLAYLIST_SUFFIXES):
            # ADR-915：播放列表曲目文字抽成单
            # 个文本进文本组（占原文件在队列中
            # 的位置）；不存在的无从展开、不按
            # 后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_playlist(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(SCORE_SUFFIXES):
            # ADR-916：乐谱歌词文字抽成单个文
            # 本进文本组（占原文件在队列中的
            # 位置）；不存在的无从展开、不按
            # 后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_score(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(LOCALIZATION_SUFFIXES):
            # ADR-917：本地化翻译文案抽成单个
            # 文本进文本组（占原文件在队列中
            # 的位置）；不存在的无从展开、不
            # 按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_localization(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(POSTSCRIPT_SUFFIXES):
            # ADR-918：PostScript 正文抽成单
            # 个文本进文本组（占原文件在队列
            # 中的位置）；不存在的无从展开、
            # 不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_postscript(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(AUDIO_SUFFIXES):
            # ADR-919：音频内嵌歌词抽成单个
            # 文本进文本组（占原文件在队列中
            # 的位置）；不存在的无从展开、不
            # 按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_audio(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(VIDEO_SUFFIXES):
            # ADR-920：视频内嵌字幕抽成单个
            # 文本进文本组（占原文件在队列中
            # 的位置）；不存在的无从展开、不
            # 按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_video(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(IMAGE_SUFFIXES):
            # ADR-921：图片内嵌文字抽成单个
            # 文本进文本组（占原文件在队列中
            # 的位置）；不存在的无从展开、不
            # 按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_image(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(MODEL_SUFFIXES):
            # ADR-922：3D 模型名称/说明/注
            # 释抽成单个文本进文本组（占原
            # 文件在队列中的位置）；不存在
            # 的无从展开、不按后缀照收（同
            # 电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_model(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(DESIGN_SUFFIXES):
            # ADR-923：设计稿界面文字抽成单个
            # 文本进文本组（占原文件在队列中
            # 的位置）；不存在的无从展开、不
            # 按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_design(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(BOARD_SUFFIXES):
            # ADR-924：白板文字抽成单个文本
            # 进文本组（占原文件在队列中的
            # 位置）；不存在的无从展开、不按
            # 后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_board(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(DATABASE_SUFFIXES):
            # ADR-925：数据库文字抽成单个文
            # 本进文本组（占原文件在队列中
            # 的位置）；不存在的无从展开、
            # 不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_database(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(STRUCTURED_SUFFIXES):
            # ADR-926：结构化数据文字抽成单
            # 个文本进文本组（占原文件在队
            # 列中的位置）；不存在的无从展
            # 开、不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_structured(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(PLATFORM_SUFFIXES):
            # ADR-927：平台条目文字抽成单个
            # 文本进文本组（占原文件在队列
            # 中的位置）；不存在的无从展开、
            # 不按后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_platform(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(PACKAGE_SUFFIXES):
            # ADR-929：系统安装包与压缩包同口径
            # 展开（解压缓存成员占安装包在队列
            # 中的位置）；不存在的包无从展开、
            # 不按后缀照收（同压缩包）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_package(Path(path), budget):
                accept(kind, expanded_url, expanded=True)
                if all_full():
                    break
            continue
        if mode is not None and path.lower().endswith(ISO_SUFFIXES):
            # ADR-930：ISO 镜像与压缩包同口径展开
            # （缓存成员占镜像在队列中的位置）；
            # 不存在的镜像无从展开、不按后缀照
            # 收（同压缩包）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_iso(Path(path), budget):
                accept(kind, expanded_url, expanded=True)
                if all_full():
                    break
            continue
        if mode is not None and path.lower().endswith(CAB_SUFFIXES):
            # ADR-931：Cabinet 包与压缩包同口径展开
            # （缓存成员占包在队列中的位置）；不存在
            # 的包无从展开、不按后缀照收（同压缩包）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_cab(Path(path), budget):
                accept(kind, expanded_url, expanded=True)
                if all_full():
                    break
            continue
        if mode is not None and path.lower().endswith(XAR_SUFFIXES):
            # ADR-932：XAR 包与压缩包同口径展开（缓存
            # 成员占包在队列中的位置）；不存在的包无
            # 从展开、不按后缀照收（同压缩包）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_xar(Path(path), budget):
                accept(kind, expanded_url, expanded=True)
                if all_full():
                    break
            continue
        if mode is not None and path.lower().endswith(SEVENZIP_SUFFIXES):
            # ADR-933：7z 包与压缩包同口径展开（缓存
            # 成员占包在队列中的位置）；不存在的包无
            # 从展开、不按后缀照收（同压缩包）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_7z(Path(path), budget):
                accept(kind, expanded_url, expanded=True)
                if all_full():
                    break
            continue
        if mode is not None and path.lower().endswith(AR_CPIO_SUFFIXES):
            # ADR-934：ar/cpio 归档与压缩包同口径
            # 展开（缓存成员占归档在队列中的位
            # 置）；不存在的归档无从展开、不按后缀
            # 照收（同压缩包）。.cpio.gz 等压缩形
            # 先于单文件压缩判定。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_ar_cpio(Path(path), budget):
                accept(kind, expanded_url, expanded=True)
                if all_full():
                    break
            continue
        if mode is not None and path.lower().endswith(MDICT_SUFFIXES):
            # ADR-936：MDict 词典词条与释义抽成
            # 单个文本进文本组（占词典在队列中
            # 的位置）；不存在的无从展开、不按
            # 后缀照收（同电子书）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_mdict(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(STARDICT_SUFFIXES):
            # ADR-937：StarDict 词典词条与释
            # 义抽成单个文本进文本组（占词典
            # 头在队列中的位置，兄弟文件同目
            # 录读取）；不存在的无从展开、不
            # 按后缀照收（同 MDict）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_stardict(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(DSL_SUFFIXES):
            # ADR-938：DSL 词典词条与释义抽成
            # 单个文本进文本组（占词典在队列
            # 中的位置）；不存在的无从展开、
            # 不按后缀照收（同 StarDict）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_dsl(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(DICTD_SUFFIXES):
            # ADR-939：dictd 词典词条与释义抽
            # 成单个文本进文本组（占索引头在
            # 队列中的位置，兄弟文件同目录读
            # 取）；不存在的无从展开、不按后
            # 缀照收（同 DSL）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_dictd(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(XDXF_SUFFIXES):
            # ADR-940：XDXF 词典词条与释义抽
            # 成单个文本进文本组（占词典在队
            # 列中的位置）；不存在的无从展
            # 开、不按后缀照收（同 dictd）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_xdxf(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(TBX_SUFFIXES):
            # ADR-941：TBX 术语库术语与释义
            # 抽成单个文本进文本组（占术语库
            # 在队列中的位置）；不存在的无从
            # 展开、不按后缀照收（同 XDXF）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_tbx(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(TEI_SUFFIXES):
            # ADR-942：TEI 学术文本正文抽成
            # 单个文本进文本组（占原文在队列
            # 中的位置）；不存在的无从展开、
            # 不按后缀照收（同 TBX）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_tei(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(DITA_SUFFIXES):
            # ADR-943：DITA 技术文档正文抽
            # 成单个文本进文本组（占原文在队
            # 列中的位置）；不存在的无从展
            # 开、不按后缀照收（同 TEI）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_dita(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(JATS_SUFFIXES):
            # ADR-944：JATS 期刊论文正文抽
            # 成单个文本进文本组（占原文在队
            # 列中的位置）；不存在的无从展
            # 开、不按后缀照收（同 DITA）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_jats(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(DOCBOOK_SUFFIXES):
            # ADR-945：DocBook 文档正文抽
            # 成单个文本进文本组（占原文在队
            # 列中的位置）；不存在的无从展
            # 开、不按后缀照收（同 JATS）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_docbook(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(ABIWORD_SUFFIXES):
            # ADR-946：AbiWord 文档正文抽
            # 成单个文本进文本组（占原文在队
            # 列中的位置）；不存在的无从展
            # 开、不按后缀照收（同 DocBook）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_abiword(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(GRAPHML_SUFFIXES):
            # ADR-947：GraphML 图标签抽成
            # 单个文本进文本组（占原图在队
            # 列中的位置）；不存在的无从展
            # 开、不按后缀照收（同 AbiWord）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_graphml(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(GEDCOM_SUFFIXES):
            # ADR-948：GEDCOM 家谱人物/关
            # 系抽成单个文本进文本组（占原
            # 文件在队列中的位置）；不存在
            # 的无从展开、不按后缀照收（同
            # GraphML）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_gedcom(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(GEOJSON_SUFFIXES):
            # ADR-949：GeoJSON 地理数据地
            # 名说明抽成单个文本进文本组
            # （占原文件在队列中的位置）；
            # 不存在的无从展开、不按后缀
            # 照收（同 GEDCOM）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_geojson(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(OSM_SUFFIXES):
            # ADR-950：OSM 地图数据地名说
            # 明抽成单个文本进文本组（占
            # 原文件在队列中的位置）；不
            # 存在的无从展开、不按后缀照
            # 收（同 GeoJSON）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_osm(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(GML_SUFFIXES):
            # ADR-951：GML 地理标记地名说
            # 明抽成单个文本进文本组（占
            # 原文件在队列中的位置）；不
            # 存在的无从展开、不按后缀照
            # 收（同 OSM）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_gml(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(DBF_SUFFIXES):
            # ADR-952：DBF 属性表名称说明
            # 抽成单个文本进文本组（占原
            # 文件在队列中的位置）；不存
            # 在的无从展开、不按后缀照收
            # （同 GML）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_dbf(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(TCX_SUFFIXES):
            # ADR-953：TCX 运动记录名称备
            # 注抽成单个文本进文本组（占
            # 原文件在队列中的位置）；不
            # 存在的无从展开、不按后缀照
            # 收（同 DBF）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_tcx(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(HWPX_SUFFIXES):
            # ADR-954：HWPX 文档题名与正
            # 文抽成单个文本进文本组（占
            # 原文件在队列中的位置）；不
            # 存在的无从展开、不按后缀照
            # 收（同 TCX）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_hwpx(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(SCRIBUS_SUFFIXES):
            # ADR-956：Scribus 文档题名与
            # 正文抽成单个文本进文本组
            # （占原文件在队列中的位
            # 置）；不存在的无从展开、不
            # 按后缀照收（同 HWPX）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_scribus(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(KRITA_SUFFIXES):
            # ADR-957：Krita 文档题名与文
            # 字形状抽成单个文本进文本组
            # （占原文件在队列中的位
            # 置）；不存在的无从展开、不
            # 按后缀照收（同 Scribus）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_krita(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(KICAD_SUFFIXES):
            # ADR-958：KiCad 设计文件题
            # 名与文字/标签抽成单个文本
            # 进文本组（占原文件在队列
            # 中的位置）；不存在的无从
            # 展开、不按后缀照收（同
            # Krita）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_kicad(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(FREECAD_SUFFIXES):
            # ADR-959：FreeCAD 文档标签
            # 与标注文字抽成单个文本进
            # 文本组（占原文件在队列中
            # 的位置）；不存在的无从展
            # 开、不按后缀照收（同
            # KiCad）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_freecad(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(GIMP_SUFFIXES):
            # ADR-960：GIMP 文档注释与
            # 文字图层抽成单个文本进文
            # 本组（占原文件在队列中的
            # 位置）；不存在的无从展
            # 开、不按后缀照收（同
            # FreeCAD）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_gimp(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(IDML_SUFFIXES):
            # ADR-961：IDML 文档题名与
            # 故事正文抽成单个文本进文
            # 本组（占原文件在队列中的
            # 位置）；不存在的无从展
            # 开、不按后缀照收（同
            # GIMP）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_idml(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(ILLUSTRATOR_SUFFIXES):
            # ADR-962：Illustrator 文档
            # 画板文字抽成单个文本进文
            # 本组（占原文件在队列中的
            # 位置）；不存在的无从展
            # 开、不按后缀照收（同
            # IDML）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_illustrator(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(MMAP_SUFFIXES):
            # ADR-963：MindManager 导图
            # 主题与备注抽成单个文本进
            # 文本组（占原文件在队列中
            # 的位置）；不存在的无从展
            # 开、不按后缀照收（同
            # Illustrator）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_mmap(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(SMMX_SUFFIXES):
            # ADR-964：SimpleMind 导图
            # 主题与备注抽成单个文本进
            # 文本组（占原文件在队列中
            # 的位置）；不存在的无从展
            # 开、不按后缀照收（同
            # MindManager）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_smmx(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(CXL_SUFFIXES):
            # ADR-965：CmapTools 概念图
            # 命题与概念抽成单个文本进
            # 文本组（占原文件在队列中
            # 的位置）；不存在的无从展
            # 开、不按后缀照收（同
            # SimpleMind）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_cxl(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(GEXF_SUFFIXES):
            # ADR-966：GEXF 图节点与边
            # 抽成单个文本进文本组（占
            # 原文件在队列中的位置）；
            # 不存在的无从展开、不按后
            # 缀照收（同 CmapTools）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_gexf(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(XGMML_SUFFIXES):
            # ADR-967：XGMML 图节点与
            # 边抽成单个文本进文本组
            # （占原文件在队列中的位
            # 置）；不存在的无从展开、
            # 不按后缀照收（同 GEXF）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_xgmml(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and path.lower().endswith(TGF_SUFFIXES):
            # ADR-968：TGF 图节点与边
            # 抽成单个文本进文本组
            # （占原文件在队列中的位
            # 置）；不存在的无从展开、
            # 不按后缀照收（同 XGMML）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_tgf(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        if mode is not None and single_compressed_kind(path)[0]:
            # ADR-868：单文件压缩与压缩包同口径展开
            # （解压缓存文件占其在队列中的位置）；不存
            # 在的无从展开、不按后缀照收（同压缩包）。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_single_compressed(Path(path)):
                accept(kind, expanded_url, expanded=True)
            continue
        kind = _kind_for_name(path)
        if kind:
            accept(kind, url, expanded=False)
    return [(kind, bucket) for kind, bucket in groups.items() if bucket]
