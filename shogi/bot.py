import random
from typing import Any, Dict, List, Optional, Tuple
from .rules import (
    BOARD_SIZE,
    MoveDict,
    HandsDict,
    apply_move_raw,
    get_base_type,
    get_legal_moves,
    get_next_turn_shogi,
    get_piece_owner,
    is_in_check,
    is_promoted,
)

BASE_VALUES = {
    "P": 100,
    "L": 320,
    "N": 350,
    "S": 500,
    "G": 580,
    "B": 880,
    "R": 1000,
    "K": 15000,
}

PROMOTED_BONUS = {
    "P": 420,
    "L": 280,
    "N": 250,
    "S": 100,
    "B": 280,
    "R": 320,
}


def _piece_value(piece: str) -> int:
    base = get_base_type(piece)
    val = BASE_VALUES.get(base, 0)
    if is_promoted(piece):
        val += PROMOTED_BONUS.get(base, 0)
    return val


def _evaluate(board: List[Optional[str]], hands: HandsDict, root_color: str) -> int:
    score = 0
    opponent = get_next_turn_shogi(root_color)

    for idx, piece in enumerate(board):
        if not piece:
            continue
        owner = get_piece_owner(piece)
        r, c = divmod(idx, BOARD_SIZE)
        # Positional advancement & center control bonus
        adv = (8 - r) if owner == "SENTE" else r
        center_bonus = max(0, 4 - abs(4 - c)) * 4
        val = _piece_value(piece) + adv * 4 + center_bonus
        if owner == root_color:
            score += val
        else:
            score -= val

    for base, count in hands.get(root_color, {}).items():
        score += count * int(BASE_VALUES.get(base, 0) * 1.05)
    for base, count in hands.get(opponent, {}).items():
        score -= count * int(BASE_VALUES.get(base, 0) * 1.05)

    return score


def _move_heuristic(board: List[Optional[str]], move: MoveDict) -> int:
    score = 0
    to_pos = move["to_pos"]
    target = board[to_pos]
    if target:
        score += _piece_value(target) * 10
    if move.get("promote"):
        score += 350
    if move.get("drop_piece"):
        score += 120
    # Slight preference for central destinations
    r, c = divmod(to_pos, BOARD_SIZE)
    score += max(0, 4 - abs(4 - r)) + max(0, 4 - abs(4 - c))
    return score


def _negamax(
    board: List[Optional[str]],
    hands: HandsDict,
    turn_color: str,
    depth: int,
    alpha: int,
    beta: int,
) -> Tuple[int, Optional[MoveDict]]:
    legal = get_legal_moves(board, hands, turn_color)
    if not legal:
        # Checkmate or stalemate against turn_color
        return -100000 - depth * 100, None
    if depth == 0:
        return _evaluate(board, hands, turn_color), None

    # Order moves for strong alpha-beta pruning
    legal.sort(key=lambda m: _move_heuristic(board, m), reverse=True)
    # Cap branching on deeper search to keep turn times responsive
    search_pool = legal[:36] if depth >= 2 and len(legal) > 36 else legal

    best_score = -10**9
    best_move: Optional[MoveDict] = None
    next_color = get_next_turn_shogi(turn_color)

    for mv in search_pool:
        nb, nh = apply_move_raw(board, hands, turn_color, mv)
        child_score, _ = _negamax(nb, nh, next_color, depth - 1, -beta, -alpha)
        score = -child_score

        if is_in_check(nb, next_color):
            score += 45

        if score > best_score:
            best_score = score
            best_move = mv
        if score > alpha:
            alpha = score
        if alpha >= beta:
            break

    return best_score, best_move


def get_bot_move(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[MoveDict]:
    """Choose a legal Shogi move for `bot_color` according to `difficulty`."""
    board = list(board_state["board"])
    hands = board_state.get("hands", {"SENTE": {}, "GOTE": {}})
    legal = get_legal_moves(board, hands, bot_color)
    if not legal:
        return None

    diff = (difficulty or "medium").lower()
    if diff == "easy":
        # Pick randomly among top-half heuristic moves so easy still makes sensible captures
        legal.sort(key=lambda m: _move_heuristic(board, m), reverse=True)
        pool = legal[: max(1, min(len(legal), 12))]
        return random.choice(pool)

    depth = 1 if diff == "medium" else 2
    _, best_mv = _negamax(board, hands, bot_color, depth, -10**9, 10**9)
    if best_mv is None:
        return random.choice(legal)
    return best_mv
