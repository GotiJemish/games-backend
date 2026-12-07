import random
from typing import Any, Dict, Optional, Tuple

from .logic import CASTLE_COORDS, coord_for_progress, legal_pawn_moves


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    if board_state.get("phase") == "finished":
        return None
    if board_state.get("phase") == "roll":
        return ("roll", {})

    steps = int(board_state.get("pending_steps") or 0)
    grace = bool(board_state.get("pending_grace", False))
    legal = legal_pawn_moves(board_state, bot_color, steps, grace)
    if not legal:
        return None

    if difficulty == "easy":
        return ("move", {"pawn_idx": random.choice(legal)})

    pawns = board_state["players"][bot_color]
    best_idx = legal[0]
    best_score = -10**9

    for idx in legal:
        old_pr = pawns[idx]
        new_pr = min(83, steps) if old_pr == 0 else old_pr + steps
        score = new_pr

        # Exact Home Charkoni completion
        if new_pr == 83:
            score += 500

        dest = coord_for_progress(bot_color, new_pr)
        if dest:
            if dest in CASTLE_COORDS:
                score += 65
            elif 1 <= new_pr < 83:
                for opp in board_state["turn_order"]:
                    if opp == bot_color:
                        continue
                    for opr in board_state["players"][opp]:
                        if 1 <= opr < 83 and coord_for_progress(opp, opr) == dest:
                            score += 180

        if old_pr == 0:
            score += 45  # Deploying a new piece onto the board
        if difficulty == "hard" and 1 <= old_pr < 83:
            old_pos = coord_for_progress(bot_color, old_pr)
            if old_pos in CASTLE_COORDS:
                score -= 20  # Slightly prefer keeping safe Castle shields unless capturing/scoring

        if score > best_score:
            best_score = score
            best_idx = idx

    return ("move", {"pawn_idx": best_idx})
