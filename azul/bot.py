import random
from typing import Any, Dict, List, Optional, Tuple

from .logic import TILE_TYPES, can_place_on_row, score_wall_placement, wall_col_for


def _eval_draft(
    board_state: Dict[str, Any],
    bot_color: str,
    source: str,
    f_idx: int,
    tile_color: str,
    taken_cnt: int,
    target_row: int,
    got_first: bool,
) -> float:
    pb = board_state["players"][bot_color]
    if target_row == -1:
        return -4.5 * taken_cnt - (1.0 if got_first else 0.0)

    line = pb["pattern_lines"][target_row]
    cap = target_row + 1
    space = cap - line["count"]
    added = min(space, taken_cnt)
    overflow = taken_cnt - added

    # Calculate immediate Wall score if this line completes!
    wcol = wall_col_for(target_row, tile_color)
    completes = (line["count"] + added) == cap
    score = 0.0
    if completes:
        score += 4.5 + score_wall_placement(pb["wall"], target_row, wcol) * 2.2
        # Row completion bonus pressure
        filled_in_row = sum(1 for x in pb["wall"][target_row] if x)
        if filled_in_row == 4:
            score += 8.0
    else:
        score += added * 2.0 + line["count"] * 0.8

    score -= overflow * 3.8
    if got_first:
        score -= 0.8
    return score


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    if board_state.get("phase") == "finished":
        return None

    pb = board_state["players"][bot_color]
    options: List[Tuple[float, str, Dict[str, Any]]] = []

    # Enumerate factory drafts
    for f_idx, fac in enumerate(board_state["factories"]):
        if not fac:
            continue
        for tcol in set(fac):
            cnt = sum(1 for t in fac if t == tcol)
            for row in range(-1, 5):
                if can_place_on_row(pb, row, tcol):
                    sc = _eval_draft(board_state, bot_color, "factory", f_idx, tcol, cnt, row, False)
                    options.append((sc, "draft_tiles", {"source": "factory", "factory_idx": f_idx, "tile_color": tcol, "target_row": row}))

    # Enumerate center pool drafts
    center = board_state["center"]
    got_first = "FIRST" in center
    for tcol in set(t for t in center if t in TILE_TYPES):
        cnt = sum(1 for t in center if t == tcol)
        for row in range(-1, 5):
            if can_place_on_row(pb, row, tcol):
                sc = _eval_draft(board_state, bot_color, "center", -1, tcol, cnt, row, got_first)
                options.append((sc, "draft_tiles", {"source": "center", "tile_color": tcol, "target_row": row}))

    if not options:
        return None

    if difficulty == "easy":
        # Prefer non-floor if available, mostly random
        non_floor = [o for o in options if o[2]["target_row"] != -1]
        picked = random.choice(non_floor or options)
        return (picked[1], picked[2])

    options.sort(key=lambda x: x[0], reverse=True)
    if difficulty == "medium" and len(options) > 2:
        # Pick top 1–2 slightly varied so medium feels natural
        top_sc = options[0][0]
        near = [o for o in options[:3] if o[0] >= top_sc - 1.5]
        picked = random.choice(near)
        return (picked[1], picked[2])

    return (options[0][1], options[0][2])
