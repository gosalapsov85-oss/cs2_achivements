// Настройки → Звуки: что играет на каждое действие, готовые наборы и свои файлы.
import { api, audio, confirmButton, el, fail, fill, icon, playFile, toast, useFiles } from "./ui.js";
import { applySettings, range, save, settings, toggle } from "./settings.js";

const SECONDS = 20, RATE = 44100;
let chosen = "credit";

// Из любого файла, который понимает браузер, делаем короткий WAV: его играет и оверлей.
async function toWav(file) {
  const context = new AudioContext(), source = await context.decodeAudioData(await file.arrayBuffer()).finally(() => context.close());
  const length = Math.ceil(Math.min(source.duration, SECONDS) * RATE), offline = new OfflineAudioContext(1, length, RATE), node = offline.createBufferSource();
  node.buffer = source; node.connect(offline.destination); node.start();
  const samples = (await offline.startRendering()).getChannelData(0), view = new DataView(new ArrayBuffer(44 + length * 2));
  const text = (at, value) => [...value].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); view.setUint32(4, 36 + length * 2, true); text(8, "WAVEfmt "); view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); view.setUint16(22, 1, true); view.setUint32(24, RATE, true); view.setUint32(28, RATE * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true); text(36, "data"); view.setUint32(40, length * 2, true);
  samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 32767, true));
  return view.buffer;
}

export function soundsPage() {
  const root = el("div", { className: "sounds-page" });
  let library = null, words = "";
  const list = el("div", { className: "sound-actions" }), shelf = el("div", { className: "sound-shelf" }), title = el("h2"), volume = el("div");
  const names = () => { // id звука и id отдельной записи → подпись
    const out = { "": "Без звука" };
    for (const item of [...library.groups.flatMap((g) => g.items), ...library.own]) {
      out[item.id] = item.name;
      if (item.files.length > 1) item.files.forEach((file, i) => { out[file] = `${item.name}, ${i + 1}`; });
    }
    return out;
  };
  const listen = (file, gain = settings.sounds[chosen].volume) => playFile(file, gain, 1, true);
  const pick = async (file) => { listen(file); if (await save(`sounds.${chosen}.file`, file)) draw(); };

  function drawActions() {
    const named = names(), groups = Map.groupBy ? Map.groupBy(library.actions, (a) => a.group) : library.actions.reduce((m, a) => m.set(a.group, [...(m.get(a.group) || []), a]), new Map());
    fill(list, [...groups].map(([group, actions]) => el("section", {}, el("h3", {}, group), actions.map((action) => {
      const { file, volume: gain } = settings.sounds[action.id];
      const open = el("button", { type: "button", className: "sound-action", onclick: () => { chosen = action.id; draw(); } }, el("strong", {}, action.title), el("small", {}, named[file] || "Звук удалён"));
      open.setAttribute("aria-pressed", action.id === chosen);
      return el("div", {}, open, el("button", { type: "button", className: "sound-play", disabled: !file, "aria-label": `Послушать: ${action.title}`, onclick: () => listen(file, gain) }, icon("sound-on")));
    }))));
  }
  function drawShelf() {
    const now = settings.sounds[chosen].file, action = library.actions.find((a) => a.id === chosen);
    title.textContent = action.title;
    const gain = el("input", { type: "range", min: 0, max: 200, value: settings.sounds[chosen].volume, "aria-label": "Громкость этого звука" }), out = el("output", {}, `${gain.value}%`);
    gain.oninput = () => { out.textContent = `${gain.value}%`; };
    gain.onchange = async () => { await save(`sounds.${chosen}.volume`, gain.valueAsNumber); listen(settings.sounds[chosen].file); };
    fill(volume, el("label", { className: "line" }, el("span", {}, "Громкость"), gain, out));
    const chip = (file, label) => { const b = el("button", { type: "button", className: "sound-chip", onclick: () => pick(file) }, label); b.setAttribute("aria-pressed", file === now); return b; };
    const row = (item, own) => el("div", { className: `sound-row${item.files.includes(now) || item.id === now ? " now" : ""}` }, chip(item.id, item.name),
      item.files.length > 1 && el("span", { className: "sound-takes" }, item.files.map((file, i) => { const b = chip(file, i + 1); b.setAttribute("aria-label", `${item.name}, запись ${i + 1}`); return b; })),
      own && confirmButton("Удалить", "Точно?", async () => { try { library = await api(`/api/sounds/own/${item.id}`, "DELETE"); useFiles(library); draw(); } catch (error) { fail(error); } }, "quiet small"));
    const fits = (item) => item.name.toLowerCase().includes(words);
    const groups = library.groups.map((g) => ({ ...g, items: g.items.filter(fits) })).filter((g) => g.items.length);
    fill(shelf, !words && row({ id: "", name: "Без звука", files: [""] }),
      library.own.some(fits) && el("section", {}, el("h3", {}, "Мои"), library.own.filter(fits).map((item) => row(item, true))),
      groups.map((g) => el("section", {}, el("h3", {}, g.title), g.items.map((item) => row(item)))),
      words && !groups.length && !library.own.some(fits) && el("p", { className: "muted" }, "Ничего не нашлось."));
  }
  const draw = () => { drawActions(); drawShelf(); };

  const file = el("input", { type: "file", accept: "audio/*", hidden: true });
  file.onchange = async () => {
    const source = file.files[0];
    if (!source) return;
    try {
      const raw = await toWav(source).catch(() => { throw new Error("Не получилось прочитать файл. Попробуйте MP3 или WAV"); });
      const response = await fetch(`/api/sounds/own?name=${encodeURIComponent(source.name.replace(/\.[^.]+$/, ""))}`, { method: "POST", headers: { "Content-Type": "audio/wav" }, body: raw });
      const answer = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(answer.error || "Не получилось сохранить звук");
      library = answer; useFiles(library);
      await pick(answer.added);
    } catch (error) { fail(error); }
    file.value = "";
  };
  const search = el("input", { type: "search", placeholder: "Найти: монеты, колокол, саксофон", "aria-label": "Найти звук" });
  search.oninput = () => { words = search.value.trim().toLowerCase(); drawShelf(); };

  (async () => {
    try { library = await api("/api/sounds"); } catch (error) { fail(error); return; }
    const count = library.groups.reduce((sum, g) => sum + g.items.reduce((n, item) => n + item.files.length, 0), 0);
    fill(root,
      el("section", { className: "panel sound-main" }, toggle("Звук включён", "overlay.sound"), range("Общая громкость", "overlay.volume", 0, 100)),
      el("h2", {}, "Готовые наборы"),
      el("div", { className: "sound-sets" }, library.sets.map((set) => el("article", {}, el("strong", {}, set.name), el("p", {}, set.note),
        confirmButton("Поставить", "Заменить все звуки?", async () => {
          try { applySettings(await api("/api/sounds/set", "POST", { id: set.id })); draw(); listen(settings.sounds.jackpot.file, settings.sounds.jackpot.volume); toast(set.name, { label: "Набор звуков поставлен" }); } catch (error) { fail(error); }
        })))),
      el("div", { className: "sound-board" }, el("div", {}, el("h2", {}, "Действия"), list),
        el("section", { className: "panel sound-picker" }, title, el("p", { className: "muted" }, `Нажми на звук: он сыграет и сразу встанет на это действие. Всего записей: ${count}.`), volume,
          el("div", { className: "sound-find" }, search, el("button", { type: "button", onclick: () => file.click() }, "Добавить свой"), file), shelf)));
    draw();
  })();
  return root;
}
