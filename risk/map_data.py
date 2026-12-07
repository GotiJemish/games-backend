from collections import deque
from typing import Any, Dict, List

RISK_COLORS = ["RED", "BLUE", "GREEN", "YELLOW", "PURPLE", "ORANGE"]

CONTINENTS: Dict[str, Dict[str, Any]] = {
    "north_america": {"name": "North America", "bonus": 5, "color": "#d97706", "territories": list(range(0, 9))},
    "south_america": {"name": "South America", "bonus": 2, "color": "#dc2626", "territories": list(range(9, 13))},
    "europe": {"name": "Europe", "bonus": 5, "color": "#2563eb", "territories": list(range(13, 20))},
    "africa": {"name": "Africa", "bonus": 3, "color": "#9333ea", "territories": list(range(20, 26))},
    "asia": {"name": "Asia", "bonus": 7, "color": "#16a34a", "territories": list(range(26, 38))},
    "australia": {"name": "Australia", "bonus": 2, "color": "#0d9488", "territories": list(range(38, 42))},
}

TERRITORIES: List[Dict[str, Any]] = [
    # North America (0..8)
    {"id": 0, "name": "Alaska", "abbr": "ALK", "continent": "north_america", "x": 65, "y": 95, "neighbors": [1, 3, 29]},
    {"id": 1, "name": "NW Territory", "abbr": "NWT", "continent": "north_america", "x": 155, "y": 92, "neighbors": [0, 2, 3, 4]},
    {"id": 2, "name": "Greenland", "abbr": "GRL", "continent": "north_america", "x": 320, "y": 62, "neighbors": [1, 4, 5, 13]},
    {"id": 3, "name": "Alberta", "abbr": "ALB", "continent": "north_america", "x": 140, "y": 152, "neighbors": [0, 1, 4, 6]},
    {"id": 4, "name": "Ontario", "abbr": "ONT", "continent": "north_america", "x": 215, "y": 156, "neighbors": [1, 2, 3, 5, 6, 7]},
    {"id": 5, "name": "Quebec", "abbr": "QUE", "continent": "north_america", "x": 288, "y": 154, "neighbors": [2, 4, 7]},
    {"id": 6, "name": "Western US", "abbr": "WUS", "continent": "north_america", "x": 150, "y": 218, "neighbors": [3, 4, 7, 8]},
    {"id": 7, "name": "Eastern US", "abbr": "EUS", "continent": "north_america", "x": 236, "y": 222, "neighbors": [4, 5, 6, 8]},
    {"id": 8, "name": "Central America", "abbr": "CAM", "continent": "north_america", "x": 170, "y": 284, "neighbors": [6, 7, 9]},
    # South America (9..12)
    {"id": 9, "name": "Venezuela", "abbr": "VEN", "continent": "south_america", "x": 230, "y": 338, "neighbors": [8, 10, 11]},
    {"id": 10, "name": "Peru", "abbr": "PER", "continent": "south_america", "x": 225, "y": 412, "neighbors": [9, 11, 12]},
    {"id": 11, "name": "Brazil", "abbr": "BRA", "continent": "south_america", "x": 300, "y": 392, "neighbors": [9, 10, 12, 20]},
    {"id": 12, "name": "Argentina", "abbr": "ARG", "continent": "south_america", "x": 255, "y": 488, "neighbors": [10, 11]},
    # Europe (13..19)
    {"id": 13, "name": "Iceland", "abbr": "ICE", "continent": "europe", "x": 412, "y": 108, "neighbors": [2, 14, 15]},
    {"id": 14, "name": "Scandinavia", "abbr": "SCA", "continent": "europe", "x": 495, "y": 105, "neighbors": [13, 15, 16, 19]},
    {"id": 15, "name": "Great Britain", "abbr": "GBR", "continent": "europe", "x": 412, "y": 168, "neighbors": [13, 14, 16, 17]},
    {"id": 16, "name": "Northern Europe", "abbr": "NEU", "continent": "europe", "x": 488, "y": 176, "neighbors": [14, 15, 17, 18, 19]},
    {"id": 17, "name": "Western Europe", "abbr": "WEU", "continent": "europe", "x": 420, "y": 234, "neighbors": [15, 16, 18, 20]},
    {"id": 18, "name": "Southern Europe", "abbr": "SEU", "continent": "europe", "x": 502, "y": 236, "neighbors": [16, 17, 19, 20, 21, 35]},
    {"id": 19, "name": "Ukraine", "abbr": "UKR", "continent": "europe", "x": 572, "y": 162, "neighbors": [14, 16, 18, 26, 33, 35]},
    # Africa (20..25)
    {"id": 20, "name": "North Africa", "abbr": "NAF", "continent": "africa", "x": 445, "y": 334, "neighbors": [11, 17, 18, 21, 22, 23]},
    {"id": 21, "name": "Egypt", "abbr": "EGY", "continent": "africa", "x": 528, "y": 318, "neighbors": [18, 20, 22, 35]},
    {"id": 22, "name": "East Africa", "abbr": "EAF", "continent": "africa", "x": 568, "y": 385, "neighbors": [20, 21, 23, 24, 25, 35]},
    {"id": 23, "name": "Congo", "abbr": "CON", "continent": "africa", "x": 502, "y": 405, "neighbors": [20, 22, 24]},
    {"id": 24, "name": "South Africa", "abbr": "SAF", "continent": "africa", "x": 518, "y": 482, "neighbors": [22, 23, 25]},
    {"id": 25, "name": "Madagascar", "abbr": "MAD", "continent": "africa", "x": 608, "y": 468, "neighbors": [22, 24]},
    # Asia (26..37)
    {"id": 26, "name": "Ural", "abbr": "URA", "continent": "asia", "x": 656, "y": 135, "neighbors": [19, 27, 33, 34]},
    {"id": 27, "name": "Siberia", "abbr": "SIB", "continent": "asia", "x": 725, "y": 102, "neighbors": [26, 28, 30, 31, 34]},
    {"id": 28, "name": "Yakutsk", "abbr": "YAK", "continent": "asia", "x": 805, "y": 82, "neighbors": [27, 29, 30]},
    {"id": 29, "name": "Kamchatka", "abbr": "KAM", "continent": "asia", "x": 905, "y": 96, "neighbors": [0, 28, 30, 31, 32]},
    {"id": 30, "name": "Irkutsk", "abbr": "IRK", "continent": "asia", "x": 798, "y": 146, "neighbors": [27, 28, 29, 31]},
    {"id": 31, "name": "Mongolia", "abbr": "MON", "continent": "asia", "x": 808, "y": 205, "neighbors": [27, 29, 30, 32, 34]},
    {"id": 32, "name": "Japan", "abbr": "JPN", "continent": "asia", "x": 918, "y": 208, "neighbors": [29, 31]},
    {"id": 33, "name": "Afghanistan", "abbr": "AFG", "continent": "asia", "x": 654, "y": 216, "neighbors": [19, 26, 34, 35, 36]},
    {"id": 34, "name": "China", "abbr": "CHN", "continent": "asia", "x": 768, "y": 265, "neighbors": [26, 27, 31, 33, 36, 37]},
    {"id": 35, "name": "Middle East", "abbr": "MDE", "continent": "asia", "x": 598, "y": 292, "neighbors": [18, 19, 21, 22, 33, 36]},
    {"id": 36, "name": "India", "abbr": "IND", "continent": "asia", "x": 706, "y": 316, "neighbors": [33, 34, 35, 37]},
    {"id": 37, "name": "Siam", "abbr": "SIA", "continent": "asia", "x": 792, "y": 334, "neighbors": [34, 36, 38]},
    # Australia (38..41)
    {"id": 38, "name": "Indonesia", "abbr": "IDN", "continent": "australia", "x": 815, "y": 408, "neighbors": [37, 39, 40]},
    {"id": 39, "name": "New Guinea", "abbr": "NGU", "continent": "australia", "x": 912, "y": 402, "neighbors": [38, 40, 41]},
    {"id": 40, "name": "Western Australia", "abbr": "WAU", "continent": "australia", "x": 838, "y": 484, "neighbors": [38, 39, 41]},
    {"id": 41, "name": "Eastern Australia", "abbr": "EAU", "continent": "australia", "x": 925, "y": 482, "neighbors": [39, 40]},
]


def calc_reinforcements(territories_state: List[Dict[str, Any]], color: str) -> int:
    owned_ids = {t["id"] for t in territories_state if t["owner"] == color}
    if not owned_ids:
        return 0
    base = max(3, len(owned_ids) // 3)
    bonus = 0
    for cdata in CONTINENTS.values():
        if all(tid in owned_ids for tid in cdata["territories"]):
            bonus += cdata["bonus"]
    return base + bonus


def are_connected_owned(territories_state: List[Dict[str, Any]], color: str, src_id: int, dst_id: int) -> bool:
    if src_id == dst_id:
        return False
    if territories_state[src_id]["owner"] != color or territories_state[dst_id]["owner"] != color:
        return False
    visited = {src_id}
    queue = deque([src_id])
    while queue:
        cur = queue.popleft()
        if cur == dst_id:
            return True
        for nid in TERRITORIES[cur]["neighbors"]:
            if nid not in visited and territories_state[nid]["owner"] == color:
                visited.add(nid)
                queue.append(nid)
    return False
