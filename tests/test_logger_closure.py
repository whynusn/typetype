"""ADR-653 收口：日志面（路径归一、格式化不污染、导入不崩）。

此前三处缺陷：
1. 日志文件硬编码 ~/.typetype/app.log，与 app_paths 的
   config/数据目录分裂（XDG/Flatpak/APPDATA/Application Support
   全不跟），且 Path.home() 在 try 外——HOME 不可解析时抛
   RuntimeError（非 OSError），导入 logger 直接崩。
2. ColoredFormatter 永久改写 record.levelname，同一 record 被
   console handler 先格式化后，文件 handler 写出带 ANSI 转义的
   levelname，%-8s 对齐也失效；非 tty（CI/重定向）同样上色。
3. _setup_logging 无差别删除 root 全部 handler（嵌入方/pytest
   的一并删）且不 close 被替换的 file handler（fd 泄漏，
   Windows 上日志文件保持锁定）。
"""

import logging
from pathlib import Path

import src.backend.utils.logger as logger_module
from src.backend.config import app_paths


def _record(level: int = logging.WARNING) -> logging.LogRecord:
    return logging.LogRecord("x", level, __file__, 1, "hello", (), None)


def test_colored_formatter_does_not_pollute_record_for_file_handler():
    record = _record()
    console = logger_module.ColoredFormatter("[%(levelname)s] %(message)s")
    file_fmt = logging.Formatter("[%(levelname)-8s] %(message)s")

    assert "\033[" in console.format(record)
    assert record.levelname == "WARNING"
    assert file_fmt.format(record) == "[WARNING ] hello"


def test_colored_formatter_plain_when_use_color_false():
    record = _record(logging.ERROR)
    fmt = logger_module.ColoredFormatter("[%(levelname)s] %(message)s", use_color=False)
    assert fmt.format(record) == "[ERROR] hello"
    assert record.levelname == "ERROR"


def test_log_file_path_lives_under_user_data_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(app_paths, "user_data_dir", lambda: tmp_path / "data")
    assert app_paths.log_file_path() == tmp_path / "data" / "logs" / "app.log"


def test_resolve_log_file_env_override(monkeypatch, tmp_path):
    target = tmp_path / "elsewhere" / "custom.log"
    monkeypatch.setenv("TYPETYPE_LOG_FILE", str(target))
    assert logger_module._resolve_log_file() == target


def test_resolve_log_file_defaults_to_app_paths(monkeypatch, tmp_path):
    monkeypatch.delenv("TYPETYPE_LOG_FILE", raising=False)
    monkeypatch.setattr(app_paths, "user_data_dir", lambda: tmp_path / "data")
    assert logger_module._resolve_log_file() == (tmp_path / "data" / "logs" / "app.log")


def test_setup_logging_survives_unresolvable_home(monkeypatch):
    def boom() -> Path:
        raise RuntimeError("Could not determine home directory")

    monkeypatch.delenv("TYPETYPE_LOG_FILE", raising=False)
    monkeypatch.setattr(app_paths, "user_data_dir", boom)
    root = logging.getLogger()
    before = list(root.handlers)
    try:
        logger_module._setup_logging()  # 不得抛
        owned = [
            h for h in root.handlers if getattr(h, logger_module._OWNED_MARK, False)
        ]
        # 只剩 console handler，文件 handler 降级跳过
        assert len(owned) == 1
        assert isinstance(owned[0], logging.StreamHandler)
    finally:
        for handler in list(root.handlers):
            if handler not in before:
                root.removeHandler(handler)
                handler.close()
        for handler in before:
            if handler not in root.handlers:
                root.addHandler(handler)


def test_setup_logging_keeps_foreign_handlers_and_closes_own(monkeypatch, tmp_path):
    monkeypatch.setenv("TYPETYPE_LOG_FILE", str(tmp_path / "logs" / "app.log"))
    root = logging.getLogger()
    foreign = logging.NullHandler()
    root.addHandler(foreign)
    try:
        logger_module._setup_logging()
        first_owned = [
            h for h in root.handlers if getattr(h, logger_module._OWNED_MARK, False)
        ]
        assert len(first_owned) == 2  # console + file
        assert (tmp_path / "logs" / "app.log").exists()

        logger_module._setup_logging()
        second_owned = [
            h for h in root.handlers if getattr(h, logger_module._OWNED_MARK, False)
        ]
        # 外来 handler 不动；自有 handler 被替换且旧的已 close（不累积）
        assert foreign in root.handlers
        assert len(second_owned) == 2
        assert all(h not in root.handlers for h in first_owned)
        file_handlers = [h for h in first_owned if isinstance(h, logging.FileHandler)]
        assert file_handlers and file_handlers[0].stream is None
    finally:
        root.removeHandler(foreign)
        logger_module._setup_logging()


def test_config_package_exports_stay_lazy_and_work():
    import src.backend.config as config_pkg
    from src.backend.config.runtime_config import RuntimeConfig
    from src.backend.config.text_source_config import (
        TextSourceConfig,
        TextSourceEntry,
    )

    assert config_pkg.RuntimeConfig is RuntimeConfig
    assert config_pkg.TextSourceConfig is TextSourceConfig
    assert config_pkg.TextSourceEntry is TextSourceEntry


def test_no_hardcoded_dot_typetype_log_path_remains():
    source = Path(logger_module.__file__).read_text(encoding="utf-8")
    assert '".typetype" /' not in source
    assert "Path.home() /" not in source
