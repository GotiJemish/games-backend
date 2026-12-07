from typing import Any, Dict, List, Optional, Tuple
from .rules import (
    BOARD_SIZE,
    apply_move_raw,
    get_legal_moves,
    get_next_turn_chaturanga,
    is_in_check,
)

PIECE_NAMES = {
    "K": "Raja (King)",
    "M": "Mantri (Advisor)",
    "E": "Gaja (Elephant)",
    "N": "Ashva (Horse)",
    "R": "Ratha (Chariot)",
    "P": "Padāti (Pawn)",
}


def square_name(idx: int) -> str:
    row, col = divmod(idx, BOARD_SIZE)
    file_char = chr(ord("a") + col)
    rank_num = 8 - row
    return f"{file_char}{rank_num}"


def initialize_board(difficulty: str = "medium") -> Dict[str, Any]:
    """Initialize a classic 8x8 Ashtāpada Chaturanga board with diagonal opposing Rajas."""
    board: List[Optional[str]] = [None] * 64

    # Rank 8 (row 0, BLACK): d8 = Raja ('k'), e8 = Mantri ('m')
    black_back = ["r", "n", "e", "k", "m", "e", "n", "r"]
    for c, p in enumerate(black_back):
        board[c] = p
    for c in range(8):
        board[1 * 8 + c] = "p"

    # Rank 2..1 (row 6..7, WHITE): d1 = Mantri ('M'), e1 = Raja ('K')
    for c in range(8):
        board[6 * 8 + c] = "P"
    white_back = ["R", "N", "E", "M", "K", "E", "N", "R"]
    for c, p in enumerate(white_back):
        board[7 * 8 + c] = p

    return {
        "board": board,
        "difficulty": difficulty,
        "move_count": 0,
        "halfmove_clock": 0,
        "last_move": None,
        "in_check": None,
        "legal_moves": get_legal_moves(board, "WHITE"),
    }


def make_move(
    board_state: Dict[str, Any],
    color: str,
    from_pos: int,
    to_pos: int,
) -> Tuple[Dict[str, Any], bool, str]:
    board = list(board_state["board"])
    if from_pos is None or to_pos is None or not (0 <= from_pos < 64) or not (0 <= to_pos < 64):
        return board_state, False, "Invalid board coordinates."

    legal = get_legal_moves(board, color)
    if not any(mv["from_pos"] == from_pos and mv["to_pos"] == to_pos for mv in legal):
        return board_state, False, "Illegal Chaturanga move."

    moving_piece = board[from_pos]
    captured = board[to_pos]
    new_board = apply_move_raw(board, color, from_pos, to_pos)

    next_color = get_next_turn_chaturanga(color)
    next_in_check = next_color if is_in_check(new_board, next_color) else None
    next_legal = get_legal_moves(new_board, next_color)

    is_pawn_or_cap = bool(captured) or (moving_piece is not None and moving_piece.upper() == "P")
    next_halfmove = 0 if is_pawn_or_cap else int(board_state.get("halfmove_clock", 0)) + 1

    promoted = (
        moving_piece is not None
        and moving_piece.upper() == "P"
        and new_board[to_pos] is not None
        and new_board[to_pos].upper() == "M"
    )

    p_label = PIECE_NAMES.get(moving_piece.upper() if moving_piece else "", "")
    sep = "x" if captured else "-"
    desc = f"{color} moved {p_label} {square_name(from_pos)}{sep}{square_name(to_pos)}"
    if promoted:
        desc += " (Promoted to Mantri!)"
    if next_in_check:
        desc += " (Check!)"

    new_state = {
        "board": new_board,
        "difficulty": board_state.get("difficulty", "medium"),
        "move_count": int(board_state.get("move_count", 0)) + 1,
        "halfmove_clock": next_halfmove,
        "last_move": {"from": from_pos, "to": to_pos},
        "in_check": next_in_check,
        "legal_moves": next_legal,
    }
    return new_state, True, desc
