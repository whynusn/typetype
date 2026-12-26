# ADR-955: OpenOffice.org 1.x XML 家族导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 办公
> 文档展开 + cli_args/bridge 承接面。无新
> 界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器
> 加九个后缀。

## 盘点结论

导入线办公侧已认 docx/odt/pptx/xlsx 与
旧版 doc/xls/ppt、HWPX（ADR-954），唯
ODF 前身 OpenOffice.org 1.x/StarOffice
XML 家族全路不认——.sxw/.stw/.sxg
（Writer 正文/模板/主控）、.sxc/.stc
（Calc）、.sxi/.sti（Impress）、.sxd/
.std（Draw）是 2002–2005 年的原生格
式，老文档正文只能在 LibreOffice 里另
存或逐段复制。本轮探针实证 .sxw 等顶层
分类回 []、命令行退出 2。格式与 ODF 同
为 zip 容器 + content.xml，标准库解析
抽取即可展开，不新增依赖。只读本地文
件、不联网（零服务器铁律）。

## 决策

- **认的形**：九个后缀（大小写两形，判
  定一律 name.lower().endswith），并入
  OFFICE_SUFFIXES 同一展开单点（缓存
  typetype-import-office、封顶、坏文件
  口径全同办公文档）。content.xml 根须
  是 office:document-content 且
  office:class 与后缀对账（text/
  spreadsheet/presentation/drawing，
  .sxg 主控同 text 类），改扩展名的
  ODF（同根无 class）与互改的四类 1.x
  文档不冒充，同扁平 ODF body 对账口
  径。公式 .sxm 不认（同 .odf 公式）。
- **正文口径**：与 ODF 同抽取——标题/
  段落、表格行制表符连格、多表表名先
  行、绘图/幻灯文字框照收；1.x 的
  text:tab-stop 同 ODF text:tab（制表
  符照留），office:font-decls 同
  font-face-decls 跳过。样式 styles.xml、
  元数据 meta.xml、脚本、脚注/批注/修
  订删除、演讲备注不进正文。无正文不
  认。
- **DOCTYPE**：1.x 真文档 content.xml
  带外部 DTD 声明（office.dtd），办公
  成员 XML 的拒绝口径由「带 DOCTYPE
  一律拒绝」改为「带 ENTITY 声明拒
  绝」——expat 不跟随外部 DTD，未声明
  实体解析即失败，实体膨胀仍挡住；一
  律拒 DOCTYPE 会把真 .sxw 全挡在门
  外。此口径对全部办公成员生效（docx
  等带无 ENTITY 的 DOCTYPE 同样放行
  解析，正文口径不变）。
- **有界**：entered 同步判定只取封顶前
  部；正文 XML 合计 64MiB、行数 20 万
  等办公封顶全同。
- **全路同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹内
  成员都认；命令行至多 20 个、坏文件
  明说退出 2、usage 同步；压缩包内成
  员是嵌套容器不递归（同 .hwpx 先
  例）。
- **不认的**：不写回 1.x 文件，不跟随
  链接/子文档外链（.sxg 只抽本包正
  文），不读同目录伴随文件，.sxm 公
  式与压缩形不认，不引入新依赖。

## 验证

新增守卫覆盖标题/段落/行内（span/链
接/连续空格/tab-stop/换行）、脚注批注
修订跳过、表格空位、模板与主控、多表
表名与格式化单元格及重复空行、单表不
标名、幻灯页与备注跳过、绘图三形、大
写后缀、class 错配与 ODF 改名不认、垃
圾/无 content/错根/ENTITY 不认、空正
文不认、文件夹位置与坏文件跳过及去
重、包内不递归、命令行接受/坏文件/封
顶/usage、对话框过滤器与展开、桥接转
发；测试数据手写 1.x 文档（含真文件同
形 DOCTYPE）。目标与相关回归、ruff、
ADR 索引/分层/动态执行结果见提交信
息。本阶段无可见界面变化（过滤器后缀
列表除外），无截图。
