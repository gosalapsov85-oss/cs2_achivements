// Арсенал: прокачка оружия за убийства и карточки за уровни.
import { api, el, fill } from "./ui.js";
import { skinArt, weaponArt } from "./weapons.js";

const times = (level, step) => `×${(Math.round((1 + level * step) * 100) / 100).toLocaleString("ru-RU")}`;
const count = (value) => value.toLocaleString("ru-RU", { maximumFractionDigits: 2 });
let picked = null;

export async function arsenalView(root) { draw(root, await api("/api/arsenal")); }

function draw(root, data) {
  const all = data.groups.flatMap((group) => group.weapons);
  if (!all.some((w) => w.id === picked)) picked = [...all].sort((a, b) => b.kills - a.kills)[0].id;
  const now = all.find((w) => w.id === picked), full = now.level >= data.max;
  const again = () => { const y = scrollY; draw(root, data); scrollTo(0, y); };
  const pips = (w) => el("div", { className: "pips", role: "img", "aria-label": `Уровень ${w.level} из ${data.max}` }, Array.from({ length: data.max }, (_, i) => {
    const part = el("u");
    part.style.width = `${i < w.level ? 100 : i === w.level ? w.have / w.need * 100 : 0}%`;
    return el("i", {}, part);
  }));
  fill(root, el("h1", {}, "Арсенал"),
    el("section", { className: "bench" }, el("div", { className: "bench-art" }, weaponArt(now.id)),
      el("div", { className: "bench-info" }, el("h2", {}, now.name), el("div", { className: "bench-rate" }, el("b", {}, times(now.level, data.step)), el("span", {}, "к награде за убийство")),
        pips(now),
        full ? el("p", { className: "good-text" }, `Прокачано до конца. Убийств: ${count(now.kills)}`)
          : el("div", { className: "bench-next" }, el("strong", {}, `${count(now.have)} / ${count(now.need)} убийств`), el("span", {}, `и станет ${times(now.level + 1, data.step)}`)))),
    el("p", { className: "muted" }, `Уровень растёт сам от убийств из этого оружия. Убийство в матче идёт за ${count(data.worth.match)}, в DM за ${count(data.worth.deathmatch)}, в мастерской за ${count(data.worth.workshop)}. Множитель работает в матчах и DM.${now.popular && data.factor > 1 ? ` Это популярное оружие, на уровень нужно в ${count(data.factor)} раза больше.` : ""}`),
    data.groups.map((group) => el("section", {}, el("h2", {}, group.title), el("div", { className: "guns" }, group.weapons.map((w) => {
      const button = el("button", { type: "button", className: `gun${w.level >= data.max ? " full" : ""}`, onclick: () => { picked = w.id; again(); if (scrollY > 260) scrollTo({ top: 0, behavior: "smooth" }); } },
        weaponArt(w.id), el("strong", {}, w.name), el("b", {}, w.level ? times(w.level, data.step) : ""), pips(w));
      button.setAttribute("aria-pressed", w.id === picked);
      return button;
    })))),
    el("h2", {}, data.cards.length ? `Коллекция: ${data.cards.length}` : "Коллекция"),
    data.cards.length ? el("div", { className: "skins" }, data.cards.map((card) => el("article", { className: `skin ${card.rarity}` }, skinArt(card),
      el("strong", {}, card.name), el("span", {}, `«${card.finish_name}»`), el("small", {}, `${card.rarity_name}, за ${card.level} уровень`))))
      : el("p", { className: "muted" }, "Карточки оружия дают за каждый пятый уровень профиля."));
}
