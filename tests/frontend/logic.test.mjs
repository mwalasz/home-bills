// What the page works out from bills.
import assert from "node:assert/strict";
import { test } from "node:test";
import { isUnpaid, isUpcoming, partOf, shiftMonth, statusOf, swapColor } from "../../custom_components/utility_bills/frontend/logic.js";

const TODAY = "2026-12-29";
const JANUARY = { status: "confirmed", paid: false, issue_date: null, period_start: "2027-01-01", period_end: "2027-01-31", due_date: null };

for (const [changes, status, unpaid] of [
  // Due soon or overdue comes before "for a later month".
  [{ due_date: "2027-01-02" }, "due_soon", true],
  [{ due_date: "2027-01-05" }, "due_soon", true],
  [{ due_date: "2027-01-06" }, "upcoming", false],
  [{ due_date: "2026-12-28" }, "overdue", true],
  [{}, "upcoming", false],
  [{ issue_date: "2026-12-20", due_date: "2027-01-20" }, "to_pay", true],
  [{ issue_date: "2026-12-20" }, "to_pay", true],
  [{ due_date: TODAY }, "due_soon", true],
  [{ due_date: "2026-12-28", paid: true }, "paid", false],
  [{ due_date: "2026-12-28", status: "draft" }, "draft", false],
])
  test(`status of ${JSON.stringify(changes)}`, () => {
    assert.equal(statusOf({ ...JANUARY, ...changes }, TODAY), status);
    assert.equal(isUnpaid({ ...JANUARY, ...changes }, TODAY), unpaid);
  });

test("a bill is upcoming until its month begins", () => {
  assert.equal(isUpcoming(JANUARY, "2026-12-31"), true);
  assert.equal(isUpcoming(JANUARY, "2027-01-01"), false);
});

test("months are counted over the end of a year", () => {
  assert.equal(shiftMonth("2026-12", 1), "2027-01");
  assert.equal(shiftMonth("2026-01", -1), "2025-12");
  assert.equal(shiftMonth("2026-05", -12), "2025-05");
});

test("a bill is split over its months by days", () => {
  const bill = { period_start: "2026-11-15", period_end: "2027-01-14" };
  const parts = ["2026-10", "2026-11", "2026-12", "2027-01", "2027-02"].map((m) => partOf(bill, m));
  assert.deepEqual(parts, [0, 16 / 61, 31 / 61, 14 / 61, 0]);
  assert.equal(partOf({ period_start: null, issue_date: "2026-12-05" }, "2026-12"), 1);
  assert.equal(partOf({ period_start: null, issue_date: "2026-12-05" }, "2026-11"), 0);
});

test("two categories swap a colour, and others keep theirs", () => {
  const colors = { gas: "orange", water: "sky", rent: "purple" };
  assert.deepEqual(swapColor(colors, "gas", "sky"), { gas: "sky", water: "orange", rent: "purple" });
  assert.deepEqual(swapColor(colors, "gas", "teal"), { ...colors, gas: "teal" });
  assert.deepEqual(swapColor(colors, "gas", "orange"), colors);
});
