// Fresh browser profile. Only the ephemeral loopback site can receive requests.
import { chromium } from "playwright";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";

const { site, owner, version, entries } = JSON.parse(readFileSync(0, "utf8"));
assert.match(site, /^http:\/\/127\.0\.0\.1:\d+$/);
const browser = await chromium.launch({ channel: "chrome", args: ["--disable-background-networking"] });
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, serviceWorkers: "block" });
  page.setDefaultTimeout(6000);
  await page.route("**/*", (route) => {
    const req = route.request();
    return req.method() === "GET" && new URL(req.url()).origin === site
      ? route.continue()
      : route.abort();
  });
  await page.goto(site);
  await page.fill("input", owner);
  await page.click("form button");
  await page.locator("main summary").first().waitFor();
  assert.equal(await page.locator("main").getAttribute("data-generation"), version);
  assert.equal(await page.locator("main > details").count(), 16);
  await page.locator("main summary").first().click();
  await page.waitForSelector("main section");
  assert.equal(await page.locator("main details > p").count(), 8);
  await page.getByRole("button", { name: "Quota" }).click();
  assert.equal(await page.locator("progress").count(), 1);
  await page.getByRole("button", { name: "Reports" }).click();
  assert.equal(await page.locator("main details").count(), 3);
  await page.getByRole("button", { name: "Changes" }).click();
  await page.getByLabel("Activity").selectOption("all");
  assert.equal(await page.locator("main article").count(), entries);
  if (entries === 401) assert.match(await page.locator("main article").first().innerText(), /Direct <example>/);
  await page.click("#lock");
  await page.waitForSelector("form");
  assert.equal(await page.locator("main *").count(), 0);
} finally {
  await browser.close();
}
