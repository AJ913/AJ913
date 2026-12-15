#!/usr/bin/env python3
"""Generate the square-built profile cards (dark + light) as animated SVGs.

Every card is drawn out of contribution-style squares that build in, hold,
clear and build again. Data comes from the GitHub GraphQL API when a token
is available (GH_TOKEN / GITHUB_TOKEN); otherwise sample data is used so the
cards can be previewed offline.

Usage: python scripts/generate.py [--sample] [--static]
"""
import datetime as dt
import hashlib
import io
import json
import os
import sys
import urllib.request
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
CFG = json.loads((ROOT / "config.json").read_text())
STATIC = "--static" in sys.argv  # no animation (for screenshots)

W = 840          # full card width
HALF = 414       # half card width
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"

THEMES = {
    "dark": {
        "bg": "#0d1117", "border": "#21262d", "text": "#e6edf3", "muted": "#7d8590",
        "accent": "#ff3b3b", "empty": "#161b22",
        "levels": ["#161b22", "#4a1015", "#86161d", "#c41f28", "#ff3b3b"],
    },
    "light": {
        "bg": "#ffffff", "border": "#d0d7de", "text": "#1f2328", "muted": "#656d76",
        "accent": "#d1242f", "empty": "#ebedf0",
        "levels": ["#ebedf0", "#ffc9c4", "#ff8a80", "#e5413a", "#b3141c"],
    },
}

# 5x7 pixel font for the banner and big numbers
GLYPHS = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01111", "10000", "10000", "10011", "10001", "10001", "01111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "J": ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "10101", "01010"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "K_": ["10010", "10100", "11000", "10100", "10010", "00000", "00000"],
    " ": ["00000"] * 7,
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
}


# --------------------------------------------------------------------------- data

def gql(query, variables, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.loads(r.read())
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]


QUERY = """
query($login: String!) {
  user(login: $login) {
    name avatarUrl
    pullRequests { totalCount }
    issues { totalCount }
    contributionsCollection {
      totalCommitContributions restrictedContributionsCount
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes { name stargazerCount languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } } }
    }
    pinnedItems(first: 6, types: REPOSITORY) {
      nodes { ... on Repository { name description isPrivate primaryLanguage { name color }
        repositoryTopics(first: 3) { nodes { topic { name } } } } }
    }
  }
}"""


def fetch(login, token):
    u = gql(QUERY, {"login": login}, token)["user"]
    cc = u["contributionsCollection"]
    days = [d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    langs = {}
    colors = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
            colors[e["node"]["name"]] = e["node"]["color"]
    pinned = []
    for n in u["pinnedItems"]["nodes"]:
        if not n or n.get("isPrivate"):
            continue
        pinned.append({
            "repo": n["name"], "description": n.get("description") or "",
            "language": (n.get("primaryLanguage") or {}).get("name", ""),
            "tags": [t["topic"]["name"] for t in n["repositoryTopics"]["nodes"]],
        })
    return {
        "avatar": u["avatarUrl"],
        "commits": cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        "prs": u["pullRequests"]["totalCount"],
        "issues": u["issues"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
        "repos": u["repositories"]["totalCount"],
        "total": cc["contributionCalendar"]["totalContributions"],
        "days": [(d["date"], d["contributionCount"]) for d in days],
        "langs": langs, "lang_colors": colors, "pinned": pinned,
    }


def sample():
    import random
    rnd = random.Random(913)
    today = dt.date.today()
    start = today - dt.timedelta(days=today.weekday() + 1 + 52 * 7)
    days = []
    d = start
    while d <= today:
        busy = 0.35 + 0.45 * (1 if 150 < (d - start).days < 200 else 0)
        days.append((d.isoformat(), rnd.choice([1, 2, 3, 5, 8, 12]) if rnd.random() < busy else 0))
        d += dt.timedelta(days=1)
    return {
        "avatar": "https://avatars.githubusercontent.com/u/113326686?v=4", "commits": 412, "prs": 23, "issues": 9, "stars": 31, "repos": 38,
        "total": sum(c for _, c in days), "days": days,
        "langs": {"Python": 5.1e6, "Jupyter Notebook": 3.2e6, "Java": 9e5, "JavaScript": 7e5,
                  "HTML": 3e5, "CSS": 1.5e5},
        "lang_colors": {}, "pinned": [],
    }


# --------------------------------------------------------------------------- svg helpers

N_DELAY = 24
CYCLE = 9  # seconds per build/hold/clear loop


def style(t, extra=""):
    if STATIC:
        anim = ""
    else:
        delays = "".join(f".d{i}{{animation-delay:{i * 0.07:.2f}s}}" for i in range(N_DELAY))
        anim = (
            f"@keyframes b{{0%{{opacity:0;transform:scale(.2)}}6%{{opacity:1;transform:scale(1)}}"
            f"82%{{opacity:1;transform:scale(1)}}90%,100%{{opacity:0;transform:scale(.2)}}}}"
            f"@keyframes f{{0%,8%{{opacity:0}}16%,84%{{opacity:1}}92%,100%{{opacity:0}}}}"
            f".q{{animation:b {CYCLE}s ease-out infinite both;transform-box:fill-box;transform-origin:center}}"
            f".t{{animation:f {CYCLE}s ease-out infinite both}}{delays}"
        )
    return (f"<style>text{{font-family:{FONT};fill:{t['text']}}}.m{{fill:{t['muted']}}}"
            f".a{{fill:{t['accent']}}}{anim}{extra}</style>")


def svg(w, h, t, body, extra_style=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f"{style(t, extra_style)}"
            f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="10" fill="{t["bg"]}" stroke="{t["border"]}"/>'
            f"{body}</svg>")


def sq(x, y, s, color, d, rx=1.5):
    return f'<rect class="q d{d % N_DELAY}" x="{x:.1f}" y="{y:.1f}" width="{s:.1f}" height="{s:.1f}" rx="{rx}" fill="{color}"/>'


def txt(x, y, s, size=12, cls="", d=0, weight="normal", anchor="start"):
    c = f't d{d % N_DELAY} {cls}'.strip()
    return (f'<text class="{c}" x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}">{escape(str(s))}</text>')


def title(x, y, t, name, cmd=""):
    out = f'<rect x="{x}" y="{y - 10}" width="10" height="10" rx="2" fill="{t["accent"]}"/>'
    out += txt(x + 16, y, name, 14, weight="bold")
    if cmd:
        out += txt(x + 24 + len(name) * 8.6, y, cmd, 12, "m")
    return out


def pixel_text(s, x, y, cell, gap, color_fn, d0=0):
    out, cx = [], x
    for ch in s.upper():
        g = GLYPHS.get(ch, GLYPHS[" "])
        for r, row in enumerate(g):
            for c, v in enumerate(row):
                if v == "1":
                    col = c + (cx - x) / cell
                    out.append(sq(cx + c * cell, y + r * cell, cell - gap, color_fn(r, c), d0 + int(col)))
        cx += 6 * cell
    return "".join(out), cx - x - cell


def wrap(s, n):
    words, lines, cur = s.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines


def fmt(n):
    return f"{n / 1000:.1f}K".replace(".0K", "K") if n >= 1000 else str(n)


# --------------------------------------------------------------------------- cards

def portrait_grid(avatar_url, n=44):
    """Return n x n luminance levels (0-4) from the avatar, or None."""
    if not avatar_url:
        return None
    try:
        from PIL import Image, ImageOps
        with urllib.request.urlopen(avatar_url + "&s=200" if "?" in avatar_url else avatar_url + "?s=200",
                                    timeout=30) as r:
            img = Image.open(io.BytesIO(r.read())).convert("L")
        w0, h0 = img.size
        img = img.crop((w0 // 25, h0 // 25, w0 - w0 // 25, h0 - h0 // 25))  # drop photo borders
        img = ImageOps.autocontrast(ImageOps.fit(img, (n, n)))
        px = img.load()
        bg = sorted(px[c, 0] for c in range(n))[n // 2]  # top row median = background
        # flood-fill the background from the top and side edges
        empty, stack = set(), [(0, c) for c in range(n)] + [(r, 0) for r in range(n)] + [(r, n - 1) for r in range(n)]
        while stack:
            r, c = stack.pop()
            if (r, c) in empty or not (0 <= r < n and 0 <= c < n) or abs(px[c, r] - bg) > 40:
                continue
            empty.add((r, c))
            stack += [(r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)]
        vals = sorted(px[c, r] for r in range(n) for c in range(n) if (r, c) not in empty) or [0]
        cuts = [vals[len(vals) * k // 4] for k in (1, 2, 3)]  # quartiles -> 4 red levels
        grid = [[0 if (r, c) in empty else 1 + sum(px[c, r] > x for x in cuts) for c in range(n)] for r in range(n)]
        return grid
    except Exception as e:  # noqa: BLE001
        print("avatar skipped:", e, file=sys.stderr)
        return None


def identicon(login, n=44):
    h = hashlib.sha256(login.encode()).digest()
    k = 11
    base = [[(h[(r * 6 + min(c, k - 1 - c)) % 32] >> (c % 3)) % 5 for c in range(k)] for r in range(k)]
    f = n // k
    return [[base[r // f][c // f] for c in range(n)] for r in range(n)]


def header(t, data):
    h = 280
    grid = data.get("_portrait") or identicon(CFG["login"])
    n, cell = len(grid), 5.6
    ox, oy = 26, 16
    body = []
    for r in range(n):
        for c in range(n):
            lv = grid[r][c]
            if lv == 0:
                continue
            body.append(sq(ox + c * cell, oy + r * cell, cell - 1, t["levels"][lv], (r + c) // 4, 1))
    lv = t["levels"]
    banner, bw = pixel_text(CFG["banner"], 0, 0, 17, 3,
                            lambda r, c: lv[4] if (r + c) % 5 else lv[3], 6)
    bx = 300 + max(0, (W - 300 - 30 - bw) / 2)
    body.append(f'<g transform="translate({bx:.0f},40)">{banner}</g>')
    body.append(txt(300, 198, CFG["tagline"], 14, d=14))
    body.append(txt(300, 222, f"⌖ {CFG['location']}", 12, "m", d=16))
    body.append(txt(300, 244, f"github.com/{CFG['login']}", 12, "a", d=18))
    return svg(W, h, t, "".join(body))


def about(t, data):
    items = CFG["about"]
    h = 60 + 26 * len(items)
    body = [title(24, 34, t, "about", "git log --graph")]
    x0 = 34
    body.append(f'<rect class="t d1" x="{x0 - 1}" y="56" width="2" height="{26 * (len(items) - 1)}" fill="{t["accent"]}"/>')
    for i, msg in enumerate(items):
        y = 60 + 26 * i
        body.append(sq(x0 - 6, y - 10, 12, t["accent"], i * 3, 6))
        sha = hashlib.sha1(msg.encode()).hexdigest()[:7]
        body.append(txt(x0 + 18, y, sha, 12, "a", d=i * 3 + 1))
        off = x0 + 84
        if i == 0:
            body.append(txt(off, y, "(HEAD -> main)", 12, "a", d=1))
            off += 124
        body.append(txt(off, y, msg, 12, d=i * 3 + 2))
    return svg(W, h, t, "".join(body))


def stack(t, data):
    items = CFG["stack"]
    per_row = 8
    rows = (len(items) + per_row - 1) // per_row
    h = 60 + rows * 96
    cnt = len(items)
    body = [title(24, 34, t, "stack", f"ls ~/stack | wc -l  {cnt}")]
    step = (W - 48) / per_row
    for i, it in enumerate(items):
        r, c = divmod(i, per_row)
        cx = 24 + c * step + step / 2
        y = 56 + r * 96
        cell = 9
        x0 = cx - 2.5 * cell
        for rr in range(5):
            for cc in range(5):
                corner = (rr in (0, 4)) and (cc in (0, 4))
                if corner:
                    continue
                body.append(sq(x0 + cc * cell, y + rr * cell, cell - 1.5, it["color"], i * 2 + rr, 1))
        body.append(f'<text class="t d{(i * 2 + 4) % N_DELAY}" x="{cx}" y="{y + 28}" font-size="16" '
                    f'font-weight="bold" text-anchor="middle" stroke="{it["color"]}" stroke-width="5" '
                    f'paint-order="stroke" style="fill:#0d1117">{escape(it["abbr"])}</text>')
        body.append(txt(cx, y + 66, it["name"], 11, "m", d=i * 2 + 5, anchor="middle"))
    return svg(W, h, t, "".join(body))


def stats(t, data):
    h = 230
    body = [title(24, 34, t, "stats", "gh api user")]
    vals = [("commits", data["commits"]), ("PRs", data["prs"]), ("issues", data["issues"]),
            ("stars", data["stars"]), ("repos", data["repos"])]
    colw = (HALF - 40) / len(vals)
    top = max(v for _, v in vals) or 1
    for i, (label, v) in enumerate(vals):
        cx = 20 + colw * i + colw / 2
        # column of squares, height by value (log-ish)
        import math
        k = max(1, round(8 * math.log1p(v) / math.log1p(top)))
        for j in range(k):
            lvl = 1 + min(3, j * 4 // 8)
            body.append(sq(cx - 8, 170 - 13 * (j + 1), 11, t["levels"][lvl], i * 3 + j, 1.5))
            body.append(sq(cx + 4, 170 - 13 * (j + 1), 11, t["levels"][min(4, lvl + 1)], i * 3 + j + 1, 1.5))
        body.append(txt(cx, 192, fmt(v), 16, d=i * 3 + 9, weight="bold", anchor="middle"))
        body.append(txt(cx, 212, label, 11, "m", d=i * 3 + 10, anchor="middle"))
    return svg(HALF, h, t, "".join(body))


def languages(t, data):
    h = 230
    body = [title(24, 34, t, "languages", "linguist --top")]
    langs = sorted(data["langs"].items(), key=lambda kv: -kv[1])[:6]
    total = sum(v for _, v in langs) or 1
    cols = 18
    for i, (name, v) in enumerate(langs):
        y = 62 + i * 26
        pct = v / total
        filled = max(1, round(pct * cols))
        body.append(txt(24, y + 9, name[:12], 11, d=i * 2))
        for c in range(cols):
            col = t["levels"][4 - min(3, i * 3 // 4)] if c < filled else t["empty"]
            body.append(sq(132 + c * 12, y, 10, col, i * 2 + c // 2, 1.5))
        body.append(txt(HALF - 24, y + 9, f"{pct * 100:.1f}%", 11, "m", d=i * 2 + 9, anchor="end"))
    return svg(HALF, h, t, "".join(body))


def streak(t, data):
    days = data["days"][-371:]
    first = dt.date.fromisoformat(days[0][0])
    pad = (first.weekday() + 1) % 7  # weeks start Sunday
    cells = [None] * pad + days
    weeks = (len(cells) + 6) // 7
    cell = 11.2
    gx, gy = 54, 64
    h = gy + 7 * cell + 40
    body = [title(24, 34, t, "streak", "git log --since=1.year")]
    counts = sorted(c for _, c in days if c)
    q = [counts[int(len(counts) * f)] if counts else 1 for f in (0.25, 0.5, 0.75)]

    def level(c):
        if c == 0:
            return 0
        return 1 + sum(c > x for x in q)

    last_month = None
    for i, d in enumerate(cells):
        w, r = divmod(i, 7)
        if d is None:
            continue
        date = dt.date.fromisoformat(d[0])
        if r == 0 and date.month != last_month and date.day <= 7:
            body.append(txt(gx + w * cell, gy - 8, date.strftime("%b"), 10, "m", d=w // 3))
            last_month = date.month
        lv = level(d[1])
        body.append(sq(gx + w * cell, gy + r * cell, cell - 2.4, t["levels"][lv], w // 3 + r, 2))
    for r, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        body.append(txt(24, gy + r * cell + 8, lab, 9, "m"))
    # current streak
    cur = 0
    for k, (_, c) in enumerate(reversed(days)):
        if c:
            cur += 1
        elif k > 0:  # today may still be empty
            break
    longest = run = 0
    for _, c in days:
        run = run + 1 if c else 0
        longest = max(longest, run)
    rx = gx + weeks * cell + 12
    body.append(txt(rx, gy + 14, f"{data['total']:,}", 20, "a", d=20, weight="bold"))
    body.append(txt(rx, gy + 30, "contributions", 10, "m", d=20))
    body.append(txt(rx, gy + 52, f"{cur} day{'' if cur == 1 else 's'}", 14, "a", d=21, weight="bold"))
    body.append(txt(rx, gy + 66, "current streak", 10, "m", d=21))
    body.append(txt(rx, gy + 86, f"best {longest}d", 10, "m", d=22))
    return svg(int(max(W, rx + 110)), int(h), t, "".join(body))


def project(t, p, idx):
    h = 140
    body = []
    body.append(sq(22, 22, 14, t["accent"], 0, 3))
    body.append(txt(44, 34, p["repo"], 15, "a", d=1, weight="bold"))
    body.append(txt(48 + len(p["repo"]) * 9.1, 34, "Public", 10, "m", d=2))
    for i in range(3 if len(p["repo"]) < 26 else 0):
        body.append(sq(HALF - 30 - i * 12, 24, 9, t["levels"][4 - i], 3 + i, 1.5))
    for j, line in enumerate(wrap(p.get("description") or "", 50)[:3]):
        body.append(txt(22, 62 + j * 18, line, 12, d=4 + j))
    y = 120
    x = 22
    if p.get("language"):
        body.append(f'<circle class="t d8" cx="{x + 5}" cy="{y - 4}" r="5" fill="{t["accent"]}"/>')
        body.append(txt(x + 16, y, p["language"], 11, d=8))
        x += 30 + len(p["language"]) * 7
    for k, tag in enumerate(p.get("tags", [])[:3]):
        body.append(txt(x, y, tag, 11, "m", d=9 + k))
        x += 18 + len(tag) * 7
    return svg(HALF, h, t, "".join(body))


ICONS = {  # 7x7 glyph icons for social buttons
    "github": ["0111110", "1111111", "1101011", "1111111", "1111111", "0110110", "0010100"],
    "linkedin": ["1111111", "1011111", "1111111", "1010001", "1010101", "1010101", "1111111"],
    "email": ["1111111", "1100011", "1010101", "1001001", "1000001", "1000001", "1111111"],
    "instagram": ["1111111", "1000011", "1011101", "1010101", "1011101", "1000001", "1111111"],
    "x": ["1000001", "0100010", "0010100", "0001000", "0010100", "0100010", "1000001"],
    "website": ["0111110", "1010101", "1111111", "1010101", "1111111", "1010101", "0111110"],
}


def social(t, name):
    w, h = 150, 44
    g = ICONS.get(name.lower(), ICONS["website"])
    body = []
    for r, row in enumerate(g):
        for c, v in enumerate(row):
            if v == "1":
                body.append(sq(14 + c * 3.4, 12 + r * 3.4, 2.8, t["accent"], r + c, .5))
    body.append(txt(48, 27, name, 13, d=6, weight="bold"))
    return svg(w, h, t, "".join(body))


# --------------------------------------------------------------------------- main

def main():
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if "--sample" in sys.argv or not token:
        print("using sample data")
        data = sample()
    else:
        data = fetch(CFG["login"], token)
    data["_portrait"] = portrait_grid(data.get("avatar"))
    projects = data["pinned"] if CFG.get("use_pinned") and data["pinned"] else CFG["projects"]
    projects = projects[:4]
    known = {p["repo"].lower(): p for p in CFG["projects"]}
    for p in projects:  # fill gaps in pinned repos from config.json
        k = known.get(p["repo"].lower(), {})
        p["description"] = p.get("description") or k.get("description") or "Work in progress."
        p["tags"] = p.get("tags") or k.get("tags", [])
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.svg"):
        old.unlink()
    for mode, t in THEMES.items():
        cards = {"header": header, "about": about, "stack": stack, "stats": stats,
                 "languages": languages, "streak": streak}
        for name, fn in cards.items():
            (OUT / f"{name}-{mode}.svg").write_text(fn(t, data))
        for i, p in enumerate(projects):
            (OUT / f"project{i}-{mode}.svg").write_text(project(t, p, i))
        for s in CFG["socials"]:
            (OUT / f"social-{s['name'].lower()}-{mode}.svg").write_text(social(t, s["name"]))
    write_readme(projects)


def pic(name, width=None, alt=""):
    w = f' width="{width}"' if width else ""
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">'
            f'<img src="assets/{name}-light.svg"{w} alt="{escape(alt or name)}"></picture>')


def write_readme(projects):
    login = CFG["login"]
    lines = [
        "<!-- Generated by scripts/generate.py. Edit config.json, not this file. -->",
        '<div align="center">', "",
        pic("header", "100%", CFG["banner"]), "",
        pic("about", "100%", "about"), "",
        pic("stack", "100%", "stack"), "",
        pic("stats", "49%", "stats") + " " + pic("languages", "49%", "languages"), "",
        pic("streak", "100%", "streak"), "",
    ]
    for i in range(0, len(projects), 2):
        row = []
        for j in range(i, min(i + 2, len(projects))):
            row.append(f'<a href="https://github.com/{login}/{projects[j]["repo"]}">'
                       f'{pic(f"project{j}", "49%", projects[j]["repo"])}</a>')
        lines += [" ".join(row), ""]
    socials = [f'<a href="{s["url"]}">{pic("social-" + s["name"].lower(), None, s["name"])}</a>'
               for s in CFG["socials"]]
    lines += ["&nbsp;".join(socials), "", "</div>", ""]
    (ROOT / "README.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
