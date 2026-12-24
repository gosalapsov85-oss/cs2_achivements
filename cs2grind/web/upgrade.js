// Апгрейд: ставка против суммы или товара. Исход приходит с сервера до прокрутки, колесо его только показывает.
import { api, burst, el, fail, fill, icon, num, reduced, sound, tenth, toast } from "./ui.js";
import { choice, hotkey, number, settings } from "./settings.js";
import { drawEase, travelled } from "./wheel.js";
import { app, bigWin, casino, pct } from "./casino.js";

export const TICKS = 72;
export const zoneColor = (chance) => (chance >= 0.4 ? "#4fd486" : chance >= 0.15 ? "#ffc13d" : chance >= 0.05 ? "#ff8a3c" : "#ff4d4d");

export function drawDial(canvas, { chance, angle, trail = 0, state = "" }) {
  const size = canvas.clientWidth * devicePixelRatio;
  if (!size) return;
  if (canvas.width !== Math.round(size)) canvas.width = canvas.height = Math.round(size);
  const g = canvas.getContext("2d"), c = size / 2, unit = size / 480, turn = Math.PI * 2, up = -Math.PI / 2;
  const colors = getComputedStyle(canvas), rim = colors.getPropertyValue("--top-text").trim() || "#fff";
  const zone = zoneColor(chance), half = chance / 2; // зона по центру сверху
  const inZone = (at) => { const d = Math.abs(((at % 1) + 1.5) % 1 - 0.5); return d <= half; };
  g.clearRect(0, 0, size, size);
  // Деления: в зоне выигрыша цветные, под стрелкой вспыхивают.
  for (let i = 0; i < TICKS; i++) {
    const at = i / TICKS, long = i % 6 === 0, behind = ((angle - at) % 1 + 1) % 1, lit = behind < trail ? 1 - behind / trail : 0;
    g.save();
    g.translate(c, c); g.rotate(at * turn);
    g.globalAlpha = Math.max(inZone(at) ? 0.9 : 0.22, lit);
    g.fillStyle = inZone(at) ? zone : rim;
    if (lit > 0.4) { g.shadowColor = g.fillStyle; g.shadowBlur = 16 * unit * lit; }
    g.fillRect(-2 * unit, -232 * unit, 4 * unit, (long ? 24 : 15) * unit);
    g.restore();
  }
  g.lineWidth = 26 * unit;
  g.strokeStyle = rim; g.globalAlpha = 0.1;
  g.beginPath(); g.arc(c, c, 188 * unit, 0, turn); g.stroke();
  g.globalAlpha = 1;
  g.strokeStyle = zone; g.shadowColor = zone; g.shadowBlur = (state === "won" ? 60 : 18) * unit;
  g.beginPath(); g.arc(c, c, 188 * unit, up - half * turn, up + half * turn); g.stroke();
  g.shadowBlur = 0;
  g.lineWidth = 2 * unit; g.strokeStyle = rim; g.globalAlpha = 0.25;
  g.beginPath(); g.arc(c, c, 160 * unit, 0, turn); g.stroke();
  g.globalAlpha = 1;
  // Стрелка со следом.
  if (trail > 0.02) {
    g.lineWidth = 26 * unit;
    for (let i = 0; i < 16; i++) {
      const from = angle - (trail * (i + 1)) / 16;
      g.globalAlpha = 0.3 * (1 - i / 16); g.strokeStyle = rim;
      g.beginPath(); g.arc(c, c, 188 * unit, up + from * turn, up + (from + trail / 16) * turn); g.stroke();
    }
    g.globalAlpha = 1;
  }
  g.save();
  g.translate(c, c); g.rotate(angle * turn);
  g.fillStyle = state === "won" ? zone : state === "lost" ? "#ff4d4d" : rim;
  g.shadowColor = "rgb(0 0 0 / .6)"; g.shadowBlur = 10 * unit;
  g.beginPath(); g.moveTo(-11 * unit, -210 * unit); g.lineTo(11 * unit, -210 * unit); g.lineTo(3 * unit, -146 * unit); g.lineTo(-3 * unit, -146 * unit); g.fill();
  g.restore();
}

export async function upgradeView(root) {
  const [info, shop] = await Promise.all([api("/api/casino"), api("/api/shop")]);
  const low = info.min_stake, up = (n) => Math.ceil(n * 10 - 1e-6) / 10;
  let angle = 0, item = null, factor = 2, series = 0, first = 0;
  const canvas = el("canvas"), chanceText = el("b"), hint = el("span");
  const stake = el("input", { type: "number", min: low, step: "any", required: true, value: Math.max(low, Math.min(100, tenth(app.state.balance))), "aria-label": "Ставка" });
  const target = el("input", { type: "number", min: low, step: "any", required: true, "aria-label": "Хочу получить" });
  const go = el("button", { type: "button", className: "primary big" }, "Крутить");
  const again = el("div", { className: "controls" });
  const betBox = el("div", { className: "plinth", c: "var(--tab)" }), goalBox = el("div", { className: "plinth" });
  const goalKind = el("select", { "aria-label": "Что получить" }, el("option", { value: "" }, "Кредиты"), shop.items.map((i) => el("option", { value: i.id }, `${i.name}, ${num(i.price)}`)));
  const goal = () => (item ? item.price : target.valueAsNumber);
  const chance = () => stake.valueAsNumber / goal();
  const valid = () => stake.valueAsNumber >= low && chance() >= 0.0001 && chance() <= 0.95;
  const board = el("div", { className: "duel" });

  const paint = (state = "") => {
    const c = chance(), ok = valid();
    board.className = `duel ${state}`;
    chanceText.textContent = Number.isFinite(c) ? pct(Math.round(c * 10000) / 100) : "0%";
    hint.textContent = ok ? "шанс" : !(stake.valueAsNumber >= low) ? `ставка от ${num(low)}` : c > 0.95 ? "цель слишком мала" : "цель слишком велика";
    go.disabled = !ok || casino.busy;
    fill(betBox, icon("two-coins"), el("b", {}, num(stake.valueAsNumber || 0)));
    goalBox.style.setProperty("--c", zoneColor(ok ? c : 0));
    fill(goalBox, icon(item ? item.icon : "coins-pile"), el("b", {}, item ? item.name : num(target.valueAsNumber || 0)));
    target.hidden = multipliers.hidden = !!item;
    drawDial(canvas, { chance: ok ? c : 0, angle });
  };
  const times = (k) => { factor = k; target.value = up(stake.valueAsNumber * k); reset(); };
  const reset = () => { series = 0; go.hidden = false; fill(again); paint(); };
  const multipliers = el("div", { className: "chips" }, [1.5, 2, 5, 10, 50].map((k) => el("button", { type: "button", onclick: () => !casino.busy && times(k) }, `×${k.toLocaleString("ru-RU")}`)));
  stake.oninput = () => { if (!item) target.value = up((stake.valueAsNumber || low) * factor); reset(); };
  target.oninput = () => { factor = target.valueAsNumber / stake.valueAsNumber || 2; reset(); };
  goalKind.onchange = () => { item = shop.items.find((i) => String(i.id) === goalKind.value) || null; reset(); };

  const turn = (to, c) => new Promise((done) => {
    const from = angle, start = performance.now(), length = reduced ? 1 : 7200, ease = drawEase(settings.stage.finish);
    let last = -1, before = from, beat = 0;
    const frame = (now) => {
      const t = Math.min(1, (now - start) / length), at = from + travelled(t, to - from, ease), speed = at - before;
      before = at;
      const tick = Math.floor(at * TICKS);
      if (tick !== last) { last = tick; sound.tick(); }
      if (t > 0.6 && !board.classList.contains("tense")) board.classList.add("tense");
      if (t > 0.6 && now - beat > 620) { beat = now; sound.heart(); }
      drawDial(canvas, { chance: c, angle: at, trail: Math.min(0.3, speed * 7) });
      if (t < 1) requestAnimationFrame(frame);
      else { angle = to % 1; sound.land(); done(); }
    };
    requestAnimationFrame(frame);
  });

  async function spin() {
    if (casino.busy || !valid()) return;
    casino.busy = true;
    [stake, target, goalKind, go].forEach((node) => { node.disabled = true; });
    fill(again);
    const bet = stake.valueAsNumber, prize = goal(), chosen = item, c = chance();
    if (!series) first = bet;
    try {
      const result = await api("/api/casino/upgrade", "POST", { stake: bet, target: prize, item: chosen?.id });
      paint("spinning-now");
      app.setBalance(app.state.balance - bet);
      sound.spin();
      // Зона по центру сверху, поэтому точка броска сдвинута на половину шанса.
      await turn(Math.ceil(angle) + 6 + result.roll - result.chance / 2, c);
      const state = result.won ? "won" : "lost";
      board.className = `duel ${state}`;
      drawDial(canvas, { chance: c, angle, state });
      hint.textContent = result.won ? "есть!" : "мимо";
      const box = (result.won ? goalBox : betBox).getBoundingClientRect(), x = box.left + box.width / 2, y = box.top + box.height / 2;
      if (!result.won) {
        sound.lose();
        burst(x, y, ["#7d8796", "#4a5360", "#ff4d4d"], 80, 13);
        series = 0;
      } else {
        if (prize / bet >= app.bigWin()) await bigWin(prize, prize / bet, zoneColor(c), "ставки");
        else { sound.win(); burst(x, y, [zoneColor(c), "#ffcf3f", "#ffffff"], 130, 16); }
        if (chosen) toast(chosen.name, { label: "Выиграно в апгрейде", art: chosen.icon });
        else offer(prize);
      }
      app.setBalance(result.balance);
      api("/api/casino/reveal", "POST").catch(() => {});
    } catch (error) { fail(error); paint(); }
    casino.busy = false;
    [stake, target, goalKind].forEach((node) => { node.disabled = false; });
    go.disabled = !valid();
    app.refresh();
  }

  function offer(won) {
    series += 1;
    go.hidden = true;
    fill(again, el("span", { className: "series" }, series > 1 ? `Серия ${series}: ${num(first)} → ${num(won)}` : `Выиграно ${num(won)}`),
      [2, 3, 5].map((k) => el("button", { type: "button", onclick: () => {
        if (casino.busy) return;
        const [run, begin] = [series, first];
        stake.value = won; factor = k; target.value = up(won * k);
        paint();
        series = run; first = begin;
        spin();
      } }, `Рискнуть ещё: ×${k}`)),
      el("button", { type: "button", className: "quiet", onclick: () => !casino.busy && reset() }, "Забрать"));
  }
  go.onclick = spin;
  fill(board, el("div", { className: "side bet" }, el("small", {}, "Ставлю"), betBox, stake,
    el("div", { className: "chips" }, [["10%", 0.1], ["50%", 0.5], ["Всё", 1]].map(([label, part]) => el("button", { type: "button", onclick: () => {
      if (casino.busy) return;
      stake.value = Math.max(low, tenth(app.state.balance * part)); stake.oninput();
    } }, label)))),
  el("div", { className: "dial" }, canvas, el("div", { className: "dial-text" }, chanceText, hint)),
  el("div", { className: "side goal" }, el("small", {}, "Хочу получить"), goalBox, goalKind, target, multipliers));
  fill(root, el("h1", {}, "Апгрейд"), board, el("div", { className: "controls" }, go, again),
    el("p", { className: "muted" }, "Стрелка в цветной зоне — выигрыш. Целью может быть товар из магазина."),
    el("section", { className: "panel quick-panel" }, el("h2", {}, "Крутить клавишей прямо в игре"),
      el("p", { className: "muted" }, "Нажал клавишу, и апгрейд крутится поверх CS2, меню открывать не надо. Ставка и множитель берутся отсюда."),
      hotkey("Клавиша", "upgrade"), choice("Ставка", "quick.stake_mode", { fixed: "Одна и та же", percent: "Процент от баланса", all: "Весь баланс" }),
      number("Сколько ставить", "quick.stake", { min: low, max: 1e9 }), number("Процент от баланса", "quick.percent", { min: 1, max: 100 }),
      number("Во сколько раз поднять", "quick.factor", { min: 1.1, max: 1000 }), number("Сколько секунд крутить", "quick.seconds", { min: 2, max: 20 }),
      choice("Где показывать", "quick.place", { right: "Справа, над патронами", center: "По центру", custom: "Своё, перетащить по F7" }),
      number("Размер, % высоты экрана", "quick.size", { min: 16, max: 60 }),
      el("p", { className: "muted" }, "Здесь же крутится бесплатный прокрут. Из открытого меню оба показываются крупно по центру."),
      el("div", { className: "controls left" }, el("button", { type: "button", onclick: () => api("/api/casino/quick", "POST").catch(fail) }, "Крутануть сейчас"))));
  target.value = stake.valueAsNumber * 2;
  paint();
  new ResizeObserver(() => { if (!casino.busy) drawDial(canvas, { chance: valid() ? chance() : 0, angle }); }).observe(canvas);
}
