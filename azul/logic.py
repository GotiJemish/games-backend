import copy
import random
from typing import Any, Dict, List, Optional, Tuple

AZUL_COLORS: List[str] = ["RED", "BLUE", "GREEN", "YELLOW"]
TILE_TYPES: List[str] = ["BLUE", "YELLOW", "RED", "BLACK", "TEAL"]
FLOOR_PENALTIES: List[int] = [-1, -1, -2, -2, -2, -3, -3]

WALL_PATTERN: List[List[str]] = [
    ["BLUE", "YELLOW", "RED", "BLACK", "TEAL"],
    ["TEAL", "BLUE", "YELLOW", "RED", "BLACK"],
    ["BLACK", "TEAL", "BLUE", "YELLOW", "RED"],
    ["RED", "BLACK", "TEAL", "BLUE", "YELLOW"],
    ["YELLOW", "RED", "BLACK", "TEAL", "BLUE"],
]


def wall_col_for(row: int, tile_color: str) -> int:
    return WALL_PATTERN[row].index(tile_color)


def _draw_from_bag(state: Dict[str, Any], count: int) -> List[str]:
    drawn: List[str] = []
    for _ in range(count):
        if not state["bag"] and state["discard"]:
            state["bag"] = list(state["discard"])
            state["discard"] = []
            random.shuffle(state["bag"])
        if not state["bag"]:
            break
        drawn.append(state["bag"].pop())
    return drawn


def _refill_factories(state: Dict[str, Any]) -> None:
    n_fac = len(state["factories"])
    for i in range(n_fac):
        state["factories"][i] = _draw_from_bag(state, 4)
    state["center"] = ["FIRST"]


def initialize_board(active_colors: Optional[List[str]] = None, difficulty: str = "medium") -> Dict[str, Any]:
    colors = [c for c in (active_colors or ["RED", "BLUE"]) if c in AZUL_COLORS]
    if len(colors) < 2:
        colors = ["RED", "BLUE"]

    bag: List[str] = []
    for t in TILE_TYPES:
        bag.extend([t] * 20)
    random.shuffle(bag)

    n_fac = 2 * len(colors) + 1
    players: Dict[str, Any] = {}
    for c in colors:
        players[c] = {
            "score": 0,
            "pattern_lines": [{"color": None, "count": 0} for _ in range(5)],
            "wall": [[False] * 5 for _ in range(5)],
            "floor": [],
        }

    state: Dict[str, Any] = {
        "bag": bag,
        "discard": [],
        "factories": [[] for _ in range(n_fac)],
        "center": ["FIRST"],
        "players": players,
        "turn_order": list(colors),
        "first_player_next": colors[0],
        "round_num": 1,
        "phase": "draft",  # "draft" | "finished"
        "difficulty": difficulty,
        "winner": None,
    }
    _refill_factories(state)
    return state


def can_place_on_row(player_board: Dict[str, Any], row: int, tile_color: str) -> bool:
    if row == -1:
        return True
    if not (0 <= row < 5):
        return False
    col = wall_col_for(row, tile_color)
    if player_board["wall"][row][col]:
        return False
    line = player_board["pattern_lines"][row]
    if line["count"] >= row + 1:
        return False
    if line["color"] is not None and line["color"] != tile_color:
        return False
    return True


def score_wall_placement(wall: List[List[bool]], row: int, col: int) -> int:
    # Horizontal line count
    h = 1
    c = col - 1
    while c >= 0 and wall[row][c]:
        h += 1
        c -= 1
    c = col + 1
    while c < 5 and wall[row][c]:
        h += 1
        c += 1

    # Vertical line count
    v = 1
    r = row - 1
    while r >= 0 and wall[r][col]:
        v += 1
        r -= 1
    r = row + 1
    while r < 5 and wall[r][col]:
        v += 1
        r += 1

    if h > 1 and v > 1:
        return h + v
    if h > 1:
        return h
    if v > 1:
        return v
    return 1


def _resolve_round(state: Dict[str, Any]) -> Tuple[bool, str]:
    """Score completed Pattern Lines -> Wall, subtract Floor penalties, check row-of-5 end."""
    notes: List[str] = []
    game_over = False

    for c in state["turn_order"]:
        pb = state["players"][c]
        round_delta = 0

        # Wall tiling from completed Pattern Lines
        for r in range(5):
            line = pb["pattern_lines"][r]
            if line["color"] is not None and line["count"] == r + 1:
                tcol = line["color"]
                wcol = wall_col_for(r, tcol)
                pb["wall"][r][wcol] = True
                round_delta += score_wall_placement(pb["wall"], r, wcol)
                # Return remaining r tiles to discard lid
                state["discard"].extend([tcol] * r)
                pb["pattern_lines"][r] = {"color": None, "count": 0}

        # Floor penalties
        penalty = 0
        for idx, ft in enumerate(pb["floor"][:len(FLOOR_PENALTIES)]):
            penalty += -FLOOR_PENALTIES[idx]
        for ft in pb["floor"]:
            if ft != "FIRST":
                state["discard"].append(ft)
        pb["floor"] = []

        pb["score"] = max(0, pb["score"] + round_delta - penalty)
        notes.append(f"{c}: {round_delta:+d}/-{penalty}={pb['score']}")

        if any(all(row_vals) for row_vals in pb["wall"]):
            game_over = True

    if game_over:
        row_counts: Dict[str, int] = {}
        for c in state["turn_order"]:
            pb = state["players"][c]
            wall = pb["wall"]
            h_rows = sum(1 for r in range(5) if all(wall[r]))
            v_cols = sum(1 for col in range(5) if all(wall[r][col] for r in range(5)))
            full_colors = 0
            for ttype in TILE_TYPES:
                if all(wall[r][wall_col_for(r, ttype)] for r in range(5)):
                    full_colors += 1
            bonus = h_rows * 2 + v_cols * 7 + full_colors * 10
            pb["score"] += bonus
            row_counts[c] = h_rows

        max_score = max(state["players"][c]["score"] for c in state["turn_order"])
        top = [c for c in state["turn_order"] if state["players"][c]["score"] == max_score]
        if len(top) > 1:
            max_rows = max(row_counts[c] for c in top)
            top = [c for c in top if row_counts[c] == max_rows]

        state["winner"] = top[0]
        state["phase"] = "finished"
        return True, f"End of Round scoring ({', '.join(notes)}). Final bonuses applied — {state['winner']} wins ({max_score} pts)!"

    state["round_num"] += 1
    _refill_factories(state)
    # Check edge case if bag & discard both completely empty (0 tiles dealt everywhere)
    if all(len(f) == 0 for f in state["factories"]) and not any(t != "FIRST" for t in state["center"]):
        max_score = max(state["players"][c]["score"] for c in state["turn_order"])
        state["winner"] = next(c for c in state["turn_order"] if state["players"][c]["score"] == max_score)
        state["phase"] = "finished"
        return True, f"Bag exhausted — {state['winner']} wins with {max_score} pts!"

    return False, f"Round {state['round_num'] - 1} scored ({', '.join(notes)}). Next round starts with {state['first_player_next']}!"


def make_action(
    board_state: Dict[str, Any],
    color: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    state = copy.deepcopy(board_state)
    payload = payload or {}
    if color not in state["players"]:
        return board_state, False, "Player not in this Azul match.", None
    if state.get("phase") == "finished":
        return board_state, False, "The Azul game is already finished.", None

    if action_type == "draft_tiles":
        source = str(payload.get("source", ""))
        tile_color = str(payload.get("tile_color", "")).upper()
        target_row = int(payload.get("target_row", -99))

        if tile_color not in TILE_TYPES:
            return board_state, False, "Choose a valid ceramic tile color.", None

        pb = state["players"][color]
        if not can_place_on_row(pb, target_row, tile_color):
            return board_state, False, "Cannot place that color onto the chosen Pattern Line.", None

        taken_count = 0
        got_first = False

        if source == "factory":
            f_idx = int(payload.get("factory_idx", -1))
            if not (0 <= f_idx < len(state["factories"])):
                return board_state, False, "Invalid factory index.", None
            fac = state["factories"][f_idx]
            taken = [t for t in fac if t == tile_color]
            if not taken:
                return board_state, False, "That color is not on the chosen Factory.", None
            leftover = [t for t in fac if t != tile_color]
            taken_count = len(taken)
            state["factories"][f_idx] = []
            state["center"].extend(leftover)
        elif source == "center":
            center = state["center"]
            taken = [t for t in center if t == tile_color]
            if not taken:
                return board_state, False, "That color is not in the Center Pool.", None
            taken_count = len(taken)
            if "FIRST" in center:
                got_first = True
                state["first_player_next"] = color
                pb["floor"].append("FIRST")
            state["center"] = [t for t in center if t != tile_color and t != "FIRST"]
        else:
            return board_state, False, "Draft source must be 'factory' or 'center'.", None

        # Place taken tiles on pattern row (with overflow to floor) or directly to floor
        overflow = 0
        if target_row == -1:
            overflow = taken_count
        else:
            line = pb["pattern_lines"][target_row]
            cap = target_row + 1
            space = cap - line["count"]
            added = min(space, taken_count)
            line["color"] = tile_color
            line["count"] += added
            overflow = taken_count - added

        for _ in range(overflow):
            if len(pb["floor"]) < len(FLOOR_PENALTIES):
                pb["floor"].append(tile_color)
            else:
                state["discard"].append(tile_color)

        row_lbl = "Floor" if target_row == -1 else f"Row {target_row + 1}"
        first_note = " (First player next round!)" if got_first else ""
        msg = f"{color} drafted {taken_count} {tile_color} from {source} → {row_lbl}.{first_note}"

        # Check if round ended (all factories empty and center has no colored tiles)
        any_fac = any(len(f) > 0 for f in state["factories"])
        any_center = any(t != "FIRST" for t in state["center"])
        if not any_fac and not any_center:
            ended, r_msg = _resolve_round(state)
            next_col = None if ended else state["first_player_next"]
            return state, True, f"{msg} {r_msg}", next_col

        order = state["turn_order"]
        next_col = order[(order.index(color) + 1) % len(order)]
        return state, True, msg, next_col

    return board_state, False, f"Unknown Azul action: {action_type}", None
