"use strict";
const $ = (id) => document.getElementById(id);
const STYLE_NAMES = {
  bronze: "Бронза", silver: "Серебро", gold: "Золото", platinum: "Платина", diamond: "Алмаз",
  common: "Обычное", rare: "Редкое", epic: "Эпическое", legendary: "Легендарное", mythic: "Мифическое",
};
const STATS = [
  ["kills", "Убийства"], ["deaths", "Смерти"], ["kd", "K/D"], ["headshots", "Хедшоты"], ["streak", "Текущий стрик"],
  ["best_streak", "Лучший стрик"], ["round_wins", "Победы в раундах"], ["match_wins", "Победы в матчах"],
  ["mvps", "MVP"], ["aces", "Эйсы"], ["clutches", "Клатчи"], ["plants", "Планты"], ["defuses", "Дефьюзы"],
  ["credits", "Заработано кредитов"],
];
const PAGE = 30;
const obs = new URLSearchParams(location.search).has("obs");
if (obs) document.body.classList.add("obs");
const num = (n) => n.toLocaleString("ru-RU");

// Ники приходят из игры, поэтому вставляем всё только как текст.
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "color") node.style.setProperty("--c", `var(--${value})`);
    else node[key] = value;
  }
  node.append(...children);
  return node;
}

function star() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", "M12 2.5l2.9 6.2 6.8.8-5 4.6 1.3 6.7-6-3.3-6 3.3 1.3-6.7-5-4.6 6.8-.8z");
  svg.append(path);
  return svg;
}

function renderState(s) {
  $("player").textContent = s.status.player || "Профиль";
  $("balance").textContent = num(s.balance);
  $("status").replaceChildren(
    el("li", { className: s.status.gsi ? "on" : "" }, s.status.gsi ? "GSI на связи" : "GSI: нет данных"),
    el("li", { className: s.status.log ? "on" : "" }, s.status.log ? "console.log найден" : "console.log не найден"),
    el("li", { className: s.status.killfeed ? "on" : "", title: "Без киллфида в логе детали убийств определяются приблизительно" },
      s.status.killfeed ? "Киллфид из лога" : "Киллфид по GSI"),
  );

  const kd = (x) => ((x.kills || 0) / Math.max(x.deaths || 0, 1)).toFixed(2);
  $("stats").tBodies[0].replaceChildren(...STATS.map(([key, label]) => {
    const session = key === "kd" ? kd(s.session) : num(s.session[key] || 0);
    // «Всего» для стрика не существует, а кредиты не тратятся, поэтому сумма равна балансу.
    const total = { kd: kd(s.stats), streak: "", credits: num(s.balance) }[key] ?? num(s.stats[key] || 0);
    return el("tr", {}, el("td", {}, label), el("td", {}, session), el("td", {}, total));
  }));

  $("grind").replaceChildren(...s.grind.map((g) => {
    const fill = el("i");
    fill.style.width = `${g.progress * 100}%`;
    return el("div", { className: "tier", color: g.tier_name || "common" },
      el("div", { className: "row" }, el("strong", {}, g.title),
        el("span", { className: "name" }, g.tier_name ? STYLE_NAMES[g.tier_name] : "")),
      el("div", { className: "bar" }, fill),
      el("div", { className: "row sub" }, el("span", {}, `${g.unit}: ${num(g.value)} / ${num(g.target)}`),
        el("span", {}, g.done ? "Максимум" : `+${num(g.next_reward)}`)));
  }));

  $("rare").replaceChildren(...s.rare.map((r) => el("div", { className: `rare${r.unlocked_at ? " done" : ""}`, color: r.rarity },
    star(),
    el("div", {}, el("strong", {}, r.title), el("span", { className: "rarity" }, STYLE_NAMES[r.rarity])),
    el("div", { className: "sum" }, `+${num(r.reward)}`),
    el("div", {}, el("p", {}, r.description), ...(r.note && !obs ? [el("p", {}, r.note)] : [])),
    r.unlocked_at ? el("time", {}, new Date(r.unlocked_at * 1000).toLocaleDateString("ru-RU")) : el("span"),
  )));
  if (s.debug && $("debug").hidden) setupDebug();
}

const historyRow = (h) => {
  const date = new Date(h.ts * 1000);
  const today = date.toDateString() === new Date().toDateString();
  const label = today ? date.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" });
  return el("li", {}, el("time", { title: date.toLocaleString("ru-RU") }, label), el("span", {}, h.reason), el("b", {}, `+${num(h.amount)}`));
};
let oldest = null;
let expanded = false;

async function get(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(response.status);
  return response.json();
}

async function loadHistory(more = false) {
  if (expanded && !more) return; // не сворачиваем то, что человек раскрыл
  const rows = await get(`/api/history?limit=${PAGE}${more ? `&before=${oldest}` : ""}`);
  if (more) expanded = true;
  if (rows.length) oldest = rows.at(-1).id;
  if (more) $("history").append(...rows.map(historyRow));
  else $("history").replaceChildren(...(rows.length ? rows.map(historyRow)
    : [el("li", { className: "empty", style: "display:block" }, "Начисления появятся после первого убийства.")]));
  $("more").hidden = rows.length < PAGE;
}

let timer = null;
function refresh() {
  if (timer) return;
  timer = setTimeout(async () => {
    timer = null;
    try {
      const [state] = await Promise.all([get("/api/state"), loadHistory()]);
      renderState(state);
    } catch {
      $("status").replaceChildren(el("li", {}, "Приложение не отвечает"));
    }
  }, 120);
}

function toast(e) {
  const node = el("div", { className: "toast", color: e.style },
    el("div", { className: "top" }, STYLE_NAMES[e.style], el("b", {}, e.reward ? `+${num(e.reward)}` : "")),
    el("strong", {}, e.title), el("p", {}, e.description));
  $("toasts").append(node);
  while ($("toasts").children.length > 3) $("toasts").firstChild.remove();
  setTimeout(() => node.remove(), 5000);
}

const post = (url, body) => fetch(url, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}),
});

async function setupDebug() {
  $("debug").hidden = false;
  const { scenarios, styles } = await get("/api/debug");
  $("scenarios").replaceChildren(...scenarios.map((s) =>
    el("button", { onclick: () => post(`/api/debug/${s.id}`) }, s.label)));
  $("previews").replaceChildren(...styles.map((s) =>
    el("button", { onclick: () => post(`/api/debug/preview/${s}`) }, STYLE_NAMES[s])));
  $("log-form").onsubmit = async (event) => {
    event.preventDefault();
    const result = await (await post("/api/debug/log-line", { line: $("log-line").value })).json();
    $("log-result").textContent = result.recognized ? `Распознано: ${result.event}` : "Строка не распознана как игровое событие.";
  };
  $("reset").onclick = async () => {
    if (!confirm("Удалить весь debug-прогресс?")) return;
    expanded = false;
    await post("/api/reset", { confirm: "RESET" });
  };
}

$("more").onclick = () => loadHistory(true);
const source = new EventSource("/api/events");
source.onopen = refresh;
source.onmessage = (message) => {
  const event = JSON.parse(message.data);
  if (event.type === "achievement") toast(event);
  refresh();
};
setInterval(refresh, 10000);
refresh();
