// Серверы: сайты, где их выбирают, и вход по адресу. В игре сайт открывается прямо в меню.
import { api, confirmButton, el, fail, fill, toast } from "./ui.js";
import { app } from "./app.js";

export async function serversView(root) { draw(root, await api("/api/servers")); }

function draw(root, data) {
  const act = async (...args) => { try { draw(root, await api(...args)); } catch (error) { fail(error); } };
  const join = async (address) => {
    try {
      const done = await api("/api/servers/connect", "POST", { address, launch: app.inGame });
      if (!app.inGame) location.href = done.url; // в игре ссылку откроет оверлей
      toast(done.address, { label: "Подключаемся", art: "gamepad" });
      draw(root, await api("/api/servers"));
    } catch (error) { fail(error); }
  };
  const link = (props, url, ...inside) => el("a", { ...props, href: url, ...(app.inGame ? {} : { target: "_blank", rel: "noopener noreferrer" }) }, ...inside);
  const host = (url) => { try { return new URL(url).hostname; } catch { return url; } };
  const address = el("input", { required: true, maxLength: 300, spellcheck: false, autocomplete: "off", placeholder: "connect 1.2.3.4:27015", "aria-label": "Адрес сервера" });
  const name = el("input", { maxLength: 40, placeholder: "Название" }), url = el("input", { required: true, maxLength: 300, placeholder: "https://site.ru" });
  fill(root, el("h1", {}, "Серверы"),
    el("form", { className: "join", onsubmit: (event) => { event.preventDefault(); join(address.value); } }, address, el("button", { className: "primary" }, "Подключиться")),
    data.recent.length > 0 && el("div", { className: "chips" }, data.recent.map((r) => el("button", { type: "button", onclick: () => join(`connect ${r.address}${r.password ? `; password ${r.password}` : ""}`) }, r.address)),
      el("button", { type: "button", className: "quiet", onclick: () => act("/api/servers/recent", "DELETE") }, "Очистить")),
    el("div", { className: "nets" }, data.sites.map((site) => el("article", { className: "net" }, link({ className: "net-main" }, site.url, el("strong", {}, site.name), el("span", {}, site.note)),
      site.pages.length > 0 && el("div", { className: "chips" }, site.pages.map((page) => link({ className: "button" }, page.url, page.name))))),
    data.own.map((site) => el("article", { className: "net" }, link({ className: "net-main" }, site.url, el("strong", {}, site.name), el("span", {}, host(site.url))),
      el("div", { className: "chips" }, confirmButton("Убрать", "Точно убрать?", () => act(`/api/servers/sites/${site.id}`, "DELETE"), "quiet"))))),
    el("form", { className: "panel form", onsubmit: (event) => { event.preventDefault(); act("/api/servers/sites", "POST", { name: name.value, url: url.value }); } },
      el("h2", {}, "Добавить свой сайт"), el("div", { className: "fields" }, el("label", {}, "Ссылка", url), el("label", {}, "Название", name)), el("div", {}, el("button", {}, "Добавить"))));
}
