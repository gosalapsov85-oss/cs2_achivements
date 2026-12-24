// Мастерская экрана: блоки поверх игры, которые ставят мышью. Сохраняется каждое изменение.
import { api, confirmButton, el, fail, fill, toast } from "./ui.js";
import { hotkey } from "./settings.js";
import { placeBlock, showBlock } from "./blocks.js";

let data = null, page = null, stage = null, inspector = null, picked = null, night = false, drag = null;
const nodes = new Map();
const SNAP = 7;
const height = () => stage.clientHeight, width = () => stage.clientWidth;
const current = () => data.blocks.find((b) => b.id === picked);

async function act(url, method = "POST", body = {}) {
  try { take(await api(`/api/scene/${url}`, method, body)); return true; } catch (error) { fail(error); return false; }
}
function take(next) {
  data = next;
  if (next.added) picked = next.added;
  if (!current()) picked = null;
  draw();
}

// ---------- сцена ----------
const keyOf = ({ x, y, show, ...rest }) => JSON.stringify(rest) + (rest.type === "timer" && rest.data.until ? Math.ceil(rest.data.until - Date.now() / 1000) : "");
function drawStage() {
  stage.classList.toggle("off", !data.on);
  stage.querySelector("p").hidden = data.blocks.length > 0;
  for (const [id, node] of nodes) if (!data.blocks.some((b) => b.id === id)) { node.button.remove(); nodes.delete(id); }
  for (const block of data.blocks) {
    let node = nodes.get(block.id);
    if (!node) {
      const img = el("img", { alt: "", draggable: false });
      node = { img, key: "", button: el("button", { type: "button" }, img) };
      node.button.onpointerdown = (event) => grab(event, block.id);
      node.button.onkeydown = (event) => nudge(event, block.id);
      node.button.onfocus = () => { if (!drag) pick(block.id); };
      nodes.set(block.id, node);
      stage.append(node.button);
    }
    node.block = block;
    node.button.setAttribute("aria-label", `${data.types[block.type].title}, двигать стрелками`);
    node.button.setAttribute("aria-pressed", block.id === picked);
    const key = keyOf(block);
    if (key !== node.key) { node.key = key; showBlock(node.img, block, height, width, node.button); }
    else if (drag?.id !== block.id) placeBlock(node.img, block, height, width, node.button);
  }
}
function pick(id) {
  if (picked === id) return;
  picked = id;
  drawStage(); drawInspector();
}

// Прилипает к краям, середине и соседним блокам. Shift отключает.
function snap(left, top, w, h, id) {
  const lines = { x: [[0, 0], [width() / 2, 0.5], [width(), 1]], y: [[0, 0], [height() / 2, 0.5], [height(), 1]] };
  for (const [other, { button }] of nodes) {
    if (other === id) continue;
    const { offsetLeft: x, offsetTop: y, offsetWidth: bw, offsetHeight: bh } = button;
    lines.x.push([x, 0], [x + bw / 2, 0.5], [x + bw, 1], [x + bw, 0], [x, 1]);
    lines.y.push([y, 0], [y + bh / 2, 0.5], [y + bh, 1], [y + bh, 0], [y, 1]);
  }
  const near = (list, start, size) => {
    let best = null;
    for (const [line, part] of list) {
      const gap = line - (start + size * part);
      if (Math.abs(gap) < SNAP && (!best || Math.abs(gap) < Math.abs(best.gap))) best = { gap, line };
    }
    return best;
  };
  return { x: near(lines.x, left, w), y: near(lines.y, top, h) };
}
function guides(x, y) {
  stage.querySelectorAll(".blocks-guide").forEach((n) => n.remove());
  if (x) stage.append(Object.assign(el("i", { className: "blocks-guide" }), { style: `left:${Math.min(x.line, width() - 1)}px;top:0;width:1px;height:100%` }));
  if (y) stage.append(Object.assign(el("i", { className: "blocks-guide" }), { style: `top:${Math.min(y.line, height() - 1)}px;left:0;height:1px;width:100%` }));
}
function grab(event, id) {
  if (event.button) return;
  const { button } = nodes.get(id), box = button.getBoundingClientRect();
  drag = { id, dx: event.clientX - box.left, dy: event.clientY - box.top, moved: false };
  pick(id);
  button.setPointerCapture(event.pointerId);
  button.onpointermove = (move) => {
    const area = stage.getBoundingClientRect(), w = button.offsetWidth, h = button.offsetHeight;
    let left = move.clientX - area.left - drag.dx, top = move.clientY - area.top - drag.dy;
    if (!drag.moved && Math.hypot(left - button.offsetLeft, top - button.offsetTop) < 3) return;
    drag.moved = true;
    const near = move.shiftKey ? {} : snap(left, top, w, h, id);
    left += near.x?.gap || 0; top += near.y?.gap || 0;
    guides(near.x, near.y);
    left = Math.min(Math.max(0, left), Math.max(0, width() - w)); top = Math.min(Math.max(0, top), Math.max(0, height() - h));
    button.style.left = `${left}px`; button.style.top = `${top}px`;
    drag.x = left / Math.max(1, width() - w); drag.y = top / Math.max(1, height() - h);
  };
  button.onpointerup = button.onpointercancel = () => {
    button.onpointermove = button.onpointerup = button.onpointercancel = null;
    guides();
    const { moved, x, y } = drag;
    drag = null;
    if (moved) act(`blocks/${id}`, "PATCH", { x, y });
  };
}
let nudgeTimer = null;
function nudge(event, id) {
  const move = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
  if (event.key === "Delete") { act(`blocks/${id}`, "DELETE"); return; }
  if (!move) return;
  event.preventDefault();
  const { block, img, button } = nodes.get(id), step = event.shiftKey ? 0.02 : 0.002;
  block.x = Math.min(1, Math.max(0, block.x + move[0] * step)); block.y = Math.min(1, Math.max(0, block.y + move[1] * step));
  placeBlock(img, block, height, width, button);
  clearTimeout(nudgeTimer);
  nudgeTimer = setTimeout(() => act(`blocks/${id}`, "PATCH", { x: block.x, y: block.y }), 250);
}

// ---------- настройки блока ----------
function field(block, item) {
  const id = block.id;
  let timer = null;
  const save = (value, delay = 0) => { clearTimeout(timer); timer = setTimeout(() => act(`blocks/${id}`, "PATCH", { [item.key]: value }), delay); };
  const line = (...inputs) => el("label", { className: "line" }, el("span", {}, item.label), inputs);
  const value = block[item.key];
  if (item.kind === "toggle") {
    const input = el("input", { type: "checkbox", className: "switch", checked: value });
    input.onchange = () => save(input.checked);
    return line(input);
  }
  if (item.kind === "choice") {
    const input = el("select", {}, Object.entries(item.options).map(([k, t]) => el("option", { value: k, selected: k === String(value) }, t)));
    input.onchange = () => save(input.value);
    return line(input);
  }
  if (item.kind === "color") {
    const input = el("input", { type: "color", value });
    input.oninput = () => save(input.value, 120);
    return line(input);
  }
  if (item.kind === "text") {
    const input = el("input", { type: "text", value, maxLength: item.max });
    input.oninput = () => save(input.value, 250);
    return line(input);
  }
  if (item.max <= 400) {
    const out = el("output", {}, value), input = el("input", { type: "range", min: item.min, max: item.max, step: item.step, value });
    input.oninput = () => { out.textContent = input.value; save(input.valueAsNumber, 80); };
    return line(input, out);
  }
  const input = el("input", { type: "number", min: item.min, max: item.max, step: item.step, value });
  input.onchange = () => save(input.valueAsNumber);
  return line(input);
}
const press = (block, label, action, value = 1, className = "") => el("button", { type: "button", className, onclick: () => act(`blocks/${block.id}/act`, "POST", { action, value }) }, label);
function buttons(block) {
  return {
    series: () => [press(block, "Мы +1", "us"), press(block, "Мы −1", "us", -1), press(block, "Они +1", "them"), press(block, "Они −1", "them", -1), press(block, "Новая серия", "reset")],
    counter: () => [press(block, "+1", "add"), press(block, "−1", "add", -1), press(block, "Обнулить", "reset")],
    challenge: () => [press(block, "+1", "add"), press(block, "−1", "add", -1), press(block, "Начать заново", "reset")],
    timer: () => [press(block, "Пуск или пауза", "toggle"), press(block, "Сначала", "reset")],
    alive: () => [["us", "Наши"], ["them", "Враги"]].map(([side, title]) => el("div", { className: "blocks-alive" }, title,
      el("button", { type: "button", "aria-label": `${title}: минус`, onclick: () => act("alive", "POST", { side, step: -1 }) }, "−"),
      el("button", { type: "button", "aria-label": `${title}: плюс`, onclick: () => act("alive", "POST", { side, step: 1 }) }, "+"))),
    image: () => {
      const input = el("input", { type: "file", accept: "image/png,image/jpeg,image/webp,image/gif", hidden: true });
      input.onchange = async () => {
        if (!input.files[0]) return;
        try {
          const response = await fetch("/api/scene/image", { method: "PUT", body: input.files[0] }), answer = await response.json();
          if (!response.ok) throw new Error(answer.error);
          await act(`blocks/${block.id}`, "PATCH", { file: answer.file });
        } catch (error) { fail(error); }
      };
      return [el("button", { type: "button", className: "primary", onclick: () => input.click() }, "Выбрать картинку или гифку"), input];
    },
  }[block.type]?.() || [];
}
const NOTES = {
  alive: "Твои киллы и смерть считаются сами, в начале раунда всё сбрасывается. Чужих киллов игра игроку не сообщает: их отмечай клавишами. Если ты наблюдатель, всё считается само.",
  series: "Матч, который закончился при запущенном приложении, засчитается сам. Поправить можно кнопками.",
  score: "Нужен идущий соревновательный матч, сейчас показан пример.",
  bet: "Появляется, когда ставка открыта или сделана. Сейчас показан пример.",
};
function drawInspector() {
  const block = current();
  if (!block) {
    fill(inspector, el("h2", {}, "Блок не выбран"), el("p", { className: "muted" }, "Нажми на блок, чтобы настроить его. Двигать можно мышью или стрелками, Shift отключает прилипание, Delete убирает блок."));
    return;
  }
  const info = data.types[block.type], look = info.fields.slice(-10), own = info.fields.slice(0, -10).filter((f) => f.key !== "file");
  const lonely = block.type === "image" ? ["size", "opacity", "when"] : null;
  fill(inspector, el("h2", {}, info.title), NOTES[block.type] && el("p", { className: "muted lead" }, NOTES[block.type]),
    el("div", { className: "chips" }, buttons(block)),
    el("div", { className: "blocks-fields" }, [...own, ...look].filter((f) => !lonely || lonely.includes(f.key)).map((f) => field(block, f))),
    el("div", { className: "chips" }, press(block, "Сделать копию", "copy"), el("button", { type: "button", className: "quiet", onclick: () => act(`blocks/${block.id}`, "DELETE") }, "Убрать блок")));
}

// ---------- сцены ----------
function drawScenes(box) {
  const name = el("input", { type: "text", maxLength: 40, placeholder: "Название сцены", "aria-label": "Название сцены", value: data.current });
  const file = el("input", { type: "file", accept: ".json,application/json", hidden: true });
  file.onchange = async () => {
    if (!file.files[0]) return;
    let scene;
    try { scene = JSON.parse(await file.files[0].text()); } catch { fail(new Error("Это не файл сцены")); return; }
    if (await act("import", "POST", scene)) toast("Сцена загружена");
  };
  fill(box, el("h2", {}, "Сцены"),
    el("p", { className: "muted" }, "Готовые раскладки. То, что было на экране, сохранится как «Прошлая сцена»."),
    el("div", { className: "chips" }, data.presets.map((title) => el("button", { type: "button", onclick: () => act("preset", "POST", { name: title }) }, title))),
    el("div", { className: "blocks-scenes" }, data.saved.map((title) => {
      const open = el("button", { type: "button", onclick: () => act("load", "POST", { name: title }) }, title);
      open.setAttribute("aria-pressed", title === data.current);
      return el("div", {}, open, confirmButton("Удалить", "Точно?", () => act("forget", "POST", { name: title }), "quiet"));
    })),
    el("form", { className: "blocks-save", onsubmit: (event) => { event.preventDefault(); act("save", "POST", { name: name.value }); } }, name, el("button", { className: "primary" }, "Сохранить")),
    el("div", { className: "chips blocks-share" }, el("a", { className: "button", href: "/api/scene/export", download: "cs2-scene.json", onclick: () => toast("Файл сцены в «Загрузках»") }, "Поделиться файлом"),
      el("button", { type: "button", onclick: () => file.click() }, "Открыть чужую"), file));
}

function draw() {
  if (!page?.isConnected) return;
  drawStage();
  const typing = inspector.contains(document.activeElement) && inspector.dataset.id === String(picked);
  if (!typing) { inspector.dataset.id = picked; drawInspector(); }
  const scenes = page.querySelector(".blocks-list");
  const key = JSON.stringify([data.saved, data.current]);
  if (scenes.dataset.key !== key) { scenes.dataset.key = key; drawScenes(scenes); }
}

export async function screenView(root) {
  data = await api("/api/scene");
  page = root;
  nodes.clear();
  if (!current()) picked = null;
  const on = el("input", { type: "checkbox", className: "switch", checked: data.on });
  on.onchange = () => act("on", "POST", { value: on.checked });
  // Примерно так стоит интерфейс CS2 на 16:9: чтобы было видно, что закроет блок.
  const game = [["Счёт", 34, 0.8, 32, 7], ["Радар", 1, 1.5, 15, 26], ["Киллфид", 80, 6, 19, 13], ["Здоровье", 30, 92, 13, 6], ["Патроны", 57, 92, 13, 6]];
  stage = el("div", { className: `blocks-stage${night ? " night" : ""}` }, game.map(([title, x, y, w, h]) => {
    const node = el("div", { className: "blocks-game" }, title);
    node.style.cssText = `left:${x}%;top:${y}%;width:${w}%;height:${h}%`;
    return node;
  }), el("p", {}, "Добавь блок сверху или возьми готовую сцену"));
  stage.style.setProperty("--ratio", Math.min(3.6, Math.max(1.2, window.screen.width / window.screen.height)) || 1.7778);
  stage.onpointerdown = (event) => { if (event.target === stage) pick(null); };
  inspector = el("section", { className: "panel" });
  const list = el("section", { className: "panel blocks-list" });
  fill(root, el("div", { className: "title-row" }, el("h1", {}, "Мастерская экрана"),
    el("div", { className: "chips" }, el("button", { type: "button", onclick: () => { night = !night; stage.classList.toggle("night", night); } }, "Светлая или тёмная карта"), el("label", { className: "line" }, el("span", {}, "Показывать в игре"), on))),
    el("div", { className: "chips blocks-add" }, Object.entries(data.types).map(([type, info]) => el("button", { type: "button", onclick: () => act("blocks", "POST", { type }) }, `+ ${info.title}`))),
    stage, el("div", { className: "blocks-under" }, inspector, el("div", {}, list,
      el("section", { className: "panel" }, el("h2", {}, "Клавиши в игре"), hotkey("Минус наш живой", "ally_down"), hotkey("Минус живой враг", "enemy_down"), hotkey("Счётчик +1", "counter"), hotkey("Следующая сцена", "next_scene"),
        el("p", { className: "muted" }, "Для OBS добавь браузерный источник 1920×1080 с адресом этой страницы и путём /stage?mute=1.")))));
  new ResizeObserver(() => { if (stage?.isConnected && !drag) drawStage(); }).observe(stage);
  draw();
}

let queued = null;
export function screenEvent() {
  if (!page?.isConnected || queued) return;
  queued = setTimeout(async () => {
    queued = null;
    if (drag) { screenEvent(); return; }
    try { const next = await api("/api/scene"); if (!drag) { data = next; if (!current()) picked = null; draw(); } } catch { /* сервер перезапускается */ }
  }, 120);
}
setInterval(() => { // бегущие таймеры
  if (page?.isConnected && !drag && data.blocks.some((b) => b.type === "timer" && b.data.until)) drawStage();
}, 500);
