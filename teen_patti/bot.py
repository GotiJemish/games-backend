import random
from typing import Any, Dict, Optional, Tuple
from .logic import evaluate_hand, get_bet_cost


def get_bot_action(
    board_state: Dict[str, Any],
    seat: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    if board_state.get("phase") != "playing" or board_state.get("turn_seat") != seat:
        return None

    packed = set(board_state.get("packed", []))
    active = [s for s in board_state.get("seats", []) if s not in packed]
    if seat not in active:
        return None

    is_seen = bool(board_state.get("seen", {}).get(seat, False))
    stake = int(board_state.get("current_stake", 10))
    chips = int(board_state.get("chips", {}).get(seat, 0))
    hand = board_state.get("hands", {}).get(seat, [])

    # Early blind play variety
    if not is_seen:
        peek_chance = 0.35 if difficulty == "easy" else (0.55 if difficulty == "medium" else 0.72)
        if stake >= 40 or len(active) == 2 or random.random() < peek_chance:
            return ("see_cards", {})
        if len(active) == 2 and stake >= 40 and random.random() < 0.35:
            return ("show", {})
        return ("bet", {})

    cat, tb, _ = evaluate_hand(hand)

    my_contrib = int(board_state.get("contributions", {}).get(seat, 0))

    if difficulty == "easy":
        if len(active) == 2 and (stake >= 20 or chips == 0 or random.random() < 0.45):
            return ("show", {})
        if (cat == 1 and stake >= 40 and random.random() < 0.65) or (my_contrib >= 140 and cat < 3):
            return ("pack", {})
        if len(active) >= 3 and stake >= 40 and random.random() < 0.35:
            seats = board_state.get("seats", [])
            idx = seats.index(seat)
            for off in range(1, len(seats)):
                prev_s = seats[(idx - off) % len(seats)]
                if prev_s not in packed and prev_s != seat:
                    if board_state.get("seen", {}).get(prev_s):
                        return ("sideshow", {})
                    break
        if stake <= 20 and random.random() < 0.3:
            return ("raise", {})
        return ("bet", {})

    # Medium / Hard heuristic evaluation
    strong_hand = cat >= 3 or (cat == 2 and tb[0] >= 10)
    monster_hand = cat >= 4

    if len(active) == 2:
        if chips == 0 or stake >= 80 or my_contrib >= 120 or (not strong_hand and stake >= 20):
            if cat == 1 and tb[0] < 11 and stake >= 80:
                return ("pack", {})
            return ("show", {})
        if (monster_hand or (strong_hand and random.random() < 0.35)) and stake <= 40 and chips >= get_bet_cost(board_state, seat, is_raise=True):
            return ("raise", {})
        if random.random() < 0.3:
            return ("show", {})
        return ("bet", {})

    # 3+ active players
    if cat == 1 and stake >= 40 and tb[0] < 12:
        return ("pack", {})
    if cat == 1 and (stake >= 80 or my_contrib >= 120):
        return ("pack", {})
    if cat == 2 and tb[0] < 9 and stake >= 80:
        return ("pack", {})
    if my_contrib >= 200 and cat < 3:
        return ("pack", {})

    if (monster_hand or (strong_hand and random.random() < 0.32)) and stake <= 40 and chips >= get_bet_cost(board_state, seat, is_raise=True):
        return ("raise", {})

    if len(active) >= 3 and (cat >= 3 or stake >= 40) and stake >= 20 and random.random() < 0.38:
        # Check if previous active player is seen
        seats = board_state.get("seats", [])
        idx = seats.index(seat)
        for off in range(1, len(seats)):
            prev_s = seats[(idx - off) % len(seats)]
            if prev_s not in packed and prev_s != seat:
                if board_state.get("seen", {}).get(prev_s):
                    return ("sideshow", {})
                break

    if stake <= 20 and random.random() < 0.2:
        return ("raise", {})

    return ("bet", {})
