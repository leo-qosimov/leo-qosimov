#!/usr/bin/env python3
"""One-off art for the profile: an ASCII portrait and a 3D ASCII name wordmark,
each inside a terminal window that "types" itself in, then holds.

    python scripts/art.py portrait <cutout.png>   # transparent PNG of you (background removed)
    python scripts/art.py wordmark LEO

Make the cutout with `pip install rembg` then `rembg i photo.jpg cutout.png`, or any
background remover. Output goes to cards/portrait.svg and cards/wordmark.svg.
Needs Pillow. Only re-run when your photo or name changes.
"""
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent.parent
CARDS = ROOT / "cards"
USER = "leo"
FONT = "'JetBrains Mono','SF Mono',Menlo,Consolas,'Liberation Mono',monospace"
BG, PANEL, BORDER, TEXT, MUTED, GREEN = "#0d1117", "#0f141b", "#30363d", "#d0d7de", "#7d8590", "#3fb950"


# ---------- terminal window chrome ----------
def window(w, h, title, body, footer=""):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}">
<style>
  .row{{opacity:0;animation:show 0s linear forwards}}
  .cur{{animation:blink 1s steps(1) infinite}}
  @keyframes show{{to{{opacity:1}}}}
  @keyframes blink{{50%{{opacity:0}}}}
</style>
<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="10" fill="{PANEL}" stroke="{BORDER}"/>
<path d="M.5 34 V10.5 a10 10 0 0 1 10-10 H{w-10.5} a10 10 0 0 1 10 10 V34 Z" fill="#161b22"/>
<line x1="0" y1="34" x2="{w}" y2="34" stroke="{BORDER}"/>
<circle cx="20" cy="17" r="6" fill="#ff5f57"/><circle cx="40" cy="17" r="6" fill="#febc2e"/><circle cx="60" cy="17" r="6" fill="#28c840"/>
<text x="{w/2}" y="22" text-anchor="middle" font-size="13" fill="{MUTED}">{escape(title)}</text>
{body}
{footer}
</svg>"""


def typed_rows(lines, x, y0, width, line_h, font_size, start=0.4, per_row=0.05, wipe=0.35, fill=TEXT, cursor=True):
    """Each row wipes in left->right (SMIL clip) with a block cursor riding the edge."""
    out = []
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        y = y0 + i * line_h
        t = start + i * per_row
        out.append(
            f'<clipPath id="r{i}"><rect x="{x}" y="{y - line_h:.1f}" width="0" height="{line_h + 2:.1f}">'
            f'<animate attributeName="width" from="0" to="{width}" begin="{t:.2f}s" dur="{wipe}s" fill="freeze"/></rect></clipPath>'
            f'<text clip-path="url(#r{i})" x="{x}" y="{y:.1f}" font-size="{font_size}" fill="{fill}" '
            f'textLength="{width}" lengthAdjust="spacingAndGlyphs" xml:space="preserve">{escape(line)}</text>')
        if cursor:
            out.append(
                f'<rect x="{x}" y="{y - line_h + 2:.1f}" width="{line_h * .55:.1f}" height="{line_h - 1:.1f}" fill="{GREEN}" opacity="0">'
                f'<animate attributeName="x" from="{x}" to="{x + width}" begin="{t:.2f}s" dur="{wipe}s" fill="freeze"/>'
                f'<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.01;.99;1" begin="{t:.2f}s" dur="{wipe}s" fill="freeze"/></rect>')
    return "\n".join(out)


def prompt_footer(w, h, cmd, answer, delay):
    return (f'<line x1="0" y1="{h-34}" x2="{w}" y2="{h-34}" stroke="{BORDER}"/>'
            f'<text x="16" y="{h-13}" font-size="13" fill="{MUTED}">{USER}@github:~$ <tspan fill="{TEXT}">{escape(cmd)}</tspan> '
            f'<tspan fill="{GREEN}" opacity="0">{escape(answer)}<animate attributeName="opacity" to="1" begin="{delay:.1f}s" dur=".01s" fill="freeze"/></tspan>'
            f'<tspan class="cur" fill="{GREEN}">█</tspan></text>')


# ---------- portrait ----------
RAMP = " .`:-=+*cs#%@"  # bright skin -> sparse, dark hair/eyes/shirt -> dense
GAMMA = float(__import__("os").environ.get("GAMMA", 2.0))
LINE_WEIGHT = float(__import__("os").environ.get("LINE_WEIGHT", 1.0))


def portrait(cutout_path, cols=120):
    src = Image.open(cutout_path).convert("RGBA")
    alpha = src.getchannel("A")
    bbox = alpha.point(lambda v: 255 if v > 40 else 0).getbbox()
    src = src.crop(bbox)
    # keep head & shoulders: crop to roughly square from the top
    w, h = src.size
    src = src.crop((0, 0, w, min(h, int(w * 1.05))))
    alpha = src.getchannel("A")
    gray = Image.new("RGB", src.size, "white")
    gray.paste(src, mask=alpha)
    gray = gray.convert("L")
    # local contrast + line emphasis so eyes, brows and mouth survive at ascii resolution
    m = alpha.point(lambda v: 255 if v > 128 else 0)
    gray = ImageOps.autocontrast(gray, cutoff=1, mask=m)
    gray = gray.point(lambda v: int(255 * (v / 255) ** GAMMA))     # <1 darkens mid-tones: face gets shading
    blur1, blur2 = gray.filter(ImageFilter.GaussianBlur(1)), gray.filter(ImageFilter.GaussianBlur(4))
    ridges = ImageChops.subtract(blur2, blur1)                     # dark thin lines -> bright
    ridges = ImageOps.autocontrast(ridges, cutoff=2)
    gray = ImageChops.subtract(gray, ridges.point(lambda v: int(v * LINE_WEIGHT)))
    gray = ImageChops.composite(gray, Image.new("L", gray.size, 255), alpha.point(lambda v: 255 if v > 128 else 0))

    cell_aspect = 1.875                                             # char height / width
    rows = round(cols * gray.height / gray.width / cell_aspect)
    small = gray.resize((cols, rows), Image.LANCZOS)
    n = len(RAMP) - 1
    lines = ["".join(RAMP[n - small.getpixel((x, y)) * n // 255] for x in range(cols)).rstrip() for y in range(rows)]
    lines = [l.ljust(cols) for l in lines]

    W, H = 840, 880
    pad = 28
    art_w = W - 2 * pad
    cell_w = art_w / cols
    line_h = cell_w * cell_aspect
    font_size = round(cell_w / .6, 2)
    y0 = 34 + (H - 68 - rows * line_h) / 2 + line_h
    body = typed_rows(lines, pad, y0, art_w, line_h, font_size, per_row=0.045)
    done = 0.4 + rows * 0.045 + 0.4
    svg = window(W, H, f"{USER}@github: ~$ ./portrait.sh", body,
                 prompt_footer(W, H, "whoami", "Leo Qosimov", done))
    (CARDS / "portrait.svg").write_text(svg, encoding="utf-8")
    print(f"cards/portrait.svg  {cols}x{rows} chars, animation {done:.1f}s")


# ---------- 3D wordmark ----------
def wordmark(text, height_rows=13):
    font_path = next((p for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                                  "/Library/Fonts/Arial Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"] if Path(p).exists()), None)
    font = ImageFont.truetype(font_path, 200) if font_path else ImageFont.load_default()
    l, t, r, b = font.getbbox(text)
    img = Image.new("L", (r - l + 20, b - t + 20), 0)
    ImageDraw.Draw(img).text((10 - l, 10 - t), text, font=font, fill=255)
    cols = round(height_rows * img.width / img.height * 1.875)
    small = img.resize((cols, height_rows), Image.LANCZOS)
    face = [[small.getpixel((x, y)) > 110 for x in range(cols)] for y in range(height_rows)]
    D = 2                                                           # extrusion depth (down-right)
    gw, gh = cols + D + 1, height_rows + D
    grid = [[" "] * gw for _ in range(gh)]
    for d in range(D, 0, -1):                                       # back to front: side walls
        for y in range(height_rows):
            for x in range(cols):
                if face[y][x]:
                    grid[y + d][x + d] = ":" if d == D else "/"
    for y in range(height_rows):                                    # front face, with a lit top-left edge
        for x in range(cols):
            if face[y][x]:
                edge = (y == 0 or not face[y - 1][x]) or (x == 0 or not face[y][x - 1])
                grid[y][x] = "%" if edge else "@"
    lines = ["".join(r) for r in grid]

    W, H = 840, 420
    pad = 40
    art_w = W - 2 * pad
    cell_w = art_w / gw
    line_h = min(cell_w * 1.875, (H - 120) / gh)
    font_size = round(min(cell_w / .6, line_h / 1.15), 2)
    y0 = 34 + (H - 68 - gh * line_h) / 2 + line_h
    body = typed_rows(lines, pad, y0, art_w, line_h, font_size, per_row=0.08, wipe=0.45, fill=GREEN)
    done = 0.4 + gh * 0.08 + 0.5
    svg = window(W, H, f"{USER}@github: ~$ ./wordmark.sh --3d", body,
                 prompt_footer(W, H, "echo $ROLE", "learning to build · one commit at a time", done))
    (CARDS / "wordmark.svg").write_text(svg, encoding="utf-8")
    print(f"cards/wordmark.svg  {gw}x{gh} chars")


if __name__ == "__main__":
    CARDS.mkdir(exist_ok=True)
    if len(sys.argv) < 3 or sys.argv[1] not in ("portrait", "wordmark"):
        sys.exit(__doc__)
    portrait(sys.argv[2]) if sys.argv[1] == "portrait" else wordmark(sys.argv[2])
