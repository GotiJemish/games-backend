import copy
import random
from typing import Any, Dict, List, Optional, Tuple

from .map_data import (
    CLUE_COLORS,
    ROOM_DEFS,
    ROOMS,
    SECRET_PASSAGES,
    START_POSITIONS,
    SUSPECTS,
    WEAPONS,
    card_label,
    get_reachable_targets,
)


def _next_active_color(state: Dict[str, Any], after_color: str) -> Optional[str]:
    order = state["turn_order"]
    eliminated = set(state.get("eliminated", []))
    idx = order.index(after_color)
    for offset in range(1, len(order) + 1):
        cand = order[(idx + offset) % len(order)]
        if cand not in eliminated:
            return cand
    return None


def initialize_board(active_colors: Optional[List[str]] = None, difficulty: str = "medium") -> Dict[str, Any]:
    colors = [c for c in (active_colors or ["SCARLET", "MUSTARD", "PEACOCK"]) if c in CLUE_COLORS]
    if len(colors) < 2:
        colors = ["SCARLET", "MUSTARD"]

    sol_suspect = random.choice(SUSPECTS)
    sol_weapon = random.choice(WEAPONS)
    sol_room = random.choice(ROOMS)

    deck = (
        [s for s in SUSPECTS if s != sol_suspect]
        + [w for w in WEAPONS if w != sol_weapon]
        + [r for r in ROOMS if r != sol_room]
    )
    random.shuffle(deck)

    hands: Dict[str, List[str]] = {c: [] for c in colors}
    for idx, card in enumerate(deck):
        hands[colors[idx % len(colors)]].append(card)

    cards_seen: Dict[str, List[str]] = {c: list(hands[c]) for c in colors}

    tokens: Dict[str, Dict[str, Any]] = {}
    for s in SUSPECTS:
        sr, sc = START_POSITIONS[s]
        tokens[s] = {"row": sr, "col": sc, "room": None, "summoned": False}

    return {
        "solution": {"suspect": sol_suspect, "weapon": sol_weapon, "room": sol_room},
        "hands": hands,
        "cards_seen": cards_seen,
        "turn_order": list(colors),
        "eliminated": [],
        "tokens": tokens,
        "phase": "move",
        "last_roll": None,
        "steps_left": 0,
        "reachable_cells": [],
        "reachable_rooms": [],
        "pending_disprove": None,
        "last_suggestion": None,
        "disproof_event": None,
        "disproof_log": [],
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
    if color not in state["turn_order"]:
        return board_state, False, "Player not in this Clue game.", None

    phase = state.get("phase", "move")
    eliminated = set(state.get("eliminated", []))
    tokens = state["tokens"]

    if phase == "finished":
        return board_state, False, "The case has already been closed.", None

    # Disproof action comes from pending_disprove.disprover (even if eliminated from turning!)
    if action_type == "disprove_suggestion":
        pending = state.get("pending_disprove")
        if phase != "disprove" or not pending:
            return board_state, False, "No suggestion is awaiting disproof.", None
        if color != pending["disprover"]:
            return board_state, False, "Only the active disprover can reveal a card.", None
        card = str(payload.get("card", "")).upper()
        if card not in pending["matching"]:
            return board_state, False, "Select one of your matching cards to reveal.", None

        suggester = pending["suggester"]
        if card not in state["cards_seen"][suggester]:
            state["cards_seen"][suggester].append(card)

        state["disproof_event"] = {
            "suggester": suggester,
            "disprover": color,
            "card": card,
        }
        state["disproof_log"].append(f"{card_label(color)} showed a card to {card_label(suggester)}.")
        state["disproof_log"] = state["disproof_log"][-20:]
        state["pending_disprove"] = None
        state["phase"] = "post_suggest"
        return state, True, f"{card_label(color)} discreetly showed a card to {card_label(suggester)}.", suggester

    if color in eliminated:
        return board_state, False, "Eliminated detectives can only disprove suggestions.", None

    if action_type == "roll_dice":
        if phase != "move" or state.get("last_roll") is not None:
            return board_state, False, "Cannot roll dice right now.", None
        d1, d2 = random.randint(1, 6), random.randint(1, 6)
        steps = d1 + d2
        cells, rooms = get_reachable_targets(tokens, color, steps)
        state["last_roll"] = [d1, d2]
        state["steps_left"] = steps
        state["reachable_cells"] = cells
        state["reachable_rooms"] = rooms
        if not cells and not rooms:
            state["phase"] = "post_suggest"
            return state, True, f"{card_label(color)} rolled {d1}+{d2}={steps}, but all paths are blocked!", None
        return state, True, f"{card_label(color)} rolled {d1} + {d2} = {steps}.", None

    if action_type == "move_to":
        if phase != "move" or state.get("last_roll") is None:
            return board_state, False, "Roll the dice before moving.", None
        target_room = payload.get("room")
        if target_room is not None:
            room_id = str(target_room).upper()
            if room_id not in state["reachable_rooms"]:
                return board_state, False, f"{card_label(room_id)} is out of range this roll.", None
            cr, cc = ROOM_DEFS[room_id]["center"]
            tokens[color] = {"row": cr, "col": cc, "room": room_id, "summoned": False}
            state["last_roll"] = None
            state["steps_left"] = 0
            state["reachable_cells"] = []
            state["reachable_rooms"] = []
            state["phase"] = "suggest"
            return state, True, f"{card_label(color)} entered the {card_label(room_id)}.", None

        row = payload.get("row")
        col = payload.get("col")
        if row is None or col is None:
            return board_state, False, "Select a destination corridor cell or room.", None
        pair = [int(row), int(col)]
        if pair not in state["reachable_cells"]:
            return board_state, False, "That corridor square is not reachable.", None
        tokens[color] = {"row": pair[0], "col": pair[1], "room": None, "summoned": False}
        state["last_roll"] = None
        state["steps_left"] = 0
        state["reachable_cells"] = []
        state["reachable_rooms"] = []
        state["phase"] = "post_suggest"
        return state, True, f"{card_label(color)} moved into the mansion corridor.", None

    if action_type == "secret_passage":
        if phase != "move" or state.get("last_roll") is not None:
            return board_state, False, "Secret passages can only be used at the start of your move.", None
        cur_room = tokens[color].get("room")
        if cur_room not in SECRET_PASSAGES:
            return board_state, False, "No secret passage in this room.", None
        dest_room = SECRET_PASSAGES[cur_room]
        cr, cc = ROOM_DEFS[dest_room]["center"]
        tokens[color] = {"row": cr, "col": cc, "room": dest_room, "summoned": False}
        state["phase"] = "suggest"
        return state, True, f"{card_label(color)} took the secret passage from {card_label(cur_room)} to {card_label(dest_room)}!", None

    if action_type == "make_suggestion":
        cur_room = tokens[color].get("room")
        can_suggest = (phase == "suggest") or (
            phase == "move" and state.get("last_roll") is None and bool(tokens[color].get("summoned")) and cur_room is not None
        )
        if not can_suggest or not cur_room:
            return board_state, False, "Must enter or be inside a room to make a suggestion.", None

        suspect = str(payload.get("suspect", "")).upper()
        weapon = str(payload.get("weapon", "")).upper()
        if suspect not in SUSPECTS or weapon not in WEAPONS:
            return board_state, False, "Choose a valid suspect and weapon.", None

        # Pull named suspect into the room
        cr, cc = ROOM_DEFS[cur_room]["center"]
        tokens[suspect] = {"row": cr, "col": cc, "room": cur_room, "summoned": True}
        tokens[color]["summoned"] = False

        sug_info = {"suggester": color, "suspect": suspect, "weapon": weapon, "room": cur_room}
        state["last_suggestion"] = sug_info

        # Clockwise scan across all opponents (including eliminated players) for matching cards
        order = state["turn_order"]
        idx = order.index(color)
        disprover = None
        matching: List[str] = []
        for offset in range(1, len(order)):
            cand = order[(idx + offset) % len(order)]
            hand = state["hands"].get(cand, [])
            matches = [c for c in (suspect, weapon, cur_room) if c in hand]
            if matches:
                disprover = cand
                matching = matches
                break

        base_msg = (
            f"{card_label(color)} suggested {card_label(suspect)} with the {card_label(weapon)} "
            f"in the {card_label(cur_room)}."
        )
        if disprover:
            state["phase"] = "disprove"
            state["pending_disprove"] = {
                "suggester": color,
                "disprover": disprover,
                "suspect": suspect,
                "weapon": weapon,
                "room": cur_room,
                "matching": matching,
            }
            return state, True, f"{base_msg} Waiting for {card_label(disprover)} to respond.", disprover

        state["pending_disprove"] = None
        state["disproof_event"] = {"suggester": color, "disprover": None, "card": None}
        state["disproof_log"].append(f"No detective could disprove {card_label(color)}'s suggestion.")
        state["disproof_log"] = state["disproof_log"][-20:]
        state["phase"] = "post_suggest"
        return state, True, f"{base_msg} No one could disprove it!", None

    if action_type == "make_accusation":
        if phase not in ("move", "suggest", "post_suggest"):
            return board_state, False, "Cannot make an accusation while awaiting disproof.", None
        suspect = str(payload.get("suspect", "")).upper()
        weapon = str(payload.get("weapon", "")).upper()
        room = str(payload.get("room", "")).upper()
        if suspect not in SUSPECTS or weapon not in WEAPONS or room not in ROOMS:
            return board_state, False, "Select a suspect, weapon, and room.", None

        sol = state["solution"]
        acc_msg = f"{card_label(color)} accused {card_label(suspect)} with the {card_label(weapon)} in the {card_label(room)}."
        if suspect == sol["suspect"] and weapon == sol["weapon"] and room == sol["room"]:
            state["winner"] = color
            state["phase"] = "finished"
            state["last_roll"] = None
            state["reachable_cells"] = []
            state["reachable_rooms"] = []
            return state, True, f"{acc_msg} CASE SOLVED! {card_label(color)} wins!", None

        state["eliminated"].append(color)
        alive = [c for c in state["turn_order"] if c not in state["eliminated"]]
        if len(alive) == 1:
            last_detective = alive[0]
            state["winner"] = last_detective
            state["phase"] = "finished"
            return state, True, f"{acc_msg} Wrong! {card_label(color)} is eliminated. {card_label(last_detective)} wins the case!", None
        if not alive:
            state["phase"] = "finished"
            return state, True, f"{acc_msg} Wrong! All detectives eliminated.", None

        next_col = _next_active_color(state, color)
        state["phase"] = "move"
        state["last_roll"] = None
        state["steps_left"] = 0
        state["reachable_cells"] = []
        state["reachable_rooms"] = []
        return state, True, f"{acc_msg} False accusation — {card_label(color)} is eliminated from active play!", next_col

    if action_type == "end_turn":
        if phase not in ("suggest", "post_suggest", "move"):
            return board_state, False, "Finish resolving disproof before ending turn.", None
        if phase == "move" and state.get("last_roll") is not None and (state["reachable_cells"] or state["reachable_rooms"]):
            return board_state, False, "Complete your rolled move first.", None

        tokens[color]["summoned"] = False
        next_col = _next_active_color(state, color)
        state["phase"] = "move"
        state["last_roll"] = None
        state["steps_left"] = 0
        state["reachable_cells"] = []
        state["reachable_rooms"] = []
        return state, True, f"{card_label(color)} ended their turn.", next_col

    return board_state, False, f"Unknown Clue action: {action_type}", None
