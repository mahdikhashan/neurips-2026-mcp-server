"""Poster session times and locations, read live from the official NeurIPS 2026 poster pages.

The dataset has no schedule, so this module fetches https://neurips.cc/virtual/2026/poster/<n>
and reads the date/time and location shown at the top of the page. Results are cached for an
hour. Set NEURIPS_2026_OFFLINE=1 to turn network access off.
"""
from __future__ import annotations

import html
import os
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from .store import Store

POSTER_URL = "https://neurips.cc/virtual/2026/poster/{n}"
USER_AGENT = "neurips-2026-mcp-server/0.3 (+https://github.com/mahdikhashan/neurips-2026-mcp-server)"
CACHE_TTL = 3600
CAVEAT = (
    "Read live from the official NeurIPS 2026 poster page at the time shown in fetched_at. "
    "Schedules can change: check the page or the conference app before you go."
)

_PILL = re.compile(r'<span class="meta-pill">\s*<i class="([^"]+)"></i>(.*?)</span>', re.S)
_TAGS = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_WHEN = re.compile(
    r"(?P<day>\w{3}), (?P<mon>\w{3}) (?P<d>\d{1,2}), (?P<y>\d{4}) \W+ "
    r"(?P<start>\d{1,2}:\d{2} [AP]M) \W+ (?P<end>\d{1,2}:\d{2} [AP]M)(?: (?P<tz>[A-Z]{2,5}))?"
)

_cache: dict[str, tuple[float, dict]] = {}


def _clean(fragment: str) -> str:
    return _WS.sub(" ", html.unescape(_TAGS.sub(" ", fragment))).strip()


def parse_poster_page(page: str) -> dict:
    """Pull the session time and location pills out of a poster page."""
    sessions, locations = [], []
    for icon, body in _PILL.findall(page):
        text = _clean(body)
        if not text:
            continue
        if "calendar" in icon:
            sessions.append(text)
        elif "map-marker" in icon:
            locations.append(text)
    out = {"session": sessions[0] if sessions else None, "location": locations[0] if locations else None}
    if len(sessions) > 1 or len(locations) > 1:
        out["all_sessions"], out["all_locations"] = sessions, locations
    m = _WHEN.search(out["session"] or "")
    if m:
        try:
            start = datetime.strptime(f"{m['d']} {m['mon']} {m['y']} {m['start']}", "%d %b %Y %I:%M %p")
            end = datetime.strptime(f"{m['d']} {m['mon']} {m['y']} {m['end']}", "%d %b %Y %I:%M %p")
            out.update(day=start.strftime("%a %d %b"), start=start.strftime("%H:%M"), end=end.strftime("%H:%M"),
                       timezone=m["tz"], _sort=start.isoformat())
        except ValueError:
            pass
    return out


def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "replace")


def poster_location(s: Store, paper_id: str) -> dict:
    pid = s.resolve_paper_id(paper_id)
    p = s.paper_by_id.get(pid)
    if not p:
        return {"id": paper_id, "error": "No paper with that id."}
    url = p.get("neurips_url") or POSTER_URL.format(n=pid.lstrip("p"))
    row = {"id": pid, "title": p.get("title"), "url": url}
    hit = _cache.get(pid)
    if hit and time.time() - hit[0] < CACHE_TTL:
        return {**row, **hit[1]}
    if os.environ.get("NEURIPS_2026_OFFLINE"):
        return {**row, "error": "Network access is off (NEURIPS_2026_OFFLINE). Open the url for the session and location."}
    try:
        info = parse_poster_page(_fetch(url))
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return {**row, "error": f"Could not read the poster page: {e}"}
    info["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not info["session"] and not info["location"]:
        info["error"] = "The page shows no session or location yet."
    _cache[pid] = (time.time(), info)
    return {**row, **info}


def poster_locations(s: Store, paper_ids: list[str]) -> dict:
    ids = list(dict.fromkeys(paper_ids))[:40]
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lambda i: poster_location(s, i), ids))
    found = [r for r in rows if r.get("_sort")]
    found.sort(key=lambda r: (r["_sort"], r.get("location") or ""))
    days: dict[str, list[dict]] = {}
    for r in found:
        days.setdefault(r["day"], []).append(
            {"start": r["start"], "end": r["end"], "location": r.get("location"), "id": r["id"], "title": r["title"]}
        )
    for r in rows:
        r.pop("_sort", None)
    return {
        "posters": rows,
        "by_day": days,
        "not_scheduled": [r["id"] for r in rows if r["id"] not in {f["id"] for f in found}],
        "caveat": CAVEAT,
    }
