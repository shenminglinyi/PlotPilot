import logging
import multiprocessing
from logging.handlers import BaseRotatingHandler

from infrastructure.runtime.logging_environment import LoggingEnvironmentSettings
from interfaces.api.middleware import logging_config


def test_should_use_color_uses_injected_environment():
    assert logging_config._should_use_color(LoggingEnvironmentSettings(color_mode="always")) is True
    assert logging_config._should_use_color(LoggingEnvironmentSettings(color_mode="never")) is False


def test_quiet_noisy_loggers_respects_debug_http():
    target = logging.getLogger("httpx")
    target.setLevel(logging.DEBUG)

    logging_config._quiet_noisy_loggers(LoggingEnvironmentSettings(debug_http=False))
    assert target.level == logging.WARNING

    target.setLevel(logging.DEBUG)
    logging_config._quiet_noisy_loggers(LoggingEnvironmentSettings(debug_http=True))
    assert target.level == logging.DEBUG


def test_setup_logging_uses_injected_file_rotation_settings(tmp_path):
    log_file = tmp_path / "plotpilot.log"

    logging_config.setup_logging(
        level=logging.INFO,
        log_file=str(log_file),
        environment=LoggingEnvironmentSettings(
            color_mode="never",
            max_bytes=1234,
            backup_count=2,
        ),
    )

    handlers = [h for h in logging.getLogger().handlers if isinstance(h, BaseRotatingHandler)]
    assert handlers
    assert handlers[0].maxBytes == 1234
    assert handlers[0].backupCount == 2


def _write_shared_log(path, role, ready):
    logger = logging.Logger(role, level=logging.INFO)
    logging_config._add_file_handler(
        logger, path, logging.INFO,
        LoggingEnvironmentSettings(max_bytes=512, backup_count=24),
    )
    try:
        for index in range(24):
            logger.info("record=%s-%02d", role, index)
            if index == 0:
                ready.wait(timeout=10)  # 两个进程均已打开日志，再触发轮转。
    finally:
        for handler in logger.handlers:
            handler.close()


def test_api_and_daemon_can_rotate_the_same_log(tmp_path):
    path = tmp_path / "shared.log"
    ctx = multiprocessing.get_context("spawn")
    roles = ("api", "daemon")
    ready = ctx.Barrier(len(roles))
    processes = [
        ctx.Process(target=_write_shared_log, args=(str(path), role, ready)) for role in roles
    ]
    for process in processes:
        process.start()
    try:
        for process in processes:
            process.join(timeout=20)
            assert process.exitcode == 0
    finally:
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join()

    assert (tmp_path / "shared.log.1").is_file()
    records = [
        line.split("record=")[-1]
        for log in tmp_path.glob("shared.log*")
        for line in log.read_text(encoding="utf-8").splitlines()
    ]
    expected = [f"{role}-{index:02d}" for role in roles for index in range(24)]
    assert sorted(records) == sorted(expected)
