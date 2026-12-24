// Кейсы. Исход уже решён сервером, здесь только показ.
import { api, burst, coinRain, confirmButton, countUp, el, fail, fill, icon, iconPicker, num, reduced, sound, wait } from "./ui.js";
import { dailyCard } from "./daily.js";

const CASE_ICONS = ["ammo-box", "briefcase", "cargo-crate", "strongbox", "locked-chest", "gift-trap"];
const TILE = 156, WINNER = 54, TILES = 62;
export const casino = { data: null, busy: false, skip: null };
export let app; // { state, setBalance, refresh }
export const initCasino = (host) => { app = host; };

// Цвет показывает окупаемость приза: золото от ×20, серый — меньше половины цены.
const GRADES = [[20, "#ffcf3f", "cut-diamond"], [5, "#f0484f", "gold-bar"], [2, "#e044d6", "coins-pile"],
  [1, "#9a5bff", "cash"], [0.5, "#4f7bff", "two-coins"], [0, "#8fa0b5", "coins"]];
const grade = (value, price) => GRADES.find(([min]) => value / price >= min) || GRADES.at(-1); // бесплатный пустой приз: 0 / 0
const best = (item) => Math.max(...item.prizes.map((p) => p.value));

// Ящик с крышкой, замками и эмблемой. Цвет говорит, насколько крупный в нём приз.
export function crateArt(name, color) {
  const box = el("div", { className: "crate-art", c: color });
  box.innerHTML = `<svg viewBox="0 0 240 180" aria-hidden="true">
    <path class="floor" d="M22 164h196l14 12H8z"/>
    <path class="lid" d="M40 18h160l22 34H18z"/><path class="lid-edge" d="M40 18h160l3 5H37z"/><path class="rib" d="M66 18h12l-8 34H54zM162 18h12l12 34h-16z"/>
    <path class="gap" d="M18 52h204v7H18z"/>
    <path class="body" d="M18 59h204v96l-9 11H27l-9-11z"/><path class="stripe" d="M18 84h204v52H18z"/>
    <path class="rib" d="M44 59h18v107H44zM178 59h18v107h-18z"/><path class="shade" d="M18 146h204v9l-9 11H27l-9-11z"/>
    <path class="lock" d="M80 46h22v24H80zM138 46h22v24h-22z"/><path class="lock-in" d="M85 57h12v8H85zM143 57h12v8h-12z"/>
    <circle class="plate" cx="120" cy="110" r="37"/></svg>`;
  box.append(icon(name));
  return box;
}
// Полоса под кейсом: какая доля открытий даёт какой цвет.
const odds = (item) => el("div", { className: "odds", "aria-hidden": "true" }, [...item.prizes].sort((a, b) => a.value - b.value).map((p) => {
  const part = el("i", { c: grade(p.value, item.price)[1], title: `${p.name}: ${pct(p.chance)}` });
  part.style.flexGrow = Math.max(p.chance, 2);
  return part;
}));

function prizeTile(prize, price, extra = null) {
  const [, color, art] = grade(prize.value, price);
  return el("div", { className: "prize", c: color }, icon(art), el("b", {}, num(prize.value)), el("span", {}, prize.name), extra);
}

export const pct = (n) => `${Number(n).toLocaleString("ru-RU", { maximumFractionDigits: 3 })}%`;

export async function casesView(root, id) {
  let goal;
  [casino.data, goal] = await Promise.all([api("/api/casino"), api("/api/daily")]);
  if (id === "new") return editor(root, null);
  const [key, mode] = (id || "").split("-");
  const chosen = casino.data.cases.find((c) => c.id === Number(key));
  if (chosen) return mode === "edit" ? editor(root, chosen) : caseView(root, chosen);

  const { drops, totals, bonus } = casino.data;
  fill(root, 
    drops.length ? el("div", { className: "live" }, drops.map((d) => {
      const [, color, art] = grade(d.win, d.cost);
      return el("div", { className: "live-drop", c: color, title: `${d.source}: ${d.prize}` }, icon(art), el("b", {}, num(d.win)));
    })) : null,
    el("div", { className: "title-row" }, el("h1", {}, "Кейсы"),
      bonus.ready && el("button", { className: "primary", onclick: async (e) => {
        try {
          const { amount } = await api("/api/casino/bonus", "POST");
          sound.win(); burst(e.clientX, e.clientY, ["#ffcf3f", "#fff"], 60);
          e.target.remove(); app.refresh();
          return amount;
        } catch (error) { fail(error); }
      } }, `Забрать бонус дня: ${num(bonus.amount)}`)),
    dailyCard(goal),
    el("div", { className: "crates" },
      casino.data.cases.map((c) => {
        const [, color] = grade(best(c), c.price);
        return el("a", { className: "crate", href: `#cases/${c.id}`, c: color }, crateArt(c.icon, color), el("strong", {}, c.name),
          el("div", { className: "crate-line" }, el("span", { className: "price" }, icon("two-coins"), num(c.price)), el("small", {}, `до ${num(best(c))}`)), odds(c));
      }),
      el("a", { className: "crate add", href: "#cases/new" }, el("strong", {}, "Собрать свой кейс"), el("small", {}, "Призы, шансы и маржа"))),
    totals.count ? el("dl", { className: "totals" },
      [["Открыто", num(totals.count)], ["Потрачено", num(totals.spent)], ["Выиграно", num(totals.won)],
        ["Итог", `${totals.won >= totals.spent ? "+" : "−"}${num(Math.abs(totals.won - totals.spent))}`], ["Лучший занос", num(totals.best)]]
        .map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, v)))) : null,
  );
}

function caseView(root, item) {
  let count = 1;
  const [, color] = grade(best(item), item.price);
  const stage = el("div", { className: "stage", c: color }, el("div", { className: "stage-idle" }, crateArt(item.icon, color)));
  const open = el("button", { className: "primary big" });
  const label = () => { open.replaceChildren(count > 1 ? `Открыть ${count} за ${num(item.price * count)}` : `Открыть за ${num(item.price)}`); };
  const counts = el("div", { className: "chips", role: "group", "aria-label": "Сколько кейсов открыть" }, [1, 2, 3, 4, 5].map((n) =>
    el("button", { type: "button", "aria-pressed": String(n === 1), onclick: (e) => {
      if (casino.busy) return;
      count = n; label();
      counts.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === e.target)));
    } }, `×${n}`)));
  const skip = el("button", { type: "button", className: "quiet", hidden: true }, "Пропустить");
  label();
  open.onclick = async () => {
    if (casino.busy) return;
    casino.busy = true;
    open.disabled = true; skip.hidden = false;
    const hurry = { now: false };
    skip.onclick = casino.skip = () => { hurry.now = true; };
    try {
      const result = await api("/api/casino/open", "POST", { id: item.id, count });
      app.setBalance(app.state.balance - result.price * count);
      await spin(stage, item, result, hurry);
      app.setBalance(result.balance);
      api("/api/casino/reveal", "POST").catch(() => {});
    } catch (error) { fail(error); }
    casino.busy = false;
    open.disabled = false; skip.hidden = true;
    app.refresh();
  };
  fill(root, 
    el("div", { className: "title-row" }, el("a", { href: "#cases", className: "back" }, "Все кейсы"), el("h1", {}, item.name),
      el("a", { className: "button quiet", href: `#cases/${item.id}-edit` }, "Изменить")),
    stage,
    el("div", { className: "controls" }, counts, open, skip),
    el("h2", {}, "Что внутри"),
    el("div", { className: "prizes" }, [...item.prizes].sort((a, b) => b.value - a.value).map((p) =>
      prizeTile(p, item.price, el("em", {}, pct(p.chance))))),
    el("p", { className: "muted" }, `В среднем возвращается ${num(item.average)} из ${num(item.price)}, это ${pct(item.return)}. Лента заполнена по тем же шансам.`),
  );
}

function randomPrize(prizes) {
  let roll = Math.random() * 100;
  return prizes.find((p) => (roll -= p.chance) < 0) || prizes[0];
}

export async function spin(stage, item, result, hurry) {
  const many = result.wins.length;
  const reels = result.wins.map((win) => {
    const strip = el("div", { className: "strip" }, Array.from({ length: TILES }, (_, i) =>
      prizeTile(i === WINNER ? win : randomPrize(item.prizes), item.price)));
    return { win, strip, node: el("div", { className: "reel" }, strip, el("i", { className: "marker" })) };
  });
  stage.className = `stage spinning${many > 1 ? " many" : ""}`;
  stage.replaceChildren(...reels.map((r) => r.node));
  sound.case();
  await Promise.all(reels.map((reel, i) => roll(reel, 6200 + i * 650, hurry)));
  await wait(reduced || hurry.now ? 0 : 450);

  const total = result.wins.reduce((sum, w) => sum + w.value, 0), cost = result.free ? 0 : result.price * many;
  const top = result.wins.reduce((a, b) => (a.value >= b.value ? a : b));
  const [, color, art] = grade(top.value, result.price);
  const ratio = top.value / result.price;
  const amount = el("b", { className: "won" });
  const reveal = el("div", { className: `reveal${total >= cost ? " plus" : ""}`, c: color },
    total >= cost && el("i", { className: "rays" }), icon(art, "icon art"),
    el("div", {}, el("span", {}, many > 1 ? `Лучшее: ${top.name}` : top.name), amount,
      el("small", {}, result.free ? "Бесплатный кейс" : total >= cost ? `В плюсе на ${num(total - cost)}` : `В минусе на ${num(cost - total)}`)));
  stage.append(reveal);
  countUp(amount, total);
  const box = stage.getBoundingClientRect(), x = box.left + box.width / 2, y = box.top + box.height / 2;
  if (ratio >= app.bigWin()) await bigWin(total, ratio, color);
  else if (total >= cost) { sound.win(); burst(x, y, [color, "#ffffff", "#ffcf3f"], 90); }
  else sound.lose();
}

function roll({ strip, node }, duration, hurry) {
  return new Promise((done) => {
    const size = node.closest(".many") ? 118 : TILE;
    // Случайная точка внутри победной плитки, как на настоящей ленте.
    const stop = WINNER * size + size * (0.1 + Math.random() * 0.8) - node.clientWidth / 2;
    const marker = node.querySelector(".marker");
    let start = performance.now(), last = 0;
    const settle = () => {
      const centre = WINNER * size + size / 2 - node.clientWidth / 2;
      strip.style.transition = "transform .35s cubic-bezier(.3,1.6,.6,1)";
      strip.style.transform = `translateX(${-centre}px)`;
      strip.children[WINNER].classList.add("winner");
      node.classList.add("landed");
      sound.land();
      done();
    };
    const frame = (now) => {
      if (hurry.now) start = Math.min(start, now - duration);
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - (1 - t) ** 4.2;
      const x = stop * eased;
      strip.style.transform = `translateX(${-x}px)`;
      const tile = Math.floor((x + node.clientWidth / 2) / size);
      if (tile !== last) {
        last = tile;
        if (!hurry.now) sound.tick();
        marker.animate([{ transform: "translateX(-50%) rotate(-6deg)" }, { transform: "translateX(-50%)" }], { duration: 110 });
      }
      if (t < 1) requestAnimationFrame(frame);
      else settle();
    };
    if (reduced) { hurry.now = true; }
    requestAnimationFrame(frame);
  });
}

export async function bigWin(total, ratio, color, from = "цены кейса") {
  const amount = el("b");
  const close = el("button", { className: "primary big" }, "Забрать");
  const layer = el("div", { className: "bigwin", c: color, role: "dialog", "aria-label": "Крупный выигрыш" },
    el("i", { className: "rays" }), el("strong", {}, "Занос!"), amount, el("span", {}, `×${ratio.toLocaleString("ru-RU", { maximumFractionDigits: 1 })} от ${from}`), close);
  document.body.append(layer);
  if (!reduced) document.getElementById("view").animate(
    Array.from({ length: 10 }, () => ({ transform: `translate(${(Math.random() - 0.5) * 18}px, ${(Math.random() - 0.5) * 18}px)` })), { duration: 500 });
  sound.jackpot();
  coinRain();
  burst(innerWidth / 2, innerHeight / 2, [color, "#ffcf3f", "#ffffff"], 180, 20);
  countUp(amount, total, 1900);
  close.focus();
  await new Promise((done) => { close.onclick = done; layer.onkeydown = (e) => e.key === "Escape" && done(); });
  layer.remove();
}

// ---------- редактор ----------
function editor(root, item) {
  const rows = el("div", { className: "prize-rows" });
  const summary = el("output", { className: "summary" });
  const name = el("input", { value: item?.name || "", maxLength: 40, required: true, placeholder: "Например, 50/50" });
  const margin = el("input", { type: "number", min: 0, max: 90, step: 0.1, value: item?.margin ?? 1, required: true });
  const picker = iconPicker(CASE_ICONS, item?.icon || CASE_ICONS[0]);
  const read = () => [...rows.children].map((row) => {
    const [title, value, chance] = row.querySelectorAll("input");
    return { name: title.value, value: value.valueAsNumber, chance: chance.valueAsNumber };
  });
  const calc = () => {
    const prizes = read(), sum = Math.round(prizes.reduce((s, p) => s + (p.chance || 0), 0) * 1000) / 1000;
    const fair = prizes.reduce((s, p) => s + (p.value || 0) * (p.chance || 0), 0) / 100;
    if (sum !== 100) {
      summary.className = "summary bad";
      summary.textContent = `Сумма шансов ${pct(sum)}: ${sum < 100 ? `не хватает ${pct(100 - sum)}` : `лишние ${pct(sum - 100)}`}`;
      return;
    }
    // Та же формула, что на сервере (casino.case_price).
    const steps = prizes.every((p) => Number.isInteger(p.value)) ? 1 : 10;
    let price = Math.max(1, Math.round(fair / (1 - margin.valueAsNumber / 100) * steps));
    if (margin.valueAsNumber > 0 && price <= fair * steps + 1e-9) price = Math.floor(fair * steps + 1e-9) + 1;
    price /= steps;
    if (price < casino.data.min_stake) {
      summary.className = "summary bad";
      summary.textContent = `Цена ${num(price)}, а минимум ${num(casino.data.min_stake)}: увеличьте призы`;
      return;
    }
    summary.className = "summary";
    summary.replaceChildren("Средний выигрыш ", el("b", {}, num(Math.round(fair * 100) / 100)), ", цена кейса ", el("b", {}, num(price)));
  };
  const addRow = (p = { name: "", value: 100, chance: 0 }) => {
    const row = el("div", { className: "prize-row" },
      el("input", { value: p.name, maxLength: 40, placeholder: "Название", "aria-label": "Название приза" }),
      el("input", { type: "number", min: 0, step: "any", value: p.value, required: true, "aria-label": "Сколько кредитов" }),
      el("input", { type: "number", min: 0.001, max: 100, step: 0.001, value: p.chance, required: true, "aria-label": "Шанс, %" }),
      el("button", { type: "button", className: "quiet", onclick: () => { row.remove(); calc(); } }, "Убрать"));
    rows.append(row);
  };
  (item?.prizes || [{ name: "Выигрыш", value: 150, chance: 50 }, { name: "Утешение", value: 50, chance: 50 }]).forEach(addRow);
  const form = el("form", { className: "panel form", oninput: calc, onsubmit: async (event) => {
    event.preventDefault();
    const body = { name: name.value, margin: margin.valueAsNumber, icon: picker.querySelector(":checked").value, prizes: read() };
    try {
      await api(item ? `/api/cases/${item.id}` : "/api/cases", item ? "PUT" : "POST", body);
      location.hash = item ? `#cases/${item.id}` : "#cases";
    } catch (error) { fail(error); }
  } },
    el("div", { className: "fields" }, el("label", {}, "Название", name), el("label", {}, "Маржа, %", margin)),
    picker,
    el("div", { className: "prize-row head" }, el("span", {}, "Приз"), el("span", {}, "Кредиты"), el("span", {}, "Шанс, %"), el("span")),
    rows,
    el("div", { className: "controls left" }, el("button", { type: "button", onclick: () => { addRow(); calc(); } }, "Добавить приз"), summary),
    el("div", { className: "controls left" }, el("button", { className: "primary" }, "Сохранить кейс"),
      item && confirmButton("Удалить кейс", "Точно удалить?", async () => {
        try { await api(`/api/cases/${item.id}`, "DELETE"); location.hash = "#cases"; } catch (error) { fail(error); }
      }, "quiet")));
  fill(root, el("div", { className: "title-row" }, el("a", { href: item ? `#cases/${item.id}` : "#cases", className: "back" }, "Назад"),
    el("h1", {}, item ? "Изменить кейс" : "Новый кейс")), form);
  calc();
}
