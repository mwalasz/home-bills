import { esc, grouped, legend, lines, pie, ranked, stacked, table } from "./charts.js";
import { translator } from "./i18n.js";
import { recognise } from "./ocr.js";
import { statusChip, statusLabel } from "./status.js";
import styles from "./styles.js";

const TEXT_FIELDS = ["provider", "invoice_number", "issue_date", "due_date", "period_start", "period_end", "note"];
const COMPARED = ["category", "provider", "invoice_number", "issue_date", "due_date", "period_start", "period_end", "amount", "currency", "usage"];
const CHECKED = ["category", "provider", "issue_date", "due_date", "period_start", "amount"];
const RANGES = ["1", "3", "6", "12", "24", "year", "all"];
const DAY = 864e5;
const SOON_DAYS = 7;
const MOST_URGENT = 5;
const RETRY_MS = 3000;
// What the server, or Home Assistant before it knows this integration, says while there are no bills.
const PROBLEMS = { ha_starting: "starting_ha", unknown_command: "starting_ha", starting: "starting", not_set_up: "not_set_up", disabled: "disabled", failed: "start_failed" };
const ALL_BILLS = { range: "all", from: "", to: "", category: "", provider: "", status: "all", sort: "date", order: "desc" };
const billDay = (b) => b.issue_date ?? b.period_end ?? b.due_date;
const CHART_KEY = "home-bills-charts";
const shiftMonth = (month, by) => {
  const [y, m] = month.split("-").map(Number);
  const index = y * 12 + m - 1 + by;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
};
const sameNumber = (a, b) => Math.abs(a - b) < 0.0005;

class UtilityBillsPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>${styles}</style><header></header><div id="body"></div><div id="tip" hidden></div>`;
    this.tab = "overview";
    this.range = "12";
    this.category = "";
    this.filter = { ...ALL_BILLS };
    this.charts = this.savedCharts();
    this.jobs = [];
    this.urls = [];
    this.queue = Promise.resolve();
    this.listen();
    this.onReady = () => { this.subscription = undefined; this.subscribe(); };
  }

  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    this.classList.toggle("dark", Boolean(hass.themes?.darkMode));
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.hass = hass;
    if (!old || old.language !== hass.language) {
      this.t = translator(hass.language);
      this.render();
    }
    if (!old && this.isConnected) this.subscribe();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.narrow = narrow;
  }

  set panel(panel) {
    this.staticUrl = panel.config.static_url;
  }

  connectedCallback() {
    this.resizer = new ResizeObserver(() => {
      if (this.width !== this.clientWidth && !this.editing) this.render();
    });
    this.resizer.observe(this);
    if (this._hass) this.subscribe();
  }

  disconnectedCallback() {
    this.resizer?.disconnect();
    clearTimeout(this.retry);
    this.connection?.removeEventListener("ready", this.onReady);
    this.connection = undefined;
    this.subscription?.then((stop) => stop()).catch(() => {});
    this.subscription = undefined;
    this.releaseImages();
  }

  subscribe() {
    if (this.subscription) return;
    clearTimeout(this.retry);
    if (!this.connection) {
      // After a restart Home Assistant answers before the bills are loaded, so
      // subscribing again is done here, where a refusal can be tried again.
      this.connection = this._hass.connection;
      this.connection.addEventListener("ready", this.onReady);
    }
    const attempt = this.connection.subscribeMessage(
      (data) => {
        this.data = data;
        this.problem = undefined;
        if (!this.editing) this.render();
      },
      { type: "utility_bills/subscribe" },
      { resubscribe: false },
    );
    this.subscription = attempt;
    attempt.catch((error) => {
      if (this.subscription !== attempt) return;
      this.subscription = undefined;
      // Without a connection, Home Assistant tells it, and "ready" follows.
      if (typeof error?.code === "number") return;
      const problem = PROBLEMS[error?.code] ?? "load_error";
      const changed = problem !== this.problem;
      this.problem = problem;
      this.problemText = error?.message || String(error);
      if (changed && !this.editing) this.render();
      this.retry = setTimeout(() => { if (this.isConnected) this.subscribe(); }, RETRY_MS);
    });
  }

  /** Say why there are no bills, or why those shown may be old. */
  problemCard() {
    const { t, problem } = this;
    if (!problem) return "";
    const waiting = ["starting", "starting_ha"].includes(problem);
    const text = t(waiting && this.data ? "stale" : problem, { error: t.server(this.problemText) });
    return `<p class="card ${waiting ? "wait" : "error"}" role="status" style="margin:0">${waiting ? "<b></b>" : ""}<span>${esc(text)}</span></p>`;
  }

  call(type, values) {
    return this._hass.callWS({ type: `utility_bills/${type}`, ...values });
  }

  // --- Formatting -----------------------------------------------------------

  number(value, digits = 0) {
    return new Intl.NumberFormat(this._hass.language, { maximumFractionDigits: digits }).format(value);
  }

  money(value, currency = this.currency, digits = 2) {
    return new Intl.NumberFormat(this._hass.language, { style: "currency", currency, minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
  }

  day(iso) {
    return iso ? new Date(`${iso}T12:00`).toLocaleDateString(this._hass.language, { day: "numeric", month: "short", year: "numeric" }) : "–";
  }

  month(month, long, name = "long") {
    return new Date(`${month}-15T12:00`).toLocaleDateString(this._hass.language, long ? { month: name, year: "numeric" } : { month: "short", year: "2-digit" });
  }

  today() {
    const now = new Date();
    return new Date(now - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  }

  // --- Page -----------------------------------------------------------------

  render() {
    if (!this.t) return;
    this.width = this.clientWidth;
    const { t } = this;
    const header = this.shadowRoot.querySelector("header");
    const tab = (id) => `<button data-tab="${id}" aria-current="${this.tab === id && !this.editing}">${t(id)}</button>`;
    header.innerHTML = `<ha-menu-button></ha-menu-button><h1>${t("title")}</h1><nav>${tab("overview")}${tab("bills")}</nav>`;
    Object.assign(header.firstChild, { hass: this._hass, narrow: this._narrow });

    const body = this.shadowRoot.getElementById("body");
    if (!this.data) {
      body.innerHTML = this.problem ? `<main>${this.problemCard()}</main>` : "";
      return;
    }
    for (const [category, name] of Object.entries(this.data.colors)) this.style.setProperty(`--${category}`, `var(--c-${name})`);
    const { bills } = this.data;
    this.drafts = bills.filter((b) => b.status === "draft").sort((a, b) => a.created_at.localeCompare(b.created_at));
    this.confirmed = bills.filter((b) => b.status === "confirmed");
    if (this.editing) {
      body.innerHTML = `<main>${this.editor()}</main>`;
      this.loadPages();
      this.marksReady = this.showMarks();
      return;
    }
    const content = this.confirmed.length
      ? this.tab === "overview" ? this.urgent() + this.overview() : this.list()
      : `<section class="card empty"><h2>${t("empty_title")}</h2><p>${t("empty_text")}</p>${this.uploadButtons()}</section>`;
    const focused = this.shadowRoot.activeElement?.dataset;
    const again = focused?.color && `[data-of="${focused.of}"][data-color="${focused.color}"]`;
    body.innerHTML = `<main>${this.problemCard()}<div class="jobs" role="status"></div>${this.draftList()}${content}</main>`;
    this.showJobs();
    this.toggleDates();
    if (again) this.shadowRoot.querySelector(again)?.focus({ preventScroll: true });
  }

  uploadButtons() {
    const { t } = this;
    return `<label class="button primary" style="font-size:14px;color:var(--text-primary-color,#fff)">${t("upload")}
      <input type="file" multiple accept="application/pdf,image/jpeg,image/png,image/webp"></label>
      <button data-new>${t("add_manual")}</button>`;
  }

  draftList() {
    if (!this.drafts.length) return "";
    const { t } = this;
    return `<section class="card"><h2>${t("to_check")} (${this.drafts.length})</h2><div class="drafts">${this.drafts
      .map((b) => `<div><button data-edit="${b.id}">${t("check")}</button>${this.chip(b)}<span>${esc(b.file?.name)}</span>
        <span class="muted push">${b.source ? esc([b.category && t(b.category), b.amount !== null && this.money(b.amount, b.currency)].filter(Boolean).join(", ")) : t("unread")}</span></div>`)
      .join("")}</div></section>`;
  }

  showJobs() {
    const box = this.shadowRoot.querySelector(".jobs");
    if (box) box.innerHTML = this.jobs.map((j) => `<div class="card ${j.error ? "error" : ""}">${esc(j.text)}</div>`).join("");
  }

  // --- Chart types ----------------------------------------------------------

  /** Which chart shows what is a habit of this browser, not a setting for all. */
  savedCharts() {
    try { return JSON.parse(localStorage.getItem(CHART_KEY)) ?? {}; } catch { return {}; }
  }

  chooseChart(key, view) {
    this.charts = { ...this.charts, [key]: view };
    try { localStorage.setItem(CHART_KEY, JSON.stringify(this.charts)); } catch { /* Private mode: it lasts until the page is closed. */ }
    this.render();
    this.shadowRoot.querySelector(`[data-chart="${key}"][data-view="${view}"]`)?.focus({ preventScroll: true });
  }

  /** The key tells the charts apart, because each one has its own choice. */
  chartHead(title, key, other) {
    const now = this.charts[key] === other ? other : "bars";
    return `<div class="head"><h2>${esc(title)}</h2><div class="switch" role="group" aria-label="${this.t("chart_type")}">${["bars", other]
      .map((view) => `<button data-chart="${key}" data-view="${view}" aria-pressed="${view === now}">${this.t(view)}</button>`).join("")}</div></div>`;
  }

  // --- Colours --------------------------------------------------------------

  colorCard() {
    const { t, data } = this;
    const rows = data.categories.map((c) => `<div><span id="of-${c}">${t(c)}</span><div class="swatches" role="radiogroup" aria-labelledby="of-${c}">${data.palette
      .map((name) => {
        const owner = data.categories.find((o) => o !== c && data.colors[o] === name);
        return `<button role="radio" data-of="${c}" data-color="${name}" aria-checked="${data.colors[c] === name}" style="--c:var(--c-${name})" aria-label="${t(`c_${name}`)}" title="${t(`c_${name}`)}${owner ? ` (${t(owner)})` : ""}"></button>`;
      }).join("")}</div></div>`).join("");
    return `<section class="card colors"><h2>${t("color_title")}</h2><p class="note">${t("color_hint")}</p>${rows}
      <div class="row"><button class="primary" data-colors>${t("done")}</button><button data-color-reset>${t("color_reset")}</button></div></section>`;
  }

  async chooseColor(category, name) {
    const colors = { ...this.data.colors };
    // Two categories never share a colour, or they could not be told apart.
    const owner = Object.keys(colors).find((c) => c !== category && colors[c] === name);
    if (owner) colors[owner] = colors[category];
    colors[category] = name;
    await this.saveColors(colors);
  }

  async saveColors(colors) {
    try { await this.call("set_colors", { colors }); }
    catch (error) { this.notice(this.t.server(error.message || String(error))); }
  }

  // --- Statistics -----------------------------------------------------------

  months() {
    const present = [...this.data.cost, ...this.data.usage].map((r) => r.month).sort();
    const first = present[0];
    // Bills repeated for later months count once those months begin.
    const now = this.today().slice(0, 7);
    const last = present.at(-1) > now && first <= now ? now : present.at(-1);
    const list = [];
    if (!first) return { shown: [], before: [] };
    let start = first;
    let end = last;
    if (Number(this.range)) start = shiftMonth(last, 1 - Number(this.range));
    if (this.range === "year") start = `${last.slice(0, 4)}-01`;
    if (this.range === "month") {
      // The bills of the chosen month may be gone by now.
      if (!(this.chosenMonth >= first && this.chosenMonth <= last)) this.chosenMonth = last;
      start = end = this.chosenMonth;
    }
    for (let m = start; m <= end; m = shiftMonth(m, 1)) list.push(m);
    const back = this.range === "year" ? -12 : -list.length;
    const before = list.map((m) => shiftMonth(m, back));
    return { shown: list, before: this.range !== "all" && before[0] >= first ? before : [], last, first };
  }

  sum(rows, months, category, unit) {
    const wanted = new Set(months);
    return rows.reduce((a, r) => (wanted.has(r.month) && (!category || r.category === category) && r.unit === unit ? a + r.value : a), 0);
  }

  /** Which part of a bill belongs to a month, when it is spread over its days. */
  partOf(b, month) {
    const time = (iso) => Date.parse(`${iso}T00:00Z`);
    const spread = b.period_start && b.period_end >= b.period_start;
    const day = b.issue_date ?? b.due_date;
    if (!spread) return day?.startsWith(month) ? 1 : 0;
    const [start, end] = [time(b.period_start), time(b.period_end) + DAY];
    const days = Math.min(end, time(`${shiftMonth(month, 1)}-01`)) - Math.max(start, time(`${month}-01`));
    return Math.max(0, days) / (end - start);
  }

  /** One month: each category next to earlier months, and the bills behind it. */
  monthCards(month, first, used, metered) {
    const { t, data, category, currency } = this;
    const title = this.month(month, true);
    const months = [month, shiftMonth(month, -1), shiftMonth(month, -12)].filter((m, i) => !i || m >= first);
    const cell = (c, m) => {
      const usage = metered.filter((r) => r.c === c).map(({ unit }) => [this.sum(data.usage, [m], c, unit), unit]).filter(([v]) => v);
      const cost = this.sum(data.cost, [m], c, currency);
      return { any: Boolean(cost || usage.length), html: `${cost ? esc(this.money(cost)) : "–"}${usage.map(([v, unit]) => `<small class="tag">${esc(`${this.number(v, 1)} ${unit}`)}</small>`).join("")}` };
    };
    const rows = (category ? [category] : used).map((c) => ({ c, cells: months.map((m) => cell(c, m)) })).filter((r) => r.cells.some((x) => x.any));
    const totals = rows.length > 1 ? `<tr><td>${t("total")}</td>${months.map((m) => `<td>${esc(this.money(this.sum(data.cost, [m], category, currency)))}</td>`).join("")}</tr>` : "";
    const costs = `<section class="card costs"><h2>${esc(t("month_costs", { month: title }))}</h2><table><thead><tr><th>${t("category")}</th>${months.map((m) => `<th>${esc(this.month(m, true, "short"))}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(({ c, cells }) => `<tr><td><i style="background:var(--${c})"></i>${t(c)}</td>${cells.map((x) => `<td>${x.html}</td>`).join("")}</tr>`).join("")}${totals}</tbody></table></section>`;

    const bills = this.confirmed
      .map((b) => ({ b, part: this.partOf(b, month) }))
      .filter(({ b, part }) => part && b.currency === currency && (!category || b.category === category))
      .sort((x, y) => (y.b.amount ?? 0) * y.part - (x.b.amount ?? 0) * x.part);
    const lines = bills.map(({ b, part }) => {
      const dates = b.period_start ? `${this.day(b.period_start)} – ${this.day(b.period_end)}` : this.day(billDay(b));
      const amount = b.amount === null ? "–" : this.money(b.amount * part, b.currency);
      return `<tr data-edit="${b.id}" tabindex="0"><td><i style="background:var(--${b.category})"></i>${t(b.category)}<small class="tag">${esc(b.provider ?? "–")}</small><small class="tag c-small">${dates}</small><small class="c-small">${this.chip(b)}</small></td>
        <td class="c-date">${dates}</td><td class="c-due">${this.chip(b)}</td><td class="num">${amount}${part < 1 && b.amount !== null ? `<small class="tag">${esc(t("part_of", { amount: this.money(b.amount, b.currency) }))}</small>` : ""}${this.countTag(b)}</td></tr>`;
    }).join("");
    const list = `<section class="card wide list"><h2>${esc(t("month_bills", { month: title }))}</h2>${bills.length
      ? `<table><thead><tr><th>${t("category")}</th><th class="c-date">${t("period")}</th><th class="c-due">${t("status")}</th><th class="num">${t("amount")}</th></tr></thead><tbody>${lines}</tbody></table>`
      : `<p class="note">${t("no_month_bills")}</p>`}</section>`;
    return { costs, list };
  }

  overview() {
    const { t, data } = this;
    const currencies = [...new Set(data.cost.map((r) => r.unit))].sort((a, b) => (b === data.currency) - (a === data.currency));
    if (!currencies.includes(this.currency)) this.currency = currencies[0] ?? data.currency;
    const used = data.categories.filter((c) => [...data.cost, ...data.usage].some((r) => r.category === c));
    if (!used.length) return `<div class="row"><div class="row push">${this.uploadButtons()}</div></div><p class="card">${t("nothing_counts")}</p>`;
    if (this.category && !used.includes(this.category)) this.category = "";
    const { category, currency } = this;
    const { shown, before, last, first } = this.months();
    const single = shown.length === 1 && shown[0];
    const labels = shown.map((m) => this.month(m));
    const titles = shown.map((m) => this.month(m, true));
    const color = (c) => `var(--${c})`;
    const option = (value, label, current) => `<option value="${esc(value)}" ${value === current ? "selected" : ""}>${esc(label)}</option>`;
    const inner = Math.min(this.width, 1180) - (this.width > 760 ? 66 : 58);
    const half = inner >= 900 ? (inner - 50) / 2 : inner;
    const compact = (v) => new Intl.NumberFormat(this._hass.language, { notation: Math.abs(v) >= 10000 ? "compact" : "standard", maximumFractionDigits: 2 }).format(v);

    const filters = `<div class="row">
      <label>${t("range")}<select data-filter="range">${[...RANGES, "month"].map((r) => option(r, t(`range_${r}`), this.range)).join("")}</select></label>
      ${this.range === "month" ? this.monthPicker(first, last, option) : ""}
      <label>${t("category")}<select data-filter="category">${option("", t("all_categories"), category)}${used.map((c) => option(c, t(c), category)).join("")}</select></label>
      ${currencies.length > 1 ? `<label>${t("currency")}<select data-filter="currency">${currencies.map((c) => option(c, c, currency)).join("")}</select></label>` : ""}
      <button data-colors aria-expanded="${Boolean(this.coloring)}">${t("colors")}</button>
      <div class="row push">${this.uploadButtons()}</div></div>${this.coloring ? this.colorCard() : ""}`;

    // Headline numbers
    const total = this.sum(data.cost, shown, category, currency);
    const previous = before.length ? this.sum(data.cost, before, category, currency) : 0;
    const active = shown.filter((m) => m >= first).length || 1;
    const delta = (past, name) => {
      if (!(past > 0)) return "";
      const change = (total - past) / past;
      return `<small class="${change > 0.005 ? "up" : change < -0.005 ? "down" : "muted"}">${change > 0 ? "▲ +" : change < 0 ? "▼ " : ""}${this.number(change * 100, 1)}% ${esc(name)}</small>`;
    };
    const deltas = single
      ? [-1, -12].map((by) => shiftMonth(single, by)).filter((m) => m >= first).map((m) => delta(this.sum(data.cost, [m], category, currency), t("versus_month", { month: this.month(m, true) }))).join("")
      : delta(previous, t("versus"));
    const tile = (label, value, extra = "") => `<div class="card tile"><span>${esc(label)}</span><strong>${esc(value)}</strong>${extra}</div>`;
    const unpaid = this.confirmed.filter((b) => !b.paid && !this.isUpcoming(b) && b.currency === currency && (!category || b.category === category));
    const overdue = unpaid.filter((b) => b.due_date && b.due_date < this.today()).length;
    const tiles = [
      tile(t("total_cost"), this.money(total), deltas),
      ...(single ? [] : [tile(t("monthly_average"), this.money(total / active), `<small class="muted">${esc([...new Set([titles[0], titles.at(-1)])].join(" – "))}</small>`)]),
    ];
    const metered = data.categories
      .filter((c) => !category || c === category)
      .flatMap((c) => [...new Set(data.usage.filter((r) => r.category === c).map((r) => r.unit))].map((unit) => ({ c, unit })));
    const priced = (c, unit, months) => {
      // Only months that have both a cost and a usage give a price.
      const both = months.filter((m) => this.sum(data.usage, [m], c, unit) > 0 && this.sum(data.cost, [m], c, currency) > 0);
      const usage = this.sum(data.usage, both, c, unit);
      return usage ? this.sum(data.cost, both, c, currency) / usage : null;
    };
    if (category)
      for (const { c, unit } of metered) {
        tiles.push(tile(t("total_usage"), `${this.number(this.sum(data.usage, shown, c, unit), 1)} ${unit}`));
        const price = priced(c, unit, shown);
        if (price !== null) tiles.push(tile(t("unit_price", { unit }), this.money(price)));
      }
    const owed = this.money(unpaid.reduce((a, b) => a + (b.amount ?? 0), 0));
    const unpaidTile = (extra) => (unpaid.length ? `<button class="card tile" data-unpaid><span>${esc(t("unpaid"))}</span><strong>${esc(owed)}</strong>${extra}<small class="link">${t("show_unpaid")} →</small></button>` : tile(t("unpaid"), owed, extra));
    const soon = unpaid.filter((b) => this.statusOf(b) === "due_soon").length;
    const counts = [overdue && ["overdue", t("overdue_count", { count: overdue })], soon && ["due_soon", t("due_soon_count", { count: soon })]].filter(Boolean);
    tiles.push(unpaidTile(counts.length ? counts.map(([status, text]) => statusChip(status, text)).join(" ") : `<small class="muted">${t("unpaid_count", { count: unpaid.length })}</small>`));

    // Cost by month
    const series = (category ? [category] : used)
      .map((c) => ({ id: c, name: t(c), color: color(c), values: shown.map((m) => this.sum(data.cost, [m], c, currency)) }))
      .filter((s) => s.values.some(Boolean));
    const detail = single && this.monthCards(single, first, used, metered);
    const cards = [single ? detail.costs : `<section class="card wide">${this.chartHead(t("cost_by_month"), "month", "lines")}${series.length > 1 ? legend(series) : ""}
      ${(this.charts.month === "lines" ? lines : stacked)({ name: t("cost_by_month"), width: inner, labels, titles, series, format: (v) => this.money(v), axis: compact, total: t("total") })}
      ${table(t("table"), [t("month"), ...series.map((s) => s.name), t("total")], shown.map((m, i) => [titles[i], ...series.map((s) => this.money(s.values[i])), this.money(series.reduce((a, s) => a + s.values[i], 0))]))}</section>`];

    if (!category && series.length > 1) {
      const rows = series.map((s) => ({ ...s, value: s.values.reduce((a, b) => a + b, 0) })).sort((a, b) => b.value - a.value);
      const labelled = rows.map((r) => ({ ...r, label: `${this.money(r.value)}${total > 0 ? ` (${this.number((r.value / total) * 100)}%)` : ""}` }));
      cards.push(`<section class="card">${this.chartHead(t("cost_by_category"), "category", "pie")}${this.charts.category === "pie" ? pie({ name: t("cost_by_category"), rows: labelled }) : ranked(labelled)}</section>`);
    }

    if (single) {
      cards.push(detail.list);
      return `${filters}<div class="tiles">${tiles.join("")}</div><div class="charts">${cards.join("")}</div><p class="note">${t("spread_note")}</p>`;
    }

    // This year against the last one
    if (last && first <= shiftMonth(`${last.slice(0, 4)}-01`, -1)) {
      const year = last.slice(0, 4);
      const past = String(year - 1);
      const twelve = Array.from({ length: 12 }, (_, i) => String(i + 1).padStart(2, "0"));
      const pair = [past, year].map((y, i) => ({ name: y, color: i ? (category ? color(category) : "var(--c-blue)") : "var(--neutral)", values: twelve.map((m) => (`${y}-${m}` > last ? null : this.sum(data.cost, [`${y}-${m}`], category, currency))) }));
      const short = twelve.map((m) => new Date(`2026-${m}-15T12:00`).toLocaleDateString(this._hass.language, { month: "short" }));
      const name = t("year_compare", { year, previous: past });
      cards.push(`<section class="card">${this.chartHead(name, "year", "lines")}${legend(pair)}
        ${(this.charts.year === "lines" ? lines : grouped)({ name, width: half, labels: short, titles: short, series: pair, format: (v) => (v === null ? "–" : this.money(v)), axis: compact })}
        ${table(t("table"), [t("month"), past, year], twelve.map((_, i) => [short[i], ...pair.map((s) => (s.values[i] === null ? "–" : this.money(s.values[i])))]))}</section>`);
    }

    for (const { c, unit } of metered) {
      const values = shown.map((m) => this.sum(data.usage, [m], c, unit));
      if (!values.some(Boolean)) continue;
      const format = (v) => `${this.number(v, 1)} ${unit}`;
      const name = `${t("usage_of", { category: t(c) })} (${unit})`;
      const key = `usage ${c} ${unit}`;
      cards.push(`<section class="card">${this.chartHead(name, key, "lines")}${(this.charts[key] === "lines" ? lines : stacked)({ name, width: half, height: 200, labels, titles, series: [{ name: t(c), color: color(c), values }], format, axis: compact })}
        ${table(t("table"), [t("month"), unit], values.map((v, i) => [titles[i], format(v)]))}</section>`);
      if (category) {
        const prices = shown.map((m) => priced(c, unit, [m]));
        if (prices.filter((p) => p !== null).length > 1) {
          const heading = t("price_of", { unit });
          cards.push(`<section class="card"><h2>${heading}</h2>${lines({ name: heading, width: half, height: 200, labels, titles, series: [{ name: "", color: color(c), values: prices }], format: (v) => this.money(v), axis: compact })}
            ${table(t("table"), [t("month"), `${currency}/${unit}`], prices.map((v, i) => [titles[i], v === null ? "–" : this.money(v)]))}</section>`);
        }
      }
    }
    return `${filters}<div class="tiles">${tiles.join("")}</div><div class="charts">${cards.join("")}</div><p class="note">${t("spread_note")}</p>`;
  }

  /** The bills to pay first, whatever period and category the page shows. */
  urgent() {
    const { t } = this;
    const bills = this.confirmed
      .filter((b) => ["overdue", "due_soon"].includes(this.statusOf(b)))
      .sort((a, b) => a.due_date.localeCompare(b.due_date));
    if (!bills.length) return "";
    const away = new Intl.RelativeTimeFormat(this._hass.language, { numeric: "auto" });
    const rows = bills.slice(0, MOST_URGENT).map((b) => {
      const late = this.isLate(b);
      const days = Math.round((Date.parse(b.due_date) - Date.parse(this.today())) / DAY);
      return `<tr data-edit="${b.id}" tabindex="0"><td><i style="background:var(--${b.category})"></i>${t(b.category)}<small class="tag clamp">${esc(b.provider ?? "–")}</small></td>
        <td class="c-due">${this.day(b.due_date)}<small class="tag ${late ? "up" : ""}">${esc(away.format(days, "day"))}</small></td>
        <td class="num">${b.amount === null ? "–" : this.money(b.amount, b.currency)}<small class="tag c-small ${late ? "up" : ""}">${esc(away.format(days, "day"))}</small></td>
        <td class="num">${this.paidButton(b)}</td></tr>`;
    }).join("");
    const more = bills.length > MOST_URGENT ? `<button class="link" data-unpaid="all">${t("more_unpaid")} →</button>` : "";
    return `<section class="card list urgent ${this.isLate(bills[0]) ? "late" : ""}"><h2>${t("pay_now")}</h2><table><tbody>${rows}</tbody></table>${more}</section>`;
  }

  paidButton(b) {
    const status = this.statusOf(b);
    return `<button data-paid="${b.id}" class="chip s-${status}" title="${this.t(b.paid ? "mark_unpaid" : "mark_paid")}">${statusLabel(status, this.t(status))}</button>`;
  }

  monthPicker(first, last, option) {
    const months = [];
    for (let m = last; m >= first; m = shiftMonth(m, -1)) months.push(m);
    const step = (by, sign, name) => {
      const to = shiftMonth(this.chosenMonth, by);
      return `<button data-month="${to}" data-step="${by}" aria-label="${this.t(name)}" title="${this.t(name)}" ${months.includes(to) ? "" : "disabled"}>${sign}</button>`;
    };
    return `<div class="stepper">${step(-1, "‹", "previous_month")}<label>${this.t("month")}<select data-filter="chosenMonth">${months.map((m) => option(m, this.month(m, true), this.chosenMonth)).join("")}</select></label>${step(1, "›", "next_month")}</div>`;
  }

  // --- List -----------------------------------------------------------------

  isLate(b) {
    return !b.paid && Boolean(b.due_date) && b.due_date < this.today();
  }

  isUpcoming(b) {
    const day = b.issue_date ?? b.period_start ?? b.due_date;
    return Boolean(day) && day.slice(0, 7) > this.today().slice(0, 7);
  }

  /** The one state shown for a bill. */
  statusOf(b) {
    if (b.status === "draft") return "draft";
    if (b.paid) return "paid";
    if (this.isLate(b)) return "overdue";
    if (this.isUpcoming(b)) return "upcoming";
    return b.due_date && Date.parse(b.due_date) - Date.parse(this.today()) <= SOON_DAYS * DAY ? "due_soon" : "to_pay";
  }

  chip(b) {
    const status = this.statusOf(b);
    return statusChip(status, this.t(status));
  }

  list() {
    const { t, filter } = this;
    const option = (value, label, current) => `<option value="${esc(value)}" ${value === current ? "selected" : ""}>${esc(label)}</option>`;
    const select = (key, options) => `<label>${t(key)}<select data-list="${key}">${options.map(([v, l]) => option(v, l, filter[key])).join("")}</select></label>`;
    const categories = this.data.categories.filter((c) => this.confirmed.some((b) => b.category === c));
    const providers = [...new Set(this.confirmed.map((b) => b.provider).filter(Boolean))].sort((a, b) => a.localeCompare(b, this._hass.language));
    // The last bill of a chosen category or provider may be gone by now.
    if (!categories.includes(filter.category)) filter.category = "";
    if (!providers.includes(filter.provider)) filter.provider = "";
    const dates = ["from", "to"].map((key) => `<label data-custom>${t(`${key}_date`)}<input type="date" data-list="${key}" value="${filter[key]}"></label>`).join("");
    return `<div class="row"><div class="row push">${this.uploadButtons()}</div></div>
      <section class="card"><div class="filters">
        ${select("range", [...RANGES.filter((r) => r !== "year"), "custom"].map((r) => [r, t(`range_${r}`)]))}${dates}
        ${select("category", [["", t("all_categories")], ...categories.map((c) => [c, t(c)])])}
        ${select("provider", [["", t("all_providers")], ...providers.map((p) => [p, p])])}
        ${select("status", ["all", "unpaid", "due_soon", "overdue", "upcoming", "paid"].map((v) => [v, t(`status_${v}`)]))}
        ${select("sort", ["date", "due_date", "category", "provider", "usage", "amount"].map((v) => [v, t(v)]))}
        ${select("order", ["desc", "asc"].map((v) => [v, t(`sort_${v}`)]))}
      </div></section>
      <section class="card list" id="rows">${this.rows()}</section>`;
  }

  /** Redraw only the table, so that the filters keep the focus. */
  refreshRows() {
    const box = this.shadowRoot.getElementById("rows");
    if (!box) return;
    box.innerHTML = this.rows();
    for (const input of this.shadowRoot.querySelectorAll("[data-list]")) {
      const value = this.filter[input.dataset.list];
      if (input.value !== value) input.value = value;
    }
    this.toggleDates();
  }

  toggleDates() {
    this.shadowRoot.querySelectorAll("[data-custom]").forEach((label) => { label.hidden = this.filter.range !== "custom"; });
  }

  filtered() {
    const { filter } = this;
    let { from, to } = filter;
    if (filter.range !== "custom") {
      to = "";
      from = "";
      if (Number(filter.range)) {
        const [y, m, d] = this.today().split("-").map(Number);
        // Day 0 of the next month is the last day of this one: 31 March minus a month is 28 February.
        const month = m - 1 - Number(filter.range);
        const day = Math.min(d, new Date(Date.UTC(y, month + 1, 0)).getUTCDate());
        from = new Date(Date.UTC(y, month, day)).toISOString().slice(0, 10);
      }
    }
    // "Last month" looks back, so it leaves out bills repeated for later months.
    const past = Number(filter.range) > 0;
    const status = { all: () => true, paid: (b) => b.paid, unpaid: (b) => !b.paid && !this.isUpcoming(b), upcoming: (b) => !b.paid && this.isUpcoming(b), overdue: (b) => this.isLate(b), due_soon: (b) => this.statusOf(b) === "due_soon" }[filter.status];
    const found = this.confirmed.filter((b) =>
      (!filter.category || b.category === filter.category) && (!filter.provider || b.provider === filter.provider) && status(b)
      && !(past && this.isUpcoming(b)) && (!from || billDay(b) >= from) && (!to || billDay(b) <= to));
    const value = {
      date: billDay, due_date: (b) => b.due_date, category: (b) => this.t(b.category), provider: (b) => b.provider,
      usage: (b) => b.usage, amount: (b) => b.amount,
    }[filter.sort];
    const sign = filter.order === "asc" ? 1 : -1;
    return found.sort((a, b) => {
      const [x, y] = [value(a), value(b)];
      const [noX, noY] = [x === null || x === undefined, y === null || y === undefined];
      // Bills without the value come last, whatever the order.
      if (noX || noY) return noX - noY;
      const order = typeof x === "number" ? x - y : x.localeCompare(y, this._hass.language);
      return order * sign || billDay(b).localeCompare(billDay(a));
    });
  }

  rows() {
    const { t, filter } = this;
    const bills = this.filtered();
    const sums = {};
    for (const b of bills) sums[b.currency] = (sums[b.currency] ?? 0) + (b.amount ?? 0);
    const changed = Object.keys(ALL_BILLS).some((key) => key !== "sort" && key !== "order" && filter[key] !== ALL_BILLS[key]);
    const summary = `<div class="row summary"><b>${t("match", { count: bills.length })}</b>${Object.entries(sums).map(([c, v]) => `<span>${esc(this.money(v, c))}</span>`).join("")}
      ${changed ? `<button class="push" data-reset>${t("reset")}</button>` : ""}</div>`;
    if (!bills.length) return `${summary}<p class="note">${t("no_match")}</p>`;
    const head = (key, name = "", label = t(key)) => {
      const sorted = filter.sort === key;
      return `<th class="${name}" ${sorted ? `aria-sort="${filter.order === "asc" ? "ascending" : "descending"}"` : ""}><button data-sort="${key}">${label}<span aria-hidden="true">${sorted ? (filter.order === "asc" ? "↑" : "↓") : ""}</span></button></th>`;
    };
    const body = bills.map((b) => {
      const late = this.isLate(b);
      const provider = esc(b.provider ?? "–");
      const due = b.due_date ? `<span class="${late ? "up" : ""}">${this.day(b.due_date)}</span>` : "–";
      return `<tr data-edit="${b.id}" tabindex="0"><td class="c-date">${this.day(billDay(b))}</td>
        <td><i style="background:var(--${b.category})"></i>${t(b.category)}<small class="tag c-small clamp" title="${provider}">${provider}</small><small class="tag c-small">${this.day(billDay(b))}</small></td>
        <td class="c-provider"><span class="clamp" title="${provider}">${provider}</span></td>
        <td class="c-period">${b.period_start ? `${this.day(b.period_start)} – ${this.day(b.period_end)}` : "–"}</td>
        <td class="c-due">${due}</td>
        <td class="num c-usage">${b.usage ? `${this.number(b.usage, 2)} ${b.unit}` : "–"}</td>
        <td class="num">${b.amount === null ? "–" : this.money(b.amount, b.currency)}${this.countTag(b)}${b.due_date && !b.paid ? `<small class="tag c-small ${late ? "up" : ""}">${t("due", { date: this.day(b.due_date) })}</small>` : ""}</td>
        <td class="num">${this.paidButton(b)}</td></tr>`;
    }).join("");
    return `${summary}<table><thead><tr>${head("date", "c-date")}${head("category", "c-category")}${head("provider", "c-provider")}<th class="c-period">${t("period")}</th>
      ${head("due_date", "c-due")}${head("usage", "num c-usage")}${head("amount", "num")}<th></th></tr></thead><tbody>${body}</tbody></table>`;
  }

  showUnpaid(category = this.category) {
    this.filter = { ...ALL_BILLS, category, status: "unpaid", sort: "due_date", order: "asc" };
    this.tab = "bills";
    this.close();
    window.scrollTo(0, 0);
  }

  countTag(b) {
    const usage = !b.usage || b.count_usage;
    const key = b.count_cost ? (usage ? "" : "not_in_usage") : b.usage && b.count_usage ? "not_in_cost" : "not_counted";
    return key && `<small class="tag">${this.t(key)}</small>`;
  }

  // --- Editor ---------------------------------------------------------------

  edit(bill) {
    this.releaseImages();
    this.editing = bill;
    this.marks = undefined;
    this.keepAnyway = false;
    this.similarSeen = "";
    this.keep = bill.status === "draft" ? this.data.keep_file : "original";
    this.render();
    window.scrollTo(0, 0);
    if (bill.status === "draft") this.warnSimilar("open", bill, Object.fromEntries(COMPARED.map((k) => [k, bill[k] ?? null])));
  }

  /** Show which saved bills look like this one, and return their ids. */
  async warnSimilar(place, bill, fields) {
    const ids = await this.call("find_similar", { ...(bill.id ? { bill_id: bill.id } : {}), fields }).catch(() => []);
    const box = this.shadowRoot.querySelector(`[data-similar=${place}]`);
    if (this.editing !== bill || !box) return "";
    const bills = this.data.bills.filter((b) => ids.includes(b.id)).slice(0, 3).map((b) => [
      b.provider ?? this.t(b.category), b.period_start ? `${this.day(b.period_start)} – ${this.day(b.period_end)}` : this.day(billDay(b)),
      b.amount !== null && this.money(b.amount, b.currency), b.invoice_number,
    ].filter(Boolean).join(", "));
    box.hidden = !bills.length;
    box.textContent = `⚠ ${this.t("similar", { bills: bills.join("; ") })} ${this.t("similar_ask")}`;
    return ids.join();
  }

  close() {
    this.releaseImages();
    this.editing = undefined;
    this.render();
  }

  /** Months to choose from, this year first. */
  repeatFields() {
    const { t } = this;
    const year = Number(this.today().slice(0, 4));
    const years = [year, year + 1, year + 2, year - 1, year - 2, year - 3].map((y) => `<optgroup label="${y}">${Array.from({ length: 12 }, (_, i) => {
      const month = `${y}-${String(i + 1).padStart(2, "0")}`;
      return `<option value="${month}">${esc(this.month(month, true))}</option>`;
    }).join("")}</optgroup>`).join("");
    const select = (name) => `<label>${t(name)}<select name="${name}"><option value="">${t("no_repeat")}</option>${years}</select></label>`;
    return `<fieldset class="full"><legend>${t("repeat")}</legend><div class="pair">${select("repeat_from")}${select("repeat_to")}</div><p class="note">${t("repeat_hint")}</p></fieldset>`;
  }

  editor() {
    const { t, data } = this;
    const b = this.editing;
    const draft = b.status === "draft";
    const value = (key) => esc(b[key] ?? "");
    const input = (key, type = "text", extra = "") => `<label class="${extra}">${t(key)}<input name="${key}" type="${type}" value="${value(key)}" ${type === "number" ? 'step="any"' : ""}></label>`;
    const units = [...new Set([...(data.category_units[b.category] ?? []), ...(b.unit ? [b.unit] : []), "kWh", "m³", "GJ"])];
    const missing = draft && b.source ? CHECKED.filter((k) => b[k] === null || b[k] === undefined).concat(data.category_units[b.category] && !b.usage ? ["usage"] : []) : [];
    const currencies = [...new Set([b.currency ?? data.currency, data.currency, "PLN", "EUR", "USD", "GBP", "CZK"])];
    const found = b.candidates ?? { amounts: [], usages: [] };
    const picks = (kind, items, chosen, text) => (items.length ? `<fieldset class="full"><legend>${t(kind === "amount" ? "found_amounts" : "found_usages")}</legend><div class="found">${items
      .map((c, i) => `<label class="check"><input type="checkbox" data-pick="${kind}" data-value="${c.value}" data-unit="${esc(c.unit ?? "")}" ${chosen.includes(i) ? "checked" : ""}><span>${esc(c.label || t("no_label"))}</span><b>${esc(text(c))}</b></label>`)
      .join("")}</div></fieldset>` : "");
    const amounts = picks("amount", found.amounts, this.chosen(found.amounts, b.amount), (c) => this.money(c.value, b.currency));
    const usages = picks("usage", found.usages, this.chosen(found.usages, b.usage, b.unit), (c) => `${this.number(c.value, 3)} ${c.unit}`);
    const keeps = [["original", draft ? "keep_original" : "keep_as_is"], ["redacted", "keep_redacted"], ["nothing", "keep_nothing"]];
    const fileChoice = b.file ? `<label class="full">${t("keep_file")}<select name="keep_file">${keeps.map(([v, k]) => `<option value="${v}" ${v === this.keep ? "selected" : ""}>${t(k)}</option>`).join("")}</select></label>
      <p class="note full" data-keep-hint></p>` : b.id ? `<p class="note full">${t("no_file")}</p>` : "";
    const form = `<form class="card" novalidate><h2 class="full">${t(!b.id ? "new_bill" : draft ? "check_bill" : "edit_bill")}${b.id && !draft ? ` ${this.chip(b)}` : ""}</h2>
      <p class="full warn" role="status" data-similar="open" hidden></p>
      <div class="full status" role="status">${b.reading ? esc(b.reading) : ""}</div>
      ${missing.length ? `<p class="note full">${esc(t("missing", { fields: missing.map((k) => (k === "period_start" ? t("period") : t(k))).join(", ") }))}</p>` : ""}
      ${b.ai_error && draft ? `<p class="note full">${esc(t("ai_error", { error: b.ai_error }))}</p>` : ""}
      <label>${t("category")}<select name="category"><option value="">${t("choose")}</option>${data.categories.map((c) => `<option value="${c}" ${c === b.category ? "selected" : ""}>${t(c)}</option>`).join("")}</select></label>
      ${input("provider")}
      <label>${t("amount")}<input name="amount" type="number" step="0.01" value="${value("amount")}"></label>
      <label>${t("currency")}<select name="currency">${currencies.map((c) => `<option>${esc(c)}</option>`).join("")}</select></label>
      ${amounts}
      ${input("period_start", "date")}${input("period_end", "date")}${input("issue_date", "date")}${input("due_date", "date")}
      ${input("usage", "number")}
      <label>${t("unit")}<select name="unit">${units.map((u) => `<option ${u === b.unit ? "selected" : ""}>${u}</option>`).join("")}</select></label>
      ${usages}
      <fieldset class="full"><legend>${t("count_title")}</legend><div class="row">
        <label class="check"><input type="checkbox" name="count_cost" ${b.count_cost === false ? "" : "checked"}>${t("count_cost")}</label>
        <label class="check"><input type="checkbox" name="count_usage" ${b.count_usage === false ? "" : "checked"}>${t("count_usage")}</label></div></fieldset>
      ${input("invoice_number", "text", "full")}${input("note", "text", "full")}
      <label class="check full"><input type="checkbox" name="estimated" ${b.estimated ? "checked" : ""}>${t("estimated")}</label>
      <label class="check full"><input type="checkbox" name="paid" ${b.paid ? "checked" : ""}>${t("paid")}</label>
      ${fileChoice}${b.file ? "" : this.repeatFields()}
      <p class="full warn" role="alert" data-similar="save" hidden></p>
      <p class="full error" role="alert" hidden></p>
      <div class="row full"><button type="submit" class="primary">${t(draft ? "confirm_save" : "save")}</button><button type="button" data-close>${t(draft ? "back" : "cancel")}</button>
      ${b.id ? `<button type="button" class="danger push" data-delete>${t("delete")}</button>` : ""}</div>
      ${b.file ? `<div class="row full"><button type="button" data-open>${t("open_file")}</button>${draft ? `<button type="button" data-reread>${t("reread")}</button>` : ""}</div>` : ""}</form>`;
    if (!b.file) return `<div class="editor single">${form}</div>`;
    const pages = Array.from({ length: b.file.pages }, (_, i) => `<div class="page"><img data-page="${i}" draggable="false" alt="${t("page", { number: i + 1 })}"><div class="boxes" data-boxes="${i}"></div></div>`).join("");
    return `<div class="editor"><div class="pages">${pages}</div>${form}</div>`;
  }

  /** Tell which of the found values make up the one in the field. */
  chosen(items, value, unit) {
    if (value === null || value === undefined) return [];
    const usable = items.map((c, i) => ({ ...c, i })).filter((c) => !unit || c.unit === unit);
    const single = usable.find((c) => sameNumber(c.value, value));
    if (single) return [single.i];
    for (const a of usable)
      for (const b of usable) if (a.i < b.i && sameNumber(a.value + b.value, value)) return [a.i, b.i];
    return [];
  }

  /** Put the sum of the ticked values in the field. */
  pick(box) {
    const { form } = box;
    const kind = box.dataset.pick;
    const all = [...form.querySelectorAll(`[data-pick="${kind}"]`)];
    // Values in different units cannot be added up.
    if (box.checked) all.filter((o) => o.dataset.unit !== box.dataset.unit).forEach((o) => { o.checked = false; });
    const ticked = all.filter((o) => o.checked);
    const sum = ticked.reduce((a, o) => a + Number(o.dataset.value), 0);
    form.elements[kind].value = ticked.length ? Number(sum.toFixed(kind === "amount" ? 2 : 3)) : "";
    if (kind === "usage" && ticked.length) form.elements.unit.value = box.checked ? box.dataset.unit : ticked[0].dataset.unit;
  }

  // --- Hiding details -------------------------------------------------------

  async showMarks() {
    const root = this.shadowRoot;
    const hint = root.querySelector("[data-keep-hint]");
    if (!hint) return;
    const bill = this.editing;
    const marking = this.keep === "redacted";
    root.querySelectorAll(".page").forEach((page) => page.classList.toggle("marking", marking));
    if (marking && !this.marks) {
      const found = await this.call("find_personal", { bill_id: bill.id }).catch((error) => { this.formError(error); return []; });
      if (this.editing !== bill) return;
      this.marks = Array.from({ length: bill.file.pages }, (_, i) => [...(found[i] ?? [])]);
    }
    hint.textContent = `${this.t(this.keep === "original" && bill.file.redacted ? "redacted" : `hint_${this.keep}`)}${this.keep === "redacted" ? ` ${this.t("hidden_count", { count: this.marks.flat().length })}.` : ""}`;
    if (!marking) return;
    root.querySelectorAll("[data-boxes]").forEach((layer) => {
      layer.innerHTML = this.marks[layer.dataset.boxes].map((m, i) => `<button type="button" data-mark="${i}" aria-label="${this.t("uncover", { number: i + 1 })}" style="${this.place(m)}"></button>`).join("");
    });
  }

  place([x0, y0, x1, y1]) {
    return `left:${x0 * 100}%;top:${y0 * 100}%;width:${(x1 - x0) * 100}%;height:${(y1 - y0) * 100}%`;
  }

  startMark(event) {
    const layer = event.target.closest?.("[data-boxes]");
    if (!layer || this.keep !== "redacted" || !this.marks || event.button || event.target.dataset.mark) return;
    const area = layer.getBoundingClientRect();
    const at = (e) => [(e.clientX - area.left) / area.width, (e.clientY - area.top) / area.height].map((v) => Math.min(1, Math.max(0, v)));
    const [sx, sy] = at(event);
    const draft = document.createElement("button");
    let box;
    const move = (e) => {
      const [x, y] = at(e);
      // A swipe along a line of text covers the height of that line.
      const pad = Math.max(0, 0.016 - Math.abs(y - sy)) / 2;
      box = [Math.min(sx, x), Math.max(0, Math.min(sy, y) - pad), Math.max(sx, x), Math.min(1, Math.max(sy, y) + pad)];
      draft.style.cssText = this.place(box);
    };
    const stop = (e) => {
      layer.removeEventListener("pointermove", move);
      layer.removeEventListener("pointerup", stop);
      layer.removeEventListener("pointercancel", stop);
      draft.remove();
      if (e.type === "pointerup" && box && box[2] - box[0] > 0.008) {
        this.marks[layer.dataset.boxes].push(box);
        this.resetSave();
        this.showMarks();
      }
    };
    layer.append(draft);
    layer.setPointerCapture(event.pointerId);
    layer.addEventListener("pointermove", move);
    layer.addEventListener("pointerup", stop);
    layer.addEventListener("pointercancel", stop);
  }

  async fetchBlob(path) {
    const response = await this._hass.fetchWithAuth(`/api/utility_bills/${path}`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.blob();
  }

  releaseImages() {
    this.urls.forEach((url) => URL.revokeObjectURL(url));
    this.urls = [];
  }

  async loadPages() {
    const bill = this.editing;
    for (const image of this.shadowRoot.querySelectorAll("[data-page]")) {
      const blob = await this.fetchBlob(`${bill.id}/page/${image.dataset.page}`).catch(() => null);
      if (this.editing !== bill) return;
      if (!blob) continue;
      const url = URL.createObjectURL(blob);
      this.urls.push(url);
      image.src = url;
    }
  }

  async save(form) {
    const get = (name) => form.elements[name].value.trim();
    const number = (name) => (get(name) === "" ? null : Number(get(name)));
    const fields = Object.fromEntries(TEXT_FIELDS.map((k) => [k, get(k) || null]));
    Object.assign(fields, {
      category: get("category") || null, currency: get("currency"), amount: number("amount"), usage: number("usage"), unit: get("unit"),
      estimated: form.elements.estimated.checked, paid: form.elements.paid.checked,
      count_cost: form.elements.count_cost.checked, count_usage: form.elements.count_usage.checked,
    });
    const wasDraft = this.editing.status === "draft";
    const bill = this.editing;
    const { id } = bill;
    const button = form.querySelector("[type=submit]");
    button.disabled = true;
    if (wasDraft || !id) {
      const similar = await this.warnSimilar("save", bill, fields);
      if (this.editing !== bill) return;
      if (similar && similar !== this.similarSeen) {
        this.similarSeen = similar;
        button.textContent = this.t("save_anyway");
        button.disabled = false;
        form.querySelector("[data-similar=save]").scrollIntoView({ block: "center" });
        return;
      }
    }
    let keep = this.keep;
    if (this.editing.file && keep === "redacted") {
      // Saving before the areas are found would hide nothing.
      await this.marksReady;
      if (this.editing !== bill) return;
      if (!this.marks?.flat().length) {
        if (!this.keepAnyway) {
          this.keepAnyway = true;
          button.textContent = this.t("keep_anyway");
          button.disabled = false;
          this.formError({ message: this.t("nothing_marked") });
          return;
        }
        keep = "original";
      }
    }
    // One of the two is enough for a single month.
    const from = form.elements.repeat_from?.value || form.elements.repeat_to?.value;
    const to = form.elements.repeat_to?.value || from;
    let copies;
    try {
      ({ copies } = await this.call("save", { ...(id ? { bill_id: id } : {}), fields,
        ...(this.editing.file ? { keep_file: keep, ...(keep === "redacted" ? { boxes: this.marks } : {}) } : {}),
        ...(from ? { months: [from, to] } : {}),
      }));
    } catch (error) {
      this.formError(error);
      button.disabled = false;
      return;
    }
    if (from) this.notice(this.t("repeated", { count: copies }));
    const next = wasDraft && this.data.bills.filter((b) => b.status === "draft" && b.id !== id).sort((a, b) => a.created_at.localeCompare(b.created_at))[0];
    if (next) this.edit(next);
    else this.close();
  }

  /** Show a message above the page for a while. */
  notice(text) {
    const job = { text };
    this.jobs = [...this.jobs, job];
    this.showJobs();
    setTimeout(() => { this.jobs = this.jobs.filter((j) => j !== job); this.showJobs(); }, 10000);
  }

  /** Ask again before the original is kept, after the marks or the choice changed. */
  resetSave() {
    if (!this.keepAnyway) return;
    this.keepAnyway = false;
    this.shadowRoot.querySelector("form [type=submit]").textContent = this.t(this.editing.status === "draft" ? "confirm_save" : "save");
    this.shadowRoot.querySelector("form .error").hidden = true;
  }

  formError(error) {
    const box = this.shadowRoot.querySelector("form .error");
    if (!box) return;
    box.hidden = false;
    box.textContent = this.t.server(error.message || String(error));
  }

  // --- Upload and OCR -------------------------------------------------------

  upload(files) {
    const list = [...files];
    for (const file of list) {
      const job = { text: this.t("uploading", { name: file.name }) };
      this.jobs = this.jobs.filter((j) => !j.error).concat(job);
      // One at a time: OCR already uses all the power a phone has.
      this.queue = this.queue.then(() => this.process(file, job, list.length === 1));
    }
    this.showJobs();
  }

  async process(file, job, open) {
    const { t } = this;
    const say = (text, error = false) => { Object.assign(job, { text, error }); this.showJobs(); };
    try {
      const body = new FormData();
      body.append("file", file, file.name);
      const response = await this._hass.fetchWithAuth("/api/utility_bills/upload", { method: "POST", body });
      const answer = await response.json().catch(() => ({}));
      if (response.status === 409) throw new Error(t("duplicate"));
      if (!response.ok) throw new Error(t.server(answer.message || `HTTP ${response.status}`));
      let bill = answer;
      if (!bill.source) bill = await this.read(bill, say);
      // The AI fills in the fields, but only the words show what to hide.
      else if (!bill.personal) bill = await this.read(bill, say, true).catch(() => bill);
      this.jobs = this.jobs.filter((j) => j !== job);
      if (open && !this.editing) this.edit(bill);
      else this.showJobs();
    } catch (error) {
      say(t("failed", { name: file.name, error: error.message || String(error) }), true);
    }
  }

  async read(bill, say, keepFields = false) {
    const { t } = this;
    const { name } = bill.file;
    say(t("reading_start", { name }));
    try {
      const images = [];
      for (let i = 0; i < bill.file.pages; i++) images.push(await this.fetchBlob(`${bill.id}/page/${i}`));
      const pages = await recognise(this.staticUrl, images, (p) => say(t("reading", { name, percent: Math.round(p * 100) })));
      return await this.call("ocr", { bill_id: bill.id, pages, keep_fields: keepFields });
    } catch (error) {
      console.error("Home Bills: OCR failed", error);
      throw new Error(t("ocr_failed"));
    }
  }

  // --- Events ---------------------------------------------------------------

  listen() {
    const root = this.shadowRoot;
    root.addEventListener("click", (event) => this.click(event));
    root.addEventListener("submit", (event) => { event.preventDefault(); this.save(event.target); });
    root.addEventListener("change", ({ target }) => {
      if (target.type === "file") { this.upload(target.files); target.value = ""; }
      if (target.dataset.list) { this.filter[target.dataset.list] = target.value; this.refreshRows(); }
      if (target.dataset.filter) { this[target.dataset.filter] = target.value; this.render(); }
      if (target.dataset.pick) this.pick(target);
      if (target.name === "keep_file") { this.keep = target.value; this.resetSave(); this.marksReady = this.showMarks(); }
      if (target.name === "category") {
        const unit = this.data.category_units[target.value]?.[0];
        if (unit && !target.form.elements.usage.value) target.form.elements.unit.value = unit;
      }
    });
    root.addEventListener("input", ({ target }) => {
      // A typed number no longer comes from the ticked values.
      if (target.name === "amount" || target.name === "usage")
        target.form.querySelectorAll(`[data-pick="${target.name}"]`).forEach((o) => { o.checked = false; });
    });
    root.addEventListener("pointerdown", (event) => this.startMark(event));
    root.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && event.target.matches("tr[data-edit]")) this.click(event);
    });
    this.addEventListener("dragover", (event) => { event.preventDefault(); root.getElementById("body").classList.add("dragging"); });
    this.addEventListener("dragleave", () => root.getElementById("body").classList.remove("dragging"));
    this.addEventListener("drop", (event) => {
      event.preventDefault();
      root.getElementById("body").classList.remove("dragging");
      if (event.dataTransfer.files.length && this.data && !this.editing) this.upload(event.dataTransfer.files);
    });
    const show = (event) => {
      const tip = root.getElementById("tip");
      const hit = event.target.closest?.("[data-tip]");
      tip.hidden = !hit;
      if (!hit) return;
      if (this.tipFor !== hit) { tip.innerHTML = hit.dataset.tip; this.tipFor = hit; }
      const box = hit.getBoundingClientRect();
      const x = event.clientX ?? box.right;
      const y = event.clientY ?? box.top + 20;
      tip.style.left = `${Math.max(8, x + 16 + tip.offsetWidth > innerWidth ? x - tip.offsetWidth - 16 : x + 16)}px`;
      tip.style.top = `${Math.min(y, innerHeight - tip.offsetHeight - 8)}px`;
    };
    root.addEventListener("pointermove", show);
    root.addEventListener("focusin", show);
    root.addEventListener("pointerleave", show);
  }

  async click(event) {
    const target = event.target.closest("button, tr[data-edit]");
    if (!target) return;
    const { dataset } = target;
    if ("unpaid" in dataset) this.showUnpaid(dataset.unpaid ? "" : undefined);
    else if ("reset" in dataset) {
      this.filter = { ...ALL_BILLS, sort: this.filter.sort, order: this.filter.order };
      this.refreshRows();
    } else if (dataset.sort) {
      const { sort, order } = this.filter;
      const first = ["category", "provider", "due_date"].includes(dataset.sort) ? "asc" : "desc";
      this.filter.sort = dataset.sort;
      this.filter.order = sort === dataset.sort ? (order === "asc" ? "desc" : "asc") : first;
      this.refreshRows();
      this.shadowRoot.querySelector(`[data-sort="${dataset.sort}"]`)?.focus();
    } else if (dataset.month) {
      this.chosenMonth = dataset.month;
      this.render();
      this.shadowRoot.querySelector(`[data-step="${dataset.step}"]`)?.focus();
    } else if ("colors" in dataset) { this.coloring = !this.coloring; this.render(); }
    else if (dataset.color) await this.chooseColor(dataset.of, dataset.color);
    else if ("colorReset" in dataset) await this.saveColors({});
    else if (dataset.chart) this.chooseChart(dataset.chart, dataset.view);
    else if (dataset.mark) {
      this.marks[target.parentNode.dataset.boxes].splice(Number(dataset.mark), 1);
      this.showMarks();
    } else if (dataset.tab) { this.tab = dataset.tab; this.close(); }
    else if (dataset.paid) {
      const bill = this.data.bills.find((b) => b.id === dataset.paid);
      await this.call("set_paid", { bill_id: bill.id, paid: !bill.paid });
    } else if (dataset.edit) this.edit(this.data.bills.find((b) => b.id === dataset.edit));
    else if ("new" in dataset) this.edit({ currency: this.data.currency });
    else if ("close" in dataset) this.close();
    else if ("open" in dataset) this.openOriginal();
    else if ("reread" in dataset) this.reread(target);
    else if ("delete" in dataset) {
      if (target.dataset.delete !== "sure") { target.dataset.delete = "sure"; target.textContent = this.t("delete_ask"); return; }
      try { await this.call("delete", { bill_id: this.editing.id }); this.close(); }
      catch (error) { this.formError(error); }
    }
  }

  async openOriginal() {
    const bill = this.editing;
    // Open the tab during the click, or the browser blocks it.
    const tab = window.open("", "_blank");
    try {
      const url = URL.createObjectURL(await this.fetchBlob(`${bill.id}/file`));
      if (tab) tab.location = url;
      else Object.assign(document.createElement("a"), { href: url, download: bill.file.name }).click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (error) {
      tab?.close();
      this.formError(error);
    }
  }

  async reread(button) {
    const bill = this.editing;
    button.disabled = true;
    const status = this.shadowRoot.querySelector(".status");
    try {
      const updated = await this.read(bill, (text) => { status.textContent = text; });
      if (this.editing === bill) this.edit(updated);
    } catch (error) {
      if (this.editing === bill) { status.textContent = ""; this.formError(error); button.disabled = false; }
    }
  }
}

customElements.define("utility-bills-panel", UtilityBillsPanel);
