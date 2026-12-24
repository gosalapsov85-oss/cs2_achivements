import { api, confirmButton, el, fail, fill, icon, iconPicker, num, reduced, sound, toast } from "./ui.js";
import { casesView, casino, initCasino } from "./casino.js";
import { funEvent, funView } from "./fun.js";
import { dailyView } from "./daily.js";
import { betsEvent, betsView } from "./bets.js";
import { lookView, reloadLook } from "./look.js";
import { minesView } from "./mines.js";
import { screenEvent, screenView } from "./screen.js";
import { upgradeView } from "./upgrade.js";
import { missionsView, reloadSettings, settings, settingsView } from "./settings.js";

const $ = (id) => document.getElementById(id);
const view = $("view");
const params = new URLSearchParams(location.search);
const obs = params.has("obs");
const inGame = params.has("menu"); // окно поверх игры: карточки там рисует сам оверлей
if (inGame) { // меню поверх CS2: фон прозрачный, сквозь него видно игру
  const leave = () => { document.title = "cs2grind:leave"; setTimeout(() => { document.title = "CS2 Grind"; }, 50); };
  $("leave").hidden = false;
  $("leave").onclick = leave;
  addEventListener("keydown", (event) => { if (event.key === "Escape" && !document.querySelector(".bigwin")) leave(); });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") refresh(); });
}
if (obs) document.body.classList.add("obs");
const STYLE = { bronze: "Бронза", silver: "Серебро", gold: "Золото", platinum: "Платина", diamond: "Алмаз",
  common: "Обычное", rare: "Редкое", epic: "Эпическое", legendary: "Легендарное", mythic: "Мифическое" };
const TIERS = ["bronze", "silver", "gold", "platinum", "diamond"];
const SHOP_ICONS = ["shopping-bag", "gamepad", "headphones", "full-pizza", "beer-stein", "coffee-cup", "t-shirt", "ticket", "bed", "cut-diamond", "pistol-gun", "bowie-knife"];

const app = {
  state: await api("/api/state"),
  refresh,
  bigWin: () => settings.casino.big_win,
  setBalance(value) {
    const node = $("balance"), from = app.state.balance;
    app.state.balance = value;
    if (reduced || from === value) { node.textContent = num(value); return; }
    const start = performance.now();
    const step = (now) => {
      const t = Math.min(1, (now - start) / 600);
      if (app.state.balance !== value) return;
      node.textContent = num(t < 1 ? Math.round(from + (value - from) * t) : value);
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  },
};
initCasino(app);
$("wallet-icon").append(icon("two-coins"));
$("balance").textContent = num(app.state.balance);
$("debug-tab").hidden = !app.state.debug;

// ---------- профиль ----------
let historyRows = [];
async function profileView(root) {
  historyRows = await api("/api/history?limit=30");
  drawProfile(root);
}
function historyItem(h) {
  const date = new Date(h.ts * 1000);
  const label = date.toDateString() === new Date().toDateString()
    ? date.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" }) : date.toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" });
  return el("li", { className: h.amount < 0 ? "minus" : "" }, el("time", {}, label), el("span", {}, h.reason), el("b", {}, `${h.amount < 0 ? "−" : "+"}${num(Math.abs(h.amount))}`));
}
function drawProfile(root) {
  const s = app.state, side = s.sides || {}, kd = (x) => ((x.kills || 0) / Math.max(x.deaths || 0, 1)).toFixed(2);
  const status = [[s.status.gsi, "GSI на связи", "GSI: нет данных"], [s.status.log, "console.log найден", "console.log не найден"],
    [s.status.killfeed, "Киллфид из лога", "Киллфид по GSI"]];
  const mode = { match: "Полные награды", deathmatch: "DM: только за убийства", workshop: `Мастерская: ${num(settings.economy.side_modes.workshop)} за убийство`, other: "Режим без наград", farm: "Карта для накрутки: не считаем" }[s.status.rewards];
  const table = [["Убийства", "kills"], ["Смерти", "deaths"], ["Хедшоты", "headshots"], ["Победы в матчах", "match_wins"], ["Победы в раундах", "round_wins"],
    ["Эйсы", "aces"], ["Клатчи", "clutches"], ["MVP", "mvps"], ["Дефьюзы", "defuses"], ["Лучший стрик", "best_streak"], ["Задания", "missions"], ["Заработано", "credits"]];
  const rare = s.rare.filter((r) => r.enabled), grind = s.grind.filter((g) => g.enabled);
  root.replaceChildren(
    el("div", { className: "hero" },
      el("div", {}, el("h1", {}, s.status.player || "Профиль"),
        el("ul", { className: "status" }, status.map(([on, yes, no]) => el("li", { className: on ? "on" : "" }, on ? yes : no)), mode && el("li", { className: "on" }, `${mode}, ${s.status.map.split("/").pop()}`))),
      el("dl", { className: "figures" }, [["K/D матчей", kd(s.session)], ["K/D в DM", kd(side.deathmatch || {})], side.workshop && ["K/D мастерской", kd(side.workshop)], ["Стрик", s.session.streak || 0], ["Побед подряд", s.stats.win_streak || 0]]
        .filter(Boolean).map(([k, v]) => el("div", {}, el("dd", {}, v), el("dt", {}, k))))),
    el("h2", {}, `Редкие достижения: ${rare.filter((r) => r.unlocked_at).length} из ${rare.length}`),
    el("div", { className: "inventory" }, rare.map((r) => el("article", { className: `item${r.unlocked_at ? " owned" : ""}`, c: `var(--${r.rarity})`, title: r.note || r.description },
      el("div", { className: "item-art" }, icon(r.icon)),
      el("div", { className: "item-text" }, el("small", {}, STYLE[r.rarity]), el("strong", {}, r.title), el("p", {}, r.description),
        el("span", {}, r.unlocked_at ? `Получено ${new Date(r.unlocked_at * 1000).toLocaleDateString("ru-RU")}` : `+${num(r.reward)}`))))),
    el("div", { className: "split" },
      el("div", {}, el("h2", {}, "Уровни"), el("div", { className: "ranks" }, grind.map((g) => el("div", { className: "rank", c: g.tier ? `var(--${TIERS[g.tier - 1]})` : "var(--muted)" },
        icon(g.icon),
        el("div", {}, el("div", { className: "rank-top" }, el("strong", {}, g.title), el("span", {}, `${g.unit}: ${num(g.value)} / ${num(g.target)}`)),
          el("div", { className: "steps" }, TIERS.map((tier, i) => {
            const fill = el("i");
            fill.style.width = `${i < g.tier ? 100 : i === g.tier ? g.progress * 100 : 0}%`;
            return el("div", { c: `var(--${tier})`, title: `${STYLE[tier]}: ${num(g.thresholds[i])}` }, fill);
          }))))))),
      el("div", {}, el("div", { className: "title-row" }, el("h2", {}, "Статистика"), confirmButton("Начать новую сессию", "Обнулить сессию?", () => api("/api/session/new", "POST").catch(fail), "quiet")), el("table", {}, el("thead", {}, el("tr", {}, el("th"), el("th", {}, "Матчи"), el("th", {}, "DM"), el("th", {}, "Всего"))),
        el("tbody", {}, table.map(([label, key]) => el("tr", {}, el("td", {}, label), el("td", {}, num(s.session[key] || 0)), el("td", {}, ["kills", "deaths", "headshots"].includes(key) ? num(side.deathmatch?.[key] || 0) : ""), el("td", {}, ["kills", "deaths"].includes(key) ? "" : num(s.stats[key] || 0)))))),
        el("h2", {}, "История"), historyRows.length ? el("ol", { className: "history" }, historyRows.map(historyItem))
          : el("p", { className: "muted" }, "Появится после первого убийства в матче."),
        historyRows.length && historyRows.length % 30 === 0 ? el("button", { onclick: async () => {
          historyRows.push(...await api(`/api/history?limit=30&before=${historyRows.at(-1).id}`));
          const scroll = scrollY; drawProfile(root); scrollTo(0, scroll);
        } }, "Показать ещё") : null)));
}

// ---------- магазин ----------
async function shopView(root) { drawShop(root, await api("/api/shop")); }
function drawShop(root, data) {
  const act = async (url, method, body) => { try { drawShop(root, await api(url, method, body)); return true; } catch (error) { fail(error); return false; } };
  const name = el("input", { maxLength: 60, required: true, placeholder: "Например, вечер без каток" });
  const price = el("input", { type: "number", min: 0.1, step: "any", required: true, placeholder: "5000" });
  const picker = iconPicker(SHOP_ICONS, SHOP_ICONS[0]);
  root.replaceChildren(el("h1", {}, "Магазин"),
    data.items.length ? el("div", { className: "goods" }, data.items.map((item) => {
      const lacks = item.price - app.state.balance;
      const progress = el("i"); progress.style.width = `${Math.min(100, app.state.balance / item.price * 100)}%`;
      const buy = confirmButton(`Купить за ${num(item.price)}`, "Точно купить?", async () => {
        if (await act(`/api/shop/${item.id}/buy`, "POST")) { sound.win(); toast(item.name, { label: "Куплено", art: item.icon }); refresh(); }
      }, "primary");
      return el("article", { className: "good" }, el("div", { className: "good-art" }, icon(item.icon)), el("strong", {}, item.name),
        lacks > 0 ? el("div", { className: "saving" }, el("div", { className: "bar" }, progress), el("small", {}, `Осталось накопить ${num(lacks)}`)) : buy,
        confirmButton("Убрать", "Точно убрать?", () => act(`/api/shop/${item.id}`, "DELETE"), "quiet small"));
    })) : el("p", { className: "muted lead" }, "Здесь пусто. Добавьте награду, на которую хотите копить."),
    el("div", { className: "split" },
      el("form", { className: "panel form", onsubmit: async (event) => {
        event.preventDefault();
        await act("/api/shop", "POST", { name: name.value, price: price.valueAsNumber, icon: picker.querySelector(":checked").value });
      } }, el("h2", {}, "Добавить товар"), el("div", { className: "fields" }, el("label", {}, "Название", name), el("label", {}, "Цена", price)), picker,
        el("div", {}, el("button", { className: "primary" }, "Добавить"))),
      el("div", {}, el("h2", {}, "Куплено"), data.purchases.length ? el("ol", { className: "history" }, data.purchases.map((p) =>
        el("li", { className: "minus" }, el("time", {}, new Date(p.ts * 1000).toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" })), el("span", {}, p.name), el("b", {}, `−${num(p.price)}`))))
        : el("p", { className: "muted" }, "Покупок пока нет."))));
}

// ---------- проверка без игры ----------
async function debugView(root) {
  const { scenarios, styles } = await api("/api/debug");
  const post = (url) => () => api(url, "POST").catch(fail);
  const line = el("input", { placeholder: "Вставьте строку из console.log", required: true, "aria-label": "Строка лога" }), out = el("output", { className: "muted" });
  root.replaceChildren(el("h1", {}, "Проверка без игры"), el("p", { className: "muted lead" }, "Прогресс этого режима хранится отдельно от настоящего."),
    el("section", { className: "panel" }, el("h2", {}, "События"), el("div", { className: "chips" },
      el("button", { className: "primary", onclick: post("/api/debug/credits") }, "+10 000 кредитов"), el("button", { onclick: post("/api/debug/mission") }, "Выдать задание"), el("button", { onclick: post("/api/debug/ban") }, "Накрутка: пауза"),
      scenarios.map((s) => el("button", { onclick: post(`/api/debug/${s.id}`) }, s.label)))),
    el("section", { className: "panel" }, el("h2", {}, "Карточки"), el("div", { className: "chips" }, styles.map((s) => el("button", { onclick: post(`/api/debug/preview/${s}`) }, STYLE[s])))),
    el("form", { className: "panel form", onsubmit: async (event) => {
      event.preventDefault();
      try { const r = await api("/api/debug/log-line", "POST", { line: line.value }); out.textContent = r.recognized ? `Распознано: ${r.event}` : "Не похоже на игровое событие."; } catch (error) { fail(error); }
    } }, el("h2", {}, "Строка лога"), line, el("div", {}, el("button", {}, "Разобрать")), out));
}

// ---------- пауза за накрутку ----------
let banTimer = null;
function drawBan() {
  clearTimeout(banTimer);
  const ban = app.state.ban, left = ban ? Math.round(ban.until - Date.now() / 1000) : 0, box = $("ban");
  if (left <= 0 && app.state.worn) { // выработанная карта: времени нет, нужен перезаход
    box.hidden = false; box.dataset.until = "";
    fill(box, icon("time-bomb"), el("div", {}, el("strong", {}, "Дальше не считаем"), el("span", {}, app.state.worn)),
      el("button", { type: "button", onclick: () => api("/api/unban", "POST").catch(fail) }, "Считать дальше"));
    return;
  }
  box.hidden = left <= 0;
  if (left <= 0) return;
  if (!box.firstChild || box.dataset.until !== String(ban.until)) {
    box.dataset.until = ban.until;
    fill(box, icon("time-bomb"), el("div", {}, el("strong", {}, "Начисления на паузе ", el("b", {})), el("span", {}, `${ban.reason}. Убийства, K/D и ачивки пока не считаются.`)),
      el("button", { type: "button", onclick: () => api("/api/unban", "POST").catch(fail) }, "Снять паузу"));
  }
  box.querySelector("b").textContent = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
  banTimer = setTimeout(drawBan, 1000);
}

// ---------- переходы и обновления ----------
const VIEWS = { profile: profileView, cases: casesView, upgrade: upgradeView, shop: shopView, debug: debugView,
  missions: (root) => missionsView(root, app.state), mines: minesView, bets: betsView, daily: dailyView, fun: funView, screen: screenView, look: lookView, settings: (root, sub) => settingsView(root, sub, app.state) };
let current = "";
async function route() {
  const [name, sub] = (location.hash.slice(1) || "profile").split("/");
  current = VIEWS[name] ? name : "profile";
  document.querySelectorAll("#tabs a").forEach((a) => {
    if (a.hash === `#${current === "daily" ? "cases" : current}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  // Свежий контейнер: медленный ответ прошлого раздела не перерисует новый.
  const page = el("div", { className: `page ${current}` });
  view.replaceChildren(page);
  scrollTo(0, 0);
  try { await VIEWS[current](page, sub); } catch (error) { page.replaceChildren(el("p", { className: "muted lead" }, `Не удалось открыть раздел. ${error.message}`)); }
}

let timer = null;
function refresh() {
  if (timer) return;
  timer = setTimeout(async () => {
    timer = null;
    if (casino.busy) { refresh(); return; } // не раскрываем исход до конца анимации
    try {
      const next = await api("/api/state");
      if (casino.busy) { refresh(); return; }
      const balance = next.balance;
      app.state = { ...next, balance: app.state.balance };
      app.setBalance(balance);
      drawBan();
      const page = view.firstChild;
      if (current === "profile") {
        const latest = await api("/api/history?limit=30");
        if (page !== view.firstChild) return;
        if (latest[0]?.id !== historyRows[0]?.id || !latest.length) historyRows = latest;
        const scroll = scrollY; drawProfile(page); scrollTo(0, scroll);
      } else if (current === "missions" && !page.contains(document.activeElement)) missionsView(page, app.state);
    } catch { toast("Приложение не отвечает", { color: "var(--bad)", ms: 3000 }); }
  }, 150);
}

const source = new EventSource("/api/events");
source.onmessage = async (message) => {
  const event = JSON.parse(message.data);
  if (event.type === "achievement" && !inGame) toast(event.title, { text: event.description, color: `var(--${event.style})`, art: event.icon,
    label: `${STYLE[event.style]}${event.reward ? `, +${num(event.reward)}` : ""}` });
  if (event.type === "mission" && !inGame && event.state !== "failed") toast(event.title, { art: "on-target", label: event.state === "new" ? `Новое задание, ${event.scope_label}` : "Задание выполнено", text: `+${num(event.reward)}` });
  if (event.type === "notice" && !inGame) toast(event.title, { label: event.label, art: event.icon });
  if (event.type === "quick") { // исход покажет экран в игре; в браузере скажем о нём, когда докрутится
    const { won, win, stake, seconds } = event.spin;
    if (!inGame) setTimeout(() => toast(won ? `+${num(win)}` : `−${num(stake)}`, { label: won ? "Апгрейд удался" : "Апгрейд: мимо", art: "two-coins", color: won ? "var(--good)" : "var(--bad)" }), seconds * 1000);
    return;
  }
  if (event.type === "bonus_spin") {
    const { label, name, started, seconds } = event.spin;
    if (!inGame) setTimeout(() => { toast(name, { label: `${label}: бесплатный прокрут`, art: "gift-trap", color: "var(--good)" }); refresh(); }, Math.max(0, started + seconds - event.now) * 1000);
    betsEvent();
    return;
  }
  if (event.type === "scene") { screenEvent(); return; }
  if (event.type === "bet") betsEvent();
  if (event.type === "chance") { betsEvent(); return; }
  if (event.type.startsWith("fun")) { funEvent(event); return; }
  if (event.type === "config") { funEvent(event); await reloadSettings(); await reloadLook(); }
  else refresh();
};
setInterval(() => { if (document.visibilityState === "visible") refresh(); }, 15000);
addEventListener("hashchange", () => { casino.skip?.(); route(); }); // уход со страницы не отменяет открытие
route();
drawBan();
