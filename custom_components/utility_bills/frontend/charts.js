// Small SVG charts. Colours come from CSS variables, text from theme colours.
export const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

function ticks(min, max, count = 4) {
  if (max === min) max = min + 1;
  const raw = (max - min) / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= raw);
  const out = [];
  for (let v = Math.floor(min / step) * step; v < max + step * 0.999; v += step) out.push(+v.toPrecision(10));
  return out;
}

const PAD = { top: 12, right: 8, bottom: 24 };

function frame(width, height, values, labels, format) {
  const scale = ticks(Math.min(0, ...values), Math.max(0, ...values));
  const low = scale[0];
  const high = scale[scale.length - 1];
  const left = Math.max(...scale.map((v) => format(v).length)) * 7 + 12;
  const plot = width - left - PAD.right;
  const y = (v) => PAD.top + (1 - (v - low) / (high - low)) * (height - PAD.top - PAD.bottom);
  const band = plot / labels.length;
  const every = Math.ceil(52 / band);
  const grid = scale
    .map((v) => `<line x1="${left}" x2="${width - PAD.right}" y1="${y(v)}" y2="${y(v)}" class="${v === 0 ? "axis" : "grid"}"/>
      <text x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${esc(format(v))}</text>`)
    .join("");
  const names = labels
    .map((label, i) => ((labels.length - 1 - i) % every ? "" : `<text x="${left + band * (i + 0.5)}" y="${height - 6}" text-anchor="middle">${esc(label)}</text>`))
    .join("");
  return { y, band, x: (i) => left + band * i, svg: grid + names };
}

// A column with a rounded data end and a square end at the baseline side.
function column(x, w, from, to, rounded, color) {
  const h = Math.abs(from - to);
  if (h < 0.5) return "";
  const r = rounded ? Math.min(4, w / 2, h) : 0;
  const s = to < from ? 1 : -1;
  return `<path fill="${color}" d="M${x},${from}V${to + s * r}Q${x},${to} ${x + r},${to}H${x + w - r}Q${x + w},${to} ${x + w},${to + s * r}V${from}Z"/>`;
}

function hits(f, height, labels, tips) {
  return labels
    .map((label, i) => `<rect class="hit" tabindex="0" role="img" aria-label="${esc(tips[i].replace(/<[^>]+>/g, " "))}" x="${f.x(i)}" y="0" width="${f.band}" height="${height - PAD.bottom}" data-tip="${esc(tips[i])}"/>`)
    .join("");
}

const tip = (label, rows) =>
  `<b>${esc(label)}</b>` +
  rows.map((r) => `<div>${r.color ? `<i style="background:${r.color}"></i>` : ""}<span>${esc(r.name)}</span><em>${esc(r.value)}</em></div>`).join("");

const svg = (width, height, body, name) =>
  `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="group" aria-label="${esc(name)}">${body}</svg>`;

/** Stacked columns. series: [{name, color, values}] */
export function stacked({ name, width, height = 240, labels, titles, series, format, axis, total }) {
  const sums = labels.flatMap((_, i) => {
    const values = series.map((s) => s.values[i]);
    return [values.filter((v) => v > 0).reduce((a, b) => a + b, 0), values.filter((v) => v < 0).reduce((a, b) => a + b, 0)];
  });
  const f = frame(width, height, sums, labels, axis);
  const w = Math.min(24, f.band * 0.65);
  let body = f.svg;
  labels.forEach((_, i) => {
    for (const sign of [1, -1]) {
      const parts = series.filter((s) => s.values[i] * sign > 0);
      let base = 0;
      parts.forEach((s, n) => {
        const next = base + s.values[i];
        const gap = n ? sign * 2 : 0;
        const from = f.y(base) - gap;
        const to = f.y(next);
        if ((from - to) * sign > 0) body += column(f.x(i) + (f.band - w) / 2, w, from, to, n === parts.length - 1, s.color);
        base = next;
      });
    }
  });
  const tips = labels.map((_, i) => {
    const rows = series.filter((s) => s.values[i]).map((s) => ({ name: s.name, color: s.color, value: format(s.values[i]) }));
    if (total && rows.length > 1) rows.push({ name: total, value: format(series.reduce((a, s) => a + s.values[i], 0)) });
    return tip(titles[i], rows.length ? rows : [{ name: "–", value: "" }]);
  });
  return svg(width, height, body + hits(f, height, labels, tips), name);
}

/** Side-by-side columns. */
export function grouped({ name, width, height = 240, labels, titles, series, format, axis }) {
  const f = frame(width, height, series.flatMap((s) => s.values), labels, axis);
  const w = Math.min(24, (f.band * 0.7 - 2) / series.length);
  const start = (f.band - w * series.length - 2 * (series.length - 1)) / 2;
  let body = f.svg;
  labels.forEach((_, i) =>
    series.forEach((s, n) => { body += column(f.x(i) + start + n * (w + 2), w, f.y(0), f.y(s.values[i]), true, s.color); }));
  const tips = labels.map((_, i) => tip(titles[i], series.map((s) => ({ name: s.name, color: s.color, value: format(s.values[i]) }))));
  return svg(width, height, body + hits(f, height, labels, tips), name);
}

/** Lines over time; null values leave a hole. */
export function lines({ name, width, height = 240, labels, titles, series, format, axis, total }) {
  const f = frame(width, height, series.flatMap((s) => s.values.filter((v) => v !== null)), labels, axis);
  const x = (i) => f.x(i) + f.band / 2;
  let body = f.svg;
  for (const { values, color } of series) {
    const drawn = (i) => values[i] !== null && values[i] !== undefined;
    let path = "";
    let dots = "";
    values.forEach((v, i) => {
      if (!drawn(i)) return;
      path += `${drawn(i - 1) ? "L" : "M"}${x(i)},${f.y(v)}`;
      // Many months leave no room for dots, but a point on its own needs one.
      if (f.band >= 16 || !(drawn(i - 1) || drawn(i + 1))) dots += `<circle class="dot" cx="${x(i)}" cy="${f.y(v)}" r="4" fill="${color}"/>`;
    });
    body += `<path d="${path}" fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>${dots}`;
  }
  const tips = labels.map((_, i) => {
    const rows = series.map((s) => ({ name: s.name, color: series.length > 1 ? s.color : "", value: s.values[i] === null ? "–" : format(s.values[i]) }));
    if (total && rows.length > 1) rows.push({ name: total, value: format(series.reduce((a, s) => a + s.values[i], 0)) });
    return tip(titles[i], rows);
  });
  return svg(width, height, body + hits(f, height, labels, tips), name);
}

/** A pie, with each value written next to it. rows: [{name, color, value, label}] */
export function pie({ name, rows }) {
  const size = 200;
  const r = size / 2;
  const parts = rows.filter((row) => row.value > 0);
  const sum = parts.reduce((a, row) => a + row.value, 0);
  const at = (share) => `${r + r * Math.sin(share * 2 * Math.PI)},${r - r * Math.cos(share * 2 * Math.PI)}`;
  let from = 0;
  const slices = parts.map((row) => {
    const to = from + row.value / sum;
    const shape = parts.length === 1
      ? `<circle cx="${r}" cy="${r}" r="${r}"`
      : `<path d="M${r},${r}L${at(from)}A${r},${r} 0 ${to - from > 0.5 ? 1 : 0} 1 ${at(to)}Z"`;
    from = to;
    return `${shape} class="slice" tabindex="0" role="img" aria-label="${esc(`${row.name} ${row.label}`)}" fill="${row.color}" data-tip="${esc(tip(row.name, [{ name: "", value: row.label }]))}"/>`;
  });
  const keys = rows.map((row) => `<span><i style="background:${row.color}"></i>${esc(row.name)}</span><em>${esc(row.label)}</em>`).join("");
  return `<div class="pie">${svg(size, size, slices.join(""), name)}<div>${keys}</div></div>`;
}

/** Ranked horizontal bars in HTML, with the value at the tip. */
export function ranked(rows) {
  const max = Math.max(...rows.map((r) => r.value), 1);
  return `<div class="ranked">${rows
    .map((r) => `<span>${esc(r.name)}</span><div><b style="width:${Math.max(0, (r.value / max) * 100)}%;background:${r.color}"></b><em>${esc(r.label)}</em></div>`)
    .join("")}</div>`;
}

export const legend = (series) =>
  `<div class="legend">${series.map((s) => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join("")}</div>`;

export const table = (summary, head, rows) =>
  `<details><summary>${esc(summary)}</summary><div class="scroll"><table><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>
  <tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div></details>`;
