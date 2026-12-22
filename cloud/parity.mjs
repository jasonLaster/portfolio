// Use an isolated Electron profile and freeze both clients at one capture.
// Never emit Playwright call logs, private selectors, DOM content or credentials.
import { chromium, _electron } from "playwright";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { isDeepStrictEqual } from "node:util";
import candidatePage from "./convex/page.js";

const home = join(homedir(),".portfolio-cloud");
const read = name => readFileSync(join(home,name),"utf8");
const site = read("site");
const candidate = process.argv.includes("--candidate");
const electronDir = process.env.PORTFOLIO_APP || join(homedir(),".onco-modal/portfolio-app");
const profile = mkdtempSync(join(home,"parity-"));
let browser, app, stage = "generation", checks = 0;
function check(value, label) {
  if (!value) throw new Error(label);
  checks++;
}
function same(a,b,label) { check(isDeepStrictEqual(a,b),label); }
function extract(root) {
  const clean = n => n.textContent.replace(/\s+/g," ").trim();
  const clone = root.cloneNode(true);
  clone.querySelectorAll("style,script,svg,.ago,.ago-pri,.wsh-btns,.gaxis,.toggle>label,button:not(.stream-heading button),input").forEach(n=>n.remove());
  const body = clone.cloneNode(true);
  body.querySelectorAll(".seg[title]").forEach(n=>n.replaceWith(n.title+" "));
  body.querySelectorAll(".gb.fin").forEach(n=>n.textContent="Finish line met");
  body.querySelectorAll(".co").forEach(n=>n.prepend(" · Cost: "));
  body.querySelectorAll("h3").forEach(n=>{ if (/^[137] days?$/.test(clean(n))) n.remove(); });
  return {
    text: clean(body),
    headings:[...clone.querySelectorAll("h1,h2,h3,h4")].filter(n=>!/^([137] days?)$/.test(clean(n))).map(clean),
    tables:[...clone.querySelectorAll("table")].map(t=>[...t.rows].map(r=>[...r.cells].map(c=>{
      const cell = c.cloneNode(true);
      cell.querySelectorAll(".seg").forEach(el=>el.replaceWith(el.title+" "));
      return clean(cell);
    }))),
    prose:[...clone.querySelectorAll("p,li")].map(clean),
    schedule:[...clone.querySelectorAll(".gantt .gr,.schedule-row")].map(n=>{
      n.querySelectorAll(".gb.fin").forEach(e=>e.textContent="Finish line met");
      n.querySelectorAll(".co").forEach(e=>e.prepend(" · Cost: "));
      return clean(n);
    })
  };
}
try {
  const data = JSON.parse(execFileSync("python3",["parity.py",...(candidate?["--candidate"]:[])],
    {maxBuffer:32*1024*1024,stdio:["ignore","pipe","pipe"]}));
  stage = "Electron";
  const main = readFileSync(join(electronDir,"main.js"),"utf8").replace(/^app.setAsDefaultProtocolClient.*$/m,"");
  writeFileSync(join(profile,"main.js"),main);
  const env = {...process.env};
  delete env.ELECTRON_RUN_AS_NODE;
  app = await _electron.launch({executablePath:join(electronDir,"node_modules/electron/dist/Electron.app/Contents/MacOS/Electron"),
    env,args:["--user-data-dir="+profile,join(profile,"main.js")],timeout:15000});
  const desktop = await app.firstWindow();
  desktop.setDefaultTimeout(7000);
  await desktop.route("**/*",async r=>{
    const name = new URL(r.request().url()).pathname.slice(1);
    if (Object.hasOwn(data.desktop,name)) return r.fulfill({contentType:"text/html; charset=utf-8",body:data.desktop[name]});
    return r.abort();
  });
  const expected = new Map();
  let quota, groups, logs = {}, windows;
  for (const name of Object.keys(data.desktop)) {
    stage = "desktop page " + (expected.size+1);
    await desktop.goto("http://127.0.0.1:"+(process.env.PORTFOLIO_PORT||8765)+"/"+name);
    const root = desktop.locator("main.mn");
    expected.set(name,await root.evaluate(extract));
    if (name === "portfolio.html") groups = await root.locator(".stream-heading button").allTextContents();
    if (name === "report.html") {
      quota = await root.locator("table").first().locator("tr:has(.risk)").evaluateAll(rows=>rows.map(r=>
        [r.cells[0].textContent,r.cells[1].textContent,[...r.querySelector(".risk").children].map(n=>n.textContent).join(" · ")]));
      windows = await root.locator(".toggle label").allTextContents();
    }
    if (name === "changelog.html") {
      await root.locator(".log-entry").evaluateAll(rows=>rows.forEach(r=>r.open=true));
      await desktop.waitForFunction(()=>[...document.querySelectorAll(".log-entry")].every(r=>r.open));
      for (const view of ["actions","updates","all"]) {
        await root.locator('[data-view="'+view+'"]').click();
        logs[view] = await root.locator(".log-entry:not([hidden])").evaluateAll(rows=>rows.map(r=>
          [r.querySelector(".log-title").textContent,r.querySelector(".dim").textContent,r.querySelector("time").textContent,r.dataset.label]));
      }
      same(logs.all.length,data.actionCount,"action count");
    }
  }
  await app.close(); app=null;
  browser = await chromium.launch({channel:"chrome"});
  for (const width of [320,390,1280]) {
    stage = "unlock";
    const page = await browser.newPage({viewport:{width,height:844}});
    page.setDefaultTimeout(7000);
    if (candidate) {
      await page.route(site+"/",r=>r.fulfill({body:candidatePage.html,contentType:"text/html; charset=utf-8"}));
      await page.route(site+"/app.js",r=>r.fulfill({body:candidatePage.js,contentType:"application/javascript"}));
    }
    await page.route(site+"/snapshot",r=>r.fulfill({json:data.packet}));
    await page.goto(site);
    await page.fill("input",read("owner"));
    await page.click("form button");
    await page.waitForSelector("main summary");
    const fit = async () => check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"overflow");
    const tab = name=>page.getByRole("button",{name,exact:true}).click();
    const compare = async (d,name)=>{
      await d.locator(":scope > summary").click();
      const section = d.locator(":scope > section");
      const actual = await section.evaluate(extract);
      for (const field of Object.keys(actual)) same(actual[field],expected.get(name)[field],field);
      await fit();
    };
    stage = "overview";
    const titles = await page.locator("main > h2").allTextContents();
    same(titles,groups.map(t=>t.trim().replace(/\s+/g," · ")),"groups");
    const cards=page.locator("main > details");
    same(await cards.count(),data.view.workstreams.length,"streams");
    for (let i=0;i<await cards.count();i++) {
      stage = "stream "+(i+1);
      const d = cards.nth(i), ws = await d.getAttribute("data-id");
      const w = data.view.workstreams.find(x=>x.ws===ws);
      const heading = await d.evaluate(n=>{while(n && n.tagName!=="H2") n=n.previousElementSibling;return n?.textContent.split(" · ")[0];});
      same(heading,w.group,"status group");
      same(await d.locator("summary b").first().textContent(),w.label,"title");
      const status = await d.locator("summary small").first().textContent();
      check(status.includes(w.running+" running · "+w.open_threads+" open") && status.includes("Batch pending")===w.batch_pending,"activity");
      check(status.includes(w.total==null?"No manager report":w.done+"/"+w.total+" milestones"),"progress");
      if (w.policy && w.policy!==w.group) check(status.includes(w.policy),"policy");
      await compare(d,"ws-"+ws+".html");
      same(await d.locator(":scope > p").allTextContents(),data.view.milestones.filter(m=>m.ws===ws).map(m=>m.status+" · "+m.name),"milestones");
    }
    await tab("Reports");
    for (const name of ["report.html","portfolio.html","schedule.html"]) {
      stage = name;
      const d=page.locator('main > details[data-id="'+name+'"]');
      await compare(d,name);
      if (name==="report.html") same(await d.locator("section h3").filter({hasText:/^[137] days?$/}).allTextContents(),windows,"windows");
    }
    stage="quota";
    await tab("Quota");
    same(await page.locator("article").count(),quota.length,"provider count");
    check(quota.length>0,"no providers");
    for (const [name,left,risk] of quota) {
      const a = page.locator("article").filter({has:page.getByText(name,{exact:true})});
      const percent = parseFloat(await a.locator("em").textContent());
      check(Math.abs(percent-parseFloat(left))<=0.5,"weekly remaining");
      same(await a.locator("p").textContent(),risk,"risk");
    }
    const samples = Object.values(data.quota).filter(q=>q && typeof q==="object");
    same((await page.locator("article progress").evaluateAll(ns=>ns.map(n=>n.value))).sort(),samples.map(q=>q.remaining).sort(),"quota samples");
    await fit();
    await tab("Changes");
    for (const [view,rows] of Object.entries(logs)) {
      stage="log "+view;
      if (view!=="actions") await page.getByLabel("Activity").selectOption(view);
      const entries = await page.locator("article").evaluateAll(as=>as.map(a=>[a.querySelector("p").textContent,a.querySelector("small").textContent,a.querySelector("time").textContent]));
      same(entries.length,rows.length,"count");
      rows.forEach(([text,meta,time,label],i)=>{
        same(entries[i].slice(0,2),[text,meta],"entry");
        check(entries[i][2].endsWith(time+" · "+label),"time or classification");
      });
      await fit();
    }
    await page.click("#lock"); await page.waitForSelector("form");
    same(await page.locator("main *").count(),0,"lock");
    await page.close();
    console.log(width,"px",expected.size,"pages",quota.length,"providers",logs.all.length,"actions",checks,"cumulative checks");
  }
  console.log(candidate?"candidate":"verified live packet",data.view.ts, data.packet.version.slice(0,12));
} catch (e) {
  console.error("Parity failed at",stage,e.message.match(/^[a-z ]{1,32}$/)?.[0] || e.name);
  process.exitCode=1;
} finally {
  await browser?.close(); await app?.close();
  rmSync(profile,{recursive:true,force:true});
}
