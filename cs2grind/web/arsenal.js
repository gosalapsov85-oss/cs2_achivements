// Арсенал: прокачка оружия за кредиты и карточки за уровни.
import { api, burst, confirmButton, el, fail, fill, num, sound } from "./ui.js";
import { app } from "./app.js";
import { skinArt, weaponArt } from "./weapons.js";

const times = (level, step) => `×${(Math.round((1 + level * step) * 100) / 100).toLocaleString("ru-RU")}`;
let picked = null;

export async function arsenalView(root) { draw(root, await api("/api/arsenal")); }

function draw(root, data) {
  const all = data.groups.flatMap((group) => group.weapons), balance = app.state.balance;
  if (!all.some((w) => w.id === picked)) picked = [...all].sort((a, b) => b.level - a.level)[0].id;
  const now = all.find((w) => w.id === picked), full = now.level >= data.max, price = data.costs[now.level];
  const again = () => { const y = scrollY; draw(root, data); scrollTo(0, y); };
  const pips = (level) => el("div", { className: "pips", role: "img", "aria-label": `Уровень ${level} из ${data.max}` }, data.costs.map((_, i) => el("i", { className: i < level ? "on" : "" })));
  const upgrade = confirmButton(`Улучшить за ${num(price)}`, "Точно улучшить?", async () => {
    try {
      const next = await api(`/api/arsenal/${now.id}`, "POST");
      sound.buy();
      app.setBalance(next.balance);
      draw(root, next);
      const box = root.querySelector(".bench-art")?.getBoundingClientRect();
      if (box) burst(box.left + box.width / 2, box.top + box.height / 2, ["#ffb224", "#ffffff", "#ff7a2f"], 90, 14);
    } catch (error) { fail(error); }
  }, "primary");
  fill(root, el("h1", {}, "Арсенал"),
    el("section", { className: "bench" }, el("div", { className: "bench-art" }, weaponArt(now.id)),
      el("div", { className: "bench-info" }, el("h2", {}, now.name), el("div", { className: "bench-rate" }, el("b", {}, times(now.level, data.step)), el("span", {}, "к награде за убийство")),
        pips(now.level),
        full ? el("p", { className: "good-text" }, "Прокачано до конца.")
          : balance >= price ? el("div", { className: "bench-buy" }, upgrade, el("span", {}, `Станет ${times(now.level + 1, data.step)}`))
            : el("p", { className: "muted" }, `Следующий уровень ${times(now.level + 1, data.step)} стоит ${num(price)}. Осталось накопить ${num(Math.ceil((price - balance) * 10) / 10)}.`))),
    el("p", { className: "muted" }, "Множитель действует в матчах и в DM: на само убийство, хедшот и надбавку за оружие. В мастерской не работает."),
    data.groups.map((group) => el("section", {}, el("h2", {}, group.title), el("div", { className: "guns" }, group.weapons.map((w) => {
      const button = el("button", { type: "button", className: `gun${w.level >= data.max ? " full" : ""}`, onclick: () => { picked = w.id; again(); if (scrollY > 260) scrollTo({ top: 0, behavior: "smooth" }); } },
        weaponArt(w.id), el("strong", {}, w.name), el("b", {}, w.level ? times(w.level, data.step) : ""), pips(w.level));
      button.setAttribute("aria-pressed", w.id === picked);
      return button;
    })))),
    el("h2", {}, data.cards.length ? `Коллекция: ${data.cards.length}` : "Коллекция"),
    data.cards.length ? el("div", { className: "skins" }, data.cards.map((card) => el("article", { className: `skin ${card.rarity}` }, skinArt(card),
      el("strong", {}, card.name), el("span", {}, `«${card.finish_name}»`), el("small", {}, `${card.rarity_name}, за ${card.level} уровень`))))
      : el("p", { className: "muted" }, "Карточки оружия дают за каждый пятый уровень профиля."));
}
