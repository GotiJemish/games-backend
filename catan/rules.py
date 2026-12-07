import math
from typing import Any, Dict, List, Optional, Set, Tuple

RESOURCES = ["wood", "brick", "sheep", "wheat", "ore"]
ALL_PLAYER_COLORS = ["RED", "BLUE", "ORANGE", "WHITE"]
HEX_SIZE = 60.0

HEX_COORDS: List[Tuple[int, int]] = [
    (q, r)
    for r in range(-2, 3)
    for q in range(max(-2, -r - 2), min(2, -r + 2) + 1)
]

PORT_TYPES = ["3:1", "wood", "3:1", "brick", "3:1", "ore", "3:1", "wheat", "sheep"]
PORT_EDGE_INDICES = [0, 3, 6, 10, 13, 17, 20, 23, 27]

PIP_WEIGHTS = {2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 8: 5, 9: 4, 10: 3, 11: 2, 12: 1}


def build_static_topology() -> Dict[str, Any]:
    """Deterministically build the 19-hex, 54-vertex, 72-edge Catan island graph."""
    vertex_map: Dict[Tuple[int, int], int] = {}
    vertices_list: List[Dict[str, Any]] = []
    hex_centers: List[Tuple[float, float]] = []
    hex_corner_keys: List[List[Tuple[int, int]]] = []

    for h_idx, (q, r) in enumerate(HEX_COORDS):
        cx = HEX_SIZE * math.sqrt(3) * (q + r / 2.0)
        cy = HEX_SIZE * 1.5 * r
        hex_centers.append((round(cx, 2), round(cy, 2)))
        corners: List[Tuple[int, int]] = []
        for k in range(6):
            ang = math.radians(60 * k + 30)
            vx = cx + HEX_SIZE * math.cos(ang)
            vy = cy + HEX_SIZE * math.sin(ang)
            key = (int(round(vx)), int(round(vy)))
            corners.append(key)
            if key not in vertex_map:
                vertex_map[key] = -1
        hex_corner_keys.append(corners)

    # Sort vertices deterministically by (y, x)
    sorted_keys = sorted(vertex_map.keys(), key=lambda pt: (pt[1], pt[0]))
    for idx, key in enumerate(sorted_keys):
        vertex_map[key] = idx
        vertices_list.append({
            "id": idx,
            "x": key[0],
            "y": key[1],
            "adj_hexes": [],
            "adj_vertices": [],
            "adj_edges": [],
        })

    edge_map: Dict[Tuple[int, int], int] = {}
    edge_hex_counts: Dict[Tuple[int, int], int] = {}

    for h_idx, corners in enumerate(hex_corner_keys):
        v_ids = [vertex_map[k] for k in corners]
        for k in range(6):
            v1 = v_ids[k]
            v2 = v_ids[(k + 1) % 6]
            if h_idx not in vertices_list[v1]["adj_hexes"]:
                vertices_list[v1]["adj_hexes"].append(h_idx)
            ekey = (min(v1, v2), max(v1, v2))
            edge_hex_counts[ekey] = edge_hex_counts.get(ekey, 0) + 1
            if ekey not in edge_map:
                edge_map[ekey] = -1

    sorted_edges = sorted(edge_map.keys())
    edges_list: List[Dict[str, Any]] = []
    for e_idx, (v1, v2) in enumerate(sorted_edges):
        edge_map[(v1, v2)] = e_idx
        edges_list.append({"id": e_idx, "v1": v1, "v2": v2})
        vertices_list[v1]["adj_vertices"].append(v2)
        vertices_list[v2]["adj_vertices"].append(v1)
        vertices_list[v1]["adj_edges"].append(e_idx)
        vertices_list[v2]["adj_edges"].append(e_idx)

    # Coastal boundary edges (touching exactly 1 hex), ordered clockwise around (0, 0)
    boundary_edges = []
    for e_idx, edge in enumerate(edges_list):
        ekey = (edge["v1"], edge["v2"])
        if edge_hex_counts.get(ekey, 0) == 1:
            v1_obj = vertices_list[edge["v1"]]
            v2_obj = vertices_list[edge["v2"]]
            mx = (v1_obj["x"] + v2_obj["x"]) / 2.0
            my = (v1_obj["y"] + v2_obj["y"]) / 2.0
            ang = math.atan2(my, mx)
            boundary_edges.append((ang, e_idx, edge["v1"], edge["v2"], mx, my))

    boundary_edges.sort(key=lambda item: item[0])
    ports: List[Dict[str, Any]] = []
    for p_idx, b_pos in enumerate(PORT_EDGE_INDICES):
        if b_pos < len(boundary_edges):
            _, e_idx, v1, v2, mx, my = boundary_edges[b_pos]
            # Push port icon outward from center
            dist = math.hypot(mx, my) or 1.0
            px = round(mx * (dist + 36.0) / dist, 1)
            py = round(my * (dist + 36.0) / dist, 1)
            ports.append({
                "id": p_idx,
                "type": PORT_TYPES[p_idx],
                "edge": e_idx,
                "vertices": [v1, v2],
                "x": px,
                "y": py,
            })

    return {
        "hex_centers": hex_centers,
        "vertices": vertices_list,
        "edges": edges_list,
        "ports": ports,
    }


TOPOLOGY = build_static_topology()


def get_player_trade_rate(board_state: Dict[str, Any], color: str, give_res: str) -> int:
    """Return 2, 3, or 4 maritime trade rate for `color` giving `give_res`."""
    settlements = board_state.get("settlements", {})
    rate = 4
    for port in TOPOLOGY["ports"]:
        v1, v2 = port["vertices"]
        owns_port = (
            (settlements.get(str(v1), {}).get("color") == color)
            or (settlements.get(str(v2), {}).get("color") == color)
        )
        if not owns_port:
            continue
        ptype = port["type"]
        if ptype == give_res:
            return 2
        if ptype == "3:1":
            rate = min(rate, 3)
    return rate


def can_place_settlement_setup(board_state: Dict[str, Any], vertex_id: int) -> bool:
    if not (0 <= vertex_id < len(TOPOLOGY["vertices"])):
        return False
    settlements = board_state.get("settlements", {})
    if str(vertex_id) in settlements:
        return False
    for adj_v in TOPOLOGY["vertices"][vertex_id]["adj_vertices"]:
        if str(adj_v) in settlements:
            return False
    return True


def can_build_settlement(board_state: Dict[str, Any], color: str, vertex_id: int) -> bool:
    if not can_place_settlement_setup(board_state, vertex_id):
        return False
    roads = board_state.get("roads", {})
    for e_id in TOPOLOGY["vertices"][vertex_id]["adj_edges"]:
        if roads.get(str(e_id)) == color:
            return True
    return False


def can_build_road(
    board_state: Dict[str, Any],
    color: str,
    edge_id: int,
    must_touch_vertex: Optional[int] = None,
) -> bool:
    if not (0 <= edge_id < len(TOPOLOGY["edges"])):
        return False
    roads = board_state.get("roads", {})
    if str(edge_id) in roads:
        return False

    edge = TOPOLOGY["edges"][edge_id]
    v1, v2 = edge["v1"], edge["v2"]

    if must_touch_vertex is not None:
        return v1 == must_touch_vertex or v2 == must_touch_vertex

    settlements = board_state.get("settlements", {})
    for v in (v1, v2):
        occ = settlements.get(str(v))
        if occ and occ["color"] == color:
            return True
        if occ and occ["color"] != color:
            # Enemy settlement breaks road continuity through vertex v
            continue
        for adj_e in TOPOLOGY["vertices"][v]["adj_edges"]:
            if adj_e != edge_id and roads.get(str(adj_e)) == color:
                return True
    return False


def compute_longest_road_length(board_state: Dict[str, Any], color: str) -> int:
    roads = board_state.get("roads", {})
    settlements = board_state.get("settlements", {})
    player_edges = [int(eid) for eid, c in roads.items() if c == color]
    if not player_edges:
        return 0

    adj_by_v: Dict[int, List[Tuple[int, int]]] = {}
    for eid in player_edges:
        edge = TOPOLOGY["edges"][eid]
        v1, v2 = edge["v1"], edge["v2"]
        adj_by_v.setdefault(v1, []).append((eid, v2))
        adj_by_v.setdefault(v2, []).append((eid, v1))

    def dfs(curr_v: int, used_edges: Set[int]) -> int:
        occ = settlements.get(str(curr_v))
        if used_edges and occ and occ["color"] != color:
            return 0
        best = 0
        for eid, nxt_v in adj_by_v.get(curr_v, []):
            if eid in used_edges:
                continue
            used_edges.add(eid)
            best = max(best, 1 + dfs(nxt_v, used_edges))
            used_edges.remove(eid)
        return best

    max_len = 0
    for start_v in adj_by_v:
        max_len = max(max_len, dfs(start_v, set()))
    return max_len


def update_awards_and_vp(board_state: Dict[str, Any]) -> Optional[str]:
    """Recompute Longest Road, Largest Army, Victory Points, and return winning color if >= 10 VP."""
    players = board_state["players"]
    settlements = board_state.get("settlements", {})

    # Longest Road (>= 5 and strictly beats holder)
    cur_lr_holder = board_state.get("longest_road_holder")
    cur_lr_len = int(board_state.get("longest_road_length", 0))
    road_lengths = {col: compute_longest_road_length(board_state, col) for col in players}

    if cur_lr_holder:
        cur_lr_len = road_lengths.get(cur_lr_holder, 0)
        if cur_lr_len < 5:
            cur_lr_holder = None
            cur_lr_len = 0

    best_col = None
    best_len = 4
    for col, ln in road_lengths.items():
        if ln > best_len:
            best_len = ln
            best_col = col
        elif ln == best_len and col == cur_lr_holder:
            best_col = cur_lr_holder

    if best_col and (cur_lr_holder is None or best_len > cur_lr_len):
        board_state["longest_road_holder"] = best_col
        board_state["longest_road_length"] = best_len
    elif cur_lr_holder:
        board_state["longest_road_length"] = cur_lr_len
    else:
        board_state["longest_road_holder"] = None
        board_state["longest_road_length"] = 0

    # Largest Army (>= 3 knights and strictly beats holder)
    cur_la_holder = board_state.get("largest_army_holder")
    cur_la_count = players[cur_la_holder]["knights"] if cur_la_holder in players else 0
    for col, pdata in players.items():
        k = pdata.get("knights", 0)
        if k >= 3 and (cur_la_holder is None or k > cur_la_count):
            cur_la_holder = col
            cur_la_count = k
    board_state["largest_army_holder"] = cur_la_holder

    # Victory Points
    winner: Optional[str] = None
    for col, pdata in players.items():
        vp = 0
        for s in settlements.values():
            if s["color"] == col:
                vp += 2 if s["type"] == "city" else 1
        if board_state.get("longest_road_holder") == col:
            vp += 2
        if board_state.get("largest_army_holder") == col:
            vp += 2
        vp += pdata.get("dev_cards", []).count("victory_point") + pdata.get("vp_cards_played", 0)
        pdata["vp"] = vp
        if vp >= 10:
            winner = col

    return winner


def get_next_turn_catan(current_color: str, turn_order: List[str]) -> str:
    if not turn_order:
        return current_color
    try:
        idx = turn_order.index(current_color)
        return turn_order[(idx + 1) % len(turn_order)]
    except ValueError:
        return turn_order[0]
