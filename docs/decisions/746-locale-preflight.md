# ADR-746: locale 等价预检——非 UTF-8 文件系统编码入口自重启

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739/740/741/742/743/744/745）。
> PR #55 远端 head `8d1a345` 未变、voyager 不在线，
> ADR-726–745 修复全在本地待推。本轮补前七轮未覆盖的一面：
> locale / 文件系统编码。

## 背景（实证）

- 此前从未在非 UTF-8 locale 下跑过全量。构造敌对环境
  `LC_ALL=C LANG=C PYTHONCOERCECLOCALE=0 PYTHONUTF8=0`
  （文件系统编码落回 ASCII）单进程全量：**44 failed /
  14743 passed / 3 errors**，47 例同一根因——中文文件名
  用 str 路径新建/打开即 `UnicodeEncodeError: 'ascii'
  codec can't encode`。真实客户端经 ui_probe app_run
  首启即崩在 `ensure_user_texts_seeded` 播种内置中文名
  文本，是最不该崩的位置；上传、列表、重命名、场景
  验收同线全红。
- 触发面比构造环境窄但真实：`LC_ALL=C` 单独会被
  PEP 538 强制转换成 C.UTF-8（实测文件系统编码仍
  utf-8），但显式 `PYTHONUTF8=0`（用户/发行版/容器
  镜像都可能设）单独即落回 ASCII（实测）。Windows
  （PEP 529）与 macOS 文件系统编码恒 UTF-8，不受影响。
- 文件系统编码在解释器启动时定死、运行期无 API 可改
  （没有 `setfilesystemencoding`）；逐个文件面改 bytes
  路径要动播种/上传/列表/重命名/导出全部中文名表面，
  且 QML/Qt 侧拿到的仍是 str。唯一收口点是入口重启。
- 静态盘点其余 locale 面干净：产品代码 `locale` 模块
  0 处；`strftime` 五种格式全数字指令（无 %a/%b/%p 等
  locale 名称）；regex worker 管道两端 ensure_ascii、
  script-runner stdio 已强制 UTF-8；QML 仅一处
  `toLocaleString(Qt.locale())` 为展示用途。口径干净
  但此前无门禁防回潮。

## 决策

- 新增叶子模块 `src/backend/utils/utf8_runtime.py`：
  `ensure_utf8_filesystem` 在文件系统编码非 UTF-8 时
  带 `PYTHONUTF8=1` + 防环标记 `TYPETYPE_UTF8_REEXEC=1`
  以 `os.execvpe` 原地重启自身（argv/cwd/fd 不变）；
  编码已是 UTF-8、标记已在（重启过仍非 UTF-8，如打包
  形态忽略 PYTHONUTF8）、exec 失败、或 `-c`/`-m`/stdin
  形态无法重构命令时一律放行——守卫绝不成为新的启动
  失败源。`-m` 形态入口传 `reexec_argv` 显式重构。
- 接线三类入口，全部在任何文件 IO 之前：`main.py`
  （worker 分发之前，打包 worker 同享）、ui_probe 五
  入口（app_run/scenario/smoke/snapshot/suite，经
  `tools/ui_probe/env.py` 同名转发）、`tests/conftest.py`
  （收集前重启 pytest，子进程继承 PYTHONUTF8=1；
  conftest 不走原地 exec——pytest 已把 fd 1/2 换成
  捕获文件，exec 后汇总写进失效捕获文件、输出全丢，
  实测后改子进程重启、父进程透传 exit code）。
  开发形态直跑的 worker 脚本不经守卫：regex 通道
  ensure_ascii、script-runner stdio 强制 UTF-8，
  由行为门禁锁死。
- 六则门禁进 `tests/test_ci_platform_closure.py`
  （28 → 34），扫描为空也红：
  1. 产品代码禁 `locale` 模块（排序/格式化不随系统
     locale 漂移）；
  2. `strftime`/`strptime` 格式只许数字指令，禁
     %a/%A/%b/%B/%h/%p/%Z/%c/%x/%X 落盘；
  3. ASCII locale 下 regex worker 中文往返恒等 +
     script-runner 中文用法提示不崩（行为锁）；
  4. 守卫判定单元锁（放行/重启命令重构/防环/降级）；
  5. ASCII locale 子进程经守卫重启后编码变 utf-8、
     预置标记不重启（行为锁）；
  6. 入口接线静态钉（main 守卫在 worker 分发前、
     五入口与 conftest 调用点齐全）。
- ADR-744 哈希种子门禁的子进程脚本中文改 `\u` 转义：
  `-c` 参数带中文在 ASCII locale 下本身传不进去
  （surrogateescape 后解码失败），与被测口径无关。
- 探针验证：临时植入 `import locale` 与 `%a` 格式，
  前两则静态门禁逐一报红，移除后恢复全绿。

## 影响

- 非 UTF-8 locale 用户从「首启即崩」变为入口自动
  重启一次后正常运行；UTF-8 环境（绝大多数）守卫
  恒为 no-op，启动路径逐字不变。界面无可见变化，
  无截图。
- 敌对环境全量改走 conftest 重启路径后与正常环境
  同口径（见提交信息计数）；重启前的 44 红 3 error
  是本轮修复的实证基线，不再复现于受支持入口。
- CI 转绿仍须 voyager 在线推送后远端重跑确证；三仓
  积压待推不变（typetype 本轮提交、texts `4d58bff`、
  hub `e6e7c38`）；hub verify 无签名维持治理例外。
