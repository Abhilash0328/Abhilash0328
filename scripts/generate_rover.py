#!/usr/bin/env python3
"""
Generates an animated SVG of an autonomous telemetry probe sweeping across
a GitHub contribution grid, colored by real contribution levels fetched from
GitHub's public contributions calendar (no token required).

Usage: python3 scripts/generate_rover.py <github_username> <output_path> [weeks|all]
"""
from __future__ import annotations

import os
import re
import sys
import urllib.request

CELL = 11
GAP = 3
PITCH = CELL + GAP
MARGIN_L = 18
MARGIN_T = 32
MARGIN_R = 18
MARGIN_B = 16
SECONDS_PER_CELL = 0.075
DEFAULT_WEEKS = 18

LEVEL_COLORS = {
    "0": "#131c2e",
    "1": "#114247",
    "2": "#0d9488",
    "3": "#2dd4bf",
    "4": "#38bdf8",
}
LEVEL_STROKE = {
    "0": "#1e293b",
    "1": "#155e63",
    "2": "#14b8a6",
    "3": "#5eead4",
    "4": "#7dd3fc",
}


def fetch_contributions(username: str) -> list[dict]:
    url = f"https://github.com/users/{username}/contributions"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")

    tag_pattern = re.compile(r"<td\b[^>]*ContributionCalendar-day[^>]*>", re.IGNORECASE)
    cells: list[dict] = []
    for tag in tag_pattern.findall(html):
        d_match = re.search(r'data-date="([\d-]+)"', tag)
        id_match = re.search(r'id="contribution-day-component-(\d+)-(\d+)"', tag)
        lvl_match = re.search(r'data-level="(\d)"', tag)
        if d_match and id_match and lvl_match:
            cells.append(
                {
                    "date": d_match.group(1),
                    "day": int(id_match.group(1)),
                    "week": int(id_match.group(2)),
                    "level": lvl_match.group(1),
                }
            )

    if not cells:
        fallback = re.compile(
            r'data-date="([\d-]+)"[^>]*id="contribution-day-component-(\d+)-(\d+)"[^>]*data-level="(\d)"'
        )
        for dt, day, week, level in fallback.findall(html):
            cells.append({"date": dt, "day": int(day), "week": int(week), "level": level})

    return cells


def build_svg(cells: list[dict], username: str, weeks_window: int = DEFAULT_WEEKS) -> str:
    if not cells:
        raise ValueError(f"No contribution cells parsed for {username}")

    max_week_all = max(c["week"] for c in cells)
    if weeks_window and weeks_window > 0:
        min_week = max(0, max_week_all - weeks_window + 1)
        cells = [dict(c) for c in cells if c["week"] >= min_week]
        for c in cells:
            c["week"] -= min_week

    max_week = max(c["week"] for c in cells)
    max_day = max(c["day"] for c in cells)
    cols = max_week + 1
    rows = max_day + 1

    grid = {(c["week"], c["day"]): c for c in cells}

    # Boustrophedon (alternating column sweep) traversal path
    order: list[dict] = []
    for w in range(cols):
        day_range = range(rows) if w % 2 == 0 else range(rows - 1, -1, -1)
        for d in day_range:
            if (w, d) in grid:
                order.append(grid[(w, d)])

    n = len(order)
    total_duration = max(6.0, n * SECONDS_PER_CELL)
    step = total_duration / n

    def cx(week: int) -> float:
        return MARGIN_L + week * PITCH + CELL / 2

    def cy(day: int) -> float:
        return MARGIN_T + day * PITCH + CELL / 2

    width = MARGIN_L + cols * PITCH - GAP + MARGIN_R
    height = MARGIN_T + rows * PITCH - GAP + MARGIN_B

    path_pts = [(cx(c["week"]), cy(c["day"])) for c in order]
    path_d = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in path_pts)

    active_days = sum(1 for c in order if c["level"] != "0")
    span_label = "full year telemetry" if not weeks_window else f"last {weeks_window} weeks telemetry"

    parts: list[str] = []
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" '
        f'width="{width:.0f}" height="{height:.0f}" font-family="Segoe UI, Helvetica, Arial, sans-serif">'
    )
    parts.append(
        f"""  <defs>
    <linearGradient id="hullGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#38bdf8"/>
      <stop offset="100%" stop-color="#0d9488"/>
    </linearGradient>
    <linearGradient id="wakeGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0"/>
      <stop offset="100%" stop-color="#2dd4bf" stop-opacity="0.9"/>
    </linearGradient>
    <radialGradient id="scanGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#2dd4bf" stop-opacity="0.55"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0"/>
    </radialGradient>
    <filter id="softBlur" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="1.7"/>
    </filter>
    <filter id="probeGlow" x="-80%" y="-80%" width="260%" height="260%">
      <feGaussianBlur stdDeviation="0.9" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <style>
      .cell {{
        animation-name: cellScan;
        animation-duration: {total_duration:.2f}s;
        animation-iteration-count: infinite;
        animation-timing-function: cubic-bezier(.2,.8,.3,1);
        transform-box: fill-box;
        transform-origin: center;
      }}
      @keyframes cellScan {{
        0%   {{ filter: brightness(2.4) saturate(1.35); }}
        7%   {{ filter: brightness(1) saturate(1); }}
        100% {{ filter: brightness(1) saturate(1); }}
      }}
      .title {{ fill: #94a3b8; font-size: 10.5px; font-weight: 600; letter-spacing: 0.3px; }}
      .sub   {{ fill: #64748b; font-size: 8.5px; }}
    </style>
  </defs>"""
    )

    parts.append(
        f'  <rect x="0.5" y="0.5" width="{width - 1:.0f}" height="{height - 1:.0f}" rx="10" '
        f'fill="#0b1220" stroke="#1e293b" stroke-width="1"/>'
    )
    parts.append(
        f'  <circle cx="{MARGIN_L + 4}" cy="15" r="3" fill="#2dd4bf"/>'
        f'  <text x="{MARGIN_L + 12}" y="18.5" class="title">COMMIT TELEMETRY · {span_label.upper()}</text>'
    )

    for idx, c in enumerate(order):
        x = MARGIN_L + c["week"] * PITCH
        y = MARGIN_T + c["day"] * PITCH
        lvl = c["level"]
        fill = LEVEL_COLORS.get(lvl, LEVEL_COLORS["0"])
        stroke = LEVEL_STROKE.get(lvl, LEVEL_STROKE["0"])
        delay = -(idx * step)
        parts.append(
            f'  <rect class="cell" x="{x:.1f}" y="{y:.1f}" width="{CELL}" height="{CELL}" '
            f'rx="2.5" fill="{fill}" stroke="{stroke}" stroke-width="0.6" '
            f'style="animation-delay:{delay:.3f}s"><title>{c["date"]}</title></rect>'
        )

    # Plasma scan aura trailing the telemetry probe
    parts.append(
        f"""  <g>
    <ellipse cx="0" cy="0" rx="11" ry="4.5" fill="url(#scanGlow)" filter="url(#softBlur)">
      <animateMotion dur="{total_duration:.2f}s" repeatCount="indefinite" rotate="auto" path="{path_d}"/>
    </ellipse>
  </g>"""
    )

    # Autonomous telemetry probe vector
    parts.append(
        f"""  <g filter="url(#probeGlow)">
    <g>
      <polygon points="-10,-1.8 -1,0 -10,1.8" fill="url(#wakeGrad)"/>
      <polygon points="6.5,0 -2.5,-3.6 -0.8,0 -2.5,3.6" fill="url(#hullGrad)" stroke="#e0f2fe" stroke-width="0.55"/>
      <circle cx="1.8" cy="0" r="1.2" fill="#f0fdfa"/>
      <animateMotion dur="{total_duration:.2f}s" repeatCount="indefinite" rotate="auto" path="{path_d}"/>
    </g>
  </g>"""
    )

    parts.append(
        f'  <text x="{width - MARGIN_R:.0f}" y="{height - 5:.0f}" text-anchor="end" class="sub">'
        f"{active_days} active days in window · @{username}</text>"
    )
    parts.append("</svg>")
    return "\n".join(parts)


def main() -> None:
    if len(sys.argv) not in (3, 4):
        print("usage: generate_rover.py <github_username> <output_path> [weeks|all]", file=sys.stderr)
        sys.exit(1)
    username, out_path = sys.argv[1], sys.argv[2]
    weeks = DEFAULT_WEEKS
    if len(sys.argv) == 4:
        weeks = 0 if sys.argv[3] == "all" else int(sys.argv[3])

    cells = fetch_contributions(username)
    svg = build_svg(cells, username, weeks_window=weeks)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"wrote {out_path} ({len(cells)} cells parsed, window={weeks or 'all'})")


if __name__ == "__main__":
    main()
