import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [witness, research, captures] = process.argv.slice(2);
const browserModule = process.env.EQUITY_PLAYWRIGHT;
assert.ok(witness && research && captures && browserModule && process.env.CHROME_PATH,
  "Usage: set EQUITY_PLAYWRIGHT and CHROME_PATH, then node tools/browser.mjs DEMO RESEARCH CAPTURES");
const { chromium } = await import(pathToFileURL(path.resolve(browserModule)).href);
const browser = await chromium.launch({
  executablePath: process.env.CHROME_PATH,
  headless: true,
  args: ["--disable-background-networking"],
});
await fs.mkdir(captures, { recursive: true });
const checks = [];
const started = performance.now();
const errors = [];
const visited = [];
const page = await browser.newPage({ viewport: { width: 1365, height: 1024 } });
page.on("pageerror", (error) => errors.push(error.message));
page.on("request", (request) => visited.push(request.url()));

async function open(directory) {
  await page.goto(pathToFileURL(path.resolve(directory, "report.html")).href);
  await page.getByRole("heading", { name: "Portfolio replay" }).waitFor();
}

try {
  await open(witness);
  assert.equal(await page.locator("#origin").textContent(), "Synthetic fixture");
  assert.match(await page.locator("#summary").textContent(), /\$8,080\.73/);
  checks.push("demo has engine-backed ending equity");
  await page.getByRole("slider", { name: "Replay position" }).focus();
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowRight");
  assert.equal(await page.locator("#session").inputValue(), "2024-11-26");
  assert.match(await page.locator("#positions").innerText(), /EF-101/);
  checks.push("slider keyboard navigation and engine-backed positions");
  await page.locator("#session").fill("2024-11-28");
  await page.locator("#session").dispatchEvent("change");
  assert.equal(await page.locator("#session").inputValue(), "2024-11-26");
  assert.match(await page.locator("#schedule").textContent(), /No session/);
  await page.locator("#session").fill("2024-11-29");
  await page.locator("#session").dispatchEvent("change");
  assert.match(await page.locator("#schedule").textContent(), /Early close/);
  checks.push("holiday rejected and subsequent half-day accepted");
  await page.getByRole("button", { name: "Orders & events" }).click();
  await page.locator("#scope").selectOption("all");
  await page.locator("#event-type").selectOption("cancel");
  await page.locator("#query").fill("exit-stale");
  assert.match(await page.locator("#journal").innerText(), /requested/);
  await page.screenshot({ path: path.join(captures, "lifecycle-journal.png"), fullPage: true });
  await page.locator("#query").fill("unknown");
  assert.match(await page.locator("#journal").textContent(), /No matching events/);
  await page.locator("#query").clear();
  assert.equal(await page.locator("#event-count").textContent(), "3 events");
  checks.push("user cancellation, event filtering and empty state");
  await page.reload();
  assert.equal(await page.locator("#session").inputValue(), "2024-12-09");
  assert.match(await page.locator("#summary").textContent(), /\$8,080\.73/);
  checks.push("reload restores final verified session");
  await open(research);
  await page.screenshot({ path: path.join(captures, "portfolio-overview.png"), fullPage: true });
  await page.getByRole("button", { name: "1Y", exact: true }).click();
  assert.equal(await page.getByRole("button", { name: "1Y", exact: true }).getAttribute("aria-pressed"), "true");
  await page.locator("canvas").click({ position: { x: 350, y: 40 } });
  assert.notEqual(await page.locator("#session").inputValue(),
    await page.locator("#session").getAttribute("max"));
  checks.push("multi-year navigation and chart selection");
  await page.getByRole("button", { name: "Research", exact: true }).click();
  assert.match(await page.locator("#modes").innerText(), /Learned ensemble/);
  assert.match(await page.locator("#modes").innerText(), /Double costs/);
  assert.match(await page.locator("#windows").innerText(), /Risk passive/);
  assert.ok(await page.locator("#forecasts tbody tr").count() > 0);
  await page.screenshot({ path: path.join(captures, "research-comparisons.png"), fullPage: true });
  checks.push("research comparisons and dated forecast data");
  await page.getByRole("button", { name: "Orders & events" }).click();
  await page.locator("#scope").selectOption("all");
  await page.getByRole("button", { name: "Next page" }).click();
  assert.match(await page.locator("#page-number").innerText(), /^Page 2 /);
  checks.push("large journal pagination");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Overview" }).click();
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
  assert.ok(await page.locator("canvas").evaluate((canvas) => canvas.width > 0));
  await page.screenshot({ path: path.join(captures, "portfolio-mobile.png"), fullPage: true });
  checks.push("390px responsive layout without page overflow");
  assert.deepEqual(errors, []);
  assert.ok(visited.every((url) => url.startsWith("file:")));
  checks.push("offline assets and no browser runtime errors");
  const observed = { status: "passed", checks, browser: browser.version(), platform: process.platform,
    wall_seconds: Math.round(performance.now() - started) / 1000, requested_assets: visited };
  await fs.writeFile(path.join(captures, "browser.json"), JSON.stringify(observed, null, 2) + "\n");
  console.log(JSON.stringify(observed));
} finally {
  await browser.close();
}
