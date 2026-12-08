import copy
import random
from typing import Any, Dict, List, Optional, Tuple

from .map_data import (
    CLUEDO_COLORS,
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
    colors = [c for c in (active_colors or ["SCARLET", "MUSTARD", "PEACOCK"]) if c in CLUEDO_COLORS]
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
        "victim": "Dr. Black",
        "mansion": "Tudor Close",
        "solution": {"suspect": sol_suspect, "weapon": sol_weapon, "room": sol_room},
        "hands": hands,
        "cards_seen": cards_seen,
        "turn_order": list(colors),
        "eliminated": [],
        "tokens": tokens,
        "phase": "move",  # "move" | "rolled" | "suggest_or_end" | "disprove" | "finished"
        "last_roll": None,
        "steps_left": 0,
        "reachable_cells": [],
        "reachable_rooms": [],
        "pending_disprove": None,
        "last_suggestion": None,
        "disproof_event": None,
        "disproof_log": ["Dr. Black found at Tudor Close! Investigate the 9 rooms to solve the crime."],
        "difficulty": difficulty,
        "winner": None,
    }


def _finish_move_for(state: Dict[str, Any], color: str, logs: List[str], msg: str) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    nxt = _next_active_color(state, color)
    state["phase"] = "move"
    state["last_roll"] = None
    state["steps_left"] = 0
    state["reachable_cells"] = []
    state["reachable_rooms"] = []
    state["disproof_log"] = logs[-25:]
    return state, True, msg, nxt


def make_action(
    board_state: Dict[str, Any],
    color: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    state = copy.deepcopy(board_state)
    payload = payload or {}
    logs = list(state.get("disproof_log", []))

    if state.get("phase") == "finished":
        return board_state, False, "Case Closed! Match has ended.", None
    if color not in state["hands"]:
        return board_state, False, "Suspect not active in this Cluedo game.", None
    if color in state.get("eliminated", []):
        return board_state, False, f"{card_label(color)} made a false accusation and is eliminated.", None

    tok = state["tokens"][color]

    if action_type == "roll":
        if state["phase"] != "move":
            return board_state, False, "Already rolled this turn.", None
        d1 = random.randint(1, 6)
        d2 = random.randint(1, 6)
        steps = d1 + d2
        occupied = {
            (t["row"], t["col"])
            for s, t in state["tokens"].items()
            if s != color and t["room"] is None
        }
        cells, rooms = get_reachable_targets(tok["row"], tok["col"], tok["room"], steps, occupied)
        state["last_roll"] = [d1, d2]
        state["steps_left"] = steps
        state["reachable_cells"] = cells
        state["reachable_rooms"] = rooms
        state["phase"] = "rolled"
        msg = f"{card_label(color)} rolled {d1} + {d2} = {steps}."
        logs.append(msg)
        state["disproof_log"] = logs[-25:]
        return state, True, msg, color

    if action_type == "passage":
        if state["phase"] != "move":
            return board_state, False, "Secret passages can only be used before rolling.", None
        cur_room = tok.get("room")
        if not cur_room or cur_room not in SECRET_PASSAGES:
            return board_state, False, "Current room has no Secret Passage.", None
        dest_room = SECRET_PASSAGES[cur_room]
        cr, cc = ROOM_DEFS[dest_room]["center"]
        tok["room"] = dest_room
        tok["row"] = cr
        tok["col"] = cc
        tok["summoned"] = False
        state["phase"] = "suggest_or_end"
        msg = f"{card_label(color)} slipped through a Secret Passage to the {card_label(dest_room)}."
        logs.append(msg)
        state["disproof_log"] = logs[-25:]
        return state, True, msg, color

    if action_type == "move":
        if state["phase"] != "rolled":
            return board_state, False, "Roll the dice before moving.", None
        target_room = payload.get("room")
        if target_room:
            if target_room not in state["reachable_rooms"]:
                return board_state, False, "Room is out of dice range.", None
            cr, cc = ROOM_DEFS[target_room]["center"]
            tok["room"] = target_room
            tok["row"] = cr
            tok["col"] = cc
            tok["summoned"] = False
            state["phase"] = "suggest_or_end"
            state["reachable_cells"] = []
            state["reachable_rooms"] = []
            msg = f"{card_label(color)} entered the {card_label(target_room)}."
            logs.append(msg)
            state["disproof_log"] = logs[-25:]
            return state, True, msg, color

        tr = payload.get("row")
        tc = payload.get("col")
        if tr is None or tc is None:
            return board_state, False, "Pick a highlighted corridor square or Room.", None
        tr, tc = int(tr), int(tc)
        if [tr, tc] not in state["reachable_cells"]:
            return board_state, False, "Hallway square is not reachable.", None
        tok["room"] = None
        tok["row"] = tr
        tok["col"] = tc
        tok["summoned"] = False
        msg = f"{card_label(color)} moved into the hallway."
        logs.append(msg)
        return _finish_move_for(state, color, logs, msg)

    if action_type == "suggest":
        if state["phase"] not in ("move", "suggest_or_end"):
            return board_state, False, "Must be inside a Room to make a Suggestion.", None
        cur_room = tok.get("room")
        if not cur_room:
            return board_state, False, "Move inside one of the 9 rooms first.", None
        if state["phase"] == "move" and not tok.get("summoned"):
            return board_state, False, "Roll or use a Secret Passage to enter a new room first.", None

        sug_sus = str(payload.get("suspect", ""))
        sug_weap = str(payload.get("weapon", ""))
        if sug_sus not in SUSPECTS or sug_weap not in WEAPONS:
            return board_state, False, "Select a valid Suspect and Weapon.", None

        # Summon suggested suspect token cleanly into the room
        cr, cc = ROOM_DEFS[cur_room]["center"]
        state["tokens"][sug_sus] = {"row": cr, "col": cc, "room": cur_room, "summoned": True}
        tok["summoned"] = False
        state["last_suggestion"] = {"by": color, "suspect": sug_sus, "weapon": sug_weap, "room": cur_room}
        msg = f"{card_label(color)} suggests: {card_label(sug_sus)} with the {card_label(sug_weap)} in the {card_label(cur_room)}."
        logs.append(msg)

        # Clockwise secret disproval search
        order = state["turn_order"]
        my_idx = order.index(color)
        sug_cards = [sug_sus, sug_weap, cur_room]
        for off in range(1, len(order)):
            cand_c = order[(my_idx + off) % len(order)]
            matches = [card for card in sug_cards if card in state["hands"][cand_c]]
            if matches:
                state["pending_disprove"] = {
                    "suggester": color,
                    "disprover": cand_c,
                    "matches": matches,
                }
                state["phase"] = "disprove"
                state["disproof_log"] = logs[-25:]
                return state, True, msg, cand_c

        no_msg = f"No one could disprove {card_label(color)}'s suggestion!"
        logs.append(no_msg)
        state["disproof_event"] = {"by": None, "for_player": color, "card": None, "summary": no_msg}
        return _finish_move_for(state, color, logs, no_msg)

    if action_type == "disprove":
        pend = state.get("pending_disprove")
        if state["phase"] != "disprove" or not pend or pend["disprover"] != color:
            return board_state, False, "Not waiting for your disproval.", None
        card = str(payload.get("card", ""))
        if card not in pend["matches"]:
            return board_state, False, "Choose one of your matching clue cards.", None

        sug_p = pend["suggester"]
        if card not in state["cards_seen"][sug_p]:
            state["cards_seen"][sug_p].append(card)

        note = f"{card_label(color)} secretly showed a card to {card_label(sug_p)}."
        logs.append(note)
        state["disproof_event"] = {"by": color, "for_player": sug_p, "card": card, "summary": note}
        state["pending_disprove"] = None
        return _finish_move_for(state, sug_p, logs, note)

    if action_type == "accuse":
        acc_sus = str(payload.get("suspect", ""))
        acc_weap = str(payload.get("weapon", ""))
        acc_room = str(payload.get("room", ""))
        if acc_sus not in SUSPECTS or acc_weap not in WEAPONS or acc_room not in ROOMS:
            return board_state, False, "Choose a Suspect, Weapon, and Room for your Accusation.", None

        sol = state["solution"]
        if acc_sus == sol["suspect"] and acc_weap == sol["weapon"] and acc_room == sol["room"]:
            state["phase"] = "finished"
            state["winner"] = color
            win_msg = (
                f"CASE SOLVED! {card_label(color)} accused {card_label(acc_sus)} with the "
                f"{card_label(acc_weap)} in the {card_label(acc_room)}!"
            )
            logs.append(win_msg)
            state["disproof_log"] = logs[-25:]
            return state, True, win_msg, None

        state["eliminated"].append(color)
        fail_msg = f"{card_label(color)}'s accusation was WRONG and is eliminated from making future moves!"
        logs.append(fail_msg)

        remaining = [c for c in state["turn_order"] if c not in state["eliminated"]]
        if len(remaining) == 1:
            state["phase"] = "finished"
            state["winner"] = remaining[0]
            logs.append(f"{card_label(remaining[0])} wins by default!")
            state["disproof_log"] = logs[-25:]
            return state, True, logs[-1], None
        if not remaining:
            state["phase"] = "finished"
            state["winner"] = None
            state["disproof_log"] = logs[-25:]
            return state, True, fail_msg, None

        return _finish_move_for(state, color, logs, fail_msg)

    if action_type == "end_turn":
        if state["phase"] in ("rolled", "suggest_or_end"):
            msg = f"{card_label(color)} ended their turn."
            logs.append(msg)
            return _finish_move_for(state, color, logs, msg)
        return board_state, False, "Cannot end turn right now.", None

    return board_state, False, f"Unknown Cluedo action: {action_type}", None
