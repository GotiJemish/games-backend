import copy
import random
from typing import Any, Dict, Optional, Tuple

from .logic import _can_place_wildlife
from .tiles import HEX_DIRS, edge_habitat, parse_coord, score_all_players, valid_tile_coords


def _quick_score_grid(board_state: Dict[str, Any], bot_color: str, sim_grid: Dict[str, Any]) -> float:
    sim_state = copy.deepcopy(board_state)
    sim_state["players"][bot_color]["grid"] = sim_grid
    scores = score_all_players(sim_state)
    sc = scores[bot_color]
    return sc["total"] * 1.0 + sc["majority_bonus"] * 0.4


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    phase = board_state.get("phase", "place_tile")
    if phase == "finished":
        return None

    pb = board_state["players"][bot_color]
    grid = pb["grid"]

    if phase == "place_wildlife":
        wild = board_state.get("pending_wildlife")
        if not wild:
            return ("skip_wildlife", {})
        hostable = _can_place_wildlife(grid, wild)
        if not hostable:
            return ("skip_wildlife", {})

        if difficulty == "easy":
            q, r = parse_coord(random.choice(hostable))
            return ("place_wildlife", {"q": q, "r": r})

        best_k = hostable[0]
        best_val = -1e9
        for k in hostable:
            sim_g = copy.deepcopy(grid)
            sim_g[k]["wildlife"] = wild
            val = _quick_score_grid(board_state, bot_color, sim_g) + (2.5 if sim_g[k]["keystone"] else 0.0)
            if val > best_val:
                best_val = val
                best_k = k
        q, r = parse_coord(best_k)
        return ("place_wildlife", {"q": q, "r": r})

    # Place tile from market
    coords = valid_tile_coords(grid)
    avail = [i for i in range(4) if board_state["market"][i]["tile"] and board_state["market"][i]["wildlife"]]
    if not coords or not avail:
        return None

    if difficulty == "easy":
        idx = random.choice(avail)
        q, r = random.choice(coords)
        rot = random.randint(0, 5)
        return ("place_tile", {"market_idx": idx, "q": q, "r": r, "rot": rot})

    best_cmd = {"market_idx": avail[0], "q": coords[0][0], "r": coords[0][1], "rot": 0}
    best_sc = -1e9

    # Candidate pairs (limit sample slightly on hard/medium for snappy response)
    coord_sample = coords[:10] if len(coords) > 10 else coords
    for idx in avail:
        tile = board_state["market"][idx]["tile"]
        wild = board_state["market"][idx]["wildlife"]
        for q, r in coord_sample:
            for rot in (0, 2, 4) if tile["habitats"][0] != tile["habitats"][1] and difficulty == "medium" else (range(6) if tile["habitats"][0] != tile["habitats"][1] else [0]):
                sim_g = copy.deepcopy(grid)
                k = f"{q},{r}"
                sim_g[k] = {
                    "habitats": list(tile["habitats"]),
                    "allowed": list(tile["allowed"]),
                    "keystone": tile["keystone"],
                    "rot": rot,
                    "wildlife": None,
                }
                # Check edge match heuristic + hostable check
                matches = 0
                for e_idx, (dq, dr) in enumerate(HEX_DIRS):
                    nk = f"{q + dq},{r + dr}"
                    if nk in grid:
                        if edge_habitat(sim_g[k], e_idx) == edge_habitat(grid[nk], (e_idx + 3) % 6):
                            matches += 1
                host_bonus = 2.2 if _can_place_wildlife(sim_g, wild) else -1.5
                val = matches * 1.4 + host_bonus + (1.2 if tile["keystone"] else 0.0)
                if difficulty == "hard":
                    val += _quick_score_grid(board_state, bot_color, sim_g) * 0.35
                if val > best_sc:
                    best_sc = val
                    best_cmd = {"market_idx": idx, "q": q, "r": r, "rot": rot}

    return ("place_tile", best_cmd)
