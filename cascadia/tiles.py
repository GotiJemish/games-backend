from collections import deque
import itertools
import random
from typing import Any, Dict, List, Optional, Set, Tuple

CASC_COLORS: List[str] = ["RED", "BLUE", "GREEN", "YELLOW"]

HABITATS: List[str] = ["MOUNTAIN", "FOREST", "PRAIRIE", "WETLAND", "RIVER"]
WILDLIFE: List[str] = ["BEAR", "ELK", "SALMON", "HAWK", "FOX"]

# Pointy-top hex neighbor directions: [NNE, E, SSE, SSW, W, NNW]
HEX_DIRS: List[Tuple[int, int]] = [
    (1, -1),
    (1, 0),
    (0, 1),
    (-1, 1),
    (-1, 0),
    (0, -1),
]

STARTER_CLUSTERS: List[List[Dict[str, Any]]] = [
    [
        {"q": 0, "r": 0, "habitats": ["MOUNTAIN", "MOUNTAIN"], "allowed": ["BEAR"], "keystone": True, "rot": 0},
        {"q": 0, "r": 1, "habitats": ["FOREST", "PRAIRIE"], "allowed": ["ELK", "HAWK"], "keystone": False, "rot": 0},
        {"q": -1, "r": 1, "habitats": ["RIVER", "WETLAND"], "allowed": ["SALMON", "FOX", "BEAR"], "keystone": False, "rot": 0},
    ],
    [
        {"q": 0, "r": 0, "habitats": ["FOREST", "FOREST"], "allowed": ["ELK"], "keystone": True, "rot": 0},
        {"q": 0, "r": 1, "habitats": ["RIVER", "MOUNTAIN"], "allowed": ["SALMON", "BEAR"], "keystone": False, "rot": 0},
        {"q": -1, "r": 1, "habitats": ["PRAIRIE", "WETLAND"], "allowed": ["FOX", "HAWK", "ELK"], "keystone": False, "rot": 0},
    ],
    [
        {"q": 0, "r": 0, "habitats": ["PRAIRIE", "PRAIRIE"], "allowed": ["FOX"], "keystone": True, "rot": 0},
        {"q": 0, "r": 1, "habitats": ["WETLAND", "FOREST"], "allowed": ["HAWK", "ELK"], "keystone": False, "rot": 0},
        {"q": -1, "r": 1, "habitats": ["MOUNTAIN", "RIVER"], "allowed": ["BEAR", "SALMON", "FOX"], "keystone": False, "rot": 0},
    ],
    [
        {"q": 0, "r": 0, "habitats": ["WETLAND", "WETLAND"], "allowed": ["HAWK"], "keystone": True, "rot": 0},
        {"q": 0, "r": 1, "habitats": ["PRAIRIE", "RIVER"], "allowed": ["FOX", "SALMON"], "keystone": False, "rot": 0},
        {"q": -1, "r": 1, "habitats": ["FOREST", "MOUNTAIN"], "allowed": ["ELK", "BEAR", "HAWK"], "keystone": False, "rot": 0},
    ],
    [
        {"q": 0, "r": 0, "habitats": ["RIVER", "RIVER"], "allowed": ["SALMON"], "keystone": True, "rot": 0},
        {"q": 0, "r": 1, "habitats": ["MOUNTAIN", "FOREST"], "allowed": ["BEAR", "ELK"], "keystone": False, "rot": 0},
        {"q": -1, "r": 1, "habitats": ["WETLAND", "PRAIRIE"], "allowed": ["HAWK", "FOX", "SALMON"], "keystone": False, "rot": 0},
    ],
]


def build_tile_deck() -> List[Dict[str, Any]]:
    """Build 85 habitat tiles (25 pure keystones + 60 split-habitat tiles)."""
    deck: List[Dict[str, Any]] = []
    # 25 single-habitat keystones (5 of each habitat, each hosting its native animal)
    for h_idx, h in enumerate(HABITATS):
        native = WILDLIFE[h_idx]
        for k in range(5):
            alt = WILDLIFE[(h_idx + k) % 5]
            deck.append({
                "habitats": [h, h],
                "allowed": sorted({native, alt}) if k % 2 == 1 else [native],
                "keystone": True,
            })

    # 60 split-habitat tiles: 10 habitat pairs x 6 tiles each
    pairs = list(itertools.combinations(HABITATS, 2))
    for p_idx, (h1, h2) in enumerate(pairs):
        for k in range(6):
            w_cnt = 2 if k < 4 else 3
            start = (p_idx + k) % 5
            allowed = [WILDLIFE[(start + j) % 5] for j in range(w_cnt)]
            deck.append({
                "habitats": [h1, h2],
                "allowed": allowed,
                "keystone": False,
            })

    random.shuffle(deck)
    return deck


def build_wildlife_bag() -> List[str]:
    bag: List[str] = []
    for w in WILDLIFE:
        bag.extend([w] * 20)
    random.shuffle(bag)
    return bag


def edge_habitat(tile: Dict[str, Any], edge_idx: int) -> str:
    rot = tile.get("rot", 0) % 6
    rel = (edge_idx - rot) % 6
    # Edges 0,1,2 belong to habitats[0]; edges 3,4,5 belong to habitats[1]
    return tile["habitats"][0] if rel < 3 else tile["habitats"][1]


def parse_coord(key: str) -> Tuple[int, int]:
    q_s, r_s = key.split(",")
    return int(q_s), int(r_s)


def valid_tile_coords(grid: Dict[str, Any]) -> List[Tuple[int, int]]:
    out: Set[Tuple[int, int]] = set()
    for key in grid:
        q, r = parse_coord(key)
        for dq, dr in HEX_DIRS:
            nk = f"{q + dq},{r + dr}"
            if nk not in grid:
                out.add((q + dq, r + dr))
    return sorted(out)


def largest_corridor(grid: Dict[str, Any], habitat: str) -> int:
    visited: Set[Tuple[str, int]] = set()
    best = 0
    for key, tile in grid.items():
        q, r = parse_coord(key)
        for side_idx in (0, 1):
            if tile["habitats"][side_idx] != habitat:
                continue
            if (key, side_idx) in visited:
                continue
            # BFS across matching habitat edges
            q_bfs: deque[Tuple[str, int]] = deque([(key, side_idx)])
            visited.add((key, side_idx))
            tiles_in_corr: Set[str] = {key}
            while q_bfs:
                ck, c_side = q_bfs.popleft()
                cq, cr = parse_coord(ck)
                ct = grid[ck]
                # Check adjacent edges belonging to c_side (or whole tile if both sides match)
                rot = ct.get("rot", 0) % 6
                edge_indices = (
                    range(6)
                    if ct["habitats"][0] == ct["habitats"][1]
                    else ([(rot + j) % 6 for j in range(3)] if c_side == 0 else [(rot + j) % 6 for j in range(3, 6)])
                )
                for e_idx in edge_indices:
                    dq, dr = HEX_DIRS[e_idx]
                    nk = f"{cq + dq},{cr + dr}"
                    if nk not in grid:
                        continue
                    nt = grid[nk]
                    opp_edge = (e_idx + 3) % 6
                    opp_h = edge_habitat(nt, opp_edge)
                    if opp_h == habitat:
                        n_rot = nt.get("rot", 0) % 6
                        n_rel = (opp_edge - n_rot) % 6
                        n_side = 0 if nt["habitats"][0] == nt["habitats"][1] or n_rel < 3 else 1
                        if (nk, n_side) not in visited:
                            visited.add((nk, n_side))
                            tiles_in_corr.add(nk)
                            q_bfs.append((nk, n_side))
            if len(tiles_in_corr) > best:
                best = len(tiles_in_corr)
    return best


def _wildlife_groups(grid: Dict[str, Any], species: str) -> List[List[str]]:
    coords = {k for k, t in grid.items() if t.get("wildlife") == species}
    visited: Set[str] = set()
    groups: List[List[str]] = []
    for k in coords:
        if k in visited:
            continue
        grp: List[str] = []
        q_bfs: deque[str] = deque([k])
        visited.add(k)
        while q_bfs:
            cur = q_bfs.popleft()
            grp.append(cur)
            cq, cr = parse_coord(cur)
            for dq, dr in HEX_DIRS:
                nk = f"{cq + dq},{cr + dr}"
                if nk in coords and nk not in visited:
                    visited.add(nk)
                    q_bfs.append(nk)
        groups.append(grp)
    return groups


def score_wildlife_breakdown(grid: Dict[str, Any]) -> Dict[str, int]:
    # Bear: pairs of size exactly 2 -> [0, 4, 11, 19, 27]
    bear_pairs = sum(1 for g in _wildlife_groups(grid, "BEAR") if len(g) == 2)
    bear_table = [0, 4, 11, 19, 27]
    bear_pts = bear_table[min(4, bear_pairs)]

    # Elk: contiguous groups -> size 1=2, 2=5, 3=9, 4+=13 each
    elk_table = {1: 2, 2: 5, 3: 9}
    elk_pts = sum(elk_table.get(len(g), 13) for g in _wildlife_groups(grid, "ELK"))

    # Salmon: runs where every tile has <=2 adjacent Salmon -> 1=2, 2=5, 3=8, 4=12, 5+=16
    salmon_pts = 0
    salmon_table = {1: 2, 2: 5, 3: 8, 4: 12}
    for grp in _wildlife_groups(grid, "SALMON"):
        gset = set(grp)
        valid_run = True
        for k in grp:
            cq, cr = parse_coord(k)
            adj_same = sum(1 for dq, dr in HEX_DIRS if f"{cq + dq},{cr + dr}" in gset)
            if adj_same > 2:
                valid_run = False
                break
        if valid_run:
            salmon_pts += salmon_table.get(len(grp), 16)

    # Hawk: isolated Hawks (group size == 1) -> [0, 2, 5, 8, 11, 14, 18, 22, 26]
    solo_hawks = sum(1 for g in _wildlife_groups(grid, "HAWK") if len(g) == 1)
    hawk_table = [0, 2, 5, 8, 11, 14, 18, 22, 26]
    hawk_pts = hawk_table[min(8, solo_hawks)]

    # Fox: +1 pt per unique adjacent OTHER wildlife species (or any adjacent wildlife species)
    fox_pts = 0
    for k, t in grid.items():
        if t.get("wildlife") == "FOX":
            cq, cr = parse_coord(k)
            adj_species = set()
            for dq, dr in HEX_DIRS:
                nt = grid.get(f"{cq + dq},{cr + dr}")
                if nt and nt.get("wildlife") and nt["wildlife"] != "FOX":
                    adj_species.add(nt["wildlife"])
            fox_pts += len(adj_species)

    return {
        "BEAR": bear_pts,
        "ELK": elk_pts,
        "SALMON": salmon_pts,
        "HAWK": hawk_pts,
        "FOX": fox_pts,
    }


def score_all_players(state: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    colors = state["turn_order"]
    n_players = len(colors)
    res: Dict[str, Dict[str, Any]] = {}
    corridors: Dict[str, Dict[str, int]] = {}

    for c in colors:
        pb = state["players"][c]
        grid = pb["grid"]
        w_break = score_wildlife_breakdown(grid)
        h_lens = {h: largest_corridor(grid, h) for h in HABITATS}
        corridors[c] = h_lens
        res[c] = {
            "wildlife": sum(w_break.values()),
            "wildlife_breakdown": w_break,
            "habitats": sum(h_lens.values()),
            "habitat_lengths": h_lens,
            "majority_bonus": 0,
            "tokens": pb.get("nature_tokens", 0),
            "total": 0,
        }

    # Habitat majority bonuses
    for h in HABITATS:
        vals = sorted([(corridors[c][h], c) for c in colors], reverse=True)
        top_val = vals[0][0]
        if top_val == 0:
            continue
        firsts = [c for v, c in vals if v == top_val]
        if n_players == 2:
            bonus = 2 if len(firsts) == 1 else 1
            for fc in firsts:
                res[fc]["majority_bonus"] += bonus
        else:
            if len(firsts) >= 2:
                bonus = 2 if len(firsts) == 2 else 1
                for fc in firsts:
                    res[fc]["majority_bonus"] += bonus
            else:
                res[firsts[0]]["majority_bonus"] += 3
                rem = [(v, c) for v, c in vals if v < top_val and v > 0]
                if rem:
                    sec_val = rem[0][0]
                    seconds = [c for v, c in rem if v == sec_val]
                    if len(seconds) == 1:
                        res[seconds[0]]["majority_bonus"] += 1

    for c in colors:
        r = res[c]
        r["total"] = r["wildlife"] + r["habitats"] + r["majority_bonus"] + r["tokens"]

    return res
