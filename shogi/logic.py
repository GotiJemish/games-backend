from typing import Dict, List, Optional, Tuple, Any
from .rules import (
    BOARD_SIZE,
    HAND_PIECE_ORDER,
    apply_move_raw,
    get_base_type,
    get_legal_moves,
    get_next_turn_shogi,
    is_in_check,
)

PIECE_NAMES = {
    "K": "King",
    "R": "Rook",
    "B": "Bishop",
    "G": "Gold",
    "S": "Silver",
    "N": "Knight",
    "L": "Lance",
    "P": "Pawn",
}


def square_name(idx: int) -> str:
    row, col = divmod(idx, BOARD_SIZE)
    file_num = 9 - col
    rank_char = chr(ord("a") + row)
    return f"{file_num}{rank_char}"


def initialize_board(difficulty: str = "medium") -> Dict[str, Any]:
    """Initialize a standard 9x9 Shogi board."""
    board: List[Optional[str]] = [None] * 81

    # Row 0 (Gote back rank)
    gote_back = ["l", "n", "s", "g", "k", "g", "s", "n", "l"]
    for c, p in enumerate(gote_back):
        board[c] = p
    board[1 * 9 + 1] = "r"  # 8b
    board[1 * 9 + 7] = "b"  # 2b
    for c in range(9):
        board[2 * 9 + c] = "p"

    # Row 6..8 (Sente ranks)
    for c in range(9):
        board[6 * 9 + c] = "P"
    board[7 * 9 + 1] = "B"  # 8h
    board[7 * 9 + 7] = "R"  # 2h
    sente_back = ["L", "N", "S", "G", "K", "G", "S", "N", "L"]
    for c, p in enumerate(sente_back):
        board[8 * 9 + c] = p

    hands = {
        "SENTE": {k: 0 for k in HAND_PIECE_ORDER},
        "GOTE": {k: 0 for k in HAND_PIECE_ORDER},
    }

    legal_moves = get_legal_moves(board, hands, "SENTE")

    return {
        "board": board,
        "hands": hands,
        "difficulty": difficulty,
        "move_count": 0,
        "last_move": None,
        "in_check": None,
        "legal_moves": legal_moves,
    }


def make_move(
    board_state: Dict[str, Any],
    color: str,
    from_pos: Optional[int],
    to_pos: int,
    promote: bool = False,
    drop_piece: Optional[str] = None,
) -> Tuple[Dict[str, Any], bool, str]:
    """Validate and apply a Shogi move or drop; returns (new_board_state, success, description)."""
    board = list(board_state["board"])
    hands = board_state.get("hands", {"SENTE": {}, "GOTE": {}})

    if to_pos is None or not (0 <= to_pos < 81):
        return board_state, False, "Invalid destination square."

    drop_norm = drop_piece.upper() if isinstance(drop_piece, str) and drop_piece.strip() else None
    prom_bool = bool(promote)

    legal_moves = get_legal_moves(board, hands, color)

    matched = None
    for mv in legal_moves:
        if drop_norm is not None:
            if mv.get("drop_piece") == drop_norm and mv["to_pos"] == to_pos:
                matched = mv
                break
        else:
            if (
                mv.get("drop_piece") is None
                and mv.get("from_pos") == from_pos
                and mv["to_pos"] == to_pos
                and bool(mv.get("promote")) == prom_bool
            ):
                matched = mv
                break

    if matched is None:
        return board_state, False, "Illegal Shogi move."

    captured = board[to_pos]
    moving_piece = board[from_pos] if from_pos is not None else None
    new_board, new_hands = apply_move_raw(board, hands, color, matched)

    next_color = get_next_turn_shogi(color)
    next_in_check = next_color if is_in_check(new_board, next_color) else None
    next_legal = get_legal_moves(new_board, new_hands, next_color)

    side_label = "Black (First)" if color == "SENTE" else "White (Second)"
    if drop_norm is not None:
        desc = f"{side_label} dropped {PIECE_NAMES.get(drop_norm, drop_norm)} ({drop_norm}*{square_name(to_pos)})"
    else:
        assert moving_piece is not None and from_pos is not None
        base = get_base_type(moving_piece)
        sep = "x" if captured else "-"
        prom_suffix = "+" if prom_bool else ""
        desc = f"{side_label} moved {PIECE_NAMES.get(base, base)} {square_name(from_pos)}{sep}{square_name(to_pos)}{prom_suffix}"

    if next_in_check:
        desc += " (Check!)"

    new_state = {
        "board": new_board,
        "hands": new_hands,
        "difficulty": board_state.get("difficulty", "medium"),
        "move_count": int(board_state.get("move_count", 0)) + 1,
        "last_move": {
            "from": from_pos,
            "to": to_pos,
            "drop_piece": drop_norm,
            "promote": prom_bool,
        },
        "in_check": next_in_check,
        "legal_moves": next_legal,
    }
    return new_state, True, desc
