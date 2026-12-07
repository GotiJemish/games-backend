from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple

TTR_COLORS: List[str] = ["RED", "BLUE", "GREEN", "YELLOW", "BLACK"]

TRAIN_CARD_COLORS: List[str] = [
    "RED", "BLUE", "GREEN", "YELLOW", "BLACK", "ORANGE", "PINK", "WHITE", "LOCO"
]

LENGTH_POINTS: Dict[int, int] = {1: 1, 2: 2, 3: 4, 4: 7, 5: 10, 6: 15}

CITIES: Dict[str, Tuple[float, float]] = {
    "Vancouver": (82.0, 96.4),
    "Seattle": (93.7, 127.2),
    "Portland": (87.8, 169.5),
    "San Francisco": (92.2, 283.2),
    "Los Angeles": (153.6, 345.0),
    "Calgary": (213.5, 68.8),
    "Helena": (244.2, 140.2),
    "Salt Lake City": (245.7, 234.5),
    "Las Vegas": (198.9, 309.2),
    "Phoenix": (242.8, 354.8),
    "Winnipeg": (462.1, 86.6),
    "Denver": (346.5, 252.4),
    "Santa Fe": (333.4, 317.4),
    "El Paso": (324.6, 380.8),
    "Duluth": (535.2, 137.0),
    "Omaha": (479.6, 226.4),
    "Kansas City": (498.6, 265.4),
    "Oklahoma City": (456.2, 320.6),
    "Dallas": (466.5, 364.5),
    "Houston": (486.9, 413.2),
    "Sault St. Marie": (649.2, 141.9),
    "Chicago": (600.9, 216.6),
    "Saint Louis": (562.9, 270.2),
    "Little Rock": (532.2, 333.6),
    "New Orleans": (564.4, 410.0),
    "Nashville": (612.6, 309.2),
    "Atlanta": (647.7, 349.9),
    "Miami": (709.1, 478.2),
    "Toronto": (717.8, 179.2),
    "Pittsburgh": (704.7, 239.4),
    "Raleigh": (728.1, 320.6),
    "Charleston": (713.5, 367.8),
    "Montreal": (805.5, 146.8),
    "Boston": (855.2, 205.2),
    "New York": (808.5, 234.5),
    "Washington": (764.6, 276.8),
}

# Authentic Ticket to Ride North America route network (parallel twin routes share city pair)
_RAW_ROUTES: List[Tuple[str, str, int, str]] = [
    ("Vancouver", "Seattle", 1, "GRAY"),
    ("Vancouver", "Seattle", 1, "GRAY"),
    ("Vancouver", "Calgary", 3, "GRAY"),
    ("Seattle", "Calgary", 4, "GRAY"),
    ("Seattle", "Helena", 6, "YELLOW"),
    ("Seattle", "Portland", 1, "GRAY"),
    ("Seattle", "Portland", 1, "GRAY"),
    ("Portland", "Salt Lake City", 6, "BLUE"),
    ("Portland", "San Francisco", 5, "GREEN"),
    ("Portland", "San Francisco", 5, "PINK"),
    ("San Francisco", "Salt Lake City", 5, "ORANGE"),
    ("San Francisco", "Salt Lake City", 5, "WHITE"),
    ("San Francisco", "Los Angeles", 3, "PINK"),
    ("San Francisco", "Los Angeles", 3, "YELLOW"),
    ("Los Angeles", "Las Vegas", 2, "GRAY"),
    ("Los Angeles", "Phoenix", 3, "GRAY"),
    ("Los Angeles", "El Paso", 6, "BLACK"),
    ("Calgary", "Winnipeg", 6, "WHITE"),
    ("Calgary", "Helena", 4, "GRAY"),
    ("Helena", "Winnipeg", 4, "BLUE"),
    ("Helena", "Duluth", 6, "ORANGE"),
    ("Helena", "Omaha", 5, "RED"),
    ("Helena", "Denver", 4, "GREEN"),
    ("Helena", "Salt Lake City", 3, "PINK"),
    ("Salt Lake City", "Las Vegas", 3, "ORANGE"),
    ("Salt Lake City", "Denver", 3, "RED"),
    ("Salt Lake City", "Denver", 3, "YELLOW"),
    ("Phoenix", "Santa Fe", 3, "GRAY"),
    ("Phoenix", "El Paso", 3, "GRAY"),
    ("Phoenix", "Denver", 5, "WHITE"),
    ("Winnipeg", "Sault St. Marie", 6, "GRAY"),
    ("Winnipeg", "Duluth", 4, "BLACK"),
    ("Denver", "Omaha", 4, "PINK"),
    ("Denver", "Kansas City", 4, "BLACK"),
    ("Denver", "Kansas City", 4, "ORANGE"),
    ("Denver", "Oklahoma City", 4, "RED"),
    ("Denver", "Santa Fe", 2, "GRAY"),
    ("Santa Fe", "Oklahoma City", 3, "BLUE"),
    ("Santa Fe", "El Paso", 2, "GRAY"),
    ("El Paso", "Oklahoma City", 5, "YELLOW"),
    ("El Paso", "Dallas", 4, "RED"),
    ("El Paso", "Houston", 6, "GREEN"),
    ("Duluth", "Sault St. Marie", 3, "GRAY"),
    ("Duluth", "Toronto", 6, "PINK"),
    ("Duluth", "Chicago", 3, "RED"),
    ("Duluth", "Omaha", 2, "GRAY"),
    ("Duluth", "Omaha", 2, "GRAY"),
    ("Omaha", "Chicago", 4, "BLUE"),
    ("Omaha", "Kansas City", 1, "GRAY"),
    ("Omaha", "Kansas City", 1, "GRAY"),
    ("Kansas City", "Saint Louis", 2, "BLUE"),
    ("Kansas City", "Saint Louis", 2, "PINK"),
    ("Kansas City", "Oklahoma City", 2, "GRAY"),
    ("Kansas City", "Oklahoma City", 2, "GRAY"),
    ("Oklahoma City", "Little Rock", 2, "GRAY"),
    ("Oklahoma City", "Dallas", 2, "GRAY"),
    ("Oklahoma City", "Dallas", 2, "GRAY"),
    ("Dallas", "Little Rock", 2, "GRAY"),
    ("Dallas", "Houston", 1, "GRAY"),
    ("Dallas", "Houston", 1, "GRAY"),
    ("Houston", "New Orleans", 2, "GRAY"),
    ("Sault St. Marie", "Montreal", 5, "BLACK"),
    ("Sault St. Marie", "Toronto", 2, "GRAY"),
    ("Chicago", "Toronto", 4, "WHITE"),
    ("Chicago", "Pittsburgh", 3, "ORANGE"),
    ("Chicago", "Pittsburgh", 3, "BLACK"),
    ("Chicago", "Saint Louis", 2, "GREEN"),
    ("Chicago", "Saint Louis", 2, "WHITE"),
    ("Saint Louis", "Pittsburgh", 5, "GREEN"),
    ("Saint Louis", "Nashville", 2, "GRAY"),
    ("Saint Louis", "Little Rock", 2, "GRAY"),
    ("Little Rock", "Nashville", 3, "WHITE"),
    ("Little Rock", "New Orleans", 3, "GREEN"),
    ("New Orleans", "Atlanta", 4, "YELLOW"),
    ("New Orleans", "Atlanta", 4, "ORANGE"),
    ("New Orleans", "Miami", 6, "RED"),
    ("Nashville", "Pittsburgh", 4, "YELLOW"),
    ("Nashville", "Raleigh", 3, "BLACK"),
    ("Nashville", "Atlanta", 1, "GRAY"),
    ("Atlanta", "Raleigh", 2, "GRAY"),
    ("Atlanta", "Raleigh", 2, "GRAY"),
    ("Atlanta", "Charleston", 2, "GRAY"),
    ("Atlanta", "Miami", 5, "BLUE"),
    ("Miami", "Charleston", 4, "PINK"),
    ("Toronto", "Montreal", 3, "GRAY"),
    ("Toronto", "Pittsburgh", 2, "GRAY"),
    ("Pittsburgh", "New York", 2, "WHITE"),
    ("Pittsburgh", "New York", 2, "GREEN"),
    ("Pittsburgh", "Washington", 2, "GRAY"),
    ("Pittsburgh", "Raleigh", 2, "GRAY"),
    ("Raleigh", "Washington", 2, "GRAY"),
    ("Raleigh", "Washington", 2, "GRAY"),
    ("Raleigh", "Charleston", 2, "GRAY"),
    ("Montreal", "Boston", 2, "GRAY"),
    ("Montreal", "Boston", 2, "GRAY"),
    ("Montreal", "New York", 3, "BLUE"),
    ("Boston", "New York", 2, "YELLOW"),
    ("Boston", "New York", 2, "RED"),
    ("New York", "Washington", 2, "ORANGE"),
    ("New York", "Washington", 2, "BLACK"),
]

ROUTES: List[Dict[str, Any]] = []
_pair_counts: Dict[Tuple[str, str], int] = {}
for idx, (c1, c2, length, col) in enumerate(_RAW_ROUTES):
    pair = tuple(sorted((c1, c2)))
    slot = _pair_counts.get(pair, 0)
    _pair_counts[pair] = slot + 1
    ROUTES.append({
        "id": idx,
        "city1": c1,
        "city2": c2,
        "length": length,
        "color": col,
        "slot": slot,  # 0 or 1 for parallel twin routes
        "is_double": False,
    })

for r in ROUTES:
    pair = tuple(sorted((r["city1"], r["city2"])))
    if _pair_counts[pair] > 1:
        r["is_double"] = True

TICKETS: List[Dict[str, Any]] = [
    {"id": i, "city1": c1, "city2": c2, "points": pts}
    for i, (c1, c2, pts) in enumerate([
        ("Los Angeles", "New York", 21),
        ("Duluth", "Houston", 8),
        ("Sault St. Marie", "Nashville", 8),
        ("New York", "Atlanta", 6),
        ("Portland", "Nashville", 17),
        ("Vancouver", "Montreal", 20),
        ("Duluth", "El Paso", 10),
        ("Toronto", "Miami", 10),
        ("Portland", "Phoenix", 11),
        ("Dallas", "New York", 11),
        ("Calgary", "Salt Lake City", 7),
        ("Calgary", "Phoenix", 13),
        ("Los Angeles", "Miami", 20),
        ("Winnipeg", "Little Rock", 11),
        ("San Francisco", "Atlanta", 17),
        ("Kansas City", "Houston", 5),
        ("Los Angeles", "Chicago", 16),
        ("Denver", "Pittsburgh", 11),
        ("Chicago", "Santa Fe", 9),
        ("Vancouver", "Santa Fe", 13),
        ("Boston", "Miami", 12),
        ("Chicago", "New Orleans", 7),
        ("Montreal", "Atlanta", 9),
        ("Seattle", "New York", 22),
        ("Denver", "El Paso", 4),
        ("Helena", "Los Angeles", 8),
        ("Winnipeg", "Houston", 12),
        ("Montreal", "New Orleans", 13),
        ("Sault St. Marie", "Oklahoma City", 9),
        ("Seattle", "Los Angeles", 9),
    ])
]


def are_cities_connected(claimed: List[Optional[str]], color: str, start: str, target: str) -> bool:
    if start == target:
        return True
    adj: Dict[str, List[str]] = {}
    for idx, owner in enumerate(claimed):
        if owner == color:
            r = ROUTES[idx]
            adj.setdefault(r["city1"], []).append(r["city2"])
            adj.setdefault(r["city2"], []).append(r["city1"])
    visited: Set[str] = {start}
    q: deque[str] = deque([start])
    while q:
        cur = q.popleft()
        if cur == target:
            return True
        for nb in adj.get(cur, []):
            if nb not in visited:
                visited.add(nb)
                q.append(nb)
    return False


def longest_continuous_path(claimed: List[Optional[str]], color: str) -> int:
    edges_by_city: Dict[str, List[Tuple[int, str, int]]] = {}
    cities_used: Set[str] = set()
    for idx, owner in enumerate(claimed):
        if owner == color:
            r = ROUTES[idx]
            edges_by_city.setdefault(r["city1"], []).append((idx, r["city2"], r["length"]))
            edges_by_city.setdefault(r["city2"], []).append((idx, r["city1"], r["length"]))
            cities_used.add(r["city1"])
            cities_used.add(r["city2"])

    if not cities_used:
        return 0

    best = 0
    used_edges: Set[int] = set()

    def dfs(city: str, cur_len: int):
        nonlocal best
        if cur_len > best:
            best = cur_len
        for eid, nxt_city, rlen in edges_by_city.get(city, []):
            if eid not in used_edges:
                used_edges.add(eid)
                dfs(nxt_city, cur_len + rlen)
                used_edges.remove(eid)

    for start_city in cities_used:
        dfs(start_city, 0)
    return best
