import copy
import random
from typing import Any, Dict, Optional, Tuple

from .tiles import get_claimable_features, get_rotated_features, get_valid_placements, trace_connected_feature


def _score_placement(board_state: Dict[str, Any], bot_color: str, row: int, col: int, rot: int) -> float:
    tile_id = board_state["current_tile"]
    placed = copy.deepcopy(board_state["placed"])
    placed[f"{row},{col}"] = {"tile_id": tile_id, "rot": rot, "meeple": None}
    score = 0.0

    for feat in get_rotated_features(tile_id, rot):
        if feat["type"] in ("city", "road"):
            comp = trace_connected_feature(placed, row, col, feat["id"])
            my_cnt = sum(1 for _, o in comp["meeples"] if o == bot_color)
            enemy_cnt = len(comp["meeples"]) - my_cnt
            mult = 2.0 if feat["type"] == "city" else 1.0
            if comp["complete"]:
                if my_cnt > 0 and my_cnt >= enemy_cnt:
                    score += comp["tiles"] * mult + (2.0 * comp["pennants"] if feat["type"] == "city" else 0.0) + 6.0
                elif enemy_cnt > my_cnt:
                    score -= comp["tiles"] * mult
            else:
                if my_cnt > 0 and enemy_cnt == 0:
                    score += 2.5 * mult

    # Bonus for filling a neighbor around an own monastery
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            mk = f"{row + dr},{col + dc}"
            if mk in placed:
                mp = placed[mk].get("meeple")
                if mp and mp["feature_id"] == "monastery" and mp["owner"] == bot_color:
                    score += 4.5
    return score


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    phase = board_state.get("phase", "place_tile")
    if phase == "finished":
        return None

    if phase == "place_tile":
        tile_id = board_state.get("current_tile")
        if not tile_id:
            return None
        valid = get_valid_placements(board_state["placed"], tile_id)
        if not valid:
            return None
        if difficulty == "easy":
            v = random.choice(valid)
            return ("place_tile", v)

        best_v = max(valid, key=lambda v: _score_placement(board_state, bot_color, v["row"], v["col"], v["rot"]))
        return ("place_tile", best_v)

    if phase == "place_meeple":
        claimable = board_state.get("claimable_features", [])
        left = board_state.get("meeples_left", {}).get(bot_color, 0)
        if not claimable or left <= 0:
            return ("skip_meeple", {})

        if difficulty == "easy":
            if random.random() < 0.65:
                return ("place_meeple", {"feature_id": random.choice(claimable)})
            return ("skip_meeple", {})

        # Prioritize monastery > city > road, keeping 1 emergency meeple when >=1 left only for monastery/city
        if "monastery" in claimable:
            return ("place_meeple", {"feature_id": "monastery"})
        cities = [f for f in claimable if f.startswith("city")]
        if cities and (left >= 2 or difficulty == "medium"):
            return ("place_meeple", {"feature_id": cities[0]})
        if left >= 3:
            return ("place_meeple", {"feature_id": claimable[0]})
        return ("skip_meeple", {})

    return None
