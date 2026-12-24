// Настройки, редактор заданий. Каждое поле сохраняется сразу после изменения.
import { api, audio, confirmButton, el, fail, icon, toast, useFiles, useSounds } from "./ui.js";
import { soundsPage } from "./sounds.js";

useFiles(await api("/api/sounds"));
export let settings = await api("/api/settings");
export function applySettings(next) {
  settings = next;
  audio.on = next.overlay.sound;
  audio.volume = next.overlay.volume;
  useSounds(next.sounds);
}
applySettings(settings);
export const reloadSettings = async () => applySettings(await api("/api/settings"));

export async function save(path, value) {
  try { applySettings(await api("/api/settings", "POST", { path, value })); return true; }
  catch (error) { fail(error); return false; }
}
const at = (path) => path.split(".").reduce((node, key) => node[key], settings);

export function number(label, path, { min = 0, max = 1000000, step = 1, art } = {}) {
  if (/^(economy\.(?!dm_headshot)|achievements\.rewards|casino\.(daily_bonus|min_stake)|quick\.(stake|factor)|bet\.(?!margin)|bonus\.(ace|clutch)|levels\.(xp|mvp|reward))/.test(path)) step = "any"; // кредиты бывают дробными
  const input = el("input", { type: "number", min, max, step, value: at(path) });
  input.onchange = async () => { if (!await save(path, input.valueAsNumber)) input.value = at(path); };
  return el("label", { className: "line" }, art && icon(art), el("span", {}, label), input);
}
export function toggle(label, path) {
  const input = el("input", { type: "checkbox", className: "switch", checked: at(path) });
  input.onchange = () => save(path, input.checked);
  return el("label", { className: "line" }, el("span", {}, label), input);
}
export function range(label, path, min, max) {
  const out = el("output", {}, `${Math.round(at(path) * 100)}%`);
  const input = el("input", { type: "range", min, max, value: Math.round(at(path) * 100) });
  input.oninput = () => { out.textContent = `${input.value}%`; };
  input.onchange = () => save(path, input.valueAsNumber / 100);
  return el("label", { className: "line" }, el("span", {}, label), input, out);
}
export function choice(label, path, options) {
  const input = el("select", {}, Object.entries(options).map(([value, text]) => el("option", { value, selected: at(path) === value }, text)));
  input.onchange = () => save(path, input.value);
  return el("label", { className: "line" }, el("span", {}, label), input);
}
const KEYS = { PageUp: "Page_Up", PageDown: "Page_Down", ScrollLock: "Scroll_Lock" };
export function hotkey(label, action) {
  const path = `hotkeys.${action}`, name = () => at(path).replace("_", " ") || "Не назначена";
  const button = el("button", { type: "button", className: "bind" }, name());
  const listen = (event) => { // ловим раньше страницы: Esc не должен закрыть меню
    event.preventDefault(); event.stopImmediatePropagation();
    if (["Control", "Shift", "Alt", "Meta"].includes(event.key)) return;
    finish();
    if (event.key === "Escape") return;
    const key = event.key === "Backspace" ? "" : [event.ctrlKey && "Ctrl", event.altKey && "Alt", event.shiftKey && "Shift", KEYS[event.key] || event.key].filter(Boolean).join("+");
    save(path, key).then(finish);
  };
  const finish = () => { removeEventListener("keydown", listen, true); button.onblur = null; button.classList.remove("armed"); button.textContent = name(); };
  button.onclick = () => { button.textContent = "Жми клавишу"; button.classList.add("armed"); button.onblur = finish; button.focus(); addEventListener("keydown", listen, true); };
  return el("div", { className: "line" }, el("span", {}, label), button);
}
export const group = (title, ...lines) => el("section", { className: "panel" }, el("h2", {}, title), ...lines);
export const PLACES = { "top-left": "Слева сверху", "top-center": "Сверху по центру", "top-right": "Справа сверху",
  "bottom-left": "Слева снизу", "bottom-center": "Снизу по центру", "bottom-right": "Справа снизу" };

export function settingsView(root, sub, state) {
  const pages = { economy: "Награды", weapons: "Оружие", achievements: "Достижения", sounds: "Звуки", other: "Прочее" };
  const page = pages[sub] ? sub : "economy";
  const body = { economy: economyPage, weapons: weaponsPage, achievements: () => achievementsPage(state), sounds: soundsPage, other: otherPage }[page]();
  root.replaceChildren(el("h1", {}, "Настройки"),
    el("nav", { className: "subnav", "aria-label": "Разделы настроек" }, Object.entries(pages).map(([key, title]) => {
      const link = el("a", { href: `#settings/${key}` }, title);
      if (key === page) link.setAttribute("aria-current", "page");
      return link;
    })), body);
}

function economyPage() {
  return el("div", { className: "columns" },
    group("Убийства", number("Убийство", "economy.kill"), number("Хедшот, сверху", "economy.headshot"),
      number("2 за раунд", "economy.multikill.2"), number("3 за раунд", "economy.multikill.3"),
      number("4 за раунд", "economy.multikill.4"), number("Эйс", "economy.multikill.5"),
      choice("Серия за раунд", "economy.multikill_mode", { upgrade: "Доплачивать до суммы", cumulative: "Платить за каждую ступень" })),
    group("Раунд и матч", number("Победа в раунде", "economy.round_win"), number("Победа в матче", "economy.match_win"),
      number("За каждую победу подряд", "economy.win_streak"), number("MVP", "economy.mvp"),
      number("Установка бомбы", "economy.plant"), number("Дефьюз", "economy.defuse"), number("Ниндзя-дефьюз", "economy.ninja_defuse")),
    group("Клатчи", ...[2, 3, 4, 5].map((n) => number(`1 против ${n}`, `economy.clutch.${n}`))),
    group("Вне матчей", el("p", { className: "muted" }, "Плата за убийство. 0 — не начислять. Ачивки и задания здесь не идут."),
      number("Deathmatch", "economy.side_modes.deathmatch"), number("Deathmatch, надбавка за хедшот, %", "economy.dm_headshot", { max: 1000 }), number("Карты мастерской", "economy.side_modes.workshop"), number("Другие режимы", "economy.side_modes.other")),
    group("Уровень игрока", el("p", { className: "muted" }, "Опыт идёт только за свои убийства и MVP. Полоска появляется после раунда и пока держишь Tab. Подвинуть её можно после F7."),
      toggle("Считать опыт", "levels.enabled"), toggle("Показывать после раунда", "levels.show_round"), toggle("Показывать по Tab", "levels.show_tab"), number("Размер полоски, %", "levels.size", { min: 60, max: 200 }),
      number("Опыт за убийство в матче", "levels.xp.match"), number("В DM", "levels.xp.deathmatch"), number("В мастерской", "levels.xp.workshop"), number("За MVP", "levels.mvp"),
      number("Опыта на первый уровень", "levels.first", { min: 1 }), number("Опыта на последний", "levels.last", { min: 1 }),
      number("Кредиты за уровень", "levels.reward"), number("И ещё за номер уровня", "levels.reward_step"), number("Карточка каждые, уровней", "levels.card_every", { max: 100 }), number("К заработку за 10 уровней, %", "levels.boost", { max: 100 })),
    group("Кристаллы", number("Кредитов за один", "crystals.rate", { min: 1 })),
    group("Прокачка оружия", number("Убийств на первый уровень", "forge.first_kills", { min: 1 }), number("Убийств на десятый", "forge.last_kills", { min: 1 }), number("Популярное оружие дольше, раз", "forge.popular_factor", { min: 1, max: 100, step: 0.1 }), number("Прибавка за уровень", "forge.step", { max: 1, step: 0.01 }),
      number("Убийство в матче идёт за", "forge.worth.match", { max: 100, step: 0.01 }), number("В DM", "forge.worth.deathmatch", { max: 100, step: 0.01 }), number("В мастерской", "forge.worth.workshop", { max: 100, step: 0.01 })));
}
function weaponsPage() {
  const table = (title, note, path) => el("section", { className: "panel" }, el("h2", {}, title), el("p", { className: "muted" }, note),
    el("div", { className: "weapon-grid" }, Object.entries(settings.labels.weapons).map(([key, name]) => number(name, `${path}.${key}`))));
  return el("div", {}, table("Матчи", "Сколько добавить к обычной награде за убийство.", "economy.weapons"),
    table("Бой насмерть", `Сколько добавить к обычным ${settings.economy.side_modes.deathmatch.toLocaleString("ru-RU")} за убийство. Хедшот прибавляет ещё ${settings.economy.dm_headshot}% ко всей сумме.`, "economy.dm_weapons"));
}
function achievementsPage(state) {
  const enabled = (id) => {
    const input = el("input", { type: "checkbox", className: "switch", checked: !settings.achievements.disabled.includes(id), "aria-label": "Включено" });
    input.onchange = () => {
      const off = new Set(settings.achievements.disabled);
      if (input.checked) off.delete(id); else off.add(id);
      save("achievements.disabled", [...off]);
    };
    return input;
  };
  const list = (path) => {
    const inputs = at(path).map((value) => el("input", { type: "number", min: 0, step: "any", value }));
    inputs.forEach((input) => { input.onchange = () => {
      const values = inputs.map((i) => i.valueAsNumber);
      save(path, values).then((ok) => { if (!ok) at(path).forEach((v, i) => { inputs[i].value = v; }); });
    }; });
    return inputs;
  };
  const tierHead = ["Бронза", "Серебро", "Золото", "Платина", "Алмаз"];
  return el("div", {},
    el("section", { className: "panel" }, el("h2", {}, "Редкие"),
      state.rare.map((r) => el("div", { className: "ach-line", c: `var(--${r.rarity})` }, icon(r.icon), el("span", {}, r.title),
        ((n) => { n.setAttribute("aria-label", `Награда: ${r.title}`); return n; })(number("", `achievements.rewards.${r.id}`).querySelector("input")), enabled(r.id)))),
    el("section", { className: "panel" }, el("h2", {}, "Уровни"),
      el("div", { className: "tier-table" },
        el("div", { className: "tier-line head" }, el("span"), el("span", {}, "Порог"), tierHead.map((t) => el("span", {}, t)), el("span")),
        state.grind.map((g) => el("div", { className: "tier-line" }, icon(g.icon), el("span", {}, g.unit), list(`achievements.tiers.${g.id}`), enabled(g.id))),
        el("div", { className: "tier-line" }, icon("two-coins"), el("span", {}, "Награда за уровень"), list("achievements.tier_rewards"), el("span")))));
}
function otherPage() {
  const path = el("input", { value: settings.log.path, placeholder: "Определяется автоматически" });
  path.onchange = () => save("log.path", path.value);
  const maps = el("textarea", { value: settings.antifarm.maps.join(", "), "aria-label": "Части названий карт" });
  maps.onchange = async () => { if (!await save("antifarm.maps", maps.value.split(",").map((s) => s.trim()).filter(Boolean))) maps.value = settings.antifarm.maps.join(", "); };
  return el("div", { className: "columns" },
    group("Защита от накрутки", el("p", { className: "muted" }, "Слишком быстрые убийства ставят начисления на паузу. Если очень долго бить ботов на одной карте, счёт остановится, пока не перезайдёшь на неё."), toggle("Включена", "antifarm.enabled"),
      number("Пауза, минут", "antifarm.ban_minutes", { min: 1, max: 120 }), number("Убийств за секунду", "antifarm.kills_per_second", { min: 2, max: 50 }),
      number("Предел убийств на карте", "antifarm.map_kills", { min: 10 }), number("И не раньше чем через, минут", "antifarm.map_minutes", { max: 1440 }),
      el("p", { className: "muted" }, "Карты, на которых ничего не считаем: части названий через запятую."), maps),
    group("Клавиши", el("p", { className: "muted" }, "Нажми на кнопку, потом на клавишу. Backspace убирает, Esc отменяет."), hotkey("Меню", "settings"), hotkey("Показать или скрыть панель", "toggle_overlay"),
      hotkey("Двигать панель мышью", "click_through"), hotkey("Апгрейд прямо в игре", "upgrade"), hotkey("Крутить колесо", "wheel"), hotkey("Ставка на раунд", "bet"),
      hotkey("Минус наш живой", "ally_down"), hotkey("Минус живой враг", "enemy_down"), hotkey("Счётчик +1", "counter"), hotkey("Следующая сцена", "next_scene")),
    group("Прокруты в игре", el("p", { className: "muted" }, "Если во время прокрута падает FPS, выключи 60 кадров, потом включи «Максимум FPS»."),
      toggle("60 кадров в секунду", "stage.smooth"), toggle("Конфетти", "stage.confetti"), toggle("Максимум FPS", "stage.light"),
      choice("Как останавливается", "stage.finish", { smooth: "Плавно", crawl: "Долго доползает" })),
    group("Азартное", number("Минимальная ставка", "casino.min_stake", { min: 1 }), number("Бонус дня", "casino.daily_bonus"), number("Маржа C4, %", "casino.mines_margin", { max: 90 }),
      number("Занос: во сколько раз", "casino.big_win", { min: 2, max: 1000 })),
    group("Файл console.log", path),
    group("Сохранения", el("p", { className: "muted" }, "Прогресс и настройки лежат отдельно от программы, новая версия подхватит их сама. Копия базы делается раз в день."), el("p", { className: "path" }, settings.home || "Папка не задана")),
    c4Art(),
    group("Сброс", el("p", { className: "muted" }, "Удалит баланс, достижения, статистику и историю. Товары, кейсы и настройки останутся."),
      confirmButton("Сбросить прогресс", "Точно? Это не отменить", async () => {
        try { await api("/api/reset", "POST", { confirm: "RESET" }); toast("Прогресс сброшен"); } catch (error) { fail(error); }
      }, "danger")));
}

// Картинка хранится только на этом компьютере, в папке data.
export function c4Art() {
  const file = el("input", { type: "file", accept: "image/png,image/jpeg,image/webp", "aria-label": "Картинка C4" });
  file.onchange = async () => {
    if (!file.files[0]) return;
    const response = await fetch("/api/art/c4", { method: "PUT", body: file.files[0] });
    if (response.ok) toast("Картинка C4 поставлена"); else fail(new Error((await response.json().catch(() => ({}))).error || "Не получилось сохранить картинку"));
  };
  return group("Картинка C4", el("p", { className: "muted" }, "Экран и кнопки ложатся на места с твоей картинки 345 на 444. Файл остаётся на этом компьютере."), file,
    el("div", { className: "controls left" }, confirmButton("Вернуть нарисованную", "Точно вернуть?", async () => {
      try { await api("/api/art/c4", "DELETE"); toast("Вернули нарисованную C4"); } catch (error) { fail(error); }
    }, "quiet")));
}

// ---------- задания ----------
export function missionsView(root, state) {
  const { metrics, scopes } = settings.labels;
  const store = (pool) => save("missions.pool", pool);
  const row = (mission) => {
    const change = async (key, value) => store(settings.missions.pool.map((m) => (m.id === mission.id ? { ...m, [key]: value } : m)));
    const field = (key, props) => {
      const input = el("input", { ...props, value: mission[key] });
      input.onchange = async () => {
        if (!await change(key, input.type === "number" ? input.valueAsNumber : input.value)) input.value = settings.missions.pool.find((m) => m.id === mission.id)[key];
      };
      return input;
    };
    const pick = (key, options, label) => {
      const input = el("select", { "aria-label": label }, Object.entries(options).map(([v, t]) => el("option", { value: v, selected: mission[key] === v }, t)));
      input.onchange = () => change(key, input.value);
      return input;
    };
    const on = el("input", { type: "checkbox", className: "switch", checked: mission.enabled, "aria-label": "Включено", onchange: () => change("enabled", on.checked) });
    return el("div", { className: "mission-row" }, on, field("title", { maxLength: 60, "aria-label": "Название" }), pick("metric", metrics, "Условие"),
      field("target", { type: "number", min: 1, max: 100, "aria-label": "Сколько" }), pick("scope", scopes, "За раунд или матч"),
      field("reward", { type: "number", min: 0, step: "any", "aria-label": "Награда" }),
      confirmButton("Удалить", "Точно?", async () => { await store(settings.missions.pool.filter((m) => m.id !== mission.id)); missionsView(root, state); }, "quiet"));
  };
  const active = state.mission;
  root.replaceChildren(el("h1", {}, "Задания"),
    active ? el("div", { className: "active-mission" }, icon("on-target"), el("div", {}, el("small", {}, `Сейчас, ${active.scope_label}`), el("strong", {}, active.title),
      el("progress", { value: active.progress, max: active.target })), el("b", {}, `+${active.reward}`))
      : el("p", { className: "muted lead" }, "Сейчас задания нет. Оно может выпасть в начале раунда соревновательного матча."),
    el("section", { className: "panel" }, toggle("Выдавать задания", "missions.enabled"), number("Шанс в начале раунда, %", "missions.drop_chance", { max: 100 })),
    el("section", { className: "panel" }, el("h2", {}, "Какие могут выпасть"),
      el("div", { className: "mission-row head" }, el("span"), el("span", {}, "Название"), el("span", {}, "Условие"), el("span", {}, "Сколько"), el("span", {}, "Срок"), el("span", {}, "Награда"), el("span")),
      settings.missions.pool.map(row),
      el("button", { type: "button", onclick: async () => {
        const id = `custom${Date.now()}`;
        await store([...settings.missions.pool, { id, title: "Новое задание", metric: "kills", scope: "round", target: 2, reward: 50, enabled: true }]);
        missionsView(root, state);
      } }, "Добавить задание")));
}
