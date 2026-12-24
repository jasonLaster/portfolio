"""Report blocks a workstream can compose in views/<id>.json under "blocks". Pure: data in, HTML out.
A block is {title, note, parts: [...]} or {two: [block, block]}. Every number is written as {figure}.
Part kinds: text, big, share, lim, reach, shift, open, sort, list, more. See DESIGN.md and the report-design skill."""
import html
import re

E = lambda value: html.escape(str(value))
FILLS = ("may", "not", "gap", "track", "done", "live", "est")   # one meaning each, see report.css

class Page:
    def __init__(self, figures, fill, left=""):
        self.figures, self._fill, self.left = figures, fill, left

    def get(self, key):
        """A figure that is missing must fail loudly: the page then shows '?' and no picture."""
        return self.figures[key]["value"]

    def say(self, text):
        return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", E(self._fill(text or "", self.figures)))

    def plain(self, text):
        return E(self._fill(text or "", self.figures).replace("**", ""))

    def bar(self, parts, cls=""):
        parts = [(kind, self.get(key), label) for kind, key, label in parts]
        total = sum(n for _, n, _ in parts)
        body = "".join(f'<i class="{kind}" style="flex:{n}"></i>' for kind, n, _ in parts if n > 0)
        label = ", ".join(f"{n:,} {text}" for _, n, text in parts)
        return f'<div class="bar {cls}" role="img" aria-label="{E(label)}, of {total:,}">{body}</div>'

    # ------------------------------------------------------------ part kinds

    def text(self, p):
        return f'<p class="s gap-t">{self.say(p["text"])}</p>'

    def big(self, p):
        note = f' <span class="s">{self.say(p["note"])}</span>' if p.get("note") else ""
        return f'<p class="big">{self.say(p["text"])}{note}</p>'

    def share(self, p):
        """Parts of one whole: [[fill, figure, label], ...] with a key under the bar."""
        key = " &ensp; ".join(f'<span class="nw"><span class="sw {kind}"></span>{self.get(k):,} {E(label)}</span>' for kind, k, label in p["share"])
        return self.bar(p["share"]) + f'<p class="m legend">{key}</p>'

    def lim(self, p):
        """Rates on one scale against a drawn limit: [[label, rate, bad, total], ...]."""
        rows = [(label, self.get(rate), self.get(bad), self.get(total)) for label, rate, bad, total in p["lim"]]
        limit = p.get("limit", 2)
        top = max([limit * 2] + [r[1] for r in rows]) * 1.05
        body = ""
        for label, rate, bad, total in rows:
            past = " past" if rate > limit else ""
            shown = f'<i style="width:{100 * rate / top:.1f}%"></i>' if rate > 0 else ""
            body += (f'<span>{E(label)}</span><span class="tr{past}" role="img" aria-label="{rate:.1f}%, limit {limit}%">{shown}</span>'
                     f'<span class="v{past}"><b>{rate:.1f}%</b> <span class="nw">{bad:,} of {total:,}</span></span>')
        return f'<div class="lim" style="--at:{100 * limit / top:.1f}%">{body}</div>'

    def reach(self, p):
        """How far each case gets along the same steps, cut where it stops."""
        steps, cases = p["reach"]["steps"], p["reach"]["cases"]
        out = "".join(f'<div class="hd"><b>{n}. {E(s["title"])}</b><span>{self.say(s["text"])}</span>{self.bar(s["bar"]) if s.get("bar") else ""}</div>'
                      for n, s in enumerate(steps, 1))
        for case in cases:
            stops = ""
            for stop in case["stops"]:
                state = stop.get("state", "ok")
                why = '<span class="why">Stops here</span>' if state == "cut" else ""
                end = f'<span class="end">{self.say(stop["end"])}</span>' if stop.get("end") else ""
                stops += f'<div class="stop {E(state)}">{why}{end}{self.say(stop.get("text"))}</div>'
            out += f'<div class="case"><h3>{E(case["title"])}</h3>{stops}</div>'
        return f'<div class="reach" style="--n:{len(steps)}">{out}</div>'

    def shift(self, p):
        """The same whole before and after. Ribbons show net moves out of the last group, when that is the one that shrinks."""
        s = p["shift"]
        rows = [(label, self.get(a), self.get(b)) for label, a, b in s["groups"]]
        before, after = sum(r[1] for r in rows), sum(r[2] for r in rows)
        if before != after:
            raise ValueError(f"shift totals differ: {before} and {after}")
        pct = lambda n: f"{100 * n / before:.2f}%"
        tones = ("sup", "unc", "con")
        gains = [b - a for _, a, b in rows]
        ribbons = all(g >= 0 for g in gains[:-1]) and gains[-1] < 0
        top = "".join(f'<span style="width:{pct(a)}"><b>{a:,}</b>{E(label)}</span>' for label, a, _ in rows)
        low = "".join(f'<span style="width:{pct(b)}"><b>{b:,}</b><em>{g:+,}</em></span>'.replace("-", "−", 1) if g < 0 else
                      f'<span style="width:{pct(b)}"><b>{b:,}</b><em>{g:+,}</em></span>' for (_, _, b), g in zip(rows, gains))
        bar1 = "".join(f'<i class="{tones[i]}" style="width:{pct(a)}"></i>' for i, (_, a, _) in enumerate(rows))
        bar2, paths, at, source = "", "", 0, before - rows[-1][1]
        for i, ((_, a, b), g) in enumerate(zip(rows, gains)):
            if g > 0 and ribbons:
                bar2 += f'<i class="{tones[i]}" style="width:{pct(a)}"></i><i class="go" style="width:{pct(g)}"></i>'
                left, start = at + a, source
                paths += (f'<path d="M{start} 0C{start} 18 {left} 12 {left} 30H{left + g}C{left + g} 12 {start + g} 18 {start + g} 0Z" fill="var(--live)" opacity=".3"/>')
                source += g
            else:
                bar2 += f'<i class="{tones[i]}" style="width:{pct(b)}"></i>'
            at += b
        words = "; ".join(f"{label}: {a:,} to {b:,}" for label, a, b in rows)
        picture = f'<svg viewBox="0 0 {before} 30" preserveAspectRatio="none" aria-hidden="true">{paths}</svg>' if ribbons else ""
        return (f'<div class="sh" role="img" aria-label="{E(words)}"><span></span><div class="lab t">{top}</div>'
                f'<span class="k">{E(s.get("before", "Before"))}</span><div class="row">{bar1}</div><span></span>{picture or "<span></span>"}'
                f'<span class="k">{E(s.get("after", "Now"))}</span><div class="row">{bar2}</div><span></span><div class="lab b">{low}</div></div>')

    def open(self, p):
        """Two results that share a baseline, with the comparison between them missing. The rows reuse the same three columns."""
        o = p["open"]
        node = lambda n: f'<div class="node"><strong>{self.say(n[0])}</strong><b>{self.say(n[1])}</b></div>'
        fork = ('<svg class="fork" viewBox="0 0 100 44" preserveAspectRatio="none" aria-hidden="true"><path d="M50 4L15 40M50 4L85 40" fill="none" '
                'stroke="currentColor" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>')
        rows = ""
        for row in o["rows"]:
            middle = f'<div class="say">{self.say(row["middle"])}</div>' if row.get("middle") else '<div class="hush">nothing</div>'
            rows += (f'<div class="rowname">{self.say(row["name"])}</div><div class="v">{self.say(row["left"])}</div>{middle}'
                     f'<div class="v">{self.say(row["right"])}</div>')
        key = f'<p class="s key-note">{self.say(o["key"])}</p>' if o.get("key") else ""
        return (f'<div class="side" role="group" aria-label="{self.plain(o["label"])}">'
                f'<div class="hub"><span class="m">{self.say(o["hub"][0])}</span><b>{self.say(o["hub"][1])}</b></div>{fork}'
                f'{node(o["left"])}<div class="open">{self.say(o["gap"][0])}<span class="m">{self.say(o["gap"][1])}</span></div>{node(o["right"])}{rows}</div>{key}')

    def sort(self, p):
        """Where each group should go: [[name, figure, "go" or "", reason], ...]. One scale; indigo marks the proposed group."""
        rows = [(name, self.get(k), go, why) for name, k, go, why in p["sort"]]
        top = max(n for _, n, _, _ in rows) or 1
        body = "".join(f'<span class="{E(go)}">{E(name)}</span><b>{n:,}</b><span class="tr"><i class="{E(go)}" style="width:{100 * n / top:.2f}%"></i></span>'
                       f'<span class="x">{self.say(why)}</span>' for name, n, go, why in rows)
        return f'<div class="sort">{body}</div>'

    def list(self, p):
        """Open work in plain words: [[text, note], ...]."""
        shape = '<svg class="g" viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="6" r="4" fill="none" stroke="var(--ink3)" stroke-width="1.5"/></svg>'
        return '<ul class="rows ms">' + "".join(f'<li>{shape}<span>{self.say(t)}</span><span class="m">{self.say(note)}</span></li>' for t, note in p["list"]) + "</ul>"

    def more(self, p):
        if len(p["rows"]) == 1:
            body = f'<p class="s">{self.say(p["rows"][0])}</p>'
        else:
            body = f'<ul class="risks s">{"".join(f"<li>{self.say(row)}</li>" for row in p["rows"])}</ul>'
        return f'<details class="more" data-key="{E(p["more"])}"><summary>{E(p["more"])}</summary>{body}</details>'

    # ------------------------------------------------------------ blocks

    def parts(self, many):
        kinds = ("shift", "reach", "open", "sort", "list", "lim", "share", "big", "more", "text")
        return "".join(getattr(self, next(k for k in kinds if k in p))(p) for p in many)

    def block(self, b):
        if b.get("left"):
            return self.left  # the app's own milestones section, placed where the page wants it
        if "two" in b:
            return f'<div class="two">{"".join(self.block(x) for x in b["two"])}</div>'
        parts = self.parts(b["parts"])
        note = f' <span class="m">{self.say(b["note"])}</span>' if b.get("note") else ""
        return f'<section><h2>{self.plain(b["title"])}{note}</h2>{parts}</section>'

def render(blocks, figures, fill, left=""):
    """One broken block must not hide the others, and must not vanish quietly."""
    page, out = Page(figures, fill, left), []
    for b in blocks:
        try:
            out.append(page.block(b))
        except Exception as error:
            out.append(f'<section><h2>{E(b.get("title", "Section"))}</h2><p class="s"><span class="off">Not shown.</span> {E(type(error).__name__)}: {E(error)}</p></section>')
    return "".join(out)

def texts(blocks):
    """(where, text, checkDigits) for facts.py. Case stories and folded source quotes may carry printed digits."""
    for b in blocks:
        if b.get("left"):
            continue
        if "two" in b:
            yield from texts(b["two"])
            continue
        where = "block " + b.get("title", "")
        yield where, b.get("title", ""), True
        yield where, b.get("note") or "", True
        for p in b["parts"]:
            for key in ("text", "note"):
                if key in p:
                    yield where, p[key], True
            for row in p.get("rows", []):
                yield where, row, False
            for _, _, _, why in p.get("sort", []):
                yield where, why, True
            for row in p.get("list", []):
                yield where, " ".join(row), True
            if "open" in p:  # one printed example, like a case story
                o = p["open"]
                for row in [o["hub"], o["left"], o["gap"], o["right"], [o["label"], o.get("key") or ""]]:
                    yield where, " ".join(row), False
                for row in o["rows"]:
                    yield where, " ".join(str(v) for v in row.values()), False
            if "reach" in p:
                for s in p["reach"]["steps"]:
                    yield where, s["text"], True
                for case in p["reach"]["cases"]:
                    for stop in case["stops"]:
                        yield where, (stop.get("end") or "") + " " + (stop.get("text") or ""), False

def keys(blocks):
    """Every figure a picture needs."""
    for b in blocks:
        if "two" in b:
            yield from keys(b["two"])
            continue
        for p in b.get("parts", []):
            for _, k, _ in p.get("share", []):
                yield k
            for row in p.get("lim", []):
                yield from row[1:]
            for row in p.get("sort", []):
                yield row[1]
            for row in (p.get("shift") or {}).get("groups", []):
                yield from row[1:]
            for s in (p.get("reach") or {}).get("steps", []):
                for _, k, _ in s.get("bar", []):
                    yield k
