// Every text exists in both languages, and every status has a label.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { translator } from "../../custom_components/utility_bills/frontend/i18n.js";
import { statusLabel } from "../../custom_components/utility_bills/frontend/status.js";

const read = (name) => readFileSync(new URL(`../../custom_components/utility_bills/${name}`, import.meta.url), "utf8");
const [en, pl] = ["en", "pl"].map(translator);

test("both languages have the same texts", () => {
  const source = read("frontend/i18n.js");
  const [, english, polish] = source.split(/^const \w+ = \{$/m);
  const keys = (part) => [...part.replace(/"(?:[^"\\]|\\.)*"/g, '""').matchAll(/(\w+): ""/g)].map((m) => m[1]).sort();
  assert.ok(keys(english).length > 100);
  assert.deepEqual(keys(polish), keys(english));
});

test("placeholders are the same in both languages", () => {
  for (const key of ["part_of", "versus_month", "month_costs", "month_bills", "similar", "due_soon_count", "repeated"]) {
    const values = { amount: "X1", month: "X1", bills: "X1", count: "X1" };
    assert.ok(en(key, values).includes("X1") && pl(key, values).includes("X1"), key);
  }
});

test("messages from saving and starting are translated", () => {
  const messages = [...`${read("manager.py")}${read("repeat.py")}`.matchAll(/(?:HomeAssistantError|ValueError)\(\s*"([^"]+)"/g)].map((m) => m[1]);
  assert.ok(messages.length > 8);
  for (const message of messages) assert.notEqual(pl.server(message), message);
});

test("every status has a name and an icon", () => {
  for (const status of ["paid", "to_pay", "due_soon", "overdue", "upcoming", "draft"]) {
    assert.notEqual(pl(status), status);
    assert.ok(!statusLabel(status, en(status)).includes("undefined"));
  }
  assert.ok(statusLabel("paid", "<b>").includes("&#60;b&#62;"));
});
