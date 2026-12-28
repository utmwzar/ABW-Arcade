// Prüft die reinen Teile des Spielfelds von Krillion (static/js/krillion/look.js).
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { bandFor, diveChart, escapeHtml, look, LOOK, metres, tierImage } from "../../static/js/krillion/look.js";

const root = new URL("../../", import.meta.url);
const engine = readFileSync(new URL("krillion_engine.py", root), "utf8");
const block = (name) => engine.match(new RegExp(`^${name} = \\{([^}]*)\\}`, "m"))[1];
const ids = (name) => [...block(name).matchAll(/^\s+"(\w+)":/gm)].map((m) => m[1]);

test("jede Stufe und jeder Begleiter der Engine hat eine Figur", () => {
  assert.deepEqual(Object.keys(LOOK), ids("TIERS"));
  const figures = [...Object.values(LOOK).map((tier) => tier.icon), ...ids("BUDDIES"), "krill-gold"];
  for (const name of figures) assert.ok(existsSync(new URL(`static/krillion/${name}.svg`, root)), name);
});

test("Eingetipptes landet nie als HTML auf der Seite", () => {
  assert.equal(escapeHtml(`<b title="x">&'`), "&lt;b title=&quot;x&quot;&gt;&amp;&#39;");
  assert.equal(escapeHtml(null), "");
  const html = diveChart(
    [{ results: [{ tier: "rare", answer: '"><img src=x onerror=1>', score: 60 }, { tier: null, answer: null, score: 0 }] }],
    [{ name: "<i>A</i>" }, { name: "B" }]);
  assert.ok(!html.includes("<img src=x") && !html.includes("<i>A"));
  assert.ok(html.includes("Frage 1, B: keine Idee, 0 Punkte"));
});

test("Einordnung, Tiefe und „Keine Idee“", () => {
  const bands = [{ min: 0, tier: "a" }, { min: 151, tier: "b" }, { min: 251, tier: "c" }];
  assert.deepEqual([0, 150, 151, 700].map((score) => bandFor(bands, score).tier), ["a", "a", "b", "c"]);
  assert.equal(metres(325), "−3.250 m");
  assert.equal(metres(0), "0 m");
  assert.equal(look(null), look("gibt-es-nicht"));
  assert.ok(!tierImage(null).includes("<img"));
});
