import copy
import random
from typing import Any, Dict, List, Optional, Tuple

BG_COLORS: List[str] = ["WHITE", "BLACK"]


def _initial_points() -> List[int]:
    # Positive = WHITE checkers (moves 23 -> 0, home 0..5)
    # Negative = BLACK checkers (moves 0 -> 23, home 18..23)
    pts = [0] * 24
    pts[23] = 2
    pts[12] = 5
    pts[7] = 3
    pts[5] = 5

    pts[0] = -2
    pts[11] = -5
    pts[16] = -3
    pts[18] = -5
    return pts


def initialize_board(difficulty: str = "medium") -> Dict[str, Any]:
    return {
        "points": _initial_points(),
        "bar": {"WHITE": 0, "BLACK": 0},
        "off": {"WHITE": 0, "BLACK": 0},
        "phase": "roll",  # "roll" | "move" | "finished"
        "dice": [],
        "dice_left": [],
        "difficulty": difficulty,
        "winner": None,
        "win_type": None,
    }


def pip_count(state: Dict[str, Any], color: str) -> int:
    pts = state["points"]
    bar_cnt = state["bar"][color]
    if color == "WHITE":
        total = bar_cnt * 25
        for i, v in enumerate(pts):
            if v > 0:
                total += v * (i + 1)
        return total
    total = bar_cnt * 25
    for i, v in enumerate(pts):
        if v < 0:
            total += (-v) * (24 - i)
    return total


def _all_in_home(pts: List[int], bar_cnt: int, color: str) -> bool:
    if bar_cnt > 0:
        return False
    if color == "WHITE":
        return all(pts[i] <= 0 for i in range(6, 24))
    return all(pts[i] >= 0 for i in range(0, 18))


def _can_land(pts: List[int], pt: int, color: str) -> bool:
    if color == "WHITE":
        return pts[pt] >= -1
    return pts[pt] <= 1


def _raw_moves_for_die(state: Dict[str, Any], color: str, die: int) -> List[Dict[str, Any]]:
    """Return all single-die legal moves {from_pt, to_pt, die}. Bar = -1, Bear-off = 24."""
    pts = state["points"]
    bar_cnt = state["bar"][color]
    moves: List[Dict[str, Any]] = []

    if bar_cnt > 0:
        entry = (24 - die) if color == "WHITE" else (die - 1)
        if _can_land(pts, entry, color):
            moves.append({"from_pt": -1, "to_pt": entry, "die": die})
        return moves

    can_bear = _all_in_home(pts, bar_cnt, color)
    if color == "WHITE":
        for src in range(23, -1, -1):
            if pts[src] <= 0:
                continue
            dst = src - die
            if dst >= 0:
                if _can_land(pts, dst, color):
                    moves.append({"from_pt": src, "to_pt": dst, "die": die})
            elif can_bear:
                if src + 1 == die:
                    moves.append({"from_pt": src, "to_pt": 24, "die": die})
                else:
                    # Allowed only if no checker sits on a higher home point
                    has_higher = any(pts[h] > 0 for h in range(src + 1, 6))
                    if not has_higher:
                        moves.append({"from_pt": src, "to_pt": 24, "die": die})
    else:
        for src in range(24):
            if pts[src] >= 0:
                continue
            dst = src + die
            if dst <= 23:
                if _can_land(pts, dst, color):
                    moves.append({"from_pt": src, "to_pt": dst, "die": die})
            elif can_bear:
                if 24 - src == die:
                    moves.append({"from_pt": src, "to_pt": 24, "die": die})
                else:
                    has_higher = any(pts[h] < 0 for h in range(18, src))
                    if not has_higher:
                        moves.append({"from_pt": src, "to_pt": 24, "die": die})

    return moves


def _apply_raw_move(state: Dict[str, Any], color: str, move: Dict[str, Any]) -> Dict[str, Any]:
    nxt = copy.deepcopy(state)
    pts = nxt["points"]
    src = move["from_pt"]
    dst = move["to_pt"]
    die = move["die"]
    enemy = "BLACK" if color == "WHITE" else "WHITE"
    sign = 1 if color == "WHITE" else -1

    if src == -1:
        nxt["bar"][color] -= 1
    else:
        pts[src] -= sign

    if dst == 24:
        nxt["off"][color] += 1
    else:
        if (color == "WHITE" and pts[dst] == -1) or (color == "BLACK" and pts[dst] == 1):
            pts[dst] = 0
            nxt["bar"][enemy] += 1
        pts[dst] += sign

    if die in nxt["dice_left"]:
        nxt["dice_left"].remove(die)
    return nxt


def _max_usable_after(state: Dict[str, Any], color: str) -> Tuple[int, int]:
    """Return (max_dice_usable, max_die_sum) from current state.dice_left."""
    dice_left = state.get("dice_left", [])
    if not dice_left or state["off"][color] >= 15:
        return (0, 0)

    seen_dice = sorted(set(dice_left), reverse=True)
    # Fast bound for doubles (identical dice) vs 2 distinct dice
    best = (0, 0)
    for d in seen_dice:
        for mv in _raw_moves_for_die(state, color, d):
            nxt = _apply_raw_move(state, color, mv)
            sub_cnt, sub_sum = _max_usable_after(nxt, color)
            cand = (1 + sub_cnt, d + sub_sum)
            if cand > best:
                best = cand
            # Early stop if we already can use all remaining dice
            if best[0] == len(dice_left):
                return best
    return best


def get_legal_moves(state: Dict[str, Any], color: str) -> List[Dict[str, Any]]:
    """Return strictly legal single-step moves enforcing max-dice-used (and higher-die tiebreak)."""
    if state.get("phase") != "move" or not state.get("dice_left"):
        return []
    dice_left = state["dice_left"]
    unique_dice = sorted(set(dice_left), reverse=True)

    # For doubles (all identical dice) every raw move yields maximum chain length or branches monotonically
    candidates: List[Tuple[Tuple[int, int], Dict[str, Any]]] = []
    if len(unique_dice) == 1:
        d = unique_dice[0]
        for mv in _raw_moves_for_die(state, color, d):
            candidates.append(((1, d), mv))
        return [mv for _, mv in candidates]

    # Non-doubles: enforce rule that player must play move allowing maximum total dice (or largest single die if only 1 playable)
    best_score = (0, 0)
    for d in unique_dice:
        for mv in _raw_moves_for_die(state, color, d):
            nxt = _apply_raw_move(state, color, mv)
            sub_cnt, sub_sum = _max_usable_after(nxt, color)
            score = (1 + sub_cnt, d + sub_sum)
            if score > best_score:
                best_score = score
            candidates.append((score, mv))

    if not candidates:
        return []

    max_count = best_score[0]
    if max_count == 1:
        max_single_die = best_score[1]
        return [mv for sc, mv in candidates if sc == (1, max_single_die)]
    return [mv for sc, mv in candidates if sc[0] == max_count]


def make_action(
    board_state: Dict[str, Any],
    color: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    state = copy.deepcopy(board_state)
    payload = payload or {}
    if color not in BG_COLORS:
        return board_state, False, "Invalid Backgammon color.", None

    phase = state.get("phase", "roll")
    enemy = "BLACK" if color == "WHITE" else "WHITE"
    if phase == "finished":
        return board_state, False, "The Backgammon match has ended.", None

    if action_type == "roll_dice":
        if phase != "roll":
            return board_state, False, "Dice already rolled for this turn.", None
        d1 = random.randint(1, 6)
        d2 = random.randint(1, 6)
        dice_left = [d1, d1, d1, d1] if d1 == d2 else [d1, d2]
        state["dice"] = [d1, d2]
        state["dice_left"] = dice_left
        state["phase"] = "move"

        legal = get_legal_moves(state, color)
        if not legal:
            state["phase"] = "roll"
            state["dice_left"] = []
            return state, True, f"{color} rolled {d1}-{d2}, no legal moves available. Turn passes to {enemy}.", enemy

        dub = " (Doubles!)" if d1 == d2 else ""
        return state, True, f"{color} rolled {d1} & {d2}{dub}.", None

    if action_type == "move_checker":
        if phase != "move":
            return board_state, False, "Roll the dice before moving.", None
        from_pt = int(payload.get("from_pt", -99))
        to_pt = int(payload.get("to_pt", -99))
        pref_die = payload.get("die")

        legal = get_legal_moves(state, color)
        matches = [m for m in legal if m["from_pt"] == from_pt and m["to_pt"] == to_pt]
        if pref_die is not None:
            exact = [m for m in matches if m["die"] == int(pref_die)]
            if exact:
                matches = exact
        if not matches:
            return board_state, False, "Illegal Backgammon move.", None

        chosen = matches[0]
        hit_blot = (
            chosen["to_pt"] != 24
            and ((color == "WHITE" and state["points"][chosen["to_pt"]] == -1) or (color == "BLACK" and state["points"][chosen["to_pt"]] == 1))
        )
        nxt = _apply_raw_move(state, color, chosen)

        src_lbl = "BAR" if chosen["from_pt"] == -1 else f"Pt {chosen['from_pt'] + 1}"
        dst_lbl = "OFF" if chosen["to_pt"] == 24 else f"Pt {chosen['to_pt'] + 1}"
        hit_note = " (Hit blot!)" if hit_blot else ""
        msg = f"{color} moved {src_lbl} → {dst_lbl} [-{chosen['die']}]{hit_note}."

        # Check win
        if nxt["off"][color] >= 15:
            enemy_off = nxt["off"][enemy]
            enemy_in_winner_home = (
                nxt["bar"][enemy] > 0
                or (any(nxt["points"][i] < 0 for i in range(6)) if color == "WHITE" else any(nxt["points"][i] > 0 for i in range(18, 24)))
            )
            if enemy_off == 0 and enemy_in_winner_home:
                win_type = "Backgammon"
            elif enemy_off == 0:
                win_type = "Gammon"
            else:
                win_type = "Single"
            nxt["winner"] = color
            nxt["win_type"] = win_type
            nxt["phase"] = "finished"
            nxt["dice_left"] = []
            return nxt, True, f"{msg} {color} wins ({win_type})!", None

        # Check remaining dice / auto pass
        if not nxt["dice_left"]:
            nxt["phase"] = "roll"
            return nxt, True, msg, enemy

        rem_legal = get_legal_moves(nxt, color)
        if not rem_legal:
            nxt["phase"] = "roll"
            nxt["dice_left"] = []
            return nxt, True, f"{msg} No further legal moves — turn passes to {enemy}.", enemy

        return nxt, True, msg, None

    return board_state, False, f"Unknown Backgammon action: {action_type}", None
