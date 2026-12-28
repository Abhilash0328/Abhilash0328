#!/usr/bin/env python3
"""
Generates a self-hosted GitHub stats card SVG (repositories, stars, followers,
contributions, streaks, and top language distribution) with zero reliance on
third-party Vercel widgets that get rate-limited or go offline.

Usage: python3 scripts/generate_stats.py <github_username> <output_path>
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import date

API = "https://api.github.com"

LANG_COLORS = {
    "Python": "#3572A5",
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Java": "#b07219",
    "C": "#555555",
    "C++": "#f34b7d",
    "Jupyter Notebook": "#DA5B0B",
    "Shell": "#89e051",
    "Dockerfile": "#384d54",
    "SQL": "#e38c00",
    "Go": "#00ADD8",
    "Rust": "#dea584",
}
DEFAULT_LANG_COLOR = "#64748b"


def _req(url: str):
    headers = {
        "User-Agent": "abhilash0328-profile-stats",
        "Accept": "application/vnd.github+json",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_profile(username: str) -> dict:
    return _req(f"{API}/users/{username}")


def fetch_repos(username: str) -> list[dict]:
    return _req(f"{API}/users/{username}/repos?per_page=100")


def fetch_languages(repo_full_name: str) -> dict[str, int]:
    try:
        return _req(f"{API}/repos/{repo_full_name}/languages")
    except Exception:
        return {}


def fetch_contribution_days(username: str) -> tuple[int, list[dict]]:
    url = f"https://github.com/users/{username}/contributions"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")

    total_match = re.search(r"([\d,]+)\s+contributions", html)
    total = int(total_match.group(1).replace(",", "")) if total_match else 0

    tag_pattern = re.compile(r"<td\b[^>]*ContributionCalendar-day[^>]*>", re.IGNORECASE)
    days: list[dict] = []
    for tag in tag_pattern.findall(html):
        d_match = re.search(r'data-date="([\d-]+)"', tag)
        lvl_match = re.search(r'data-level="(\d)"', tag)
        if d_match and lvl_match:
            days.append({"date": d_match.group(1), "level": int(lvl_match.group(1))})

    days.sort(key=lambda x: x["date"])
    return total, days


def compute_streaks(days: list[dict]) -> tuple[int, int]:
    if not days:
        return 0, 0

    longest = cur_run = 0
    prev_date = None
    for d in days:
        this_date = date.fromisoformat(d["date"])
        if d["level"] > 0:
            if prev_date is not None and (this_date - prev_date).days == 1:
                cur_run += 1
            else:
                cur_run = 1
            longest = max(longest, cur_run)
        else:
            cur_run = 0
        prev_date = this_date

    # Current streak: allow today to still be 0 if yesterday was active
    current = 0
    rev = list(reversed(days))
    start_idx = 0
    if rev and rev[0]["level"] == 0 and len(rev) > 1 and rev[1]["level"] > 0:
        start_idx = 1
    for d in rev[start_idx:]:
        if d["level"] > 0:
            current += 1
        else:
            break
    return current, longest


def build_svg(
    username: str,
    profile: dict,
    repos: list[dict],
    days: list[dict],
    total_contribs: int,
) -> str:
    # Include all public repos owned by the user so mirrored team projects count too
    owned = [r for r in repos if not r.get("archived")]
    total_stars = sum(r.get("stargazers_count", 0) for r in owned)
    public_repos = profile.get("public_repos", len(owned))
    followers = profile.get("followers", 0)

    current_streak, longest_streak = compute_streaks(days)

    lang_bytes: dict[str, int] = {}
    for r in owned:
        full_name = r.get("full_name")
        if not full_name:
            continue
        for lang, n in fetch_languages(full_name).items():
            lang_bytes[lang] = lang_bytes.get(lang, 0) + n

    total_bytes = sum(lang_bytes.values()) or 1
    top_langs = sorted(lang_bytes.items(), key=lambda kv: kv[1], reverse=True)[:5]

    width = 480
    stat_rows = [
        ("Public Repositories", str(public_repos)),
        ("Contributions (Last Year)", str(total_contribs)),
        ("Total Stars Earned", str(total_stars)),
        ("Followers", str(followers)),
        ("Current Streak", f"{current_streak} day{'s' if current_streak != 1 else ''}"),
        ("Longest Streak", f"{longest_streak} day{'s' if longest_streak != 1 else ''}"),
    ]

    body: list[str] = []
    body.append('  <rect x="0.5" y="0.5" width="479" height="4" rx="2" fill="url(#accentGrad)"/>')
    body.append(f'  <text x="22" y="34" class="h1">GitHub Telemetry — @{username}</text>')
    body.append('  <line x1="22" y1="46" x2="458" y2="46" stroke="#1e293b" stroke-width="1"/>')

    y = 70
    for label, value in stat_rows:
        body.append(f'  <text x="22" y="{y}" class="label">{label}</text>')
        body.append(f'  <text x="{width - 22}" y="{y}" text-anchor="end" class="value">{value}</text>')
        y += 24

    y += 8
    body.append(f'  <line x1="22" y1="{y - 14}" x2="458" y2="{y - 14}" stroke="#1e293b" stroke-width="1"/>')
    body.append(f'  <text x="22" y="{y}" class="section">TOP LANGUAGES ACROSS REPOSITORIES</text>')
    y += 12

    bar_x = 22
    bar_w = width - 44
    bar_h = 10
    if top_langs:
        body.append(f'  <clipPath id="barClip"><rect x="{bar_x}" y="{y}" width="{bar_w}" height="{bar_h}" rx="5"/></clipPath>')
        body.append('  <g clip-path="url(#barClip)">')
        x_cursor = float(bar_x)
        top_sum = sum(n for _, n in top_langs) or 1
        for lang, n in top_langs:
            seg_w = max(bar_w * (n / top_sum), 2.0)
            color = LANG_COLORS.get(lang, DEFAULT_LANG_COLOR)
            body.append(
                f'    <rect x="{x_cursor:.1f}" y="{y}" width="{seg_w:.1f}" height="{bar_h}" fill="{color}"/>'
            )
            x_cursor += seg_w
        body.append("  </g>")
        y += bar_h + 20

        for lang, n in top_langs:
            frac = (n / total_bytes) * 100.0
            color = LANG_COLORS.get(lang, DEFAULT_LANG_COLOR)
            body.append(f'  <circle cx="27" cy="{y - 4}" r="4" fill="{color}"/>')
            body.append(f'  <text x="38" y="{y}" class="langname">{lang}</text>')
            body.append(f'  <text x="{width - 22}" y="{y}" text-anchor="end" class="pct">{frac:.1f}%</text>')
            y += 20
    else:
        body.append(f'  <text x="22" y="{y + 12}" class="pct">Language telemetry pending first push</text>')
        y += 24

    height = y + 14

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" font-family="Segoe UI, Helvetica, Arial, sans-serif">',
        """  <defs>
    <linearGradient id="accentGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#0d9488"/>
      <stop offset="50%" stop-color="#2dd4bf"/>
      <stop offset="100%" stop-color="#38bdf8"/>
    </linearGradient>
    <style>
      .card { fill: #0b1220; stroke: #1e293b; stroke-width: 1; }
      .h1 { fill: #f1f5f9; font-size: 15px; font-weight: 700; }
      .section { fill: #64748b; font-size: 10px; font-weight: 700; letter-spacing: 0.8px; }
      .label { fill: #94a3b8; font-size: 12px; }
      .value { fill: #2dd4bf; font-size: 12.5px; font-weight: 700; }
      .langname { fill: #e2e8f0; font-size: 11.5px; font-weight: 500; }
      .pct { fill: #94a3b8; font-size: 11px; }
    </style>
  </defs>""",
        f'  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" class="card"/>',
        *body,
        "</svg>",
    ]
    return "\n".join(svg)


def main() -> None:
    if len(sys.argv) != 3:
        print("usage: generate_stats.py <github_username> <output_path>", file=sys.stderr)
        sys.exit(1)
    username, out_path = sys.argv[1], sys.argv[2]

    profile = fetch_profile(username)
    repos = fetch_repos(username)
    total_contribs, days = fetch_contribution_days(username)

    svg = build_svg(username, profile, repos, days, total_contribs)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
