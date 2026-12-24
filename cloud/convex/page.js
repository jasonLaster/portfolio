// Public shell only. Keep credentials and decrypted data in this tab's memory.
const html = `<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Portfolio</title>
<style>
:root{color-scheme:light;
--bg:#fafafa;--side:#f4f4f3;--raise:#ffffff;--ink:#17191b;--ink2:#4c5157;--ink3:#686d74;--line:#e4e4e2;--track:#e6e6e4;--hover:#ececea;
--live:#5e6ad2;--live-ink:#4a55b8;--live-wash:#eef0fb;--warn:#8a5a22;--over:#9c3535;
--font:Inter,-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",sans-serif;
--t-title:20px;--t-lead:17px;--t-body:14px;--t-small:13px;--t-meta:12px;--t-min:11px;
--s1:4px;--s2:8px;--s3:12px;--s4:16px;--s5:24px;--s6:40px;--r:6px;--r-bar:3px}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;
--bg:#121417;--side:#0e1013;--raise:#1a1d22;--ink:#eceef1;--ink2:#b4bac3;--ink3:#8f96a1;--line:#282c33;--track:#2a2f37;--hover:#1e2228;
--live:#7c85ec;--live-ink:#a3aaf5;--live-wash:#1d2036;--warn:#e5b378;--over:#e88585}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:400 var(--t-body)/1.5 var(--font);font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased;overflow-wrap:anywhere}
a{color:inherit;text-decoration:none}h1,h2,h3,h4,p,ul,ol{margin:0;padding:0}ul,ol{list-style:none}b,strong{font-weight:600}
:focus-visible{outline:2px solid var(--live);outline-offset:2px;border-radius:3px}
.topbar{position:sticky;top:0;z-index:6;background:var(--side);border-bottom:1px solid var(--line);display:flex;align-items:center;gap:10px;padding:10px 20px;min-height:48px}
.brand{display:flex;align-items:center;gap:8px;font-weight:600;font-size:var(--t-body);color:var(--ink)}
.brand svg{width:20px;height:20px;flex:none}
#menu-btn{display:none;font:inherit;font-size:var(--t-small);color:var(--ink2);background:none;border:1px solid var(--line);padding:4px 10px;border-radius:var(--r);cursor:pointer;white-space:nowrap}
#menu-btn:hover{background:var(--hover);color:var(--ink)}
#notice{font-size:var(--t-meta);color:var(--ink3);margin-left:auto;text-align:right;white-space:nowrap}
#lock{font:inherit;font-size:var(--t-small);color:var(--ink2);background:none;border:1px solid var(--line);padding:4px 10px;border-radius:var(--r);cursor:pointer;white-space:nowrap}
#lock:hover{background:var(--hover);color:var(--ink)}
nav.sb{position:fixed;inset:0 auto 0 0;width:256px;background:var(--side);border-right:1px solid var(--line);display:flex;flex-direction:column;padding:14px 10px;overflow-y:auto;z-index:12}
nav.sb .brand{padding:2px 8px 14px;cursor:pointer}
nav.sb .brand svg{width:22px;height:22px}
nav.sb .nav a,nav.sb summary{display:flex;align-items:center;gap:8px;min-height:30px;padding:4px 8px;border-radius:var(--r);font-size:var(--t-small);color:var(--ink2);flex:none}
nav.sb .nav a:hover,nav.sb summary:hover{background:var(--hover);color:var(--ink)}
nav.sb .nav a[aria-current="page"]{background:var(--hover);color:var(--ink);font-weight:600}
nav.sb .g{width:12px;height:12px;flex:none}
nav.sb .t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
nav.sb .n{color:var(--ink3);font-size:var(--t-min);width:16px;text-align:right;flex:none}
nav.sb h6{margin:18px 8px 4px;font-size:var(--t-min);font-weight:500;color:var(--ink3)}
nav.sb details{margin-top:8px}nav.sb summary{cursor:pointer;color:var(--ink3);list-style:none}nav.sb summary::-webkit-details-marker{display:none}
nav.sb summary::before{content:"";width:5px;height:5px;border-right:1.5px solid;border-bottom:1.5px solid;transform:rotate(-45deg);flex:none;margin:0 4px 0 2px}
nav.sb details[open]>summary::before{transform:rotate(45deg)}
nav.sb summary .n{margin-left:auto}
nav.sb .grow{flex:1;min-height:12px}
nav.sb .foot{padding:10px 8px 0;line-height:1.8;font-size:var(--t-min);color:var(--ink3)}
#sb-backdrop{display:none;position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:11}
@media(min-width:821px){.topbar,nav.tabs,.backbar{display:none!important}#reader{padding-left:256px}main.v2{max-width:none;margin:0}}
@media(max-width:820px){#menu-btn{display:inline-flex;align-items:center;gap:5px}nav.sb{transform:translateX(-100%);transition:transform .18s ease}body.nav-open nav.sb{transform:translateX(0)}body.nav-open #sb-backdrop{display:block}}
form{max-width:360px;margin:14vh auto;padding:0 20px}
form h2{font-size:var(--t-lead);font-weight:600;margin-bottom:6px}
form p{font-size:var(--t-small);color:var(--ink3);margin-bottom:16px}
form label{display:block;font-size:var(--t-small);color:var(--ink2)}
form input{display:block;width:100%;margin:6px 0 14px;padding:10px 12px;border:1px solid var(--line);border-radius:var(--r);background:var(--raise);color:var(--ink);font:inherit}
form button{width:100%;padding:10px 14px;border:0;border-radius:var(--r);background:var(--live);color:#fff;font:600 var(--t-body)/1.3 var(--font);cursor:pointer}
@media(prefers-color-scheme:dark){form button{color:#121417}}
nav.tabs{display:flex;gap:4px;padding:8px 20px;background:var(--side);border-bottom:1px solid var(--line)}
nav.tabs button{font:inherit;font-size:var(--t-small);color:var(--ink2);background:none;border:0;padding:6px 12px;border-radius:var(--r);cursor:pointer}
nav.tabs button:hover{background:var(--hover);color:var(--ink)}
nav.tabs button[aria-current="page"]{background:var(--hover);color:var(--ink);font-weight:600}
.backbar{display:flex;align-items:center;justify-content:space-between;padding:8px 20px;border-bottom:1px solid var(--line);background:var(--bg)}
.backbar button{font:inherit;font-size:var(--t-small);color:var(--live-ink);background:none;border:0;padding:2px 0;cursor:pointer}
main.v2{max-width:1000px;margin:0 auto}
main.v2 a:hover{color:var(--live-ink)}main.v2 a.act{color:var(--live-ink)}
main.v2 .m{color:var(--ink3);font-size:var(--t-meta)}main.v2 .s{color:var(--ink2);font-size:var(--t-small)}main.v2 .nw{white-space:nowrap}
main.v2 .g{width:12px;height:12px;flex:none}
main.v2 .head{background:var(--bg);border-bottom:1px solid var(--line);min-height:52px;display:flex;align-items:center;flex-wrap:wrap;gap:4px 12px;padding:10px 24px}
main.v2 .head h1{font-size:var(--t-title);font-weight:600;letter-spacing:-.02em;line-height:1.25}
main.v2 .head .st{display:inline-flex;align-items:center;gap:6px;font-size:var(--t-small);color:var(--ink2);white-space:nowrap}
main.v2 .head .asof{margin-left:auto;text-align:right}
main.v2 .risk{color:var(--warn);font-weight:600}main.v2 .off{color:var(--over);font-weight:600}
main.v2 .page{padding:20px 24px 64px;display:grid;gap:28px}main.v2 .page>*{min-width:0}
main.v2 .lead{font-size:var(--t-lead);line-height:1.45;letter-spacing:-.01em;max-width:62ch;text-wrap:pretty}
main.v2 .lead+p{margin-top:6px;max-width:72ch}
main.v2 section>h2{font-size:var(--t-body);font-weight:600;display:flex;align-items:baseline;gap:8px;padding-bottom:8px;border-bottom:1px solid var(--line)}
main.v2 section>h2 .m{margin-left:auto;font-weight:400;text-align:right}
main.v2 .two{display:grid;grid-template-columns:1fr 1fr;gap:28px 36px;align-items:start}main.v2 .two>*{min-width:0}
main.v2 h3{font-size:var(--t-small);font-weight:600;display:flex;gap:8px;align-items:baseline;margin-top:20px}main.v2 h3 .m{margin-left:auto;font-weight:400;text-align:right}
main.v2 .ask-list li{border-left:3px solid var(--live);background:var(--raise);padding:10px 14px;margin-top:8px;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);gap:2px 20px;align-items:baseline}
main.v2 .ask-list li.wide b{grid-column:1/-1}main.v2 .ask-list .m{grid-column:1;grid-row:2}
main.v2 .count{color:var(--ink3);font-weight:400}main.v2 .none{color:var(--ink3);padding-top:10px}
main.v2 .rows>li{display:grid;gap:2px 12px;padding:9px 0;border-bottom:1px solid var(--line);align-items:baseline}
main.v2 .chg>li{grid-template-columns:64px 76px 1fr auto}main.v2 .chg.nows>li{grid-template-columns:64px 76px 1fr}
main.v2 .chg .v{font-weight:600;font-size:var(--t-small)}main.v2 .chg .x{min-width:0;overflow-wrap:anywhere}main.v2 .chg .w{justify-self:end;text-align:right;max-width:190px}
main.v2 .day{font-size:var(--t-meta);font-weight:600;color:var(--ink2);padding:14px 0 4px}
main.v2 .ws>li{grid-template-columns:18px 14px minmax(140px,214px) 1fr 132px}
main.v2 .ws>li>.g{align-self:center}main.v2 .ws>li>a{font-weight:600}main.v2 .ws>li>.n{color:var(--ink3);font-size:var(--t-meta);text-align:right}
main.v2 .ms>li{grid-template-columns:16px 1fr auto;padding:6px 0}main.v2 .ms .g{align-self:center}
main.v2 .bar{display:flex;gap:2px;height:10px;margin-top:10px}main.v2 .bar i{display:block;background:var(--track);min-width:2px}
main.v2 .bar i:first-child{border-radius:var(--r-bar) 0 0 var(--r-bar)}main.v2 .bar i:last-child{border-radius:0 var(--r-bar) var(--r-bar) 0}
main.v2 .bar .done,main.v2 .sw.done{background:var(--ink)}main.v2 .bar .live,main.v2 .sw.live{background:var(--live)}
main.v2 .bar .est,main.v2 .sw.est{background:none;border:1.5px dotted var(--ink3)}main.v2 .bar.thin{height:6px;margin-top:6px}
main.v2 .key{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:10px;margin-top:10px}
main.v2 .key b{display:block;font-size:var(--t-lead);line-height:1.2}
main.v2 .sw{display:inline-block;width:9px;height:9px;border-radius:2px;background:var(--track);margin-right:5px}
main.v2 .sw.mark{width:2px;height:12px;border-radius:0;vertical-align:-2px;background:var(--ink)}
main.v2 .cap{position:relative}main.v2 .cap::after{content:"";position:absolute;right:0;top:-4px;bottom:-4px;width:2px;background:var(--ink)}
main.v2 .mini{display:flex;align-items:center;gap:8px;font-size:var(--t-meta);color:var(--ink2);white-space:nowrap}
main.v2 .mini .bar{flex:1;margin:0;height:6px;min-width:40px}
main.v2 .cov{display:grid;grid-template-columns:104px 1fr 92px;gap:7px 10px;font-size:var(--t-small);margin-top:10px;align-items:center}
main.v2 .cov .tr{position:relative;height:10px;background:var(--track);border-radius:var(--r-bar);overflow:hidden}
main.v2 .cov .tr i{position:absolute;inset:0 auto 0 0;background:var(--live)}main.v2 .cov .tr u{position:absolute;inset:0 auto 0 0;background:var(--ink)}
main.v2 .cov .v{text-align:right}
main.v2 svg text{font-family:var(--font);fill:var(--ink2);font-size:12px}main.v2 svg .b{font-weight:600;fill:var(--ink)}
main.v2 .plot{margin-top:8px}main.v2 .plot svg{display:block;width:100%;height:auto;overflow:visible}
main.v2 .more{margin-top:10px}main.v2 .more>summary{cursor:pointer;list-style:none;display:flex;align-items:center;gap:4px;font-size:var(--t-small);color:var(--live-ink);min-height:28px}
main.v2 .more>summary::-webkit-details-marker{display:none}main.v2 .more>*:not(summary){margin:6px 0 0 12px}main.v2 .more>ul.rows{margin-left:0}
main.v2 .risks li{padding:7px 0;border-bottom:1px solid var(--line)}
main.v2 table{border-collapse:collapse;width:100%;font-size:var(--t-small)}main.v2 th{text-align:left;font-weight:500;color:var(--ink3);font-size:var(--t-meta)}
main.v2 th,main.v2 td{padding:8px 12px 8px 0;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}main.v2 .wrap{overflow-x:auto}
main.v2 .q>li{grid-template-columns:150px 1fr minmax(190px,240px);gap:4px 20px;align-items:center;padding:12px 0}
main.v2 .q .tr{position:relative;height:10px;background:var(--track);border-radius:var(--r-bar)}
main.v2 .q .tr i{position:absolute;inset:0 auto 0 0;background:var(--ink);border-radius:var(--r-bar)}
main.v2 .q .tr u{position:absolute;top:-5px;bottom:-5px;width:2px;background:var(--ink);box-shadow:0 0 0 2px var(--bg)}
main.v2 .hb>li{grid-template-columns:190px 1fr 48px;padding:5px 0;border:0;align-items:center;font-size:var(--t-small)}
main.v2 .hb i{display:block;height:8px;background:var(--ink);border-radius:var(--r-bar);min-width:2px}
main.v2 .hb span:last-child{text-align:right}main.v2 .hb .tr{position:relative;display:block;min-height:8px}
main.v2 .hb .bmark{position:absolute;top:-7px;height:22px;border-left:1.5px dashed var(--ink2)}
main.v2 .filters{display:flex;flex-wrap:wrap;gap:6px 16px;border-bottom:1px solid var(--line)}
main.v2 .filters button{font:inherit;font-size:var(--t-small);background:none;border:0;padding:8px 0;color:var(--ink3);cursor:pointer;margin-bottom:-1px;border-bottom:2px solid transparent}
main.v2 .filters button[aria-pressed="true"]{color:var(--ink);font-weight:600;border-color:var(--ink)}
main.v2 .checks>li{grid-template-columns:96px 1fr auto}main.v2 .checks .v{font-size:var(--t-small)}
main.v2 .sched>li{grid-template-columns:92px 1fr}
main.v2 .sum,main.v2 .key-note,main.v2 .legend{margin-top:8px}main.v2 .bar+.s,main.v2 .bar.cap+p,main.v2 .legend+.s{margin-top:6px}
main.v2 .op{display:grid;grid-template-columns:26px 1fr;gap:0 10px;padding:16px 0;border-bottom:1px solid var(--line)}
main.v2 .op>b:first-child{color:var(--ink3);font-weight:500}main.v2 .op h3{font-size:15px;display:block;margin-top:0}
main.v2 .op p{max-width:70ch}main.v2 .op .why{color:var(--ink2);margin-top:3px}main.v2 .op .not{color:var(--ink3);font-size:var(--t-small);margin-top:3px}
main.v2 .sws{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:14px;margin-top:12px}
main.v2 .sws i{display:block;height:44px;border-radius:var(--r);border:1px solid var(--line);margin-bottom:6px}
main.v2 .sws b,main.v2 .sws span{display:block;font-size:var(--t-small)}
main.v2 .dd{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:12px}
main.v2 .dd>div{border:1px solid var(--line);border-radius:var(--r);padding:14px;background:var(--raise);min-width:0}
main.v2 .dd .tag{font-size:var(--t-meta);font-weight:600;margin-bottom:10px}
main.v2 .toc{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:var(--t-small);color:var(--live-ink)}
main.v2 .brand-marks{display:flex;gap:22px;align-items:center;margin:12px 0}
@media(max-width:900px){main.v2 .two{grid-template-columns:1fr}
main.v2 .ws>li{grid-template-columns:18px 14px 1fr 124px}main.v2 .ws .l{grid-column:3/5;grid-row:2}main.v2 .ws .mini,main.v2 .ws>li>.m{grid-column:4;grid-row:1}
main.v2 .chg>li,main.v2 .chg.nows>li{grid-template-columns:62px 1fr}main.v2 .chg .v,main.v2 .chg .x,main.v2 .chg .w{grid-column:2;justify-self:start;text-align:left}
main.v2 .ask-list li{grid-template-columns:1fr}main.v2 .ask-list .m{grid-row:3}
main.v2 .q>li{grid-template-columns:1fr auto}main.v2 .q .tr{grid-column:1/3;grid-row:2}}
/* Report blocks (blocks.py): share, reach, shift and limit pictures. */
main.v2 .bar .may,main.v2 .sw.may{background:var(--ink)}
main.v2 .bar .not,main.v2 .sw.not{background:linear-gradient(135deg,var(--ink3) 0 12%,transparent 12% 50%,var(--ink3) 50% 62%,transparent 62%) 0 0/6px 6px;box-shadow:inset 0 0 0 1px var(--ink3)}
main.v2 .bar .gap,main.v2 .sw.gap{background:none;box-shadow:inset 0 0 0 1px var(--ink3)}
main.v2 .bar .track,main.v2 .sw.track{background:var(--track)}
main.v2 .ask-list li.shift{display:block;padding:12px 16px 14px}
main.v2 .shift .s{display:block;max-width:74ch;margin-top:2px}
main.v2 .shift .m.by{display:block;margin-top:10px}
main.v2 .sh{display:grid;grid-template-columns:72px 1fr;column-gap:12px;margin-top:12px}
main.v2 .sh>.k{font-size:var(--t-small);color:var(--ink2);align-self:center}
main.v2 .sh .row{display:flex;height:22px}
main.v2 .sh .row i{display:block;box-sizing:border-box;border-right:1.5px solid var(--raise)}
main.v2 .sh .sup{background:var(--ink)}main.v2 .sh .unc{background:var(--ink3)}main.v2 .sh .con{background:var(--track)}
main.v2 .sh .go{background:linear-gradient(135deg,var(--live) 0 12%,transparent 12% 50%,var(--live) 50% 62%,transparent 62%) 0 0/6px 6px;box-shadow:inset 0 0 0 1.5px var(--live)}
main.v2 .sh .lab{display:flex;font-size:var(--t-meta);line-height:1.35;color:var(--ink2)}
main.v2 .sh .lab b{display:block;font-size:var(--t-body);color:var(--ink)}main.v2 .sh .lab span{flex:none;min-width:0}
main.v2 .sh .lab em{font-style:normal;color:var(--live-ink);font-weight:600}
main.v2 .sh svg{display:block;width:100%;height:30px}
main.v2 .sh .lab.t{margin-bottom:4px}main.v2 .sh .lab.b{margin-top:4px}
main.v2 .reach{display:grid;grid-template-columns:repeat(var(--n,3),minmax(0,1fr));margin-top:12px}
main.v2 .reach .hd{padding:0 20px 12px 0;font-size:var(--t-small)}
main.v2 .reach .hd b{display:block;font-size:var(--t-body)}
main.v2 .reach .hd .bar{margin-top:6px;height:8px}
main.v2 .case{grid-column:1/-1;display:grid;grid-template-columns:subgrid;border-top:1px solid var(--line);padding:12px 0 14px}
main.v2 .case>h3{grid-column:1/-1;margin:0 0 10px;display:block;font-size:var(--t-body)}
main.v2 .stop{position:relative;padding:20px 20px 0 0;font-size:var(--t-small);color:var(--ink2);line-height:1.45}
main.v2 .stop b{color:var(--ink)}
main.v2 .stop::before{content:"";position:absolute;left:0;right:0;top:5px;height:2px;background:var(--ink)}
main.v2 .stop::after{content:"";position:absolute;left:0;top:0;width:12px;height:12px;border-radius:50%;background:var(--ink);box-shadow:0 0 0 3px var(--bg)}
main.v2 .stop:last-child::before{display:none}
main.v2 .stop.cut::before,main.v2 .stop.nil::before{background:var(--line)}
main.v2 .stop.cut::after{border-radius:0;width:14px;height:14px;top:-1px;background:linear-gradient(110deg,transparent 28%,var(--live) 28% 43%,transparent 43% 57%,var(--live) 57% 72%,transparent 72%)}
main.v2 .stop.nil::after{background:var(--bg);box-shadow:inset 0 0 0 1.5px var(--ink3),0 0 0 3px var(--bg)}
main.v2 .why{display:block;color:var(--live-ink);font-weight:600}
main.v2 .stop .end{display:block;font-size:var(--t-body);font-weight:600;color:var(--ink)}
main.v2 .stop.bad .end{color:var(--over)}main.v2 .stop.bad::after{background:var(--over)}main.v2 .stop.nil .end{color:var(--ink2)}
main.v2 .split{display:flex;gap:2px;font-size:var(--t-small);margin-top:8px;color:var(--ink2)}
main.v2 .split>div{padding-right:16px}main.v2 .split b{display:block;color:var(--ink)}
main.v2 .lim{display:grid;grid-template-columns:minmax(120px,auto) 1fr auto;gap:8px 12px;align-items:center;font-size:var(--t-small);margin-top:12px}
main.v2 .lim .tr{position:relative;height:10px}
main.v2 .lim .tr i{position:absolute;inset:0 auto 0 0;background:var(--ink);border-radius:0 var(--r-bar) var(--r-bar) 0}
main.v2 .lim .tr::after{content:"";position:absolute;left:var(--at);top:-9px;bottom:-9px;border-left:1.5px dashed var(--ink)}
main.v2 .lim .v{text-align:right}main.v2 .lim .tr.past i{background:var(--over)}main.v2 .lim .v.past b{color:var(--over)}
main.v2 .big{font-size:var(--t-lead);font-weight:600;margin-top:10px}
@media(max-width:820px){
main.v2 .sh{grid-template-columns:1fr}main.v2 .sh>.k{margin:0 0 4px;font-weight:600}main.v2 .sh>.k:not(:first-child){margin-top:2px}main.v2 .sh .lab{font-size:var(--t-min)}
main.v2 .reach{grid-template-columns:1fr}main.v2 .reach .hd{padding:0 0 8px;display:grid;grid-template-columns:104px 1fr;align-items:baseline}main.v2 .reach .hd .bar{grid-column:2;margin-top:4px}
main.v2 .case{grid-template-columns:1fr;row-gap:0}
main.v2 .stop{padding:0 0 14px 26px}main.v2 .stop:last-child{padding-bottom:0}
main.v2 .stop::before{left:5px;right:auto;top:4px;bottom:-4px;width:2px;height:auto}
main.v2 .stop::after{top:4px}main.v2 .stop.cut::after{top:3px;left:-1px}
}
main.v2 .gap-t{margin-top:10px;max-width:74ch}main.v2 section>.more+*{margin-top:10px}
/* open: two results share a comparator; the third side is open */
main.v2 .ask-list li.stack{display:block}main.v2 .stack>span{display:block;margin-top:3px;max-width:78ch}
main.v2 .side{--mid:minmax(0,1.35fr);display:grid;grid-template-columns:minmax(0,1fr) var(--mid) minmax(0,1fr);max-width:720px;margin:14px auto 6px;text-align:center;align-items:center}
main.v2 .side .hub{grid-column:1/-1}main.v2 .side .hub .m{display:block}main.v2 .side .hub b{display:block;font-size:var(--t-lead);letter-spacing:-.02em}
main.v2 .side svg.fork{grid-column:1/-1;display:block;width:100%;height:44px;color:var(--ink)}
main.v2 .side .node{align-self:start}main.v2 .side .node b{display:block;max-width:16ch;margin:0 auto}
main.v2 .side .node strong{display:block;font-size:30px;line-height:1.15;letter-spacing:-.035em;font-weight:600}
main.v2 .side .open{color:var(--live-ink);font-weight:600;font-size:var(--t-lead);letter-spacing:-.02em;line-height:1.25;align-self:start;margin:17px -14px 0;padding:9px 14px 0;border-top:2px dashed var(--live)}
main.v2 .side .open .m{display:block;font-weight:400;letter-spacing:0;color:var(--ink2)}
main.v2 .side .rowname{grid-column:1/-1;text-align:left;border-top:1px solid var(--line);margin-top:16px;padding-top:9px;font-size:var(--t-small);color:var(--ink2)}
main.v2 .side .v{font-weight:600;padding-top:4px;align-self:start}
main.v2 .side .hush{color:var(--ink3);padding-top:4px}
main.v2 .side .say{color:var(--live-ink);font-weight:600;padding:4px 10px 0;line-height:1.35}
main.v2 .side+.key-note{margin-top:18px}
main.v2 .sort{display:grid;grid-template-columns:86px 40px minmax(0,1fr) minmax(0,1.5fr);gap:9px 12px;align-items:center;margin-top:12px;font-size:var(--t-small)}
main.v2 .sort b{text-align:right}main.v2 .sort .x{color:var(--ink2)}main.v2 .sort span.go{color:var(--live-ink);font-weight:600}
main.v2 .sort .tr i{display:block;height:12px;background:linear-gradient(135deg,var(--ink3) 0 12%,transparent 12% 50%,var(--ink3) 50% 62%,transparent 62%) 0 0/6px 6px}
main.v2 .sort .tr i.go{background-image:linear-gradient(135deg,var(--live) 0 12%,transparent 12% 50%,var(--live) 50% 62%,transparent 62%)}
@media(max-width:820px){
main.v2 .side{--mid:minmax(0,1fr)}main.v2 .side .open{font-size:15px;margin:15px -4px 0;padding:7px 4px 0}main.v2 .side .open .m{font-size:12px}main.v2 .side .node strong{font-size:26px}main.v2 .side .node b{font-size:13px;line-height:1.35}main.v2 .side .say{font-size:13px;padding-inline:4px}main.v2 .side svg.fork{height:34px}
main.v2 .sort{grid-template-columns:80px 30px minmax(0,1fr);gap:5px 8px}main.v2 .sort .x{grid-column:1/-1;margin-bottom:8px}}
main.v2 .more>summary::before{content:"";width:5px;height:5px;border-right:1.5px solid;border-bottom:1.5px solid;transform:rotate(-45deg);margin:0 5px 0 2px;flex:none}
main.v2 .more[open]>summary::before{transform:rotate(45deg)}
main.v2 .anat>li{display:grid;grid-template-columns:18px minmax(0,1fr) minmax(0,1.15fr);gap:4px 14px;padding:12px 0;border-bottom:1px solid var(--line)}
main.v2 .anat .n{color:var(--ink3);font-size:var(--t-meta);padding-top:2px}
main.v2 .anat .yes{color:var(--ink);border-left:2px solid var(--ink);padding-left:10px}main.v2 .anat .no{color:var(--ink3);padding-left:12px;margin-top:4px}
main.v2 .exa{padding-top:4px;scroll-margin-top:64px}main.v2 .exa+.exa{margin-top:28px}main.v2 .exa>h3{font-size:15px}
main.v2 section[id]{scroll-margin-top:64px}
main.v2 .ex{--bg:var(--raise);background:var(--raise);border:1px solid var(--line);border-radius:var(--r);padding:18px 20px;margin:10px 0 4px;min-width:0}
main.v2 .ex>section,main.v2 .ex>.two{margin-top:22px}
main.v2 .lang{display:grid;gap:32px}main.v2 .lang>*{min-width:0}main.v2 .more>.lang{margin:16px 0 0}
main.v2 .plot{max-width:560px}
@media(max-width:820px){main.v2 .anat>li{grid-template-columns:18px minmax(0,1fr)}main.v2 .anat>li>.s{grid-column:2;margin-top:4px}main.v2 .ex{padding:14px}}
@media(max-width:520px){main.v2 .plot svg text{font-size:16px}}
main.v2 .ex>:first-child{margin-top:0}
main.v2 .head-wrap{background:var(--bg);border-bottom:1px solid var(--line)}
main.v2 .head-wrap .head{position:static;border-bottom:0;padding-bottom:6px;min-height:46px}
@media(min-width:821px){main.v2 .head-wrap{position:sticky;top:0;z-index:3}}
main.v2 .ws-tabs{display:flex;align-items:center;gap:22px;padding:0 24px;min-height:36px}
main.v2 .ws-tabs [role=tab]{font:inherit;font-size:var(--t-small);color:var(--ink3);background:none;border:0;padding:8px 0 9px;margin-bottom:-1px;border-bottom:2px solid transparent;cursor:pointer;display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
main.v2 .ws-tabs [role=tab]:hover{color:var(--ink)}
main.v2 .ws-tabs [role=tab][aria-selected=true]{color:var(--ink);font-weight:600;border-bottom-color:var(--ink)}
main.v2 .ws-tabs .tc{font-size:var(--t-meta);font-weight:400;color:var(--ink3)}
main.v2 .ws-tabs .tab-note{margin-left:auto;font-size:var(--t-meta);color:var(--ink3);white-space:nowrap}
main.v2 .tab-panel[hidden]{display:none}
main.v2 .jump-link{display:inline-flex;align-items:center;gap:4px;margin-top:10px;font-size:var(--t-small);color:var(--live-ink);cursor:pointer;background:none;border:0;padding:0;font-family:inherit}
main.v2 .jump-link:hover{text-decoration:underline}
main.v2 .brief-meta{display:flex;flex-wrap:wrap;gap:6px 20px;padding-bottom:12px;border-bottom:1px solid var(--line);font-size:var(--t-meta);color:var(--ink3)}
main.v2 .brief-meta b{color:var(--ink2);font-weight:600}
main.v2 .prose{max-width:68ch;display:grid;gap:10px;margin-top:10px;color:var(--ink2);line-height:1.58}
main.v2 .prose b,main.v2 .prose strong{color:var(--ink);font-weight:600}
main.v2 .prose code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:var(--t-meta);color:var(--ink);background:var(--hover);padding:1px 4px;border-radius:3px}
main.v2 .goal-list{margin-top:4px}
main.v2 .goal-list>li{display:grid;grid-template-columns:34px minmax(0,1fr);gap:2px 12px;padding:10px 0;border-bottom:1px solid var(--line);align-items:baseline}
main.v2 .goal-list .gid{font-size:var(--t-meta);font-weight:600;color:var(--ink3)}
main.v2 .goal-list .gm{display:block;font-size:var(--t-small);color:var(--ink2);margin-top:2px}
main.v2 .nongoals{margin-top:6px}
main.v2 .nongoals>li{padding:7px 0;border-bottom:1px solid var(--line);color:var(--ink2);font-size:var(--t-small);display:grid;grid-template-columns:14px minmax(0,1fr);gap:8px}
main.v2 .nongoals .dash{color:var(--ink3)}
main.v2 .dec-list>li{display:grid;grid-template-columns:112px minmax(0,1fr);gap:2px 16px;padding:9px 0;border-bottom:1px solid var(--line);align-items:baseline}
main.v2 .dec-list .dt{font-size:var(--t-meta);color:var(--ink3)}
main.v2 .dec-list .dx{font-size:var(--t-small);color:var(--ink2);min-width:0}
main.v2 .dec-list .dx b{color:var(--ink)}
main.v2 .amend-list{margin-top:8px;display:grid;gap:14px}
main.v2 .amend-list>li{border-left:2px solid var(--line);padding:2px 0 2px 14px}
main.v2 .amend-list .ah{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline;font-size:var(--t-small)}
main.v2 .amend-list .ah b{color:var(--ink)}
main.v2 .amend-list .ah time{font-size:var(--t-meta);color:var(--ink3)}
main.v2 .amend-list p{margin-top:4px;font-size:var(--t-small);color:var(--ink2);max-width:68ch}
main.v2 .frozen-bar{display:flex;flex-wrap:wrap;gap:6px 18px;padding-bottom:12px;border-bottom:1px solid var(--line);font-size:var(--t-meta);color:var(--ink3);align-items:center}
main.v2 .frozen-bar b{color:var(--ink);font-weight:600}
main.v2 .stat-strip{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px 24px;padding:12px 0;border-bottom:1px solid var(--line)}
main.v2 .stat-strip .st-k{display:block;font-size:var(--t-meta);color:var(--ink3)}
main.v2 .stat-strip .st-v{display:block;font-size:var(--t-lead);font-weight:600;color:var(--ink);margin-top:2px;letter-spacing:-.01em}
main.v2 .stat-strip .st-s{display:block;font-size:var(--t-meta);color:var(--ink2);margin-top:2px}
main.v2 .ba-rows>li{display:grid;grid-template-columns:minmax(130px,1.15fr) minmax(82px,.75fr) 16px minmax(105px,.85fr) minmax(140px,1.25fr);gap:2px 10px;padding:9px 0;border-bottom:1px solid var(--line);align-items:baseline;font-size:var(--t-small)}
main.v2 .ba-rows .ba-k{color:var(--ink);font-weight:500}
main.v2 .ba-rows .ba-b{color:var(--ink3)}
main.v2 .ba-rows .ba-arr{color:var(--ink3);text-align:center}
main.v2 .ba-rows .ba-a{color:var(--ink);font-weight:600}
main.v2 .ba-rows .ba-n{color:var(--ink2);font-size:var(--t-meta)}
main.v2 .ship-list>li{display:grid;grid-template-columns:92px minmax(0,1fr);gap:2px 14px;padding:9px 0;border-bottom:1px solid var(--line);align-items:baseline;font-size:var(--t-small)}
main.v2 .ship-list .ref{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:var(--t-meta);color:var(--ink3)}
main.v2 .ship-list .sx{color:var(--ink2);min-width:0}
main.v2 .ship-list .sx b{color:var(--ink)}
main.v2 .ship-list a{color:var(--live-ink)}
main.v2 .work-bar{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:8px 16px;border-bottom:1px solid var(--line)}
main.v2 .work-bar h2{font-size:var(--t-body);font-weight:600;display:flex;align-items:baseline;gap:8px;padding-bottom:8px}
main.v2 .work-bar .filters{border-bottom:0}
main.v2 .ms-work>li{display:grid;grid-template-columns:16px minmax(0,1fr) auto;gap:2px 10px;padding:10px 0;border-bottom:1px solid var(--line);align-items:baseline}
main.v2 .ms-work .g{align-self:start;margin-top:4px}
main.v2 .ms-work .mt{color:var(--ink);font-size:var(--t-small)}
main.v2 .ms-work .mid{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:var(--t-meta);color:var(--ink3);margin-right:6px}
main.v2 .ms-work .mb{grid-column:2/4;font-size:var(--t-meta);color:var(--ink2);margin-top:3px;line-height:1.45}
main.v2 .ms-work>li[hidden]{display:none}
main.v2 .threads>li{display:grid;grid-template-columns:minmax(0,1fr) 118px 62px 54px 66px;gap:2px 12px;padding:9px 0;border-bottom:1px solid var(--line);align-items:baseline;font-size:var(--t-small)}
main.v2 .threads .th-t{min-width:0;overflow-wrap:anywhere}
main.v2 .threads .th-t a{color:var(--ink);font-weight:500}
main.v2 .threads .th-t .ext{color:var(--live-ink);font-size:var(--t-meta);margin-left:3px}
main.v2 .threads .th-st{font-size:var(--t-meta);color:var(--ink3)}
main.v2 .threads .th-st.run{color:var(--live-ink);font-weight:600}
main.v2 .threads .th-num{text-align:right;font-size:var(--t-meta);color:var(--ink3);white-space:nowrap}
main.v2 .ev-list>li{padding:7px 0;border-bottom:1px solid var(--line);font-size:var(--t-small);color:var(--ink2);overflow-wrap:anywhere}
main.v2 .ev-list code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:var(--t-meta);color:var(--ink3)}
main.v2 .commit-bars{display:flex;align-items:flex-end;gap:4px;height:36px;margin-top:10px;max-width:240px}
main.v2 .commit-bars span{flex:1;background:var(--track);border-radius:2px 2px 0 0;min-height:2px}
main.v2 .commit-bars span.on{background:var(--ink3)}
@media(max-width:820px){main.v2 .ws-tabs{padding:0 16px;gap:16px;overflow-x:auto}main.v2 .ws-tabs .tab-note,main.v2 .ws-tabs .tc{display:none}main.v2 .stat-strip{grid-template-columns:1fr;gap:12px}main.v2 .ba-rows>li{grid-template-columns:minmax(0,1fr) auto;gap:2px 8px}main.v2 .ba-rows .ba-k{grid-column:1/-1;font-weight:600}main.v2 .ba-rows .ba-b{grid-column:1}main.v2 .ba-rows .ba-arr{display:none}main.v2 .ba-rows .ba-a{grid-column:2;text-align:right}main.v2 .ba-rows .ba-n{grid-column:1/-1}main.v2 .dec-list>li,main.v2 .ship-list>li{grid-template-columns:1fr;gap:2px}main.v2 .threads>li{grid-template-columns:minmax(0,1fr) auto;gap:2px 10px}main.v2 .threads .th-t{grid-column:1/-1}main.v2 .threads .th-m{grid-column:1;font-size:var(--t-meta);color:var(--ink3)}main.v2 .threads .th-st{grid-column:2;text-align:right}main.v2 .threads .th-num{display:none}}
@media(max-width:760px){.topbar{padding:8px 14px}#notice{font-size:var(--t-min)}
nav.tabs{position:fixed;inset:auto 0 0;z-index:8;display:grid;grid-template-columns:repeat(5,1fr);gap:0;padding:0 0 env(safe-area-inset-bottom);border-top:1px solid var(--line);border-bottom:0}
nav.tabs button{min-height:52px;padding:6px 2px;border-radius:0;font-size:var(--t-meta);color:var(--ink3)}
nav.tabs button[aria-current="page"]{background:none;color:var(--ink);box-shadow:inset 0 2px var(--ink)}
main.v2 .head{padding:10px 16px}main.v2 .head .asof{margin-left:0;width:100%;text-align:left}
main.v2 .page{padding:16px 16px 88px;gap:24px}main.v2 .hb>li{grid-template-columns:minmax(96px,136px) 1fr 44px;gap:4px 10px}
main.v2 .dd{grid-template-columns:1fr;gap:16px}.backbar{padding:8px 16px}}
</style>
<header class="topbar"><button id="menu-btn" type="button" aria-label="Workstreams" aria-expanded="false">☰ Workstreams</button><span class="brand"><svg viewBox="-14.7 -14.7 29.3 29.3" aria-hidden="true"><polygon points="3.98,-2.30 3.98,2.30 0.00,4.60 -3.98,2.30 -3.98,-2.30 -0.00,-4.60" fill="currentColor" opacity=".95" stroke-linejoin="round"/><polygon points="13.05,-2.30 13.05,2.30 9.07,4.60 5.08,2.30 5.08,-2.30 9.07,-4.60" fill="currentColor" opacity=".62" stroke-linejoin="round"/><polygon points="8.52,5.55 8.52,10.15 4.53,12.45 0.55,10.15 0.55,5.55 4.53,3.25" fill="currentColor" opacity=".4" stroke-linejoin="round"/><polygon points="-0.55,5.55 -0.55,10.15 -4.53,12.45 -8.52,10.15 -8.52,5.55 -4.53,3.25" fill="currentColor" opacity=".24" stroke-linejoin="round"/><polygon points="-5.08,-2.30 -5.08,2.30 -9.07,4.60 -13.05,2.30 -13.05,-2.30 -9.07,-4.60" fill="none" stroke="currentColor" stroke-opacity=".3" stroke-width=".9" stroke-linejoin="round"/><polygon points="-0.55,-10.15 -0.55,-5.55 -4.53,-3.25 -8.52,-5.55 -8.52,-10.15 -4.53,-12.45" fill="none" stroke="currentColor" stroke-opacity=".3" stroke-width=".9" stroke-linejoin="round"/><polygon points="8.52,-10.15 8.52,-5.55 4.53,-3.25 0.55,-5.55 0.55,-10.15 4.53,-12.45" fill="none" stroke="currentColor" stroke-opacity=".3" stroke-width=".9" stroke-linejoin="round"/></svg>Portfolio</span><span id="notice" role="status">Loading…</span><button hidden id="lock" type="button">Lock</button></header>
<form hidden><h2>Unlock Portfolio</h2><p>Read-only snapshot decrypted in this tab’s memory.</p><label>Owner key<input type="password" autocomplete="current-password" required></label><button type="submit">Unlock</button></form>
<div id="reader" hidden><div id="sb-backdrop"></div><nav class="sb" aria-label="Portfolio navigation"></nav><nav class="tabs" aria-label="Views"></nav><div class="backbar" hidden><button type="button" id="back">← Overview</button><button type="button" id="ws-switch">Workstreams ▾</button></div><main class="v2"></main></div><script src="/app.js?v=4"></script></html>`;

const js = String.raw`(() => {
  const $ = s => document.querySelector(s);
  const main = $("main"), notice = $("#notice"), backbar = $(".backbar");
  let state, version = "", key, token, busy = false, publicMode = false, route = "portfolio.html", chgFilt = "all";
  const wsTabs = new Map(), wsMsFilt = new Map();
  const encoder = new TextEncoder();
  const hash = s => crypto.subtle.digest("SHA-256", encoder.encode(s));
  const date = t => new Date(t * 1000).toLocaleString([], {month:"short",day:"numeric",hour:"numeric",minute:"2-digit"});
  const TABS = [
    ["portfolio.html", "Overview"],
    ["schedule.html", "Schedule"],
    ["report.html", "Quota"],
    ["changelog.html", "Changes"],
    ["design.html", "Design"],
  ];
  const HTML_OK = new Set(["header","nav","h1","h2","h3","h4","p","div","section","span","b","strong","em","i","u","s","code","time","small","br","ul","ol","li","details","summary","table","thead","tbody","tfoot","tr","th","td","button","a"]);
  const SVG_OK = new Set(["svg","circle","path","line","polygon","text","tspan","title"]);
  const ATTR_OK = new Set(["class","id","role","aria-label","aria-pressed","aria-hidden","aria-controls","aria-selected","aria-labelledby","tabindex","title","colspan","open","hidden","data-v","data-f","data-tok","data-key","data-tab","data-panel","data-jump-tab","data-ms-filter","data-status"]);
  const SVG_ATTR = new Set(["class","role","aria-label","aria-hidden","viewbox","preserveaspectratio","vector-effect","width","height","cx","cy","r","d","x","y","x1","x2","y1","y2","points","fill","stroke","stroke-width","stroke-dasharray","stroke-opacity","stroke-linejoin","text-anchor","opacity"]);
  const SVG_NS = "http://www.w3.org/2000/svg";

  function safeStyle(raw) {
    if (!raw || /url\s*\(|expression|import|javascript/i.test(raw)) return "";
    const out = [];
    for (const part of raw.split(";")) {
      const idx = part.indexOf(":");
      if (idx < 0) continue;
      const prop = part.slice(0, idx).trim().toLowerCase();
      const val = part.slice(idx + 1).trim();
      if (/^(width|height|left|flex|background|opacity|margin-top|display|font-size|font-weight|padding|gap|align-items|--at|--n)$/.test(prop) &&
          /^[a-z0-9 %.,()#_+-]+$/i.test(val)) {
        out.push(prop + ":" + val);
      }
    }
    return out.join(";");
  }

  function mapHref(href) {
    if (!href) return null;
    if (href.includes("?full=1") || href.startsWith("/refresh") || href.startsWith("t3code://")) return "skip";
    if (href === "/" || href === "/portfolio.html") return "portfolio.html";
    if (href === "/schedule.html") return "schedule.html";
    if (href === "/report.html") return "report.html";
    if (href === "/changelog.html") return "changelog.html";
    if (href === "/design" || href === "/design.html") return "design.html";
    const m = href.match(/^\/?(ws-[a-z0-9_-]+\.html)$/);
    if (m) return m[1];
    if (/^#[a-z0-9_-]+$/i.test(href)) return href;
    return "inert";
  }

  // Strictly inert DOM reconstruction: never attach source scripts, images, external URLs or handlers.
  function renderInert(htmlStr) {
    const doc = new DOMParser().parseFromString(htmlStr || "", "text/html");
    const frag = document.createDocumentFragment();
    function copy(from, to, inSvg) {
      for (const n of from.childNodes) {
        if (n.nodeType === 3) { to.append(n.data); continue; }
        if (n.nodeType !== 1) continue;
        const tag = n.localName.toLowerCase();
        if (tag === "script" || tag === "style" || tag === "img" || tag === "iframe" || tag === "object" || tag === "form" || tag === "input") continue;
        if (n.classList.contains("ago") || n.classList.contains("ago-pri") || n.classList.contains("pace-note")) continue;
        if (tag === "a") {
          const target = mapHref(n.getAttribute("href") || "");
          if (target === "skip") continue;
          const el = document.createElement("a");
          if (n.className) el.className = n.className;
          if (target === "inert") {
            el.tabIndex = -1;
          } else if (target && target.startsWith("#")) {
            el.href = target;
            el.onclick = e => { e.preventDefault(); document.getElementById(target.slice(1))?.scrollIntoView({behavior:"smooth"}); };
          } else if (target) {
            el.href = routeToPath(target);
            el.onclick = e => { if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); navigate(target); };
          }
          copy(n, el, false);
          to.append(el);
          continue;
        }
        if (SVG_OK.has(tag)) {
          const el = document.createElementNS(SVG_NS, tag);
          for (const a of n.attributes) {
            const k = a.name.toLowerCase();
            if (SVG_ATTR.has(k)) el.setAttribute(k === "viewbox" ? "viewBox" : k === "preserveaspectratio" ? "preserveAspectRatio" : a.name, a.value);
          }
          copy(n, el, true);
          to.append(el);
          continue;
        }
        if (inSvg) continue;
        if (!HTML_OK.has(tag)) { copy(n, to, false); continue; }
        const el = document.createElement(tag);
        for (const a of n.attributes) {
          const k = a.name.toLowerCase();
          if (ATTR_OK.has(k)) el.setAttribute(a.name, a.value);
          else if (k === "style") {
            const s = safeStyle(a.value);
            if (s) el.setAttribute("style", s);
          }
        }
        if (tag === "button") el.type = "button";
        copy(n, el, false);
        to.append(el);
      }
    }
    copy(doc.body, frag, false);
    return frag;
  }

  function wireChangelog() {
    const bar = main.querySelector(".filters"), list = main.querySelector("#chg-list"), empty = main.querySelector("#chg-empty");
    if (!bar || !list) return;
    const btns = [...bar.querySelectorAll("button[data-f]")];
    function apply(f) {
      chgFilt = f;
      btns.forEach(b => b.setAttribute("aria-pressed", b.dataset.f === f ? "true" : "false"));
      let shown = 0;
      list.querySelectorAll("ul.chg").forEach(u => {
        let uShown = 0;
        u.querySelectorAll("li").forEach(li => {
          const v = li.dataset.v || "";
          const ok = f === "all" || v === f || (f === "trouble" && (v === "Held" || v === "Stopped"));
          li.hidden = !ok;
          if (ok) uShown++;
        });
        u.hidden = uShown === 0;
        const d = u.previousElementSibling;
        if (d && d.classList.contains("day")) d.hidden = uShown === 0;
        shown += uShown;
      });
      if (empty) empty.hidden = shown > 0;
    }
    btns.forEach(b => { b.onclick = () => apply(b.dataset.f); });
    apply(chgFilt);
  }

  function wireTokens() {
    const c = getComputedStyle(document.documentElement);
    main.querySelectorAll("[data-tok]").forEach(e => { e.textContent = c.getPropertyValue(e.dataset.tok).trim(); });
  }

  function wireWsTabs() {
    const tabs = [...main.querySelectorAll(".ws-tabs [role=tab]")];
    const panels = [...main.querySelectorAll(".tab-panel")];
    if (!tabs.length) return;
    function activate(id, pushHash) {
      const target = tabs.find(t => t.dataset.tab === id) || tabs[0];
      if (!target) return;
      const tid = target.dataset.tab;
      wsTabs.set(route, tid);
      tabs.forEach(t => {
        const on = t.dataset.tab === tid;
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
      });
      panels.forEach(p => { p.hidden = p.dataset.panel !== tid; });
      if (pushHash && location.hash !== "#" + tid) {
        history.replaceState({route}, "", routeToPath(route) + "#" + tid);
      }
    }
    tabs.forEach((t, i) => {
      t.onclick = () => activate(t.dataset.tab, true);
      t.onkeydown = e => {
        if (e.key === "ArrowRight") { e.preventDefault(); const n = tabs[(i + 1) % tabs.length]; activate(n.dataset.tab, true); n.focus(); }
        else if (e.key === "ArrowLeft") { e.preventDefault(); const p = tabs[(i - 1 + tabs.length) % tabs.length]; activate(p.dataset.tab, true); p.focus(); }
        else if (e.key === "Home") { e.preventDefault(); activate(tabs[0].dataset.tab, true); tabs[0].focus(); }
        else if (e.key === "End") { e.preventDefault(); activate(tabs[tabs.length - 1].dataset.tab, true); tabs[tabs.length - 1].focus(); }
      };
    });
    main.querySelectorAll("[data-jump-tab]").forEach(el => {
      el.onclick = e => { e.preventDefault(); activate(el.dataset.jumpTab, true); window.scrollTo(0, 0); };
    });
    const h = location.hash.replace(/^#/, "");
    const initial = (h && tabs.some(t => t.dataset.tab === h) ? h : "") || wsTabs.get(route) || tabs[0].dataset.tab;
    activate(initial, false);

    const mBtns = [...main.querySelectorAll("[data-ms-filter]")];
    const mRows = [...main.querySelectorAll(".ms-work > li")];
    if (mBtns.length) {
      function applyMs(f) {
        wsMsFilt.set(route, f);
        mBtns.forEach(b => b.setAttribute("aria-pressed", b.dataset.msFilter === f ? "true" : "false"));
        mRows.forEach(r => {
          const st = r.dataset.status;
          r.hidden = (f === "open" && st === "done") || (f === "done" && st !== "done");
        });
      }
      mBtns.forEach(b => { b.onclick = () => applyMs(b.dataset.msFilter); });
      if (wsMsFilt.has(route)) applyMs(wsMsFilt.get(route));
    }
  }

  const sb = $("nav.sb"), menuBtn = $("#menu-btn");
  function setNavOpen(open) {
    document.body.classList.toggle("nav-open", open);
    menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
  }
  menuBtn.onclick = () => setNavOpen(!document.body.classList.contains("nav-open"));
  $("#ws-switch").onclick = () => setNavOpen(true);
  $("#sb-backdrop").onclick = () => setNavOpen(false);
  window.addEventListener("keydown", e => { if (e.key === "Escape") setNavOpen(false); });

  function routeToPath(target) {
    if (target === "portfolio.html") return "/";
    if (target === "design.html") return "/design";
    return "/" + target;
  }

  function routeFromUrl() {
    const p = location.pathname.replace(/^\/+/, "");
    if (p === "design" || p === "design.html") return "design.html";
    if (/^(portfolio|schedule|report|changelog|ws-[a-z0-9_-]+)\.html$/.test(p)) return p;
    const h = location.hash.replace(/^#/, "");
    if (h === "design" || h === "design.html") return "design.html";
    return /^(portfolio|schedule|report|changelog|ws-[a-z0-9_-]+)\.html$/.test(h) ? h : "portfolio.html";
  }
  route = routeFromUrl();

  function navigate(target, push = true) {
    route = target;
    setNavOpen(false);
    const nextPath = routeToPath(target);
    if (push && (location.pathname !== nextPath || location.hash)) {
      history.pushState({route: target}, "", nextPath);
    }
    render();
    window.scrollTo(0, 0);
  }
  window.addEventListener("popstate", () => {
    const next = routeFromUrl();
    if (next !== route && state) { route = next; render(); window.scrollTo(0, 0); }
  });
  window.addEventListener("hashchange", () => {
    const next = routeFromUrl();
    if (next !== route && state) { route = next; render(); window.scrollTo(0, 0); }
    else if (state && route.startsWith("ws-")) wireWsTabs();
  });

  function extractStreams() {
    const raw = state?.pages?.["portfolio.html"] || state?.files?.["portfolio.html"] || "";
    const active = [], parked = [];
    if (!raw) return {active, parked};
    const doc = new DOMParser().parseFromString(raw, "text/html");
    const parseList = (ul, dest) => {
      if (!ul) return;
      for (const li of ul.querySelectorAll(":scope > li")) {
        const a = li.querySelector("a[href]");
        const target = mapHref(a?.getAttribute("href") || "");
        if (!target || !target.startsWith("ws-")) continue;
        const n = li.querySelector(".n")?.textContent?.trim() || "";
        const svg = li.querySelector("svg.g")?.outerHTML || "";
        dest.push({route: target, name: a.textContent.trim(), n, svg});
      }
    };
    for (const ul of doc.querySelectorAll("ul.ws")) {
      if (ul.closest("details")) parseList(ul, parked);
      else parseList(ul, active);
    }
    return {active, parked};
  }

  function renderSidebar() {
    if (!sb || !state) return;
    const wasOpen = sb.querySelector("details.ws-group")?.open || false;
    sb.replaceChildren();
    const brand = document.createElement("a");
    brand.className = "brand";
    brand.href = "/";
    brand.onclick = e => { if (e.metaKey || e.ctrlKey) return; e.preventDefault(); navigate("portfolio.html"); };
    const logo = $(".topbar .brand svg")?.cloneNode(true);
    if (logo) brand.append(logo);
    brand.append("Portfolio");
    sb.append(brand);

    const nav = document.createElement("div");
    nav.className = "nav";
    const labels = {
      "portfolio.html": "Overview",
      "schedule.html": "Schedule",
      "report.html": "Quota & pace",
      "changelog.html": "Changes",
      "design.html": "Design",
    };
    for (const [r] of TABS) {
      const a = document.createElement("a");
      a.href = routeToPath(r);
      a.textContent = labels[r] || r;
      if (r === route) a.setAttribute("aria-current", "page");
      a.onclick = e => { if (e.metaKey || e.ctrlKey) return; e.preventDefault(); navigate(r); };
      nav.append(a);
    }
    sb.append(nav);

    const {active, parked} = extractStreams();
    const makeWsLink = w => {
      const a = document.createElement("a");
      a.href = routeToPath(w.route);
      if (w.route === route) a.setAttribute("aria-current", "page");
      a.onclick = e => { if (e.metaKey || e.ctrlKey) return; e.preventDefault(); navigate(w.route); };
      if (w.svg) a.append(renderInert(w.svg));
      const t = document.createElement("span");
      t.className = "t";
      t.textContent = w.name;
      const n = document.createElement("span");
      n.className = "n";
      n.textContent = w.n;
      a.append(t, n);
      return a;
    };

    if (active.length || parked.length) {
      const h = document.createElement("h6");
      h.textContent = "Workstreams";
      sb.append(h);
      const list = document.createElement("div");
      list.className = "nav";
      for (const w of active) list.append(makeWsLink(w));
      sb.append(list);
      if (parked.length) {
        const det = document.createElement("details");
        det.className = "ws-group";
        if (wasOpen || parked.some(w => w.route === route)) det.open = true;
        const sum = document.createElement("summary");
        sum.append("Not active");
        const cnt = document.createElement("span");
        cnt.className = "n";
        cnt.textContent = String(parked.length);
        sum.append(cnt);
        det.append(sum);
        const plist = document.createElement("div");
        plist.className = "nav";
        for (const w of parked) plist.append(makeWsLink(w));
        det.append(plist);
        sb.append(det);
      }
    }

    const grow = document.createElement("div");
    grow.className = "grow";
    const foot = document.createElement("div");
    foot.className = "foot";
    foot.id = "sb-foot";
    foot.textContent = notice.textContent;
    sb.append(grow, foot);
  }

  function render() {
    const open = new Set([...main.querySelectorAll("details[open]")].map(d => d.dataset.key || d.querySelector("summary")?.textContent || ""));
    main.replaceChildren();
    const isWs = route.startsWith("ws-");
    backbar.hidden = !isWs;
    for (const b of $("nav.tabs").children) {
      b.setAttribute("aria-current", b.dataset.route === route ? "page" : "false");
    }
    renderSidebar();
    const raw = state.pages?.[route] || state.files?.[route];
    if (raw) {
      main.append(renderInert(raw));
      for (const d of main.querySelectorAll("details")) {
        const k = d.dataset.key || d.querySelector("summary")?.textContent || "";
        if (open.has(k)) d.open = true;
      }
      if (route === "changelog.html") wireChangelog();
      if (route === "design.html") wireTokens();
      if (route.startsWith("ws-")) wireWsTabs();
    } else {
      const p = document.createElement("p");
      p.className = "none";
      p.style.padding = "24px";
      p.textContent = "This page is not in the current snapshot yet.";
      main.append(p);
    }
  }

  for (const [r, label] of TABS) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    b.dataset.route = r;
    b.onclick = () => navigate(r);
    $("nav.tabs").append(b);
  }
  $("#back").onclick = () => navigate("portfolio.html");
  try { matchMedia("(prefers-color-scheme:dark)").addEventListener("change", () => { if (state && route === "design.html") wireTokens(); }); } catch {}

  async function refreshPublic() {
    if (busy) return false;
    busy = true;
    try {
      const res = await fetch("/public", {headers: version ? {"If-None-Match": version} : {}, cache: "no-store"});
      if (res.status === 204) {
        if (!state) return false;
        const age = Date.now()/1000 - state.view.ts;
        notice.textContent = (age > 180 ? "Stale · " : "Live · ") + date(state.view.ts);
        return true;
      }
      if (!res.ok) return false;
      const pub = await res.json();
      if (!pub || !pub.pages) return false;
      publicMode = true;
      state = {pages: pub.pages, view: {ts: pub.ts}};
      version = pub.version || "";
      main.dataset.generation = version;
      $("form").hidden = true;
      $("#lock").hidden = true;
      $("#reader").hidden = false;
      render();
      const age = Date.now()/1000 - state.view.ts;
      notice.textContent = (age > 180 ? "Stale · " : "Live · ") + date(state.view.ts);
      const sf = $("#sb-foot"); if (sf) sf.textContent = notice.textContent;
      return true;
    } catch {
      if (state) {
        notice.textContent = "Offline · " + date(state.view.ts);
        return true;
      }
      return false;
    } finally { busy = false; }
  }

  async function refresh() {
    if (publicMode) return refreshPublic();
    if (busy || !token) return;
    busy = true;
    try {
      const res = await fetch("/snapshot", {headers:{Authorization:"Bearer " + token,"If-None-Match":version},cache:"no-store"});
      if (res.status === 401 && state) return location.reload();
      if (!res.ok || (!state && res.status === 204)) throw Error();
      if (res.status === 200) {
        const packet = await res.json();
        const bytes = Uint8Array.from(atob(packet.data), c => c.charCodeAt(0));
        const raw = await crypto.subtle.decrypt({name:"AES-GCM",iv:bytes.slice(0,12),additionalData:encoder.encode(packet.version)},key,bytes.slice(12));
        state = await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
        version = packet.version;
        main.dataset.generation = version;
        $("form").hidden = true;
        $("#reader").hidden = $("#lock").hidden = false;
        render();
      }
      const age = Date.now()/1000 - state.view.ts;
      notice.textContent = (age > 180 ? "Stale · " : "") + "Snapshot " + date(state.view.ts);
    } catch {
      if (!state) token = null;
      notice.textContent = state ? "Offline · " + date(state.view.ts) : "Unable to unlock. Check your key and connection.";
    } finally { busy = false; }
  }
  $("form").onsubmit = async e => {
    e.preventDefault();
    if (busy) return;
    const secret = $("input").value.trim();
    $("input").value = "";
    key = await crypto.subtle.importKey("raw",await hash("data:" + secret),"AES-GCM",false,["decrypt"]);
    token = Array.from(new Uint8Array(await hash("read:" + secret)),b=>b.toString(16).padStart(2,"0")).join("");
    await refresh();
  };
  $("#lock").onclick = () => location.reload();
  (async () => {
    const ok = await refreshPublic();
    if (!ok) {
      $("form").hidden = false;
      notice.textContent = "Private · read only";
    }
  })();
  setInterval(() => { if (!document.hidden) refresh(); },30000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
})();`;
export default {html, js};
