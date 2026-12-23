"""Локальный HTTP-сервер: приём GSI, API и веб-профиль."""
from __future__ import annotations

import hmac
import json
import logging
import queue
import socket
import threading
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, Response, abort, jsonify, request, send_from_directory
from werkzeug.serving import WSGIRequestHandler, make_server

from .config import Config
from .debug import SCENARIOS, STYLES, preview
from .engine import Engine
from .logparser import parse_line
from .storage import Store

WEB = Path(__file__).parent / "web"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def create_app(engine: Engine, store: Store, config: Config, debug: bool = False, local_only: bool = True) -> Flask:
    app = Flask(__name__, static_folder=None)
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

    @app.post("/api/reset")
    def reset():
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or body.get("confirm") != "RESET":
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

        @app.post("/api/debug/log-line")
        def debug_log_line():
            """Прогоняет строку через настоящий парсер лога и показывает, как она понята."""
            body = request.get_json(silent=True)
            event = parse_line(str(body.get("line", ""))) if isinstance(body, dict) else None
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
