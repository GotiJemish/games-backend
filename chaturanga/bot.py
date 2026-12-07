import random
from typing import Any, Dict, List, Optional, Tuple
from .rules import (
    BOARD_SIZE,
    MoveDict,
    apply_move_raw,
    count_non_king_pieces,
    get_legal_moves,
    get_next_turn_chaturanga,
    get_piece_owner,
    is_in_check,
)

PIECE_VALUES = {
    "P": 100,
    "M": 190,
    "E": 230,
    "N": 350,
    "R": 520,
    "K": 15000,
}


def _evaluate(board: List[Optional[str]], turn_color: str) -> int:
    opponent = get_next_turn_chaturanga(turn_color)
    my_non_k = count_non_king_pieces(board, turn_color)
    opp_non_k = count_non_king_pieces(board, opponent)

    if opp_non_k == 0 and my_non_k > 0:
        return 90000
    if my_non_k == 0 and opp_non_k > 0:
        return -90000

    score = 0
    for idx, piece in enumerate(board):
        if not piece:
            continue
        owner = get_piece_owner(piece)
        r, c = divmod(idx, BOARD_SIZE)
        base = piece.upper()
        val = PIECE_VALUES.get(base, 0)
        # Center control & pawn advancement
        center = (3.5 - abs(3.5 - r)) + (3.5 - abs(3.5 - c))
        pos_bonus = int(center * 5)
        if base == "P":
            adv = (7 - r) if owner == "WHITE" else r
            pos_bonus += adv * 8

        total = val + pos_bonus
        if owner == turn_color:
            score += total
        else:
            score -= total
    return score


def _move_heuristic(board: List[Optional[str]], move: MoveDict) -> int:
    to_pos = move["to_pos"]
    from_pos = move["from_pos"]
    score = 0
    target = board[to_pos]
    mover = board[from_pos]
    if target:
        score += PIECE_VALUES.get(target.upper(), 0) * 10
    if mover and mover.upper() == "P":
        tr = to_pos // BOARD_SIZE
        if tr in (0, 7):
            score += 200
    r, c = divmod(to_pos, BOARD_SIZE)
    score += int((4 - abs(3.5 - r)) + (4 - abs(3.5 - c)))
    return score


def _negamax(
    board: List[Optional[str]],
    turn_color: str,
    depth: int,
    alpha: int,
    beta: int,
) -> Tuple[int, Optional[MoveDict]]:
    legal = get_legal_moves(board, turn_color)
    if not legal:
        # Both checkmate and stalemate lose for `turn_color` in old Chaturanga!
        return -100000 - depth * 100, None

    if depth == 0:
        return _evaluate(board, turn_color), None

    legal.sort(key=lambda m: _move_heuristic(board, m), reverse=True)
    best_score = -10**9
    best_move: Optional[MoveDict] = None
    next_color = get_next_turn_chaturanga(turn_color)

    for mv in legal:
        nb = apply_move_raw(board, turn_color, mv["from_pos"], mv["to_pos"])
        child_score, _ = _negamax(nb, next_color, depth - 1, -beta, -alpha)
        score = -child_score

        if is_in_check(nb, next_color):
            score += 35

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
    board = list(board_state["board"])
    legal = get_legal_moves(board, bot_color)
    if not legal:
        return None

    diff = (difficulty or "medium").lower()
    if diff == "easy":
        legal.sort(key=lambda m: _move_heuristic(board, m), reverse=True)
        pool = legal[: max(1, min(len(legal), 10))]
        return random.choice(pool)

    depth = 2 if diff == "medium" else 3
    _, best_mv = _negamax(board, bot_color, depth, -10**9, 10**9)
    return best_mv if best_mv is not None else random.choice(legal)
