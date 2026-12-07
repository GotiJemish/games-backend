import copy
import random
from typing import Any, Dict, List, Optional, Tuple
from .map_data import (
    CONTINENTS,
    RISK_COLORS,
    TERRITORIES,
    are_connected_owned,
    calc_reinforcements,
)

CARD_TYPES = ["infantry", "cavalry", "artillery"]


def _set_bonus_for_index(trade_count: int) -> int:
    table = [4, 6, 8, 10, 12, 15]
    if trade_count < len(table):
        return table[trade_count]
    return 15 + (trade_count - 5) * 5


def _find_valid_card_set(cards: List[Dict[str, Any]]) -> Optional[List[int]]:
    """Return 3 indices forming a valid Risk set if available."""
    if len(cards) < 3:
        return None
    by_type: Dict[str, List[int]] = {"infantry": [], "cavalry": [], "artillery": [], "wild": []}
    for i, c in enumerate(cards):
        by_type.setdefault(c["type"], []).append(i)

    # Check 3 of one type (including wilds)
    for ctype in CARD_TYPES:
        pool = by_type[ctype] + by_type["wild"]
        if len(pool) >= 3:
            return pool[:3]

    # Check 1 of each (using wilds to fill gaps)
    chosen: List[int] = []
    wilds = list(by_type["wild"])
    for ctype in CARD_TYPES:
        if by_type[ctype]:
            chosen.append(by_type[ctype][0])
        elif wilds:
            chosen.append(wilds.pop())
        else:
            chosen = []
            break
    if len(chosen) == 3:
        return chosen
    return None


def _alive_colors(state: Dict[str, Any]) -> List[str]:
    owned_counts = {c: 0 for c in state["turn_order"]}
    for t in state["territories"]:
        if t["owner"] in owned_counts:
            owned_counts[t["owner"]] += 1
    return [c for c in state["turn_order"] if owned_counts[c] > 0]


def initialize_board(active_colors: Optional[List[str]] = None, difficulty: str = "medium") -> Dict[str, Any]:
    colors = [c for c in (active_colors or ["RED", "BLUE"]) if c in RISK_COLORS]
    if not colors:
        colors = ["RED", "BLUE"]

    starting_armies_map = {2: 36, 3: 35, 4: 30, 5: 25, 6: 20}
    total_per_player = starting_armies_map.get(len(colors), 30)

    shuffled_ids = list(range(len(TERRITORIES)))
    random.shuffle(shuffled_ids)

    terr_state: List[Dict[str, Any]] = [
        {"id": t["id"], "owner": colors[0], "troops": 1} for t in TERRITORIES
    ]
    counts = {c: 0 for c in colors}
    for idx, tid in enumerate(shuffled_ids):
        owner = colors[idx % len(colors)]
        terr_state[tid]["owner"] = owner
        terr_state[tid]["troops"] = 1
        counts[owner] += 1

    # Distribute remaining starting armies across each player's territories
    for c in colors:
        owned = [t["id"] for t in terr_state if t["owner"] == c]
        extra = max(0, total_per_player - len(owned))
        for _ in range(extra):
            tid = random.choice(owned)
            terr_state[tid]["troops"] += 1

    deck = [{"territory_id": t["id"], "type": CARD_TYPES[t["id"] % 3]} for t in TERRITORIES]
    deck.append({"territory_id": None, "type": "wild"})
    deck.append({"territory_id": None, "type": "wild"})
    random.shuffle(deck)

    first_color = colors[0]
    first_reinf = calc_reinforcements(terr_state, first_color)

    players = {c: {"cards": []} for c in colors}

    return {
        "territories": terr_state,
        "players": players,
        "turn_order": list(colors),
        "phase": "reinforce",
        "reinforcements": first_reinf,
        "conquered_this_turn": False,
        "pending_occupy": None,
        "last_battle": None,
        "card_deck": deck,
        "sets_traded": 0,
        "difficulty": difficulty,
        "winner": None,
    }


def make_action(
    board_state: Dict[str, Any],
    color: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    state = copy.deepcopy(board_state)
    payload = payload or {}
    if color not in state["players"]:
        return board_state, False, "Player not in this Risk game.", None

    phase = state.get("phase", "reinforce")
    terr = state["territories"]

    if action_type == "trade_cards":
        if phase != "reinforce":
            return board_state, False, "Cards can only be traded during Reinforce phase.", None
        cards = state["players"][color]["cards"]
        indices = payload.get("indices")
        if indices is None:
            indices = _find_valid_card_set(cards)
        if not indices or len(indices) != 3 or len(set(indices)) != 3:
            return board_state, False, "Select 3 cards forming a valid matching or mixed set.", None
        if any(i < 0 or i >= len(cards) for i in indices):
            return board_state, False, "Invalid card indices.", None

        selected = [cards[i] for i in indices]
        types = [c["type"] for c in selected if c["type"] != "wild"]
        valid = len(set(types)) <= 1 or len(set(types)) == len(types)
        if not valid:
            return board_state, False, "Invalid card combination (need 3 same or 1 of each).", None

        bonus = _set_bonus_for_index(state["sets_traded"])
        state["sets_traded"] += 1
        state["reinforcements"] += bonus

        # +2 bonus troops if holding a matching territory
        terr_bonus = 0
        for c in selected:
            tid = c.get("territory_id")
            if tid is not None and terr[tid]["owner"] == color:
                terr[tid]["troops"] += 2
                terr_bonus = 2
                break

        for i in sorted(indices, reverse=True):
            used = cards.pop(i)
            state["card_deck"].insert(0, used)

        extra = " (+2 territory bonus!)" if terr_bonus else ""
        return state, True, f"{color} traded a card set for +{bonus} troops{extra}.", None

    if action_type == "place_troops":
        if phase != "reinforce":
            return board_state, False, "Not in Reinforce phase.", None
        cards = state["players"][color]["cards"]
        if len(cards) >= 5:
            return board_state, False, "You hold 5+ cards; trade a set first.", None

        tid = payload.get("territory_id")
        amount = int(payload.get("amount", 1))
        if tid is None or not (0 <= int(tid) < len(TERRITORIES)):
            return board_state, False, "Invalid territory.", None
        tid = int(tid)
        if terr[tid]["owner"] != color:
            return board_state, False, "You can only reinforce your own territories.", None
        if amount < 1 or amount > state["reinforcements"]:
            return board_state, False, "Invalid troop count.", None

        terr[tid]["troops"] += amount
        state["reinforcements"] -= amount
        msg = f"{color} deployed +{amount} troop(s) to {TERRITORIES[tid]['name']}."
        if state["reinforcements"] == 0:
            state["phase"] = "attack"
            msg += " Attack phase begins!"
        return state, True, msg, None

    if action_type == "attack":
        if phase != "attack":
            return board_state, False, "Not in Attack phase.", None
        from_id = payload.get("from_id")
        to_id = payload.get("to_id")
        if from_id is None or to_id is None:
            return board_state, False, "Select attacking and defending territories.", None
        from_id, to_id = int(from_id), int(to_id)
        if not (0 <= from_id < 42 and 0 <= to_id < 42):
            return board_state, False, "Invalid territory coordinates.", None
        if terr[from_id]["owner"] != color or terr[to_id]["owner"] == color:
            return board_state, False, "Must attack an enemy territory from your own territory.", None
        if to_id not in TERRITORIES[from_id]["neighbors"]:
            return board_state, False, "Territories are not adjacent.", None
        if terr[from_id]["troops"] < 2:
            return board_state, False, "Need at least 2 troops to attack.", None

        max_att_dice = min(3, terr[from_id]["troops"] - 1)
        att_dice_cnt = int(payload.get("dice", max_att_dice))
        att_dice_cnt = max(1, min(max_att_dice, att_dice_cnt))
        def_color = terr[to_id]["owner"]
        def_dice_cnt = min(2, terr[to_id]["troops"])

        att_rolls = sorted([random.randint(1, 6) for _ in range(att_dice_cnt)], reverse=True)
        def_rolls = sorted([random.randint(1, 6) for _ in range(def_dice_cnt)], reverse=True)

        att_loss = 0
        def_loss = 0
        for a_val, d_val in zip(att_rolls, def_rolls):
            if a_val > d_val:
                def_loss += 1
            else:
                att_loss += 1

        terr[from_id]["troops"] -= att_loss
        terr[to_id]["troops"] -= def_loss
        state["last_battle"] = {
            "from": TERRITORIES[from_id]["name"],
            "to": TERRITORIES[to_id]["name"],
            "att_rolls": att_rolls,
            "def_rolls": def_rolls,
            "att_loss": att_loss,
            "def_loss": def_loss,
            "captured": False,
        }

        if terr[to_id]["troops"] <= 0:
            terr[to_id]["owner"] = color
            terr[to_id]["troops"] = 0
            state["conquered_this_turn"] = True
            state["last_battle"]["captured"] = True

            # Check elimination
            def_remaining = sum(1 for t in terr if t["owner"] == def_color)
            elim_msg = ""
            if def_remaining == 0:
                stolen_cards = state["players"][def_color]["cards"]
                state["players"][color]["cards"].extend(stolen_cards)
                state["players"][def_color]["cards"] = []
                elim_msg = f" {def_color} eliminated!"

            alive = _alive_colors(state)
            if len(alive) == 1:
                terr[to_id]["troops"] = min(att_dice_cnt, terr[from_id]["troops"] - 1)
                terr[from_id]["troops"] -= terr[to_id]["troops"]
                state["winner"] = color
                return state, True, f"{color} conquered {TERRITORIES[to_id]['name']} and achieved World Domination!", None

            min_move = min(att_dice_cnt, terr[from_id]["troops"] - 1)
            max_move = terr[from_id]["troops"] - 1
            if min_move == max_move:
                terr[from_id]["troops"] -= min_move
                terr[to_id]["troops"] = min_move
                msg = f"{color} captured {TERRITORIES[to_id]['name']}!{elim_msg}"
            else:
                state["phase"] = "occupy"
                state["pending_occupy"] = {
                    "from_id": from_id,
                    "to_id": to_id,
                    "min_troops": min_move,
                    "max_troops": max_move,
                }
                msg = f"{color} captured {TERRITORIES[to_id]['name']}! Choose troops to occupy.{elim_msg}"
            return state, True, msg, None

        msg = (
            f"{color} attacked {TERRITORIES[to_id]['name']} ({att_rolls} vs {def_rolls}): "
            f"Attacker -{att_loss}, Defender -{def_loss}."
        )
        return state, True, msg, None

    if action_type == "occupy":
        if phase != "occupy" or not state.get("pending_occupy"):
            return board_state, False, "No conquest waiting for occupation.", None
        occ = state["pending_occupy"]
        amount = int(payload.get("amount", occ["min_troops"]))
        if amount < occ["min_troops"] or amount > occ["max_troops"]:
            return board_state, False, f"Choose between {occ['min_troops']} and {occ['max_troops']} troops.", None
        terr[occ["from_id"]]["troops"] -= amount
        terr[occ["to_id"]]["troops"] = amount
        state["pending_occupy"] = None
        state["phase"] = "attack"
        return state, True, f"{color} moved {amount} troop(s) into {TERRITORIES[occ['to_id']]['name']}.", None

    if action_type == "end_attack":
        if phase != "attack":
            return board_state, False, "Not in Attack phase.", None
        state["phase"] = "fortify"
        return state, True, f"{color} entered Fortify phase.", None

    if action_type == "fortify":
        if phase != "fortify":
            return board_state, False, "Not in Fortify phase.", None
        from_id = int(payload.get("from_id", -1))
        to_id = int(payload.get("to_id", -1))
        amount = int(payload.get("amount", 0))
        if not (0 <= from_id < 42 and 0 <= to_id < 42):
            return board_state, False, "Invalid territories for fortify.", None
        if not are_connected_owned(terr, color, from_id, to_id):
            return board_state, False, "Territories must be connected through your own lands.", None
        if amount < 1 or amount >= terr[from_id]["troops"]:
            return board_state, False, "Must leave at least 1 troop behind.", None

        terr[from_id]["troops"] -= amount
        terr[to_id]["troops"] += amount
        desc = f"{color} fortified {TERRITORIES[to_id]['name']} with {amount} troop(s) from {TERRITORIES[from_id]['name']}."
        return _finish_turn(state, color, desc)

    if action_type == "end_turn":
        if phase in ("reinforce", "occupy"):
            return board_state, False, "Finish deploying or occupying before ending turn.", None
        return _finish_turn(state, color, f"{color} ended their turn.")

    return board_state, False, f"Unknown Risk action: {action_type}", None


def _finish_turn(state: Dict[str, Any], color: str, prefix_msg: str) -> Tuple[Dict[str, Any], bool, str, str]:
    card_note = ""
    if state.get("conquered_this_turn") and state["card_deck"]:
        drawn = state["card_deck"].pop()
        state["players"][color]["cards"].append(drawn)
        card_note = f" Drew 1 Risk card ({drawn['type']})."

    alive = _alive_colors(state)
    if len(alive) <= 1:
        state["winner"] = alive[0] if alive else color
        return state, True, prefix_msg + card_note, color

    idx = alive.index(color) if color in alive else 0
    next_col = alive[(idx + 1) % len(alive)]
    next_reinf = calc_reinforcements(state["territories"], next_col)

    state["phase"] = "reinforce"
    state["reinforcements"] = next_reinf
    state["conquered_this_turn"] = False
    state["pending_occupy"] = None

    return state, True, f"{prefix_msg}{card_note} {next_col} receives +{next_reinf} reinforcements.", next_col
