from typing import Any, Dict, List, Optional, Tuple

BOARD_SIZE = 8
TOTAL_CELLS = 64
MoveDict = Dict[str, int]


def get_next_turn_chaturanga(current_color: str) -> str:
    return "BLACK" if current_color == "WHITE" else "WHITE"


def get_piece_owner(piece: Optional[str]) -> Optional[str]:
    if not piece:
        return None
    return "WHITE" if piece.isupper() else "BLACK"


def _step_and_slide_deltas(piece: str, owner: str) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    p = piece.upper()
    if p == "K":
        return [
            (-1, -1), (-1, 0), (-1, 1),
            (0, -1), (0, 1),
            (1, -1), (1, 0), (1, 1),
        ], []
    if p == "M":
        return [(-1, -1), (-1, 1), (1, -1), (1, 1)], []
    if p == "E":
        # Classic 2-square diagonal leap (jumps over intervening squares)
        return [(-2, -2), (-2, 2), (2, -2), (2, 2)], []
    if p == "N":
        return [
            (-2, -1), (-2, 1), (-1, -2), (-1, 2),
            (1, -2), (1, 2), (2, -1), (2, 1),
        ], []
    if p == "R":
        return [], [(-1, 0), (1, 0), (0, -1), (0, 1)]
    return [], []


def find_king(board: List[Optional[str]], color: str) -> Optional[int]:
    target = "K" if color == "WHITE" else "k"
    for idx, piece in enumerate(board):
        if piece == target:
            return idx
    return None


def is_square_attacked(board: List[Optional[str]], target_idx: int, attacker: str) -> bool:
    tr, tc = divmod(target_idx, BOARD_SIZE)
    fwd = -1 if attacker == "WHITE" else 1

    for idx, piece in enumerate(board):
        if not piece or get_piece_owner(piece) != attacker:
            continue
        r, c = divmod(idx, BOARD_SIZE)
        p = piece.upper()
        if p == "P":
            if r + fwd == tr and c in (tc - 1, tc + 1):
                return True
            continue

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


def is_in_check(board: List[Optional[str]], color: str) -> bool:
    king_idx = find_king(board, color)
    if king_idx is None:
        return True
    return is_square_attacked(board, king_idx, get_next_turn_chaturanga(color))


def apply_move_raw(board: List[Optional[str]], color: str, from_pos: int, to_pos: int) -> List[Optional[str]]:
    new_board = list(board)
    piece = new_board[from_pos]
    if not piece:
        return new_board

    tr = to_pos // BOARD_SIZE
    # Old Chaturanga rule: Pawn promotes only to Mantri (Advisor) upon reaching final rank
    if piece == "P" and tr == 0:
        piece = "M"
    elif piece == "p" and tr == 7:
        piece = "m"

    new_board[from_pos] = None
    new_board[to_pos] = piece
    return new_board


def get_legal_moves(board: List[Optional[str]], color: str) -> List[MoveDict]:
    legal: List[MoveDict] = []
    fwd = -1 if color == "WHITE" else 1

    for idx, piece in enumerate(board):
        if not piece or get_piece_owner(piece) != color:
            continue
        r, c = divmod(idx, BOARD_SIZE)
        p = piece.upper()
        targets: List[int] = []

        if p == "P":
            # Only 1-square forward step (no 2-step opening push in old Chaturanga)
            nr = r + fwd
            if 0 <= nr < BOARD_SIZE:
                fwd_idx = nr * BOARD_SIZE + c
                if board[fwd_idx] is None:
                    targets.append(fwd_idx)
                for dc in (-1, 1):
                    nc = c + dc
                    if 0 <= nc < BOARD_SIZE:
                        cap_idx = nr * BOARD_SIZE + nc
                        if board[cap_idx] is not None and get_piece_owner(board[cap_idx]) != color:
                            targets.append(cap_idx)
        else:
            steps, slides = _step_and_slide_deltas(piece, color)
            for dr, dc in steps:
                nr, nc = r + dr, c + dc
                if 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE:
                    n_idx = nr * BOARD_SIZE + nc
                    if get_piece_owner(board[n_idx]) != color:
                        targets.append(n_idx)
            for dr, dc in slides:
                nr, nc = r + dr, c + dc
                while 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE:
                    n_idx = nr * BOARD_SIZE + nc
                    occ = board[n_idx]
                    if occ is None:
                        targets.append(n_idx)
                    elif get_piece_owner(occ) != color:
                        targets.append(n_idx)
                        break
                    else:
                        break
                    nr += dr
                    nc += dc

        for to_idx in targets:
            nb = apply_move_raw(board, color, idx, to_idx)
            if not is_in_check(nb, color):
                legal.append({"from_pos": idx, "to_pos": to_idx})

    return legal


def count_non_king_pieces(board: List[Optional[str]], color: str) -> int:
    return sum(
        1 for piece in board
        if piece and get_piece_owner(piece) == color and piece.upper() != "K"
    )


def check_winner_chaturanga(board_state: Dict[str, Any], next_turn_color: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Evaluate old Chaturanga victory / draw conditions for `next_turn_color`.
    Returns (winner_or_draw, reason_label).
    """
    board = board_state["board"]
    opponent = get_next_turn_chaturanga(next_turn_color)

    if find_king(board, "WHITE") is None:
        return "BLACK", "King captured"
    if find_king(board, "BLACK") is None:
        return "WHITE", "King captured"

    next_non_kings = count_non_king_pieces(board, next_turn_color)
    opp_non_kings = count_non_king_pieces(board, opponent)

    if next_non_kings == 0 and opp_non_kings == 0:
        return "DRAW", "King vs. King Draw!"

    legal = get_legal_moves(board, next_turn_color)
    if len(legal) == 0:
        # In old Chaturanga, BOTH Checkmate and Stalemate win for the player delivering it
        if is_in_check(board, next_turn_color):
            return opponent, f"Checkmate! Winner: {opponent}"
        return opponent, f"Stalemate! Under old Chaturanga rules, {opponent} wins!"

    # Bare King rule: if `next_turn_color` has only a Raja left, opponent wins unless
    # `next_turn_color` can immediately capture opponent's last remaining piece for a draw
    if next_non_kings == 0 and opp_non_kings > 0:
        can_bare_back = any(
            count_non_king_pieces(apply_move_raw(board, next_turn_color, mv["from_pos"], mv["to_pos"]), opponent) == 0
            for mv in legal
        )
        if not can_bare_back:
            return opponent, f"Bare King! {opponent} wins!"

    if int(board_state.get("halfmove_clock", 0)) >= 100:
        return "DRAW", "Draw by 50-move rule!"

    return None, None
