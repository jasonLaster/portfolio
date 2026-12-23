#!/usr/bin/env python3
"""compare.py <round-dir>: build <round-dir>/site/index.html, a side-by-side page of every version.

Reads <round-dir>/rec/scores.json:
{"title","search","asof","lead","note","criteria":[["name",max],...],
 "designers":{"key":{"name","v1":[..],"v2":[..],"f1","f2","kept"}},
 "extra":[["Label","file.html"],...], "sections":[["Heading",["sentence",...]],...]}
Copies recommendation.html, <key>/v1.html, <key>/v2.html and the extras. Text fields are trusted HTML.
Fails if a copied page holds a private string (home paths, e-mail, tokens, thread ids).
"""
import json, pathlib, re, shutil, sys
R = pathlib.Path(sys.argv[1]).resolve(); S = R / "site"; S.mkdir(exist_ok=True)
C = json.loads((R / "rec/scores.json").read_text()); D = C["designers"]; crit = C["criteria"]
app = pathlib.Path.home() / ".onco-modal/pace-governor"
css = "".join((app / n).read_text() for n in ("frame.css", "report.css"))
frames = [("Recommended", "recommendation.html")]; shutil.copy(R / "recommendation.html", S)
for v in ("v2", "v1"):
    for k, d in D.items():
        if len(d[v]) != len(crit) or any(x > m for x, (_, m) in zip(d[v], crit)): sys.exit(f"bad scores: {k} {v}")
        shutil.copy(R / k / f"{v}.html", S / f"{k}-{v}.html"); frames.append((f"{d['name']} {v[1]}", f"{k}-{v}.html"))
for label, f in C.get("extra", []): shutil.copy(R / f, S); frames.append((label, f))
cols = [(k, v) for k in D for v in ("v1", "v2")]
rows = "".join(f"<tr><td>{n}</td><td>{m}</td>" + "".join(f"<td>{D[k][v][i]}</td>" for k, v in cols) + "</tr>" for i, (n, m) in enumerate(crit))
rows += f"<tr><td><b>Total</b></td><td>{sum(m for _, m in crit)}</td>" + "".join(f"<td><b>{sum(D[k][v])}</b></td>" for k, v in cols) + "</tr>"
fb = "".join(f"<div><h3>{d['name']} <span class='m'>{sum(d['v1'])}, then {sum(d['v2'])}</span></h3>" + "".join(f"<p class='s'><b>{t}</b> {d[x]}</p>" for t, x in (("First version.", "f1"), ("Second version.", "f2"), ("Kept.", "kept"))) + "</div>" for d in D.values())
more = "".join(f"<section><h2>{h}</h2><ul class='risks'>" + "".join(f"<li>{x}</li>" for x in xs) + "</ul></section>" for h, xs in C.get("sections", []))
html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{C['title']}</title><meta name="claude:search" content="{C['search']}"><meta name="viewport" content="width=device-width,initial-scale=1"><style>{css}
main.v2{{margin:0}}main.v2 .page{{max-width:1240px;margin:auto}}.page>*{{min-width:0}}main.v2 .head{{position:static;flex-wrap:wrap}}a{{color:var(--live-ink)}}
.tabs{{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0}}.tabs button{{font:inherit;font-size:13px;padding:6px 10px;border:1px solid var(--line);border-radius:6px;background:none;color:var(--ink2);cursor:pointer}}.tabs button[aria-pressed=true]{{background:var(--ink);color:var(--bg)}}
.fr{{border:1px solid var(--line);border-radius:6px;overflow:hidden;height:min(78vh,900px)}}.fr iframe{{border:0;display:block;transform-origin:0 0}}.phone .fr{{max-width:392px}}
.fb{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:28px}}.fb p{{margin-top:6px}}.wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{padding:7px 10px 7px 0;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}}main.v2 .wrap th,main.v2 .wrap td{{padding:7px 10px 7px 0;text-align:right}}main.v2 .wrap th:first-child,main.v2 .wrap td:first-child{{text-align:left;white-space:normal;min-width:120px}}</style></head><body><main class="v2"><header class="head"><h1>{C['title']}</h1><span class="m asof">{C['asof']}</span></header><div class="page">
<div><p class="lead">{C['lead']}</p><p class="s">{C['note']}</p></div>
<section><h2>Side by side</h2><div class="tabs">{''.join(f'<button data-f="{f}" aria-pressed="false">{n}</button>' for n, f in frames)}</div><div class="tabs"><button data-w aria-pressed="false">Phone width</button><a id="open" class="s" style="align-self:center">Open full size</a></div><div class="fr"><iframe title="Selected version"></iframe></div></section>
<section><h2>Scores</h2><div class="wrap"><table><tr><th>What counts</th><th>Points</th>{''.join(f"<th>{D[k]['name']} {v[1]}</th>" for k, v in cols)}</tr>{rows}</table></div></section>
<section><h2>Feedback</h2><div class="fb">{fb}</div></section>{more}</div></main>
<script>let f="recommendation.html",ph=innerWidth<700;const b=document.querySelector(".fr"),i=b.firstChild;
function fit(){{const w=ph?390:1100,k=Math.min(1,b.clientWidth/w);i.style.width=w+"px";i.style.height=b.clientHeight/k+"px";i.style.transform=`scale(${{k}})`}}
function draw(){{document.body.classList.toggle("phone",ph);if(i.getAttribute("src")!==f)i.src=f;document.getElementById("open").href=f;document.querySelectorAll("[data-f]").forEach(x=>x.setAttribute("aria-pressed",x.dataset.f===f));document.querySelector("[data-w]").setAttribute("aria-pressed",ph);fit()}}
addEventListener("click",e=>{{const x=e.target.closest("button");if(!x)return;if(x.dataset.f)f=x.dataset.f;else ph=!ph;draw()}});addEventListener("resize",fit);draw()</script></body></html>"""
(S / "index.html").write_text(html)
bad = re.compile(r"/Users/|/home/\w|[\w.+-]+@[\w-]+\.\w{2,}|\bsk-\w{8}|thread:|mcp:launch|t3-thread|127\.0\.0\.1|localhost")
hits = [(p.name, m.group()) for p in S.glob("*.html") for m in bad.finditer(p.read_text())]
if hits: sys.exit(f"private strings: {hits[:10]}")
print(*sorted(p.name for p in S.iterdir()))
