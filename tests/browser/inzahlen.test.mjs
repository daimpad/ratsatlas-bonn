// Browser-Prüfung der Seite „Ratsgeschehen in Zahlen“ (in-zahlen/, 16.12.2026): Karten „Für Fachleute“ breit offen,
// auf dem Telefon eingeklappt, Sprung per Anker öffnet eine Karte, CSV mit Kopf, keine Verstöße gegen die CSP;
// Barrierefreiheit (axe, WCAG 2.1 A und AA) bei 1440 und 390 px.
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { chromium } from "playwright";

const SITE = process.env.SITE || "http://localhost:8765/";
const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
let browser;
before(async () => { browser = await chromium.launch(); });
after(async () => { await browser?.close(); });

async function axe(page) {
  if (!(await page.evaluate(() => "axe" in window))) await page.addScriptTag({ content: AXE });
  return page.evaluate(async () => (await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa"] }))
    .violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html.slice(0, 100)).join(" | ")}`));
}

const offen = (page) => page.evaluate(() => [...document.querySelectorAll("details.iz-fach-karte")].map((d) => d.open));

test("in-zahlen/ breit: Kacheln, Karten offen, CSV, ohne Verstöße gegen die CSP", async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const fehler = [];
  page.on("pageerror", (e) => fehler.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") fehler.push(m.text()); });
  await page.goto(SITE + "in-zahlen/", { waitUntil: "networkidle" });
  assert.equal(await page.locator("h1").textContent(), "Ratsgeschehen in Zahlen");
  assert.equal(await page.locator(".iz-kpi").count(), 3);
  const karten = await offen(page);
  assert.ok(karten.length >= 6, `Karten für Fachleute: ${karten.length}`);
  assert.ok(karten.every(Boolean), "breit sind alle Karten offen");
  const csv = await page.request.get(SITE + "in-zahlen/daten/alle.csv");
  assert.equal(csv.status(), 200);
  const text = await csv.text();
  assert.match(text, /^# Ratsatlas Bonn: /);
  assert.match(text, /\nkennzahl,kategorie,merkmal,wert,von,bis\n/);
  assert.deepEqual(fehler, []);
  await page.close();
});

test("in-zahlen/ ohne Verstöße bei 1440 und 390 px; auf dem Telefon eingeklappt, Anker öffnet", async () => {
  for (const width of [1440, 390]) {
    const page = await browser.newPage({ viewport: { width, height: 900 }, bypassCSP: true });
    await page.goto(SITE + "in-zahlen/", { waitUntil: "networkidle" });
    assert.deepEqual(await axe(page), [], `axe bei ${width} px`);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth), false, `kein Querscrollen bei ${width} px`);
    if (width === 390) {
      assert.ok((await offen(page)).every((o) => !o), "auf dem Telefon eingeklappt");
      await page.locator("#monate-t > summary").click();
      assert.equal(await page.evaluate(() => document.getElementById("monate-t").open), true);
      await page.locator('.iz-kpi a[href="#entscheidungen-t"]').click();
      await page.waitForFunction(() => document.getElementById("entscheidungen-t").open);
      assert.deepEqual(await axe(page), [], "axe mit geöffneten Karten");
    }
    await page.close();
  }
});
