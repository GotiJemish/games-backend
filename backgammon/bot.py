import random
from typing import Any, Dict, Optional, Tuple

from .logic import _apply_raw_move, get_legal_moves, pip_count


def _evaluate_board(state: Dict[str, Any], bot_color: str) -> float:
    pts = state["points"]
    enemy = "BLACK" if bot_color == "WHITE" else "WHITE"
    sign = 1 if bot_color == "WHITE" else -1

    my_pip = pip_count(state, bot_color)
    en_pip = pip_count(state, enemy)
    score = (en_pip - my_pip) * 1.15
    score += state["off"][bot_color] * 28.0
    score += state["bar"][enemy] * 22.0
    score -= state["bar"][bot_color] * 24.0

    # Reward made points (2+ checkers) and home-board primes; penalize exposed blots
    for i, val in enumerate(pts):
        cnt = val * sign
        if cnt >= 2:
            in_home = (0 <= i <= 5) if bot_color == "WHITE" else (18 <= i <= 23)
            score += 9.5 if in_home else 5.5
        elif cnt == 1:
            # Check blot danger: is any enemy checker ahead of this point?
            threatened = state["bar"][enemy] > 0
            if not threatened:
                rng = range(0, i) if bot_color == "WHITE" else range(i + 1, 24)
                threatened = any(pts[j] * (-sign) > 0 for j in rng)
            score -= 10.0 if threatened else 2.5

    return score


def _best_lookahead_move(state: Dict[str, Any], bot_color: str, depth: int) -> Tuple[float, Dict[str, Any]]:
    legal = get_legal_moves(state, bot_color)
    # Deduplicate (from_pt, to_pt, die)
    seen = set()
    uniq = []
    for mv in legal:
        key = (mv["from_pt"], mv["to_pt"], mv["die"])
        if key not in seen:
            seen.add(key)
            uniq.append(mv)

    if not uniq:
        return (_evaluate_board(state, bot_color), {})

    best_score = -1e9
    best_mv = uniq[0]

    for mv in uniq:
        nxt = _apply_raw_move(state, bot_color, mv)
        if nxt["off"][bot_color] >= 15:
            return (1e6, mv)
        if depth > 1 and nxt["dice_left"]:
            nxt_legal = get_legal_moves(nxt, bot_color)
            if nxt_legal:
                sub_score, _ = _best_lookahead_move(nxt, bot_color, depth - 1)
                sc = sub_score
            else:
                sc = _evaluate_board(nxt, bot_color)
        else:
            sc = _evaluate_board(nxt, bot_color)

        if sc > best_score:
            best_score = sc
            best_mv = mv

    return best_score, best_mv


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    phase = board_state.get("phase", "roll")
    if phase == "finished":
        return None
    if phase == "roll":
        return ("roll_dice", {})

    legal = get_legal_moves(board_state, bot_color)
    if not legal:
        return None

    if difficulty == "easy":
        mv = random.choice(legal)
        return ("move_checker", {"from_pt": mv["from_pt"], "to_pt": mv["to_pt"], "die": mv["die"]})

    depth = 2 if difficulty == "hard" else 1
    _, best_mv = _best_lookahead_move(board_state, bot_color, depth)
    return ("move_checker", {"from_pt": best_mv["from_pt"], "to_pt": best_mv["to_pt"], "die": best_mv["die"]})
