// Экран поверх игры и для OBS. Кнопок нет: всё приходит событиями с сервера.
import { api, audio, burst, el, fill, icon, num, reduced, sound } from "./ui.js";
import { reloadSettings } from "./settings.js";
import { reloadLook } from "./look.js";
import { TICKS, drawDial, zoneColor } from "./upgrade.js";
import { showBlock } from "./blocks.js";
import { clockText, lotColor, playWheel, travelled, verdict } from "./wheel.js";

const $ = (id) => document.getElementById(id);
const mute = new URLSearchParams(location.search).has("mute");
let offset = 0, fun = null, wheel = null, quickId = null, wheelId = null, quickUntil = 0, wheelUntil = 0;
const clock = () => Date.now() / 1000 + offset;
const hush = () => { if (mute) audio.on = false; };
hush();

// По заголовку приложение понимает, показывать ли окно. Пустой экран поверх игры не висит.
function announce() {
  const now = clock();
  if (now >= quickUntil) $("quick").hidden = true;
  if (now >= wheelUntil) $("wheel").hidden = true;
  const want = `stage:${now < quickUntil ? "quick" : now < wheelUntil || fun?.settings.panel ? "fun" : ""}`;
  if (document.title !== want) document.title = want;
}

// ---------- апгрейд по клавише ----------
function quick(spin) {
  const linger = 2.6, end = spin.started + spin.seconds;
  if (quickId === spin.id || clock() > end + 1) return;
  quickId = spin.id;
  quickUntil = end + linger;
  const box = $("quick"), canvas = el("canvas"), big = el("b"), small = el("span"), color = zoneColor(spin.chance);
  big.textContent = `${(spin.chance * 100).toLocaleString("ru-RU", { maximumFractionDigits: 2 })}%`;
  small.textContent = "шанс";
  box.className = "";
  box.style.setProperty("--c", color);
  fill(box, el("div", { className: "dial" }, canvas, el("div", { className: "dial-text" }, big, small)),
    el("div", { className: "quick-bet" }, icon("two-coins"), el("b", {}, num(spin.stake)), el("i", {}, "→"), el("b", { className: "goal-sum" }, num(spin.target))));
  box.hidden = false;
  announce();
  sound.spin();
  const to = 6 + spin.roll - spin.chance / 2;
  let last = -1, before = 0;
  const frame = () => {
    if (quickId !== spin.id || box.hidden) return;
    const t = reduced ? 1 : Math.min(1, Math.max(0, (clock() - spin.started) / spin.seconds)), at = travelled(t, to, spin.ease), speed = at - before;
    before = at;
    const tick = Math.floor(at * TICKS);
    if (tick !== last) { last = tick; sound.tick(); }
    if (t > 0.62) box.classList.add("tense");
    drawDial(canvas, { chance: spin.chance, angle: at, trail: Math.min(0.3, speed * 7), state: t < 1 ? "" : spin.won ? "won" : "lost" });
    if (t < 1) { requestAnimationFrame(frame); return; }
    box.className = spin.won ? "won" : "lost";
    big.textContent = spin.won ? `+${num(spin.win)}` : `−${num(spin.stake)}`;
    small.textContent = spin.won ? "есть!" : "мимо";
    sound.land();
    if (!spin.won) { sound.lose(); return; }
    const area = canvas.getBoundingClientRect(), x = area.left + area.width / 2, y = area.top + area.height / 2;
    if (spin.target / spin.stake >= 5) sound.jackpot(); else sound.win();
    burst(x, y, [color, "#ffcf3f", "#ffffff"], 150, 17);
  };
  requestAnimationFrame(frame);
}

// ---------- колесо ----------
async function spinWheel(spin) {
  const end = spin.started + spin.seconds, linger = fun.settings.linger + (spin.winner && spin.mode !== "bonus" ? 2 : 0);
  if (wheelId === spin.id || clock() > end + 1) return;
  wheelId = spin.id;
  wheelUntil = end + linger;
  wheel?.stop();
  const { settings } = fun, box = $("wheel"), canvas = el("canvas"), name = el("strong"), note = el("span"), said = el("div", { className: "wheel-said" }, note, name);
  note.textContent = { classic: "Крутим", knockout: "Кто вылетит", race: `До ${spin.goal} побед`, bracket: spin.stage, bonus: `${spin.label}: бесплатный прокрут` }[spin.mode];
  const bonus = spin.mode === "bonus";
  // Ленту рисует только оверлей, в OBS вместо неё верхняя половина колеса.
  box.className = `${settings.place}${settings.shape === "full" ? "" : " half"}`;
  for (const [key, value] of Object.entries({ size: settings.size / 100, x: settings.x, y: settings.y })) box.style.setProperty(`--${key}`, value);
  box.style.opacity = settings.opacity;
  said.hidden = !settings.names;
  fill(box, canvas, said);
  box.hidden = false;
  announce();
  sound.spin();
  const mine = wheel = playWheel(canvas, spin, clock, bonus ? "rarity" : settings.skin, (sector) => { name.textContent = sector.name; });
  const seen = await mine.done;
  if (wheel !== mine) return;
  const result = verdict(spin);
  said.className = `wheel-said ${result.big ? "champion" : spin.result}`;
  name.textContent = result.title; note.textContent = result.note;
  if (!seen) return;
  sound.land();
  if (!result.big) { if (spin.result === "out") sound.lose(); else sound.win(); return; }
  sound.jackpot();
  const area = canvas.getBoundingClientRect();
  for (const dx of [0.15, 0.5, 0.85]) burst(area.left + area.width * dx, area.top + area.height / 2, ["#ffcf3f", "#ffffff", "#5b7bff", "#f4484f"], 120, 19);
}

// ---------- аукцион ----------
function auction() {
  const box = $("auction"), { settings, lots, timer } = fun;
  box.hidden = !settings.panel;
  if (box.hidden) return;
  if (clock() < (fun.spin ? fun.spin.started + fun.spin.seconds : 0) && box.firstChild) return; // не выдаём, кто вылетел
  box.className = settings.panel_place;
  box.style.setProperty("--x", settings.panel_x); box.style.setProperty("--y", settings.panel_y);
  const top = lots.filter((lot) => !lot.out).sort((a, b) => b.sum - a.sum || a.id - b.id);
  fill(box, el("div", { className: "auction-time" }), top.slice(0, settings.panel_lots).map((lot, i) =>
    el("div", { className: "auction-lot", c: lotColor(lot.id, settings.skin) }, el("b", {}, i + 1), el("span", {}, lot.name), el("strong", {}, num(lot.sum)))),
    top.length > settings.panel_lots && el("small", {}, `и ещё ${top.length - settings.panel_lots}`));
  drawTime();
}
function drawTime() {
  const node = $("auction").querySelector(".auction-time");
  if (!node || !fun) return;
  const left = fun.timer.running ? fun.timer.until - clock() : fun.timer.left;
  const text = clockText(left);
  if (node.textContent !== text) node.textContent = text;
  node.classList.toggle("hurry", fun.timer.running && left < 30);
}

// ---------- мастерская экрана: те же картинки, что рисует оверлей ----------
const drawnBlocks = new Map();
let screen = null;
function drawBlocks() {
  const now = clock(), seen = new Set();
  for (const block of screen?.on ? screen.blocks : []) {
    if (!(block.show === true || block.show > now)) continue;
    seen.add(block.id);
    let item = drawnBlocks.get(block.id);
    if (!item) { item = { img: el("img", { alt: "" }), key: "" }; drawnBlocks.set(block.id, item); $("blocks").append(item.img); }
    const running = block.type === "timer" && block.data.until, { show, ...rest } = block;
    const key = JSON.stringify(rest) + (running ? Math.ceil(block.data.until - now) : "");
    if (key !== item.key) { item.key = key; showBlock(item.img, block, () => innerHeight, () => innerWidth); }
  }
  for (const [id, item] of drawnBlocks) if (!seen.has(id)) { item.img.remove(); drawnBlocks.delete(id); }
}
async function loadBlocks() { screen = await api("/api/scene/live"); drawBlocks(); }

async function load() {
  await loadBlocks();
  const state = await api("/api/stage");
  offset = state.now - Date.now() / 1000;
  fun = state.fun;
  if (state.quick) quick(state.quick);
  if (fun.spin) spinWheel(fun.spin);
  auction();
  announce();
}
const source = new EventSource("/api/events");
source.onopen = () => load().catch(() => {}); // и после перезапуска приложения
source.onmessage = async (message) => {
  const event = JSON.parse(message.data);
  if (event.now) offset = event.now - Date.now() / 1000;
  try {
    if (event.type === "quick") quick(event.spin);
    else if (event.type === "fun_spin") { fun ??= await api("/api/fun"); fun.spin = event.spin; spinWheel(event.spin); }
    else if (event.type === "bonus_spin") { fun ??= await api("/api/fun"); spinWheel(event.spin); }
    else if (event.type === "fun_time" && fun?.settings.panel) sound.time();
    else if (event.type === "fun") { fun = await api("/api/fun"); auction(); announce(); }
    else if (event.type === "scene" || event.type === "bet") await loadBlocks();
    else if (event.type === "config") { await reloadSettings(); await reloadLook(true); hush(); await load(); }
  } catch { /* сервер перезапускается, EventSource подключится сам */ }
};
let spun = false;
setInterval(() => {
  drawTime(); announce(); drawBlocks();
  const now = Boolean(fun?.spin) && clock() < fun.spin.started + fun.spin.seconds;
  if (spun && !now) auction();
  spun = now;
}, 250);
