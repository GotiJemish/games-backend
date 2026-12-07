import random
from typing import Any, Dict, List, Optional, Tuple
from .logic import _find_valid_card_set
from .map_data import TERRITORIES, are_connected_owned


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    phase = board_state.get("phase", "reinforce")
    terr = board_state["territories"]
    diff = (difficulty or "medium").lower()

    if phase == "reinforce":
        cards = board_state["players"][bot_color]["cards"]
        card_set = _find_valid_card_set(cards)
        if card_set and (len(cards) >= 5 or diff != "easy"):
            return "trade_cards", {"indices": card_set}

        rem = int(board_state.get("reinforcements", 0))
        if rem <= 0:
            return None

        own_terrs = [t for t in terr if t["owner"] == bot_color]
        if not own_terrs:
            return None

        def border_score(t: Dict[str, Any]) -> float:
            tid = t["id"]
            enemies = [terr[nid] for nid in TERRITORIES[tid]["neighbors"] if terr[nid]["owner"] != bot_color]
            if not enemies:
                return -10.0
            min_enemy = min(e["troops"] for e in enemies)
            return len(enemies) * 2.0 + max(0, t["troops"] - min_enemy) + (5.0 if diff == "hard" else 0.0)

        own_terrs.sort(key=border_score, reverse=True)
        target = own_terrs[0] if diff != "easy" else random.choice(own_terrs)
        deploy = rem if diff == "hard" else min(rem, max(1, rem // 2 if rem > 2 else rem))
        return "place_troops", {"territory_id": target["id"], "amount": deploy}

    if phase == "occupy":
        occ = board_state.get("pending_occupy")
        if not occ:
            return None
        from_id = occ["from_id"]
        has_enemy_from = any(terr[nid]["owner"] != bot_color for nid in TERRITORIES[from_id]["neighbors"])
        amount = occ["min_troops"] if (has_enemy_from and diff != "easy") else occ["max_troops"]
        return "occupy", {"amount": amount}

    if phase == "attack":
        candidates: List[Tuple[float, int, int, int]] = []
        min_advantage = 1 if diff == "easy" else (2 if diff == "medium" else 2)
        for t in terr:
            if t["owner"] != bot_color or t["troops"] < 2:
                continue
            for nid in TERRITORIES[t["id"]]["neighbors"]:
                enemy = terr[nid]
                if enemy["owner"] == bot_color:
                    continue
                diff_troops = t["troops"] - enemy["troops"]
                if diff_troops >= min_advantage or (diff == "hard" and enemy["troops"] == 1 and t["troops"] >= 3):
                    dice = min(3, t["troops"] - 1)
                    candidates.append((float(diff_troops), t["id"], nid, dice))

        if candidates:
            candidates.sort(reverse=True)
            _, f_id, t_id, dice = candidates[0] if diff != "easy" else random.choice(candidates)
            return "attack", {"from_id": f_id, "to_id": t_id, "dice": dice}

        return "end_attack", {}

    if phase == "fortify":
        # Move surplus interior troops to a border territory
        if diff != "easy":
            interior_sources = [
                t for t in terr
                if t["owner"] == bot_color and t["troops"] > 1
                and all(terr[nid]["owner"] == bot_color for nid in TERRITORIES[t["id"]]["neighbors"])
            ]
            border_targets = [
                t for t in terr
                if t["owner"] == bot_color
                and any(terr[nid]["owner"] != bot_color for nid in TERRITORIES[t["id"]]["neighbors"])
            ]
            interior_sources.sort(key=lambda t: t["troops"], reverse=True)
            border_targets.sort(key=lambda t: t["troops"])
            for src in interior_sources:
                for dst in border_targets:
                    if are_connected_owned(terr, bot_color, src["id"], dst["id"]):
                        return "fortify", {"from_id": src["id"], "to_id": dst["id"], "amount": src["troops"] - 1}
        return "end_turn", {}

    return "end_turn", {}
