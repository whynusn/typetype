# ADR-556: 两处近失模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：两处近失模块剩余单点盲区目标测试收口（`tests/test_adr556_src_gaps.py` 新增 44 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-555（其“已知局限”点名下一处缺口为 62% 的 `container.py`、18% 的 `font_setup.py`；本轮收口这两处）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-555 轮，`hidden_files/coverage_adr555_src.txt`）显示 `src/` 整体 84%（19780 句、2834 缺失、5950 分支、500 未走完弧），其中两处模块缺口全部可在进程内无网络收口：
- `config/container.py` 62%（216 句 / 78 缺失 / 10 分支 / 2 未走完弧）：`create_infra`（168–179 行）、`create_repos`（187–192 行）、`create_providers`（202–243 行）、`create_gateways`（270–281 行）、`create_use_cases`（311–326 行）、`create_services`（344–367 行）六个工厂函数此前从未被任何测试调用过——既有 `tests/test_container_adapters.py` 只覆盖 `create_adapters`，且只走了无 QCoreApplication 实例、无 key_listener、update_checker 存在的三条主弧；`ensure_app_initialized`（562–572 行）整函数未调用；`create_adapters` 剩余三条弧：QCoreApplication 实例存在时 `scheduler.start`（494->497）、key_listener 非空日志（522 行）、update_checker 缺失时 ImportError 分支（538–539 行）。
- `config/font_setup.py` 18%（53 句 / 40 缺失 / 0 未走完弧）：除 `def` 行与模块导入外，`_check_darkdetect_support`（20–23 行）、`install_rinui_darkdetect_patch`（28 行）、`find_system_cjk_font`（33–58 行）、`setup_app_font`（72–93 行）、`ensure_utf8_stdio`（102–111 行）、`setup_quick_controls_style`（121–125 行）全部未覆盖——此前没有任何测试调用过这些函数。

## 决定

1. **新测试 `tests/test_adr556_src_gaps.py` +44 则**，分两组（container 24 则；font_setup 20 则）：
- container `create_infra` ×2：桩 ApiClient/QtLocalTextLoader/SecureTokenStore/WenlaiGateway，断言 Infra 三字段接线、ApiClient timeout 钉死 20.0、get_token 按序调 `current_user` 与 `wenlai_user`；真实 WenlaiGateway.TOKEN_KEY 字面量钉死 `wenlai_user`。
- container `create_repos` ×3：桩三仓储 + tmp 目录，断言 bundled_source_dir 为 `<仓根>/resources/texts`、ziti/trainer 目录原样传入；真实仓储断言 `_article_dir`/`_scheme_dir`/`_trainer_dir` resolve 后等于 tmp 目录、bundled 种子非空。
- container `create_providers` ×3：桩 ApiClient/QtAsyncExecutor/SmartRouteSelector/RepoManifestCache/OttFederationProvider/WenlaiProvider/LlmTextProvider/httpx.Client + registry_cache_dir 打到 tmp，断言全部构造参数（executor/router/manifest_cache 三处同一实例、httpx timeout 10.0/trust_env False/follow_redirects False、cache_dir 为 registry/repos）；token 闭包有 token 返回原文、无 token 返回 `""`；自定义 AiConfig/WenlaiConfig/OttConfig 证明取值来自配置而非字面量。
- container `create_gateways` ×2：真实网关类 + tmp 路径，断言 8 个网关的字段接线、typing_totals/history 存储路径、max_records 默认 2000 与随配置改 7。
- container `create_use_cases` ×1：真实用例类 + 真实 TrainerService/SqliteCharStatsRepository（tmp 库），断言 5 个用例的字段接线与 char_stats 库路径。
- container `create_services` ×3：真实服务类 + tmp 库，warm_chars 桩记录调用：非空高频字调用一次、空列表不调用；penalized_speed_provider 闭包跟随 `runtime_config.typing.penalized_speed_enabled` 翻转（TypingService 构造时 `_sync_penalized_speed` 已调用一次）。
- container `create_adapters` 剩余分支 ×5：QCoreApplication 替身 `instance()` 返回哨兵 → RefreshScheduler 替身 start 调用 1 次；`instance()` 返回 None → 真实 scheduler `_running` 保持 False；key_listener 替身非空 → `adapters.key_listener` 为该替身且日志含“全局监听器已启动”；sys.modules 塞无 UpdateChecker 的桩模块 → from-import 抛 ImportError、`adapters.update` 为 None 且日志含“更新检查模块”；checker 存在时 `adapters.update` 为真实 UpdateAdapter。
- container `ensure_app_initialized` ×3：RuntimeConfig.ensure_user_config_exists 与四处 seeder 桩化：复制数 3/0/2/1 时日志精确等于 4 行（0 复制不记日志）；全 0 时只剩配置文件一行；seeder 调用顺序为 texts/ziti/trainer/fonts。
- font_setup ×20：darkdetect.theme 桩三态（`"Dark"`→True、None→False、抛错→False）；install 补丁断言 `_rinui_theme.check_darkdetect_support` 身份替换且可调用（事后恢复原值）；find_system_cjk_font：win32/darwin 直接 None、首选顺序（stdout 先列 Noto 仍返回 HarmonyOS Sans SC）、单首选、兜底任意字体、空 stdout 返回 `""`（`set({""})` 的既有语义）、fc-list 失败/缺失/超时返回 None、subprocess.run 入参钉死（`["fc-list", ":lang=zh", "family"]`、capture_output/text/timeout=5）；setup_app_font：系统字体命中时 `setFont(QFont("Noto Sans CJK SC"))`、subset 文件名钉死 `resources/fonts/HarmonyOS_Sans_SC_Regular-subset.ttf`、无系统字体时回退 subset 首 family、注册失败（font_id -1）与无 family 时不 setFont；ensure_utf8_stdio：双流 reconfigure 入参钉死（encoding="utf-8"、errors="replace"）、无 reconfigure 跳过、ValueError/OSError 吞掉；setup_quick_controls_style：未设置时 `setStyle("Fusion")`、已设置时尊重环境变量不调用。
2. **平台桩**：与 ADR-555 同款——monkeypatch 打到被测函数实际取值的命名空间（模块顶层导入打 container 命名空间、函数内导入打源模块；PySide6.QtGui/QtCore/QtQuickControls2 的类打模块属性替身，避免直接改 Shiboken 类属性）；QCoreApplication 的 instance 分支用替身类而非真实创建，避免残留实例污染后续 Qt 测试。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr556_src_gaps.py` **44 passed**（首轮 41 passed 后补 3 则：`_fake_reconfigure_stream` 替身误返回类而非实例、create_services 的 `char_stats_db_path` 补丁打错命名空间——container 模块顶层导入须打 container 命名空间；ruff check / format --check 过）。
- 覆盖率：定向覆盖跑（44 则 + 既有 `tests/test_container_adapters.py` 与 `tests/test_adr550–555_src_gaps.py` 共 304 则）后两模块全部 100%——`container.py` 100%（216 句、0 缺失、0 未走完弧）、`font_setup.py` 100%（53 句、0 缺失、0 未走完弧）。
- 变异探针（`hidden_files/probe_adr556_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr556_src_gaps.log`）：
- 变异 **33 个：抓获 33，预期无操作 0，问题 0**。首轮即全抓获，无需补测试。
- 全量：**8726 passed / 0 failed**（上轮 8682/0，+44 恰为新增测试），compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 全量覆盖：两模块 100%；`src/` 整体 85%（19780 句、2705 缺失、5950 分支、498 未走完弧）。与 ADR-555 轮相比：缺失行 2834→2705（−129：118 为本轮收口的 78 + 40 行，另 11 行为新测试以真实类装配时顺带覆盖——score_gateway −4、wenlai_gateway −3、file_local_article_repository −3、load_trainer_segment_usecase −1）、未走完弧 500→498（−2，恰为 `container.py` 的 2 条未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批：497/345/407/178/143/213 文件，added 2，removed 0），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `src/` 整体仍约 84%：下一处缺口须以本轮全量覆盖表再选（当前候选：`qt_local_text_loader.py` 18%/23 行、`refresh_scheduler.py` 77%/8 行、`entry_snapshot_store.py` 74%/35 行；`runtime_config.py` 81%/144 行缺口最大但语义杂，留待后续按段收口）。
- `find_system_cjk_font` 空 stdout 返回 `""` 而非 None：`"".strip().split("\n")` 得 `[""]`，兜底 `next(iter({""}), None)` 为 `""`；本轮只锁定既有语义，未改生产代码；若后续认为空输出应为 None，需另起 ADR 改该函数并同步本测试。
- `setup_app_font` 的 QFont 断言用真实 QFont（值类型，无需 QApplication 实例）；QFontDatabase/QQuickStyle/QCoreApplication 用模块属性替身，未验证真实 Qt 注册路径——真实路径由 ui_probe 真机验收覆盖。
- `create_adapters` 的 QCoreApplication 分支用替身类断言，未在真实 QApplication 实例下跑 `scheduler.start`——真实路径同 ui_probe 真机验收覆盖。
