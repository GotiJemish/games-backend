import copy
import random
from typing import Any, Dict, List, Optional, Tuple

from .board_data import (
    KNOWN_WORDS,
    LETTER_POINTS,
    SCRABBLE_COLORS,
    build_tile_bag,
    evaluate_move,
)


def _draw_tiles(bag: List[str], count: int) -> List[str]:
    drawn: List[str] = []
    while bag and len(drawn) < count:
        drawn.append(bag.pop())
    return drawn


def _rack_points(rack: List[str]) -> int:
    return sum(LETTER_POINTS.get(ch, 0) for ch in rack)


def _finish_game(state: Dict[str, Any], finisher: Optional[str], logs: List[str]) -> None:
    bonus = 0
    for c in state["turn_order"]:
        rp = _rack_points(state["racks"][c])
        if c != finisher:
            state["scores"][c] -= rp
            bonus += rp
    if finisher is not None:
        state["scores"][finisher] += bonus

    top_pts = max(state["scores"][c] for c in state["turn_order"])
    winners = [c for c in state["turn_order"] if state["scores"][c] == top_pts]
    state["winner"] = winners[0]
    state["phase"] = "finished"
    logs.append(f"Match complete! {state['winner']} wins with {top_pts} pts!")


def initialize_board(
    active_colors: Optional[List[str]] = None,
    difficulty: str = "medium",
    strict_dict: bool = False,
) -> Dict[str, Any]:
    colors = [c for c in (active_colors or ["RED", "BLUE"]) if c in SCRABBLE_COLORS]
    if len(colors) < 2:
        colors = ["RED", "BLUE"]

    bag = build_tile_bag()
    racks = {c: _draw_tiles(bag, 7) for c in colors}

    return {
        "grid": [[None for _ in range(15)] for _ in range(15)],
        "bag": bag,
        "racks": racks,
        "scores": {c: 0 for c in colors},
        "turn_order": list(colors),
        "consecutive_passes": 0,
        "strict_dict": strict_dict,
        "last_words": [],
        "last_play_coords": [],
        "phase": "playing",  # "playing" | "finished"
        "log": [f"Scrabble match started ({', '.join(colors)}). Place the first word across the Center Star!"],
        "difficulty": difficulty,
        "winner": None,
    }


def _next_color(order: List[str], current: str) -> str:
    return order[(order.index(current) + 1) % len(order)]


def make_action(
    board_state: Dict[str, Any],
    color: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    state = copy.deepcopy(board_state)
    payload = payload or {}
    logs = list(state.get("log", []))

    if state.get("phase") == "finished":
        return board_state, False, "Scrabble match has ended.", None
    if color not in state["racks"]:
        return board_state, False, "Player not in this Scrabble match.", None

    rack: List[str] = state["racks"][color]

    if action_type == "pass":
        state["consecutive_passes"] = state.get("consecutive_passes", 0) + 1
        msg = f"{color} passed turn."
        logs.append(msg)
        if state["consecutive_passes"] >= 2 * len(state["turn_order"]):
            _finish_game(state, None, logs)
            state["log"] = logs[-25:]
            return state, True, logs[-1], None
        state["log"] = logs[-25:]
        return state, True, msg, _next_color(state["turn_order"], color)

    if action_type == "swap":
        raw_indices = payload.get("rack_indices", [])
        if not isinstance(raw_indices, list) or not raw_indices:
            return board_state, False, "Select at least 1 rack tile to swap.", None
        indices = sorted({int(i) for i in raw_indices}, reverse=True)
        if any(i < 0 or i >= len(rack) for i in indices):
            return board_state, False, "Invalid rack tile index.", None
        if len(state["bag"]) < len(indices):
            return board_state, False, "Not enough tiles left in the bag to swap.", None

        returned = [rack.pop(i) for i in indices]
        rack.extend(_draw_tiles(state["bag"], len(returned)))
        state["bag"].extend(returned)
        random.shuffle(state["bag"])
        state["consecutive_passes"] = state.get("consecutive_passes", 0) + 1
        msg = f"{color} swapped {len(returned)} tile(s)."
        logs.append(msg)
        if state["consecutive_passes"] >= 2 * len(state["turn_order"]):
            _finish_game(state, None, logs)
            state["log"] = logs[-25:]
            return state, True, logs[-1], None
        state["log"] = logs[-25:]
        return state, True, msg, _next_color(state["turn_order"], color)

    if action_type == "play":
        raw_placements = payload.get("placements", [])
        if not isinstance(raw_placements, list) or not raw_placements:
            return board_state, False, "Place tiles on the board before submitting.", None

        used_indices: List[int] = []
        resolved: List[Dict[str, Any]] = []
        for item in raw_placements:
            ridx = int(item.get("rack_idx", -1))
            if ridx < 0 or ridx >= len(rack) or ridx in used_indices:
                return board_state, False, "Invalid rack tile selection.", None
            used_indices.append(ridx)
            resolved.append({
                "r": int(item["r"]),
                "c": int(item["c"]),
                "tile": rack[ridx],
                "as_letter": item.get("as_letter"),
            })

        ok, msg_err, pts, words = evaluate_move(state["grid"], resolved)
        if not ok:
            return board_state, False, msg_err, None

        if state.get("strict_dict"):
            unknown = [w for w in words if w not in KNOWN_WORDS]
            if unknown:
                return board_state, False, f"Word(s) not in dictionary: {', '.join(unknown)}", None

        # Commit tiles to board
        play_coords: List[List[int]] = []
        for p in resolved:
            r, c = p["r"], p["c"]
            ch = p["tile"]
            as_l = str(p.get("as_letter") or ch).upper()
            state["grid"][r][c] = {
                "letter": as_l if ch == "?" else ch,
                "points": 0 if ch == "?" else LETTER_POINTS.get(ch, 0),
                "is_blank": ch == "?",
                "owner": color,
            }
            play_coords.append([r, c])

        for ridx in sorted(used_indices, reverse=True):
            rack.pop(ridx)
        rack.extend(_draw_tiles(state["bag"], 7 - len(rack)))

        state["scores"][color] += pts
        state["consecutive_passes"] = 0
        state["last_words"] = words
        state["last_play_coords"] = play_coords

        bingo_note = " (BINGO +50!)" if len(resolved) == 7 else ""
        msg = f"{color} played {', '.join(words)} for +{pts} pts{bingo_note}!"
        logs.append(msg)

        if not rack and not state["bag"]:
            _finish_game(state, color, logs)
            state["log"] = logs[-25:]
            return state, True, logs[-1], None

        state["log"] = logs[-25:]
        return state, True, msg, _next_color(state["turn_order"], color)

    return board_state, False, f"Unknown Scrabble action: {action_type}", None
