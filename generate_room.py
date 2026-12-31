#!/usr/bin/env python3
"""Generate 4 Pixel Studio SVGs (room, about, projects, activity) for Chqrety."""

import datetime
import hashlib
import html
import json
import math
import os
import sys
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "Chqrety")
LAT, LON, CITY = -6.9667, 110.4167, "Semarang"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

LANG_COLORS = {
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "Python": "#3572A5",
    "PHP": "#4F5D95",
    "Blade": "#f7523f",
    "C++": "#f34b7d",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Dart": "#00B4AB",
    "Go": "#00ADD8",
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    bio
    location
    followers { totalCount }
    pinnedItems(first: 4, types: REPOSITORY) {
      nodes {
        ... on Repository {
          name
          description
          stargazerCount
          primaryLanguage { name color }
        }
      }
    }
    repositories(first: 20, ownerAffiliations: OWNER, orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        description
        stargazerCount
        primaryLanguage { name color }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""


def fetch_json(url, headers=None, data=None):
    req = urllib.request.Request(
        url, data=data, headers=headers or {"User-Agent": "chqrety-pixel-studio"}
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def classify_weather(code):
    if code == 0:
        return ("Clear", "clear")
    if code in (1, 2, 3, 45, 48):
        return ("Cloudy" if code != 1 else "Mostly Clear", "cloudy")
    if code in (95, 96, 99):
        return ("Thunderstorm", "storm")
    return ("Rainy", "rain")


def fetch_weather():
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
        "&daily=weather_code&forecast_days=1&timezone=Asia%2FJakarta"
    )
    data = fetch_json(url)
    codes = ((data or {}).get("daily") or {}).get("weather_code") or []
    code = codes[0] if codes else 2
    label, kind = classify_weather(code)
    return {"city": CITY, "label": label, "kind": kind, "is_day": True}


def compute_streaks(weeks):
    days = [d for w in weeks for d in w.get("contributionDays", [])]
    best = cur = 0
    for d in days:
        if d.get("contributionCount", 0) > 0:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    # GitHub's current streak allows today to be 0 if yesterday had a contribution
    current = 0
    for d in reversed(days):
        if d.get("contributionCount", 0) > 0:
            current += 1
        elif d is days[-1]:
            continue
        else:
            break
    return current, best


def fetch_github_data(username):
    token = os.environ.get("GITHUB_TOKEN")
    headers = {"User-Agent": "chqrety-pixel-studio", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    gql = None
    if token:
        payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode()
        res = fetch_json(
            "https://api.github.com/graphql",
            headers={**headers, "Content-Type": "application/json"},
            data=payload,
        )
        gql = ((res or {}).get("data") or {}).get("user")

    if gql:
        repos = (gql.get("repositories") or {}).get("nodes") or []
        pinned = (gql.get("pinnedItems") or {}).get("nodes") or []
        projects = (pinned or repos)[:4]
        cal = (gql.get("contributionsCollection") or {}).get("contributionCalendar") or {}
        weeks = (cal.get("weeks") or [])[-26:]
        cur_streak, best_streak = compute_streaks(cal.get("weeks") or [])
        total_stars = sum(r.get("stargazerCount", 0) for r in repos)
        profile = {
            "name": gql.get("name") or username,
            "bio": (gql.get("bio") or "").replace("\r\n", " ").strip(),
            "location": gql.get("location") or "Indonesia",
            "followers": (gql.get("followers") or {}).get("totalCount", 0),
            "repos": (gql.get("repositories") or {}).get("totalCount", len(repos)),
            "stars": total_stars,
            "working_on": repos[0]["name"] if repos else username,
        }
        activity = {
            "weeks": weeks,
            "current_streak": cur_streak,
            "best_streak": best_streak,
            "total": cal.get("totalContributions", 0),
        }
    else:
        user = fetch_json(f"https://api.github.com/users/{username}", headers=headers) or {}
        repos = (
            fetch_json(
                f"https://api.github.com/users/{username}/repos?sort=pushed&per_page=10&type=owner",
                headers=headers,
            )
            or []
        )
        if not isinstance(repos, list):
            repos = []
        projects = [
            {
                "name": r.get("name", "repo"),
                "description": r.get("description") or "A project in progress.",
                "stargazerCount": r.get("stargazers_count", 0),
                "primaryLanguage": {
                    "name": r.get("language") or "Code",
                    "color": LANG_COLORS.get(r.get("language"), "#38bdf8"),
                },
            }
            for r in repos[:4]
        ]
        profile = {
            "name": user.get("name") or username,
            "bio": (user.get("bio") or "Web Developer | UI/UX Designer").replace("\r\n", " ").strip(),
            "location": user.get("location") or "Indonesia",
            "followers": user.get("followers", 0),
            "repos": user.get("public_repos", len(repos)),
            "stars": sum(r.get("stargazers_count", 0) for r in repos),
            "working_on": repos[0]["name"] if repos else username,
        }
        activity = {"weeks": [], "current_streak": 0, "best_streak": 0, "total": 0}

    # Fetch latest commits from top 3 recently pushed repos
    repo_names = [
        r.get("name")
        for r in (
            (gql.get("repositories") or {}).get("nodes") if gql else (repos if isinstance(repos, list) else [])
        )[:3]
        if r.get("name")
    ]
    commits = []
    for rname in repo_names:
        c_list = fetch_json(
            f"https://api.github.com/repos/{username}/{rname}/commits?per_page=2", headers=headers
        )
        if not isinstance(c_list, list):
            continue
        for c in c_list:
            msg = (c.get("commit", {}).get("message") or "").splitlines()[0].strip()
            if msg:
                commits.append(f"{rname}: {msg}")
            if len(commits) >= 6:
                break
        if len(commits) >= 6:
            break

    langs = []
    for p in projects:
        pl = (p.get("primaryLanguage") or {}).get("name")
        col = (p.get("primaryLanguage") or {}).get("color") or LANG_COLORS.get(pl, "#38bdf8")
        if pl and all(x[0] != pl for x in langs):
            langs.append((pl, col))

    return {
        "profile": profile,
        "projects": projects,
        "commits": commits or ["no recent public commits"],
        "langs": langs[:5] or [("JS", "#f1e05a"), ("TS", "#3178c6"), ("Py", "#3572A5"), ("PHP", "#4F5D95")],
        "activity": activity,
    }


def weather_scene(w):
    is_day, kind = w["is_day"], w["kind"]
    sky = "#4fa3e3" if is_day else "#131b3a"
    if kind in ("rain", "storm"):
        sky = "#2b4162" if is_day else "#0c1226"

    parts = [f'<rect x="64" y="44" width="144" height="108" fill="{sky}"/>']
    if is_day and kind == "clear":
        parts.append('<rect x="168" y="56" width="20" height="20" fill="#ffd166" class="sun-pulse"/>')
        parts.append('<rect x="172" y="52" width="12" height="28" fill="#ffd166" class="sun-glow"/>')
    if kind in ("cloudy", "rain", "storm"):
        cloud_col = "#e2e8f0" if is_day and kind == "cloudy" else "#94a3b8"
        parts.append(
            f'<g class="cloud-a"><rect x="78" y="64" width="48" height="14" fill="{cloud_col}"/>'
            f'<rect x="88" y="56" width="28" height="10" fill="{cloud_col}"/></g>'
        )
        parts.append(
            f'<g class="cloud-b"><rect x="134" y="80" width="42" height="12" fill="{cloud_col}" opacity="0.9"/>'
            f'<rect x="142" y="73" width="22" height="8" fill="{cloud_col}" opacity="0.9"/></g>'
        )
    if kind in ("rain", "storm"):
        for idx, (rx, ry) in enumerate(((80, 86), (102, 96), (124, 88), (146, 94), (168, 102), (184, 90))):
            cls = "rain-a" if idx % 2 == 0 else "rain-b"
            parts.append(f'<rect x="{rx}" y="{ry}" width="3" height="9" fill="#7dd3fc" class="{cls}"/>')
    if kind == "storm":
        parts.append('<polygon points="148,84 140,104 148,104 142,122 158,98 150,98" fill="#fde047" class="flash"/>')
    for bx, bw, bh in ((64, 20, 18), (88, 18, 28), (110, 24, 15), (138, 18, 30), (160, 26, 20), (190, 18, 24)):
        parts.append(f'<rect x="{bx}" y="{152 - bh}" width="{bw}" height="{bh}" fill="#0f172a" opacity="0.75"/>')
    return "\n    ".join(parts)


def render_room_svg(weather, data):
    items = data["commits"][:6]
    loop_items = items + items
    row_h = 18
    loop_dist = len(items) * row_h
    scroll_sec = max(6, len(items) * 2)

    commit_rows = []
    for idx, line in enumerate(loop_items):
        clipped = line[:32] + ("…" if len(line) > 32 else "")
        y = 148 + idx * row_h
        commit_rows.append(f'<text x="318" y="{y}" class="mono" fill="#a7f3d0">{html.escape(clipped)}</text>')

    # Wall clock hands (Asia/Jakarta UTC+7)
    now_wib = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7)))
    min_ang = math.radians(now_wib.minute * 6 - 90)
    hr_ang = math.radians(((now_wib.hour % 12) + now_wib.minute / 60) * 30 - 90)
    hx, hy = round(652 + 10 * math.cos(hr_ang)), round(62 + 10 * math.sin(hr_ang))
    mx, my = round(652 + 15 * math.cos(min_ang)), round(62 + 15 * math.sin(min_ang))

    # Striped wallpaper
    stripes = "".join(
        f'<rect x="{x}" y="0" width="16" height="312" fill="#111a2e"/>' for x in range(0, 800, 32)
    )

    # Books colored by user's top languages
    books = []
    for i, (_, col) in enumerate(data["langs"][:5]):
        bh = 26 + (i % 3) * 4
        books.append(f'<rect x="{614 + i * 16}" y="{182 - bh}" width="13" height="{bh}" fill="{col}"/>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 380" width="800" height="380" role="img" aria-label="Chqrety Pixel Studio">
  <defs>
    <clipPath id="window-clip"><rect x="64" y="44" width="144" height="108"/></clipPath>
    <clipPath id="screen-clip"><rect x="308" y="134" width="234" height="92"/></clipPath>
  </defs>
  <style>
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 11px; }}
    .banner {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 20px; font-weight: 700; letter-spacing: 3px; }}
    .zzz {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 12px; font-weight: 700; fill: #60a5fa; }}
    .sun-pulse {{ transform-origin: 178px 66px; animation: pulse 3s ease-in-out infinite; }}
    .sun-glow {{ animation: glow 3s ease-in-out infinite; }}
    .cloud-a {{ animation: drift-a 9s ease-in-out infinite; }}
    .cloud-b {{ animation: drift-b 11s ease-in-out infinite; }}
    .rain-a {{ animation: fall 0.8s linear infinite; }}
    .rain-b {{ animation: fall 0.8s linear 0.4s infinite; }}
    .flash {{ animation: lightning 4.5s infinite; }}
    .log-scroll {{ animation: scroll-log {scroll_sec}s linear infinite; }}
    .steam {{ animation: float-up 2.6s ease-in-out infinite; }}
    .z1 {{ animation: float-up 2.4s ease-in-out infinite; }}
    .z2 {{ animation: float-up 2.4s ease-in-out 0.8s infinite; }}
    .tail {{ transform-origin: 696px 322px; animation: wag 3s ease-in-out infinite; }}
    @keyframes pulse {{ 0%, 100% {{ transform: scale(1); }} 50% {{ transform: scale(1.08); }} }}
    @keyframes glow {{ 0%, 100% {{ opacity: 0.35; }} 50% {{ opacity: 0.7; }} }}
    @keyframes drift-a {{ 0%, 100% {{ transform: translateX(-8px); }} 50% {{ transform: translateX(14px); }} }}
    @keyframes drift-b {{ 0%, 100% {{ transform: translateX(10px); }} 50% {{ transform: translateX(-12px); }} }}
    @keyframes fall {{ 0% {{ transform: translateY(-8px); opacity: 0.95; }} 100% {{ transform: translateY(32px); opacity: 0.05; }} }}
    @keyframes lightning {{ 0%, 86%, 90%, 94%, 100% {{ opacity: 0; }} 88%, 92% {{ opacity: 1; }} }}
    @keyframes scroll-log {{ 0% {{ transform: translateY(0px); }} 100% {{ transform: translateY(-{loop_dist}px); }} }}
    @keyframes float-up {{ 0%, 100% {{ transform: translateY(0px); opacity: 0.75; }} 50% {{ transform: translateY(-6px); opacity: 0.15; }} }}
    @keyframes wag {{ 0%, 100% {{ transform: rotate(-4deg); }} 50% {{ transform: rotate(8deg); }} }}
  </style>

  <!-- Striped wallpaper & wood floor -->
  <rect width="800" height="380" rx="12" fill="#0d1424"/>
  {stripes}
  <rect x="0" y="312" width="800" height="68" fill="#3b271a"/>
  <rect x="0" y="312" width="800" height="6" fill="#4a3222"/>

  <!-- Name banner -->
  <rect x="300" y="32" width="250" height="44" fill="#1e293b"/>
  <rect x="306" y="38" width="238" height="32" fill="#f1f5f9"/>
  <text x="425" y="61" text-anchor="middle" class="banner" fill="#0b132b">{html.escape(USERNAME.upper())}</text>

  <!-- Wall clock -->
  <circle cx="652" cy="62" r="24" fill="#334155"/>
  <circle cx="652" cy="62" r="19" fill="#f1f5f9"/>
  <line x1="652" y1="62" x2="{hx}" y2="{hy}" stroke="#0b132b" stroke-width="3" stroke-linecap="square"/>
  <line x1="652" y1="62" x2="{mx}" y2="{my}" stroke="#0055ff" stroke-width="2" stroke-linecap="square"/>
  <rect x="650" y="60" width="4" height="4" fill="#0b132b"/>

  <!-- Window & animated weather -->
  <rect x="56" y="36" width="160" height="124" fill="#334155"/>
  <g clip-path="url(#window-clip)">{weather_scene(weather)}</g>
  <rect x="134" y="44" width="4" height="108" fill="#334155"/>
  <rect x="64" y="96" width="144" height="4" fill="#334155"/>
  <rect x="50" y="160" width="172" height="8" fill="#475569"/>

  <!-- Potted plant -->
  <rect x="164" y="294" width="36" height="34" fill="#9a4e26"/>
  <rect x="158" y="288" width="48" height="8" fill="#b85d2e"/>
  <rect x="179" y="246" width="6" height="42" fill="#22c55e"/>
  <rect x="163" y="256" width="18" height="10" fill="#4ade80"/>
  <rect x="183" y="266" width="18" height="10" fill="#22c55e"/>
  <rect x="168" y="240" width="16" height="10" fill="#4ade80"/>

  <!-- Desk & chair -->
  <rect x="242" y="254" width="320" height="14" fill="#7c4d2b"/>
  <rect x="254" y="268" width="16" height="68" fill="#5c381f"/>
  <rect x="534" y="268" width="16" height="68" fill="#5c381f"/>
  <rect x="424" y="246" width="10" height="90" fill="#334155"/>
  <rect x="400" y="236" width="58" height="12" fill="#475569"/>

  <!-- Desk lamp -->
  <rect x="260" y="246" width="34" height="8" fill="#475569"/>
  <rect x="274" y="196" width="6" height="50" fill="#64748b"/>
  <polygon points="264,196 296,196 288,176 272,176" fill="#0055ff"/>
  <polygon points="262,196 298,196 312,246 248,246" fill="#fde047" opacity="0.12"/>

  <!-- Monitor -->
  <rect x="298" y="96" width="254" height="144" rx="4" fill="#334155"/>
  <rect x="306" y="104" width="238" height="126" fill="#090d16"/>
  <rect x="412" y="240" width="26" height="14" fill="#475569"/>
  <rect x="394" y="250" width="62" height="4" fill="#64748b"/>
  <text x="318" y="122" class="mono" fill="#38bdf8">$ git log --oneline -f</text>
  <g clip-path="url(#screen-clip)"><g class="log-scroll">{"".join(commit_rows)}</g></g>

  <!-- Coffee mug -->
  <rect x="506" y="234" width="18" height="20" fill="#f1f5f9"/>
  <rect x="524" y="238" width="5" height="10" fill="#f1f5f9"/>
  <rect x="510" y="222" width="3" height="7" fill="#94a3b8" class="steam"/>
  <rect x="516" y="220" width="3" height="9" fill="#94a3b8" class="steam"/>

  <!-- Bookshelves -->
  <rect x="602" y="182" width="116" height="8" fill="#6b4226"/>
  {"".join(books)}
  <rect x="602" y="242" width="116" height="8" fill="#6b4226"/>

  <!-- EVOS-inspired Blue & White sleeping cat -->
  <g id="evos-cat">
    <path d="M696 322 L714 322 L718 310 L710 310 L708 318 L696 318 Z" fill="#0055ff" class="tail"/>
    <rect x="642" y="308" width="54" height="22" fill="#ffffff"/>
    <rect x="652" y="308" width="10" height="10" fill="#0055ff"/>
    <rect x="672" y="308" width="10" height="10" fill="#0055ff"/>
    <rect x="616" y="294" width="32" height="26" fill="#ffffff"/>
    <polygon points="616,294 616,282 628,294" fill="#0055ff"/>
    <polygon points="648,294 648,282 636,294" fill="#0055ff"/>
    <rect x="622" y="306" width="6" height="2" fill="#0b132b"/>
    <rect x="636" y="306" width="6" height="2" fill="#0b132b"/>
    <rect x="616" y="318" width="32" height="4" fill="#0055ff"/>
    <rect x="622" y="324" width="12" height="6" fill="#e2e8f0"/>
    <text x="660" y="286" class="zzz z1">Z</text>
    <text x="672" y="274" class="zzz z2">z</text>
  </g>
</svg>
'''


def render_about_svg(profile):
    name = html.escape(profile["name"])
    bio = html.escape(f"{profile['bio']} · Working on {profile['working_on']} right now.")
    if len(bio) > 84:
        bio = bio[:83] + "…"
    meta = html.escape(
        f"{profile['location']} · {profile['followers']} followers · "
        f"{profile['repos']} repositories · ★ {profile['stars']} stars"
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 164" width="800" height="164" role="img" aria-label="About {name}">
  <style>
    .kicker {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 13px; font-weight: 700; fill: #34d399; letter-spacing: 1.5px; }}
    .title {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; font-size: 24px; font-weight: 700; fill: #f8fafc; }}
    .sub {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; font-size: 14px; fill: #cbd5e1; }}
    .meta {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 12px; fill: #94a3b8; }}
  </style>
  <rect x="1" y="1" width="798" height="162" rx="12" fill="#0d1117" stroke="#30363d" stroke-width="2"/>
  <text x="32" y="38" class="kicker">&gt; ABOUT</text>
  <text x="32" y="74" class="title">{name}</text>
  <text x="32" y="104" class="sub">{bio}</text>
  <text x="32" y="134" class="meta">{meta}</text>

  <!-- EVOS-blue pixel mascot badge -->
  <rect x="668" y="28" width="104" height="104" fill="#090d16" stroke="#e2e8f0" stroke-width="2"/>
  <rect x="702" y="54" width="36" height="44" fill="#0055ff"/>
  <rect x="708" y="48" width="24" height="8" fill="#0055ff"/>
  <rect x="702" y="96" width="10" height="8" fill="#0055ff"/>
  <rect x="716" y="96" width="8" height="8" fill="#0055ff"/>
  <rect x="728" y="96" width="10" height="8" fill="#0055ff"/>
  <rect x="710" y="64" width="6" height="8" fill="#ffffff"/>
  <rect x="724" y="64" width="6" height="8" fill="#ffffff"/>
</svg>
'''


def identicon_pixels(seed, x0, y0, color):
    digest = hashlib.md5(seed.encode("utf-8")).digest()
    rects = []
    for row in range(5):
        for col in range(3):
            if digest[(row * 3 + col) % len(digest)] % 2 == 0:
                for c in ({col, 4 - col}):
                    rects.append(
                        f'<rect x="{x0 + c * 10}" y="{y0 + row * 10}" width="10" height="10" fill="{color}"/>'
                    )
    return "".join(rects)


def render_projects_svg(projects):
    cards = []
    positions = [(0, 46), (408, 46), (0, 174), (408, 174)]
    for (cx, cy), proj in zip(positions, projects[:4]):
        name = html.escape(proj["name"][:24])
        desc = (proj.get("description") or "A project in progress.").strip()
        line1 = html.escape(desc[:34])
        line2 = html.escape(desc[34:66] + ("…" if len(desc) > 66 else ""))
        stars = proj.get("stargazerCount", 0)
        lang = proj.get("primaryLanguage") or {}
        lname = html.escape(lang.get("name") or "Code")
        lcol = lang.get("color") or "#38bdf8"
        sprite = identicon_pixels(proj["name"], cx + 29, cy + 31, lcol)
        cards.append(
            f'<rect x="{cx + 1}" y="{cy}" width="390" height="114" rx="10" fill="#0d1117" stroke="#30363d" stroke-width="2"/>'
            f'<rect x="{cx + 18}" y="{cy + 20}" width="72" height="72" rx="8" fill="#161b22"/>'
            f'{sprite}'
            f'<text x="{cx + 106}" y="{cy + 36}" class="pname">{name}</text>'
            f'<text x="{cx + 106}" y="{cy + 58}" class="pdesc">{line1}</text>'
            f'<text x="{cx + 106}" y="{cy + 74}" class="pdesc">{line2}</text>'
            f'<text x="{cx + 106}" y="{cy + 98}" class="pmeta" fill="#34d399">★ {stars}</text>'
            f'<circle cx="{cx + 300}" cy="{cy + 94}" r="5" fill="{lcol}"/>'
            f'<text x="{cx + 310}" y="{cy + 98}" class="pmeta" fill="#94a3b8">{lname}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 292" width="800" height="292" role="img" aria-label="Pinned Projects">
  <style>
    .kicker {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 16px; font-weight: 700; fill: #34d399; letter-spacing: 2px; }}
    .pname {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; font-size: 15px; font-weight: 700; fill: #f8fafc; }}
    .pdesc {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; font-size: 12px; fill: #94a3b8; }}
    .pmeta {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 12px; }}
  </style>
  <text x="4" y="24" class="kicker">&gt; PROJECTS</text>
  <line x1="138" y1="19" x2="796" y2="19" stroke="#30363d" stroke-width="2" stroke-dasharray="4 4"/>
  {"".join(cards)}
</svg>
'''


def render_activity_svg(activity):
    weeks = activity["weeks"]
    # Pad to 26 weeks if running offline/without token
    while len(weeks) < 26:
        weeks.insert(0, {"contributionDays": [{"contributionCount": 0} for _ in range(7)]})

    cells = []
    for wi, week in enumerate(weeks[-26:]):
        for di, day in enumerate(week.get("contributionDays", [])[:7]):
            cnt = day.get("contributionCount", 0)
            col = "#161b22" if cnt == 0 else "#0e4429" if cnt < 3 else "#006d32" if cnt < 6 else "#26a641" if cnt < 10 else "#39d353"
            cells.append(f'<rect x="{32 + wi * 15}" y="{64 + di * 15}" width="11" height="11" rx="2" fill="{col}"/>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 196" width="800" height="196" role="img" aria-label="GitHub Activity">
  <style>
    .kicker {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 13px; font-weight: 700; fill: #34d399; letter-spacing: 1.5px; }}
    .slabel {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 11px; fill: #94a3b8; letter-spacing: 1px; }}
    .sval {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; font-size: 18px; font-weight: 700; fill: #f8fafc; }}
  </style>
  <rect x="1" y="1" width="798" height="194" rx="12" fill="#0d1117" stroke="#30363d" stroke-width="2"/>
  <text x="32" y="38" class="kicker">&gt; ACTIVITY</text>
  {"".join(cells)}
  <text x="480" y="74" class="slabel">CURRENT STREAK</text>
  <text x="480" y="96" class="sval">{activity['current_streak']} days</text>
  <text x="480" y="122" class="slabel">BEST STREAK</text>
  <text x="480" y="144" class="sval">{activity['best_streak']} days</text>
  <text x="480" y="170" class="slabel">THIS YEAR</text>
  <text x="480" y="188" class="sval">{activity['total']}</text>
</svg>
'''


def run_tests():
    sample_data = {
        "profile": {"name": "Chqrety", "bio": "Web Dev <test>", "location": "Indonesia", "followers": 10, "repos": 20, "stars": 5, "working_on": "heavn"},
        "projects": [{"name": f"repo-{i}", "description": "Desc & more", "stargazerCount": i, "primaryLanguage": {"name": "Python", "color": "#3572A5"}} for i in range(4)],
        "commits": ["heavn: feat(ui) <test> & fix"],
        "langs": [("Python", "#3572A5")],
        "activity": {"weeks": [], "current_streak": 2, "best_streak": 6, "total": 100},
    }
    for kind in ("clear", "cloudy", "rain", "storm"):
        room = render_room_svg({"city": "Semarang", "label": kind, "kind": kind, "is_day": True}, sample_data)
        assert room.startswith("<svg ") and "CHQRETY" in room and "#0055ff" in room
        assert "&lt;test&gt; &amp; fix" in room
    assert "&gt; ABOUT" in render_about_svg(sample_data["profile"])
    assert "&gt; PROJECTS" in render_projects_svg(sample_data["projects"])
    assert "&gt; ACTIVITY" in render_activity_svg(sample_data["activity"])
    print("Self-test passed.")


if __name__ == "__main__":
    if "--test" in sys.argv:
        run_tests()
        sys.exit(0)

    weather = fetch_weather()
    data = fetch_github_data(USERNAME)
    outputs = {
        "pixel-room.svg": render_room_svg(weather, data),
        "about.svg": render_about_svg(data["profile"]),
        "projects.svg": render_projects_svg(data["projects"]),
        "activity.svg": render_activity_svg(data["activity"]),
    }
    for fname, content in outputs.items():
        path = os.path.join(BASE_DIR, fname)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"Wrote {path}")
