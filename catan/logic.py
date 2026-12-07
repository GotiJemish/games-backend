import copy
import random
from typing import Any, Dict, List, Optional, Tuple
from .rules import (
    ALL_PLAYER_COLORS,
    HEX_COORDS,
    RESOURCES,
    TOPOLOGY,
    can_build_road,
    can_build_settlement,
    can_place_settlement_setup,
    get_next_turn_catan,
    get_player_trade_rate,
    update_awards_and_vp,
)


def _new_empty_hand() -> Dict[str, int]:
    return {r: 0 for r in RESOURCES}


def _total_cards(res_dict: Dict[str, int]) -> int:
    return sum(res_dict.get(r, 0) for r in RESOURCES)


def _can_afford(res_dict: Dict[str, int], cost: Dict[str, int]) -> bool:
    return all(res_dict.get(r, 0) >= amt for r, amt in cost.items())


def _pay_cost(res_dict: Dict[str, int], cost: Dict[str, int]) -> None:
    for r, amt in cost.items():
        res_dict[r] -= amt


def initialize_board(active_colors: Optional[List[str]] = None, difficulty: str = "medium") -> Dict[str, Any]:
    colors = [c for c in (active_colors or ["RED", "BLUE"]) if c in ALL_PLAYER_COLORS]
    if not colors:
        colors = ["RED", "BLUE"]

    tile_types = (
        ["wood"] * 4
        + ["brick"] * 3
        + ["sheep"] * 4
        + ["wheat"] * 4
        + ["ore"] * 3
        + ["desert"]
    )
    random.shuffle(tile_types)

    numbers = [2, 3, 3, 4, 4, 5, 5, 6, 6, 8, 8, 9, 9, 10, 10, 11, 11, 12]
    random.shuffle(numbers)

    hexes: List[Dict[str, Any]] = []
    robber_hex = 0
    num_idx = 0
    for idx, (q, r) in enumerate(HEX_COORDS):
        ttype = tile_types[idx]
        if ttype == "desert":
            robber_hex = idx
            hex_num = None
        else:
            hex_num = numbers[num_idx]
            num_idx += 1
        hexes.append({"id": idx, "q": q, "r": r, "resource": ttype, "number": hex_num})

    dev_deck = (
        ["knight"] * 14
        + ["victory_point"] * 5
        + ["road_building"] * 2
        + ["year_of_plenty"] * 2
        + ["monopoly"] * 2
    )
    random.shuffle(dev_deck)

    players = {
        c: {
            "resources": _new_empty_hand(),
            "dev_cards": [],
            "new_dev_cards": [],
            "knights": 0,
            "vp_cards_played": 0,
            "vp": 0,
        }
        for c in colors
    }

    setup_order = list(colors) + list(reversed(colors))

    return {
        "hexes": hexes,
        "robber_hex": robber_hex,
        "settlements": {},
        "roads": {},
        "players": players,
        "turn_order": list(colors),
        "setup_order": setup_order,
        "setup_index": 0,
        "phase": "setup_settlement",
        "post_robber_phase": "main",
        "pending_setup_vertex": None,
        "free_roads_left": 0,
        "played_dev_this_turn": False,
        "last_dice": None,
        "dev_deck": dev_deck,
        "longest_road_holder": None,
        "longest_road_length": 0,
        "largest_army_holder": None,
        "difficulty": difficulty,
        "winner": None,
    }


def make_action(
    board_state: Dict[str, Any],
    color: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    """
    Execute a Catan move/action.
    Returns (new_board_state, success, message, next_turn_color).
    `next_turn_color` is returned only when turn advances.
    """
    state = copy.deepcopy(board_state)
    payload = payload or {}
    players = state["players"]
    if color not in players:
        return board_state, False, "Player not in this Catan game.", None

    phase = state.get("phase", "main")
    pdata = players[color]

    if action_type == "place_settlement":
        if phase != "setup_settlement":
            return board_state, False, "Not in setup settlement phase.", None
        v_id = payload.get("vertex_id")
        if v_id is None or not can_place_settlement_setup(state, int(v_id)):
            return board_state, False, "Invalid settlement placement (check Distance Rule).", None
        v_id = int(v_id)
        state["settlements"][str(v_id)] = {"color": color, "type": "settlement"}
        state["pending_setup_vertex"] = v_id
        state["phase"] = "setup_road"

        msg = f"{color} placed a starting settlement"
        # Second setup settlement yields starting resources from adjacent hexes
        if state["setup_index"] >= len(state["turn_order"]):
            gained: List[str] = []
            for h_idx in TOPOLOGY["vertices"][v_id]["adj_hexes"]:
                res = state["hexes"][h_idx]["resource"]
                if res != "desert":
                    pdata["resources"][res] += 1
                    gained.append(res)
            if gained:
                msg += f" (+{', '.join(gained)})"

        update_awards_and_vp(state)
        return state, True, msg, color

    if action_type == "place_road":
        if phase != "setup_road":
            return board_state, False, "Not in setup road phase.", None
        e_id = payload.get("edge_id")
        touch_v = state.get("pending_setup_vertex")
        if e_id is None or not can_build_road(state, color, int(e_id), must_touch_vertex=touch_v):
            return board_state, False, "Setup road must connect to your new settlement.", None
        state["roads"][str(int(e_id))] = color
        state["pending_setup_vertex"] = None
        state["setup_index"] += 1

        if state["setup_index"] < len(state["setup_order"]):
            next_col = state["setup_order"][state["setup_index"]]
            state["phase"] = "setup_settlement"
            update_awards_and_vp(state)
            return state, True, f"{color} placed a starting road.", next_col

        state["phase"] = "roll"
        first_col = state["turn_order"][0]
        update_awards_and_vp(state)
        return state, True, f"{color} placed final starting road. Match begins!", first_col

    if action_type == "roll_dice":
        if phase != "roll":
            return board_state, False, "Dice already rolled or not in roll phase.", None
        d1 = random.randint(1, 6)
        d2 = random.randint(1, 6)
        total = d1 + d2
        state["last_dice"] = [d1, d2]

        if total == 7:
            discard_notes: List[str] = []
            for col, pd in players.items():
                cnt = _total_cards(pd["resources"])
                if cnt > 7:
                    to_discard = cnt // 2
                    for _ in range(to_discard):
                        # Discard highest-stockpile resource
                        best_r = max(RESOURCES, key=lambda r: pd["resources"].get(r, 0))
                        if pd["resources"][best_r] > 0:
                            pd["resources"][best_r] -= 1
                    discard_notes.append(f"{col} discarded {to_discard}")
            state["post_robber_phase"] = "main"
            state["phase"] = "robber"
            extra = f" ({'; '.join(discard_notes)})" if discard_notes else ""
            return state, True, f"{color} rolled 7 ({d1}+{d2})! Move the Robber{extra}.", None

        gains: Dict[str, List[str]] = {}
        robber_hex = state.get("robber_hex", -1)
        for h_idx, h in enumerate(state["hexes"]):
            if h["number"] == total and h_idx != robber_hex and h["resource"] != "desert":
                res = h["resource"]
                for v_str, s in state["settlements"].items():
                    v_id = int(v_str)
                    if h_idx in TOPOLOGY["vertices"][v_id]["adj_hexes"]:
                        amt = 2 if s["type"] == "city" else 1
                        players[s["color"]]["resources"][res] += amt
                        gains.setdefault(s["color"], []).append(f"+{amt} {res}")

        state["phase"] = "main"
        if gains:
            summary = "; ".join(f"{c}: {', '.join(g)}" for c, g in gains.items())
            return state, True, f"{color} rolled {total} ({d1}+{d2}) -> {summary}", None
        return state, True, f"{color} rolled {total} ({d1}+{d2}). No resources produced.", None

    if action_type == "move_robber":
        if phase != "robber":
            return board_state, False, "Not currently moving the Robber.", None
        h_idx = payload.get("hex_id")
        if h_idx is None or not (0 <= int(h_idx) < len(state["hexes"])):
            return board_state, False, "Invalid hex selected for Robber.", None
        h_idx = int(h_idx)
        if h_idx == state.get("robber_hex"):
            return board_state, False, "Robber must move to a different hex.", None

        state["robber_hex"] = h_idx
        state["phase"] = state.get("post_robber_phase", "main")
        state["post_robber_phase"] = "main"

        # Steal 1 random card from an opponent touching h_idx
        victims = []
        for v_str, s in state["settlements"].items():
            if s["color"] != color and h_idx in TOPOLOGY["vertices"][int(v_str)]["adj_hexes"]:
                if _total_cards(players[s["color"]]["resources"]) > 0 and s["color"] not in victims:
                    victims.append(s["color"])

        preferred = payload.get("victim")
        chosen_victim = preferred if preferred in victims else (victims[0] if victims else None)
        if chosen_victim:
            pool = []
            for r in RESOURCES:
                pool.extend([r] * players[chosen_victim]["resources"][r])
            stolen = random.choice(pool)
            players[chosen_victim]["resources"][stolen] -= 1
            pdata["resources"][stolen] += 1
            return state, True, f"{color} moved the Robber and stole 1 card from {chosen_victim}.", None

        return state, True, f"{color} moved the Robber.", None

    if phase != "main":
        return board_state, False, "Finish rolling or placing before taking main actions.", None

    if action_type == "build_road":
        e_id = payload.get("edge_id")
        if e_id is None or not can_build_road(state, color, int(e_id)):
            return board_state, False, "Invalid road placement.", None
        own_roads = sum(1 for c in state["roads"].values() if c == color)
        if own_roads >= 15:
            return board_state, False, "Maximum 15 roads reached.", None

        free_left = int(state.get("free_roads_left", 0))
        if free_left > 0:
            state["free_roads_left"] = free_left - 1
        else:
            cost = {"wood": 1, "brick": 1}
            if not _can_afford(pdata["resources"], cost):
                return board_state, False, "Need 1 Wood + 1 Brick to build a Road.", None
            _pay_cost(pdata["resources"], cost)

        state["roads"][str(int(e_id))] = color
        winner = update_awards_and_vp(state)
        state["winner"] = winner
        return state, True, f"{color} built a Road.", None

    if action_type == "build_settlement":
        v_id = payload.get("vertex_id")
        if v_id is None or not can_build_settlement(state, color, int(v_id)):
            return board_state, False, "Invalid settlement spot (needs connected road and 2-edge spacing).", None
        own_settlements = sum(1 for s in state["settlements"].values() if s["color"] == color and s["type"] == "settlement")
        if own_settlements >= 5:
            return board_state, False, "Maximum 5 settlements on board reached.", None
        cost = {"wood": 1, "brick": 1, "sheep": 1, "wheat": 1}
        if not _can_afford(pdata["resources"], cost):
            return board_state, False, "Need 1 Wood, 1 Brick, 1 Sheep, 1 Wheat.", None
        _pay_cost(pdata["resources"], cost)

        state["settlements"][str(int(v_id))] = {"color": color, "type": "settlement"}
        winner = update_awards_and_vp(state)
        state["winner"] = winner
        return state, True, f"{color} built a Settlement!", None

    if action_type == "build_city":
        v_id = payload.get("vertex_id")
        if v_id is None:
            return board_state, False, "Select a settlement to upgrade.", None
        s_key = str(int(v_id))
        existing = state["settlements"].get(s_key)
        if not existing or existing["color"] != color or existing["type"] != "settlement":
            return board_state, False, "Must select one of your own Settlements to upgrade.", None
        own_cities = sum(1 for s in state["settlements"].values() if s["color"] == color and s["type"] == "city")
        if own_cities >= 4:
            return board_state, False, "Maximum 4 cities reached.", None
        cost = {"wheat": 2, "ore": 3}
        if not _can_afford(pdata["resources"], cost):
            return board_state, False, "Need 2 Wheat + 3 Ore to upgrade to a City.", None
        _pay_cost(pdata["resources"], cost)

        state["settlements"][s_key]["type"] = "city"
        winner = update_awards_and_vp(state)
        state["winner"] = winner
        return state, True, f"{color} upgraded a Settlement to a City!", None

    if action_type == "buy_dev_card":
        if not state.get("dev_deck"):
            return board_state, False, "Development deck is empty.", None
        cost = {"sheep": 1, "wheat": 1, "ore": 1}
        if not _can_afford(pdata["resources"], cost):
            return board_state, False, "Need 1 Sheep, 1 Wheat, 1 Ore to buy a Development Card.", None
        _pay_cost(pdata["resources"], cost)
        card = state["dev_deck"].pop()
        if card == "victory_point":
            pdata["dev_cards"].append(card)
        else:
            pdata["new_dev_cards"].append(card)
        winner = update_awards_and_vp(state)
        state["winner"] = winner
        return state, True, f"{color} bought a Development Card.", None

    if action_type == "play_knight":
        if state.get("played_dev_this_turn"):
            return board_state, False, "Already played a Development Card this turn.", None
        if "knight" not in pdata["dev_cards"]:
            return board_state, False, "No playable Knight card available.", None
        pdata["dev_cards"].remove("knight")
        pdata["knights"] += 1
        state["played_dev_this_turn"] = True
        state["post_robber_phase"] = "main"
        state["phase"] = "robber"
        winner = update_awards_and_vp(state)
        state["winner"] = winner
        return state, True, f"{color} played a Knight! Move the Robber.", None

    if action_type == "play_road_building":
        if state.get("played_dev_this_turn"):
            return board_state, False, "Already played a Development Card this turn.", None
        if "road_building" not in pdata["dev_cards"]:
            return board_state, False, "No playable Road Building card available.", None
        pdata["dev_cards"].remove("road_building")
        state["played_dev_this_turn"] = True
        state["free_roads_left"] = int(state.get("free_roads_left", 0)) + 2
        return state, True, f"{color} played Road Building (2 free roads)!", None

    if action_type == "play_year_of_plenty":
        if state.get("played_dev_this_turn"):
            return board_state, False, "Already played a Development Card this turn.", None
        if "year_of_plenty" not in pdata["dev_cards"]:
            return board_state, False, "No playable Year of Plenty card available.", None
        r1 = payload.get("res1")
        r2 = payload.get("res2")
        if r1 not in RESOURCES or r2 not in RESOURCES:
            return board_state, False, "Choose 2 valid resources.", None
        pdata["dev_cards"].remove("year_of_plenty")
        state["played_dev_this_turn"] = True
        pdata["resources"][r1] += 1
        pdata["resources"][r2] += 1
        return state, True, f"{color} played Year of Plenty (+1 {r1}, +1 {r2}).", None

    if action_type == "play_monopoly":
        if state.get("played_dev_this_turn"):
            return board_state, False, "Already played a Development Card this turn.", None
        if "monopoly" not in pdata["dev_cards"]:
            return board_state, False, "No playable Monopoly card available.", None
        res = payload.get("resource")
        if res not in RESOURCES:
            return board_state, False, "Choose a valid resource to monopolize.", None
        pdata["dev_cards"].remove("monopoly")
        state["played_dev_this_turn"] = True
        total_stolen = 0
        for col, pd in players.items():
            if col != color:
                amt = pd["resources"].get(res, 0)
                if amt > 0:
                    pd["resources"][res] = 0
                    total_stolen += amt
        pdata["resources"][res] += total_stolen
        return state, True, f"{color} played Monopoly on {res} and claimed {total_stolen}!", None

    if action_type == "bank_trade":
        give_res = payload.get("give")
        get_res = payload.get("receive")
        if give_res not in RESOURCES or get_res not in RESOURCES or give_res == get_res:
            return board_state, False, "Select different valid resources to trade.", None
        rate = get_player_trade_rate(state, color, give_res)
        if pdata["resources"].get(give_res, 0) < rate:
            return board_state, False, f"Need {rate} {give_res} for maritime trade.", None
        pdata["resources"][give_res] -= rate
        pdata["resources"][get_res] += 1
        return state, True, f"{color} traded {rate} {give_res} -> 1 {get_res}.", None

    if action_type == "end_turn":
        # Unlock newly bought dev cards for next turn
        if pdata["new_dev_cards"]:
            pdata["dev_cards"].extend(pdata["new_dev_cards"])
            pdata["new_dev_cards"] = []
        state["free_roads_left"] = 0
        state["played_dev_this_turn"] = False
        state["phase"] = "roll"
        next_col = get_next_turn_catan(color, state["turn_order"])
        return state, True, f"{color} ended their turn.", next_col

    return board_state, False, f"Unknown Catan action: {action_type}", None
