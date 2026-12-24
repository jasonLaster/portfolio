---
name: report-design
description: Design or redesign a page in the Portfolio app (a workstream report, Overview, Schedule, Quota, Changelog) so its owner can read it in under a minute. Covers finding the page's one story, writing a checked facts file, running a small design round with other models and Juice, grading, merging, and recording new chart patterns. Use when asked to design, redesign or improve a report or dashboard page in Portfolio.
---

# Report design

Read `PRINCIPLES.md` first: it holds our design opinions and the reasons. `KIT.md` lists the parts.

One reader, under a minute, often on a phone. Every page shares a frame; each page earns its own signature visual.

## 1. Find the story before drawing
- Read the raw files, not only the current page. Recount every headline figure: numerators often include items outside the stated scope.
- Ask what the page would hide if it were only a milestone bar. "Done" is not "usable", "live" is not "read", "agrees with the old engine" is not "correct".
- Name the shape of the work in one word. That picks the signature visual (table below).

| Shape | Question | Signature visual |
|---|---|---|
| Volume | How many are through? | One share bar with a key, spend under it |
| Chain | How far can I trust the result, and where does it break? | **Reach**: three real cases on one line of steps, each cut where it stops, with the share that may be relied on above each step |
| Limit | Are we inside the line? | Rates against a drawn limit |
| Open comparison | Two results look rankable. Are they, and does the reader know? | **Open**: a shared baseline, two results, the missing side, then what the product says there today and with a yes |

Add a row when a page teaches a new shape.

## 2. Set up the round
`./new-round.sh <dir>` makes the folders and a `starter.html` carrying the app's current CSS, so designers spend their effort on the page's own visual. Then write, in this order and before seeing any draft:
1. `FACTS.md`: the only allowed facts, each with its denominator, time, and whether you counted it or someone reported it. List what is not measured.
2. `RUBRIC.md`: weight the signature visual most. A wrong figure caps the honesty score.
3. `BRIEF.md`: the story, what is required, the rules, and "one draft, one revision, your folder only".

Check quotas and Juice credits first. Send Juice only facts that are safe to share outside.

## 3. Grade
- Grade only after a designer reports done; they keep editing until then.
- `node shoot.cjs <out> name=/abs/page.html` renders 1100 and 390 px in light and dark and prints width, word count and smallest drawn text. Look at the pictures too.
- Check every figure against FACTS.md. Watch for a sliver of progress drawn for zero; Juice and models both do this.
- Give one meaning to solid fill on a page and hold every row to it. A full bar for "22 of 22 written" on a page where solid means "trusted" repeats the mistake the page exists to fix.
- Re-read the source files between drafts. Live work finishes mid-round and can sharpen or overturn the story; append a dated UPDATE to FACTS.md for the revision.
- If the signature visual and the worked example repeat the same steps, ask for one visual that carries both.
- Give written feedback, one revision, then merge the best parts. Say who graded.

## 4. Finish
- Write a script that recomputes every figure from the raw files and checks the page against it. Run it last: live work moves while you design. Written well, it becomes the page's collector.
- Refresh the merged page to the newest state; drafts keep the time they were made, and the comparison says so.
- `./compare.py <round-dir>` builds the side-by-side page from `rec/scores.json` and stops if a private string got in. Publish it privately.
- Check the merged page at both widths, both themes, and with every `<details>` open (`--open`).
- Hand over: what to build, which figures have no source yet, what the owner must decide.
- Once the owner approves and it is installed, freeze the page as an example: copy its view and figures to `portfolio/examples/<id>.json` and add it to the guide on `/design` (`report_guide` in `ui.py`). Frozen copies keep the lesson when the live page moves on.
- Add the new part to `KIT.md` and the new shape to the table above.

## Lessons from grading
- Put only the steps a case really passes through on its line. A step that belongs to a separate audit gets its own section; otherwise a line runs solid through a step marked broken.
- Designers cut words when told to, then add them back with the next fact. Print the count in the feedback.
- A model reuses one texture for two meanings unless the brief defines the fills. Define them in the brief.
- Before asking the owner to add something to a product, run the product on the worked example and read what it already prints. The addition may repeat it.
- When an ask rests on script matches, read all of them, or a stated sample, and print how many held.
- Check the page's status against the live workstream on install day; it can close or reopen while the design waits for approval.
- Quote only words the product really returns. Do not write field values up as if they were its sentence.
