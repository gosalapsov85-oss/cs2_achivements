"""CS2 Grind Overlay: точка входа."""
from __future__ import annotations

import argparse
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from cs2grind.config import Config, ConfigError
from cs2grind.engine import Engine
from cs2grind.home import backup, home_dir, prepare
from cs2grind.preview import Previewer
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
    data.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        RotatingFileHandler(data / "app.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    ]
    if sys.stderr:  # у pythonw консоли нет
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)


def enable_previews(previewer: Previewer):
    """Без оверлея образцы на странице «Вид» всё равно рисует Qt, если он установлен."""
    if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        from PyQt6.QtGui import QGuiApplication

        from cs2grind.overlay.samples import render
    except ImportError as exc:
        logging.getLogger("main").warning("Образцы оформления недоступны: %s", exc)
        return None
    app = QGuiApplication(sys.argv[:1])
    previewer.painter = render
    return app


def main() -> int:
    args = parse_args()
    data = home_dir()
    setup_logging(data)
    log = logging.getLogger("main")
    prepare(ROOT, data)
    backup(data)
    log.info("Прогресс и настройки: %s", data)
    try:
        config = Config(data / "config.json")
    except ConfigError as exc:
        log.error("%s", exc)
        return 1

    # Отдельная база, чтобы фейковые эйсы не попали в настоящий профиль.
    store = Store(data / ("profile.debug.db" if args.debug else "profile.db"))
    engine = Engine(config, store)
    host, port = args.host or config.section("server")["host"], config.section("server")["port"]
    previewer = Previewer()
    app = create_app(engine, store, config, args.debug, host in ("127.0.0.1", "localhost"), previewer, data)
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
            previewer.app = enable_previews(previewer)  # Qt живёт, пока на него есть ссылка
            while True:
                previewer.run_pending(wait=1)
        from cs2grind.overlay.app import run_overlay

        return run_overlay(engine, config, app.config["SOUNDS"], url, previewer, app.config["ACTIONS"], app.config["VIEWS"])
    except KeyboardInterrupt:
        return 0
    finally:
        tailer.stop()
        engine.stop()
        server.shutdown()
        store.close()


if __name__ == "__main__":
    sys.exit(main())
