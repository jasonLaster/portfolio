// Only synthetic packets from test_recovery.py. Intercept every browser request.
import { chromium } from "playwright";
import assert from "node:assert/strict";
import page from "./convex/page.js";
import { readFileSync } from "node:fs";

const packets = JSON.parse(readFileSync(0, "utf8"));
const browser = await chromium.launch({ channel: "chrome" });
async function inspect(packet) {
  const tab = await browser.newPage({ viewport: { width: 390, height: 844 }, serviceWorkers: "block" });
  tab.setDefaultTimeout(5000);
  await tab.route("**/*", (route) => {
    const request = route.request();
    if (request.method() !== "GET") return route.abort();
    switch (request.url()) {
      case "https://fixture.invalid/":
        return route.fulfill({ body: page.html, contentType: "text/html; charset=utf-8" });
      case "https://fixture.invalid/app.js":
        return route.fulfill({ body: page.js, contentType: "application/javascript" });
      case "https://fixture.invalid/snapshot":
        return route.fulfill({ json: packet });
      default:
        return route.abort();
    }
  });
  await tab.goto("https://fixture.invalid/");
  await tab.fill("input", "synthetic-recovery-fixture");
  await tab.click("form button");
  const main = tab.locator("main");
  await main.locator("summary").first().waitFor();
  const views = [await main.innerText()];
  const expand = async (count) => {
    await main.locator(":scope > details").evaluateAll((nodes) => nodes.forEach((n) => (n.open = true)));
    await tab.waitForFunction(
      (n) => document.querySelectorAll("main > details > section").length === n,
      count,
    );
    views.push(await main.innerText());
  };
  await expand(16);
  assert.equal(await main.locator("details > p").count(), 128);
  assert.ok(views[1].includes("Corrected report demo15"));
  assert.ok(!views[1].includes("retired"));
  const go = (name) => tab.getByRole("button", { name, exact: true }).click();
  await go("Reports");
  await expand(3);
  for (const name of ["report", "portfolio", "schedule"])
    assert.ok(views[2].includes("Verified " + name));
  await go("Quota");
  assert.equal(await main.locator("progress").count(), 1);
  views.push(await main.innerText());
  await go("Changes");
  await tab.getByLabel("Activity").selectOption("all");
  assert.equal(await main.locator("article").count(), 400);
  views.push(await main.innerText());
  await tab.close();
  return views;
}
try {
  const original = await inspect(packets[0]),
    recovered = await inspect(packets[1]);
  assert.ok(JSON.stringify(original) === JSON.stringify(recovered), "Reader output changed");
} finally {
  await browser.close();
}
