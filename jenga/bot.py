import random
from typing import Any

from .tower_physics import (
    compute_block_diagnostics,
    evaluate_tower_stability,
    get_available_top_slots,
    get_extractable_block_ids,
)


def get_bot_action(
    board_state: dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> tuple[str, dict[str, Any]] | None:
    """Choose the next extract or place action for a computer Jenga player."""
    if board_state.get("phase") == "collapsed" or board_state.get("currentTurn") != bot_color:
        return None

    blocks: list[dict[str, Any]] = board_state.get("blocks", [])
    diff = (difficulty or "medium").lower()

    if board_state.get("phase") == "placing" and board_state.get("heldBlock"):
        target_layer, open_slots = get_available_top_slots(blocks)
        if not open_slots:
            return None

        best_slot = open_slots[0]
        if diff == "easy":
            best_slot = random.choice(open_slots)
        else:
            # Test each candidate slot and maximize post-placement stability
            best_score = -1.0
            for slot in open_slots:
                trial = list(blocks) + [{
                    **board_state["heldBlock"],
                    "layer": target_layer,
                    "slot": slot,
                    "jitterX": 0.0,
                    "jitterZ": 0.0,
                    "slideOffset": 0.0,
                }]
                sim = evaluate_tower_stability(trial, extra_wobble=0.02)
                score = sim["stabilityScore"] if sim["stable"] else -10.0
                # Medium slightly prefers center/balance; Hard maximizes exact stability margin
                if slot == 1 and diff == "medium":
                    score += 1.5
                if score > best_score:
                    best_score = score
                    best_slot = slot
        return "place", {"slot": best_slot}

    extractable = get_extractable_block_ids(blocks)
    if not extractable:
        return None

    diags = compute_block_diagnostics(blocks)
    candidates = []
    for bid in extractable:
        d = diags.get(bid, {})
        candidates.append((bid, float(d.get("postStability", 0.0)), bool(d.get("safeAfterPull", False))))

    safe = [c for c in candidates if c[2]]
    pool = safe if safe else candidates

    if diff == "easy":
        chosen = random.choice(pool if random.random() < 0.72 else candidates)
        precision = round(random.uniform(0.55, 0.85), 2)
    elif diff == "medium":
        pool.sort(key=lambda item: item[1], reverse=True)
        top_k = pool[: max(1, min(6, len(pool)))]
        chosen = random.choice(top_k)
        precision = round(random.uniform(0.76, 0.94), 2)
    else:
        pool.sort(key=lambda item: item[1], reverse=True)
        top_k = pool[: max(1, min(3, len(pool)))]
        chosen = random.choice(top_k)
        precision = round(random.uniform(0.88, 0.99), 2)

    return "extract", {"blockId": chosen[0], "precision": precision}
