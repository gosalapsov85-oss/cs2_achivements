// Ставка на свой раунд и бесплатные прокруты. Коэффициент считает сервер.
import { api, el, fail, fill, num } from "./ui.js";
import { pct } from "./casino.js";
import { PLACES, choice, group, hotkey, number, toggle } from "./settings.js";
import { drawWheel, makeDisc } from "./wheel.js";

let page = null;
export const betsEvent = () => page?.();

const PARTS = { score: "Счёт матча", recent: "Последние раунды", me: "Твоя игра", mates: "Игра тиммейтов" };
const times = (value) => `×${value.toLocaleString("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const kd = (p) => `${p.kills} / ${p.deaths} / ${p.assists}`;

export async function betsView(root) {
  let data = await api("/api/bets");
  const chanceNow = el("p", { className: "lead" }), start = number("Шанс на старте, %", "chance.start", { min: 1, max: 99 });
  const board = el("div"), wheel = el("canvas", { className: "wheel-canvas" }), about = el("p", { className: "muted" });
  const stake = el("input", { type: "number", step: "any", min: data.min_stake, value: data.settings.stake, "aria-label": "Ставка" });
  const go = el("button", { type: "button", className: "primary big" }), said = el("p", { className: "muted", role: "status" });
  go.onclick = async () => {
    go.disabled = true;
    try { data = await api("/api/bets", "POST", { stake: stake.valueAsNumber }); } catch (error) { fail(error); }
    draw();
  };
  const label = () => { // выигрыш пересчитывается, пока вводят сумму
    const { odds, bet } = data;
    go.textContent = bet ? `Стоит ${num(bet.stake)}, выигрыш ${num(bet.win)}` : odds.coef ? `Поставить на победу, ${times(odds.coef)}` : "Поставить на победу";
    said.textContent = odds.open ? `Возьмёте раунд: ${num(Math.floor((stake.valueAsNumber || 0) * odds.coef * 10) / 10)}` : odds.reason;
  };
  stake.oninput = label;

  function draw() {
    const { match, odds, last, bonus, chance } = data, field = start.querySelector("input");
    chanceNow.textContent = chance.now ? `Сейчас ${chance.now.chance}% при счёте ${chance.now.us}:${chance.now.them}` : "Начнёт считать в соревновательном матче.";
    if (document.activeElement !== field) field.value = chance.start; // после матча возвращается к 50
    go.disabled = !odds.open;
    stake.disabled = Boolean(data.bet);
    label();
    fill(board, match ? [
      el("div", { className: "score" }, el("b", {}, match.us), el("span", {}, match.map), el("b", {}, match.them)),
      el("table", { className: "score-table" }, el("tr", {}, el("th", {}, "Игрок"), el("th", {}, "У / С / П"), el("th", {}, "MVP")),
        [match.me, ...match.mates].map((p, i) => el("tr", { className: i ? "" : "me" }, el("td", {}, p.name), el("td", {}, kd(p)), el("td", {}, p.mvps)))),
      !match.mates.length && el("p", { className: "muted" }, "Статистику тиммейтов CS2 отдаёт, только когда смотришь за ними после смерти. Пока считаем без неё."),
      el("div", { className: "reasons" }, el("strong", {}, `Шанс взять раунд: ${pct(Math.round(odds.chance * 1000) / 10)}`),
        Object.entries(PARTS).map(([key, title]) => {
          const value = odds.parts[key], size = Math.min(50, Math.abs(value) * 50);
          const bar = el("i", { className: value < 0 ? "minus" : "plus" });
          bar.style.width = `${size}%`;
          return el("div", { className: "reason" }, el("span", {}, title), el("div", {}, bar));
        })),
    ] : el("p", { className: "lead" }, "Зайди в соревновательный матч: здесь появятся счёт, статистика и коэффициент."),
    last && el("p", { className: `last ${last.result}` }, { won: `Прошлая ставка зашла: +${num(last.win)}`, lost: `Прошлая ставка не зашла: −${num(last.stake)}`, back: `Прошлая ставка вернулась: ${num(last.stake)}` }[last.result]));
    drawWheel(wheel, makeDisc(bonus.sectors, "rarity"), 0.05);
    about.textContent = !bonus.settings.enabled ? "Выключены." : `Осталось на матч: ${bonus.left}. На колесе призы за эйс${match ? ` в этом матче, сложность ${times(bonus.factor)}` : ""}.`;
  }

  const update = async () => {
    try { data = await api("/api/bets"); if (root.isConnected) draw(); } catch { /* сервер перезапускается */ }
  };
  page = update;
  const ticking = setInterval(() => { if (root.isConnected) update(); else { clearInterval(ticking); if (page === update) page = null; } }, 1000);

  fill(root, el("h1", {}, "Ставки"),
    el("div", { className: "bets-board" },
      el("section", { className: "panel" }, el("h2", {}, "Следующий раунд"), board, el("div", { className: "bet-row" }, stake, go), said),
      el("section", { className: "panel bonus" }, el("h2", {}, "Бесплатный прокрут"), el("p", {}, "Выпадает сам за эйс и клатч в соревновательном матче."), wheel, about)),
    el("div", { className: "columns" },
      group("Шанс победы в матче", chanceNow, start,
        toggle("После матча вернуть 50%", "chance.reset"), toggle("Показывать после раунда", "chance.enabled"),
        number("Сколько секунд показывать, 0: всегда", "chance.seconds", { max: 60 }), number("Размер, %", "chance.size", { min: 60, max: 200 }),
        choice("Место", "chance.place", { ...PLACES, custom: "Своё, перетащить по F7" }),
        el("button", { type: "button", onclick: () => api("/api/chance/demo", "POST").catch(fail) }, "Показать поверх игры"),
        el("p", { className: "muted" }, "Считается из стартового процента и счёта. На ставки не влияет.")),
      group("Ставка", hotkey("Поставить прямо в игре", "bet"), number("Сколько ставить клавишей", "bet.stake", { min: data.min_stake }), number("Самая большая ставка", "bet.max_stake", { min: 1 }),
        number("Маржа, %", "bet.margin", { min: 5, max: 90 }), number("Самый большой коэффициент", "bet.max_coef", { min: 1.1, max: 20 }), number("Предел прибыли за матч", "bet.match_profit", { max: 10000000 })),
      group("Бесплатный прокрут", toggle("Включён", "bonus.enabled"), number("Сколько раз за матч", "bonus.per_match", { max: 30 }), number("Маржа, %", "bonus.margin", { max: 90 }), number("Сколько секунд крутить", "bonus.seconds", { min: 3, max: 12 }),
        number("Эйс, средний приз", "bonus.ace"), [2, 3, 4, 5].map((n) => number(`Клатч 1v${n}, средний приз`, `bonus.clutch_${n}`))),
      group("Правила", el("ul", { className: "rules" }, [
        "Ставка только на свою победу, одна за раунд, до первых пяти секунд боя.",
        "Плохая личная статистика коэффициент не поднимает: сливать ради него нет смысла.",
        "Если матч слишком лёгкий, ставка закрыта.",
        "Вышел из матча или закрыл приложение: ставка сгорела.",
        "Приз прокрута растёт против сильных соперников и падает, когда вы легко ведёте.",
      ].map((text) => el("li", {}, text))))));
  draw();
}
