#!/usr/bin/env python3
"""Daily cards from real GitHub data: cards/heatmap.svg and cards/stats.svg.

Runs in GitHub Actions (env GITHUB_TOKEN, GH_USER). `--demo` uses random data for previews.
Standard library only.
"""
import datetime as dt
import json
import os
import random
import sys
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
CARDS = ROOT / "cards"
USER = os.environ.get("GH_USER", "leo-qosimov")
SHORT = os.environ.get("PROMPT_NAME", "leo")
FONT = "'JetBrains Mono','SF Mono',Menlo,Consolas,'Liberation Mono',monospace"
PANEL, BOX, BORDER, TEXT, MUTED, GREEN = "#0f141b", "#161b22", "#30363d", "#e6edf3", "#7d8590", "#3fb950"
LEVELS = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]


# ---------- data ----------
def fetch():
    q = """query($login:String!){ user(login:$login){ contributionsCollection{ contributionCalendar{
           weeks{ contributionDays{ date contributionCount } } } } } }"""
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": q, "variables": {"login": USER}}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": "profile-cards"})
    with urllib.request.urlopen(req) as r:
        data = json.load(r)
    if "errors" in data:
        sys.exit(f"GraphQL error: {data['errors']}")
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return [(dt.date.fromisoformat(d["date"]), d["contributionCount"]) for w in weeks for d in w["contributionDays"]]


def demo():
    today = dt.date.today()
    d = today - dt.timedelta(days=364 + (today.weekday() + 1) % 7)
    out = []
    while d <= today:
        out.append((d, max(0, int(random.gauss(14, 10))) if random.random() > .12 else 0))
        d += dt.timedelta(days=1)
    return out


def stats(days):
    counts = [c for _, c in days]
    total, active = sum(counts), sum(1 for c in counts if c)
    best_len = run = 0
    run_start = None
    for i, (d, c) in enumerate(days):
        if c:
            run = run + 1
            if run == 1:
                run_start = d
            if run > best_len:
                best_len, best_range = run, (run_start, d)
        else:
            run = 0
    # current streak: today may still be empty without breaking it
    cur, i = 0, len(days) - 1
    if i >= 0 and days[i][1] == 0:
        i -= 1
    end = days[i][0] if i >= 0 else None
    while i >= 0 and days[i][1]:
        cur += 1
        i -= 1
    cur_range = (days[i + 1][0], end) if cur else None
    best_day = max(days, key=lambda x: x[1]) if days else (None, 0)
    months = {}
    for d, c in days:
        months[(d.year, d.month)] = months.get((d.year, d.month), 0) + c
    months = [(dt.date(y, m, 1), v) for (y, m), v in sorted(months.items())][-12:]
    return dict(total=total, active=active, n=len(days), cur=cur, cur_range=cur_range, best=best_len,
                best_range=best_range if best_len else None, best_day=best_day,
                avg=round(total / active, 1) if active else 0, months=months)


def rng(r):
    return f"{r[0]:%b %-d} – {r[1]:%b %-d}" if r else "start today"


# ---------- heatmap ----------
def heatmap(days, s):
    cell, gap = 13, 3
    weeks = []
    for d, c in days:
        if not weeks or d.weekday() == 6:
            weeks.append([])
        weeks[-1].append((d, c))
    weeks = weeks[-53:]
    left, top = 56, 46
    W = left + len(weeks) * (cell + gap) + 18
    H = top + 7 * (cell + gap) + 54
    q = sorted(c for _, c in days if c)
    cuts = [q[int(len(q) * f)] for f in (.25, .5, .75)] if q else [1, 2, 3]

    def lvl(c):
        return 0 if c == 0 else 1 + sum(c > k for k in cuts)

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">',
         """<style>.m{fill:#7d8590;font-size:11px}
         .c{opacity:0;transform-box:fill-box;transform-origin:center;animation:pop .45s cubic-bezier(.3,1.6,.5,1) forwards}
         .f{opacity:0;animation:fade .6s ease forwards}
         @keyframes pop{0%{opacity:0;transform:scale(.2)}100%{opacity:1;transform:scale(1)}}
         @keyframes fade{to{opacity:1}}</style>""",
         f'<rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="10" fill="{PANEL}" stroke="{BORDER}"/>']
    last = None
    for wi, wk in enumerate(weeks):
        first = wk[0][0]
        if first.day <= 7 and first.month != last and wi < len(weeks) - 2:
            o.append(f'<text class="m" x="{left + wi * (cell + gap)}" y="{top - 9}">{first:%b}</text>')
            last = first.month
        for d, c in wk:
            r = (d.weekday() + 1) % 7
            delay = .15 + wi * .028 + r * .012
            o.append(f'<rect class="c" style="animation-delay:{delay:.2f}s" x="{left + wi * (cell + gap)}" y="{top + r * (cell + gap)}" '
                     f'width="{cell}" height="{cell}" rx="3" fill="{LEVELS[lvl(c)]}"><title>{c} on {d:%b %-d, %Y}</title></rect>')
    for r, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        o.append(f'<text class="m" x="16" y="{top + r * (cell + gap) + 10}">{lab}</text>')
    y = top + 7 * (cell + gap) + 20
    end = .15 + len(weeks) * .028
    o.append(f'<text class="f" style="animation-delay:{end:.1f}s" x="{left}" y="{y}" font-size="13" fill="{TEXT}" font-weight="700">'
             f'{s["total"]:,} contributions in the last year</text>')
    lx = W - 18 - 5 * (cell + gap) - 74
    o.append(f'<text class="m" x="{lx}" y="{y}">Less</text>')
    for i, col in enumerate(LEVELS):
        o.append(f'<rect x="{lx + 34 + i * (cell + gap)}" y="{y - 11}" width="{cell}" height="{cell}" rx="3" fill="{col}"/>')
    o.append(f'<text class="m" x="{lx + 38 + 5 * (cell + gap)}" y="{y}">More</text></svg>')
    return "\n".join(o)


# ---------- stats card (terminal window, same size as the portrait) ----------
def stats_card(s):
    W, H = 840, 880
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">',
         """<style>.l{fill:#7d8590;font-size:17px}.s{fill:#7d8590;font-size:15px}
         .b{opacity:0;animation:rise .55s cubic-bezier(.2,.8,.2,1) forwards}
         .bar{transform-box:fill-box;transform-origin:bottom;transform:scaleY(0);animation:grow .9s cubic-bezier(.2,.8,.2,1) forwards}
         .f{opacity:0;animation:fade .5s ease forwards}
         @keyframes rise{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
         @keyframes grow{to{transform:scaleY(1)}}@keyframes fade{to{opacity:1}}</style>""",
         f'<rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="10" fill="{PANEL}" stroke="{BORDER}"/>',
         f'<path d="M.5 34 V10.5 a10 10 0 0 1 10-10 H{W-10.5} a10 10 0 0 1 10 10 V34 Z" fill="{BOX}"/>',
         f'<line x1="0" y1="34" x2="{W}" y2="34" stroke="{BORDER}"/>',
         '<circle cx="20" cy="17" r="6" fill="#ff5f57"/><circle cx="40" cy="17" r="6" fill="#febc2e"/><circle cx="60" cy="17" r="6" fill="#28c840"/>',
         f'<text x="{W/2}" y="22" text-anchor="middle" font-size="13" fill="{MUTED}">{SHORT}@github: ~$ ./stats.sh</text>']
    bd, bc = s["best_day"]
    boxes = [
        ("current streak", f'{s["cur"]}', "days", rng(s["cur_range"]), True),
        ("longest streak", f'{s["best"]}', "days", rng(s["best_range"]), False),
        ("contributions", f'{s["total"]:,}', "", "in the last year", False),
        ("active days", f'{s["active"]}', f'/ {s["n"]}', f'{round(100 * s["active"] / max(s["n"], 1))}% of the year', False),
        ("best day", f'{bc}', "", f"{bd:%b %-d}" if bd and bc else "—", False),
        ("avg / active day", f'{s["avg"]}', "", "contributions", False),
    ]
    pad, gap = 24, 16
    bw, bh = (W - 2 * pad - gap) / 2, 132
    for i, (lab, val, unit, sub, hi) in enumerate(boxes):
        x = pad + (i % 2) * (bw + gap)
        y = 34 + pad + (i // 2) * (bh + gap)
        vw = len(val) * 27
        o.append(f'<g class="b" style="animation-delay:{.25 + i * .12:.2f}s">'
                 f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="8" fill="{BOX}" stroke="{BORDER}"/>'
                 f'<text class="l" x="{x + 20}" y="{y + 34}">$ {lab}</text>'
                 f'<text x="{x + 20}" y="{y + 86}" font-size="46" font-weight="700" fill="{GREEN if hi else TEXT}">{escape(val)}</text>'
                 + (f'<text class="l" x="{x + 30 + vw}" y="{y + 86}" font-size="20">{escape(unit)}</text>' if unit else "")
                 + f'<text class="s" x="{x + 20}" y="{y + 114}">{escape(sub)}</text></g>')
    # contributions / month
    cy = 34 + pad + 3 * (bh + gap)
    ch = H - cy - pad
    o.append(f'<g class="b" style="animation-delay:1s"><rect x="{pad}" y="{cy}" width="{W - 2 * pad}" height="{ch}" rx="8" fill="{BOX}" stroke="{BORDER}"/>'
             f'<text class="l" x="{pad + 20}" y="{cy + 34}">$ contributions / month</text></g>')
    months = s["months"]
    mmax = max((v for _, v in months), default=0) or 1
    top_i = max(range(len(months)), key=lambda i: months[i][1]) if months else -1
    slot = (W - 2 * pad - 40) / max(len(months), 1)
    base, ceil = cy + ch - 40, cy + 74
    for i, (m, v) in enumerate(months):
        h = max(3, (base - ceil) * v / mmax)
        x = pad + 20 + i * slot
        col = GREEN if i == top_i else "#238636"
        o.append(f'<rect class="bar" style="animation-delay:{1.2 + i * .07:.2f}s" x="{x + slot * .18:.1f}" y="{base - h:.1f}" '
                 f'width="{slot * .64:.1f}" height="{h:.1f}" rx="3" fill="{col}"><title>{m:%b %Y}: {v}</title></rect>')
        o.append(f'<text class="s" x="{x + slot / 2:.1f}" y="{base + 26}" text-anchor="middle">{m:%b}'[:-3] + m.strftime("%b")[0] + '</text>')
        if i == top_i and v:
            o.append(f'<text class="f" style="animation-delay:{2.2:.1f}s" x="{x + slot / 2:.1f}" y="{base - h - 10:.1f}" '
                     f'text-anchor="middle" font-size="15" fill="{TEXT}">{v:,}</text>')
    o.append("</svg>")
    return "\n".join(o)


def main():
    days = demo() if "--demo" in sys.argv else fetch()
    s = stats(days)
    CARDS.mkdir(exist_ok=True)
    (CARDS / "heatmap.svg").write_text(heatmap(days, s), encoding="utf-8")
    (CARDS / "stats.svg").write_text(stats_card(s), encoding="utf-8")
    print(f"cards updated: {s['total']} contributions, streak {s['cur']}, longest {s['best']}")


if __name__ == "__main__":
    main()
