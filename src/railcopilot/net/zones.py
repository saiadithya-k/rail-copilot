"""The railway zones, and which zone agent looks after each station.

Zones and divisions are the official ones since the South Coast Railway started on 1 June 2026.
The division of each station comes from the 2026 station list. Three small pieces are looked after
by a neighbour, because they are too short for an agent of their own (see OTHERS).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from .world import dist, world


@dataclass(frozen=True)
class Zone:
    key: str
    title: str
    base: str                       # headquarters
    divisions: dict                 # division code -> (name, main station)


ZONES = (
    Zone("SR", "Southern Railway", "Chennai", {
        "MAS": ("Chennai", "MAS"), "SA": ("Salem", "SA"), "TPJ": ("Tiruchchirappalli", "TPJ"),
        "MDU": ("Madurai", "MDU"), "PGT": ("Palakkad", "PGT"), "TVC": ("Thiruvananthapuram", "TVC")}),
    Zone("SWR", "South Western Railway", "Hubballi", {
        "SBC": ("Bengaluru", "SBC"), "MYS": ("Mysuru", "MYS"), "UBL": ("Hubballi", "UBL"), "KAWR": ("Konkan line", "KAWR")}),
    Zone("SCR", "South Central Railway", "Secunderabad", {
        "SC": ("Secunderabad", "SC"), "HYB": ("Hyderabad", "HYB"), "SUR": ("Kalaburagi line", "KLBG")}),
    Zone("SCOR", "South Coast Railway", "Visakhapatnam", {
        "BZA": ("Vijayawada", "BZA"), "GNT": ("Guntur", "GNT"), "GTL": ("Guntakal", "GTL"), "VSKP": ("Visakhapatnam", "VSKP")}),
)
OTHERS = {"RGDA": "VSKP", "KUR": "VSKP", "NED": "HYB", "NGP": "SC", "Chennai": "MAS", "Bengaluru": "SBC"}
DIVISION = {d: (i, name, hub) for i, z in enumerate(ZONES) for d, (name, hub) in z.divisions.items()}


@lru_cache(maxsize=1)
def divisions() -> tuple[str, ...]:
    """The division of every station. A station that differs from all its neighbours follows them: that is a slip in the list."""
    w = world()
    own = [OTHERS.get(s.get("division") or "", s.get("division") or "") for s in w.stations]
    hubs = {d: w.code[hub] for d, (_, _, hub) in DIVISION.items() if hub in w.code}
    own = [d if d in DIVISION else min(hubs, key=lambda x: dist(w.xy[i], w.xy[hubs[x]])) for i, d in enumerate(own)]
    for _ in range(3):
        new = list(own)
        for i, near in enumerate(w.next):
            count = Counter(own[j] for j in near)
            if near and own[i] not in count:
                new[i] = count.most_common(1)[0][0]
        own = new
    return tuple(own)


@lru_cache(maxsize=1)
def zone_of() -> tuple[int, ...]:
    """Number of the zone (0 to 3) of every station."""
    return tuple(DIVISION[d][0] for d in divisions())


@lru_cache(maxsize=1)
def borders() -> list[tuple[int, int]]:
    z = zone_of()
    return [(u, v) for u, v in world().link if u < v and z[u] != z[v]]
