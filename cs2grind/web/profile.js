// Профиль: K/D по режимам, матчи, достижения. Данные лежат только на этом компьютере.
import { api, confirmButton, el, fail, fill, icon, num } from "./ui.js";
import { STYLE, app } from "./app.js";

const TIERS = ["bronze", "silver", "gold", "platinum", "diamond"], RANKED = { premier: "Премьер", competitive: "Соревновательный" };
const SUMS = ["played", "kills", "deaths", "headshots", "mvps", "clutches", "rounds", "round_wins", "wins", "losses"];
const kd = (x) => (x.kills || 0) / Math.max(x.deaths || 0, 1);
const share = (part, whole) => (whole ? `${Math.round((part / whole) * 100)}%` : "нет");
let historyRows = [], data = null, shown = "all";

export async function loadProfile() {
  const [latest, next] = await Promise.all([api("/api/history?limit=30"), api("/api/profile?limit=200")]);
  if (latest[0]?.id !== historyRows[0]?.id || !latest.length) historyRows = latest;
  data = next;
}
export async function profileView(root) {
  historyRows = [];
  await loadProfile();
  drawProfile(root);
}

function historyItem(h) {
  const date = new Date(h.ts * 1000), today = date.toDateString() === new Date().toDateString();
  const label = today ? date.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" }) : date.toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" });
  return el("li", { className: h.amount < 0 ? "minus" : "" }, el("time", {}, label), el("span", {}, h.reason), el("b", {}, `${h.amount < 0 ? "−" : "+"}${num(Math.abs(h.amount))}`));
}

// Столбик матча растёт вверх от K/D 1 и вниз, если хуже.
function form(matches) {
  return el("div", { className: "form-chart", role: "img", "aria-label": "K/D последних матчей" }, el("span", {}, "K/D 1"), [...matches].slice(0, 24).reverse().map((m) => {
    const value = kd(m), bar = el("i", { className: value >= 1 ? "up" : "down" });
    bar.style.height = `${Math.max(3, Math.min(1, value >= 1 ? (value - 1) / 1.5 : 1 - value) * 50)}%`;
    return el("div", { title: `${m.map}: ${m.kills} / ${m.deaths}, K/D ${value.toFixed(2)}` }, bar);
  }));
}

function matchRow(m, act) {
  const won = m.wins > 0, lost = m.losses > 0, score = m.us === null ? "" : `${m.us}:${m.them}`;
  const mode = el("select", { "aria-label": "Режим матча" }, Object.entries(data.labels).filter(([key]) => key !== "old").map(([key, title]) => el("option", { value: key, selected: key === m.mode }, title)));
  mode.onchange = () => { mode.blur(); act(`/api/profile/matches/${m.id}`, "PATCH", { mode: mode.value }); };
  return el("div", { className: "match-row" }, el("time", {}, new Date(m.ts * 1000).toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" })),
    el("strong", {}, m.map || "Без карты"), el("b", { className: won ? "good-text" : lost ? "bad" : "" }, score || (m.id === data.live ? "идёт" : "")),
    el("span", { className: "match-kd" }, `${m.kills} / ${m.deaths}`), el("b", {}, kd(m).toFixed(2)), el("span", { className: "match-hs" }, `HS ${share(m.headshots, m.kills)}`),
    mode, confirmButton("Убрать", "Точно?", () => act(`/api/profile/matches/${m.id}`, "DELETE"), "quiet small"));
}

function levelBar({ level, have, need, max, boost }) {
  const bar = el("i");
  bar.style.width = `${Math.min(100, have / need * 100)}%`;
  return el("div", { className: "xp" }, el("b", { "aria-label": `Уровень ${level}` }, level), el("div", {},
    el("div", { className: "xp-text" }, el("strong", {}, level >= max ? "Максимальный уровень" : `До ${level + 1} уровня ${num(Math.max(0.1, Math.round((need - have) * 10) / 10))} XP`), el("span", {}, `${num(have)} / ${num(need)}${boost ? `, заработок +${boost}%` : ""}`)),
    el("div", { className: "xp-bar", role: "progressbar", "aria-valuenow": Math.round(have / need * 100) }, bar)));
}

export function drawProfile(root) {
  const s = app.state, side = s.sides || {};
  const act = async (url, method, body) => { try { data = { ...data, ...await api(url, method, body) }; await loadProfile(); } catch (error) { fail(error); } if (root.isConnected) drawProfile(root); };
  const status = [[s.status.gsi, "GSI на связи", "GSI: нет данных"], [s.status.log, "console.log найден", "console.log не найден"], [s.status.killfeed, "Киллфид из лога", "Киллфид по GSI"]];
  const rewards = { match: "Полные награды", deathmatch: "DM: только за убийства", workshop: "Мастерская", other: "Режим без наград", farm: "Карта для накрутки: не считаем" }[s.status.rewards];

  const all = Object.fromEntries(SUMS.map((key) => [key, data.modes.reduce((sum, m) => sum + (m[key] || 0), 0)]));
  const modes = [{ id: "all", title: "Всё вместе", ...all }, ...data.modes];
  if (!modes.some((m) => m.id === shown)) shown = "all";
  const now = modes.find((m) => m.id === shown), matches = data.matches.filter((m) => shown === "all" || m.mode === shown);
  const finished = now.wins + now.losses;
  const numbers = [["Убийства", num(now.kills)], ["Смерти", num(now.deaths)], ["В голову", share(now.headshots, now.kills)],
    finished && ["Побед", share(now.wins, finished)], now.rounds && ["Раундов взято", share(now.round_wins, now.rounds)], now.mvps && ["MVP", num(now.mvps)], now.clutches && ["Клатчи", num(now.clutches)]].filter(Boolean);
  const ranked = el("div", { className: "chips ranked", role: "group", "aria-label": "Во что сейчас играю" }, Object.entries(RANKED).map(([key, title]) => {
    const button = el("button", { type: "button", onclick: () => act("/api/profile/ranked", "POST", { mode: key }) }, title);
    button.setAttribute("aria-pressed", key === data.ranked);
    return button;
  }));

  const table = [["Убийства", "kills"], ["Смерти", "deaths"], ["Хедшоты", "headshots"], ["Победы в матчах", "match_wins"], ["Победы в раундах", "round_wins"],
    ["Эйсы", "aces"], ["Клатчи", "clutches"], ["MVP", "mvps"], ["Дефьюзы", "defuses"], ["Лучший стрик", "best_streak"], ["Задания", "missions"], ["Заработано", "credits"]];
  const rare = s.rare.filter((r) => r.enabled), grind = s.grind.filter((g) => g.enabled);
  fill(root,
    el("div", { className: "hero" }, el("div", {}, el("h1", {}, s.status.player || "Профиль"),
      el("ul", { className: "status" }, status.map(([on, yes, no]) => el("li", { className: on ? "on" : "" }, on ? yes : no)), rewards && el("li", { className: "on" }, `${rewards}, ${s.status.map.split("/").pop()}`))),
      el("div", { className: "ranked-box" }, el("span", {}, "Сейчас играю"), ranked)),

    s.level?.enabled && levelBar(s.level),
    el("div", { className: "record" },
      el("div", { className: "mode-list", role: "group", "aria-label": "Режим" }, modes.map((m) => {
        const button = el("button", { type: "button", onclick: () => { shown = m.id; drawProfile(root); } }, el("span", {}, m.title), el("b", {}, kd(m).toFixed(2)));
        button.setAttribute("aria-pressed", m.id === shown);
        return button;
      })),
      el("div", { className: "record-main" },
        el("div", { className: "record-top" }, el("div", { className: "record-kd" }, el("b", {}, kd(now).toFixed(2)), el("span", {}, `K/D, ${now.title.toLowerCase()}`)),
          el("dl", { className: "figures" }, numbers.map(([k, v]) => el("div", {}, el("dd", {}, v), el("dt", {}, k))))),
        matches.length ? form(matches) : el("p", { className: "muted" }, shown === "old" ? "Общий счёт до обновления 0.3: тогда режимы ещё не разделялись." : "Матчи появятся здесь после первого убийства. Карты мастерской сюда не идут."))),
    matches.length > 0 && el("details", { className: "matches", open: root.dataset.matches === "1", ontoggle: (event) => { root.dataset.matches = event.target.open ? "1" : ""; } },
      el("summary", {}, `Матчи: ${matches.length}`),
      el("p", { className: "muted" }, "Игра одинаково называет Премьер и соревновательный матч. Если режим записался не тот, поменяй его в строке матча."),
      matches.slice(0, 50).map((m) => matchRow(m, act))),

    el("h2", {}, `Редкие достижения: ${rare.filter((r) => r.unlocked_at).length} из ${rare.length}`),
    el("div", { className: "medals" }, rare.map((r) => el("article", { className: `medal ${r.rarity}${r.unlocked_at ? " owned" : ""}`, c: `var(--${r.rarity})`, title: r.note || r.description },
      el("div", { className: "medal-art" }, el("div", {}, icon(r.icon))),
      el("div", {}, el("strong", {}, r.title), el("p", {}, r.description), el("span", {}, r.unlocked_at ? `Получено ${new Date(r.unlocked_at * 1000).toLocaleDateString("ru-RU")}` : `${STYLE[r.rarity]}, +${num(r.reward)}`))))),
    el("div", { className: "split" },
      el("div", {}, el("h2", {}, "Уровни"), el("div", { className: "ranks" }, grind.map((g) => el("div", { className: "rank", c: g.tier ? `var(--${TIERS[g.tier - 1]})` : "var(--muted)" }, icon(g.icon),
        el("div", {}, el("div", { className: "rank-top" }, el("strong", {}, g.title), el("span", {}, `${g.unit}: ${num(g.value)} / ${num(g.target)}`)),
          el("div", { className: "steps" }, TIERS.map((tier, i) => {
            const part = el("i");
            part.style.width = `${i < g.tier ? 100 : i === g.tier ? g.progress * 100 : 0}%`;
            return el("div", { c: `var(--${tier})`, title: `${STYLE[tier]}: ${num(g.thresholds[i])}` }, part);
          }))))))),
      el("div", {}, el("div", { className: "title-row" }, el("h2", {}, "Эта сессия"), confirmButton("Начать новую", "Обнулить сессию?", () => api("/api/session/new", "POST").catch(fail), "quiet")),
        el("table", {}, el("thead", {}, el("tr", {}, el("th"), el("th", {}, "Матчи"), el("th", {}, "DM"), el("th", {}, "За всё время"))),
          el("tbody", {}, table.map(([label, key]) => el("tr", {}, el("td", {}, label), el("td", {}, num(s.session[key] || 0)),
            el("td", {}, ["kills", "deaths", "headshots"].includes(key) ? num(side.deathmatch?.[key] || 0) : ""), el("td", {}, ["kills", "deaths"].includes(key) ? num(all[key]) : num(s.stats[key] || 0)))))),
        el("h2", {}, "История"), historyRows.length ? el("ol", { className: "history" }, historyRows.map(historyItem)) : el("p", { className: "muted" }, "Появится после первого убийства в матче."),
        historyRows.length && historyRows.length % 30 === 0 ? el("button", { onclick: async () => {
          historyRows.push(...await api(`/api/history?limit=30&before=${historyRows.at(-1).id}`));
          const scroll = scrollY; drawProfile(root); scrollTo(0, scroll);
        } }, "Показать ещё") : null)));
}
