# Parts already installed in the app
Tokens (light and dark handled for you): `--bg --raise --ink --ink2 --ink3 --line --track --live --live-ink --live-wash --warn --over`, type `--t-title 20 --t-lead 17 --t-body 14 --t-small 13 --t-meta 12 --t-min 11`, space `--s1 4 --s2 8 --s3 12 --s4 16 --s5 24 --s6 40`, corners `--r 6 --r-bar 3`. Never write a raw colour.

| Part | Markup | Use for |
|---|---|---|
| Lead | `p.lead`, then an optional `p.s` | The finding, at most 40 words |
| Ask | `ul.ask-list > li > b + span.s + span.m` | Something only the owner can do |
| Section | `section > h2` with an optional `span.m` at the right | Every block. A hairline, never a box |
| Two columns | `div.two` | Falls to one column at 1180 px and under |
| Share bar | `div.bar > i.done / i.live / i.est / i` with `style="flex:N"` | Parts of one whole. `.thin` for 6 px, `.cap` to draw the limit |
| Key | `div.key > div > b + span.m > span.sw.done` | Numbers for a bar when labels do not fit on it |
| Rows | `ul.rows.ms > li` (shape, text, note) | Milestones |
| Changes | `ul.rows.chg.nows > li > time + span.v + span.x` | One verb each |
| Risks | `ul.risks > li` | Plain sentences |
| Depth | `details.more > summary` | Anything past the first minute |
| Small, meta | `.s` 13 px, `.m` 12 px grey; `.risk` amber word; `.off` red word | |

State shapes (12 px svg.g): filled indigo circle = working, open circle = idle or not started, two bars = paused, tick = closed.
The sidebar is 256 px and disappears at 820 px and under, so content is about 780 px wide in an 1100 px window and 358 px on a phone.

# Parts made in design rounds
Reach, shift, lim, open and sort are installed. `/design` in the app shows each one in an approved report. A workstream page is composed from `"blocks"` in its view file, with every number written as `{figure}` and filled by that page's collector:
- a block is `{title, note, parts: [...]}`, `{two: [block, block]}`, or `{"left": true}` for the app's own milestones;
- part kinds: `text`, `big`, `share`, `lim`, `reach`, `shift`, `open`, `sort`, `list` (open work in plain words), `more`;
- `asks` in the view file puts an ask on the page and the Overview: `{text, detail, note, asOf}`; `counted` sets the time in the header.
A new kind of part needs one method in the app's `blocks.py` and its CSS. The markup below is for prototypes, where `parts.css` supplies the look.

`starter.html` loads these. Three fixes in that file are for the frame itself on phones: the header wraps, padding drops to 16 px, the change rows get a wider time column.

**Fills.** One meaning each, everywhere on a page: `.may` solid = may be relied on; `.not` hatched = present, may not be relied on; `.gap` outlined = missing; plain track = rejected. Indigo is only for what moves or needs watching.

**Reach** (chain pages): how far each case gets, and where it stops. One grid, one column per step, one row per real case. The line is cut at the step that fails; later steps are open circles.
```html
<div class="reach">
 <div class="hd"><b>1. Input</b>21 of 22 ready</div> <div class="hd"><b>2. Rule</b>…<div class="bar">…</div></div> <div class="hd"><b>3. Answer</b>…</div>
 <div class="case"><h3>The question, as asked</h3>
  <div class="stop">What we know</div>
  <div class="stop cut"><span class="why">Stops here</span>Why, in one sentence</div>
  <div class="stop nil"><span class="end">Unknown</span></div></div>
</div>
```
Three cases are enough: one stopped early, one stopped late, one that goes through. The columns are fixed at three. On a phone it turns into a vertical line.

**Shift** (asks that move things between groups): today's bar over tomorrow's bar, ribbons only for what moves. `li.shift > .sh` holds `.lab.t`, `.k` + `.row`, `svg`, `.k` + `.row`, `.lab.b`. Ribbon coordinates use the total as the viewBox width, so every x is a real count. Moved parts take `.go`.

**Lim** (rates): `div.lim > span, span.tr(.past) > i, span.v(.past)`. Set `--at` on `.lim` to where the limit falls and give every row the same scale. Always print the counts beside the rate. Red only past the limit.

**Open** (comparison pages): two results that share a baseline, with the comparison between them missing. Digits here are printed study values, so the figure check skips them.
```html
<div class="side" role="group" aria-label="…">
 <div class="hub"><span class="m">Both measured against</span><b>Baseline</b></div>
 <svg class="fork" viewBox="0 0 100 44" preserveAspectRatio="none" aria-hidden="true"><path d="M50 4L15 40M50 4L85 40" fill="none" stroke="currentColor" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>
 <div class="node"><strong>0.84</strong><b>Option A</b></div><div class="open">Never compared<span class="m">what that means</span></div><div class="node"><strong>0.79</strong><b>Option B</b></div>
 <div class="rowname">What the product says today</div><div class="v">Good</div><div class="hush">nothing</div><div class="v">Good</div>
 <div class="rowname">With a yes (mock-up)</div><div class="v">Good</div><div class="say">The missing sentence</div><div class="v">Good</div>
</div>
```
The rows reuse the three columns, so the empty middle is the finding and the filled middle is the ask. Also fits two benchmarks run against one baseline.

**Sort** (backlog pages): where each group should go. `div.sort` with four cells a row: name, count, bar, reason. Bars share one scale and must add to the total in the heading; indigo marks only the proposed group.
