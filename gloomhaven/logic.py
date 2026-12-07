import copy
import random
from typing import Any, Dict, List, Optional, Tuple

from .scenario import (
    ELEMENTS,
    GH_COLORS,
    MERCENARY_CLASSES,
    MONSTER_TEMPLATES,
    build_black_barrow_map,
    build_modifier_deck,
    coord_key,
    hex_dist,
    parse_coord,
    reachable_hexes,
    shortest_step_toward,
)


def _scale_hp(base_hp: int, difficulty: str, is_elite: bool = False) -> int:
    if difficulty == "easy":
        return max(3, base_hp - (2 if is_elite else 1))
    if difficulty == "hard":
        return base_hp + (4 if is_elite else 2)
    return base_hp


def _spawn_room_monsters(state: Dict[str, Any], room_id: int, difficulty: str) -> List[str]:
    spawned_kinds: List[str] = []
    specs = state.get("room_spawns", {}).get(str(room_id), [])
    next_idx = len(state["monsters"]) + 1
    for sp in specs:
        kind = sp["kind"]
        tmpl = MONSTER_TEMPLATES[kind]
        hp = _scale_hp(tmpl["max_hp"], difficulty, bool(tmpl.get("elite")))
        mid = f"{kind}_{next_idx}"
        next_idx += 1
        state["monsters"][mid] = {
            "id": mid,
            "kind": kind,
            "name": tmpl["name"],
            "elite": bool(tmpl.get("elite", False)),
            "q": sp["q"],
            "r": sp["r"],
            "max_hp": hp,
            "hp": hp,
            "shield": tmpl.get("shield", 0),
            "round_shield": 0,
            "stunned": False,
            "disarmed": False,
            "poisoned": False,
        }
        if kind not in spawned_kinds:
            spawned_kinds.append(kind)
    return spawned_kinds


def _open_door_if_needed(state: Dict[str, Any], q: int, r: int, logs: List[str]) -> None:
    key = coord_key(q, r)
    tile = state["tiles"].get(key)
    if not tile or tile["terrain"] != "DOOR" or tile["open"]:
        return
    tile["open"] = True
    room_id = tile["door_id"]
    for t in state["tiles"].values():
        if t["room"] == room_id:
            t["open"] = True
    if room_id not in state["revealed_rooms"]:
        state["revealed_rooms"].append(room_id)
        difficulty = state.get("difficulty", "medium")
        kinds = _spawn_room_monsters(state, room_id, difficulty)
        logs.append(f"Door opened! Room {room_id} revealed with {len(kinds)} enemy types!")
        for k in kinds:
            if k not in state["monster_actions"]:
                act = copy.deepcopy(random.choice(MONSTER_TEMPLATES[k]["actions"]))
                state["monster_actions"][k] = act
                if state["phase"] == "play_turn":
                    state["initiative_order"].append({"type": "MONSTER", "id": k, "init": act["init"]})


def _draw_mod(entity: Dict[str, Any], state: Dict[str, Any]) -> Tuple[int, str, bool]:
    deck = entity.get("mod_deck") or state["monster_mod_deck"]
    if not deck:
        deck[:] = build_modifier_deck()
    card = deck.pop()
    if card.get("reshuffle"):
        entity["mod_reshuffle"] = True
    return card["mult"], card["label"], bool(card.get("reshuffle"))


def _card_by_id(color: str, card_id: str) -> Optional[Dict[str, Any]]:
    for c in MERCENARY_CLASSES[color]["cards"]:
        if c["id"] == card_id:
            return c
    return None


def _alive_mercs(state: Dict[str, Any]) -> List[str]:
    return [c for c in state["turn_order"] if not state["mercenaries"][c]["exhausted"]]


def _alive_monsters(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [m for m in state["monsters"].values() if m["hp"] > 0]


def _check_scenario_end(state: Dict[str, Any], logs: List[str]) -> Optional[str]:
    if not _alive_mercs(state):
        state["phase"] = "finished"
        state["winner"] = "MONSTERS"
        state["outcome"] = "defeat"
        logs.append("All mercenaries are exhausted! Scenario failed.")
        return "MONSTERS"
    if len(state["revealed_rooms"]) >= 3 and not _alive_monsters(state):
        state["phase"] = "finished"
        state["winner"] = state["turn_order"][0]
        state["outcome"] = "victory"
        logs.append("Black Barrow cleared of all monsters! Mercenary Victory!")
        return state["winner"]
    return None


def _execute_monster_kind(state: Dict[str, Any], kind: str, logs: List[str]) -> None:
    act = state["monster_actions"].get(kind)
    if not act:
        return
    alive_of_kind = [m for m in _alive_monsters(state) if m["kind"] == kind]
    if not alive_of_kind:
        return

    alive_mercs = _alive_mercs(state)
    if not alive_mercs:
        return

    act_shield = act.get("shield", 0)
    base_move = act.get("move", 0)
    base_atk = act.get("attack", 0)
    rng = act.get("range", MONSTER_TEMPLATES[kind].get("range", 1))
    targets = act.get("targets", 1)
    difficulty = state.get("difficulty", "medium")
    atk_bonus = 1 if difficulty == "hard" else 0

    for mon in alive_of_kind:
        if mon.get("stunned"):
            mon["stunned"] = False
            logs.append(f"{mon['name']} is Stunned and skips its turn.")
            continue
        mon["round_shield"] = act_shield

        if act.get("heal"):
            healed = min(act["heal"], mon["max_hp"] - mon["hp"])
            mon["hp"] += healed
            if healed > 0:
                logs.append(f"{mon['name']} heals {healed} HP.")

        # Focus closest alive mercenary
        merc_coords = [(state["mercenaries"][c]["q"], state["mercenaries"][c]["r"], c) for c in alive_mercs]
        merc_coords.sort(key=lambda x: hex_dist(mon["q"], mon["r"], x[0], x[1]))
        focus_q, focus_r, _ = merc_coords[0]
        cur_dist = hex_dist(mon["q"], mon["r"], focus_q, focus_r)

        if base_move > 0 and cur_dist > rng:
            step = shortest_step_toward(
                state,
                mon["q"],
                mon["r"],
                [(focus_q, focus_r)],
                base_move,
                jump=False,
                is_monster=True,
            )
            if step:
                mon["q"], mon["r"] = step

        if mon.get("disarmed"):
            mon["disarmed"] = False
            logs.append(f"{mon['name']} is Disarmed and cannot attack.")
            continue

        if base_atk > 0:
            in_range = [
                (hex_dist(mon["q"], mon["r"], state["mercenaries"][c]["q"], state["mercenaries"][c]["r"]), c)
                for c in _alive_mercs(state)
            ]
            in_range = [(d, c) for d, c in in_range if d <= rng]
            in_range.sort()
            for _, target_c in in_range[:targets]:
                tm = state["mercenaries"][target_c]
                mult, label, _ = _draw_mod({}, state)
                raw = 0 if mult == 0 else max(0, (base_atk + atk_bonus) * mult + (0 if mult == 2 else 0))
                if label in ("+1", "-1", "+2", "-2"):
                    raw = max(0, base_atk + atk_bonus + int(label))
                dmg = max(0, raw - tm.get("shield", 0))
                tm["hp"] = max(0, tm["hp"] - dmg)
                if dmg > 0 and tm["hp"] == 0:
                    tm["exhausted"] = True
                    logs.append(f"{mon['name']} hits {target_c} for {dmg} ({label}) — {target_c} EXHAUSTED!")
                else:
                    logs.append(f"{mon['name']} hits {target_c} for {dmg} ({label}).")


def _begin_next_round(state: Dict[str, Any], logs: List[str]) -> Optional[str]:
    # Decay elements: 2->1, 1->0
    for el in ELEMENTS:
        if state["elements"][el] > 0:
            state["elements"][el] -= 1

    # Reshuffle modifier decks if x2 or Miss was drawn
    if state.get("monster_mod_reshuffle"):
        state["monster_mod_deck"] = build_modifier_deck()
        state["monster_mod_reshuffle"] = False
    for m in state["mercenaries"].values():
        m["shield"] = 0
        m["selected_cards"] = []
        m["init_card_id"] = None
        m["long_resting"] = False
        m["top_used"] = False
        m["bottom_used"] = False
        m["used_card_ids"] = []
        if m.get("mod_reshuffle"):
            m["mod_deck"] = build_modifier_deck()
            m["mod_reshuffle"] = False
        # Check card exhaustion
        if not m["exhausted"] and len(m["hand"]) < 2 and len(m["discard"]) < 2:
            m["exhausted"] = True
            logs.append(f"{m['class_name']} has insufficient cards to continue and is Exhausted!")

    if _check_scenario_end(state, logs):
        return None

    state["round"] += 1
    state["phase"] = "select_cards"
    state["initiative_order"] = []
    state["initiative_idx"] = 0
    state["monster_actions"] = {}
    alive = _alive_mercs(state)
    logs.append(f"--- Round {state['round']}: Select 2 Ability Cards or Rest ---")
    return alive[0] if alive else None


def _advance_initiative(state: Dict[str, Any], logs: List[str]) -> Optional[str]:
    if _check_scenario_end(state, logs):
        return None

    while state["initiative_idx"] < len(state["initiative_order"]):
        actor = state["initiative_order"][state["initiative_idx"]]
        state["initiative_idx"] += 1
        if actor["type"] == "MONSTER":
            _execute_monster_kind(state, actor["id"], logs)
            if _check_scenario_end(state, logs):
                return None
        else:
            c = actor["id"]
            merc = state["mercenaries"][c]
            if merc["exhausted"]:
                continue
            if merc.get("long_resting"):
                merc["hp"] = min(merc["max_hp"], merc["hp"] + 2)
                merc["poisoned"] = False
                if merc["discard"]:
                    lost_c = merc["discard"].pop(0)
                    merc["lost"].append(lost_c)
                    merc["hand"].extend(merc["discard"])
                    merc["discard"] = []
                    logs.append(f"{c} completes Long Rest: +2 HP, recovers hand (lost 1 card).")
                else:
                    logs.append(f"{c} Long Rests (+2 HP).")
                continue
            state["phase"] = "play_turn"
            return c

    return _begin_next_round(state, logs)


def initialize_board(active_colors: Optional[List[str]] = None, difficulty: str = "medium") -> Dict[str, Any]:
    colors = [c for c in (active_colors or ["RED", "BLUE"]) if c in GH_COLORS]
    if len(colors) < 2:
        colors = ["RED", "BLUE"]

    dungeon = build_black_barrow_map()
    mercenaries: Dict[str, Any] = {}
    for idx, c in enumerate(colors):
        cls = MERCENARY_CLASSES[c]
        sq, sr = dungeon["spawn_points"][idx % len(dungeon["spawn_points"])]
        mercenaries[c] = {
            "class_name": cls["class_name"],
            "title": cls["title"],
            "max_hp": cls["max_hp"],
            "hp": cls["max_hp"],
            "q": sq,
            "r": sr,
            "hand": [card["id"] for card in cls["cards"]],
            "discard": [],
            "lost": [],
            "selected_cards": [],
            "init_card_id": None,
            "long_resting": False,
            "top_used": False,
            "bottom_used": False,
            "used_card_ids": [],
            "shield": 0,
            "poisoned": False,
            "gold": 0,
            "xp": 0,
            "exhausted": False,
            "mod_deck": build_modifier_deck(),
            "mod_reshuffle": False,
        }

    state: Dict[str, Any] = {
        "scenario_name": "Scenario #1: Black Barrow",
        "tiles": dungeon["tiles"],
        "room_spawns": dungeon["room_spawns"],
        "revealed_rooms": [1],
        "mercenaries": mercenaries,
        "monsters": {},
        "monster_mod_deck": build_modifier_deck(),
        "monster_mod_reshuffle": False,
        "monster_actions": {},
        "elements": {el: 0 for el in ELEMENTS},
        "turn_order": list(colors),
        "round": 1,
        "phase": "select_cards",  # "select_cards" | "play_turn" | "finished"
        "initiative_order": [],
        "initiative_idx": 0,
        "combat_log": ["Entered The Black Barrow. Select 2 cards for Round 1!"],
        "difficulty": difficulty,
        "winner": None,
        "outcome": None,
    }
    _spawn_room_monsters(state, 1, difficulty)
    return state


def make_action(
    board_state: Dict[str, Any],
    color: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    state = copy.deepcopy(board_state)
    payload = payload or {}
    logs = list(state.get("combat_log", []))

    if state.get("phase") == "finished":
        return board_state, False, "Scenario already finished.", None
    if color not in state["mercenaries"]:
        return board_state, False, "Player not in this Gloomhaven party.", None

    merc = state["mercenaries"][color]
    if merc["exhausted"]:
        return board_state, False, f"{color} is Exhausted.", None

    if action_type == "short_rest":
        if state["phase"] != "select_cards":
            return board_state, False, "Short Rest is only available between rounds.", None
        if len(merc["discard"]) < 2:
            return board_state, False, "Need at least 2 discarded cards to Short Rest.", None
        lost_idx = random.randrange(len(merc["discard"]))
        lost_id = merc["discard"].pop(lost_idx)
        merc["lost"].append(lost_id)
        merc["hand"].extend(merc["discard"])
        merc["discard"] = []
        msg = f"{color} takes a Short Rest and recovers {len(merc['hand'])} cards."
        state["combat_log"] = (logs + [msg])[-25:]
        return state, True, msg, color

    if action_type == "select_cards":
        if state["phase"] != "select_cards":
            return board_state, False, "Cards already locked for this round.", None
        c1 = str(payload.get("card1_id", ""))
        c2 = str(payload.get("card2_id", ""))
        init_c = str(payload.get("initiative_card_id", c1))
        if not c1 or not c2 or c1 == c2 or c1 not in merc["hand"] or c2 not in merc["hand"]:
            return board_state, False, "Choose 2 distinct cards from your Hand.", None
        if init_c not in (c1, c2):
            init_c = c1
        merc["selected_cards"] = [c1, c2]
        merc["init_card_id"] = init_c
        merc["long_resting"] = False
        msg = f"{color} locked 2 ability cards."

    elif action_type == "long_rest":
        if state["phase"] != "select_cards":
            return board_state, False, "Can only declare Long Rest during card selection.", None
        if len(merc["discard"]) < 2:
            return board_state, False, "Need at least 2 cards in Discard to Long Rest.", None
        merc["long_resting"] = True
        merc["selected_cards"] = []
        merc["init_card_id"] = None
        msg = f"{color} declares a Long Rest (Init 99)."

    elif action_type == "play_half":
        if state["phase"] != "play_turn":
            return board_state, False, "Wait until Initiative Order starts.", None
        card_id = str(payload.get("card_id", ""))
        half = str(payload.get("half", ""))
        mode = str(payload.get("mode", "card"))  # "card" | "basic"
        if half not in ("top", "bottom"):
            return board_state, False, "Specify top or bottom action.", None
        if half == "top" and merc["top_used"]:
            return board_state, False, "Top action already used this turn.", None
        if half == "bottom" and merc["bottom_used"]:
            return board_state, False, "Bottom action already used this turn.", None
        if card_id not in merc["selected_cards"] or card_id in merc["used_card_ids"]:
            return board_state, False, "Card already used or not selected for this round.", None

        card_def = _card_by_id(color, card_id)
        if not card_def:
            return board_state, False, "Invalid card ID.", None

        if mode == "basic":
            act_spec = (
                {"kind": "attack", "value": 2, "range": 1, "desc": "Basic Attack 2"}
                if half == "top"
                else {"kind": "move", "value": 2, "desc": "Basic Move 2"}
            )
            is_loss = False
        else:
            act_spec = card_def[half]
            is_loss = bool(act_spec.get("loss", False))

        kind = act_spec["kind"]
        # Optional element consumption
        consume_el = act_spec.get("consume")
        consume_bonus = 0
        if consume_el and state["elements"].get(consume_el, 0) > 0 and payload.get("consume_element", True):
            state["elements"][consume_el] = 0
            consume_bonus = act_spec.get("bonus", 0)

        msg = f"{color} played {card_def['name']} ({half})"

        if kind == "move":
            steps = int(act_spec.get("value", 2))
            tq = payload.get("target_q")
            tr = payload.get("target_r")
            if tq is not None and tr is not None:
                tq, tr = int(tq), int(tr)
                legal = reachable_hexes(state, merc["q"], merc["r"], steps, jump=bool(act_spec.get("jump")), is_monster=False)
                if coord_key(tq, tr) not in legal:
                    return board_state, False, "Destination hex is out of movement range.", None
                merc["q"], merc["r"] = tq, tr
                _open_door_if_needed(state, tq, tr, logs)
                tile = state["tiles"][coord_key(tq, tr)]
                if tile["terrain"] == "TRAP" and not act_spec.get("jump"):
                    merc["hp"] = max(0, merc["hp"] - 3)
                    tile["terrain"] = "FLOOR"
                    logs.append(f"{color} triggered a spike trap (-3 HP)!")
                    if merc["hp"] == 0:
                        merc["exhausted"] = True
                if tile.get("coin"):
                    tile["coin"] = False
                    merc["gold"] += 3
                if tile.get("treasure"):
                    tile["treasure"] = False
                    merc["gold"] += 15
                    merc["xp"] += 10
                    logs.append(f"{color} looted the Barrow Treasure (+15 Gold, +10 XP)!")
                msg = f"{color} moved to ({tq},{tr})"
            else:
                msg = f"{color} skipped Move {steps}"

            if act_spec.get("shield"):
                merc["shield"] += int(act_spec["shield"])
            if act_spec.get("loot"):
                loot_r = int(act_spec["loot"])
                for tk, t in state["tiles"].items():
                    kq, kr = parse_coord(tk)
                    if hex_dist(merc["q"], merc["r"], kq, kr) <= loot_r:
                        if t.get("coin"):
                            t["coin"] = False
                            merc["gold"] += 3
                        if t.get("treasure"):
                            t["treasure"] = False
                            merc["gold"] += 15

        elif kind == "attack":
            rng = int(act_spec.get("range", 1))
            base_val = int(act_spec.get("value", 2)) + consume_bonus
            pierce = int(act_spec.get("pierce", 0))
            max_targets = int(act_spec.get("targets", 1))
            tq = payload.get("target_q")
            tr = payload.get("target_r")

            enemies_in_range = [
                m for m in _alive_monsters(state) if hex_dist(merc["q"], merc["r"], m["q"], m["r"]) <= rng
            ]
            chosen_targets: List[Dict[str, Any]] = []
            if tq is not None and tr is not None:
                primary = next((m for m in enemies_in_range if m["q"] == int(tq) and m["r"] == int(tr)), None)
                if not primary:
                    return board_state, False, "Selected enemy target is not in range.", None
                chosen_targets.append(primary)
                for other in enemies_in_range:
                    if other["id"] != primary["id"] and len(chosen_targets) < max_targets:
                        chosen_targets.append(other)
            elif enemies_in_range:
                chosen_targets = enemies_in_range[:max_targets]

            if not chosen_targets:
                return board_state, False, "No enemy within attack range.", None

            hit_notes: List[str] = []
            for target_m in chosen_targets:
                mult, label, _ = _draw_mod(merc, state)
                if mult == 0:
                    raw = 0
                elif label in ("+1", "-1", "+2", "-2"):
                    raw = max(0, base_val + int(label))
                else:
                    raw = base_val * mult
                eff_shield = max(0, target_m["shield"] + target_m.get("round_shield", 0) - pierce)
                dmg = max(0, raw - eff_shield)
                target_m["hp"] = max(0, target_m["hp"] - dmg)
                if act_spec.get("stun") and target_m["hp"] > 0:
                    target_m["stunned"] = True
                if act_spec.get("disarm") and target_m["hp"] > 0:
                    target_m["disarmed"] = True
                if target_m["hp"] == 0:
                    merc["xp"] += 2
                    state["tiles"][coord_key(target_m["q"], target_m["r"])]["coin"] = True
                    hit_notes.append(f"{target_m['name']} for {dmg} ({label}) SLAIN!")
                else:
                    hit_notes.append(f"{target_m['name']} for {dmg} ({label})")
            msg = f"{color} hits " + ", ".join(hit_notes)

        elif kind == "heal":
            hval = int(act_spec.get("value", 2))
            merc["hp"] = min(merc["max_hp"], merc["hp"] + hval)
            if act_spec.get("shield"):
                merc["shield"] += int(act_spec["shield"])
            msg = f"{color} heals {hval} HP."

        elif kind == "shield":
            sval = int(act_spec.get("value", 1))
            merc["shield"] += sval
            if act_spec.get("heal"):
                merc["hp"] = min(merc["max_hp"], merc["hp"] + int(act_spec["heal"]))
            msg = f"{color} gains Shield {sval} for the round."

        elif kind == "loot":
            lrng = int(act_spec.get("value", 1))
            looted = 0
            for tk, t in state["tiles"].items():
                kq, kr = parse_coord(tk)
                if hex_dist(merc["q"], merc["r"], kq, kr) <= lrng:
                    if t.get("coin"):
                        t["coin"] = False
                        merc["gold"] += 3
                        looted += 1
                    if t.get("treasure"):
                        t["treasure"] = False
                        merc["gold"] += 15
                        looted += 1
            msg = f"{color} Loot {lrng} collected {looted} treasure item(s)."

        elif kind == "recover_lost":
            merc["hand"].extend(merc["lost"])
            merc["lost"] = []
            merc["hand"].extend(merc["discard"])
            merc["discard"] = []
            msg = f"{color} casts Reviving Ether and recovers all Lost & Discarded cards!"

        if mode == "card" and act_spec.get("infuse"):
            state["elements"][act_spec["infuse"]] = 2

        if half == "top":
            merc["top_used"] = True
        else:
            merc["bottom_used"] = True
        merc["used_card_ids"].append(card_id)

        if card_id in merc["hand"]:
            merc["hand"].remove(card_id)
        if is_loss:
            merc["lost"].append(card_id)
        else:
            merc["discard"].append(card_id)

        logs.append(msg)
        if _check_scenario_end(state, logs):
            state["combat_log"] = logs[-25:]
            return state, True, msg, None

        if merc["exhausted"] or (merc["top_used"] and merc["bottom_used"]):
            nxt = _advance_initiative(state, logs)
            state["combat_log"] = logs[-25:]
            return state, True, logs[-1], nxt

        state["combat_log"] = logs[-25:]
        return state, True, msg, color

    elif action_type == "end_turn":
        if state["phase"] != "play_turn":
            return board_state, False, "Not in active turn phase.", None
        # Move any unplayed selected cards to discard
        for cid in merc["selected_cards"]:
            if cid not in merc["used_card_ids"]:
                if cid in merc["hand"]:
                    merc["hand"].remove(cid)
                merc["discard"].append(cid)
        msg = f"{color} ended turn."
        logs.append(msg)
        nxt = _advance_initiative(state, logs)
        state["combat_log"] = logs[-25:]
        return state, True, logs[-1], nxt

    else:
        return board_state, False, f"Unknown Gloomhaven action: {action_type}", None

    # After select_cards or long_rest: check if all alive mercenaries are ready
    logs.append(msg)
    alive = _alive_mercs(state)
    pending = [
        c
        for c in alive
        if not state["mercenaries"][c]["long_resting"] and len(state["mercenaries"][c]["selected_cards"]) < 2
    ]
    if pending:
        state["combat_log"] = logs[-25:]
        return state, True, msg, pending[0]

    # All mercenaries locked -> draw monster actions & build Initiative Order
    init_list: List[Dict[str, Any]] = []
    for c in alive:
        m = state["mercenaries"][c]
        if m["long_resting"]:
            init_val = 99
        else:
            cdef = _card_by_id(c, m["init_card_id"] or m["selected_cards"][0])
            init_val = cdef["init"] if cdef else 50
        init_list.append({"type": "MERC", "id": c, "init": init_val})

    alive_kinds = {mon["kind"] for mon in _alive_monsters(state)}
    for k in sorted(alive_kinds):
        act = copy.deepcopy(random.choice(MONSTER_TEMPLATES[k]["actions"]))
        state["monster_actions"][k] = act
        init_list.append({"type": "MONSTER", "id": k, "init": act["init"]})

    init_list.sort(key=lambda x: (x["init"], 0 if x["type"] == "MERC" else 1))
    state["initiative_order"] = init_list
    state["initiative_idx"] = 0
    state["phase"] = "play_turn"
    nxt = _advance_initiative(state, logs)
    state["combat_log"] = logs[-25:]
    return state, True, logs[-1], nxt
