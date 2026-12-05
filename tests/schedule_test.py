"""Offline check of the poster page parser, plus an optional live check (NEURIPS_2026_LIVE=1)."""
import os

from neurips_2026_mcp import schedule
from neurips_2026_mcp.store import Store

PAGE = """
<span class="event-type-badge">Poster</span>
<span class="meta-pill">
    <i class="far fa-calendar-alt"></i>
    Fri, Dec 11, 2026 &bull; 8:30 AM &ndash; 11:30 AM AEDT
</span>
<span class="meta-pill">
    <i class="fas fa-map-marker-alt"></i>
    Hall C1 #A908
</span>
<span class="meta-pill status-pill" id="liveStatus" style="display: none;"><i class="fas fa-circle"></i></span>
"""

info = schedule.parse_poster_page(PAGE)
assert info["location"] == "Hall C1 #A908", info
assert info["session"].startswith("Fri, Dec 11, 2026"), info
assert (info["day"], info["start"], info["end"], info["timezone"]) == ("Fri 11 Dec", "08:30", "11:30", "AEDT"), info
assert schedule.parse_poster_page("<html></html>") == {"session": None, "location": None}
print("parser ok:", info["day"], info["start"], info["location"])

s = Store()
os.environ["NEURIPS_2026_OFFLINE"] = "1"
off = schedule.poster_locations(s, ["138880", "nope"])
assert "error" in off["posters"][0] and off["posters"][1]["error"] == "No paper with that id.", off
del os.environ["NEURIPS_2026_OFFLINE"]

if os.environ.get("NEURIPS_2026_LIVE"):
    live = schedule.poster_locations(s, ["p138880", "p155719"])
    print("live:", live["by_day"])
    assert live["by_day"], live
