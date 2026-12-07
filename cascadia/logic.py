import copy
import random
from typing import Any, Dict, List, Optional, Tuple

from .tiles import (
    CASC_COLORS,
    STARTER_CLUSTERS,
    build_tile_deck,
    build_wildlife_bag,
    score_all_players,
    valid_tile_coords,
)


def _draw_wildlife(state: Dict[str, Any]) -> Optional[str]:
    if not state["wildlife_bag"]:
        return None
    return state["wildlife_bag"].pop()


def _refill_market(state: Dict[str, Any]) -> None:
    for i in range(4):
        if state["market"][i]["tile"] is None and state["tile_deck"]:
            state["market"][i]["tile"] = state["tile_deck"].pop()
        if state["market"][i]["wildlife"] is None:
            state["market"][i]["wildlife"] = _draw_wildlife(state)

    # Mandatory 4-of-a-kind overpopulation auto-clear
    for _ in range(5):
        w_list = [m["wildlife"] for m in state["market"] if m["wildlife"] is not None]
        if len(w_list) == 4 and len(set(w_list)) == 1:
            state["wildlife_bag"].extend(w_list)
            random.shuffle(state["wildlife_bag"])
            for i in range(4):
                state["market"][i]["wildlife"] = _draw_wildlife(state)
        else:
            break


def initialize_board(active_colors: Optional[List[str]] = None, difficulty: str = "medium") -> Dict[str, Any]:
    colors = [c for c in (active_colors or ["RED", "BLUE"]) if c in CASC_COLORS]
    if len(colors) < 2:
        colors = ["RED", "BLUE"]

    tile_deck = build_tile_deck()
    wildlife_bag = build_wildlife_bag()

    clusters = list(STARTER_CLUSTERS)
    random.shuffle(clusters)

    players: Dict[str, Any] = {}
    for idx, c in enumerate(colors):
        grid: Dict[str, Any] = {}
        for hx in clusters[idx % len(clusters)]:
            grid[f"{hx['q']},{hx['r']}"] = {
                "habitats": list(hx["habitats"]),
                "allowed": list(hx["allowed"]),
                "keystone": hx["keystone"],
                "rot": hx["rot"],
                "wildlife": None,
            }
        players[c] = {
            "grid": grid,
            "nature_tokens": 0,
        }

    state: Dict[str, Any] = {
        "tile_deck": tile_deck,
        "wildlife_bag": wildlife_bag,
        "market": [{"tile": None, "wildlife": None} for _ in range(4)],
        "players": players,
        "turn_order": list(colors),
        "turns_left": 20 * len(colors),
        "phase": "place_tile",  # "place_tile" | "place_wildlife" | "finished"
        "pending_wildlife": None,
        "overpop_used_this_turn": False,
        "final_scores": None,
        "difficulty": difficulty,
        "winner": None,
    }
    _refill_market(state)
    return state


def _can_place_wildlife(grid: Dict[str, Any], species: str) -> List[str]:
    return [
        k
        for k, t in grid.items()
        if t.get("wildlife") is None and species in t.get("allowed", [])
    ]


def _advance_turn(state: Dict[str, Any], color: str, prefix: str) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    state["pending_wildlife"] = None
    state["overpop_used_this_turn"] = False
    state["turns_left"] -= 1
    _refill_market(state)

    if state["turns_left"] <= 0 or all(m["tile"] is None for m in state["market"]):
        scores = score_all_players(state)
        state["final_scores"] = scores
        max_pts = max(scores[c]["total"] for c in state["turn_order"])
        top = [c for c in state["turn_order"] if scores[c]["total"] == max_pts]
        if len(top) > 1:
            max_tok = max(scores[c]["tokens"] for c in top)
            top = [c for c in top if scores[c]["tokens"] == max_tok]
        state["winner"] = top[0]
        state["phase"] = "finished"
        return state, True, f"{prefix} Ecosystem complete — {state['winner']} wins with {max_pts} pts!", None

    order = state["turn_order"]
    nxt_col = order[(order.index(color) + 1) % len(order)]
    state["phase"] = "place_tile"
    return state, True, prefix, nxt_col


def make_action(
    board_state: Dict[str, Any],
    color: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    state = copy.deepcopy(board_state)
    payload = payload or {}
    if color not in state["players"]:
        return board_state, False, "Player not in this Cascadia match.", None
    if state.get("phase") == "finished":
        return board_state, False, "The Cascadia match has ended.", None

    pb = state["players"][color]
    grid = pb["grid"]

    if action_type == "clear_overpop":
        if state.get("phase") != "place_tile" or state.get("overpop_used_this_turn"):
            return board_state, False, "Cannot clear 3-of-a-kind overpopulation right now.", None
        counts: Dict[str, int] = {}
        for m in state["market"]:
            w = m.get("wildlife")
            if w:
                counts[w] = counts.get(w, 0) + 1
        triples = [w for w, cnt in counts.items() if cnt == 3]
        if not triples:
            return board_state, False, "No 3-of-a-kind wildlife overpopulation in Market.", None
        target_w = triples[0]
        returned = []
        for m in state["market"]:
            if m["wildlife"] == target_w:
                returned.append(m["wildlife"])
                m["wildlife"] = None
        state["wildlife_bag"].extend(returned)
        random.shuffle(state["wildlife_bag"])
        state["overpop_used_this_turn"] = True
        _refill_market(state)
        return state, True, f"{color} cleared 3× {target_w} overpopulation from the Market.", None

    if action_type == "spend_token_wipe":
        if state.get("phase") != "place_tile":
            return board_state, False, "Spend Nature Token during tile drafting phase.", None
        if pb.get("nature_tokens", 0) < 1:
            return board_state, False, "Need at least 1 Nature Token.", None
        pb["nature_tokens"] -= 1
        for m in state["market"]:
            if m["wildlife"]:
                state["wildlife_bag"].append(m["wildlife"])
                m["wildlife"] = None
        random.shuffle(state["wildlife_bag"])
        _refill_market(state)
        return state, True, f"{color} spent 1 Nature Token to refresh all Market wildlife.", None

    if action_type == "place_tile":
        if state.get("phase") != "place_tile":
            return board_state, False, "Place wildlife before drafting another tile.", None

        tile_idx = int(payload.get("tile_idx", payload.get("market_idx", -1)))
        wild_idx = int(payload.get("wildlife_idx", tile_idx))
        use_token = tile_idx != wild_idx

        if not (0 <= tile_idx < 4 and 0 <= wild_idx < 4):
            return board_state, False, "Select a valid Market slot.", None
        if not state["market"][tile_idx]["tile"] or not state["market"][wild_idx]["wildlife"]:
            return board_state, False, "Selected Market slot is empty.", None
        if use_token:
            if pb.get("nature_tokens", 0) < 1:
                return board_state, False, "Spending a Nature Token is required to mix different slots.", None
            pb["nature_tokens"] -= 1

        q = int(payload.get("q", 999))
        r = int(payload.get("r", 999))
        rot = int(payload.get("rot", 0)) % 6

        legal_coords = valid_tile_coords(grid)
        if (q, r) not in legal_coords:
            return board_state, False, "Tile must be placed adjacent to an existing habitat hex.", None

        tile = state["market"][tile_idx]["tile"]
        wild = state["market"][wild_idx]["wildlife"]
        state["market"][tile_idx]["tile"] = None
        state["market"][wild_idx]["wildlife"] = None

        grid[f"{q},{r}"] = {
            "habitats": list(tile["habitats"]),
            "allowed": list(tile["allowed"]),
            "keystone": tile["keystone"],
            "rot": rot,
            "wildlife": None,
        }

        hostable = _can_place_wildlife(grid, wild)
        msg = f"{color} placed {'Keystone ' if tile['keystone'] else ''}{'/'.join(tile['habitats'])} at ({q},{r})"
        if not hostable:
            state["wildlife_bag"].append(wild)
            random.shuffle(state["wildlife_bag"])
            return _advance_turn(state, color, f"{msg}; no spot for {wild}.")

        state["pending_wildlife"] = wild
        state["phase"] = "place_wildlife"
        return state, True, f"{msg} — now place {wild} or discard.", None

    if action_type == "place_wildlife":
        if state.get("phase") != "place_wildlife" or not state.get("pending_wildlife"):
            return board_state, False, "Not placing wildlife.", None
        q = int(payload.get("q", 999))
        r = int(payload.get("r", 999))
        key = f"{q},{r}"
        tile = grid.get(key)
        wild = state["pending_wildlife"]
        if not tile or tile.get("wildlife") is not None or wild not in tile.get("allowed", []):
            return board_state, False, f"Cannot place {wild} on that habitat hex.", None

        tile["wildlife"] = wild
        token_note = ""
        if tile.get("keystone"):
            pb["nature_tokens"] = pb.get("nature_tokens", 0) + 1
            token_note = " (+1 Nature Token!)"
        return _advance_turn(state, color, f"{color} placed {wild} at ({q},{r}){token_note}.")

    if action_type == "skip_wildlife":
        if state.get("phase") != "place_wildlife" or not state.get("pending_wildlife"):
            return board_state, False, "Not placing wildlife.", None
        wild = state["pending_wildlife"]
        state["wildlife_bag"].append(wild)
        random.shuffle(state["wildlife_bag"])
        return _advance_turn(state, color, f"{color} returned {wild} to bag.")

    return board_state, False, f"Unknown Cascadia action: {action_type}", None
