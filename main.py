"""CS2 Grind Overlay: точка входа."""
from __future__ import annotations

import argparse
import logging
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from cs2grind.config import Config, ConfigError
from cs2grind.engine import Engine
from cs2grind.logparser import LogTailer, find_console_log
from cs2grind.server import PortInUse, create_app, start_server
from cs2grind.storage import Store

ROOT = Path(__file__).resolve().parent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Достижения и кредиты для CS2")
    parser.add_argument("--debug", action="store_true", help="эмуляция событий, отдельная база прогресса")
    parser.add_argument("--no-overlay", action="store_true", help="только сервер и веб-профиль")
    parser.add_argument("--host", help="адрес сервера (по умолчанию из config.json)")
    return parser.parse_args()


def setup_logging(data: Path) -> None:
    data.mkdir(exist_ok=True)
    handlers: list[logging.Handler] = [
        RotatingFileHandler(data / "app.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    ]
    if sys.stderr:  # у pythonw консоли нет
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)


def main() -> int:
    args = parse_args()
    data = ROOT / "data"
    setup_logging(data)
    log = logging.getLogger("main")
    try:
        config = Config(ROOT / "config.json")
    except ConfigError as exc:
        log.error("%s", exc)
        return 1

    # Отдельная база, чтобы фейковые эйсы не попали в настоящий профиль.
    store = Store(data / ("profile.debug.db" if args.debug else "profile.db"))
    engine = Engine(config, store)
    host, port = args.host or config.section("server")["host"], config.section("server")["port"]
    app = create_app(engine, store, config, args.debug, local_only=host in ("127.0.0.1", "localhost"))
    try:
        server = start_server(app, host, port)
    except PortInUse:
        log.error("Порт %s занят. Возможно, приложение уже запущено.", port)
        return 1

    detected = find_console_log()

    def log_path() -> Path | None:
        custom = config.section("log")["path"]
        return Path(custom) if custom else detected

    if not log_path():
        log.warning("CS2 не найдена автоматически. Укажите путь к console.log в настройках (F8).")
    tailer = LogTailer(log_path, lambda event: engine.submit("log", event), config.section("log")["poll_ms"] / 1000)
    engine.start()
    tailer.start()
    url = f"http://127.0.0.1:{port}"
    log.info("Профиль: %s%s", url, " (debug)" if args.debug else "")

    try:
        if args.no_overlay:
            while True:
                time.sleep(1)
        from cs2grind.overlay.app import run_overlay

        return run_overlay(engine, config, ROOT / "sounds", url)
    except KeyboardInterrupt:
        return 0
    finally:
        tailer.stop()
        engine.stop()
        server.shutdown()
        store.close()


if __name__ == "__main__":
    sys.exit(main())
