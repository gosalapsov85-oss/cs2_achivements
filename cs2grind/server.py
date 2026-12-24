"""Локальный HTTP-сервер: приём GSI, API и веб-профиль."""
from __future__ import annotations

import hmac
import json
import logging
import mimetypes
import queue
import socket
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, Response, abort, jsonify, request, send_from_directory
from werkzeug.serving import WSGIRequestHandler, make_server

from .bets import Bets
from .chance import DEMO, MatchChance
from .casino import Casino, CasinoError
from .config import Config
from .debug import SCENARIOS, STYLES, preview
from .engine import Engine
from .fun import Fun, FunError
from .logparser import parse_line
from . import __version__
from .events import WEAPONS
from .look import FONTS, MAX_SAVED, PRESETS, SCHEMA, SECTIONS, LookError, check, full, preset
from .missions import METRICS, SCOPES
from .settings import EDITABLE, SettingError, validate
from .preview import NoPreview, Previewer
from .profile import ProfileError
from .scene import MAX_IMAGE, Scene, SceneError
from .servers import ServerError, Servers
from .sounds import Library, SoundError, collection
from .storage import NotEnoughCredits, Store

# В реестре Windows .js бывает записан как text/plain, и браузер отказался бы его выполнять.
for _type, _ext in (("text/javascript", ".js"), ("text/css", ".css"), ("font/ttf", ".ttf")):
    mimetypes.add_type(_type, _ext)

WEB = Path(__file__).parent / "web"
SOUNDS = Path(__file__).parents[1] / "sounds"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def image_type(raw: bytes) -> str | None:
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def create_app(engine: Engine, store: Store, config: Config, debug: bool = False, local_only: bool = True,
               previewer: Previewer | None = None, data_dir: Path | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.json.sort_keys = False  # порядок вариантов в меню задан в коде, а не алфавитом
    casino, daily = Casino(config, store), engine.rules.daily
    fun = Fun(config, store, engine.bus.publish)
    bets = Bets(config, store, engine.bus.publish, engine.match, engine.rules.paused)
    servers = Servers(store, engine.bus.publish)
    chance = MatchChance(config, engine.bus.publish)
    scene = Scene(store, engine.bus.publish, bets.panel, data_dir / "images" if data_dir else None)
    engine.listeners += [bets.on_fact, chance.on_fact, scene.on_fact]
    engine.watchers += [chance.look, lambda match: scene.look(match, engine.tracker.alive())]
    library = app.config["SOUNDS"] = Library(SOUNDS, store, data_dir / "sounds" if data_dir else None)
    app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024  # сцена вместе с картинками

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

    @app.get("/stage")
    def stage():
        """Экран для игры и OBS: апгрейд по клавише, колесо и аукцион на прозрачном фоне."""
        return send_from_directory(WEB, "stage.html")

    @app.get("/static/<path:name>")
    def static_files(name: str):
        return send_from_directory(WEB, name)

    @app.get("/api/state")
    def state():
        return jsonify({**engine.snapshot(), "debug": debug, "version": __version__})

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
            "log": {"path": config.section("log")["path"]}, "home": str(data_dir or ""),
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
            keys, value = validate(path, value, config.section("hotkeys"))
            if keys[0] == "sounds" and keys[2] == "file" and not library.knows(value):
                raise SettingError("Такого звука нет")
        config.set(keys, value)
        engine.submit("publish", {"type": "config"})
        return jsonify(settings_view())

    @app.errorhandler(SettingError)
    @app.errorhandler(CasinoError)
    @app.errorhandler(LookError)
    @app.errorhandler(FunError)
    @app.errorhandler(SceneError)
    @app.errorhandler(SoundError)
    @app.errorhandler(ServerError)
    @app.errorhandler(ProfileError)
    def bad_value(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(NotEnoughCredits)
    def no_credits(_error):
        return jsonify(error="Не хватает кредитов"), 402

    # ---------- профиль ----------
    @app.get("/api/profile")
    def profile_view():
        return jsonify(engine.rules.profile.view(min(max(request.args.get("limit", 20, type=int), 1), 500)))

    @app.post("/api/profile/ranked")
    def profile_ranked():
        engine.rules.profile.set_ranked(str(body().get("mode")))
        engine.submit("publish", {"type": "config"})
        return profile_view()

    @app.patch("/api/profile/matches/<int:match_id>")
    def profile_move(match_id: int):
        engine.rules.profile.move(match_id, str(body().get("mode")))
        return profile_view()

    @app.delete("/api/profile/matches/<int:match_id>")
    def profile_remove(match_id: int):
        engine.rules.profile.remove(match_id)
        return profile_view()

    # ---------- звуки ----------
    @app.get("/api/sounds")
    def sounds_view():
        return jsonify(library.view())

    @app.get("/sounds/<name>.wav")
    def sound_file(name: str):
        path = library.path(name)
        if not path or not path.exists():
            abort(404)
        return send_from_directory(path.parent.resolve(), path.name, mimetype="audio/wav")

    @app.post("/api/sounds/set")
    def sounds_set():
        config.update("sounds", **collection(str(body().get("id"))))
        engine.submit("publish", {"type": "config"})
        return jsonify(settings_view())

    @app.post("/api/sounds/own")
    def sounds_add():
        key = library.add(request.args.get("name", ""), request.get_data())
        return jsonify({**library.view(), "added": key})

    @app.delete("/api/sounds/own/<key>")
    def sounds_remove(key: str):
        library.remove(key)
        return jsonify(library.view())

    # ---------- внешний вид ----------
    def look_view() -> dict:
        return {
            "look": config.section("look"), "sections": SECTIONS, "fonts": FONTS,
            "schema": {name: [{"title": title, "fields": fields} for title, fields in groups] for name, groups in SCHEMA.items()},
            "presets": [{"id": key, "name": name, "note": note, "look": preset(key)} for key, (name, note, _) in PRESETS.items()],
            "saved": [{"name": item["name"], "look": full(item["look"])} for item in config.section("looks")],
        }

    def look_changed():
        engine.submit("publish", {"type": "config"})
        return jsonify(look_view())

    @app.get("/api/look")
    def look():
        return jsonify(look_view())

    @app.post("/api/look")
    def look_set():
        data = body()
        section, key = str(data.get("section")), data.get("key")
        value = check(section, key, data.get("value"))
        config.set(["look", section, key], value)
        return look_changed()

    @app.post("/api/look/apply")
    def look_apply():
        """Интерфейс целиком или только его часть: панель от одного, карточки от другого."""
        data = body()
        if "preset" in data:
            source = preset(str(data["preset"]))
        else:
            source = full(data.get("look"), strict=True)
        parts = [p for p in data.get("parts") or SECTIONS if p in SECTIONS]
        config.update("look", **{part: source[part] for part in parts})
        return look_changed()

    @app.post("/api/look/saved")
    def look_save():
        name = str(body().get("name", "")).strip()
        if not 1 <= len(name) <= 40:
            raise LookError("Название: от 1 до 40 символов")
        saved = [item for item in config.section("looks") if item["name"] != name]
        if len(saved) >= MAX_SAVED:
            raise LookError(f"Можно хранить не больше {MAX_SAVED} интерфейсов")
        config.set(["looks"], [*saved, {"name": name, "look": config.section("look")}])
        return look_changed()

    @app.delete("/api/look/saved/<path:name>")
    def look_delete(name: str):
        config.set(["looks"], [item for item in config.section("looks") if item["name"] != name])
        return look_changed()

    @app.post("/api/look/render")
    def look_render():
        """Картинку рисует тот же код, что и в игре, поэтому образец не расходится с оверлеем."""
        data = body()
        if not previewer:
            abort(503)
        try:
            png = previewer.render({
                "kind": "card" if data.get("kind") == "card" else "hud",
                "look": full(data["look"]) if "look" in data else config.section("look"),
                "style": data.get("style") if data.get("style") in STYLES else "legendary",
                "age": min(20.0, max(0.0, float(data.get("age", 9)))), "credit": bool(data.get("credit")),
            })
        except (NoPreview, TypeError, ValueError):
            abort(503)
        return Response(png, mimetype="image/png")

    @app.post("/api/look/demo")
    def look_demo():
        """Показать на настоящем оверлее, прогресс не меняется."""
        style = body().get("style")
        engine.submit("publish", {**preview(style if style in STYLES else "legendary"), "reward": 2500, "demo": True})
        engine.submit("publish", {"type": "credit", "amount": 40, "reason": "Проба", "balance": store.stat("balance"),
                                  "demo": True})
        return jsonify(ok=True)

    # ---------- своя картинка C4: лежит только на этом компьютере, в data/ ----------
    @app.get("/api/art/c4")
    def art():
        if data_dir and (data_dir / "c4.png").exists():
            return send_from_directory(data_dir.resolve(), "c4.png", mimetype=image_type((data_dir / "c4.png").read_bytes()))
        return send_from_directory(WEB, "c4.svg")

    @app.put("/api/art/c4")
    def art_save():
        raw = request.get_data()
        if not data_dir or not image_type(raw) or len(raw) > MAX_IMAGE:
            return jsonify(error="Нужна картинка PNG, JPEG или WebP до 8 МБ"), 400
        (data_dir / "c4.png").write_bytes(raw)
        return jsonify(ok=True)

    @app.delete("/api/art/c4")
    def art_delete():
        if data_dir:
            (data_dir / "c4.png").unlink(missing_ok=True)
        return jsonify(ok=True)

    # ---------- кейсы ----------
    @app.get("/api/casino")
    def casino_view():
        return jsonify(casino.view())

    @app.post("/api/casino/open")
    def casino_open():
        data = body()
        return jsonify(casino.open(data.get("id"), data.get("count", 1)))

    @app.get("/api/daily")
    def daily_view():
        return jsonify(daily.view())

    @app.post("/api/daily/spin")
    def daily_spin():
        return jsonify(spin=daily.spin(), now=time.time())

    @app.post("/api/daily/boost")
    def daily_boost():
        daily.boost()
        return jsonify(daily.view())

    @app.post("/api/daily/open")
    def daily_open():
        return jsonify(casino.open_free(str(body().get("name")), daily.use_free))

    @app.post("/api/casino/upgrade")
    def casino_upgrade():
        data = body()
        return jsonify(casino.upgrade(data.get("stake"), data.get("target"), data.get("item")))

    quick: dict = {"last": None}

    def quick_upgrade() -> dict:
        spin = quick["last"] = casino.quick_upgrade()
        engine.bus.publish({"type": "quick", "spin": spin, "now": time.time()})

        def done():
            if spin["won"]:
                engine.bus.publish({"type": "credit", "amount": spin["win"], "reason": "Апгрейд удался",
                                    "balance": spin["balance"]})
            engine.bus.publish({"type": "state"})
        timer = threading.Timer(spin["seconds"] + 0.1, done)
        timer.daemon = True
        timer.start()
        return spin

    def quick_key() -> None:
        try:
            quick_upgrade()
        except NotEnoughCredits:
            engine.bus.publish({"type": "notice", "title": "Не хватает кредитов", "label": "Апгрейд", "icon": "two-coins"})
        except CasinoError as error:
            engine.bus.publish({"type": "notice", "title": str(error), "label": "Апгрейд", "icon": "two-coins"})

    app.config["ACTIONS"] = {"upgrade": quick_key, "wheel": fun.try_spin, "bet": bets.place_by_key,  # для горячих клавиш
                             "ally_down": lambda: scene.alive("us", -1), "enemy_down": lambda: scene.alive("them", -1),
                             "counter": scene.count_key, "next_scene": scene.next_scene, "connect": servers.connect}
    app.config["VIEWS"] = {"fun": fun.view, "scene": scene}

    @app.post("/api/casino/quick")
    def casino_quick():
        quick_upgrade()
        return jsonify(ok=True)  # исход виден только на экране

    # ---------- ставка на раунд ----------
    @app.get("/api/bets")
    def bets_view():
        return jsonify({**bets.view(), "chance": chance.view()})

    @app.post("/api/bets")
    def bets_place():
        bets.place(body().get("stake"))
        return bets_view()

    @app.post("/api/chance/demo")
    def chance_demo():
        engine.submit("publish", {"type": "chance", "view": DEMO, "demo": True})
        return jsonify(ok=True)

    # ---------- аукцион и колесо ----------
    @app.get("/api/stage")
    def stage_state():
        return jsonify(fun=fun.view(), quick=quick["last"], now=time.time())

    @app.get("/api/fun")
    def fun_view():
        return jsonify(fun.view())

    @app.post("/api/fun/lots")
    def fun_add():
        data = body()
        return jsonify(fun.add(data.get("lots"), bool(data.get("replace"))))

    @app.patch("/api/fun/lots/<int:lot_id>")
    def fun_edit(lot_id: int):
        return jsonify(fun.edit(lot_id, body()))

    @app.delete("/api/fun/lots/<int:lot_id>")
    def fun_remove(lot_id: int):
        return jsonify(fun.remove(lot_id))

    @app.post("/api/fun/timer")
    def fun_timer():
        data = body()
        return jsonify(fun.timer(str(data.get("action")), data.get("seconds", 0)))

    @app.post("/api/fun/<action>")
    def fun_action(action: str):
        actions = {"spin": fun.spin, "halt": fun.halt, "restore": fun.restore, "clear": fun.clear}
        if action not in actions:
            abort(404)
        return jsonify(actions[action]())

    # ---------- мастерская экрана ----------
    def scene_view():
        return jsonify({**scene.view(sample=True), **scene.schema()})

    @app.get("/api/scene")
    def scene_get():
        return scene_view()

    @app.get("/api/scene/live")
    def scene_live():
        return jsonify({**scene.view(), "now": time.time()})

    @app.post("/api/scene/blocks")
    def scene_add():
        added = scene.add(body().get("type"))
        return jsonify({**scene.view(sample=True), **scene.schema(), "added": added})

    @app.patch("/api/scene/blocks/<int:block_id>")
    def scene_edit(block_id: int):
        scene.edit(block_id, body())
        return scene_view()

    @app.delete("/api/scene/blocks/<int:block_id>")
    def scene_remove(block_id: int):
        scene.remove(block_id)
        return scene_view()

    @app.post("/api/scene/blocks/<int:block_id>/act")
    def scene_act(block_id: int):
        data = body()
        if data.get("action") == "copy":
            added = scene.copy(block_id)
            return jsonify({**scene.view(sample=True), **scene.schema(), "added": added})
        scene.act(block_id, str(data.get("action")), data.get("value", 1))
        return scene_view()

    @app.get("/api/scene/blocks/<int:block_id>.png")
    def scene_png(block_id: int):
        """Тот же код, что рисует блок поверх игры."""
        block = next((b for b in scene.view(sample=True)["blocks"] if b["id"] == block_id), None)
        if not block:
            abort(404)
        if not previewer:
            abort(503)
        try:
            return Response(previewer.render({"kind": "block", "block": block}), mimetype="image/png")
        except NoPreview:
            abort(503)

    @app.post("/api/scene/<action>")
    def scene_action(action: str):
        data = body()
        if action == "on":
            scene.switch(bool(data.get("value")))
        elif action == "alive":
            scene.alive("us" if data.get("side") == "us" else "them", 1 if data.get("step") == 1 else -1)
        elif action in ("preset", "save", "load", "forget"):
            {"preset": scene.preset, "save": scene.save_as, "load": scene.load, "forget": scene.forget}[action](data.get("name"))
        elif action == "import":
            scene.import_file(data)
        else:
            abort(404)
        return scene_view()

    @app.get("/api/scene/export")
    def scene_export():
        response = jsonify(scene.export())
        response.headers["Content-Disposition"] = 'attachment; filename="cs2-scene.json"'
        return response

    @app.put("/api/scene/image")
    def scene_image_save():
        return jsonify(file=scene.save_image(request.get_data()))

    @app.get("/api/scene/image/<name>")
    def scene_image(name: str):
        path = scene.image_path(name)
        if not path:
            abort(404)
        return send_from_directory(path.parent.resolve(), path.name)

    @app.get("/api/mines")
    def mines():
        return jsonify(casino.mines_view())

    @app.post("/api/mines/start")
    def mines_start():
        data = body()
        return jsonify(casino.mines_start(data.get("stake"), data.get("bombs")))

    @app.post("/api/mines/press")
    def mines_press():
        return jsonify(casino.mines_press(body().get("cell")))

    @app.post("/api/mines/cash")
    def mines_cash():
        return jsonify(casino.mines_cash())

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

    # ---------- прокачка оружия и карточки ----------
    @app.get("/api/arsenal")
    def arsenal():
        return jsonify(engine.rules.forge.view())

    # ---------- серверы ----------
    @app.get("/api/servers")
    def servers_view():
        return jsonify(servers.view())

    @app.post("/api/servers/connect")
    def servers_connect():
        data = body()
        return jsonify(servers.connect(data.get("address") or "", data.get("launch") is True))

    @app.delete("/api/servers/recent")
    def servers_forget():
        servers.forget()
        return jsonify(servers.view())

    @app.post("/api/servers/sites")
    def servers_add():
        servers.add_site(body().get("name"), body().get("url"))
        return jsonify(servers.view())

    @app.delete("/api/servers/sites/<int:number>")
    def servers_remove(number: int):
        servers.remove_site(number)
        return jsonify(servers.view())

    # ---------- кристаллы ----------
    @app.post("/api/crystals")
    def crystals():
        count, rate = body().get("count"), config.section("crystals")["rate"]
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 1_000_000:
            return jsonify(error="Нужно целое число кристаллов"), 400
        with store.transaction():
            store.spend(count * rate, f"Обмен на кристаллы: {count}", "exchange")
            have = store.add_stat("crystals", count)
        engine.submit("publish", {"type": "credit", "amount": -count * rate, "reason": "Обмен на кристаллы", "balance": store.stat("balance")})
        return jsonify(crystals=have, balance=store.stat("balance"))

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

    @app.post("/api/session/new")
    def session_new():
        engine.submit("new_session")
        return jsonify(ok=True)

    @app.post("/api/unban")
    def unban():
        engine.submit("unban")
        return jsonify(ok=True)

    @app.post("/api/reset")
    def reset():
        if body().get("confirm") != "RESET":
            return jsonify(error='Нужно тело {"confirm": "RESET"}'), 400
        engine.submit("reset")
        return jsonify(ok=True)

    if debug:
        @app.post("/api/debug/ban")
        def debug_ban():
            engine.submit("ban")
            return jsonify(ok=True)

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
