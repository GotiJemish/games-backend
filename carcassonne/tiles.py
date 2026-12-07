import random
from typing import Any, Dict, List, Optional, Set, Tuple

# Edges ordered [N=0, E=1, S=2, W=3]
# Edge codes: "F" (Field), "R" (Road), "C" (City)
# Features: {"id": str, "type": "city"|"road"|"monastery", "edges": [int], "pennant": bool, "anchor": [x, y]}
# Note anchors are on a 100x100 SVG tile coordinate grid for unrotated rot=0.

TILE_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "A": {  # Monastery + Road S (x2)
        "count": 2,
        "edges": ["F", "F", "R", "F"],
        "features": [
            {"id": "monastery", "type": "monastery", "edges": [], "pennant": False, "anchor": [50, 44]},
            {"id": "road_S", "type": "road", "edges": [2], "pennant": False, "anchor": [50, 82]},
        ],
    },
    "B": {  # Monastery + 4 Fields (x4)
        "count": 4,
        "edges": ["F", "F", "F", "F"],
        "features": [
            {"id": "monastery", "type": "monastery", "edges": [], "pennant": False, "anchor": [50, 50]},
        ],
    },
    "C": {  # Full City + Pennant (x1)
        "count": 1,
        "edges": ["C", "C", "C", "C"],
        "features": [
            {"id": "city_all", "type": "city", "edges": [0, 1, 2, 3], "pennant": True, "anchor": [50, 50]},
        ],
    },
    "D": {  # START TILE: City N + Straight Road E-W (x4 total -> 1 start + 3 deck)
        "count": 4,
        "edges": ["C", "R", "F", "R"],
        "features": [
            {"id": "city_N", "type": "city", "edges": [0], "pennant": False, "anchor": [50, 18]},
            {"id": "road_EW", "type": "road", "edges": [1, 3], "pennant": False, "anchor": [50, 54]},
        ],
    },
    "E": {  # City N + 3 Fields (x5)
        "count": 5,
        "edges": ["C", "F", "F", "F"],
        "features": [
            {"id": "city_N", "type": "city", "edges": [0], "pennant": False, "anchor": [50, 18]},
        ],
    },
    "F": {  # Bridge City E-W + Pennant (x2)
        "count": 2,
        "edges": ["F", "C", "F", "C"],
        "features": [
            {"id": "city_EW", "type": "city", "edges": [1, 3], "pennant": True, "anchor": [50, 50]},
        ],
    },
    "G": {  # Bridge City N-S no pennant (x1)
        "count": 1,
        "edges": ["C", "F", "C", "F"],
        "features": [
            {"id": "city_NS", "type": "city", "edges": [0, 2], "pennant": False, "anchor": [50, 50]},
        ],
    },
    "H": {  # 2 Separate Cities opposite E & W (x3)
        "count": 3,
        "edges": ["F", "C", "F", "C"],
        "features": [
            {"id": "city_E", "type": "city", "edges": [1], "pennant": False, "anchor": [82, 50]},
            {"id": "city_W", "type": "city", "edges": [3], "pennant": False, "anchor": [18, 50]},
        ],
    },
    "I": {  # 2 Separate Cities adjacent N & E (x2)
        "count": 2,
        "edges": ["C", "C", "F", "F"],
        "features": [
            {"id": "city_N", "type": "city", "edges": [0], "pennant": False, "anchor": [50, 18]},
            {"id": "city_E", "type": "city", "edges": [1], "pennant": False, "anchor": [82, 50]},
        ],
    },
    "J": {  # City N + Curve Road E-S (x3)
        "count": 3,
        "edges": ["C", "R", "R", "F"],
        "features": [
            {"id": "city_N", "type": "city", "edges": [0], "pennant": False, "anchor": [50, 18]},
            {"id": "road_ES", "type": "road", "edges": [1, 2], "pennant": False, "anchor": [68, 68]},
        ],
    },
    "K": {  # City N + Curve Road S-W (x3)
        "count": 3,
        "edges": ["C", "F", "R", "R"],
        "features": [
            {"id": "city_N", "type": "city", "edges": [0], "pennant": False, "anchor": [50, 18]},
            {"id": "road_SW", "type": "road", "edges": [2, 3], "pennant": False, "anchor": [32, 68]},
        ],
    },
    "L": {  # City N + 3-way Road T-Junction E, S, W (x3)
        "count": 3,
        "edges": ["C", "R", "R", "R"],
        "features": [
            {"id": "city_N", "type": "city", "edges": [0], "pennant": False, "anchor": [50, 18]},
            {"id": "road_E", "type": "road", "edges": [1], "pennant": False, "anchor": [80, 56]},
            {"id": "road_S", "type": "road", "edges": [2], "pennant": False, "anchor": [50, 82]},
            {"id": "road_W", "type": "road", "edges": [3], "pennant": False, "anchor": [20, 56]},
        ],
    },
    "M": {  # Corner City N & W + Pennant (x2)
        "count": 2,
        "edges": ["C", "F", "F", "C"],
        "features": [
            {"id": "city_NW", "type": "city", "edges": [0, 3], "pennant": True, "anchor": [28, 28]},
        ],
    },
    "N": {  # Corner City N & W no pennant (x3)
        "count": 3,
        "edges": ["C", "F", "F", "C"],
        "features": [
            {"id": "city_NW", "type": "city", "edges": [0, 3], "pennant": False, "anchor": [28, 28]},
        ],
    },
    "O": {  # Corner City N & W + Curve Road E-S + Pennant (x2)
        "count": 2,
        "edges": ["C", "R", "R", "C"],
        "features": [
            {"id": "city_NW", "type": "city", "edges": [0, 3], "pennant": True, "anchor": [28, 28]},
            {"id": "road_ES", "type": "road", "edges": [1, 2], "pennant": False, "anchor": [72, 72]},
        ],
    },
    "P": {  # Corner City N & W + Curve Road E-S no pennant (x3)
        "count": 3,
        "edges": ["C", "R", "R", "C"],
        "features": [
            {"id": "city_NW", "type": "city", "edges": [0, 3], "pennant": False, "anchor": [28, 28]},
            {"id": "road_ES", "type": "road", "edges": [1, 2], "pennant": False, "anchor": [72, 72]},
        ],
    },
    "Q": {  # 3-Edge City N, E, W + Field S + Pennant (x1)
        "count": 1,
        "edges": ["C", "C", "F", "C"],
        "features": [
            {"id": "city_NEW", "type": "city", "edges": [0, 1, 3], "pennant": True, "anchor": [50, 34]},
        ],
    },
    "R": {  # 3-Edge City N, E, W + Field S (x3)
        "count": 3,
        "edges": ["C", "C", "F", "C"],
        "features": [
            {"id": "city_NEW", "type": "city", "edges": [0, 1, 3], "pennant": False, "anchor": [50, 34]},
        ],
    },
    "S": {  # 3-Edge City N, E, W + Road S + Pennant (x2)
        "count": 2,
        "edges": ["C", "C", "R", "C"],
        "features": [
            {"id": "city_NEW", "type": "city", "edges": [0, 1, 3], "pennant": True, "anchor": [50, 34]},
            {"id": "road_S", "type": "road", "edges": [2], "pennant": False, "anchor": [50, 82]},
        ],
    },
    "T": {  # 3-Edge City N, E, W + Road S no pennant (x1)
        "count": 1,
        "edges": ["C", "C", "R", "C"],
        "features": [
            {"id": "city_NEW", "type": "city", "edges": [0, 1, 3], "pennant": False, "anchor": [50, 34]},
            {"id": "road_S", "type": "road", "edges": [2], "pennant": False, "anchor": [50, 82]},
        ],
    },
    "U": {  # Straight Road N-S (x8)
        "count": 8,
        "edges": ["R", "F", "R", "F"],
        "features": [
            {"id": "road_NS", "type": "road", "edges": [0, 2], "pennant": False, "anchor": [50, 50]},
        ],
    },
    "V": {  # Curved Road S-W (x9)
        "count": 9,
        "edges": ["F", "F", "R", "R"],
        "features": [
            {"id": "road_SW", "type": "road", "edges": [2, 3], "pennant": False, "anchor": [34, 66]},
        ],
    },
    "W": {  # 3-Way Crossroads E, S, W (x4)
        "count": 4,
        "edges": ["F", "R", "R", "R"],
        "features": [
            {"id": "road_E", "type": "road", "edges": [1], "pennant": False, "anchor": [80, 52]},
            {"id": "road_S", "type": "road", "edges": [2], "pennant": False, "anchor": [50, 80]},
            {"id": "road_W", "type": "road", "edges": [3], "pennant": False, "anchor": [20, 52]},
        ],
    },
    "X": {  # 4-Way Crossroads N, E, S, W (x1)
        "count": 1,
        "edges": ["R", "R", "R", "R"],
        "features": [
            {"id": "road_N", "type": "road", "edges": [0], "pennant": False, "anchor": [50, 20]},
            {"id": "road_E", "type": "road", "edges": [1], "pennant": False, "anchor": [80, 50]},
            {"id": "road_S", "type": "road", "edges": [2], "pennant": False, "anchor": [50, 80]},
            {"id": "road_W", "type": "road", "edges": [3], "pennant": False, "anchor": [20, 50]},
        ],
    },
}

DIRS: List[Tuple[int, int]] = [(-1, 0), (0, 1), (1, 0), (0, -1)]  # N, E, S, W


def build_deck() -> List[str]:
    deck: List[str] = []
    for tid, tmpl in TILE_TEMPLATES.items():
        cnt = tmpl["count"] - (1 if tid == "D" else 0)  # Reserve 1 'D' for center (0, 0)
        deck.extend([tid] * cnt)
    random.shuffle(deck)
    return deck


def rotate_pt(x: float, y: float, rot: int) -> Tuple[float, float]:
    r = rot % 4
    if r == 0:
        return x, y
    if r == 1:
        return 100 - y, x
    if r == 2:
        return 100 - x, 100 - y
    return y, 100 - x


def get_rotated_edges(tile_id: str, rot: int) -> List[str]:
    base = TILE_TEMPLATES[tile_id]["edges"]
    r = rot % 4
    return [base[(i - r) % 4] for i in range(4)]


def get_rotated_features(tile_id: str, rot: int) -> List[Dict[str, Any]]:
    r = rot % 4
    res: List[Dict[str, Any]] = []
    for f in TILE_TEMPLATES[tile_id]["features"]:
        ax, ay = rotate_pt(f["anchor"][0], f["anchor"][1], r)
        res.append({
            "id": f["id"],
            "type": f["type"],
            "edges": [(e + r) % 4 for e in f["edges"]],
            "pennant": f["pennant"],
            "anchor": [ax, ay],
        })
    return res


def get_valid_placements(placed: Dict[str, Dict[str, Any]], tile_id: str) -> List[Dict[str, int]]:
    candidates: Set[Tuple[int, int]] = set()
    for key in placed:
        r_str, c_str = key.split(",")
        r, c = int(r_str), int(c_str)
        for dr, dc in DIRS:
            nk = f"{r + dr},{c + dc}"
            if nk not in placed:
                candidates.add((r + dr, c + dc))

    valid: List[Dict[str, int]] = []
    for r, c in sorted(candidates):
        for rot in range(4):
            edges = get_rotated_edges(tile_id, rot)
            ok = True
            for dir_idx, (dr, dc) in enumerate(DIRS):
                nk = f"{r + dr},{c + dc}"
                if nk in placed:
                    nb = placed[nk]
                    nb_edges = get_rotated_edges(nb["tile_id"], nb["rot"])
                    opp_dir = (dir_idx + 2) % 4
                    if edges[dir_idx] != nb_edges[opp_dir]:
                        ok = False
                        break
            if ok:
                valid.append({"row": r, "col": c, "rot": rot})
    return valid


def _find_feature_on_edge(tile_id: str, rot: int, edge_dir: int) -> Optional[Dict[str, Any]]:
    for f in get_rotated_features(tile_id, rot):
        if edge_dir in f["edges"]:
            return f
    return None


def trace_connected_feature(
    placed: Dict[str, Dict[str, Any]],
    start_row: int,
    start_col: int,
    start_feat_id: str,
) -> Dict[str, Any]:
    """BFS connected city or road component starting from (row, col, feat_id)."""
    start_key = f"{start_row},{start_col}"
    start_tile = placed[start_key]
    start_feats = {f["id"]: f for f in get_rotated_features(start_tile["tile_id"], start_tile["rot"])}
    start_f = start_feats[start_feat_id]
    ftype = start_f["type"]

    visited_nodes: Set[Tuple[int, int, str]] = {(start_row, start_col, start_feat_id)}
    queue: List[Tuple[int, int, str]] = [(start_row, start_col, start_feat_id)]
    tiles_covered: Set[Tuple[int, int]] = {(start_row, start_col)}
    pennants = 0
    open_ends = 0
    meeples: List[Tuple[str, str]] = []  # (key, owner)

    while queue:
        r, c, fid = queue.pop(0)
        key = f"{r},{c}"
        t = placed[key]
        fmap = {f["id"]: f for f in get_rotated_features(t["tile_id"], t["rot"])}
        feat = fmap[fid]
        if feat["pennant"]:
            pennants += 1
        mp = t.get("meeple")
        if mp and mp["feature_id"] == fid:
            meeples.append((key, mp["owner"]))

        for edge_dir in feat["edges"]:
            dr, dc = DIRS[edge_dir]
            nr, nc = r + dr, c + dc
            nk = f"{nr},{nc}"
            if nk not in placed:
                open_ends += 1
            else:
                nb = placed[nk]
                opp_dir = (edge_dir + 2) % 4
                nb_feat = _find_feature_on_edge(nb["tile_id"], nb["rot"], opp_dir)
                if nb_feat and nb_feat["type"] == ftype:
                    node = (nr, nc, nb_feat["id"])
                    if node not in visited_nodes:
                        visited_nodes.add(node)
                        tiles_covered.add((nr, nc))
                        queue.append(node)

    return {
        "type": ftype,
        "complete": open_ends == 0,
        "tiles": len(tiles_covered),
        "pennants": pennants,
        "meeples": meeples,
        "nodes": visited_nodes,
    }


def get_claimable_features(
    placed: Dict[str, Dict[str, Any]],
    row: int,
    col: int,
) -> List[str]:
    key = f"{row},{col}"
    t = placed.get(key)
    if not t:
        return []
    claimable: List[str] = []
    for f in get_rotated_features(t["tile_id"], t["rot"]):
        if f["type"] == "monastery":
            claimable.append(f["id"])
        else:
            comp = trace_connected_feature(placed, row, col, f["id"])
            if len(comp["meeples"]) == 0:
                claimable.append(f["id"])
    return claimable
