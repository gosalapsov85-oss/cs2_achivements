"""Локальный HTTP-сервер: приём GSI, API и веб-профиль."""
from __future__ import annotations

import hmac
import json
import logging
import mimetypes
import queue
import socket
import threading
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, Response, abort, jsonify, request, send_from_directory
from werkzeug.serving import WSGIRequestHandler, make_server

from .casino import Casino, CasinoError
from .config import Config
from .debug import SCENARIOS, STYLES, preview
from .engine import Engine
from .logparser import parse_line
from .events import WEAPONS
from .missions import METRICS, SCOPES
from .settings import EDITABLE, SettingError, validate
from .storage import NotEnoughCredits, Store

# В реестре Windows .js бывает записан как text/plain, и браузер отказался бы его выполнять.
for _type, _ext in (("text/javascript", ".js"), ("text/css", ".css"), ("font/ttf", ".ttf")):
    mimetypes.add_type(_type, _ext)

WEB = Path(__file__).parent / "web"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def create_app(engine: Engine, store: Store, config: Config, debug: bool = False, local_only: bool = True) -> Flask:
    app = Flask(__name__, static_folder=None)
    casino = Casino(config, store)
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024

    @app.before_request
    def guard():
        """Не даём сайтам из браузера трогать локальный API (CSRF и DNS rebinding)."""
        if local_only and urlsplit(f"//{request.host}").hostname not in LOCAL_HOSTS:
            abort(403)
        origin = request.headers.get("Origin")
        if request.method != "GET" and origin and urlsplit(origin).netloc != request.host:
            abort(403)

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    def body() -> dict:
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    @app.post("/")
    def gsi():
        payload = request.get_json(force=True, silent=True)
        if not isinstance(payload, dict):
            abort(400)
        token = config.section("gsi")["auth_token"]
        auth = payload.get("auth")
        sent = str(auth.get("token", "")) if isinstance(auth, dict) else ""
        if token and not hmac.compare_digest(sent.encode(), token.encode()):
            abort(401)
        engine.submit("gsi", payload)
        return "", 200

    @app.get("/")
    def index():
        return send_from_directory(WEB, "index.html")

    @app.get("/static/<path:name>")
    def static_files(name: str):
        return send_from_directory(WEB, name)

    @app.get("/api/state")
    def state():
        return jsonify({**engine.snapshot(), "debug": debug})

    @app.get("/api/history")
    def history():
        limit = min(max(request.args.get("limit", 50, type=int), 1), 500)
        return jsonify(store.history(limit, request.args.get("before", type=int)))

    @app.get("/api/events")
    def events():
        def stream():
            channel = engine.bus.subscribe()
            try:
                yield ": ok\n\n"
                while True:
                    try:
                        yield f"data: {json.dumps(channel.get(timeout=15), ensure_ascii=False)}\n\n"
                    except queue.Empty:
                        yield ": ping\n\n"
            finally:
                engine.bus.unsubscribe(channel)

        return Response(stream(), mimetype="text/event-stream", headers={"X-Accel-Buffering": "no"})

    # ---------- настройки ----------
    def settings_view() -> dict:
        return {
            **{name: config.section(name) for name in EDITABLE},
            "log": {"path": config.section("log")["path"]},
            "labels": {"weapons": WEAPONS, "metrics": METRICS, "scopes": SCOPES},
        }

    @app.get("/api/settings")
    def settings():
        return jsonify(settings_view())

    @app.post("/api/settings")
    def settings_save():
        data = body()
        path, value = str(data.get("path", "")), data.get("value")
        if path == "log.path":
            keys, value = ["log", "path"], str(value or "").strip().strip('"')
        else:
            keys, value = validate(path, value)
        config.set(keys, value)
        engine.submit("publish", {"type": "config"})
        return jsonify(settings_view())

    @app.errorhandler(SettingError)
    @app.errorhandler(CasinoError)
    def bad_value(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(NotEnoughCredits)
    def no_credits(_error):
        return jsonify(error="Не хватает кредитов"), 402

    # ---------- кейсы ----------
    @app.get("/api/casino")
    def casino_view():
        return jsonify(casino.view())

    @app.post("/api/casino/open")
    def casino_open():
        data = body()
        return jsonify(casino.open(data.get("id"), data.get("count", 1)))

    @app.post("/api/casino/upgrade")
    def casino_upgrade():
        data = body()
        return jsonify(casino.upgrade(data.get("stake"), data.get("target")))

    @app.post("/api/casino/reveal")
    def casino_reveal():
        """Анимация закончилась: только теперь обновляем баланс в оверлее, чтобы не выдать исход."""
        engine.submit("publish", {"type": "state"})
        return jsonify(ok=True)

    @app.post("/api/casino/bonus")
    def casino_bonus():
        amount = casino.claim_bonus()
        engine.submit("publish", {"type": "credit", "amount": amount, "reason": "Бонус дня",
                                  "balance": store.stat("balance")})
        return jsonify(amount=amount)

    @app.post("/api/cases")
    def case_create():
        casino.save_case(None, body())
        return jsonify(casino.view())

    @app.put("/api/cases/<int:case_id>")
    def case_update(case_id: int):
        casino.save_case(case_id, body())
        return jsonify(casino.view())

    @app.delete("/api/cases/<int:case_id>")
    def case_delete(case_id: int):
        with store.transaction():
            store.delete_case(case_id)
        return jsonify(casino.view())

    # ---------- магазин ----------
    def shop_view():
        return jsonify(items=store.shop_items(), purchases=store.purchases())

    @app.get("/api/shop")
    def shop():
        return shop_view()

    @app.post("/api/shop")
    def shop_add():
        casino.add_item(body())
        return shop_view()

    @app.delete("/api/shop/<int:item_id>")
    def shop_delete(item_id: int):
        with store.transaction():
            store.delete_shop_item(item_id)
        return shop_view()

    @app.post("/api/shop/<int:item_id>/buy")
    def shop_buy(item_id: int):
        item = casino.buy(item_id)
        engine.submit("publish", {"type": "credit", "amount": -item["price"], "reason": item["name"],
                                  "balance": store.stat("balance")})
        return shop_view()

    @app.post("/api/reset")
    def reset():
        if body().get("confirm") != "RESET":
            return jsonify(error='Нужно тело {"confirm": "RESET"}'), 400
        engine.submit("reset")
        return jsonify(ok=True)

    if debug:
        @app.get("/api/debug")
        def debug_list():
            return jsonify(
                scenarios=[{"id": key, "label": label} for key, (label, _) in SCENARIOS.items()], styles=STYLES
            )

        @app.post("/api/debug/<name>")
        def debug_run(name: str):
            if name not in SCENARIOS:
                abort(404)
            for fact in SCENARIOS[name][1]:
                engine.submit("fact", fact)
            return jsonify(ok=True)

        @app.post("/api/debug/preview/<style>")
        def debug_preview(style: str):
            if style not in STYLES:
                abort(404)
            engine.submit("publish", preview(style))
            return jsonify(ok=True)

        @app.post("/api/debug/mission")
        def debug_mission():
            engine.submit("mission")
            return jsonify(ok=True)

        @app.post("/api/debug/credits")
        def debug_credits():
            with store.transaction():
                balance = store.add_credits(10000, "Тестовые кредиты", "bonus")
            engine.submit("publish", {"type": "credit", "amount": 10000, "reason": "Тест", "balance": balance})
            return jsonify(ok=True)

        @app.post("/api/debug/log-line")
        def debug_log_line():
            """Прогоняет строку через настоящий парсер лога и показывает, как она понята."""
            event = parse_line(str(body().get("line", "")))
            if event:
                engine.submit("log", event)
            return jsonify(recognized=event is not None, event=repr(event) if event else None)

    return app


class _QuietHandler(WSGIRequestHandler):
    def log_request(self, *args, **kwargs) -> None:
        pass  # GSI шлёт до 10 запросов в секунду


class PortInUse(Exception):
    pass


def start_server(app: Flask, host: str, port: int):
    # В Windows SO_REUSEADDR позволяет двум процессам занять один порт, поэтому проверяем сами.
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            raise PortInUse(port)
    except OSError:
        pass
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    server = make_server(host, port, app, threaded=True, request_handler=_QuietHandler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, name="http", daemon=True).start()
    return server
