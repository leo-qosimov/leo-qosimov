#!/usr/bin/env python3
"""Generate an animated, terminal-style GitHub profile dashboard (dashboard.svg).

Runs in GitHub Actions. Needs env GITHUB_TOKEN and GH_USER.
With --demo it uses random data (for local previews).
"""
import datetime as dt
import io
import json
import os
import random
import sys
import urllib.request
from collections import OrderedDict
from xml.sax.saxutils import escape

USER = os.environ.get("GH_USER", "leo-qosimov")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("OUT", "dashboard.svg")

# ---------- palette ----------
BG = "#0d1117"
PANEL = "#161b22"
BORDER = "#30363d"
TEXT = "#c9d1d9"
MUTED = "#8b949e"
GREEN = "#39d353"
LEVELS = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]
FONT = "'JetBrains Mono','Fira Code',Consolas,Menlo,monospace"


# ---------- data ----------
def gql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "User-Agent": "profile-dashboard"},
    )
    with urllib.request.urlopen(req) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(f"GraphQL error: {data['errors']}")
    return data["data"]


def fetch():
    q = """
    query($login:String!){ user(login:$login){
      name avatarUrl(size:200)
      contributionsCollection{ contributionCalendar{ totalContributions
        weeks{ contributionDays{ date contributionCount } } } } } }"""
    u = gql(q, {"login": USER})["user"]
    days = [
        (dt.date.fromisoformat(d["date"]), d["contributionCount"])
        for w in u["contributionsCollection"]["contributionCalendar"]["weeks"]
        for d in w["contributionDays"]
    ]
    return u["avatarUrl"], days


def demo():
    today = dt.date.today()
    start = today - dt.timedelta(days=364 + (today.weekday() + 1) % 7)
    days, d = [], start
    while d <= today:
        days.append((d, max(0, int(random.gauss(4, 4))) if random.random() > 0.25 else 0))
        d += dt.timedelta(days=1)
    return None, days


# ---------- stats ----------
def stats(days):
    counts = [c for _, c in days]
    total = sum(counts)
    active = sum(1 for c in counts if c)
    # streaks
    longest = cur = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    for c in reversed(counts[:-1] if counts and counts[-1] == 0 else counts):
        if not c:
            break
        cur += 1
    best_day, best = max(days, key=lambda x: x[1]) if days else (None, 0)
    monthly = OrderedDict()
    for d, c in days:
        key = (d.year, d.month)
        monthly[key] = monthly.get(key, 0) + c
    months = [(dt.date(y, m, 1).strftime("%b"), v) for (y, m), v in monthly.items()][-12:]
    return dict(
        total=total, active=active, longest=longest, current=cur,
        best=best, best_day=best_day.strftime("%b %-d") if best_day else "-",
        avg=round(total / active, 1) if active else 0, months=months,
    )


# ---------- ascii avatar ----------
RAMP = " .,:;-=+*#%@"


def subject_mask(img):
    """255 = person, 0 = background. Flood-fills the (smooth) background from the photo's edges."""
    from PIL import ImageChops, ImageDraw, ImageFilter
    w, h = img.size
    b = img.filter(ImageFilter.GaussianBlur(3)).convert("RGB")
    seeds = [(x, 0) for x in range(0, w, 20)]
    seeds += [(x, y) for y in range(0, int(h * .9), 20) for x in (0, w - 1)]
    for pt in seeds:
        if b.getpixel(pt) != (255, 0, 0):
            ImageDraw.floodfill(b, pt, (255, 0, 0), thresh=14)
    r, g, _ = b.split()
    bg = ImageChops.subtract(r, g).point(lambda v: 255 if v > 200 else 0)
    return ImageChops.invert(bg.filter(ImageFilter.MaxFilter(5)))


def ascii_avatar(url, cols=78, rows=34):
    """Photo -> ASCII: background removed, inverted tone + edges so features survive on a dark terminal."""
    if not url:
        return [""] * rows
    try:
        from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps
    except ImportError:
        return ["pip install pillow".center(cols)] + [""] * (rows - 1)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "x"})) as r:
        img = Image.open(io.BytesIO(r.read())).convert("L")
    img = img.resize((460, 460))
    mask = subject_mask(img)
    w, h = img.size
    box = (int(w * .12), 0, int(w * .88), int(h * .76))  # head & shoulders
    img, mask = img.crop(box), mask.crop(box)
    tone = ImageOps.autocontrast(ImageOps.invert(img), cutoff=1, mask=mask)
    edges = ImageOps.autocontrast(img.filter(ImageFilter.GaussianBlur(1)).filter(ImageFilter.FIND_EDGES))
    mix = ImageChops.add(ImageEnhance.Brightness(tone).enhance(.85),
                         ImageEnhance.Brightness(edges).enhance(.9))
    mix = ImageChops.multiply(mix, mask).resize((cols, rows), Image.LANCZOS)
    n = len(RAMP) - 1
    return ["".join(RAMP[mix.getpixel((x, y)) * n // 255] for x in range(cols)).rstrip()
            for y in range(rows)]


# ---------- svg ----------
def level(c, mx):
    if c == 0:
        return 0
    q = c / mx if mx else 0
    return 1 if q <= .25 else 2 if q <= .5 else 3 if q <= .75 else 4


def build(avatar_lines, days, s):
    W, H = 900, 640
    o = []
    add = o.append
    add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">')
    add(f"""<style>
      .t{{fill:{TEXT};font-size:13px}} .m{{fill:{MUTED};font-size:11px}} .g{{fill:{GREEN}}}
      .big{{font-size:26px;font-weight:700;fill:{GREEN}}}
      .cell{{opacity:0;animation:pop .35s ease-out forwards}}
      .row{{opacity:0;animation:fade .25s linear forwards}}
      .bar{{transform-box:fill-box;transform-origin:bottom;transform:scaleY(0);animation:grow .8s cubic-bezier(.2,.8,.2,1) forwards}}
      .type{{overflow:hidden}}
      .cursor{{animation:blink 1s steps(1) infinite}}
      .fadein{{opacity:0;animation:fade .6s ease forwards}}
      @keyframes pop{{from{{opacity:0;transform:scale(.3)}}to{{opacity:1;transform:scale(1)}}}}
      @keyframes fade{{to{{opacity:1}}}}
      @keyframes grow{{to{{transform:scaleY(1)}}}}
      @keyframes blink{{50%{{opacity:0}}}}
      @keyframes typing{{from{{width:0}}}}
      .cell{{transform-box:fill-box;transform-origin:center}}
    </style>""")
    add(f'<rect width="{W}" height="{H}" rx="14" fill="{BG}" stroke="{BORDER}"/>')
    # title bar
    for i, col in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]):
        add(f'<circle cx="{22 + i * 18}" cy="20" r="6" fill="{col}"/>')
    add(f'<text x="{W/2}" y="24" text-anchor="middle" class="m">{escape(USER)}@github: ~</text>')
    add(f'<line x1="0" y1="38" x2="{W}" y2="38" stroke="{BORDER}"/>')

    def prompt(y, cmd, delay):
        txt = f"{USER}@github ~ $ {cmd}"
        width = len(txt) * 7.9
        add(f'<clipPath id="c{y}"><rect x="{(W-width)/2}" y="{y-15}" height="20" width="{width}">'
            f'<animate attributeName="width" from="0" to="{width}" begin="{delay}s" dur="1s" fill="freeze"/></rect></clipPath>')
        add(f'<text x="{W/2}" y="{y}" text-anchor="middle" class="t" font-weight="700" clip-path="url(#c{y})">'
            f'<tspan class="g">{escape(USER)}@github</tspan> ~ $ {escape(cmd)}</text>')

    # ---- contributions ----
    prompt(66, "./contributions.sh", 0)
    cell, gap = 12, 3
    weeks = []
    for d, c in days:
        if not weeks or d.weekday() == 6:
            weeks.append([])
        weeks[-1].append((d, c))
    weeks = weeks[-53:]
    gx = (W - len(weeks) * (cell + gap)) / 2 + 14
    gy = 98
    mx = max((c for _, c in days), default=0)
    last_month = None
    for wi, wk in enumerate(weeks):
        m = wk[0][0].strftime("%b")
        if m != last_month and wk[0][0].day <= 7:
            add(f'<text x="{gx + wi*(cell+gap)}" y="{gy-8}" class="m">{m}</text>')
            last_month = m
        for d, c in wk:
            r = (d.weekday() + 1) % 7
            delay = 1.0 + wi * 0.025 + r * 0.01
            add(f'<rect class="cell" style="animation-delay:{delay:.2f}s" x="{gx + wi*(cell+gap)}" '
                f'y="{gy + r*(cell+gap)}" width="{cell}" height="{cell}" rx="2" fill="{LEVELS[level(c, mx)]}">'
                f'<title>{d}: {c}</title></rect>')
    for r, lab in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        add(f'<text x="{gx-30}" y="{gy + r*(cell+gap) + 10}" class="m">{lab}</text>')
    add(f'<text x="{gx}" y="{gy + 7*(cell+gap) + 16}" class="t fadein" style="animation-delay:2.4s">'
        f'<tspan class="g" font-weight="700">{s["total"]:,}</tspan> contributions in the last year</text>')
    # legend
    lx = gx + len(weeks) * (cell + gap) - 5 * (cell + gap) - 70
    ly = gy + 7 * (cell + gap) + 6
    add(f'<text x="{lx}" y="{ly+10}" class="m">Less</text>')
    for i, col in enumerate(LEVELS):
        add(f'<rect x="{lx + 32 + i*(cell+gap)}" y="{ly}" width="{cell}" height="{cell}" rx="2" fill="{col}"/>')
    add(f'<text x="{lx + 36 + 5*(cell+gap)}" y="{ly+10}" class="m">More</text>')

    # ---- whoami ----
    prompt(250, "whoami", 2.6)
    py, ph = 268, 352
    # left panel: ascii avatar
    add(f'<rect x="24" y="{py}" width="410" height="{ph}" rx="8" fill="{PANEL}" stroke="{BORDER}"/>')
    add(f'<text x="38" y="{py+18}" class="m">~/portrait.txt</text>')
    fs = 7.2
    for i, line in enumerate(avatar_lines):
        add(f'<text class="row" style="animation-delay:{3.4 + i*0.045:.2f}s" x="{229 - 78*0.6*fs/2:.1f}" y="{py + 38 + i*fs*1.14:.1f}" '
            f'font-size="{fs}" fill="{TEXT}" xml:space="preserve">{escape(line)}</text>')
    add(f'<text x="38" y="{py+ph-14}" class="m">rendered from github avatar <tspan class="g cursor">█</tspan></text>')

    # right panel: stats + bars
    rx0, rw = 450, 426
    add(f'<rect x="{rx0}" y="{py}" width="{rw}" height="{ph}" rx="8" fill="{PANEL}" stroke="{BORDER}"/>')
    add(f'<text x="{rx0+14}" y="{py+18}" class="m">~/stats.json</text>')
    boxes = [
        ("current streak", f'{s["current"]}', "days"),
        ("longest streak", f'{s["longest"]}', "days"),
        ("contributions", f'{s["total"]:,}', "last year"),
        ("active days", f'{s["active"]}', f'/ {len(days)}'),
        ("best day", f'{s["best"]}', s["best_day"]),
        ("avg / active day", f'{s["avg"]}', "contribs"),
    ]
    bw, bh = 192, 50
    for i, (lab, val, sub) in enumerate(boxes):
        x = rx0 + 14 + (i % 2) * (bw + 14)
        y = py + 30 + (i // 2) * (bh + 8)
        add(f'<g class="fadein" style="animation-delay:{3.4 + i*0.2:.1f}s">'
            f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="6" fill="{BG}" stroke="{BORDER}"/>'
            f'<text x="{x+10}" y="{y+15}" class="m">$ {lab}</text>'
            f'<text x="{x+10}" y="{y+42}" class="big">{escape(val)}</text>'
            f'<text x="{x+bw-10}" y="{y+42}" text-anchor="end" class="m">{escape(sub)}</text></g>')
    # monthly bars
    cy = py + 30 + 3 * (bh + 8) + 4
    ch = py + ph - cy - 12
    add(f'<rect x="{rx0+14}" y="{cy}" width="{rw-28}" height="{ch}" rx="6" fill="{BG}" stroke="{BORDER}"/>')
    add(f'<text x="{rx0+24}" y="{cy+16}" class="m">$ contributions / month</text>')
    months = s["months"]
    mmax = max((v for _, v in months), default=1) or 1
    n = len(months) or 1
    slot = (rw - 48) / n
    base = cy + ch - 18
    top = cy + 26
    for i, (lab, v) in enumerate(months):
        h = max(2, (base - top) * v / mmax)
        x = rx0 + 24 + i * slot
        add(f'<rect class="bar" style="animation-delay:{4.6 + i*0.08:.2f}s" x="{x+3:.1f}" y="{base-h:.1f}" '
            f'width="{slot-6:.1f}" height="{h:.1f}" rx="2" fill="{GREEN}"><title>{lab}: {v}</title></rect>')
        add(f'<text x="{x + slot/2:.1f}" y="{base+12}" text-anchor="middle" class="m" font-size="9">{lab[0]}</text>')
    add("</svg>")
    return "\n".join(o)


def main():
    if "--demo" in sys.argv:
        avatar, days = demo()
        avatar = os.environ.get("AVATAR_URL")
    else:
        avatar, days = fetch()
    s = stats(days)
    svg = build(ascii_avatar(avatar), days, s)
    with open(OUT, "w") as f:
        f.write(svg)
    print(f"wrote {OUT}: {s['total']} contributions, streak {s['current']}")


if __name__ == "__main__":
    main()
