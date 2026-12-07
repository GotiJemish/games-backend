import random
from typing import Any, Dict, Optional, Tuple

from .scenario import MERCENARY_CLASSES, hex_dist, reachable_hexes, shortest_step_toward


def _card_info(color: str, card_id: str) -> Optional[Dict[str, Any]]:
    for c in MERCENARY_CLASSES[color]["cards"]:
        if c["id"] == card_id:
            return c
    return None


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    phase = board_state.get("phase")
    merc = board_state["mercenaries"].get(bot_color)
    if not merc or merc["exhausted"] or phase == "finished":
        return None

    enemies = [m for m in board_state["monsters"].values() if m["hp"] > 0]
    closed_doors = [
        k for k, t in board_state["tiles"].items() if t["terrain"] == "DOOR" and not t["open"]
    ]

    if phase == "select_cards":
        hand = list(merc["hand"])
        discard = list(merc["discard"])
        if len(hand) < 2:
            if len(discard) >= 2:
                return ("long_rest", {}) if merc["hp"] <= merc["max_hp"] // 2 else ("short_rest", {})
            return ("long_rest", {})

        if merc["hp"] <= max(2, merc["max_hp"] // 3) and len(discard) >= 2 and difficulty != "easy":
            return ("long_rest", {})

        # Score pairs on hand
        scored = []
        for cid in hand:
            cdef = _card_info(bot_color, cid)
            if not cdef:
                continue
            val = cdef["top"].get("value", 1) + cdef["bottom"].get("value", 1)
            if cdef["top"].get("loss"):
                val += 1 if difficulty == "hard" and len(enemies) >= 2 else -1
            scored.append((val, -cdef["init"], cid))
        scored.sort(reverse=True)
        if difficulty == "easy":
            chosen = random.sample(hand, 2)
        else:
            chosen = [scored[0][2], scored[1][2]]
        return ("select_cards", {"card1_id": chosen[0], "card2_id": chosen[1], "initiative_card_id": chosen[0]})

    if phase == "play_turn":
        remaining = [cid for cid in merc["selected_cards"] if cid not in merc["used_card_ids"]]
        if not remaining or (merc["top_used"] and merc["bottom_used"]):
            return ("end_turn", {})

        # Prefer Bottom move first if enemies are far away, otherwise Top attack if enemy already in range
        enemy_coords = [(m["q"], m["r"], m["hp"]) for m in enemies]
        goal_coords = [(eq, er) for eq, er, _ in enemy_coords]
        if not goal_coords and closed_doors:
            for dk in closed_doors:
                qs, rs = dk.split(",")
                goal_coords.append((int(qs), int(rs)))

        min_enemy_dist = (
            min(hex_dist(merc["q"], merc["r"], eq, er) for eq, er, _ in enemy_coords)
            if enemy_coords
            else 99
        )

        # Try top attack if in range
        if not merc["top_used"]:
            for cid in remaining:
                cdef = _card_info(bot_color, cid)
                if not cdef:
                    continue
                top = cdef["top"]
                if top["kind"] == "attack":
                    rng = top.get("range", 1)
                    hits = [m for m in enemies if hex_dist(merc["q"], merc["r"], m["q"], m["r"]) <= rng]
                    if hits:
                        target = min(hits, key=lambda x: x["hp"])
                        return ("play_half", {
                            "card_id": cid,
                            "half": "top",
                            "mode": "card",
                            "target_q": target["q"],
                            "target_r": target["r"],
                        })
                elif top["kind"] in ("heal", "shield") and merc["hp"] < merc["max_hp"]:
                    return ("play_half", {"card_id": cid, "half": "top", "mode": "card"})
                elif top["kind"] == "recover_lost" and len(merc["lost"]) >= 2:
                    return ("play_half", {"card_id": cid, "half": "top", "mode": "card"})

        # Try bottom move toward enemies or closed doors
        if not merc["bottom_used"]:
            cid = remaining[0]
            cdef = _card_info(bot_color, cid)
            bot = cdef["bottom"] if cdef else {"kind": "move", "value": 2}
            if bot["kind"] == "move" and goal_coords:
                step = shortest_step_toward(
                    board_state,
                    merc["q"],
                    merc["r"],
                    goal_coords,
                    bot.get("value", 2),
                    jump=bool(bot.get("jump")),
                    is_monster=False,
                )
                if step:
                    return ("play_half", {
                        "card_id": cid,
                        "half": "bottom",
                        "mode": "card",
                        "target_q": step[0],
                        "target_r": step[1],
                    })
            if bot["kind"] in ("heal", "shield", "loot"):
                return ("play_half", {"card_id": cid, "half": "bottom", "mode": "card"})
            if goal_coords:
                step = shortest_step_toward(board_state, merc["q"], merc["r"], goal_coords, 2, jump=False, is_monster=False)
                if step:
                    return ("play_half", {
                        "card_id": cid,
                        "half": "bottom",
                        "mode": "basic",
                        "target_q": step[0],
                        "target_r": step[1],
                    })

        # Fallback: Basic Attack 2 if top unused and melee adjacent
        if not merc["top_used"] and remaining:
            hits = [m for m in enemies if hex_dist(merc["q"], merc["r"], m["q"], m["r"]) <= 1]
            if hits:
                target = min(hits, key=lambda x: x["hp"])
                return ("play_half", {
                    "card_id": remaining[0],
                    "half": "top",
                    "mode": "basic",
                    "target_q": target["q"],
                    "target_r": target["r"],
                })
            # Or heal if hurt
            for cid in remaining:
                cdef = _card_info(bot_color, cid)
                if cdef and cdef["top"]["kind"] in ("heal", "shield", "loot"):
                    return ("play_half", {"card_id": cid, "half": "top", "mode": "card"})

        return ("end_turn", {})

    return None
