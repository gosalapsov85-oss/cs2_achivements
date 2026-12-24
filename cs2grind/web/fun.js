// Развлечения: аукцион и колесо. Состояние общее с экраном в игре и OBS, хранит его сервер.
import { api, burst, confirmButton, el, fail, fill, num, sound, toast } from "./ui.js";
import { pct } from "./casino.js";
import { choice, hotkey, number, range, save, toggle } from "./settings.js";
import { clockText, drawWheel, lotColor, makeDisc, playWheel, verdict } from "./wheel.js";

const MODES = { classic: "Обычное", knockout: "На выбывание", race: "До нескольких побед", bracket: "Турнирная сетка" };
const ABOUT = {
  classic: "Одна прокрутка, один победитель.",
  knockout: "Каждый раз один лот вылетает, побеждает последний. Чем больше сумма, тем реже лот выпадает: шанс победить такой же, как на обычном колесе.",
  bracket: "Лоты разбиваются на пары, проигравший вылетает. Играют до 16 лотов с самыми большими суммами. Кому не хватило пары, проходит дальше.",
  race: "Лот набирает победы. Кто первым наберёт нужное число, тот и выиграл.",
};
const LISTS = {
  "Карты": ["Mirage", "Inferno", "Dust II", "Nuke", "Ancient", "Anubis", "Overpass", "Train", "Vertigo"],
  "Оружие на раунд": ["AK-47 / M4", "AWP", "SSG 08", "Desert Eagle", "Пулемёт", "Дробовик", "MP9 / MAC-10", "P90", "Только стартовый пистолет", "Только нож и гранаты"],
  "Челленджи": ["Раунд без прыжков", "Раунд без звука", "Без прицела на карте", "Раш B без остановки", "Молчим до конца раунда", "Покупает последний по урону",
    "Только хедшоты", "Флешка перед каждым выходом", "Нож в руках до первого контакта", "Отдать девайс тиммейту"],
};

let page = null; // открытая страница: { update }
export const funEvent = (event) => page?.event(event);

export async function funView(root) {
  let data = await api("/api/fun"), offset = data.now - Date.now() / 1000, playing = null, shownSpin = null, closed = false;
  const clock = () => Date.now() / 1000 + offset;
  const canvas = el("canvas", { className: "wheel-canvas" }), name = el("strong"), note = el("span");
  const said = el("div", { className: "wheel-said", role: "status" }, note, name);
  const time = el("b", { className: "auction-time" }), rows = el("div", { className: "lots" }), total = el("span", { className: "muted" });
  const go = el("button", { type: "button", className: "primary big" }, "Крутить");
  const halt = el("button", { type: "button", hidden: true }, "Остановить серию");
  const run = el("button", { type: "button", className: "primary" });
  const modes = el("div", { className: "chips", role: "group", "aria-label": "Режим колеса" }), about = el("p", { className: "muted" });
  const log = el("div"), tree = el("div", { className: "bracket" });

  const act = async (url, method = "POST", body) => {
    try { take(await api(url, method, body)); return true; } catch (error) { fail(error); return false; }
  };
  const live = (spin) => spin && clock() < spin.started + spin.seconds;

  function take(next, force = false) {
    if (closed) return;
    data = next;
    offset = next.now - Date.now() / 1000;
    if (live(data.spin)) { play(data.spin); drawTime(); return; } // исход не выдаём, пока крутится
    if (!playing) draw(force);
  }

  async function play(spin) {
    if (shownSpin === spin.id) return;
    shownSpin = spin.id;
    playing?.stop();
    go.disabled = true;
    halt.hidden = !data.auto;
    said.className = "wheel-said";
    note.textContent = spin.stage || MODES[spin.mode];
    sound.spin();
    const mine = playing = playWheel(canvas, spin, clock, data.settings.skin, (sector) => { name.textContent = sector.name; });
    const seen = await mine.done;
    if (playing !== mine || closed || !canvas.isConnected) return;
    playing = null;
    const result = verdict(spin), box = canvas.getBoundingClientRect(), x = box.left + box.width / 2, y = box.top + box.height / 2;
    said.className = `wheel-said ${result.big ? "champion" : spin.result}`;
    name.textContent = result.title; note.textContent = result.note;
    if (seen) {
      sound.land();
      if (result.big) { sound.jackpot(); for (const dx of [-0.3, 0, 0.3]) burst(x + dx * box.width, y, ["#ffcf3f", "#ffffff", "#5b7bff", "#f4484f"], 110, 18); }
      else if (spin.result === "out") sound.lose(); else sound.win();
    }
    // Новый список рисуем, а диск с ответом оставляем до следующего действия.
    try { data = await api("/api/fun"); if (!live(data.spin)) draw(true, true); else play(data.spin); } catch (error) { fail(error); }
  }

  function drawTime() {
    const left = data.timer.running ? data.timer.until - clock() : data.timer.left;
    time.textContent = clockText(left);
    time.classList.toggle("hurry", data.timer.running && left < 30);
    run.textContent = data.timer.running ? "Пауза" : "Старт";
  }
  const ticking = setInterval(() => { if (!root.isConnected) { closed = true; clearInterval(ticking); if (page === self) page = null; } else drawTime(); }, 250);

  function lotRow(lot, place) {
    const title = el("input", { value: lot.name, maxLength: 60, "aria-label": "Название лота" });
    title.onchange = () => act(`/api/fun/lots/${lot.id}`, "PATCH", { name: title.value });
    const sum = el("input", { type: "number", min: 0, step: "any", value: lot.sum, "aria-label": `Сумма: ${lot.name}` });
    sum.onchange = () => act(`/api/fun/lots/${lot.id}`, "PATCH", { sum: sum.valueAsNumber });
    const plus = el("input", { inputMode: "decimal", placeholder: "+", "aria-label": `Добавить к ${lot.name}` });
    plus.onchange = () => { const add = Number(plus.value.replace(",", ".")); plus.value = ""; if (add) act(`/api/fun/lots/${lot.id}`, "PATCH", { add }); };
    return el("div", { className: `lot${lot.out ? " out" : ""}`, c: lotColor(lot.id, data.settings.skin) },
      el("b", { className: "lot-place" }, lot.out ? "×" : place), title, sum, plus,
      el("span", { className: "lot-chance" }, lot.out ? "выбыл" : data.settings.mode === "bracket" ? "" : data.settings.mode === "race" && lot.wins ? `${lot.wins} из ${data.settings.race_goal}` : pct(Math.round(lot.chance * 1000) / 10)),
      lot.out ? el("button", { type: "button", className: "quiet small", onclick: () => act(`/api/fun/lots/${lot.id}`, "PATCH", { out: false }) }, "Вернуть")
        : el("button", { type: "button", className: "quiet small", "aria-label": `Убрать ${lot.name}`, onclick: () => act(`/api/fun/lots/${lot.id}`, "DELETE") }, "Убрать"));
  }

  function draw(force = false, keepDisc = false) {
    const { settings } = data, sorted = [...data.lots].sort((a, b) => a.out - b.out || b.sum - a.sum || a.id - b.id);
    if (force || document.activeElement?.placeholder === "+" || !rows.contains(document.activeElement)) {
      fill(rows, sorted.length ? sorted.map((lot, i) => lotRow(lot, i + 1))
        : el("p", { className: "muted" }, "Лотов пока нет. Впишите первый или возьмите готовый список ниже."));
    }
    total.textContent = data.lots.length ? `Лотов: ${data.lots.length}, всего ${num(data.total)}` : "";
    const goals = [...new Set([2, 3, settings.race_goal])].sort((a, b) => a - b);
    const options = [["classic", MODES.classic], ["knockout", MODES.knockout], ...goals.map((n) => ["race", `До ${n} побед`, n]), ["bracket", MODES.bracket]];
    fill(modes, options.map(([id, label, goal]) => el("button", { type: "button", "aria-pressed": String(settings.mode === id && (!goal || goal === settings.race_goal)), onclick: async () => {
      try { if (goal) await save("fun.race_goal", goal); await api("/api/settings", "POST", { path: "fun.mode", value: id }); take(await api("/api/fun")); } catch (error) { fail(error); }
    } }, label)));
    fill(tree, settings.mode === "bracket" && data.bracket && data.bracket.map((stage) => el("section", {}, el("h3", {}, stage.title), el("div", { className: "bracket-pairs" }, stage.pairs.map((pair) => {
      const side = (key) => el("span", { className: pair.win === key ? "won" : pair.win ? "lost" : "" }, pair[key] || "без пары");
      return el("div", { className: "bracket-pair" }, side("a"), side("b"));
    })))));
    about.textContent = ABOUT[settings.mode];
    go.disabled = data.lots.length < 2;
    halt.hidden = !data.auto;
    if (!keepDisc) {
      drawWheel(canvas, makeDisc(data.sectors.length ? data.sectors : [{ id: 1, name: "", share: 1 }], settings.skin), data.spin?.roll || 0);
      if (!data.auto) {
        said.className = `wheel-said ${data.winner ? "champion" : ""}`;
        note.textContent = data.winner ? "Прошлый победитель" : ""; name.textContent = data.winner || (data.lots.length < 2 ? "Нужно два лота" : "Готово к прокрутке");
      }
    }
    fill(log, data.log.length ? [el("h2", {}, "Победители"), el("ol", { className: "history" }, data.log.slice(0, 8).map((item) =>
      el("li", {}, el("time", {}, new Date(item.ts * 1000).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })), el("span", {}, item.name))))] : null);
    drawTime();
  }

  go.onclick = () => act("/api/fun/spin");
  halt.onclick = () => act("/api/fun/halt");
  run.onclick = () => act("/api/fun/timer", "POST", { action: data.timer.running ? "pause" : "start" });
  const shift = (seconds) => () => act("/api/fun/timer", "POST", { action: "add", seconds });

  const newName = el("input", { maxLength: 60, required: true, placeholder: "Лот или ник" }), newSum = el("input", { type: "number", min: 0, step: "any", placeholder: "0" });
  const form = el("form", { className: "lot-add", onsubmit: async (event) => {
    event.preventDefault();
    if (await act("/api/fun/lots", "POST", { lots: [{ name: newName.value, sum: newSum.valueAsNumber || 0 }] })) { newName.value = newSum.value = ""; newName.focus(); }
  } }, el("label", {}, "Лот", newName), el("label", {}, "Сумма", newSum), el("button", { className: "primary" }, "Добавить"));

  const paste = el("textarea", { placeholder: "Каждый лот с новой строки, сумма в конце:\nMinecraft 500\nDark Souls 1200", "aria-label": "Список лотов" });
  const parseLine = (line) => { const m = line.trim().match(/^(.*\S)\s+(\d+(?:[.,]\d)?)$/); return m ? { name: m[1].slice(0, 60), sum: Number(m[2].replace(",", ".")) } : { name: line.trim().slice(0, 60), sum: 0 }; };
  const bulk = el("details", {}, el("summary", {}, "Вставить списком"), paste, el("button", { type: "button", onclick: async () => {
    const lots = paste.value.split("\n").filter((line) => line.trim()).map(parseLine);
    if (await act("/api/fun/lots", "POST", { lots })) paste.value = "";
  } }, "Добавить список"));
  const ready = el("div", { className: "chips" }, Object.entries(LISTS).map(([title, names]) => confirmButton(title, "Заменить лоты?", () => act("/api/fun/lots", "POST", { replace: true, lots: names.map((n) => ({ name: n, sum: 1 })) }))));

  const address = `${location.origin}/stage?mute=1`;
  const link = el("input", { value: address, readOnly: true, "aria-label": "Адрес для OBS", onfocus: () => link.select() });
  const settings = el("div", { className: "columns fun-settings" },
    el("section", { className: "panel" }, el("h2", {}, "Колесо"), number("Крутить от, секунд", "fun.spin_from", { min: 1, max: 300 }), number("Крутить до, секунд", "fun.spin_to", { min: 1, max: 300 }),
      toggle("Шансы у всех равные", "fun.equal"), toggle("Следующий круг сам", "fun.auto_next"), number("Пауза между кругами, секунд", "fun.pause", { max: 60 }),
      number("Сколько побед нужно", "fun.race_goal", { min: 1, max: 50 }), toggle("Убирать победителя из колеса", "fun.remove_winner"),
      choice("Раскраска", "fun.skin", { rarity: "Цвета редкостей", theme: "Как интерфейс", neon: "Неон" })),
    el("section", { className: "panel" }, el("h2", {}, "Таймер"), number("Длина, минут", "fun.timer_minutes", { min: 1, max: 1440 }),
      number("Если лидер сменился за, секунд", "fun.extend_below", { max: 3600 }), number("Добавить секунд", "fun.extend_seconds", { max: 3600 }), toggle("Крутить, когда время вышло", "fun.spin_on_end")),
    el("section", { className: "panel" }, el("h2", {}, "Поверх игры"), hotkey("Крутить колесо", "wheel"),
      choice("Где колесо", "fun.place", { "top-right": "Справа сверху", "top-left": "Слева сверху", right: "Справа", left: "Слева", center: "По центру", "bottom-right": "Справа снизу", "bottom-left": "Слева снизу", custom: "Своё, перетащить по F7" }),
      choice("Как выглядит", "fun.shape", { full: "Полное колесо", half: "Верхняя половина", strip: "Лента" }), number("Размер колеса, %", "fun.size", { min: 15, max: 100 }), range("Прозрачность", "fun.opacity", 20, 100),
      toggle("Подпись с именем", "fun.names"), number("Сколько секунд показывать итог", "fun.linger", { min: 1, max: 30 }),
      toggle("Держать на экране аукцион", "fun.panel"), choice("Где аукцион", "fun.panel_place", { left: "Слева", right: "Справа", custom: "Своё, перетащить по F7" }), number("Сколько лотов видно", "fun.panel_lots", { min: 1, max: 15 })),
    el("section", { className: "panel" }, el("h2", {}, "OBS"), el("p", { className: "muted" }, "Источник «Браузер», 1920 на 1080. Фон прозрачный, звука нет: он идёт из игры."), link,
      el("div", { className: "controls left" }, el("button", { type: "button", onclick: async () => {
        try { await navigator.clipboard.writeText(address); toast("Адрес скопирован"); } catch { link.select(); document.execCommand("copy"); toast("Адрес скопирован"); }
      } }, "Скопировать адрес"))));

  fill(root, el("h1", {}, "Развлечения"),
    el("div", { className: "fun-board" },
      el("section", {}, el("div", { className: "auction-head" }, time, el("div", { className: "chips" }, run, el("button", { type: "button", onclick: shift(60) }, "+1 мин"), el("button", { type: "button", onclick: shift(-60) }, "−1 мин"),
        el("button", { type: "button", className: "quiet", onclick: () => act("/api/fun/timer", "POST", { action: "reset" }) }, "Сбросить"))),
        form, rows, total,
        el("div", { className: "fun-lists" }, el("h2", {}, "Готовые списки"), ready, bulk,
          confirmButton("Убрать все лоты", "Точно убрать?", () => act("/api/fun/clear"), "quiet"))),
      el("section", { className: "wheel-side" }, modes, about, canvas, said,
        el("div", { className: "controls" }, go, halt, el("button", { type: "button", className: "quiet", onclick: () => act("/api/fun/restore") }, "Вернуть всех")), log)),
    tree, settings);

  const self = page = { event: async (event) => {
    if (event.type === "fun_spin") { offset = event.now - Date.now() / 1000; data = { ...data, spin: event.spin }; play(event.spin); return; }
    if (event.type === "fun_time") { toast("Время вышло", { label: "Аукцион", art: "time-bomb" }); sound.time(); return; }
    try { const next = await api("/api/fun"); if (playing) { data = next; halt.hidden = !next.auto; } else take(next); } catch { /* сервер перезапускается */ }
  } };
  if (live(data.spin)) play(data.spin); else { shownSpin = data.spin?.id; draw(true); }
}
