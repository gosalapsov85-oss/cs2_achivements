// Общие помощники: DOM, API, иконки, звук и частицы.
export const icons = await (await fetch("/static/icons.json")).json();
export const num = (n) => Number(n).toLocaleString("ru-RU");
export const tenth = (n) => Math.floor(n * 10 + 1e-6) / 10; // кредиты считаются с точностью до 0,1
export const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
export const fx = { amount: 1 }; // сколько монет и искр, задаётся в «Виде»
export const wait = (ms) => new Promise((done) => setTimeout(done, ms));

// Названия и ники вводят люди, поэтому строки вставляются только как текст.
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "c") node.style.setProperty("--c", value);
    else if (key.startsWith("aria-")) node.setAttribute(key, value);
    else if (value !== undefined) node[key] = value;
  }
  node.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

// В отличие от replaceChildren пропускает null и false.
export function fill(root, ...children) {
  root.replaceChildren(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
}

export function icon(name, className = "icon") {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 512 512");
  svg.setAttribute("class", className);
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", icons[name] || icons.coins);
  svg.append(path);
  return svg;
}

export async function api(url, method = "GET", body) {
  const response = await fetch(url, {
    method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Ошибка ${response.status}`);
  return data;
}

export function toast(title, { text = "", label = "", color = "var(--accent)", art = null, ms = 5000 } = {}) {
  const node = el("div", { className: "toast", c: color },
    art && el("div", { className: "toast-art" }, icon(art)),
    el("div", { className: "toast-body" }, label && el("small", {}, label), el("strong", {}, title), text && el("p", {}, text)));
  const box = document.getElementById("toasts");
  box.append(node);
  while (box.children.length > 3) box.firstChild.remove();
  setTimeout(() => node.remove(), ms);
}
export const fail = (error) => toast(error.message, { color: "var(--bad)", ms: 4000 });

// Второе нажатие подтверждает: покупку и удаление не отменить.
export function confirmButton(label, question, action, className = "") {
  let timer = null;
  const button = el("button", { type: "button", className }, label);
  const calm = () => { clearTimeout(timer); timer = null; button.textContent = label; button.classList.remove("armed"); };
  button.onclick = () => {
    if (timer) { calm(); action(); return; }
    button.textContent = question;
    button.classList.add("armed");
    timer = setTimeout(calm, 3000);
  };
  return button;
}

export function iconPicker(names, value) {
  const box = el("div", { className: "icon-picker", role: "radiogroup" });
  box.setAttribute("aria-label", "Иконка");
  names.forEach((name) => {
    const input = el("input", { type: "radio", name: "icon", value: name, checked: name === value });
    input.setAttribute("aria-label", name);
    box.append(el("label", {}, input, icon(name)));
  });
  return box;
}

// ---------- звук: записи из sounds/, какая на какое действие — в настройках ----------
export const audio = { on: true, volume: 0.6, chosen: {}, files: {}, ctx: null };
const loaded = new Map();
const context = () => { audio.ctx ??= new AudioContext(); if (audio.ctx.state === "suspended") audio.ctx.resume(); return audio.ctx; };
function load(file) {
  if (!loaded.has(file)) {
    loaded.set(file, fetch(`/sounds/${file}.wav`).then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error("Звук не найден"))))
      .then((raw) => context().decodeAudioData(raw)).catch(() => { loaded.delete(file); return null; }));
  }
  return loaded.get(file);
}
export const useFiles = (view) => { audio.files = Object.fromEntries([...view.groups.flatMap((g) => g.items), ...view.own].map((item) => [item.id, item.files])); };
export function useSounds(chosen) { // выбранное загружаем заранее: щелчок не должен опоздать
  audio.chosen = chosen;
  for (const { file } of Object.values(chosen)) if (file) (audio.files[file] || [file]).forEach(load);
}
let preview = null;
export async function playFile(sound, volume = 100, rate = 1, alone = false) {
  if (!sound || !audio.volume) return;
  const files = audio.files[sound] || [sound], asked = performance.now();
  const buffer = await load(files[Math.floor(Math.random() * files.length)]);
  if (!buffer || performance.now() - asked > (alone ? 5000 : 250)) return; // опоздавший звук хуже тишины
  const ctx = context(), source = ctx.createBufferSource(), gain = ctx.createGain();
  if (alone) { preview?.stop(); preview = source; }
  source.buffer = buffer;
  source.playbackRate.value = rate;
  gain.gain.value = audio.volume * volume / 100;
  source.connect(gain).connect(ctx.destination);
  source.start();
}
const act = (action, rate) => { const item = audio.chosen[action]; if (audio.on && item) playFile(item.file, item.volume, rate); };
export const sound = {
  ...Object.fromEntries(["tick", "spin", "case", "land", "arm", "press", "beep", "heart", "defuse", "boom", "lose", "win", "jackpot", "buy", "time", "click"].map((name) => [name, () => act(name)])),
  safe: (step) => act("safe", 1.05 ** (step - 1)), // каждая следующая кнопка чуть выше тоном
};

// ---------- частицы ----------
const canvas = document.getElementById("fx");
let bits = [], running = false;
export function burst(x, y, colors, count = 70, power = 13) {
  if (reduced) return;
  count = Math.round(count * fx.amount);
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2, speed = (0.25 + Math.random()) * power;
    bits.push({ x, y, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed - power * 0.4, g: 0.34, life: 1,
      fade: 0.008 + Math.random() * 0.012, size: 3 + Math.random() * 6, color: colors[i % colors.length], spin: Math.random() * 6 });
  }
  play();
}
export function coinRain(ms = 3200) {
  if (reduced) return;
  const end = performance.now() + ms;
  const drop = () => {
    for (let i = 0; i < 5 * fx.amount; i++) bits.push({ x: Math.random() * innerWidth, y: -30, vx: (Math.random() - 0.5) * 2, vy: 4 + Math.random() * 6,
      g: 0.16, life: 1, fade: 0.004, size: 11 + Math.random() * 11, coin: true, spin: Math.random() * 6 });
    play();
    if (performance.now() < end) setTimeout(drop, 40);
  };
  drop();
}
function play() {
  if (running) return;
  running = true;
  canvas.width = innerWidth; canvas.height = innerHeight;
  const g = canvas.getContext("2d");
  const frame = () => {
    g.clearRect(0, 0, canvas.width, canvas.height);
    bits = bits.filter((b) => (b.life -= b.fade) > 0 && b.y < canvas.height + 40);
    for (const b of bits) {
      b.x += b.vx; b.y += b.vy; b.vy += b.g; b.vx *= 0.985; b.spin += 0.14;
      g.save();
      g.globalAlpha = Math.min(1, b.life * 2);
      g.translate(b.x, b.y);
      if (b.coin) {
        g.scale(Math.abs(Math.cos(b.spin)) * 0.9 + 0.1, 1);
        g.fillStyle = "#c98a12"; g.beginPath(); g.arc(0, 0, b.size, 0, 7); g.fill();
        g.fillStyle = "#ffcf3f"; g.beginPath(); g.arc(0, 0, b.size * 0.78, 0, 7); g.fill();
      } else {
        g.rotate(b.spin); g.fillStyle = b.color; g.fillRect(-b.size / 2, -b.size / 4, b.size, b.size / 2);
      }
      g.restore();
    }
    if (bits.length) requestAnimationFrame(frame);
    else { running = false; g.clearRect(0, 0, canvas.width, canvas.height); }
  };
  requestAnimationFrame(frame);
}

export function countUp(node, to, ms = 900, prefix = "") {
  if (reduced) { node.textContent = prefix + num(to); return; }
  const start = performance.now();
  const step = (now) => {
    const t = Math.min(1, (now - start) / ms);
    node.textContent = prefix + num(t < 1 ? Math.round(to * (1 - (1 - t) ** 3)) : to);
    if (t < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
