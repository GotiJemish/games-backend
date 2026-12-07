from typing import Dict, List, Optional, Tuple, Any

BOARD_SIZE = 9
TOTAL_CELLS = 81
HAND_PIECE_ORDER = ["R", "B", "G", "S", "N", "L", "P"]
PROMOTABLE_BASES = {"R", "B", "S", "N", "L", "P"}

MoveDict = Dict[str, Any]
HandsDict = Dict[str, Dict[str, int]]


def get_next_turn_shogi(current_color: str) -> str:
    return "GOTE" if current_color == "SENTE" else "SENTE"


def is_sente_piece(piece: Optional[str]) -> bool:
    if not piece:
        return False
    return piece.lstrip("+").isupper()


def get_piece_owner(piece: Optional[str]) -> Optional[str]:
    if not piece:
        return None
    return "SENTE" if piece.lstrip("+").isupper() else "GOTE"


def get_base_type(piece: str) -> str:
    return piece.lstrip("+").upper()


def is_promoted(piece: str) -> bool:
    return piece.startswith("+")


def make_piece_code(base: str, color: str, promoted: bool = False) -> str:
    ch = base.upper() if color == "SENTE" else base.lower()
    return f"+{ch}" if promoted else ch


def promote_piece(piece: str) -> str:
    if is_promoted(piece) or get_base_type(piece) in ("K", "G"):
        return piece
    return f"+{piece}"


def in_promotion_zone(row: int, color: str) -> bool:
    return row <= 2 if color == "SENTE" else row >= 6


def is_dead_end_rank(base: str, row: int, color: str) -> bool:
    if base in ("P", "L"):
        return row == (0 if color == "SENTE" else 8)
    if base == "N":
        return row <= 1 if color == "SENTE" else row >= 7
    return False


def _step_and_slide_deltas(piece: str, owner: str) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    """Return (step_deltas, slide_deltas) as (dr, dc) lists for a piece owned by SENTE/GOTE."""
    fwd = -1 if owner == "SENTE" else 1
    base = get_base_type(piece)
    prom = is_promoted(piece)

    gold_steps = [
        (fwd, -1), (fwd, 0), (fwd, 1),
        (0, -1), (0, 1),
        (-fwd, 0),
    ]
    king_steps = [
        (-1, -1), (-1, 0), (-1, 1),
        (0, -1), (0, 1),
        (1, -1), (1, 0), (1, 1),
    ]
    ortho_dirs = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    diag_dirs = [(-1, -1), (-1, 1), (1, -1), (1, 1)]

    if prom:
        if base in ("P", "L", "N", "S"):
            return gold_steps, []
        if base == "R":
            return diag_dirs, ortho_dirs
        if base == "B":
            return ortho_dirs, diag_dirs

    if base == "P":
        return [(fwd, 0)], []
    if base == "L":
        return [], [(fwd, 0)]
    if base == "N":
        return [(2 * fwd, -1), (2 * fwd, 1)], []
    if base == "S":
        return [(fwd, -1), (fwd, 0), (fwd, 1), (-fwd, -1), (-fwd, 1)], []
    if base == "G":
        return gold_steps, []
    if base == "K":
        return king_steps, []
    if base == "R":
        return [], ortho_dirs
    if base == "B":
        return [], diag_dirs
    return [], []


def is_square_attacked(board: List[Optional[str]], target_idx: int, attacker: str) -> bool:
    """Return True if any piece belonging to `attacker` attacks `target_idx`."""
    tr, tc = divmod(target_idx, BOARD_SIZE)
    for idx, piece in enumerate(board):
        if not piece or get_piece_owner(piece) != attacker:
            continue
        r, c = divmod(idx, BOARD_SIZE)
        steps, slides = _step_and_slide_deltas(piece, attacker)
        for dr, dc in steps:
            if r + dr == tr and c + dc == tc:
                return True
        for dr, dc in slides:
            nr, nc = r + dr, c + dc
            while 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE:
                n_idx = nr * BOARD_SIZE + nc
                if n_idx == target_idx:
                    return True
                if board[n_idx] is not None:
                    break
                nr += dr
                nc += dc
    return False


def find_king(board: List[Optional[str]], color: str) -> Optional[int]:
    king_code = "K" if color == "SENTE" else "k"
    for idx, piece in enumerate(board):
        if piece == king_code:
            return idx
    return None


def is_in_check(board: List[Optional[str]], color: str) -> bool:
    king_idx = find_king(board, color)
    if king_idx is None:
        return True
    return is_square_attacked(board, king_idx, get_next_turn_shogi(color))


def _copy_hands(hands: HandsDict) -> HandsDict:
    return {
        "SENTE": {k: int(hands.get("SENTE", {}).get(k, 0)) for k in HAND_PIECE_ORDER},
        "GOTE": {k: int(hands.get("GOTE", {}).get(k, 0)) for k in HAND_PIECE_ORDER},
    }


def apply_move_raw(
    board: List[Optional[str]],
    hands: HandsDict,
    color: str,
    move: MoveDict,
) -> Tuple[List[Optional[str]], HandsDict]:
    """Apply a move/drop without validation; returns new (board, hands)."""
    new_board = list(board)
    new_hands = _copy_hands(hands)

    to_pos = move["to_pos"]
    drop_piece = move.get("drop_piece")

    if drop_piece is not None:
        base = drop_piece.upper()
        new_hands[color][base] = max(0, new_hands[color].get(base, 0) - 1)
        new_board[to_pos] = make_piece_code(base, color, promoted=False)
        return new_board, new_hands

    from_pos = move["from_pos"]
    moving_piece = new_board[from_pos]
    captured = new_board[to_pos]
    if captured:
        cap_base = get_base_type(captured)
        if cap_base != "K":
            new_hands[color][cap_base] = new_hands[color].get(cap_base, 0) + 1

    if move.get("promote") and moving_piece:
        moving_piece = promote_piece(moving_piece)

    new_board[from_pos] = None
    new_board[to_pos] = moving_piece
    return new_board, new_hands


def _generate_pseudo_board_moves(board: List[Optional[str]], color: str) -> List[MoveDict]:
    moves: List[MoveDict] = []
    for idx, piece in enumerate(board):
        if not piece or get_piece_owner(piece) != color:
            continue
        r, c = divmod(idx, BOARD_SIZE)
        base = get_base_type(piece)
        already_prom = is_promoted(piece)
        steps, slides = _step_and_slide_deltas(piece, color)

        targets: List[int] = []
        for dr, dc in steps:
            nr, nc = r + dr, c + dc
            if 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE:
                n_idx = nr * BOARD_SIZE + nc
                target_piece = board[n_idx]
                if not target_piece or get_piece_owner(target_piece) != color:
                    targets.append(n_idx)

        for dr, dc in slides:
            nr, nc = r + dr, c + dc
            while 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE:
                n_idx = nr * BOARD_SIZE + nc
                target_piece = board[n_idx]
                if not target_piece:
                    targets.append(n_idx)
                elif get_piece_owner(target_piece) != color:
                    targets.append(n_idx)
                    break
                else:
                    break
                nr += dr
                nc += dc

        for to_idx in targets:
            tr = to_idx // BOARD_SIZE
            can_prom = (
                not already_prom
                and base in PROMOTABLE_BASES
                and (in_promotion_zone(r, color) or in_promotion_zone(tr, color))
            )
            must_prom = can_prom and is_dead_end_rank(base, tr, color)

            if not must_prom:
                moves.append({"from_pos": idx, "to_pos": to_idx, "promote": False, "drop_piece": None})
            if can_prom:
                moves.append({"from_pos": idx, "to_pos": to_idx, "promote": True, "drop_piece": None})

    return moves


def _has_unpromoted_pawn_on_col(board: List[Optional[str]], col: int, color: str) -> bool:
    pawn_code = "P" if color == "SENTE" else "p"
    for r in range(BOARD_SIZE):
        if board[r * BOARD_SIZE + col] == pawn_code:
            return True
    return False


def get_legal_moves(
    board: List[Optional[str]],
    hands: HandsDict,
    color: str,
    check_uchifuzume: bool = True,
) -> List[MoveDict]:
    """Generate all legal moves and drops for `color`."""
    legal: List[MoveDict] = []

    # 1. Board moves
    for mv in _generate_pseudo_board_moves(board, color):
        nb, _ = apply_move_raw(board, hands, color, mv)
        if not is_in_check(nb, color):
            legal.append(mv)

    # 2. Piece drops from hand
    color_hand = hands.get(color, {})
    opponent = get_next_turn_shogi(color)
    for base in HAND_PIECE_ORDER:
        if color_hand.get(base, 0) <= 0:
            continue

        for col in range(BOARD_SIZE):
            if base == "P" and _has_unpromoted_pawn_on_col(board, col, color):
                continue

            for row in range(BOARD_SIZE):
                idx = row * BOARD_SIZE + col
                if board[idx] is not None:
                    continue
                if is_dead_end_rank(base, row, color):
                    continue

                mv: MoveDict = {
                    "from_pos": None,
                    "to_pos": idx,
                    "promote": False,
                    "drop_piece": base,
                }
                nb, nh = apply_move_raw(board, hands, color, mv)
                if is_in_check(nb, color):
                    continue

                # Uchifuzume: illegal to deliver immediate checkmate with a pawn drop
                if check_uchifuzume and base == "P" and is_in_check(nb, opponent):
                    opp_responses = get_legal_moves(nb, nh, opponent, check_uchifuzume=False)
                    if len(opp_responses) == 0:
                        continue

                legal.append(mv)

    return legal


def check_winner_shogi(board_state: Dict[str, Any], next_turn_color: str) -> Optional[str]:
    """Return winning color ('SENTE' or 'GOTE') if `next_turn_color` has lost (no King or checkmate/stalemate)."""
    board = board_state["board"]
    hands = board_state.get("hands", {"SENTE": {}, "GOTE": {}})

    if find_king(board, "SENTE") is None:
        return "GOTE"
    if find_king(board, "GOTE") is None:
        return "SENTE"

    legal = get_legal_moves(board, hands, next_turn_color)
    if len(legal) == 0:
        return get_next_turn_shogi(next_turn_color)
    return None
