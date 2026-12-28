// The state of a bill as a label with its own colour and icon.
import { esc } from "./charts.js";

const CIRCLE = '<circle cx="8" cy="8" r="6.2"/>';
const ICONS = {
  paid: `${CIRCLE}<path d="M5.2 8.2l2 2 3.7-4.2"/>`,
  to_pay: `${CIRCLE}<path d="M8 4.6V8l2.3 1.5"/>`,
  due_soon: '<path d="M4 1.8h8M4 14.2h8M5 1.8v2.4L8 8l3-3.8V1.8M5 14.2v-2.4L8 8l3 3.8v2.4"/>',
  overdue: '<path d="M8 2l6.3 11.5H1.7zM8 6.4v3.2M8 11.6v.1"/>',
  upcoming: '<rect x="2" y="3.2" width="12" height="10.8" rx="1.6"/><path d="M2 6.6h12M5.2 1.6v3M10.8 1.6v3"/>',
  draft: '<path d="M2.8 13.2l.7-3L10.6 3a1.3 1.3 0 011.8 0l.6.6a1.3 1.3 0 010 1.8l-7.2 7.1z"/>',
};

/** What goes inside the label. The text says it too, so the colour is only a help. */
export const statusLabel = (status, text) =>
  `<svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${ICONS[status]}</svg>${esc(text)}`;

export const statusChip = (status, text) => `<span class="chip s-${status}">${statusLabel(status, text)}</span>`;
