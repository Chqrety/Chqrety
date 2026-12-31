#!/usr/bin/env python3
"""Generate a pixel-studio SVG with live Semarang weather, latest commits, and a cat."""

import html
import json
import os
import sys
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "Chqrety")
LAT, LON, CITY = -6.9667, 110.4167, "Semarang"
OUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pixel-room.svg")


def fetch_json(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "chqrety-pixel-room"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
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
        "&current=temperature_2m,weather_code,is_day&timezone=Asia%2FJakarta"
    )
    data = fetch_json(url)
    cur = (data or {}).get("current") or {}
    temp = cur.get("temperature_2m")
    code = cur.get("weather_code", 2)
    is_day = bool(cur.get("is_day", 1))
    label, kind = classify_weather(code)
    temp_str = f"{round(temp)}°C" if isinstance(temp, (int, float)) else "--°C"
    return {"city": CITY, "temp": temp_str, "label": label, "kind": kind, "is_day": is_day}


def fetch_commits(username):
    headers = {"User-Agent": "chqrety-pixel-room", "Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    repos = fetch_json(
        f"https://api.github.com/users/{username}/repos?sort=pushed&per_page=3&type=owner",
        headers=headers,
    )
    if not isinstance(repos, list):
        return ["offline: unable to reach GitHub API"]

    lines = []
    for repo in repos:
        full_name = repo.get("full_name")
        short_name = repo.get("name", "repo")
        if not full_name:
            continue
        commits = fetch_json(f"https://api.github.com/repos/{full_name}/commits?per_page=2", headers=headers)
        if not isinstance(commits, list):
            continue
        for c in commits:
            msg = (c.get("commit", {}).get("message") or "").splitlines()[0].strip()
            if msg:
                lines.append(f"{short_name}: {msg}")
            if len(lines) >= 6:
                return lines
    return lines or ["no recent public commits"]


def weather_scene(w):
    is_day, kind = w["is_day"], w["kind"]
    sky = "#4fa3e3" if is_day else "#131b3a"
    if kind in ("rain", "storm"):
        sky = "#2b4162" if is_day else "#0c1226"

    parts = [f'<rect x="44" y="44" width="184" height="128" fill="{sky}"/>']
    if is_day and kind == "clear":
        parts.append('<rect x="176" y="60" width="24" height="24" fill="#ffd166" class="sun-pulse"/>')
        parts.append('<rect x="180" y="56" width="16" height="32" fill="#ffd166" class="sun-glow"/>')
    elif not is_day:
        parts.append('<rect x="180" y="60" width="18" height="18" fill="#fef3c7"/>')
        parts.append(f'<rect x="186" y="60" width="12" height="12" fill="{sky}"/>')
        for idx, (sx, sy) in enumerate(((64, 62), (96, 74), (138, 58), (156, 86))):
            cls = "star-a" if idx % 2 == 0 else "star-b"
            parts.append(f'<rect x="{sx}" y="{sy}" width="4" height="4" fill="#e2e8f0" class="{cls}"/>')

    if kind in ("cloudy", "rain", "storm"):
        cloud_col = "#e2e8f0" if is_day and kind == "cloudy" else "#64748b"
        parts.append(
            f'<g class="cloud-a"><rect x="64" y="72" width="56" height="16" fill="{cloud_col}"/>'
            f'<rect x="76" y="62" width="32" height="12" fill="{cloud_col}"/></g>'
        )
        parts.append(
            f'<g class="cloud-b"><rect x="136" y="88" width="48" height="14" fill="{cloud_col}" opacity="0.9"/>'
            f'<rect x="146" y="80" width="24" height="10" fill="{cloud_col}" opacity="0.9"/></g>'
        )

    if kind in ("rain", "storm"):
        for idx, (rx, ry) in enumerate(((68, 96), (92, 108), (116, 98), (142, 104), (166, 114), (186, 100))):
            cls = "rain-a" if idx % 2 == 0 else "rain-b"
            parts.append(f'<rect x="{rx}" y="{ry}" width="3" height="10" fill="#7dd3fc" class="{cls}"/>')

    if kind == "storm":
        parts.append(
            '<polygon points="148,96 138,120 148,120 140,142 160,114 150,114" fill="#fde047" class="flash"/>'
        )

    # Semarang skyline silhouette at bottom of window
    for bx, bw, bh in ((44, 24, 22), (72, 20, 32), (96, 28, 18), (128, 22, 36), (154, 30, 24), (188, 40, 28)):
        parts.append(f'<rect x="{bx}" y="{172 - bh}" width="{bw}" height="{bh}" fill="#0f172a" opacity="0.75"/>')
    return "\n    ".join(parts)


def render_svg(weather, commits):
    items = commits[:6] or ["no recent public commits"]
    loop_items = items + items
    row_h = 20
    loop_dist = len(items) * row_h

    commit_rows = []
    for idx, line in enumerate(loop_items):
        clipped = line[:35] + ("…" if len(line) > 35 else "")
        y = 108 + idx * row_h
        commit_rows.append(
            f'<text x="314" y="{y}" class="mono" fill="#a7f3d0">{html.escape(clipped)}</text>'
        )

    user_title = html.escape(f"{USERNAME}@github:~/studio")
    scroll_sec = max(6, len(items) * 2)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 300" width="800" height="300" role="img" aria-label="Pixel studio for {html.escape(USERNAME)}">
  <defs>
    <clipPath id="window-clip"><rect x="44" y="44" width="184" height="128"/></clipPath>
    <clipPath id="screen-clip"><rect x="306" y="92" width="308" height="104"/></clipPath>
  </defs>
  <style>
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 11px; }}
    .blink {{ animation: blink 1.1s steps(2, start) infinite; }}
    .tail {{ transform-origin: 734px 232px; animation: wag 2.4s ease-in-out infinite; }}
    .eye {{ animation: eye-blink 4.5s infinite; }}
    .steam {{ animation: float-up 2.6s ease-in-out infinite; }}
    .sun-pulse {{ transform-origin: 188px 72px; animation: pulse 3s ease-in-out infinite; }}
    .sun-glow {{ animation: glow 3s ease-in-out infinite; }}
    .star-a {{ animation: twinkle 2.2s ease-in-out infinite; }}
    .star-b {{ animation: twinkle 3.1s ease-in-out 0.8s infinite; }}
    .cloud-a {{ animation: drift-a 9s ease-in-out infinite; }}
    .cloud-b {{ animation: drift-b 11s ease-in-out infinite; }}
    .rain-a {{ animation: fall 0.8s linear infinite; }}
    .rain-b {{ animation: fall 0.8s linear 0.4s infinite; }}
    .flash {{ animation: lightning 4.5s infinite; }}
    .log-scroll {{ animation: scroll-log {scroll_sec}s linear infinite; }}
    @keyframes blink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
    @keyframes wag {{ 0%, 100% {{ transform: rotate(-6deg); }} 50% {{ transform: rotate(10deg); }} }}
    @keyframes eye-blink {{ 0%, 92%, 100% {{ transform: scaleY(1); }} 95% {{ transform: scaleY(0.1); }} }}
    @keyframes float-up {{ 0%, 100% {{ transform: translateY(0px); opacity: 0.6; }} 50% {{ transform: translateY(-6px); opacity: 0.15; }} }}
    @keyframes pulse {{ 0%, 100% {{ transform: scale(1); }} 50% {{ transform: scale(1.08); }} }}
    @keyframes glow {{ 0%, 100% {{ opacity: 0.35; }} 50% {{ opacity: 0.7; }} }}
    @keyframes twinkle {{ 0%, 100% {{ opacity: 0.25; }} 50% {{ opacity: 0.95; }} }}
    @keyframes drift-a {{ 0%, 100% {{ transform: translateX(-10px); }} 50% {{ transform: translateX(18px); }} }}
    @keyframes drift-b {{ 0%, 100% {{ transform: translateX(12px); }} 50% {{ transform: translateX(-16px); }} }}
    @keyframes fall {{ 0% {{ transform: translateY(-10px); opacity: 0.95; }} 100% {{ transform: translateY(34px); opacity: 0.05; }} }}
    @keyframes lightning {{ 0%, 86%, 90%, 94%, 100% {{ opacity: 0; }} 88%, 92% {{ opacity: 1; }} }}
    @keyframes scroll-log {{ 0% {{ transform: translateY(0px); }} 100% {{ transform: translateY(-{loop_dist}px); }} }}
  </style>

  <!-- Room background & desk -->
  <rect width="800" height="300" rx="12" fill="#0d1117"/>
  <rect x="0" y="236" width="800" height="64" fill="#1e293b"/>
  <rect x="0" y="236" width="800" height="4" fill="#334155"/>

  <!-- Window frame & animated live weather -->
  <rect x="36" y="36" width="200" height="144" fill="#334155"/>
  <g clip-path="url(#window-clip)">
    {weather_scene(weather)}
  </g>
  <rect x="134" y="44" width="4" height="128" fill="#334155"/>
  <rect x="44" y="106" width="184" height="4" fill="#334155"/>
  <rect x="32" y="180" width="208" height="8" fill="#475569"/>

  <!-- Bookshelf & language books -->
  <rect x="650" y="64" width="114" height="8" fill="#475569"/>
  <rect x="660" y="32" width="14" height="32" fill="#3b82f6"/>
  <rect x="676" y="36" width="14" height="28" fill="#f59e0b"/>
  <rect x="692" y="28" width="14" height="36" fill="#10b981"/>
  <rect x="708" y="38" width="14" height="26" fill="#ec4899"/>
  <rect x="724" y="34" width="14" height="30" fill="#8b5cf6"/>

  <!-- Computer monitor (looping commits) -->
  <rect x="292" y="36" width="336" height="184" rx="4" fill="#334155"/>
  <rect x="302" y="46" width="316" height="164" fill="#090d16"/>
  <rect x="444" y="220" width="32" height="16" fill="#475569"/>
  <rect x="416" y="232" width="88" height="6" fill="#64748b"/>
  <text x="314" y="66" class="mono" fill="#38bdf8">{user_title}</text>
  <text x="314" y="84" class="mono" fill="#94a3b8">$ git log --oneline -f</text>
  <g clip-path="url(#screen-clip)">
    <g class="log-scroll">
      {"".join(commit_rows)}
    </g>
  </g>
  <rect x="314" y="196" width="7" height="10" fill="#38bdf8" class="blink"/>

  <!-- Coffee mug -->
  <rect x="248" y="212" width="22" height="24" fill="#e2e8f0"/>
  <rect x="270" y="218" width="6" height="12" fill="#e2e8f0"/>
  <rect x="252" y="200" width="3" height="8" fill="#94a3b8" class="steam"/>
  <rect x="260" y="198" width="3" height="10" fill="#94a3b8" class="steam"/>

  <!-- Pixel cat -->
  <g id="pixel-cat">
    <path d="M734 232 L750 220 L754 206 L748 206 L744 216 L732 226 Z" fill="#f97316" class="tail"/>
    <rect x="688" y="204" width="46" height="32" fill="#f97316"/>
    <rect x="694" y="216" width="24" height="20" fill="#ffedd5"/>
    <rect x="682" y="176" width="36" height="30" fill="#f97316"/>
    <polygon points="682,176 682,162 694,176" fill="#f97316"/>
    <polygon points="718,176 718,162 706,176" fill="#f97316"/>
    <rect x="689" y="186" width="5" height="6" fill="#0f172a" class="eye" style="transform-origin: 691px 189px;"/>
    <rect x="704" y="186" width="5" height="6" fill="#0f172a" class="eye" style="transform-origin: 706px 189px;"/>
    <rect x="697" y="193" width="4" height="3" fill="#fb7185"/>
    <rect x="690" y="232" width="10" height="6" fill="#ffedd5"/>
    <rect x="714" y="232" width="10" height="6" fill="#ffedd5"/>
  </g>
</svg>
'''


def run_tests():
    for kind in ("clear", "cloudy", "rain", "storm"):
        w = {"city": "Semarang", "temp": "29°C", "label": kind.title(), "kind": kind, "is_day": True}
        svg = render_svg(w, ["heavn: feat(ui) <test> & fix with a very long commit message"])
        assert svg.startswith("<svg ")
        assert 'id="screen-clip"' in svg and 'class="log-scroll"' in svg
        assert "Semarang ·" not in svg
        assert "&lt;test&gt; &amp; fix" in svg
    print("Self-test passed.")


if __name__ == "__main__":
    if "--test" in sys.argv:
        run_tests()
        sys.exit(0)
    svg = render_svg(fetch_weather(), fetch_commits(USERNAME))
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Wrote {OUT_PATH}")
