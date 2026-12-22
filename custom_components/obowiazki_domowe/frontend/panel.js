// Panel "Obowiązki" dla Home Assistant. Bez zależności i bez budowania.

const DOMAIN = "obowiazki_domowe";
const VERSION = new URL(import.meta.url).searchParams.get("v");
const DAYS = ["Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd"];
const PARTS = [
  ["morning", "☀️ Rano"],
  ["any", "W ciągu dnia"],
  ["evening", "🌙 Wieczorem"],
];
const PART_NAMES = { morning: "rano", evening: "wieczorem" };
// Pora dnia do wysłania razem z zadaniem; zadanie „kiedykolwiek” jej nie ma.
const partOf = (item) => (item.part && item.part !== "any" ? { part: item.part } : {});
const withPart = (name, item) => (PART_NAMES[item.part] ? `${name} (${PART_NAMES[item.part]})` : name);
const STATUS = {
  pending: "Czeka na rodzica",
  approved: "Zrobione",
  missed: "Niezrobione",
};
const EMOJI = {
  children: (
    "🙂 😀 😎 🤓 🥳 🤩 😇 🤠 👧 👦 🧒 👶 👸 🤴 🧚 🦸 🥷 🧙 🤖 👽 🦊 🐱 🐶 🐰 🐻 🐼 🐨 🐯 🦁 🐸 🐵 🦄 " +
    "🐧 🦉 🐢 🦖 🐬 🦋 🐝 🐞 ⚽ 🏀 🎮 🎨 🎸 🚀 🌈 ⭐ 🌸 🔥"
  ).split(" "),
  chores: (
    "🧹 🧽 🧼 🪣 🧺 👕 🧦 👟 🛏️ 🛋️ 🚪 🪟 🍽️ 🥣 🍳 🥪 🛒 🗑️ ♻️ 📦 🧸 🧩 📚 🎒 ✏️ 📝 🎹 🪥 🛁 🚿 🚽 🪴 " +
    "🌻 🍂 ❄️ 🐕 🐈 🐠 🐹 🦜 🚗 🚲 🔧 💡 📬 👶 👵 ⏰ 😴 ✅"
  ).split(" "),
  rewards: (
    "🎁 💰 🪙 💵 🐷 📱 💻 🎮 🕹️ 📺 🎬 🍿 🎧 🎵 🍦 🍕 🍔 🍟 🍫 🍬 🍩 🧁 🥤 🍓 🏊 ⛸️ 🎳 🎡 🎢 🎪 🦁 🏰 " +
    "🏕️ 🚲 🛴 🛹 ⚽ 🧸 🧩 🪀 🎨 📚 👕 👟 🌙 👯 🎉 🏆 🥇 ⭐"
  ).split(" "),
};
const LOG_LABELS = {
  chore_claimed: "Zgłoszone",
  chore_approved: "Zatwierdzone",
  chore_rejected: "Do poprawki",
  chore_missed: "Niezrobione",
  chore_unapproved: "Niezatwierdzone do północy",
  points_returned: "Zwrot odjętych punktów",
  reward_requested: "Prośba o nagrodę",
  reward_approved: "Nagroda przyznana",
  reward_rejected: "Nagroda odrzucona, punkty wróciły",
  points_adjusted: "Korekta punktów",
  money_paid: "Wypłata",
  screen_time_used: "Czas ekranu",
};

// Tekst trafia do DOM zawsze jako tekst, nigdy jako HTML.
function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "value" || key === "checked") el[key] = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

const CSS = `
  :host { display: block; min-height: 100vh; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    -webkit-tap-highlight-color: transparent; }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  header { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 8px;
    min-height: 56px; padding: 0 12px; background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); }
  header h1 { font-size: 20px; font-weight: 400; margin: 0; }
  .menu { background: none; border: 0; color: inherit; font-size: 22px; width: 44px; height: 44px; cursor: pointer; }
  nav { display: flex; overflow-x: auto; scrollbar-width: none; background: var(--card-background-color);
    border-bottom: 1px solid var(--divider-color); padding: 0 8px; }
  nav button { flex: none; min-height: 48px; padding: 0 14px; background: none; border: 0;
    border-bottom: 3px solid transparent; color: var(--secondary-text-color); font: inherit; cursor: pointer; }
  nav button[aria-current] { color: var(--primary-text-color); border-color: var(--primary-color); font-weight: 500; }
  .badge { display: inline-block; min-width: 20px; margin-left: 6px; padding: 1px 6px; border-radius: 10px;
    background: var(--error-color, #db4437); color: #fff; font-size: 12px; text-align: center; }
  main { max-width: 1100px; margin: 0 auto; padding: 16px; }
  .columns { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr));
    align-items: start; }
  .card { background: var(--card-background-color); border-radius: var(--ha-card-border-radius, 12px);
    border: 1px solid var(--divider-color); padding: 16px; }
  .card + .card { margin-top: 12px; }
  .columns > .card + .card { margin-top: 0; }
  h2 { font-size: 20px; font-weight: 500; margin: 0; overflow-wrap: anywhere; }
  h3 { font-size: 15px; font-weight: 500; margin: 20px 0 8px; }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .balances { display: flex; flex-wrap: wrap; gap: 4px 20px; margin-top: 12px; align-items: baseline; }
  .balances .big { font-size: 34px; font-weight: 600; }
  .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 14px; }
  .stat { padding: 12px 6px; border-radius: 10px; background: var(--primary-background-color); text-align: center; }
  .stat b { display: block; font-size: 22px; font-weight: 600; overflow-wrap: anywhere; }
  .item { display: flex; align-items: center; gap: 12px; padding: 10px 0; border-top: 1px solid var(--divider-color); }
  .card.item { flex-wrap: wrap; padding: 12px 16px; }
  .card.item .grow { flex-basis: 180px; }
  .card.item .actions { margin-left: auto; }
  .joint { flex-wrap: wrap; }
  .joint .picks { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; width: 100%; }
  .joint .picks.end { justify-content: flex-end; }
  .chip[aria-pressed=true] { border-color: var(--primary-color); box-shadow: inset 0 0 0 1px var(--primary-color); }
  .chip[aria-pressed=true]::before { content: "✓ "; }
  .emoji { flex: none; width: 34px; font-size: 26px; text-align: center; }
  .grow { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .done .name { text-decoration: line-through; color: var(--secondary-text-color); }
  .btn { min-height: 44px; padding: 0 16px; border-radius: 10px; border: 1px solid var(--divider-color);
    background: transparent; color: var(--primary-text-color); font: inherit; font-weight: 500; cursor: pointer; }
  .btn.primary { background: var(--primary-color); border-color: var(--primary-color);
    color: var(--text-primary-color, #fff); }
  .btn.danger { color: var(--error-color, #db4437); }
  .btn:disabled { opacity: .5; cursor: default; }
  button:focus-visible, input:focus-visible, select:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; }
  .bar { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 16px; }
  .filters { display: grid; gap: 12px; margin-bottom: 16px; }
  .day { font-size: 16px; margin-bottom: 10px; }
  .more { justify-content: center; margin-top: 16px; }
  .plus { color: var(--success-color, #2e7d32); } .minus { color: var(--error-color, #db4437); }
  .empty { text-align: center; padding: 32px 16px; }
  dialog { width: min(480px, calc(100vw - 24px)); max-height: 90vh; overflow: auto; border: 0; padding: 20px;
    border-radius: 16px; background: var(--card-background-color); color: var(--primary-text-color); }
  dialog::backdrop { background: rgba(0, 0, 0, .5); }
  label.field, fieldset { display: block; margin: 14px 0 0; border: 0; padding: 0; }
  .caption { display: block; margin-bottom: 4px; font-size: 14px; color: var(--secondary-text-color); }
  input:not([type=checkbox]), select { width: 100%; min-height: 44px; padding: 8px 10px; font: inherit; font-size: 16px;
    color: inherit; background: var(--primary-background-color); border: 1px solid var(--divider-color); border-radius: 8px; }
  input[type=checkbox] { width: 20px; height: 20px; flex: none; accent-color: var(--primary-color); }
  .check { display: flex; align-items: center; gap: 10px; min-height: 44px; cursor: pointer; }
  .checks { display: flex; flex-wrap: wrap; gap: 0 18px; }
  .palette { display: grid; grid-template-columns: repeat(auto-fill, minmax(44px, 1fr)); gap: 4px; max-height: 148px;
    margin-top: 8px; padding: 4px; overflow-y: auto; border: 1px solid var(--divider-color); border-radius: 8px; }
  .palette button { min-height: 44px; padding: 0; border: 2px solid transparent; border-radius: 8px; background: none;
    font-size: 24px; line-height: 1; cursor: pointer; }
  .palette button:hover { background: var(--secondary-background-color); }
  .palette button[aria-pressed=true] { border-color: var(--primary-color); background: var(--secondary-background-color); }
  .choice { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 8px; }
  .choice .btn { padding: 0 8px; }
  .choice .btn[aria-pressed=true] { border-color: var(--primary-color); box-shadow: inset 0 0 0 1px var(--primary-color); }
  .choice .btn[aria-pressed=true]::before { content: "✓ "; }
  summary { min-height: 44px; display: flex; align-items: center; cursor: pointer; font-weight: 500; margin-top: 16px; }
  .hint { margin-top: 4px; font-size: 13px; color: var(--secondary-text-color); }
  .error { color: var(--error-color, #db4437); margin-top: 12px; }
  dialog .actions { justify-content: flex-end; margin-top: 20px; }
  .toast { position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%); z-index: 5; max-width: 90vw;
    padding: 12px 18px; border-radius: 10px; background: #323232; color: #fff; }
`;

class ObowiazkiDomowePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._view = h("div");
    this._dialogs = h("div");
    this.shadowRoot.append(h("style", {}, CSS), this._view, this._dialogs);
    this._tab = "today";
    this._picked = new Map();
    this._filter = { view: "done", child: null, limit: 50 };
  }

  set hass(hass) {
    this._hass = hass;
    this._subscribe();
  }

  set narrow(narrow) {
    if (this._narrow === narrow) return;
    this._narrow = narrow;
    this._render();
  }

  connectedCallback() {
    this._subscribe();
    this._render();
  }

  disconnectedCallback() {
    const subscription = this._subscription;
    this._subscription = null;
    subscription?.then((unsubscribe) => unsubscribe?.()).catch(() => {});
  }

  _subscribe() {
    if (!this._hass || !this.isConnected || this._subscription) return;
    this._subscription = this._hass.connection.subscribeMessage(
      (state) => {
        this._state = state;
        if (!state.children.some((c) => c.id === this._filter.child)) this._filter.child = null;
        this._render();
        this._checkVersion();
        if (this._tab === "history") this._loadHistory();
      },
      { type: `${DOMAIN}/subscribe` },
    );
    this._subscription.catch(() => this._toast("Nie udało się połączyć z integracją."));
  }

  // Po aktualizacji integracji otwarty panel jest nieaktualny, więc wczytuje się ponownie.
  _checkVersion() {
    const version = this._state?.version;
    if (!VERSION || !version || version === VERSION || this.shadowRoot.querySelector("dialog")) return;
    const key = `${DOMAIN}_reloaded`;
    if (sessionStorage.getItem(key) === version) {
      // Jedna próba wystarczy, inaczej strona mogłaby odświeżać się bez końca.
      if (!this._outdated) this._toast("Jest nowa wersja panelu. Zamknij aplikację i otwórz ją ponownie.");
      this._outdated = true;
      return;
    }
    sessionStorage.setItem(key, version);
    location.reload();
  }

  async _send(type, data) {
    return this._hass.callWS({ type: `${DOMAIN}/${type}`, ...data });
  }

  // Polecenie z przycisku: blokuje podwójne kliknięcie i pokazuje błąd.
  _action(type, data) {
    return async (event) => {
      // Przy zatwierdzaniu blokuje też drugi przycisk, żeby nie wysłać obu decyzji.
      const button = event.currentTarget;
      const group = button.closest(".decision") || button;
      const buttons = group === button ? [button] : [...group.querySelectorAll("button")];
      buttons.forEach((b) => (b.disabled = true));
      try {
        await this._send(type, data);
      } catch (err) {
        this._toast(err.message || "Coś poszło nie tak.");
        buttons.forEach((b) => (b.disabled = false));
      }
    };
  }

  _toast(text) {
    const toast = h("div", { class: "toast", role: "alert" }, text);
    this._dialogs.append(toast);
    setTimeout(() => toast.remove(), 4000);
  }

  // --- formatowanie ---

  _money(value) {
    return new Intl.NumberFormat("pl-PL", { style: "currency", currency: this._state.currency }).format(value);
  }

  _rewardValue(reward) {
    if (reward.kind === "money") return this._money(reward.amount);
    if (reward.kind === "screen_time") return `${reward.amount} min ekranu`;
    return "";
  }

  _child(id) {
    return this._state.children.find((child) => child.id === id);
  }

  _date(iso) {
    return new Date(`${iso}T12:00:00`).toLocaleDateString("pl-PL", { day: "numeric", month: "long" });
  }

  // --- widok ---

  _render() {
    const state = this._state;
    const menu =
      this._narrow &&
      h(
        "button",
        {
          class: "menu",
          "aria-label": "Menu",
          onclick: () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })),
        },
        "☰",
      );
    const header = h("header", {}, menu, h("h1", {}, "Obowiązki"));
    if (!state) {
      this._view.replaceChildren(header, h("main", {}, h("p", { class: "muted" }, "Wczytuję…")));
      return;
    }
    const tabs = { today: ["Dzisiaj", this._today], balances: ["Punkty i salda", this._balances] };
    if (state.is_admin) {
      const waiting = state.claims.length + state.redemptions.length;
      tabs.review = ["Do zatwierdzenia", this._review, waiting];
      tabs.children = ["Dzieci", this._children];
      tabs.chores = ["Zadania", this._chores];
      tabs.rewards = ["Nagrody", this._rewards];
    }
    tabs.history = ["Dziennik", this._history];
    if (state.is_admin) tabs.settings = ["Ustawienia", this._settings];
    if (!tabs[this._tab]) this._tab = "today";

    const scroll = this._view.querySelector("nav")?.scrollLeft || 0;
    const nav = h(
      "nav",
      {},
      Object.entries(tabs).map(([id, [label, , count]]) =>
        h(
          "button",
          {
            "aria-current": id === this._tab && "page",
            onclick: () => {
              this._tab = id;
              this._render();
              if (id === "history") this._loadHistory();
            },
          },
          label,
          count ? h("span", { class: "badge" }, String(count)) : null,
        ),
      ),
    );
    this._view.replaceChildren(header, nav, h("main", {}, tabs[this._tab][1].call(this)));
    nav.scrollLeft = scroll;
  }

  _empty(text, label, onclick) {
    return h(
      "div",
      { class: "card empty" },
      h("p", {}, text),
      label && h("button", { class: "btn primary", onclick }, label),
    );
  }

  _today() {
    const { children, is_admin } = this._state;
    if (!children.length) {
      return is_admin
        ? this._empty("Zacznij od dodania dziecka.", "Dodaj dziecko", () => this._editChild())
        : this._empty("Rodzic nie dodał jeszcze żadnego dziecka.");
    }
    const { joint } = this._state;
    return h(
      "div",
      {},
      joint.length
        ? h(
            "section",
            { class: "card", style: "margin-bottom:16px" },
            h("h2", { style: "margin-bottom:12px" }, "👥 Wspólne zadania"),
            this._byPart(joint, (item) => this._jointRow(item)),
          )
        : null,
      h("div", { class: "columns" }, children.map((child) => this._childCard(child))),
    );
  }

  _balances() {
    const { children, redemptions, log } = this._state;
    if (!children.length) return this._empty("Nie ma jeszcze żadnego dziecka.");
    const stat = (value, label) => h("div", { class: "stat" }, h("b", {}, value), h("span", { class: "muted" }, label));
    return h(
      "div",
      { class: "columns" },
      children.map((child) => {
        const reserved = redemptions.filter((r) => r.child_id === child.id).reduce((sum, r) => sum + r.cost, 0);
        const changes = log.filter((e) => e.child_id === child.id && (e.points || e.money || e.minutes)).slice(0, 5);
        return h(
          "section",
          { class: "card" },
          h("h2", {}, `${child.emoji || "🙂"} ${child.name}`),
          h(
            "div",
            { class: "stats" },
            stat(String(child.points), "punkty"),
            stat(this._money(child.money), "kieszonkowe"),
            stat(`${child.screen_minutes} min`, "czas ekranu"),
          ),
          reserved ? h("p", { class: "muted" }, `Na nagrody czekające na rodzica zarezerwowano ${reserved} pkt.`) : null,
          changes.length ? h("h3", {}, "Ostatnie zmiany") : null,
          changes.map((e) =>
            h(
              "div",
              { class: "item" },
              h("div", { class: "grow" }, e.text, h("div", { class: "muted" }, LOG_LABELS[e.kind] || e.kind)),
              this._change(e),
            ),
          ),
        );
      }),
    );
  }

  _change(e) {
    const signed = (value, text) => h("div", { class: value > 0 ? "plus" : "minus" }, `${value > 0 ? "+" : "−"}${text}`);
    return h(
      "div",
      {},
      e.points ? signed(e.points, `${Math.abs(e.points)} pkt`) : null,
      e.money ? signed(e.money, this._money(Math.abs(e.money))) : null,
      e.minutes ? signed(e.minutes, `${Math.abs(e.minutes)} min`) : null,
    );
  }

  _names(names) {
    return new Intl.ListFormat("pl", { type: "conjunction" }).format(names);
  }

  // Jedno zadanie dla kilkorga dzieci: najpierw wybór, kto je zrobił.
  _jointRow(item) {
    const children = this._state.children;
    const done = item.done_by.map((id) => item.children.find((c) => c.id === id)?.name).filter(Boolean);
    const head = (details) => [
      h("span", { class: "emoji" }, item.status === "approved" ? "✅" : item.emoji || "🧹"),
      h("div", { class: "grow" }, h("div", { class: "name" }, item.name), h("div", { class: "muted" }, details.join(" · "))),
    ];
    if (item.status !== "todo") {
      this._picked.delete(`${item.chore_id}@${item.part}`);
      const mine = item.done_by.find((id) => children.some((c) => c.id === id));
      return h(
        "div",
        { class: `item ${item.status === "approved" ? "done" : ""}` },
        head([
          done.length > 1 ? `Razem: ${this._names(done)}` : done[0],
          `${done.length > 1 ? "po " : ""}+${item.points} pkt`,
          STATUS[item.status],
        ]),
        item.status === "pending" && mine
          ? h(
              "button",
              { class: "btn", onclick: this._action("unclaim", { child_id: mine, chore_id: item.chore_id, ...partOf(item) }) },
              "Cofnij",
            )
          : null,
      );
    }

    const all = item.children.map((c) => c.id);
    // Dziecko na własnym koncie zgłasza siebie, ewentualnie razem z innymi.
    const self = this._state.linked && children.length === 1 ? children[0].id : null;
    const pickKey = `${item.chore_id}@${item.part}`;
    const picked = new Set([...(this._picked.get(pickKey) || [])].filter((id) => all.includes(id)));
    if (self) picked.add(self);
    this._picked.set(pickKey, picked);

    const allowed = this._canClaim(item);
    const summary = h("span", { class: "muted", "aria-live": "polite" });
    const save = h(
      "button",
      {
        class: "btn primary",
        onclick: (event) =>
          this._action("claim", {
            child_ids: all.filter((id) => picked.has(id)),
            chore_id: item.chore_id,
            ...partOf(item),
          })(event),
      },
      "Zrobione!",
    );
    const chips = item.children.map((c) =>
      h(
        "button",
        {
          class: "btn chip",
          disabled: c.id === self,
          onclick: () => {
            if (!picked.delete(c.id)) picked.add(c.id);
            refresh();
          },
        },
        c.name,
      ),
    );
    const together = h(
      "button",
      {
        class: "btn primary",
        disabled: !allowed,
        onclick: this._action("claim", { child_ids: all, chore_id: item.chore_id, ...partOf(item) }),
      },
      all.length > 2 ? "Zrobione przez wszystkich" : "Zrobione wspólnie",
    );
    const refresh = () => {
      chips.forEach((chip, index) => chip.setAttribute("aria-pressed", String(picked.has(all[index]))));
      save.disabled = !picked.size || !allowed;
      if (!picked.size) summary.textContent = "Kto to zrobił?";
      else summary.textContent = picked.size > 1 ? `Każde dostanie ${item.together_points} pkt` : `+${item.points} pkt`;
    };
    refresh();
    return h(
      "div",
      { class: "item joint" },
      head(
        [
          `+${item.points} pkt, razem po ${item.together_points} pkt`,
          !item.available && this._partHint(item),
          item.penalty && `−${item.penalty} pkt dla każdego, jeśli nikt nie zrobi`,
          item.due_date && `do ${this._date(item.due_date)}`,
        ].filter(Boolean),
      ),
      h("div", { class: "picks" }, chips, summary),
      h("div", { class: "picks end" }, save, together),
    );
  }

  _childCard(child) {
    const requests = this._state.redemptions.filter((r) => r.child_id === child.id);
    const own = child.today.filter((item) => !item.joint);
    return h(
      "section",
      { class: "card" },
      h("h2", {}, `${child.emoji || "🙂"} ${child.name}`),
      h(
        "div",
        { class: "balances" },
        h("span", {}, h("span", { class: "big" }, String(child.points)), " pkt"),
        h("span", {}, `💰 ${this._money(child.money)}`),
        h("span", {}, `📱 ${child.screen_minutes} min`),
      ),
      own.length ? null : h("h3", {}, "Zadania"),
      own.length
        ? this._byPart(own, (item) => this._choreRow(child, item), "Zadania")
        : h("p", { class: "muted" }, child.today.length ? "Na dziś są tylko zadania wspólne." : "Na dziś nie ma zadań."),
      this._state.rewards.length ? h("h3", {}, "Nagrody") : null,
      requests.map((request) =>
        h(
          "div",
          { class: "item" },
          h("span", { class: "emoji" }, request.emoji || "🎁"),
          h(
            "div",
            { class: "grow" },
            request.name,
            h("div", { class: "muted" }, `Czeka na rodzica, zarezerwowane ${request.cost} pkt`),
          ),
        ),
      ),
      this._state.rewards.map((reward) => this._rewardRow(child, reward)),
    );
  }

  // Zadania podzielone na rano, w ciągu dnia i wieczorem; bez podziału, gdy wszystkie są „kiedykolwiek”.
  _byPart(items, render, plain) {
    if (items.every((item) => item.part === "any")) return [plain && h("h3", {}, plain), ...items.map(render)];
    return PARTS.flatMap(([part, label]) => {
      const group = items.filter((item) => item.part === part);
      return group.length ? [h("h3", {}, label), ...group.map(render)] : [];
    });
  }

  // Poranne po czasie już przepadło, wieczorne jeszcze czeka.
  _partHint(item) {
    return item.part === "morning" ? `pora minęła (${item.part_hint})` : `można zgłosić ${item.part_hint}`;
  }

  // Rodzic może zgłosić zadanie o każdej porze, dziecko tylko w jego porze dnia.
  _canClaim(item) {
    return item.available || this._state.is_admin;
  }

  _choreRow(child, item) {
    const ids = { child_id: child.id, chore_id: item.chore_id, ...partOf(item) };
    const details = [`+${item.points} pkt`];
    if (item.status === "todo") {
      if (!item.available) details.push(this._partHint(item));
      if (item.penalty) details.push(`−${item.penalty} pkt, jeśli nie zrobisz`);
      if (item.due_date) details.push(`do ${this._date(item.due_date)}`);
    } else details.push(STATUS[item.status]);
    let button = null;
    if (item.status === "todo")
      button = h(
        "button",
        {
          class: "btn primary",
          disabled: !this._canClaim(item),
          onclick: this._action("claim", { child_ids: [child.id], chore_id: item.chore_id, ...partOf(item) }),
        },
        "Zrobione!",
      );
    if (item.status === "pending")
      button = h("button", { class: "btn", onclick: this._action("unclaim", ids) }, "Cofnij");
    return h(
      "div",
      { class: `item ${item.status === "approved" ? "done" : ""}` },
      h("span", { class: "emoji" }, item.status === "approved" ? "✅" : item.emoji || "🧹"),
      h("div", { class: "grow" }, h("div", { class: "name" }, item.name), h("div", { class: "muted" }, details.join(" · "))),
      button,
    );
  }

  _rewardRow(child, reward) {
    const missing = reward.cost - child.points;
    const value = this._rewardValue(reward);
    return h(
      "div",
      { class: "item" },
      h("span", { class: "emoji" }, reward.emoji || "🎁"),
      h(
        "div",
        { class: "grow" },
        reward.name,
        h("div", { class: "muted" }, [value, missing > 0 && `brakuje ${missing} pkt`].filter(Boolean).join(" · ")),
      ),
      h(
        "button",
        {
          class: "btn",
          disabled: missing > 0,
          "aria-label": `Wymień ${reward.cost} pkt na: ${reward.name}`,
          onclick: () =>
            this._confirm(
              `Wymienić ${reward.cost} pkt na nagrodę „${reward.name}”?`,
              "Wymień",
              () => this._send("redeem", { child_id: child.id, reward_id: reward.id }),
            ),
        },
        `${reward.cost} pkt`,
      ),
    );
  }

  _review() {
    const { claims, redemptions, missed } = this._state;
    const row = (type, key, entry, detail, reject) =>
      h(
        "div",
        { class: "card item" },
        h("span", { class: "emoji" }, entry.emoji || (type === "review_chore" ? "🧹" : "🎁")),
        h(
          "div",
          { class: "grow" },
          h("div", {}, `${this._names((entry.child_ids || [entry.child_id]).map((id) => this._child(id).name))}: ${withPart(entry.name, entry)}`),
          h("div", { class: "muted" }, detail),
        ),
        h(
          "div",
          { class: "actions decision" },
          h("button", { class: "btn", onclick: this._action(type, { key, approve: false }) }, reject),
          h("button", { class: "btn primary", onclick: this._action(type, { key, approve: true }) }, "Zatwierdź"),
        ),
      );
    return [
      claims.length || redemptions.length ? null : this._empty("Wszystko sprawdzone."),
      claims.length ? h("h3", {}, "Wykonane zadania") : null,
      claims.map((c) =>
        row(
          "review_chore",
          c.key,
          c,
          `${c.child_ids.length > 1 ? "razem, po " : ""}+${c.points} pkt · zgłoszone ${this._date(c.date)}${
            c.deducted ? ` · odjęto ${c.deducted} pkt, wrócą po zatwierdzeniu` : ""
          }`,
          c.open ? "Do poprawki" : "Odrzuć",
        ),
      ),
      redemptions.length ? h("h3", {}, "Prośby o nagrody") : null,
      redemptions.map((r) =>
        row("review_reward", r.id, r, [`${r.cost} pkt`, this._rewardValue(r)].filter(Boolean).join(" · "), "Odrzuć"),
      ),
      missed.length
        ? h(
            "details",
            {
              open: this._missedOpen,
              ontoggle: (e) => {
                this._missedOpen = e.currentTarget.open;
              },
            },
            h("summary", {}, `Niezrobione w ostatnich 7 dniach (${missed.length})`),
            missed.map((m) => this._missedRow(m)),
          )
        : null,
    ].flat().filter(Boolean).reduce((box, el) => (box.append(el), box), h("div"));
  }

  _missedRow(item) {
    const send = (child_ids) =>
      this._send("restore", { child_ids, chore_id: item.chore_id, period: item.period });
    const names = item.joint ? "Wspólne" : this._child(item.child_ids[0]).name;
    const result = `Odjęte punkty wrócą${item.deducted ? ` (${item.deducted} pkt)` : ""}, a za zadanie zostaną przyznane.`;
    const open = () =>
      item.joint
        ? this._form(
            `Uznać zadanie „${withPart(item.name, item)}”?`,
            [
              {
                key: "child_ids",
                label: "Kto je zrobił",
                type: "checks",
                options: item.child_ids.map((id) => [id, this._child(id).name]),
                hint: result,
              },
            ],
            { child_ids: [] },
            (v) => {
              if (!v.child_ids.length) throw new Error("Wybierz, kto zrobił zadanie.");
              return send(v.child_ids);
            },
            "Uznaj",
          )
        : this._confirm(`Uznać zadanie „${withPart(item.name, item)}”? ${result}`, "Uznaj", () => send(item.child_ids));
    return h(
      "div",
      { class: "card item" },
      h("span", { class: "emoji" }, item.emoji || "🧹"),
      h(
        "div",
        { class: "grow" },
        h("div", {}, `${names}: ${withPart(item.name, item)}`),
        h("div", { class: "muted" }, `${this._date(item.period)} · odjęto ${item.deducted} pkt`),
      ),
      h("div", { class: "actions" }, h("button", { class: "btn", onclick: open }, "Jednak zrobione")),
    );
  }

  _list(title, add, items, empty) {
    return h(
      "div",
      {},
      h("div", { class: "bar" }, h("h2", {}, title), h("button", { class: "btn primary", onclick: add }, "Dodaj")),
      items.length ? items : h("div", { class: "card empty" }, empty),
    );
  }

  _listRow(collection, item, detail, edit, extra = []) {
    return h(
      "div",
      { class: "card" },
      h(
        "div",
        { class: "item", style: "border:0;padding:0" },
        h("span", { class: "emoji" }, item.emoji || "•"),
        h("div", { class: "grow" }, item.name, h("div", { class: "muted" }, detail)),
      ),
      h(
        "div",
        { class: "actions", style: "margin-top:12px" },
        extra,
        h("button", { class: "btn", onclick: edit }, "Edytuj"),
        h(
          "button",
          {
            class: "btn danger",
            onclick: () =>
              this._confirm(
                collection === "children"
                  ? `Usunąć dziecko „${item.name}” razem z punktami, saldem i historią? Tego nie da się cofnąć.`
                  : `Usunąć „${item.name}”? Tego nie da się cofnąć.`,
                "Usuń",
                () => this._send("delete_item", { collection, item_id: item.id }),
              ),
          },
          "Usuń",
        ),
      ),
    );
  }

  _children() {
    return this._list(
      "Dzieci",
      () => this._editChild(),
      this._state.children.map((child) =>
        this._listRow(
          "children",
          child,
          [
            child.age !== null && `Wiek: ${child.age}`,
            `${child.points} pkt`,
            this._money(child.money),
            `${child.screen_minutes} min ekranu`,
          ]
            .filter(Boolean)
            .join(" · "),
          () => this._editChild(child),
          [
            h("button", { class: "btn", onclick: () => this._adjust(child) }, "± Punkty"),
            h("button", { class: "btn", disabled: !child.money, onclick: () => this._pay(child) }, "Wypłać"),
            h("button", { class: "btn", disabled: !child.screen_minutes, onclick: () => this._screen(child) }, "Zużyj minuty"),
          ],
        ),
      ),
      "Nie ma jeszcze żadnego dziecka.",
    );
  }

  _chores() {
    const when = (c) => {
      if (c.schedule === "daily") return "codziennie";
      if (c.schedule === "weekly") return [...c.weekdays].sort().map((d) => DAYS[d]).join(", ");
      return c.due_date ? `raz, do ${this._date(c.due_date)}` : "raz, bez terminu";
    };
    return this._list(
      "Zadania",
      () =>
        this._state.children.length ? this._editChore() : this._toast("Najpierw dodaj dziecko w zakładce Dzieci."),
      this._state.chores.map((c) =>
        this._listRow(
          "chores",
          c,
          [
            `+${c.points} pkt`,
            c.deduct_missed && c.penalty && `−${c.penalty} pkt za niezrobienie`,
            when(c),
            c.parts?.length === 2 && "rano i wieczorem",
            c.parts?.length === 1 && PART_NAMES[c.parts[0]],
            c.children.map((id) => this._child(id).name).join(", ") || "nikt nie jest przypisany",
            c.children.length > 1 && (c.shared ? "wspólne" : "każde osobno"),
            c.auto_approve && "bez zatwierdzania",
            c.deduct_missed && c.penalty && c.deduct_unapproved && !c.auto_approve && "o północy odejmuje też za niezatwierdzone",
          ]
            .filter(Boolean)
            .join(" · "),
          () => this._editChore(c),
        ),
      ),
      "Nie ma jeszcze żadnych zadań.",
    );
  }

  _rewards() {
    return this._list(
      "Nagrody",
      () => this._editReward(),
      this._state.rewards.map((r) =>
        this._listRow("rewards", r, [`${r.cost} pkt`, this._rewardValue(r)].filter(Boolean).join(" · "), () =>
          this._editReward(r),
        ),
      ),
      "Nie ma jeszcze żadnych nagród.",
    );
  }

  // Dziennik jest pobierany osobno, bo może być dużo dłuższy niż reszta danych.
  async _loadHistory() {
    const query = (this._historyQuery = { ...this._filter });
    try {
      const result = await this._send("history", { view: query.view, child_id: query.child, limit: query.limit });
      if (query !== this._historyQuery) return;
      this._historyData = result;
    } catch (err) {
      if (query !== this._historyQuery) return;
      this._toast(err.message || "Nie udało się wczytać dziennika.");
      return;
    }
    if (this._tab === "history") this._render();
  }

  _setFilter(changes) {
    this._filter = { ...this._filter, ...changes };
    this._render();
    this._loadHistory();
  }

  _history() {
    const { children } = this._state;
    const { view, child } = this._filter;
    const data = this._historyData;
    const chips = (label, options, selected, pick) =>
      h(
        "div",
        { class: "actions", role: "group", "aria-label": label },
        options.map(([value, text]) =>
          h(
            "button",
            { class: "btn chip", "aria-pressed": String(value === selected), onclick: () => pick(value) },
            text,
          ),
        ),
      );
    const empty = {
      done: "Nie ma tu jeszcze zrobionych zadań.",
      missed: "Nie ma tu niezrobionych zadań.",
      all: "Dziennik jest jeszcze pusty.",
    };
    const days = new Map();
    for (const row of data?.rows || []) days.set(row.day, [...(days.get(row.day) || []), row]);
    return h(
      "div",
      {},
      h(
        "div",
        { class: "filters" },
        chips(
          "Co pokazać",
          [
            ["done", "Zrobione"],
            ["missed", "Niezrobione"],
            ["all", "Wszystkie zmiany"],
          ],
          view,
          (value) => this._setFilter({ view: value, limit: 50 }),
        ),
        children.length > 1
          ? chips(
              "Które dziecko",
              [[null, "Wszyscy"], ...children.map((c) => [c.id, `${c.emoji || "🙂"} ${c.name}`])],
              child,
              (value) => this._setFilter({ child: value, limit: 50 }),
            )
          : null,
      ),
      !data ? h("p", { class: "muted" }, "Wczytuję…") : null,
      data && !data.rows.length ? this._empty(empty[view]) : null,
      [...days].map(([day, rows]) =>
        h(
          "section",
          { class: "card" },
          h("h2", { class: "day" }, this._dayName(day, data.today)),
          rows.map((row) => this._historyRow(row)),
        ),
      ),
      data?.more
        ? h(
            "div",
            { class: "actions more" },
            h("button", { class: "btn", onclick: () => this._setFilter({ limit: this._filter.limit + 50 }) }, "Pokaż starsze"),
          )
        : null,
    );
  }

  _dayName(day, today) {
    const age = Math.round((new Date(`${today}T12:00:00Z`) - new Date(`${day}T12:00:00Z`)) / 86400000);
    const date = new Date(`${day}T12:00:00`).toLocaleDateString("pl-PL", {
      weekday: "long",
      day: "numeric",
      month: "long",
      year: day.slice(0, 4) === today.slice(0, 4) ? undefined : "numeric",
    });
    return { 0: `Dzisiaj, ${date}`, 1: `Wczoraj, ${date}` }[age] || date[0].toUpperCase() + date.slice(1);
  }

  _historyRow(row) {
    const by = row.by ? ` (${row.by})` : "";
    const details = [];
    if (row.kind === "chore_approved" && "approved_time" in row) {
      const when = `${row.approved_day === row.day ? "" : `${this._date(row.approved_day)}, `}${row.approved_time}`;
      if (row.time) details.push(`zgłoszone ${row.time}`);
      details.push(`zatwierdzone ${when}${by}`);
    } else if (row.kind === "chore_approved" && this._filter.view === "done") {
      details.push(`zrobione ${row.time}${by}`);
    } else if (row.kind === "chore_claimed" && this._filter.view === "done") {
      details.push(row.time && `zgłoszone ${row.time}`, "czeka na rodzica");
    } else {
      details.push(`${LOG_LABELS[row.kind] || row.kind}${by}`, row.time);
    }
    const together = row.together.length > 1;
    if (together) details.push("razem, punkty dla każdego");
    const waiting = row.kind === "chore_claimed";
    return h(
      "div",
      { class: "item" },
      row.emoji ? h("span", { class: "emoji" }, row.emoji) : null,
      h(
        "div",
        { class: "grow" },
        h("b", {}, together ? this._names(row.together) : row.child),
        `: ${withPart(row.name, row)}`,
        h("div", { class: "muted" }, details.filter(Boolean).join(" · ")),
      ),
      waiting ? null : this._change(row),
    );
  }

  _settings() {
    return h(
      "div",
      { class: "card" },
      h(
        "label",
        { class: "check" },
        h("input", {
          type: "checkbox",
          checked: this._state.settings.allow_negative,
          onchange: async (event) => {
            try {
              await this._send("save_settings", { allow_negative: event.target.checked });
            } catch (err) {
              this._toast(err.message);
              this._render();
            }
          },
        }),
        "Saldo punktów może spaść poniżej zera",
      ),
      h("h3", {}, "Pory dnia"),
      h(
        "div",
        { class: "item" },
        h(
          "div",
          { class: "grow" },
          `Rano do ${this._state.settings.morning_until}, wieczorem od ${this._state.settings.evening_from}`,
          h("div", { class: "muted" }, "Do kiedy dziecko może zgłosić zadania poranne i od kiedy wieczorne."),
        ),
        h(
          "button",
          {
            class: "btn",
            onclick: () =>
              this._form(
                "Pory dnia",
                [
                  { key: "morning_until", label: "Zadania poranne do", type: "time", required: true },
                  { key: "evening_from", label: "Zadania wieczorne od", type: "time", required: true },
                ],
                { morning_until: this._state.settings.morning_until, evening_from: this._state.settings.evening_from },
                (v) => this._send("save_settings", v),
              ),
          },
          "Zmień",
        ),
      ),
      h(
        "p",
        { class: "muted" },
        "Rodzicem jest każdy administrator Home Assistant. Dziecko z przypisanym kontem widzi tylko siebie. Zwykłe konto bez przypisania, na przykład na wspólnym tablecie, widzi wszystkie dzieci.",
      ),
    );
  }

  // --- formularze ---

  _editChild(child) {
    const accounts = Object.values(this._hass.states)
      .filter((s) => s.entity_id.startsWith("person.") && s.attributes.user_id)
      .map((s) => [s.attributes.user_id, s.attributes.friendly_name || s.entity_id]);
    if (child?.user_id && !accounts.some(([id]) => id === child.user_id))
      accounts.push([child.user_id, "Obecnie przypisane konto"]);
    this._form(
      child ? "Edytuj dziecko" : "Dodaj dziecko",
      [
        { key: "name", label: "Imię", type: "text", required: true },
        { key: "age", label: "Wiek", type: "number", min: 0, max: 99 },
        { key: "emoji", label: "Emoji", type: "emoji", palette: EMOJI.children },
        {
          key: "user_id",
          label: "Konto w Home Assistant",
          type: "select",
          options: [["", "Brak, korzysta ze wspólnego urządzenia"], ...accounts],
          hint: "Na liście są konta przypisane do osób w Home Assistant.",
        },
      ],
      { name: "", age: null, emoji: "🙂", user_id: "", ...child, ...(child && { user_id: child.user_id || "" }) },
      (v) => this._saveItem("children", child, { ...v, user_id: v.user_id || null }),
    );
  }

  _editChore(chore) {
    this._form(
      chore ? "Edytuj zadanie" : "Dodaj zadanie",
      [
        { key: "name", label: "Nazwa", type: "text", required: true },
        { key: "emoji", label: "Emoji", type: "emoji", palette: EMOJI.chores },
        { key: "points", label: "Punkty za wykonanie", type: "number", min: 0, required: true },
        {
          key: "deduct_missed",
          label: "Odejmuj punkty o północy, jeśli zadanie nie zostanie zrobione",
          type: "checkbox",
          hint: "Bez zaznaczenia o północy nic nie jest odejmowane.",
          show: (v) => v.schedule !== "once" || v.due_date,
        },
        {
          key: "penalty",
          label: "Ile punktów odjąć",
          type: "number",
          min: 0,
          required: true,
          show: (v) => v.deduct_missed && (v.schedule !== "once" || v.due_date),
        },
        { key: "children", label: "Dla kogo", type: "checks", options: this._state.children.map((c) => [c.id, c.name]) },
        {
          key: "schedule",
          label: "Kiedy",
          type: "select",
          options: [
            ["daily", "Codziennie"],
            ["weekly", "W wybrane dni tygodnia"],
            ["once", "Jeden raz"],
          ],
        },
        {
          key: "weekdays",
          label: "Dni tygodnia",
          type: "checks",
          options: DAYS.map((name, index) => [index, name]),
          show: (v) => v.schedule === "weekly",
        },
        { key: "due_date", label: "Termin (opcjonalnie)", type: "date", show: (v) => v.schedule === "once" },
        {
          key: "parts",
          label: "Pora dnia",
          type: "checks",
          options: [
            ["morning", `Rano, do ${this._state.settings.morning_until}`],
            ["evening", `Wieczorem, od ${this._state.settings.evening_from}`],
          ],
          hint: "Bez zaznaczenia zadanie jest raz dziennie, o dowolnej porze. Zaznacz oba, żeby było dwa razy dziennie, np. mycie zębów. Każda pora jest zgłaszana, punktowana i rozliczana osobno. Godziny zmienisz w Ustawieniach.",
          show: (v) => v.schedule !== "once",
        },
        {
          key: "separate",
          label: "Każde dziecko robi to zadanie osobno",
          type: "checkbox",
          hint: "Bez zaznaczenia jest to jedno wspólne zadanie. Przy zgłoszeniu wybiera się, kto je zrobił. Za robienie razem każde dziecko dostaje 75% punktów. Jeśli nikt go nie zrobi, punkty tracą wszyscy przypisani.",
          show: (v) => v.children.length > 1,
        },
        { key: "auto_approve", label: "Przyznawaj punkty bez zatwierdzania", type: "checkbox" },
        {
          key: "deduct_unapproved",
          label: "Odejmuj też za zgłoszone, ale jeszcze niezatwierdzone",
          type: "checkbox",
          hint: "Jeśli zatwierdzisz zadanie później, odjęte punkty wrócą i dojdą punkty za wykonanie.",
          show: (v) =>
            v.deduct_missed && !v.auto_approve && v.penalty > 0 && (v.schedule !== "once" || v.due_date),
        },
      ],
      {
        name: "",
        emoji: "🧹",
        points: 10,
        penalty: 5,
        children: this._state.children.map((c) => c.id),
        schedule: "daily",
        weekdays: [],
        due_date: null,
        parts: [],
        auto_approve: false,
        deduct_missed: false,
        deduct_unapproved: false,
        ...chore,
        separate: Boolean(chore && chore.children.length > 1 && !chore.shared),
      },
      ({ separate, ...v }) => {
        if (!v.children.length) throw new Error("Wybierz przynajmniej jedno dziecko.");
        const parts = v.schedule === "once" ? [] : v.parts;
        return this._saveItem("chores", chore, { ...v, parts, shared: !separate && v.children.length > 1 });
      },
    );
  }

  _editReward(reward) {
    this._form(
      reward ? "Edytuj nagrodę" : "Dodaj nagrodę",
      [
        { key: "name", label: "Nazwa", type: "text", required: true },
        { key: "emoji", label: "Emoji", type: "emoji", palette: EMOJI.rewards },
        {
          key: "kind",
          label: "Rodzaj",
          type: "select",
          options: [
            ["money", "Kieszonkowe"],
            ["screen_time", "Czas przed ekranem"],
            ["other", "Inna nagroda"],
          ],
        },
        { key: "cost", label: "Koszt w punktach", type: "number", min: 1, required: true },
        {
          key: "amount",
          label: (v) => (v.kind === "money" ? `Kwota (${this._state.currency})` : "Liczba minut"),
          type: "number",
          min: 0,
          step: (v) => (v.kind === "money" ? "0.01" : "1"),
          required: true,
          show: (v) => v.kind !== "other",
        },
      ],
      { name: "", emoji: "🎁", kind: "money", cost: 50, amount: 5, ...reward },
      (v) => this._saveItem("rewards", reward, { ...v, amount: v.kind === "other" ? 0 : v.amount }),
    );
  }

  _saveItem(collection, original, item) {
    return this._send("save_item", { collection, item: original ? { ...item, id: original.id } : item });
  }

  _adjust(child) {
    this._form(
      `Punkty: ${child.name}`,
      [
        // Klawiatura liczbowa w telefonie często nie ma minusa, więc znak wybiera się przyciskiem.
        {
          key: "sign",
          label: "Co zrobić",
          type: "choice",
          options: [
            [1, "Dodaj punkty"],
            [-1, "Odejmij punkty"],
          ],
        },
        { key: "points", label: "Ile punktów", type: "number", min: 1, required: true },
        { key: "reason", label: "Powód", type: "text" },
      ],
      { sign: 1, points: null, reason: "" },
      ({ sign, points, reason }) =>
        this._send("adjust_points", { child_id: child.id, points: sign * points, reason }),
    );
  }

  _pay(child) {
    this._form(
      `Wypłata: ${child.name}`,
      [
        {
          key: "amount",
          label: `Wypłacona kwota (${this._state.currency})`,
          type: "number",
          min: 0.01,
          max: child.money,
          step: "0.01",
          required: true,
          hint: "Integracja tylko odnotowuje wypłatę, nie przelewa pieniędzy.",
        },
      ],
      { amount: child.money },
      (v) => this._send("pay_money", { child_id: child.id, ...v }),
    );
  }

  _screen(child) {
    this._form(
      `Czas ekranu: ${child.name}`,
      [{ key: "minutes", label: "Wykorzystane minuty", type: "number", min: 1, max: child.screen_minutes, required: true }],
      { minutes: child.screen_minutes },
      (v) => this._send("use_screen_time", { child_id: child.id, ...v }),
    );
  }

  _confirm(text, label, submit) {
    this._form(text, [], {}, submit, label);
  }

  // Okno jest poza odświeżanym widokiem, więc nowe dane nie kasują wpisanego tekstu.
  _form(title, fields, initial, submit, submitLabel = "Zapisz") {
    const values = Object.fromEntries(fields.map((f) => [f.key, initial[f.key]]));
    const error = h("div", { class: "error", role: "alert" });
    const rows = [];
    const refresh = () => {
      for (const { field, row, input, caption } of rows) {
        const visible = !field.show || Boolean(field.show(values));
        row.hidden = !visible;
        // Ukryte pole nie może blokować zapisu.
        if (input) input.disabled = !visible;
        if (typeof field.label === "function") caption.textContent = field.label(values);
        if (typeof field.step === "function") input.step = field.step(values);
      }
    };
    for (const field of fields) {
      const set = (value) => {
        values[field.key] = value;
        refresh();
      };
      const caption = h("span", { class: "caption" }, typeof field.label === "function" ? "" : field.label);
      const hint = field.hint && h("div", { class: "hint" }, field.hint);
      let row;
      let input = null;
      if (field.type === "checks") {
        row = h(
          "fieldset",
          {},
          caption,
          h(
            "div",
            { class: "checks" },
            field.options.map(([value, label]) =>
              h(
                "label",
                { class: "check" },
                h("input", {
                  type: "checkbox",
                  checked: values[field.key].includes(value),
                  onchange: (e) =>
                    set(
                      e.target.checked
                        ? [...values[field.key], value]
                        : values[field.key].filter((x) => x !== value),
                    ),
                }),
                label,
              ),
            ),
          ),
          hint,
        );
      } else if (field.type === "checkbox") {
        input = h("input", { type: "checkbox", checked: values[field.key], onchange: (e) => set(e.target.checked) });
        row = h("div", {}, h("label", { class: "check" }, input, field.label), hint);
      } else if (field.type === "emoji") {
        const pick = (value) => {
          set(value);
          for (const button of buttons) button.setAttribute("aria-pressed", String(button.textContent === value));
        };
        const buttons = field.palette.map((emoji) =>
          h(
            "button",
            {
              type: "button",
              onclick: () => {
                input.value = emoji;
                pick(emoji);
              },
            },
            emoji,
          ),
        );
        input = h("input", {
          type: "text",
          maxlength: 16,
          value: values[field.key] ?? "",
          oninput: (e) => pick(e.target.value.trim()),
        });
        row = h(
          "div",
          { class: "field" },
          h("label", { class: "field" }, caption, input),
          h("div", { class: "palette", role: "group", "aria-label": "Wybierz emoji" }, buttons),
          h("div", { class: "hint" }, "Wybierz z palety albo wpisz własne."),
        );
        for (const button of buttons)
          button.setAttribute("aria-pressed", String(button.textContent === values[field.key]));
      } else if (field.type === "choice") {
        const buttons = field.options.map(([value, label]) =>
          h(
            "button",
            {
              type: "button",
              class: "btn",
              "aria-pressed": String(value === values[field.key]),
              onclick: () => {
                set(value);
                buttons.forEach((button, i) =>
                  button.setAttribute("aria-pressed", String(field.options[i][0] === value)),
                );
              },
            },
            label,
          ),
        );
        row = h(
          "fieldset",
          {},
          caption,
          h("div", { class: "choice", role: "group", "aria-label": field.label }, buttons),
          hint,
        );
      } else if (field.type === "select") {
        input = h(
          "select",
          { onchange: (e) => set(e.target.value) },
          field.options.map(([value, label]) => h("option", { value }, label)),
        );
        input.value = values[field.key];
        row = h("label", { class: "field" }, caption, input, hint);
      } else {
        input = h("input", {
          type: field.type,
          required: field.required,
          min: field.min,
          max: field.type === "number" ? field.max : undefined,
          maxlength: field.type === "text" ? field.max || 80 : undefined,
          step: typeof field.step === "string" ? field.step : undefined,
          value: values[field.key] ?? "",
          oninput: (e) => {
            const raw = e.target.value;
            if (field.type === "number") set(raw === "" ? null : Number(raw));
            else set(field.type === "date" ? raw || null : raw);
          },
        });
        row = h("label", { class: "field" }, caption, input, hint);
      }
      rows.push({ field, row, input, caption });
    }
    refresh();

    const save = h("button", { class: "btn primary", type: "submit" }, submitLabel);
    const close = () => {
      dialog.close();
      dialog.remove();
      this._checkVersion();
    };
    const dialog = h(
      "dialog",
      { "aria-label": title, onclose: () => dialog.remove(), oncancel: () => dialog.remove() },
      h(
        "form",
        {
          onsubmit: async (event) => {
            event.preventDefault();
            save.disabled = true;
            error.textContent = "";
            try {
              await submit(values);
              close();
            } catch (err) {
              error.textContent = err.message || "Nie udało się zapisać.";
              save.disabled = false;
            }
          },
        },
        h("h2", {}, title),
        rows.map(({ row }) => row),
        error,
        h(
          "div",
          { class: "actions" },
          h("button", { class: "btn", type: "button", onclick: close }, "Anuluj"),
          save,
        ),
      ),
    );
    this._dialogs.append(dialog);
    dialog.showModal();
  }
}

if (!customElements.get("obowiazki-domowe-panel")) {
  customElements.define("obowiazki-domowe-panel", ObowiazkiDomowePanel);
}
