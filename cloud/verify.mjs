import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
const { chromium } = createRequire(import.meta.url)("playwright");
const read = name => readFileSync(homedir()+"/.portfolio-cloud/"+name,"utf8");
const site = read("site"), secret = read("owner");
const token = createHash("sha256").update("read:"+secret).digest("hex");
for (const [method,auth] of [["GET",""],["POST",""],["GET","0".repeat(64)],["POST",token],["GET",read("writer")]]) {
  assert.equal((await fetch(site+"/snapshot",{method,headers:{Authorization:"Bearer "+auth}})).status,401);
}
const browser = await chromium.launch({channel:"chrome"});
try {
  for (const width of [320,390,1280]) {
    const page = await browser.newPage({viewport:{width,height:844}});
    page.setDefaultTimeout(8000);
    page.on("pageerror", e => console.error(e.name));
    await page.goto(site);
    assert.equal(await page.locator("main").isVisible(),false);
    await page.fill("input",secret);
    await page.click("form button");
    await page.waitForSelector("main summary");
    const count = await page.locator("main summary").count();
    assert.equal(count,JSON.parse(read("receipt.json")).streams);
    await page.locator("main summary").first().click();
    await page.waitForSelector("section");
    for (const [name,selector] of [["Quota","progress"],["Reports","details"],["Changes","article"],["Overview","summary"]]) {
      await page.getByRole("button",{name,exact:true}).click();
      await page.waitForSelector("main "+selector);
      if (name === "Reports") {
        await page.locator("summary").first().click();
        await page.waitForSelector("section table");
      }
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),name+" overflow");
    }
    await page.click("#lock");
    await page.waitForSelector("form");
    console.log(width,count,"streams, views and lock OK");
    await page.close();
  }
} finally { await browser.close(); }
