// Колесо. Положение считается от времени старта, поэтому меню, игра и OBS крутят его одинаково.
import { reduced, sound } from "./ui.js";

const RARITY = ["#5b7bff", "#ffb224", "#b05cff", "#3fc48a", "#f4484f", "#33b8d6", "#e044d6", "#ff8a3c", "#9db13a"];
const NEON = ["#00e5ff", "#ff3df2", "#b6ff3d", "#ffd23d", "#8d6bff", "#ff5b4d"];
const PEGS = 36, TURN = Math.PI * 2, SIZE = 1000;
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const light = (hex) => { const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)); return 0.299 * r + 0.587 * g + 0.114 * b > 140; };

export function lotColor(id, skin) {
  if (skin === "neon") return NEON[id % NEON.length];
  if (skin === "theme") return [css("--accent"), css("--raised"), css("--muted"), css("--line")][id % 4];
  return RARITY[id % RARITY.length];
}

// Диск рисуется один раз и потом только поворачивается: двести секторов не тормозят игру.
export function makeDisc(sectors, skin) {
  const disc = document.createElement("canvas");
  disc.width = disc.height = SIZE;
  const g = disc.getContext("2d"), c = SIZE / 2, radius = 440, dark = "#12151b";
  g.translate(c, c);
  let from = 0;
  for (const sector of sectors) {
    const color = sector.color || lotColor(sector.id, skin), a = from * TURN - Math.PI / 2, b = a + sector.share * TURN, neon = skin === "neon";
    from += sector.share;
    g.beginPath(); g.moveTo(0, 0); g.arc(0, 0, radius, a, b); g.closePath();
    g.fillStyle = neon ? dark : color; g.fill();
    g.save(); g.clip();
    const shade = g.createRadialGradient(0, 0, 60, 0, 0, radius);
    shade.addColorStop(0, "rgb(0 0 0 / .5)"); shade.addColorStop(0.55, "rgb(0 0 0 / .08)"); shade.addColorStop(1, "rgb(255 255 255 / .06)");
    g.fillStyle = shade; g.fillRect(-c, -c, SIZE, SIZE);
    if (neon) { g.lineWidth = 34; g.strokeStyle = color; g.beginPath(); g.arc(0, 0, radius - 8, a, b); g.stroke(); }
    g.restore();
    if (sectors.length > 1) { g.lineWidth = sectors.length > 60 ? 2 : 5; g.strokeStyle = dark; g.beginPath(); g.moveTo(0, 0); g.lineTo(Math.cos(a) * radius, Math.sin(a) * radius); g.stroke(); }
    const room = sector.share * TURN * radius * 0.72; // высота строки, которая влезет в сектор
    if (room < 13) continue;
    let size = Math.min(50, room * 0.62);
    g.save();
    g.rotate((a + b) / 2);
    g.font = `900 ${size}px ${css("--display")}`;
    g.textAlign = "right"; g.textBaseline = "middle";
    g.fillStyle = neon ? color : light(color) ? "#14110a" : "#ffffff";
    let text = sector.name;
    const long = g.measureText(text).width; // сначала мельчим, потом обрезаем
    if (long > 310) { size = Math.max(size * 0.55, size * 310 / long); g.font = `900 ${size}px ${css("--display")}`; }
    while (text.length > 2 && g.measureText(text).width > 310) text = `${text.replace(/…$/, "").slice(0, -1).trimEnd()}…`;
    g.fillText(text, radius - 34, size * 0.04);
    g.restore();
  }
  return disc;
}

export function drawWheel(canvas, disc, pos, { flick = 0, dim = null } = {}) {
  const size = Math.round(canvas.clientWidth * devicePixelRatio);
  if (!size) return;
  if (canvas.width !== size) canvas.width = canvas.height = size;
  const g = canvas.getContext("2d"), k = size / SIZE, accent = css("--accent");
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, size, size);
  g.setTransform(k, 0, 0, k, size / 2, size / 2);
  g.save(); g.rotate(-pos * TURN); g.drawImage(disc, -SIZE / 2, -SIZE / 2); g.restore();
  if (dim) { // остальное гаснет, сектор под стрелкой остаётся ярким
    g.fillStyle = "rgb(8 10 14 / .68)";
    g.beginPath(); g.arc(0, 0, 440, dim[1], dim[0] + TURN); g.lineTo(0, 0); g.fill();
  }
  g.lineWidth = 30; g.strokeStyle = "#0c0e13"; g.beginPath(); g.arc(0, 0, 455, 0, TURN); g.stroke();
  g.lineWidth = 4; g.strokeStyle = accent; g.beginPath(); g.arc(0, 0, 471, 0, TURN); g.stroke();
  for (let i = 0; i < PEGS; i++) {
    const at = (i / PEGS - pos) * TURN - Math.PI / 2;
    g.fillStyle = i % 3 ? "#8b93a1" : accent;
    g.beginPath(); g.arc(Math.cos(at) * 455, Math.sin(at) * 455, i % 3 ? 5 : 8, 0, TURN); g.fill();
  }
  const hub = g.createRadialGradient(-14, -18, 6, 0, 0, 76);
  hub.addColorStop(0, "#3b414d"); hub.addColorStop(1, "#11141a");
  g.fillStyle = hub; g.beginPath(); g.arc(0, 0, 70, 0, TURN); g.fill();
  g.lineWidth = 5; g.strokeStyle = accent; g.stroke();
  g.fillStyle = accent; // перекрестие прицела вместо логотипа
  for (let i = 0; i < 4; i++) { g.save(); g.rotate(i * TURN / 4); g.fillRect(-3.5, -40, 7, 25); g.restore(); }
  g.save(); // язычок отгибается о штырьки
  g.translate(0, -492); g.rotate(flick * 0.42);
  g.shadowColor = "rgb(0 0 0 / .7)"; g.shadowBlur = 16 * k; g.fillStyle = "#f6f4ee";
  g.beginPath(); g.moveTo(-26, -6); g.lineTo(26, -6); g.lineTo(5, 76); g.lineTo(-5, 76); g.closePath(); g.fill();
  g.restore();
}

export function sectorAt(sectors, pos) {
  let at = ((pos % 1) + 1) % 1;
  for (let i = 0; i < sectors.length; i++) { at -= sectors[i].share; if (at < 0) return i; }
  return sectors.length - 1;
}

// Движение: та же формула, что в motion.py. Разгон, торможение, иногда последний рывок.
const WINDUP = 0.07;
function roll(t, power) {
  const whole = WINDUP / 2 + (1 - WINDUP) / (power + 1);
  if (t < WINDUP) return t * t / (2 * WINDUP) / whole;
  return (WINDUP / 2 + (1 - WINDUP) / (power + 1) * (1 - ((1 - t) / (1 - WINDUP)) ** (power + 1))) / whole;
}
export function travelled(t, turns, ease) {
  if (ease.kind === "crawl") return turns * roll(t, 4.4);
  if (ease.kind === "kick") {
    const nudge = Math.min(ease.nudge, turns), late = Math.max(0, (t - 0.86) / 0.14);
    return (turns - nudge) * roll(Math.min(1, t / 0.88), 2.6) + nudge * late * late * (3 - 2 * late);
  }
  return turns * roll(t, 2.5);
}
export function drawEase(choice) {
  const kinds = ["smooth", "crawl", "kick"], kind = kinds.includes(choice) ? choice : kinds[Math.floor(Math.random() * 3)];
  return { kind, nudge: 0.025 + Math.random() * 0.065 };
}

/** Крутит до конца. clock() — время сервера. Возвращает true, если досмотрели, а не опоздали. */
export function playWheel(canvas, spin, clock, skin, onName) {
  const disc = makeDisc(spin.sectors, skin);
  let peg = null, name = -1, flick = 0, quiet = 0, stopped = false;
  const done = new Promise((finish) => {
    const frame = () => {
      if (stopped || !canvas.isConnected) { finish(false); return; }
      const t = reduced ? 1 : Math.min(1, Math.max(0, (clock() - spin.started) / spin.seconds));
      const pos = spin.roll + spin.turns - travelled(t, spin.turns, spin.ease);
      const at = Math.floor(pos * PEGS), index = sectorAt(spin.sectors, pos);
      if (at !== peg) {
        if (peg !== null) { flick = 1; if (performance.now() - quiet > 45) { quiet = performance.now(); sound.tick(); } }
        peg = at;
      }
      flick *= 0.86;
      if (index !== name) { name = index; onName?.(spin.sectors[index]); }
      if (t < 1) { drawWheel(canvas, disc, pos, { flick }); requestAnimationFrame(frame); return; }
      const start = spin.sectors.slice(0, spin.index).reduce((sum, s) => sum + s.share, 0);
      const angle = (share) => (share - spin.roll) * TURN - Math.PI / 2;
      drawWheel(canvas, disc, spin.roll, { dim: [angle(start), angle(start + spin.sectors[spin.index].share)] });
      finish(clock() - spin.started - spin.seconds < 1.5);
    };
    frame();
  });
  return { done, stop: () => { stopped = true; } };
}

export function verdict(spin) {
  if (spin.mode === "bonus") return { title: spin.name, note: spin.label, big: true };
  if (spin.winner) return { title: spin.winner, note: { classic: "Выпало", bracket: "Чемпион" }[spin.mode] || "Победитель", big: true };
  if (spin.result === "out") return { title: spin.name, note: `Выбывает. Осталось ${spin.left}`, big: false };
  if (spin.result === "pass") return { title: spin.name, note: "Проходит дальше", big: false };
  return { title: spin.name, note: `Побед: ${spin.wins} из ${spin.goal}`, big: false };
}
export const clockText = (seconds) => {
  const s = Math.max(0, Math.ceil(seconds)), h = Math.floor(s / 3600), pad = (n) => String(n).padStart(2, "0");
  return `${h ? `${h}:` : ""}${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`;
};
