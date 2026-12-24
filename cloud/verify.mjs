import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
const { chromium } = createRequire(import.meta.url)("playwright");
// Avoid Playwright call logs containing credentials or private selector content.
process.on("uncaughtException", () => { console.error("Reader check failed"); process.exit(1); });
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
    await page.fill("input","invalid");
    await page.click("form button");
    await page.waitForSelector("#notice:has-text('Unable to unlock')");
    assert.equal(await page.locator("main *").count(),0);
    await page.fill("input",secret);
    await page.click("form button");
    await page.waitForSelector("main .ws li a");
    const count = await page.locator("main .ws li a").count();
    assert.equal(count,JSON.parse(read("receipt.json")).streams);
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"Overview overflow");
    await page.locator("main .ws li a").first().click();
    await page.waitForSelector(".backbar:not([hidden])");
    await page.waitForSelector("main .head h1");
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"Workstream overflow");
    await page.click("#back");
    await page.waitForSelector("main .ws li a");
    for (const [name,selector] of [["Schedule",".head h1"],["Quota",".q"],["Changes",".filters"],["Design","[data-tok]"],["Overview",".ws"]]) {
      await page.getByRole("button",{name,exact:true}).click();
      await page.waitForSelector("main "+selector);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),name+" overflow");
    }
    if (width===390 && process.argv.includes("--refresh")) {
      const current = await page.locator("main").getAttribute("data-generation");
      assert.ok(current);
      const next = await page.waitForResponse(async r => r.url()===site+"/snapshot" &&
        r.status()===200 && (await r.json()).version!==current,{timeout:150000});
      const {version} = await next.json();
      await page.waitForFunction(v=>document.querySelector("main").dataset.generation===v,version);
      for (let i=0;i<15 && JSON.parse(read("receipt.json")).version!==version;i++)
        await new Promise(resolve=>setTimeout(resolve,500));
      assert.equal(JSON.parse(read("receipt.json")).version,version);
      assert.ok(await page.locator("main .ws li a").count()>0);
      console.log("New generation rendered and verified");
    }
    await page.click("#lock");
    await page.waitForSelector("form");
    assert.equal(await page.locator("main *").count(),0);
    console.log(width,count,"streams, views and lock OK");
    await page.close();
  }
} finally { await browser.close(); }
