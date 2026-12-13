# ADR-743: 路径特殊字符预检——空格/CJK 路径下 file:// 编解码收口

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739/740/741/742）。PR #55
> 远端 head `8d1a345` 未变、voyager 不在线，ADR-726–742
> 修复全在本地待推。本轮补前四轮未覆盖的一面：路径特殊字符。

## 背景（实证）

- CI runner 与本地 VM 的临时/安装路径永远是纯 ASCII、无空格；
  用户机器路径常带空格与中文（Windows 用户目录、Program
  Files），文件名还可能含 `#`/`%`/`?`。
- 实证：`TMPDIR="/tmp/typetype 路径 test"`（空格 + CJK）跑
  单进程全量，14768 passed / **11 failed**。11 红同一根因：
  测试以 `Path.as_uri()` 生成 file://（空格/CJK 百分号编码），
  产品侧 `local_path_from_file_uri`（ott_sdk/normalize）只取
  `urlparse(url).path` 不做百分号解码，读回的是带 `%20`/
  `%E5%AD%97` 的假路径，文件不存在、本地 manifest/文本/JSON
  全部读成 None。内置 manifest URL 正是由 `app_paths` 以
  `as_uri()` 生成——空格/CJK 安装目录下内置 OTT 源直接失效，
  而 ASCII 环境全绿测不出。
- 同轴第二处：QML `TypingFontConfig` 把用户字体路径手拼
  `"file://" + p` 未编码。QUrl 探针实测：路径含 `#` 被当片段
  截断（`/home/user/a#b.ttf` → 本地路径 `/home/user/a`）、
  `%20` 被解码成空格、`?` 被当查询截断——FontLoader 静默
  加载失败、回退 monospace，用户只看到自选字体不生效。
  空格/CJK 本身被 QUrl 宽容解析掩盖，更难察觉。
- 静态盘点其余面干净：产品 Python 无手拼 file://（判定
  `startswith` 与 `removeprefix` 解析除外）、无 `os.system`/
  `os.popen`/`shell=True`/字符串命令（subprocess 全 argv
  列表）、路径转 URL 已走 `Path.as_uri()`/`QUrl.fromLocalFile`。

## 决策

- `local_path_from_file_uri` 路径段加 `unquote` 百分号解码；
  解码后含 NUL（`%00` 毒路径）回 `Path(".")`，与 ADR-724
  非 str/含 NUL 口径一致。`file://host/path` 的 host 丢弃是
  模块头注明的既有边界口径，不在本轮改动。未编码的手填
  file:// 形态行为不变（无 `%XX` 时 unquote 恒等）。
- `TypingFontConfig.qml` 用户字体 URL 改逐段
  `encodeURIComponent` 后拼前缀（Windows 盘符段 `D:` 冒号
  是 URL 结构不编码；UNC `//server/share` 走 `file:` 前缀
  得 `file://server/share`）。QUrl 探针验证四形态
  （盘符+中文+空格+#、POSIX 中文+空格、UNC、字面 `%20`）
  `toLocalFile()` 全部原样读回。
- 四则门禁进 `tests/test_ci_platform_closure.py`（17 → 21
  则），扫描为空也红：
  1. 行为锁：空格/CJK/#/%/? 路径 `as_uri()` → 读回恒等，
     含 Windows 盘符编码形与未编码旧形态；
  2. AST 扫 src/scripts/tools/main.py，禁用手拼 file://
     （拼接/f-string/`%`/`.format`）；
  3. QML/JS 全仓禁用 `"file://…"` 字面量紧跟 `+` 的裸拼，
     且 TypingFontConfig 必须保留 `encodeURIComponent`；
  4. AST 扫产品代码禁用 shell 执行形态（`os.system`/
     `os.popen`/`shell=True`/subprocess 字符串命令）——
     shell 拼接在空格路径上直接散架。
- 门禁探针验证：临时植入 Python 手拼 file:// + `os.system`
  + `shell=True` 与 QML 裸拼，三则静态门禁逐一报红，移除
  后恢复全绿。原 11 红在特殊路径 TMPDIR 下复跑全绿。

## 影响

- 空格/CJK 安装目录与用户目录下，内置源与 file:// 本地订阅
  恢复可读；自选字体路径含 `#`/`%`/`?` 时恢复可加载。
  界面无可见变化（字体加载成功与否除外），无截图。
- CI 转绿仍须 voyager 在线推送后远端重跑确证；三仓积压
  待推不变（typetype 本轮提交、texts `4d58bff`、hub
  `e6e7c38`）；hub verify 无签名维持治理例外。
