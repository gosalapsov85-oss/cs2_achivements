// Кейсы и апгрейд. Исход уже решён сервером, здесь только показ.
import { api, burst, coinRain, confirmButton, countUp, el, fail, fill, icon, iconPicker, num, reduced, sound, wait } from "./ui.js";

const CASE_ICONS = ["ammo-box", "briefcase", "cargo-crate", "strongbox", "locked-chest", "gift-trap"];
const TILE = 156, WINNER = 54, TILES = 62;
export const casino = { data: null, busy: false, skip: null };
let app; // { state, setBalance, refresh }
export const initCasino = (host) => { app = host; };

// Цвет показывает окупаемость приза: золото от ×20, серый — меньше половины цены.
const GRADES = [[20, "#ffcf3f", "cut-diamond"], [5, "#f0484f", "gold-bar"], [2, "#e044d6", "coins-pile"],
  [1, "#9a5bff", "cash"], [0.5, "#4f7bff", "two-coins"], [0, "#8fa0b5", "coins"]];
const grade = (value, price) => GRADES.find(([min]) => value / price >= min);
const best = (item) => Math.max(...item.prizes.map((p) => p.value));

function prizeTile(prize, price, extra = null) {
  const [, color, art] = grade(prize.value, price);
  return el("div", { className: "prize", c: color }, icon(art), el("b", {}, num(prize.value)), el("span", {}, prize.name), extra);
}

const pct = (n) => `${Number(n).toLocaleString("ru-RU", { maximumFractionDigits: 3 })}%`;

export async function casesView(root, id) {
  casino.data = await api("/api/casino");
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
    el("div", { className: "crates" },
      casino.data.cases.map((c) => {
        const [, color] = grade(best(c), c.price);
        return el("a", { className: "crate", href: `#cases/${c.id}`, c: color }, icon(c.icon), el("strong", {}, c.name),
          el("span", { className: "price" }, icon("two-coins"), num(c.price)), el("small", {}, `до ${num(best(c))}`));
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
  const stage = el("div", { className: "stage", c: color }, el("div", { className: "stage-idle" }, icon(item.icon)));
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

async function spin(stage, item, result, hurry) {
  const many = result.wins.length;
  const reels = result.wins.map((win) => {
    const strip = el("div", { className: "strip" }, Array.from({ length: TILES }, (_, i) =>
      prizeTile(i === WINNER ? win : randomPrize(item.prizes), item.price)));
    return { win, strip, node: el("div", { className: "reel" }, strip, el("i", { className: "marker" })) };
  });
  stage.className = `stage spinning${many > 1 ? " many" : ""}`;
  stage.replaceChildren(...reels.map((r) => r.node));
  sound.start();
  await Promise.all(reels.map((reel, i) => roll(reel, 6200 + i * 650, hurry)));
  await wait(reduced || hurry.now ? 0 : 450);

  const total = result.wins.reduce((sum, w) => sum + w.value, 0), cost = result.price * many;
  const top = result.wins.reduce((a, b) => (a.value >= b.value ? a : b));
  const [, color, art] = grade(top.value, result.price);
  const ratio = top.value / result.price;
  const amount = el("b", { className: "won" });
  const reveal = el("div", { className: `reveal${total >= cost ? " plus" : ""}`, c: color },
    total >= cost && el("i", { className: "rays" }), icon(art, "icon art"),
    el("div", {}, el("span", {}, many > 1 ? `Лучшее: ${top.name}` : top.name), amount,
      el("small", {}, total >= cost ? `В плюсе на ${num(total - cost)}` : `В минусе на ${num(cost - total)}`)));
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

async function bigWin(total, ratio, color) {
  const amount = el("b");
  const close = el("button", { className: "primary big" }, "Забрать");
  const layer = el("div", { className: "bigwin", c: color, role: "dialog", "aria-label": "Крупный выигрыш" },
    el("i", { className: "rays" }), el("strong", {}, "Занос!"), amount, el("span", {}, `×${ratio.toLocaleString("ru-RU", { maximumFractionDigits: 1 })} от цены кейса`), close);
  document.body.append(layer);
  if (!reduced) document.getElementById("view").animate(
    Array.from({ length: 10 }, () => ({ transform: `translate(${(Math.random() - 0.5) * 18}px, ${(Math.random() - 0.5) * 18}px)` })), { duration: 500 });
  sound.big();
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
    let price = Math.max(1, Math.round(fair / (1 - margin.valueAsNumber / 100)));
    if (margin.valueAsNumber > 0 && price <= fair) price = Math.floor(fair) + 1;
    summary.className = "summary";
    summary.replaceChildren("Средний выигрыш ", el("b", {}, num(Math.round(fair * 100) / 100)), ", цена кейса ", el("b", {}, num(price)));
  };
  const addRow = (p = { name: "", value: 100, chance: 0 }) => {
    const row = el("div", { className: "prize-row" },
      el("input", { value: p.name, maxLength: 40, placeholder: "Название", "aria-label": "Название приза" }),
      el("input", { type: "number", min: 0, step: 1, value: p.value, required: true, "aria-label": "Сколько кредитов" }),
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

// ---------- апгрейд ----------
export async function upgradeView(root) {
  casino.data = await api("/api/casino");
  const margin = casino.data.upgrade_margin / 100;
  let angle = 0;
  const wheel = el("div", { className: "wheel" });
  const pointer = el("i", { className: "pointer" });
  const chanceText = el("b"), hint = el("span");
  wheel.append(pointer, el("div", { className: "wheel-text" }, chanceText, hint));
  const stake = el("input", { type: "number", min: 1, step: 1, value: Math.max(1, Math.min(100, app.state.balance)), required: true });
  const target = el("input", { type: "number", min: 2, step: 1, required: true });
  const go = el("button", { className: "primary big" }, "Крутить");
  const chance = () => (stake.valueAsNumber / target.valueAsNumber) * (1 - margin);
  const paint = () => {
    const c = chance(), ok = c >= 0.0001 && c <= 0.9;
    wheel.className = "wheel";
    wheel.style.setProperty("--win", `${ok ? c * 360 : 0}deg`);
    chanceText.textContent = Number.isFinite(c) ? pct(Math.round(c * 10000) / 100) : "0%";
    hint.textContent = ok ? "шанс" : c > 0.9 ? "цель слишком мала" : "цель слишком велика";
    go.disabled = !ok;
  };
  const times = (k) => { target.value = Math.max(2, Math.ceil(stake.valueAsNumber * k)); paint(); };
  times(2);
  stake.oninput = target.oninput = paint;
  const form = el("form", { className: "panel form", onsubmit: async (event) => {
    event.preventDefault();
    if (casino.busy) return;
    casino.busy = true; go.disabled = true;
    const [bet, goal] = [stake.valueAsNumber, target.valueAsNumber];
    try {
      const result = await api("/api/casino/upgrade", "POST", { stake: bet, target: goal });
      paint(); go.disabled = true;
      app.setBalance(app.state.balance - bet);
      sound.start();
      const from = angle % 360, to = 360 * 7 + result.roll * 360;
      await turn(pointer, from, to, reduced ? 1 : 5600);
      angle = to;
      wheel.classList.add(result.won ? "hit" : "miss");
      hint.textContent = result.won ? `+${num(result.win)}` : "мимо";
      const box = wheel.getBoundingClientRect();
      if (result.won && goal / bet >= app.bigWin()) await bigWin(goal, goal / bet, "#ffcf3f");
      else if (result.won) { sound.win(); burst(box.left + box.width / 2, box.top + box.height / 2, ["#58d68d", "#ffcf3f", "#fff"], 130, 16); }
      else sound.lose();
      app.setBalance(result.balance);
      api("/api/casino/reveal", "POST").catch(() => {});
    } catch (error) { fail(error); }
    casino.busy = false; go.disabled = false;
    app.refresh();
  } },
    el("label", {}, "Ставка", stake),
    el("div", { className: "chips" }, [["10%", 0.1], ["50%", 0.5], ["Всё", 1]].map(([label, part]) => el("button", { type: "button", onclick: () => {
      const k = target.valueAsNumber / stake.valueAsNumber;
      stake.value = Math.max(1, Math.floor(app.state.balance * part)); times(k);
    } }, label))),
    el("label", {}, "Хочу получить", target),
    el("div", { className: "chips" }, [1.5, 2, 5, 10, 50].map((k) => el("button", { type: "button", onclick: () => times(k) }, `×${k.toLocaleString("ru-RU")}`))),
    go);
  fill(root, el("h1", {}, "Апгрейд"), el("div", { className: "upgrade-board" }, wheel, form),
    el("p", { className: "muted" }, `Стрелка в зелёной зоне — выигрыш. Маржа ${pct(casino.data.upgrade_margin)} уже учтена в шансе.`));
}

function turn(node, from, to, duration) {
  return new Promise((done) => {
    const start = performance.now();
    let last = 0;
    const frame = (now) => {
      const t = Math.min(1, (now - start) / duration);
      const at = from + (to - from) * (1 - (1 - t) ** 4);
      node.style.transform = `rotate(${at}deg)`;
      if (Math.floor(at / 18) !== last) { last = Math.floor(at / 18); sound.tick(); }
      if (t < 1) requestAnimationFrame(frame);
      else { sound.land(); done(); }
    };
    requestAnimationFrame(frame);
  });
}
