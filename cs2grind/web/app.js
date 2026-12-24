import { api, confirmButton, el, fail, fill, icon, iconPicker, num, reduced, sound, toast } from "./ui.js";
import { casesView, casino, initCasino } from "./casino.js";
import { arsenalView } from "./arsenal.js";
import { serversView } from "./servers.js";
import { funEvent, funView } from "./fun.js";
import { dailyView } from "./daily.js";
import { betsEvent, betsView } from "./bets.js";
import { lookView, reloadLook } from "./look.js";
import { minesView } from "./mines.js";
import { screenEvent, screenView } from "./screen.js";
import { upgradeView } from "./upgrade.js";
import { drawProfile, loadProfile, profileView } from "./profile.js";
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
export const STYLE = { bronze: "Бронза", silver: "Серебро", gold: "Золото", platinum: "Платина", diamond: "Алмаз",
  common: "Обычное", rare: "Редкое", epic: "Эпическое", legendary: "Легендарное", mythic: "Мифическое" };
const SHOP_ICONS = ["shopping-bag", "gamepad", "headphones", "full-pizza", "beer-stein", "coffee-cup", "t-shirt", "ticket", "bed", "cut-diamond", "pistol-gun", "bowie-knife"];

export const app = {
  inGame,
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
const drawCrystals = () => fill($("crystals"), icon("cut-diamond"), num(app.state.stats.crystals || 0));
drawCrystals();
$("debug-tab").hidden = !app.state.debug;
$("version").textContent = `v${app.state.version}`;
document.querySelectorAll("#tabs a").forEach((a) => a.prepend(icon(a.dataset.icon)));
document.addEventListener("click", (event) => { if (event.target.closest("button, a, .switch")) sound.click(); }, true);

// ---------- магазин ----------
async function shopView(root) { drawShop(root, await api("/api/shop")); }
function exchange(root, data) {
  const rate = settings.crystals.rate, balance = app.state.balance, most = Math.floor(balance / rate), have = app.state.stats.crystals || 0;
  const swap = async (count) => {
    try {
      const next = await api("/api/crystals", "POST", { count });
      sound.buy();
      app.state.stats.crystals = next.crystals;
      app.setBalance(next.balance);
      drawCrystals();
      drawShop(root, data);
      toast(`+${num(count)}`, { label: "Кристаллы", art: "cut-diamond" });
    } catch (error) { fail(error); }
  };
  const count = el("input", { type: "number", min: 1, max: Math.max(1, most), step: 1, value: 1, required: true, "aria-label": "Сколько кристаллов" });
  const price = el("span", {}, `за ${num(rate)} кредитов`);
  count.oninput = () => { price.textContent = `за ${num(Math.max(0, Math.floor(count.valueAsNumber || 0)) * rate)} кредитов`; };
  return el("section", { className: "gems" }, el("div", { className: "gems-have" }, icon("cut-diamond"), el("b", {}, num(have)), el("span", {}, "кристаллов")),
    most ? el("form", { className: "gems-swap", onsubmit: (event) => { event.preventDefault(); swap(count.valueAsNumber); } }, count, price, el("button", { className: "primary" }, "Обменять"),
      most > 1 && confirmButton(`Все: ${num(most)}`, `Отдать ${num(most * rate)}?`, () => swap(most)))
      : el("p", {}, `До первого кристалла не хватает ${num(Math.round((rate - balance) * 10) / 10)} кредитов.`),
    el("small", {}, `1 кристалл = ${num(rate)} кредитов. Обратно не меняются.`));
}
function drawShop(root, data) {
  const act = async (url, method, body) => { try { drawShop(root, await api(url, method, body)); return true; } catch (error) { fail(error); return false; } };
  const name = el("input", { maxLength: 60, required: true, placeholder: "Например, вечер без каток" });
  const price = el("input", { type: "number", min: 0.1, step: "any", required: true, placeholder: "5000" });
  const picker = iconPicker(SHOP_ICONS, SHOP_ICONS[0]);
  root.replaceChildren(el("h1", {}, "Магазин"), exchange(root, data),
    data.items.length ? el("div", { className: "goods" }, data.items.map((item) => {
      const lacks = item.price - app.state.balance;
      const progress = el("i"); progress.style.width = `${Math.min(100, app.state.balance / item.price * 100)}%`;
      const buy = confirmButton(`Купить за ${num(item.price)}`, "Точно купить?", async () => {
        if (await act(`/api/shop/${item.id}/buy`, "POST")) { sound.buy(); toast(item.name, { label: "Куплено", art: item.icon }); refresh(); }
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
const VIEWS = { profile: profileView, cases: casesView, upgrade: upgradeView, shop: shopView, arsenal: arsenalView, servers: serversView, debug: debugView,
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
      drawCrystals();
      drawBan();
      const page = view.firstChild;
      if (current === "profile") {
        await loadProfile();
        if (page !== view.firstChild || page.contains(document.activeElement)) return; // не закрываем открытый список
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
  if (event.type === "level" && !inGame) toast(`Уровень ${event.level}`, { label: event.boost ? `Заработок теперь +${event.boost}%` : `Новый уровень, +${num(event.reward)}`, text: event.card ? `Карточка: ${event.card.name} «${event.card.finish_name}»` : "", art: "laurels-trophy" });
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
