// Мины на клавиатуре C4. Где бомбы, знает только сервер; сюда они приходят, когда партия закончена.
import { api, burst, el, fail, fill, icon, num, reduced, sound, tenth, wait } from "./ui.js";
import { app, bigWin, casino } from "./casino.js";

const LABELS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"];
// Центры кнопок и огоньков в координатах картинки 345 на 444.
const COLUMNS = [139.6, 170.1, 200.6], ROWS = [249.2, 278.4, 306.9, 336.2], LEDS = [184, 201, 217.2];
const times = (x) => `×${x.toLocaleString("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
let lastStake = 100, lastBombs = 3;

export async function minesView(root) {
  let info = await api("/api/mines"), result = null, beeper = null;
  const keys = LABELS.map((label, i) => {
    const key = el("button", { type: "button", className: "key", "aria-label": `Кнопка ${label}`, onclick: () => press(i) }, label);
    key.style.left = `${COLUMNS[i % 3] / 3.45 - 3.85}%`;
    key.style.top = `${ROWS[Math.floor(i / 3)] / 4.44 - 2.97}%`;
    return key;
  });
  const leds = LEDS.map((x) => { const led = el("i", { className: "led" }); led.style.left = `${x / 3.45 - 1.85}%`; return led; });
  const left = el("span"), right = el("span"), lcd = el("div", { className: "lcd", role: "status" }, left, right);
  const bomb = el("div", { className: "c4" }, el("div", { className: "c4-in" }, el("img", { src: `/api/art/c4?${Date.now()}`, alt: "", draggable: false }), lcd, leds, keys));
  const side = el("div", { className: "panel form" });

  const show = (a, b, state = "") => { lcd.className = `lcd ${state}`; fill(left, a); fill(right, b); };
  const money = (value) => [`+${num(value)}`, icon("coins-pile")];

  // Писк ускоряется с каждой открытой кнопкой.
  const tick = () => {
    clearTimeout(beeper);
    if (!root.isConnected || !info.game) return;
    const { opened, ladder } = info.game, heat = opened.length / ladder.length;
    if (document.visibilityState === "visible" && !casino.busy) {
      sound.beep(heat > 0.5);
      leds.forEach((led) => led.classList.add("on"));
      setTimeout(() => leds.forEach((led) => led.classList.remove("on")), 90);
    }
    beeper = setTimeout(tick, 1500 - heat * 1250);
  };

  function draw() {
    const game = info.game;
    bomb.classList.toggle("playing", !!game);
    keys.forEach((key, i) => {
      const open = (game || result)?.opened.includes(i), mine = !game && result?.cells.includes(i);
      key.className = `key${open ? " safe" : ""}${mine ? " bomb" : ""}${mine && result.hit === i ? " hit" : ""}`;
      key.disabled = !game || open;
      fill(key, mine ? icon("time-bomb") : LABELS[i]);
    });
    if (game) {
      const k = game.opened.length;
      show(k ? times(info.ladders[game.bombs][k - 1]) : "ВЗВЕДЕНА", k ? money(game.payout) : num(game.stake), k ? "hot" : "");
      const cash = el("button", { type: "button", className: "primary big", disabled: !k, onclick: take }, k ? `Забрать ${num(game.payout)}` : "Нажмите кнопку на C4");
      fill(side, el("h2", {}, `Бомб: ${game.bombs}, ставка ${num(game.stake)}`),
        el("div", { className: "ladder", role: "list", "aria-label": "Выигрыш за каждую кнопку" }, game.ladder.map((value, i) =>
          el("span", { className: i < k ? "done" : i === k ? "next" : "", role: "listitem" }, num(value)))), cash);
      return;
    }
    setup();
  }

  function setup() {
    const stake = el("input", { type: "number", min: info.min_stake, step: "any", required: true, value: Math.max(info.min_stake, lastStake) });
    const bombs = el("input", { type: "range", min: 1, max: 11, value: lastBombs });
    const count = el("output"), ladder = el("div", { className: "ladder" });
    const paint = () => {
      lastBombs = bombs.valueAsNumber; lastStake = stake.valueAsNumber || info.min_stake;
      count.textContent = bombs.value;
      fill(ladder, info.ladders[lastBombs].map((x) => el("span", {}, times(x))));
      if (!result) show("C4", num(lastStake));
    };
    bombs.oninput = stake.oninput = paint;
    const set = (value) => { stake.value = Math.max(info.min_stake, tenth(value)); paint(); };
    fill(side, el("form", { className: "form", onsubmit: start },
      el("label", {}, `Ставка, не меньше ${num(info.min_stake)}`, stake),
      el("div", { className: "chips" }, [["½", () => stake.valueAsNumber / 2], ["×2", () => stake.valueAsNumber * 2], ["10%", () => app.state.balance * 0.1], ["Всё", () => app.state.balance]]
        .map(([label, value]) => el("button", { type: "button", onclick: () => set(Math.min(value(), app.state.balance)) }, label))),
      el("label", { className: "line" }, el("span", {}, "Бомб под кнопками"), bombs, count),
      el("div", {}, el("p", { className: "muted" }, "Множитель за каждую чистую кнопку"), ladder),
      el("button", { className: "primary big" }, "Взвести C4")));
    paint();
  }

  // Повторный клик во время анимации не должен отправить второй запрос.
  async function act(run) {
    if (casino.busy) return;
    casino.busy = true;
    try { await run(); } catch (error) { fail(error); info = await api("/api/mines").catch(() => info); draw(); }
    casino.busy = false;
    api("/api/casino/reveal", "POST").catch(() => {});
    app.refresh();
  }

  function start(event) {
    event.preventDefault();
    act(async () => {
      info = await api("/api/mines/start", "POST", { stake: lastStake, bombs: lastBombs });
      result = null;
      bomb.classList.remove("burnt");
      app.setBalance(info.balance);
      sound.start();
      draw();
      tick();
    });
  }

  function press(cell) {
    act(async () => {
      sound.press();
      const answer = await api("/api/mines/press", "POST", { cell });
      if (answer.result === "safe") {
        info = answer;
        sound.safe(answer.game.opened.length);
        draw();
        const box = keys[cell].getBoundingClientRect();
        burst(box.left + box.width / 2, box.top + box.height / 2, ["#7ac34c", "#d6ffb8"], 14, 6);
        return;
      }
      await finish(answer, cell);
    });
  }
  const take = () => act(async () => finish(await api("/api/mines/cash", "POST"), null));

  async function finish(answer, hit) {
    clearTimeout(beeper);
    info = { ...info, game: null };
    result = { ...answer, hit };
    const box = bomb.getBoundingClientRect(), x = box.left + box.width / 2, y = box.top + box.height * 0.6;
    if (answer.result === "boom") {
      // Короткая тишина перед взрывом: кнопка уже горит красным.
      keys[hit].className = "key bomb hit";
      leds.forEach((led) => led.classList.add("on"));
      sound.beep(true);
      await wait(reduced ? 0 : 420);
      sound.boom();
      if (!reduced) {
        const blast = el("i", { className: "blast" });
        bomb.append(blast);
        setTimeout(() => blast.remove(), 1100);
        document.getElementById("view").animate(Array.from({ length: 16 }, (_, i) => ({ transform: `translate(${(Math.random() - 0.5) * (34 - i * 2)}px, ${(Math.random() - 0.5) * (34 - i * 2)}px)` })), { duration: 700 });
        burst(x, y, ["#ff6a1f", "#ffd27a", "#3a2a20", "#8d6c3c"], 170, 22);
      }
      bomb.classList.add("burnt");
      leds.forEach((led) => led.classList.remove("on"));
      draw();
      show("ВЗРЫВ", `−${num(answer.stake)}`, "dead");
      await wait(reduced ? 0 : 500);
    } else {
      leds.forEach((led) => led.classList.add("ok"));
      setTimeout(() => leds.forEach((led) => led.classList.remove("ok")), 2500);
      sound.defuse();
      draw();
      show("СНЯТА", money(answer.win), "hot");
      const ratio = answer.win / answer.stake;
      if (ratio >= app.bigWin()) await bigWin(answer.win, ratio, "#8be05a", "ставки");
      else burst(x, y, ["#7ac34c", "#ffcf3f", "#ffffff"], 90);
    }
    app.setBalance(answer.balance);
  }

  fill(root, el("h1", {}, "C4"), el("p", { className: "muted lead" }, `Открывайте чистые кнопки и заберите выигрыш, пока не нажали на бомбу. Бомбы разложены до первого нажатия и не двигаются. Маржа ${info.margin}%.`),
    el("div", { className: "c4-board" }, bomb, side));
  draw();
  tick();
}
