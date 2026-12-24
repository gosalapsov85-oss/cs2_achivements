// Раздел «Вид»: готовые интерфейсы и тонкая настройка. Поля строятся по схеме с сервера (look.py).
import { api, confirmButton, el, fail, fill, fx, toast, wait } from "./ui.js";
import { PLACES, choice, number, range, toggle } from "./settings.js";

const FONT = { narrow: "Narrow", sofia: "SofiaBig", tektur: "Tektur", pixel: "Pixel", mono: "Mono", russo: "Russo", wide: "Wide", dela: "Dela", yeseva: "Yeseva", block: "Block", jost: "Jost", system: "System" };
const BODY = { ...Object.fromEntries(Object.entries(FONT).map(([k, v]) => [k, `${v}S`])), sofia: "Sofia", system: "Segoe UI" };
const PARTS = { hud: "Панель", cards: "Карточки", menu: "Меню" };
let data = null, night = false;

function light(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return 0.299 * r + 0.587 * g + 0.114 * b > 125;
}
export function applyMenu(m) {
  const root = document.documentElement, set = (name, value) => root.style.setProperty(name, value);
  for (const key of ["accent", "bg", "bg2", "top", "panel", "raised", "line", "text", "muted"]) set(`--${key}`, m[key]);
  set("--ink", light(m.accent) ? "#14110a" : "#ffffff");
  set("--top-text", light(m.top) ? "#191714" : "#f4f3ee");
  const lum = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).reduce((sum, c, i) => sum + c * [0.3, 0.59, 0.11][i], 0);
  const merged = Math.abs(lum(m.accent) - lum(m.top)) < 45; // акцент почти как полоса: такси, плакат
  set("--tab", merged ? (light(m.top) ? "#191714" : "#f4f3ee") : m.accent); set("--tab-ink", merged ? (light(m.top) ? "#f4f3ee" : "#191714") : light(m.accent) ? "#14110a" : "#ffffff");
  set("--display", `${FONT[m.font]}X, "Segoe UI", sans-serif`);
  set("--body", `${BODY[m.font_small]}, "Segoe UI", sans-serif`);
  set("--radius", `${m.radius}px`); set("--page", `${m.width}px`); set("--zoom", m.zoom / 100); set("--glow", m.glow / 100); set("--shade", `${m.shade}%`);
  const day = light(m.panel);
  root.style.colorScheme = day ? "light" : "dark";
  set("--good", day ? "#1b7a3d" : "#58d68d"); set("--bad", day ? "#b3261e" : "#ff6b63"); set("--on-bad", day ? "#ffffff" : "#250503");
  Object.assign(root.dataset, { nav: m.nav, title: m.title, tiles: m.tiles, pattern: m.pattern, upper: m.upper });
  fx.amount = m.effects / 100;
}
const take = (next) => { data = next; applyMenu(data.look.menu); };
let edited = 0; // свои свежие правки важнее ответа сервера, который мог отстать на полсекунды
export const reloadLook = async (force = false) => { if (force || Date.now() - edited > 1500) take(await api("/api/look")); };
await reloadLook(true);

// ---------- образцы ----------
const images = new Map();
async function picture(body) {
  const key = JSON.stringify(body);
  if (images.has(key)) return images.get(key);
  const response = await fetch("/api/look/render", { method: "POST", headers: { "Content-Type": "application/json" }, body: key });
  if (!response.ok) throw new Error("Образец недоступен");
  const url = URL.createObjectURL(await response.blob());
  images.set(key, url);
  if (images.size > 120) { const [old] = images.keys(); URL.revokeObjectURL(images.get(old)); images.delete(old); }
  return url;
}
async function show(img, body, scale = 1) {
  const url = await picture(body);
  await new Promise((done) => { img.onload = img.onerror = done; img.src = url; });
  img.style.width = `${(img.naturalWidth / 2) * scale}px`; // сервер рисует с двойной плотностью
}

const same = (a, b) => Object.keys(a).every((k) => JSON.stringify(a[k]) === JSON.stringify(b[k]));
const apply = async (body, done) => { try { take(await api("/api/look/apply", "POST", body)); done(); } catch (error) { fail(error); } };

function miniMenu(m) {
  const title = el("b", {}, m.upper ? "КЕЙСЫ" : "Кейсы");
  title.style.fontFamily = `${FONT[m.font]}X, sans-serif`;
  if (m.title === "slab") { title.style.cssText += `;width:fit-content;padding:3px 9px;background:${m.accent};color:${light(m.accent) ? "#14110a" : "#ffffff"}`; }
  const box = el("div", { className: `mini ${{ top: "bar", bottom: "under" }[m.nav] || ""}`, title: "Меню" }, el("div", { className: "mini-nav" }, [1, 2, 3, 4, 5].map(() => el("i"))),
    el("div", { className: "mini-page" }, title, el("div", {}, [1, 2, 3].map(() => { const s = el("span"); s.style.borderRadius = `${m.radius / 2}px`; return s; }))));
  box.style.setProperty("--m-nav", light(m.top) ? "#191714" : "#f4f3ee");
  for (const key of ["accent", "bg", "bg2", "top", "panel", "line", "text"]) box.style.setProperty(`--m-${key}`, m[key]);
  return box;
}

function tile(item, redraw) {
  const hud = el("img", { className: "hud", alt: "" }), card = el("img", { className: "card", alt: "" });
  const now = Object.keys(PARTS).every((p) => same(item.look[p], data.look[p]));
  (async () => { try { await show(hud, { kind: "hud", look: item.look }); await show(card, { kind: "card", style: "legendary", look: item.look }, 0.72); } catch { hud.remove(); card.remove(); } })();
  return el("article", { className: `look-card${now ? " now" : ""}` }, el("div", { className: `scene${night ? " night" : ""}` }, hud, card),
    miniMenu(item.look.menu),
    el("div", { className: "look-text" }, el("strong", {}, item.name), item.note && el("p", { className: "muted" }, item.note),
      el("button", { className: now ? "" : "primary", disabled: now, onclick: () => apply({ look: item.look }, redraw) }, now ? "Стоит сейчас" : "Поставить"),
      el("div", { className: "look-parts" }, !now && ["Только:", Object.entries(PARTS).map(([part, title]) => el("button", { onclick: () => apply({ look: item.look, parts: [part] }, redraw) }, title.toLowerCase()))],
        !item.id && confirmButton("Удалить", "Точно?", async () => { try { take(await api(`/api/look/saved/${encodeURIComponent(item.name)}`, "DELETE")); redraw(); } catch (error) { fail(error); } }, "quiet"))));
}

function presetsPage(redraw) {
  const name = el("input", { maxLength: 40, required: true, placeholder: "Название" });
  const code = el("textarea", { placeholder: "Вставьте сюда код интерфейса", "aria-label": "Код интерфейса" });
  return el("div", {},
    data.saved.length ? [el("h2", {}, "Мои"), el("div", { className: "looks" }, data.saved.map((item) => tile(item, redraw)))] : null,
    el("h2", {}, "Готовые"), el("p", { className: "muted lead" }, "Поставьте целиком или соберите свой: панель от одного, карточки от другого. Потом всё можно донастроить."),
    el("div", { className: "looks" }, data.presets.map((item) => tile(item, redraw))),
    el("div", { className: "columns" },
      el("form", { className: "panel form", onsubmit: async (event) => {
        event.preventDefault();
        try { take(await api("/api/look/saved", "POST", { name: name.value })); toast(name.value, { label: "Интерфейс сохранён" }); redraw(); } catch (error) { fail(error); }
      } }, el("h2", {}, "Сохранить текущий"), name, el("div", {}, el("button", { className: "primary" }, "Сохранить"))),
      el("section", { className: "panel form" }, el("h2", {}, "Код интерфейса"), el("p", { className: "muted" }, "Можно отправить другу или сохранить в заметках."), code,
        el("div", { className: "chips" }, el("button", { onclick: async () => {
          code.value = JSON.stringify(data.look); code.select();
          try { await navigator.clipboard.writeText(code.value); toast("Код скопирован"); } catch { document.execCommand("copy"); }
        } }, "Скопировать мой"), el("button", { onclick: () => {
          let look;
          try { look = JSON.parse(code.value); } catch { fail(new Error("Это не код интерфейса")); return; }
          apply({ look }, redraw);
        } }, "Применить")))));
}

// ---------- тонкая настройка ----------
function control(section, field, changed) {
  const value = () => data.look[section][field.key];
  let timer = null;
  const save = (next, now = false) => {
    data.look[section][field.key] = next;
    edited = Date.now();
    if (section === "menu") applyMenu(data.look.menu);
    changed();
    clearTimeout(timer);
    timer = setTimeout(() => api("/api/look", "POST", { section, key: field.key, value: next }).catch(fail), now ? 0 : 160);
  };
  const line = (...nodes) => el("label", { className: "line" }, el("span", {}, field.label), nodes);
  if (field.type === "toggle") {
    const input = el("input", { type: "checkbox", className: "switch", checked: value() });
    input.onchange = () => save(input.checked, true);
    return line(input);
  }
  if (field.type === "choice") {
    const input = el("select", {}, Object.entries(field.options).map(([k, t]) => el("option", { value: k, selected: k === value() }, t)));
    input.onchange = () => save(input.value, true);
    return line(input);
  }
  if (field.type === "range") {
    const text = () => `${Number(value()).toLocaleString("ru-RU")}${field.unit === "%" ? "%" : field.unit ? ` ${field.unit}` : ""}`;
    const out = el("output", {}, text()), input = el("input", { type: "range", min: field.min, max: field.max, step: field.step, value: value() });
    input.oninput = () => { save(Math.round(input.valueAsNumber * 100) / 100); out.textContent = text(); };
    return line(input, out);
  }
  if (field.type === "color") {
    const pick = el("input", { type: "color", value: value() }), hex = el("input", { type: "text", value: value(), maxLength: 7, spellcheck: false, "aria-label": `${field.label}, код цвета` });
    pick.oninput = () => { hex.value = pick.value; save(pick.value); };
    hex.onchange = () => { if (/^#[0-9a-f]{6}$/i.test(hex.value)) { pick.value = hex.value; save(hex.value.toLowerCase(), true); } else hex.value = value(); };
    return line(el("span", { className: "swatch" }, hex, pick));
  }
  // Блоки: включить, выключить, переставить.
  const box = el("div");
  const order = [...value(), ...Object.keys(field.options).filter((k) => !value().includes(k))];
  const on = new Set(value());
  const draw = () => fill(box, order.map((key, i) => {
    const input = el("input", { type: "checkbox", className: "switch", checked: on.has(key), "aria-label": field.options[key] });
    const push = () => { save(order.filter((k) => on.has(k)), true); draw(); };
    input.onchange = () => { if (input.checked) on.add(key); else on.delete(key); push(); };
    const move = (step, label) => el("button", { type: "button", disabled: i + step < 0 || i + step >= order.length, "aria-label": `${field.options[key]}: ${label}`, onclick: () => {
      [order[i], order[i + step]] = [order[i + step], order[i]]; push();
    } }, step < 0 ? "↑" : "↓");
    return el("div", { className: `block-row${on.has(key) ? "" : " off"}` }, el("span", {}, field.options[key]), move(-1, "выше"), move(1, "ниже"), input);
  }));
  draw();
  return box;
}

function editPage(section, root, redraw) {
  const scene = el("div", { className: `scene${night ? " night" : ""}` }), img = el("img", { alt: "Образец" });
  const style = el("select", { "aria-label": "Редкость на образце" }, Object.entries({ legendary: "Легендарное", mythic: "Мифическое", epic: "Эпическое", rare: "Редкое", gold: "Золото", bronze: "Бронза" }).map(([k, t]) => el("option", { value: k }, t)));
  let queued = false, busy = false;
  const refresh = async () => { // пока рисуется один образец, лишние запросы не копим
    if (section === "menu") return;
    if (busy) { queued = true; return; }
    busy = true;
    try { await show(img, { kind: section === "hud" ? "hud" : "card", style: style.value, credit: section === "hud", look: data.look }); if (!img.isConnected) fill(scene, img); }
    catch { fill(scene, el("p", {}, "Образец недоступен, смотрите на саму панель.")); }
    busy = false;
    if (queued) { queued = false; refresh(); }
  };
  style.onchange = refresh;
  const replay = async () => {
    for (let age = 0; age < 1.7 && img.isConnected; age += 0.06) {
      const started = performance.now();
      try { await show(img, { kind: "card", style: style.value, look: data.look, age: Math.round(age * 100) / 100 }); } catch { return; }
      await wait(Math.max(0, 60 - (performance.now() - started)));
    }
    refresh();
  };
  const place = {
    hud: [choice("Место", "overlay.position", { ...PLACES, custom: "Своё (перетащить мышью)" }), range("Размер всей панели", "overlay.scale", 60, 200), range("Непрозрачность", "overlay.opacity", 20, 100),
      number("Отступ от края экрана", "overlay.margin", { max: 400 }), toggle("Только когда CS2 на экране", "overlay.only_game"), toggle("Пропускать клики в игру (F7)", "overlay.click_through")],
    cards: [toggle("Показывать карточки", "overlay.popups"), choice("Место", "overlay.popup_position", PLACES), range("Размер карточек", "overlay.popup_scale", 60, 200),
      number("Сколько секунд висят", "overlay.popup_seconds", { min: 2, max: 15 })],
  }[section];
  const panel = (title, ...rows) => el("section", { className: "panel" }, el("h2", {}, title), rows);
  const tools = el("div", { className: "chips" },
    section !== "menu" && el("button", { onclick: () => { night = !night; scene.classList.toggle("night", night); } }, "Светлая или тёмная карта"),
    section === "cards" && [style, el("button", { onclick: replay }, "Проиграть")],
    section !== "menu" && el("button", { onclick: () => api("/api/look/demo", "POST", { style: style.value }).catch(fail) }, "Показать поверх игры"),
    confirmButton("Сбросить раздел", "Точно сбросить?", () => apply({ preset: "plates", parts: [section] }, redraw), "quiet"));
  const groups = data.schema[section].map((g) => panel(g.title, g.fields.map((f) => control(section, f, refresh))));
  refresh();
  if (section === "menu") return el("div", {}, el("p", { className: "muted lead" }, "Меню меняется сразу, образец не нужен."), el("div", { className: "columns" }, groups), tools);
  return el("div", { className: "look-edit" }, el("div", {}, place && panel("На экране", place), groups), el("div", { className: "look-view" }, scene, tools));
}

export async function lookView(root, sub) {
  await reloadLook(true);
  const pages = { presets: "Интерфейсы", hud: "Мини-панель", cards: "Карточки", menu: "Меню" };
  const page = pages[sub] ? sub : "presets";
  const redraw = () => { const scroll = scrollY; lookView(root, sub).then(() => scrollTo(0, scroll)); };
  const mapButton = el("button", { onclick: () => { night = !night; redraw(); } }, night ? "На светлой карте" : "На тёмной карте");
  fill(root, el("div", { className: "title-row" }, el("h1", {}, "Вид"), page === "presets" && mapButton),
    el("nav", { className: "subnav", "aria-label": "Разделы вида" }, Object.entries(pages).map(([key, title]) => {
      const link = el("a", { href: `#look/${key}` }, title);
      if (key === page) link.setAttribute("aria-current", "page");
      return link;
    })), page === "presets" ? presetsPage(redraw) : editPage(page, root, redraw));
}
