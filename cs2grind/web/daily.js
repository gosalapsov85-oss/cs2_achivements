// Дневная цель на TRAINING.01: счётчик, колесо с кейсами и бесплатное открытие.
import { api, burst, el, fail, fill, icon, num, sound } from "./ui.js";
import { app, casino, pct, spin as openReel } from "./casino.js";
import { group, number, toggle } from "./settings.js";
import { drawWheel, makeDisc, playWheel } from "./wheel.js";

const times = (value) => `×${value.toLocaleString("ru-RU")}`;

export function dailyCard(data) {
  if (!data.settings.enabled && !data.ready && !data.free.length) return null;
  const { goal, factor, boost } = data.settings;
  const text = data.free.length ? "Есть бесплатный кейс" : data.ready ? "Цель набрана: забери награду"
    : data.boost ? `${times(boost)} до конца дня` : data.done ? "Цель на сегодня набрана" : `${times(factor)} за убийство, ${num(data.kills)} из ${num(goal)}`;
  return el("a", { className: `goal-card${data.ready || data.free.length ? " ready" : ""}`, href: "#daily" },
    icon("on-target"), el("strong", {}, "TRAINING.01"), el("span", {}, text), el("progress", { max: goal, value: Math.min(goal, data.kills), "aria-label": "Убийства за день" }));
}

export async function dailyView(root) {
  let data = await api("/api/daily"), busy = false, landed = null; // landed: колесо стоит там, где остановилось
  const count = el("b"), bar = el("progress", { "aria-label": "Убийства за день" }), rate = el("p", { className: "lead", role: "status" });
  const canvas = el("canvas", { className: "wheel-canvas" }), said = el("strong", { className: "goal-said" });
  const roll = el("button", { type: "button", className: "primary big" }, "Крутить колесо"), boost = el("button", { type: "button", className: "big" });
  const free = el("div", { className: "controls left" }), stage = el("div", { className: "stage", hidden: true });

  function draw() {
    const { goal, factor, boost: plus, enabled } = data.settings;
    count.textContent = `${num(data.kills)} / ${num(goal)}`;
    bar.max = goal; bar.value = Math.min(goal, data.kills);
    rate.textContent = !enabled ? "Выключено в настройках ниже."
      : !data.done ? `Сейчас ${times(factor)}: ${num(Math.round(data.per_kill * factor * 10) / 10)} за убийство. Счёт обнулится в полночь.`
        : data.boost ? `Включено ${times(plus)} до конца дня.` : `Цель набрана, дальше обычная плата: ${num(data.per_kill)} за убийство.`;
    roll.disabled = busy || !data.ready;
    boost.disabled = busy || !data.ready || data.boost;
    boost.textContent = data.boost ? `${times(plus)} уже включено` : `Взять ${times(plus)} до конца дня`;
    if (!busy) {
      drawWheel(canvas, makeDisc(landed?.sectors || data.sectors, "rarity"), landed?.roll ?? 0.05);
      said.textContent = landed && data.free.length ? `Выпал кейс «${landed.name}»` : data.ready ? "Выбери что-то одно" : data.free.length ? "Кейс ждёт тебя" : "Набери цель, чтобы крутить";
    }
    fill(free, data.free.map((name) => el("button", { type: "button", className: "primary big", disabled: busy, onclick: () => open(name) }, `Открыть бесплатно: ${name}`)));
  }
  const update = async () => {
    if (busy) return;
    try { const next = await api("/api/daily"); if (!busy && root.isConnected) { data = next; draw(); } } catch { /* сервер перезапускается */ }
  };
  const ticking = setInterval(() => { if (root.isConnected) update(); else clearInterval(ticking); }, 1500);

  roll.onclick = async () => {
    if (busy) return;
    busy = true; draw();
    try {
      const { spin, now } = await api("/api/daily/spin", "POST"), shift = now - Date.now() / 1000;
      sound.start();
      const seen = await playWheel(canvas, spin, () => Date.now() / 1000 + shift, "rarity", (s) => { said.textContent = s.name; }).done;
      if (seen) {
        const box = canvas.getBoundingClientRect();
        sound.land(); sound.win();
        burst(box.left + box.width / 2, box.top + box.height / 2, ["#ffcf3f", "#ffffff", "#5b7bff"], 110, 18);
      }
      data = await api("/api/daily");
      busy = false; landed = spin;
      draw();
    } catch (error) { busy = false; fail(error); update(); }
  };
  boost.onclick = async () => {
    try { data = await api("/api/daily/boost", "POST"); sound.win(); } catch (error) { fail(error); }
    draw();
  };
  async function open(name) {
    if (busy || casino.busy) return;
    busy = casino.busy = true; draw();
    const hurry = { now: false };
    casino.skip = () => { hurry.now = true; };
    try {
      const { item, result } = await api("/api/daily/open", "POST", { name });
      stage.hidden = false;
      stage.scrollIntoView({ block: "center" });
      await openReel(stage, item, result, hurry);
      app.setBalance(result.balance);
      api("/api/casino/reveal", "POST").catch(() => {});
    } catch (error) { fail(error); }
    casino.busy = busy = false;
    app.refresh(); update();
  }

  const chances = Object.values(Object.fromEntries(data.settings.cases.map((c) => [c.name, c])));
  fill(root, el("div", { className: "title-row" }, el("a", { href: "#cases", className: "back" }, "Все кейсы"), el("h1", {}, "TRAINING.01")),
    el("div", { className: "bets-board" },
      el("section", { className: "panel" }, el("h2", {}, "Убийства за день"), el("div", { className: "goal-count" }, count), bar, rate,
        el("div", { className: "controls left" }, roll, boost), free),
      el("section", { className: "panel bonus" }, canvas, said, el("p", { className: "muted" }, chances.map((c) => `${c.name} ${pct(c.chance)}`).join(", ")))),
    stage,
    group("Настройки", toggle("Включено", "daily.enabled"), number("Цель на день, убийств", "daily.goal", { min: 1, max: 100000 }),
      number("Множитель до цели", "daily.factor", { min: 1, max: 10, step: 0.1 }), number("Множитель вместо колеса", "daily.boost", { min: 1, max: 10, step: 0.1 })));
  draw();
}
