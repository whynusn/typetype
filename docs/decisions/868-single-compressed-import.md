# ADR-868: 单文件压缩导入（内层后缀定类）

<!-- 状态: accepted | 决策日期: 2026-12-19 | 最后验证: 2026-12-19 -->

> 日期：2026-12-19 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 分类单点 +
> cli_args + presentation/bridge 对话框过滤器。
> 无新界面文字（R2）：过滤器标签不变，只多列
> 单文件压缩后缀；失败走既有承接面。

## 盘点结论

ADR-866 把单文件 .gz 列为已知局限，理由是「后缀
判定不出里面装的是文本还是别的，不猜」。复核：
内层后缀就在名字里——`text.txt.gz` 剥一层就是
`text.txt`，`font.ttf.xz`、`snap.json.bz2` 同理，
只有 `foo.gz` 这种内层无类的才真判定不出。文本集
单文件 gzip 分发（练单器/字提示圈常见）拖入仍被
拒绝、粘贴静默、命令行退出 2、对话框选不中，与
ADR-865 修 .zip 前同病。stdlib gzip/bz2/lzma 零
依赖，缺的只是分类单点多认一种形。

## 决策

- **内层后缀定类**：`single_compressed_kind(name)`
  只认「可认后缀 + .gz/.bz2/.xz」一层
  （.txt/.md/.markdown、.ttf/.otf/.ttc、.json），
  回 (kind, 内层名)；foo.gz / foo.dat.gz 内层无类
  不猜，a.txt.gz.gz 双层不递归，pack.tar.gz 先被
  tar 家族认作压缩包。
- **解压同压缩包缓存口径**：`_expand_single_compressed`
  经 gzip/bz2/lzma 流式解压到临时缓存
  typetype-import-single/<路径+mtime+大小键>/<内层名>，
  复用 _extract_archive_members 的 staging 原子落盘、
  64MiB 流式封顶（声明大小不可信传 0 只数实际字节）、
  7 天自清；坏流（BadGzipFile/OSError/EOFError/
  lzma.LZMAError）回空，调用方按空包口径承接。
- **全路同口径**：分类单点顶层分支（拖放/粘贴/
  转发经 _open_import_url 钉绝对地址）与文件夹成员
  都认，展开文件占其在队列中的位置、统一封顶；
  命令行预扫分类、坏流明说退出 2、按内层类封顶
  （文本 20/字体 100/快照 20），usage 同步一句；
  三导入对话框过滤器按本类加单文件压缩后缀
  （文本 9 个、字体 9 个、快照 3 个），选中经
  _dialog_import_paths 只取本类，上下文不串。
- **压缩包内成员不递归**：zip/tar 里的 a.txt.gz
  是嵌套压缩，同嵌套 .zip 先例跳过；文件夹不是
  压缩容器，夹内单文件压缩照常收。

## 已知局限

- .7z/.rar/.tar.zst 仍不认（同 ADR-866，无 stdlib
  解码，不引入新依赖）；.gzip/.lzma 后缀形不认
  （分发形罕见，需要时同表加后缀即可）。
- 预览路径显示缓存路径、entered 悬停即解压，
  同 ADR-865 已知局限；不存在的 .txt.gz 不按后缀
  照收（同压缩包，无从展开）。

## 验证

- 目标测试 tests/test_adr868_single_compressed_import.py：
  内层定类与不猜（foo.gz/双层/tar.gz）、三压缩 ×
  三类展开内容、坏流/不存在回空、文件夹成员展开、
  zip 内嵌套不递归、与直选混排位置、命令行收/坏流
  退出 2/未知内层不支持、文本/字体/快照三对话框
  过滤器与承接（字体对话框选文本压缩不串类）。
  旧断言同步：adr843/847/848/849/867 过滤器字符串。
- 全量分片与空基线比对见提交信息；本阶段无可见界
  面变化（系统原生对话框，承接面见 ADR-856/860）。
