// What the page works out from bills. Nothing here touches the page, so that it can be tested alone.
export const DAY = 864e5;
// The sensor of unpaid bills uses the same number, in const.py.
export const SOON_DAYS = 7;

export const billDay = (b) => b.issue_date ?? b.period_end ?? b.due_date;

export const shiftMonth = (month, by) => {
  const [y, m] = month.split("-").map(Number);
  const index = y * 12 + m - 1 + by;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
};

export const isLate = (b, today) => !b.paid && Boolean(b.due_date) && b.due_date < today;

/** Tell if a bill is for a month that has not begun. */
export function isUpcoming(b, today) {
  const day = b.issue_date ?? b.period_start ?? b.due_date;
  return Boolean(day) && day.slice(0, 7) > today.slice(0, 7);
}

/** The one state shown for a bill. What is due soon cannot wait for its month to begin. */
export function statusOf(b, today) {
  if (b.status === "draft") return "draft";
  if (b.paid) return "paid";
  if (isLate(b, today)) return "overdue";
  if (b.due_date && Date.parse(b.due_date) - Date.parse(today) <= SOON_DAYS * DAY) return "due_soon";
  return isUpcoming(b, today) ? "upcoming" : "to_pay";
}

/** Tell if a bill has to be paid now, and not only in a later month. */
export const isUnpaid = (b, today) => ["to_pay", "due_soon", "overdue"].includes(statusOf(b, today));

/** Which part of a bill belongs to a month, when it is spread over its days. */
export function partOf(b, month) {
  const time = (iso) => Date.parse(`${iso}T00:00Z`);
  const spread = b.period_start && b.period_end >= b.period_start;
  const day = b.issue_date ?? b.due_date;
  if (!spread) return day?.startsWith(month) ? 1 : 0;
  const [start, end] = [time(b.period_start), time(b.period_end) + DAY];
  const days = Math.min(end, time(`${shiftMonth(month, 1)}-01`)) - Math.max(start, time(`${month}-01`));
  return Math.max(0, days) / (end - start);
}

/** Give a category a colour. If another one has it, the two swap, or they could not be told apart. */
export function swapColor(colors, category, name) {
  const changed = { ...colors, [category]: name };
  const owner = Object.keys(colors).find((c) => c !== category && colors[c] === name);
  if (owner) changed[owner] = colors[category];
  return changed;
}
