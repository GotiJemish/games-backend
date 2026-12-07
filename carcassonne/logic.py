import copy
from typing import Any, Dict, List, Optional, Set, Tuple

from .tiles import (
    build_deck,
    get_claimable_features,
    get_rotated_features,
    get_valid_placements,
    trace_connected_feature,
)

CARC_COLORS: List[str] = ["RED", "BLUE", "GREEN", "YELLOW", "BLACK"]


def _draw_next_valid_tile(placed: Dict[str, Dict[str, Any]], deck: List[str]) -> Optional[str]:
    while deck:
        cand = deck.pop()
        if get_valid_placements(placed, cand):
            return cand
    return None


def _award_majority(
    scores: Dict[str, int],
    meeples_returned: Dict[str, int],
    meeple_list: List[Tuple[str, str]],
    points: int,
    placed: Dict[str, Dict[str, Any]],
) -> str:
    if not meeple_list:
        return ""
    counts: Dict[str, int] = {}
    for tile_key, owner in meeple_list:
        counts[owner] = counts.get(owner, 0) + 1
        # Return meeple from tile
        if tile_key in placed:
            placed[tile_key]["meeple"] = None
        meeples_returned[owner] = meeples_returned.get(owner, 0) + 1

    max_cnt = max(counts.values())
    winners = [c for c, cnt in counts.items() if cnt == max_cnt]
    for w in winners:
        scores[w] = scores.get(w, 0) + points
    return f" (+{points} pts to {' & '.join(winners)})"


def _score_completed_features(
    state: Dict[str, Any],
    placed_row: int,
    placed_col: int,
) -> List[str]:
    placed = state["placed"]
    scores = state["scores"]
    meeples_left = state["meeples_left"]
    notes: List[str] = []

    key = f"{placed_row},{placed_col}"
    t = placed[key]
    checked_cities: Set[Tuple[int, int, str]] = set()
    checked_roads: Set[Tuple[int, int, str]] = set()

    for feat in get_rotated_features(t["tile_id"], t["rot"]):
        if feat["type"] == "city":
            node = (placed_row, placed_col, feat["id"])
            if node in checked_cities:
                continue
            comp = trace_connected_feature(placed, placed_row, placed_col, feat["id"])
            checked_cities.update(comp["nodes"])
            if comp["complete"] and comp["meeples"]:
                pts = 2 * comp["tiles"] + 2 * comp["pennants"]
                notes.append("City completed" + _award_majority(scores, meeples_left, comp["meeples"], pts, placed))

        elif feat["type"] == "road":
            node = (placed_row, placed_col, feat["id"])
            if node in checked_roads:
                continue
            comp = trace_connected_feature(placed, placed_row, placed_col, feat["id"])
            checked_roads.update(comp["nodes"])
            if comp["complete"] and comp["meeples"]:
                pts = comp["tiles"]
                notes.append("Road completed" + _award_majority(scores, meeples_left, comp["meeples"], pts, placed))

    # Check monasteries on this tile and all 8 surrounding tiles
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            mr, mc = placed_row + dr, placed_col + dc
            mk = f"{mr},{mc}"
            if mk not in placed:
                continue
            mt = placed[mk]
            mp = mt.get("meeple")
            if not mp or mp["feature_id"] != "monastery":
                continue
            surrounding = sum(
                1 for r2 in (-1, 0, 1) for c2 in (-1, 0, 1) if f"{mr + r2},{mc + c2}" in placed
            )
            if surrounding == 9:
                owner = mp["owner"]
                mt["meeple"] = None
                meeples_left[owner] = meeples_left.get(owner, 0) + 1
                scores[owner] = scores.get(owner, 0) + 9
                notes.append(f"Monastery completed (+9 pts to {owner})")

    return notes


def _score_endgame(state: Dict[str, Any]) -> List[str]:
    placed = state["placed"]
    scores = state["scores"]
    meeples_left = state["meeples_left"]
    notes: List[str] = []

    visited_cities: Set[Tuple[int, int, str]] = set()
    visited_roads: Set[Tuple[int, int, str]] = set()

    for key, t in list(placed.items()):
        mp = t.get("meeple")
        if not mp:
            continue
        r, c = [int(x) for x in key.split(",")]
        fid = mp["feature_id"]

        if fid == "monastery":
            surrounding = sum(
                1 for dr in (-1, 0, 1) for dc in (-1, 0, 1) if f"{r + dr},{c + dc}" in placed
            )
            owner = mp["owner"]
            t["meeple"] = None
            meeples_left[owner] = meeples_left.get(owner, 0) + 1
            scores[owner] = scores.get(owner, 0) + surrounding
            notes.append(f"Incomplete Monastery (+{surrounding} pts to {owner})")
            continue

        fmap = {f["id"]: f for f in get_rotated_features(t["tile_id"], t["rot"])}
        feat = fmap.get(fid)
        if not feat:
            continue

        node = (r, c, fid)
        if feat["type"] == "city":
            if node in visited_cities:
                continue
            comp = trace_connected_feature(placed, r, c, fid)
            visited_cities.update(comp["nodes"])
            if comp["meeples"]:
                pts = comp["tiles"] + comp["pennants"]
                notes.append("Incomplete City" + _award_majority(scores, meeples_left, comp["meeples"], pts, placed))
        elif feat["type"] == "road":
            if node in visited_roads:
                continue
            comp = trace_connected_feature(placed, r, c, fid)
            visited_roads.update(comp["nodes"])
            if comp["meeples"]:
                pts = comp["tiles"]
                notes.append("Incomplete Road" + _award_majority(scores, meeples_left, comp["meeples"], pts, placed))

    return notes


def initialize_board(active_colors: Optional[List[str]] = None, difficulty: str = "medium") -> Dict[str, Any]:
    colors = [c for c in (active_colors or ["RED", "BLUE"]) if c in CARC_COLORS]
    if len(colors) < 2:
        colors = ["RED", "BLUE"]

    placed = {
        "0,0": {"tile_id": "D", "rot": 0, "meeple": None}
    }
    deck = build_deck()
    first_tile = _draw_next_valid_tile(placed, deck)

    return {
        "placed": placed,
        "deck": deck,
        "current_tile": first_tile,
        "phase": "place_tile",  # "place_tile" | "place_meeple" | "finished"
        "last_placed": None,
        "claimable_features": [],
        "turn_order": list(colors),
        "scores": {c: 0 for c in colors},
        "meeples_left": {c: 7 for c in colors},
        "difficulty": difficulty,
        "winner": None,
    }


def make_action(
    board_state: Dict[str, Any],
    color: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    state = copy.deepcopy(board_state)
    payload = payload or {}
    if color not in state["turn_order"]:
        return board_state, False, "Player not in this Carcassonne match.", None
    if state.get("phase") == "finished":
        return board_state, False, "Match is already finished.", None

    def finish_turn(prefix: str) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
        lr, lc = state["last_placed"]
        notes = _score_completed_features(state, lr, lc)
        state["last_placed"] = None
        state["claimable_features"] = []

        nxt_tile = _draw_next_valid_tile(state["placed"], state["deck"])
        if nxt_tile is None:
            end_notes = _score_endgame(state)
            notes.extend(end_notes)
            state["current_tile"] = None
            state["phase"] = "finished"
            max_score = max(state["scores"].values())
            winners = [c for c, sc in state["scores"].items() if sc == max_score]
            state["winner"] = winners[0]
            note_str = f" {' '.join(notes)}" if notes else ""
            return state, True, f"{prefix}{note_str} Final tile scored — {state['winner']} wins with {max_score} pts!", None

        order = state["turn_order"]
        next_col = order[(order.index(color) + 1) % len(order)]
        state["current_tile"] = nxt_tile
        state["phase"] = "place_tile"
        note_str = f" {' | '.join(notes)}" if notes else ""
        return state, True, f"{prefix}{note_str}", next_col

    if action_type == "place_tile":
        if state.get("phase") != "place_tile" or not state.get("current_tile"):
            return board_state, False, "Not in tile placement phase.", None
        row = int(payload.get("row", 999))
        col = int(payload.get("col", 999))
        rot = int(payload.get("rot", 0)) % 4
        tile_id = state["current_tile"]

        valid = get_valid_placements(state["placed"], tile_id)
        if not any(v["row"] == row and v["col"] == col and v["rot"] == rot for v in valid):
            return board_state, False, "Tile edges do not match adjacent terrain.", None

        state["placed"][f"{row},{col}"] = {"tile_id": tile_id, "rot": rot, "meeple": None}
        state["last_placed"] = [row, col]
        state["current_tile"] = None

        claimable = get_claimable_features(state["placed"], row, col) if state["meeples_left"][color] > 0 else []
        if not claimable:
            # Automatically score & advance turn when no meeples left or no unclaimed feature
            return finish_turn(f"{color} placed tile {tile_id} at ({row}, {col}).")

        state["claimable_features"] = claimable
        state["phase"] = "place_meeple"
        return state, True, f"{color} placed tile {tile_id} at ({row}, {col}). Place a meeple or skip.", None

    if action_type == "place_meeple":
        if state.get("phase") != "place_meeple" or not state.get("last_placed"):
            return board_state, False, "Not in meeple placement phase.", None
        fid = str(payload.get("feature_id", ""))
        if fid not in state.get("claimable_features", []):
            return board_state, False, "Selected feature cannot be claimed.", None
        if state["meeples_left"][color] <= 0:
            return board_state, False, "No meeples remaining in supply.", None

        lr, lc = state["last_placed"]
        state["placed"][f"{lr},{lc}"]["meeple"] = {"owner": color, "feature_id": fid}
        state["meeples_left"][color] -= 1
        return finish_turn(f"{color} placed a meeple on {fid}.")

    if action_type == "skip_meeple":
        if state.get("phase") != "place_meeple" or not state.get("last_placed"):
            return board_state, False, "Not in meeple placement phase.", None
        return finish_turn(f"{color} skipped placing a meeple.")

    return board_state, False, f"Unknown Carcassonne action: {action_type}", None
