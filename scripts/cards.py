#!/usr/bin/env python3
"""Daily card from real GitHub data: cards/stats.svg (GitHub already shows the contribution graph).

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
    (CARDS / "stats.svg").write_text(stats_card(s), encoding="utf-8")
    print(f"cards updated: {s['total']} contributions, streak {s['cur']}, longest {s['best']}")


if __name__ == "__main__":
    main()
