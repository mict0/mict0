#!/usr/bin/env python3
"""Build the Element451-branded GitHub profile cards.

Writes SVG cards to assets/generated/ (light + dark variants) and refreshes the
"recently active" list in README.md between the RECENT markers.

Usage:
  GITHUB_TOKEN=... python scripts/build_profile.py          # live data
  python scripts/build_profile.py --sample                  # offline preview data

No third-party dependencies: standard library only.
"""
import base64
import datetime as dt
import html
import json
import os
import random
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
OUT = ASSETS / "generated"
CFG = json.loads((ROOT / "profile.json").read_text())

# ---------------------------------------------------------------- brand tokens
ORANGE, FOREST, IVORY, SKY, BLUSH = "#FE5000", "#003A2A", "#F7F7EF", "#00C2FE", "#F6C0E6"
THEMES = {
    "light": {
        "bg": IVORY, "border": "#DEDDD4", "ink": FOREST, "muted": "#326156",
        "accent": "#B33800",            # Orange 700: orange text at small sizes
        "big": ORANGE,                  # large numbers may use base Orange
        "rule": ORANGE, "track": "#ECEBE2",
        "scale": ["#E8E7DE", "#FFDCCD", "#FF9666", "#FE5000", "#B33800"],
        "logo": "Element451-Logo-Icon-Orange.svg",
    },
    "dark": {
        "bg": FOREST, "border": "#326156", "ink": IVORY, "muted": "#98B0AA",
        "accent": "#FF9666", "big": ORANGE, "rule": ORANGE, "track": "#002C1F",
        "scale": ["#002C1F", "#6B2200", "#B33800", "#FE5000", "#FF9666"],
        "logo": "Element451-Logo-Icon-OffWhite.svg",
    },
}
# Categorical order from the brand system (section 7)
CATEGORICAL = [ORANGE, FOREST, "#008DBA", "#FF9666", "#65897F", "#FF50CA"]
CATEGORICAL_DARK = [ORANGE, IVORY, SKY, "#FF9666", "#98B0AA", "#FF50CA"]
W = 840


# ---------------------------------------------------------------- helpers
def b64(path):
    return base64.b64encode(Path(path).read_bytes()).decode()


def font_css():
    f = ASSETS / "fonts"
    faces = [
        ("Fraunces", "normal", 400, "fraunces.woff2"),
        ("Fraunces", "italic", 400, "fraunces-italic.woff2"),
        ("Poppins", "normal", 400, "poppins.woff2"),
        ("Poppins", "normal", 600, "poppins-semibold.woff2"),
    ]
    return "".join(
        f"@font-face{{font-family:'{n}';font-style:{s};font-weight:{w};"
        f"src:url(data:font/woff2;base64,{b64(f / file)}) format('woff2');}}"
        for n, s, w, file in faces
    )


BASE_CSS = """
.d{font-family:'Fraunces',Georgia,serif;font-weight:400}
.di{font-family:'Fraunces',Georgia,serif;font-style:italic;font-weight:400}
.b{font-family:'Poppins','Helvetica Neue',Arial,sans-serif;font-weight:400}
.s{font-family:'Poppins','Helvetica Neue',Arial,sans-serif;font-weight:600}
.eb{font-family:'Poppins','Helvetica Neue',Arial,sans-serif;font-weight:600;letter-spacing:.08em;text-transform:uppercase}
.rise{}
@keyframes rise{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.draw{stroke-dasharray:1000;animation:draw 1.2s ease-out .2s both}
@keyframes draw{from{stroke-dashoffset:1000}to{stroke-dashoffset:0}}
@media (prefers-reduced-motion:reduce){.rise,.draw,.cell{animation:none!important;stroke-dashoffset:0!important}}
"""


def svg(width, height, body, extra_css="", title=""):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">'
        f"<title>{html.escape(title)}</title>"
        f"<style>{font_css()}{BASE_CSS}{extra_css}</style>{body}</svg>"
    )


def logo(file, x, y, w, h):
    """Place an official logo file unmodified (as a data URI, so its CSS can't leak)."""
    data = b64(ASSETS / file)
    return (f'<image x="{x}" y="{y}" width="{w}" height="{h}" '
            f'href="data:image/svg+xml;base64,{data}"/>')


def fmt(n):
    return f"{n:,}"


def esc(s):
    return html.escape(str(s))


# ---------------------------------------------------------------- data
def gql(query, variables):
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        sys.exit("Set GITHUB_TOKEN (or run with --sample).")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        out = json.load(r)
    if "errors" in out:
        sys.exit(json.dumps(out["errors"], indent=2))
    return out["data"]


QUERY = """
query($login:String!){
  user(login:$login){
    followers{totalCount}
    contributionsCollection{
      totalCommitContributions totalPullRequestContributions
      totalPullRequestReviewContributions totalIssueContributions
      restrictedContributionsCount
      contributionCalendar{totalContributions weeks{contributionDays{date contributionCount weekday}}}
    }
    repositories(first:100, ownerAffiliations:OWNER, isFork:false, orderBy:{field:PUSHED_AT, direction:DESC}){
      totalCount
      nodes{name description url pushedAt isPrivate stargazerCount
        primaryLanguage{name}
        languages(first:10, orderBy:{field:SIZE, direction:DESC}){edges{size node{name}}}}
    }
  }
}"""


def live_data():
    u = gql(QUERY, {"login": CFG["username"]})["user"]
    cc = u["contributionsCollection"]
    days = [d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    langs = Counter()
    for r in u["repositories"]["nodes"]:
        for e in r["languages"]["edges"]:
            langs[e["node"]["name"]] += e["size"]
    repos = [r for r in u["repositories"]["nodes"] if not r["isPrivate"]][:5]
    return {
        "days": [(d["date"], d["contributionCount"]) for d in days],
        "total": cc["contributionCalendar"]["totalContributions"],
        "commits": cc["totalCommitContributions"],
        "prs": cc["totalPullRequestContributions"],
        "reviews": cc["totalPullRequestReviewContributions"],
        "issues": cc["totalIssueContributions"],
        "private": cc["restrictedContributionsCount"],
        "langs": langs,
        "repos": repos,
    }


def sample_data():
    rnd = random.Random(451)
    today = dt.date.today()
    start = today - dt.timedelta(days=364 + (today.weekday() + 1) % 7)
    days, d = [], start
    while d <= today:
        wd = (d.weekday() + 1) % 7  # 0 = Sunday, like GitHub
        busy = 0.15 if wd in (0, 6) else 0.85
        season = 1.4 if d.month in (2, 3, 9, 10) else 1.0
        n = 0 if rnd.random() > busy else int(rnd.expovariate(1 / (5 * season)))
        days.append((d.isoformat(), n))
        d += dt.timedelta(days=1)
    total = sum(n for _, n in days)
    return {
        "days": days, "total": total,
        "commits": int(total * .62), "prs": int(total * .14), "reviews": int(total * .17),
        "issues": int(total * .04), "private": int(total * .55),
        "langs": Counter({"Python": 820_000, "TypeScript": 410_000, "SQL": 190_000,
                          "JavaScript": 120_000, "PHP": 60_000, "Go": 22_000}),
        "repos": [
            {"name": "sis-connectors", "description": "Adapters for campus SIS exports", "url": "#", "primaryLanguage": {"name": "Python"}, "stargazerCount": 12, "pushedAt": today.isoformat()},
            {"name": "dagster-playground", "description": "Pipeline patterns and experiments", "url": "#", "primaryLanguage": {"name": "Python"}, "stargazerCount": 4, "pushedAt": today.isoformat()},
            {"name": "csv-sentinel", "description": "Schema drift checks for inbound files", "url": "#", "primaryLanguage": {"name": "TypeScript"}, "stargazerCount": 7, "pushedAt": today.isoformat()},
        ],
    }


# ---------------------------------------------------------------- stats
def streaks(days):
    counts = [n for _, n in days]
    longest = run = 0
    for n in counts:
        run = run + 1 if n else 0
        longest = max(longest, run)
    i = len(counts) - 1
    if counts and counts[i] == 0:  # today not counted yet; start from yesterday
        i -= 1
    cur = 0
    while i >= 0 and counts[i]:
        cur += 1
        i -= 1
    return cur, longest


def busiest_weekday(days):
    tot = Counter()
    for date, n in days:
        tot[dt.date.fromisoformat(date).strftime("%A")] += n
    return tot.most_common(1)[0][0] if tot else "-"


# ---------------------------------------------------------------- cards
def header():
    h = 300
    head = CFG["headline"]
    body = f"""
<rect width="{W}" height="{h}" rx="8" fill="{FOREST}"/>
<g class="rise" style="animation-delay:.05s">{logo('Element451-Logo-Primary-OffWhite.svg', 40, 30, 150, 48)}</g>
<line class="draw" x1="206" y1="54" x2="{W-40}" y2="54" stroke="{IVORY}" stroke-width="1" opacity=".6"/>
<text class="eb rise" style="animation-delay:.15s" x="40" y="124" font-size="13" fill="{IVORY}">{esc(CFG['name'])}</text>
<text class="d rise" style="animation-delay:.25s" x="38" y="188" font-size="58" fill="{IVORY}">{esc(head[0])}<tspan class="di" fill="{ORANGE}">{esc(head[1])}</tspan>{esc(head[2])}</text>
<text class="d rise" style="animation-delay:.4s" x="40" y="236" font-size="20" fill="{IVORY}" opacity=".92">{esc(CFG['role'])}</text>
<text class="b rise" style="animation-delay:.5s" x="40" y="266" font-size="13" fill="#98B0AA">Based in {esc(CFG['location'])}</text>
"""
    anim = ".rise{animation:rise .6s ease-out both}@media (prefers-reduced-motion:reduce){.rise{animation:none!important}}"
    return svg(W, h, body, anim, title=f"{CFG['name']}, {CFG['role']}")


def contributions(theme, data):
    t = THEMES[theme]
    days = data["days"]
    first = dt.date.fromisoformat(days[0][0])
    offset = (first.weekday() + 1) % 7
    weeks = (offset + len(days) + 6) // 7
    left, top, cell, gap = 52, 160, 11, 3
    pitch = cell + gap
    grid_w = weeks * pitch
    left = (W - grid_w) / 2 + 14
    h = top + 7 * pitch + 92
    mx = max((n for _, n in days), default=0) or 1

    def level(n):
        if n == 0:
            return 0
        r = n / mx
        return 1 if r <= .25 else 2 if r <= .5 else 3 if r <= .75 else 4

    cells, months, last_month = [], [], None
    for i, (date, n) in enumerate(days):
        idx = i + offset
        wk, wd = divmod(idx, 7)
        x, y = left + wk * pitch, top + wd * pitch
        d = dt.date.fromisoformat(date)
        cells.append(
            f'<rect class="cell" style="animation-delay:{wk*0.012:.3f}s" x="{x:.1f}" y="{y}" '
            f'width="{cell}" height="{cell}" rx="2" fill="{t["scale"][level(n)]}">'
            f'<title>{n} contribution{"s" if n != 1 else ""} on {d:%b %-d, %Y}</title></rect>')
        if d.day <= 7 and wd == 0 and d.month != last_month:
            months.append(f'<text class="b" x="{x:.1f}" y="{top-10}" font-size="11" fill="{t["muted"]}">{d:%b}</text>')
            last_month = d.month
    wdl = "".join(f'<text class="b" x="{left-10:.1f}" y="{top + r*pitch + 9}" font-size="10" text-anchor="end" fill="{t["muted"]}">{lbl}</text>'
                  for r, lbl in ((1, "Mon"), (3, "Wed"), (5, "Fri")))

    cur, longest = streaks(days)
    best_day, best_n = max(days, key=lambda x: x[1])
    stats = [
        (fmt(cur), "day current streak"),
        (fmt(longest), "day longest streak"),
        (fmt(best_n), f"on my best day, {dt.date.fromisoformat(best_day):%b %-d}"),
        (busiest_weekday(days), "is my busiest weekday"),
    ]
    sw = W / 4
    stat_svg = "".join(
        f'<text class="d" x="{24 + i*sw:.0f}" y="{h-48}" font-size="26" fill="{t["ink"]}">{esc(v)}</text>'
        f'<text class="b" x="{24 + i*sw:.0f}" y="{h-26}" font-size="12" fill="{t["muted"]}">{esc(l)}</text>'
        for i, (v, l) in enumerate(stats))
    legend_x = W - 24 - 5 * 15 - 40
    legend = (f'<text class="b" x="{legend_x-8}" y="44" font-size="11" text-anchor="end" fill="{t["muted"]}">Less</text>'
              + "".join(f'<rect x="{legend_x + i*15}" y="34" width="11" height="11" rx="2" fill="{c}"/>' for i, c in enumerate(t["scale"]))
              + f'<text class="b" x="{legend_x + 5*15 + 4}" y="44" font-size="11" fill="{t["muted"]}">More</text>')

    body = f"""
<rect x=".5" y=".5" width="{W-1}" height="{h-1}" rx="8" fill="{t['bg']}" stroke="{t['border']}"/>
<text class="eb" x="24" y="44" font-size="11" fill="{t['accent']}">Contributions · last 12 months</text>
{legend}
<line class="draw" x1="24" y1="60" x2="{W-24}" y2="60" stroke="{t['rule']}" stroke-width="1"/>
<text class="d rise" x="22" y="112" font-size="22" fill="{t['ink']}"><tspan font-size="44" fill="{t['big']}">{fmt(data['total'])}</tspan><tspan dx="12">contributions, </tspan><tspan class="di">and counting</tspan></text>
{''.join(months)}{wdl}{''.join(cells)}
<line x1="24" y1="{h-84}" x2="{W-24}" y2="{h-84}" stroke="{t['border']}" stroke-width="1"/>
{stat_svg}
"""
    css = ""
    return svg(W, h, body, css, title=f"{data['total']} contributions in the last year")


def stats(theme, data):
    t = THEMES[theme]
    pal = CATEGORICAL if theme == "light" else CATEGORICAL_DARK
    h = 262
    nums = [(data["commits"], "commits"), (data["prs"], "pull requests"),
            (data["reviews"], "code reviews"), (data["issues"], "issues")]
    half = W / 2
    cw = (half - 24 - 16) / 2
    num_svg = "".join(
        f'<g class="rise" style="animation-delay:{.1+i*.08:.2f}s">'
        f'<text class="d" x="{24 + (i%2)*cw:.0f}" y="{112 + (i//2)*76}" font-size="38" fill="{t["big"] if i==0 else t["ink"]}">{fmt(v)}</text>'
        f'<text class="b" x="{26 + (i%2)*cw:.0f}" y="{134 + (i//2)*76}" font-size="12" fill="{t["muted"]}">{l}</text></g>'
        for i, (v, l) in enumerate(nums))

    excl = set(CFG.get("exclude_languages", []))
    langs = [(k, v) for k, v in data["langs"].most_common() if k not in excl]
    tot = sum(v for _, v in langs) or 1
    top = langs[:5]
    other = tot - sum(v for _, v in top)
    if other > 0:
        top.append(("Other", other))
    x0, bw, by = half + 16, half - 40, 92
    bar, x, rows = [], x0, []
    for i, (name, v) in enumerate(top):
        wpx = bw * v / tot
        col = pal[i] if name != "Other" else t["border"]
        bar.append(f'<rect x="{x:.1f}" y="{by}" width="{max(wpx-2,1):.1f}" height="10" fill="{col}"/>')
        x += wpx
        r, c = divmod(i, 2)
        lx, ly = x0 + c * (bw / 2), by + 42 + r * 28
        rows.append(f'<rect x="{lx}" y="{ly-9}" width="10" height="10" rx="5" fill="{col}"/>'
                    f'<text class="b" x="{lx+18}" y="{ly}" font-size="13" fill="{t["ink"]}">{esc(name)} '
                    f'<tspan fill="{t["muted"]}">{100*v/tot:.0f}%</tspan></text>')
    priv = (f'<text class="b" x="24" y="{h-14}" font-size="11" fill="{t["muted"]}">'
            f'Includes {fmt(data["private"])} contributions to private repositories.</text>') if data["private"] else ""
    body = f"""
<rect x=".5" y=".5" width="{W-1}" height="{h-1}" rx="8" fill="{t['bg']}" stroke="{t['border']}"/>
<text class="eb" x="24" y="44" font-size="11" fill="{t['accent']}">This year at a glance</text>
<text class="eb" x="{x0}" y="44" font-size="11" fill="{t['accent']}">Languages I write</text>
<line class="draw" x1="24" y1="60" x2="{W-24}" y2="60" stroke="{t['rule']}" stroke-width="1"/>
<line x1="{half}" y1="84" x2="{half}" y2="{h-36}" stroke="{t['border']}" stroke-width="1"/>
{num_svg}
<g class="rise" style="animation-delay:.3s"><clipPath id="bc"><rect x="{x0}" y="{by}" width="{bw}" height="10" rx="5"/></clipPath>
<g clip-path="url(#bc)">{''.join(bar)}</g>{''.join(rows)}</g>
{priv}
"""
    return svg(W, h, body, title="Contribution stats and languages")


def update_readme(data):
    readme = ROOT / "README.md"
    if not readme.exists():
        return
    lines = []
    for r in data["repos"][:5]:
        lang = (r.get("primaryLanguage") or {}).get("name") or ""
        desc = f" · {r['description']}" if r.get("description") else ""
        meta = f" <sub>{lang}</sub>" if lang else ""
        lines.append(f"- [**{r['name']}**]({r['url']}){desc}{meta}")
    block = "\n".join(lines) or "- Nothing public yet. Check back soon."
    text = re.sub(r"(<!--RECENT:START-->).*?(<!--RECENT:END-->)",
                  lambda m: f"{m.group(1)}\n{block}\n{m.group(2)}", readme.read_text(), flags=re.S)
    readme.write_text(text)


def main():
    data = sample_data() if "--sample" in sys.argv else live_data()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "header.svg").write_text(header())
    for th in THEMES:
        (OUT / f"contributions-{th}.svg").write_text(contributions(th, data))
        (OUT / f"stats-{th}.svg").write_text(stats(th, data))
    if "--sample" not in sys.argv:
        update_readme(data)
    print(f"Built cards for {CFG['username']}: {data['total']} contributions.")


if __name__ == "__main__":
    main()
