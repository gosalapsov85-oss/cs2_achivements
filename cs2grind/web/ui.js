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

// ---------- звук: всё синтезируется, файлов нет ----------
export const audio = { on: true, volume: 0.6, ctx: null };
function note(freq, start, length, { type = "sine", gain = 0.3, slide = 0 } = {}) {
  if (!audio.on || !audio.volume) return;
  audio.ctx ??= new AudioContext();
  const { ctx } = audio, at = ctx.currentTime + start;
  const osc = ctx.createOscillator(), amp = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, at);
  if (slide) osc.frequency.exponentialRampToValueAtTime(slide, at + length);
  amp.gain.setValueAtTime(0.0001, at);
  amp.gain.exponentialRampToValueAtTime(gain * audio.volume, at + 0.006);
  amp.gain.exponentialRampToValueAtTime(0.0001, at + length);
  osc.connect(amp).connect(ctx.destination);
  osc.start(at);
  osc.stop(at + length + 0.02);
}
function rumble(length) {
  if (!audio.on || !audio.volume) return;
  audio.ctx ??= new AudioContext();
  const { ctx } = audio, buffer = ctx.createBuffer(1, ctx.sampleRate * length, ctx.sampleRate), data = buffer.getChannelData(0);
  for (let i = 0; i < data.length; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / data.length) ** 2.5;
  const source = ctx.createBufferSource(), low = ctx.createBiquadFilter(), amp = ctx.createGain();
  source.buffer = buffer;
  low.type = "lowpass";
  low.frequency.setValueAtTime(5000, ctx.currentTime);
  low.frequency.exponentialRampToValueAtTime(120, ctx.currentTime + length);
  amp.gain.value = 0.9 * audio.volume;
  source.connect(low).connect(amp).connect(ctx.destination);
  source.start();
}
export const sound = {
  tick: () => note(1500, 0, 0.035, { type: "square", gain: 0.09, slide: 700 }),
  start: () => { note(90, 0, 0.35, { type: "sawtooth", gain: 0.2, slide: 340 }); },
  land: () => { note(170, 0, 0.3, { gain: 0.6, slide: 50 }); note(900, 0, 0.12, { type: "triangle" }); },
  beep: (high) => note(high ? 2350 : 1950, 0, 0.07, { type: "square", gain: 0.12 }),
  press: () => { note(420, 0, 0.05, { type: "square", gain: 0.12 }); },
  safe: (step) => { note(620 * 1.09 ** step, 0, 0.16, { type: "triangle", gain: 0.4 }); note(930 * 1.09 ** step, 0.06, 0.22, { type: "triangle", gain: 0.3 }); },
  heart: () => { note(62, 0, 0.14, { gain: 0.8 }); note(55, 0.16, 0.16, { gain: 0.6 }); },
  defuse: () => [880, 1175, 1568].forEach((f, i) => note(f, i * 0.09, 0.3, { type: "square", gain: 0.12 })),
  boom: () => { rumble(1.7); note(130, 0, 1.2, { gain: 0.9, slide: 28 }); note(60, 0.05, 1.5, { type: "sawtooth", gain: 0.3, slide: 24 }); },
  lose: () => { note(240, 0.05, 0.3, { type: "triangle", slide: 120 }); },
  win: () => [523, 659, 784, 1047].forEach((f, i) => note(f, i * 0.08, 0.45, { type: "triangle" })),
  big: () => {
    [392, 523, 659, 784, 1047, 1319].forEach((f, i) => note(f, i * 0.1, 1.1, { type: "triangle", gain: 0.35 }));
    [98, 131].forEach((f, i) => note(f, i * 0.3, 1.2, { type: "sawtooth", gain: 0.2 }));
    for (let i = 0; i < 26; i++) note(1800 + Math.random() * 1800, 0.7 + i * 0.07, 0.12, { gain: 0.1 });
  },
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
