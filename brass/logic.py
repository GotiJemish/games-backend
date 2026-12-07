import copy
from typing import Any, Dict, List, Optional, Tuple

from .map_data import (
    BRASS_COLORS,
    EDGE_SPECS,
    INDUSTRY_SPECS,
    NODES,
    build_deck,
    build_edges,
    coal_market_price,
    connected_component,
    iron_market_price,
    link_vp_stars,
    player_network_nodes,
)


def _mer_ports() -> List[str]:
    return [nid for nid, n in NODES.items() if n["kind"] == "MERCHANT"]


def _flip_tile(state: Dict[str, Any], tile: Dict[str, Any], logs: List[str]) -> None:
    if tile.get("flipped"):
        return
    tile["flipped"] = True
    owner = tile["owner"]
    p = state["players"][owner]
    p["vp"] += tile["vp"]
    p["income"] = min(30, p["income"] + tile["inc"])
    logs.append(f"{owner} flipped L{tile['level']} {tile['industry']} (+{tile['vp']} VP, +{tile['inc']} Inc)!")


def _consume_coal(state: Dict[str, Any], source_city: str, amount: int, spend_tracker: Dict[str, int], logs: List[str]) -> Tuple[bool, str]:
    if amount <= 0:
        return True, ""
    comp = connected_component(state, source_city)
    cost = 0
    for _ in range(amount):
        # Prefer connected board Coal Mine cubes (free!)
        found_mine_tile = None
        for cid in sorted(comp):
            cstate = state["cities"].get(cid)
            if not cstate:
                continue
            for sl in cstate["slots"]:
                t = sl.get("tile")
                if t and t["industry"] == "COAL" and not t.get("flipped") and t.get("cubes", 0) > 0:
                    found_mine_tile = t
                    break
            if found_mine_tile:
                break
        if found_mine_tile is not None:
            found_mine_tile["cubes"] -= 1
            if found_mine_tile["cubes"] <= 0:
                _flip_tile(state, found_mine_tile, logs)
        else:
            # Must connect to at least one Merchant Port to buy Coal from Market
            if not any(port in comp for port in _mer_ports()):
                return False, "No connected Coal Mine or Merchant Port to source Coal."
            price = coal_market_price(state["coal_market"])
            if state["coal_market"] > 0:
                state["coal_market"] -= 1
            cost += price
    spend_tracker["extra"] += cost
    return True, ""


def _consume_iron(state: Dict[str, Any], amount: int, spend_tracker: Dict[str, int], logs: List[str]) -> Tuple[bool, str]:
    if amount <= 0:
        return True, ""
    cost = 0
    for _ in range(amount):
        found_iron_tile = None
        for cid in sorted(state["cities"].keys()):
            for sl in state["cities"][cid]["slots"]:
                t = sl.get("tile")
                if t and t["industry"] == "IRON" and not t.get("flipped") and t.get("cubes", 0) > 0:
                    found_iron_tile = t
                    break
            if found_iron_tile:
                break
        if found_iron_tile is not None:
            found_iron_tile["cubes"] -= 1
            if found_iron_tile["cubes"] <= 0:
                _flip_tile(state, found_iron_tile, logs)
        else:
            price = iron_market_price(state["iron_market"])
            if state["iron_market"] > 0:
                state["iron_market"] -= 1
            cost += price
    spend_tracker["extra"] += cost
    return True, ""


def _consume_beer(
    state: Dict[str, Any],
    player_color: str,
    source_city: str,
    amount: int,
    logs: List[str],
    merchant_id: Optional[str] = None,
) -> Tuple[bool, str]:
    if amount <= 0:
        return True, ""
    comp = connected_component(state, source_city)
    for _ in range(amount):
        # 1. Own Brewery anywhere (no link required!)
        found_brew = None
        for cid, cstate in state["cities"].items():
            for sl in cstate["slots"]:
                t = sl.get("tile")
                if t and t["industry"] == "BREWERY" and t["owner"] == player_color and not t.get("flipped") and t.get("barrels", 0) > 0:
                    found_brew = t
                    break
            if found_brew:
                break
        # 2. Any connected Brewery
        if found_brew is None:
            for cid in sorted(comp):
                cstate = state["cities"].get(cid)
                if not cstate:
                    continue
                for sl in cstate["slots"]:
                    t = sl.get("tile")
                    if t and t["industry"] == "BREWERY" and not t.get("flipped") and t.get("barrels", 0) > 0:
                        found_brew = t
                        break
                if found_brew:
                    break
        if found_brew is not None:
            found_brew["barrels"] -= 1
            if found_brew["barrels"] <= 0:
                _flip_tile(state, found_brew, logs)
        elif merchant_id and state["merchants"].get(merchant_id, {}).get("beer", False):
            state["merchants"][merchant_id]["beer"] = False
            bonus = NODES[merchant_id]["beer_bonus"]
            p = state["players"][player_color]
            if bonus["kind"] == "VP":
                p["vp"] += bonus["val"]
            elif bonus["kind"] == "CASH":
                p["cash"] += bonus["val"]
            elif bonus["kind"] == "INC":
                p["income"] = min(30, p["income"] + bonus["val"])
            logs.append(f"{player_color} claimed Merchant Beer at {merchant_id} (+{bonus['val']} {bonus['kind']})!")
        else:
            return False, "No available Beer (own Brewery, connected Brewery, or Merchant Beer)."
    return True, ""


def initialize_board(active_colors: Optional[List[str]] = None, difficulty: str = "medium") -> Dict[str, Any]:
    colors = [c for c in (active_colors or ["RED", "BLUE"]) if c in BRASS_COLORS]
    if len(colors) < 2:
        colors = ["RED", "BLUE"]

    deck = build_deck(len(colors))
    cities: Dict[str, Any] = {}
    for nid, n in NODES.items():
        if n["kind"] in ("CITY", "FARM"):
            cities[nid] = {
                "slots": [{"allowed": list(s), "tile": None} for s in n["slots"]],
            }

    merchants: Dict[str, Any] = {}
    for nid, n in NODES.items():
        if n["kind"] == "MERCHANT":
            merchants[nid] = {"accept": list(n["merchant_accept"]), "beer": True}

    players: Dict[str, Any] = {}
    for c in colors:
        hand = [deck.pop() for _ in range(8)]
        players[c] = {
            "cash": 17,
            "vp": 0,
            "income": 0,
            "spent_this_round": 0,
            "hand": hand,
            "discard": [],
            "mat_next": {k: 0 for k in INDUSTRY_SPECS},
        }

    return {
        "era": "CANAL",  # "CANAL" | "RAIL"
        "round": 1,
        "phase": "playing",  # "playing" | "finished"
        "turn_order": list(colors),
        "turn_idx": 0,
        "actions_left": 1,  # Round 1 Canal Era = 1 action each
        "coal_market": 12,
        "iron_market": 8,
        "draw_deck": deck,
        "cities": cities,
        "edges": build_edges(),
        "merchants": merchants,
        "players": players,
        "log": ["Canal Era Round 1 started (1 action per player this opening round)."],
        "difficulty": difficulty,
        "winner": None,
    }


def _score_links(state: Dict[str, Any], logs: List[str]) -> None:
    for edge in state["edges"].values():
        owner = edge.get("owner")
        if not owner:
            continue
        pts = link_vp_stars(state, edge["a"]) + link_vp_stars(state, edge["b"])
        if pts > 0:
            state["players"][owner]["vp"] += pts
    logs.append(f"{state['era'].title()} Era Links scored!")


def _advance_turn_or_round(state: Dict[str, Any], logs: List[str]) -> Optional[str]:
    state["actions_left"] -= 1
    if state["actions_left"] > 0:
        cur_c = state["turn_order"][state["turn_idx"]]
        if state["players"][cur_c]["hand"]:
            return cur_c

    # Advance to next player in round
    state["turn_idx"] += 1
    if state["turn_idx"] < len(state["turn_order"]):
        next_c = state["turn_order"][state["turn_idx"]]
        state["actions_left"] = 1 if (state["era"] == "CANAL" and state["round"] == 1) else 2
        return next_c

    # End of round: reorder by lowest spent_this_round, collect income, draw cards
    prev_order = list(state["turn_order"])
    new_order = sorted(prev_order, key=lambda c: (state["players"][c]["spent_this_round"], prev_order.index(c)))
    state["turn_order"] = new_order

    for c in new_order:
        p = state["players"][c]
        p["spent_this_round"] = 0
        p["cash"] = max(0, p["cash"] + p["income"])
        while len(p["hand"]) < 8 and state["draw_deck"]:
            p["hand"].append(state["draw_deck"].pop())

    all_hands_empty = all(len(state["players"][c]["hand"]) == 0 for c in new_order)
    if all_hands_empty:
        _score_links(state, logs)
        if state["era"] == "CANAL":
            # Transition to Rail Era: clear canal edges and remove Level 1 built tiles
            for edge in state["edges"].values():
                edge["owner"] = None
                edge["era_kind"] = None
            for cstate in state["cities"].values():
                for sl in cstate["slots"]:
                    if sl["tile"] and sl["tile"]["level"] == 1:
                        sl["tile"] = None
            for m in state["merchants"].values():
                m["beer"] = True
            state["draw_deck"] = build_deck(len(new_order))
            for c in new_order:
                p = state["players"][c]
                p["hand"] = [state["draw_deck"].pop() for _ in range(8) if state["draw_deck"]]
                p["discard"] = []
            state["era"] = "RAIL"
            state["round"] = 1
            state["turn_idx"] = 0
            state["actions_left"] = 2
            logs.append("--- Rail Era Begins! Level 1 industries cleared, fresh 8-card hands dealt ---")
            return new_order[0]
        else:
            # Game Finished
            top_vp = max(state["players"][c]["vp"] for c in new_order)
            tops = [c for c in new_order if state["players"][c]["vp"] == top_vp]
            if len(tops) > 1:
                top_inc = max(state["players"][c]["income"] for c in tops)
                tops = [c for c in tops if state["players"][c]["income"] == top_inc]
            state["winner"] = tops[0]
            state["phase"] = "finished"
            logs.append(f"Rail Era complete! {state['winner']} wins with {top_vp} VP!")
            return None

    state["round"] += 1
    state["turn_idx"] = 0
    state["actions_left"] = 2
    logs.append(f"--- {state['era'].title()} Round {state['round']}: Turn Order {' → '.join(new_order)} ---")
    return new_order[0]


def make_action(
    board_state: Dict[str, Any],
    color: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    state = copy.deepcopy(board_state)
    payload = payload or {}
    logs = list(state.get("log", []))

    if state.get("phase") == "finished":
        return board_state, False, "Brass: Birmingham match has ended.", None
    if color not in state["players"]:
        return board_state, False, "Player not in this game.", None

    p = state["players"][color]
    hand = p["hand"]
    if not hand:
        nxt = _advance_turn_or_round(state, logs)
        state["log"] = logs[-25:]
        return state, True, f"{color} had no cards left and passed.", nxt

    card_idx = int(payload.get("card_idx", 0))
    if not (0 <= card_idx < len(hand)):
        return board_state, False, "Select a valid card from your Hand to spend.", None
    card = hand[card_idx]

    if action_type == "loan":
        used = hand.pop(card_idx)
        p["discard"].append(used)
        p["cash"] += 30
        p["income"] = max(-10, p["income"] - 3)
        msg = f"{color} took a £30 Bank Loan (-3 Income steps)."
        logs.append(msg)
        nxt = _advance_turn_or_round(state, logs)
        state["log"] = logs[-25:]
        return state, True, msg, nxt

    if action_type == "scout":
        extra_indices = payload.get("extra_indices")
        if len(hand) < 3:
            return board_state, False, "Need at least 3 cards in Hand to Scout.", None
        if isinstance(extra_indices, list) and len(extra_indices) == 2:
            idxs = sorted({card_idx, int(extra_indices[0]), int(extra_indices[1])}, reverse=True)
        else:
            others = [i for i in range(len(hand)) if i != card_idx][:2]
            idxs = sorted([card_idx] + others, reverse=True)
        if len(idxs) != 3 or any(i < 0 or i >= len(hand) for i in idxs):
            return board_state, False, "Choose 3 distinct cards to Scout.", None
        for idx in idxs:
            p["discard"].append(hand.pop(idx))
        hand.append({"kind": "WILD_LOC", "label": "Wild Location"})
        hand.append({"kind": "WILD_IND", "label": "Wild Industry"})
        msg = f"{color} Scouted 3 cards for Wild Location + Wild Industry."
        logs.append(msg)
        nxt = _advance_turn_or_round(state, logs)
        state["log"] = logs[-25:]
        return state, True, msg, nxt

    if action_type == "develop":
        inds = payload.get("industries", [])
        if not isinstance(inds, list) or not (1 <= len(inds) <= 2):
            return board_state, False, "Develop 1 or 2 Industry tiles.", None
        tracker = {"extra": 0}
        for ind in inds:
            if ind not in INDUSTRY_SPECS or p["mat_next"][ind] >= 4:
                return board_state, False, f"Cannot Develop {ind} further.", None
            ok, err = _consume_iron(state, 1, tracker, logs)
            if not ok:
                return board_state, False, err, None
            p["mat_next"][ind] += 1
        if p["cash"] < tracker["extra"]:
            return board_state, False, f"Need £{tracker['extra']} for Iron Market.", None
        p["cash"] -= tracker["extra"]
        p["spent_this_round"] += tracker["extra"]
        p["discard"].append(hand.pop(card_idx))
        msg = f"{color} Developed {', '.join(inds)} (£{tracker['extra']})."
        logs.append(msg)
        nxt = _advance_turn_or_round(state, logs)
        state["log"] = logs[-25:]
        return state, True, msg, nxt

    if action_type == "network":
        eid = str(payload.get("edge_id", ""))
        eid2 = str(payload.get("edge_id_2", "")) if payload.get("edge_id_2") else ""
        edge = state["edges"].get(eid)
        if not edge or edge.get("owner") is not None:
            return board_state, False, "Select an empty link.", None

        net = player_network_nodes(state, color)
        if state["era"] == "CANAL":
            if not edge["canal"]:
                return board_state, False, "Rail-only route cannot be built in Canal Era.", None
            if net and edge["a"] not in net and edge["b"] not in net:
                return board_state, False, "Canal must connect to your existing network.", None
            if p["cash"] < 3:
                return board_state, False, "Canal link costs £3.", None
            p["cash"] -= 3
            p["spent_this_round"] += 3
            edge["owner"] = color
            edge["era_kind"] = "CANAL"
            p["discard"].append(hand.pop(card_idx))
            msg = f"{color} built Canal {edge['a']}—{edge['b']} (£3)."
        else:
            if not edge["rail"]:
                return board_state, False, "Canal-only route cannot have Rails.", None
            if net and edge["a"] not in net and edge["b"] not in net:
                return board_state, False, "Rail link must connect to your network.", None
            if eid2:
                edge2 = state["edges"].get(eid2)
                if not edge2 or edge2.get("owner") is not None or not edge2["rail"] or eid2 == eid:
                    return board_state, False, "Second Rail edge is invalid.", None
                tracker = {"extra": 0}
                ok, err = _consume_coal(state, edge["a"], 1, tracker, logs)
                if not ok:
                    return board_state, False, err, None
                edge["owner"] = color
                edge["era_kind"] = "RAIL"
                ok2, err2 = _consume_coal(state, edge2["a"], 1, tracker, logs)
                if not ok2:
                    return board_state, False, err2, None
                ok_b, err_b = _consume_beer(state, color, edge2["a"], 1, logs)
                if not ok_b:
                    return board_state, False, err_b, None
                total_cost = 15 + tracker["extra"]
                if p["cash"] < total_cost:
                    return board_state, False, f"Double Rail requires £{total_cost}.", None
                p["cash"] -= total_cost
                p["spent_this_round"] += total_cost
                edge2["owner"] = color
                edge2["era_kind"] = "RAIL"
                p["discard"].append(hand.pop(card_idx))
                msg = f"{color} built Double Rail {edge['a']}—{edge['b']} & {edge2['a']}—{edge2['b']} (£{total_cost})."
            else:
                tracker = {"extra": 0}
                ok, err = _consume_coal(state, edge["a"], 1, tracker, logs)
                if not ok:
                    return board_state, False, err, None
                total_cost = 5 + tracker["extra"]
                if p["cash"] < total_cost:
                    return board_state, False, f"Rail costs £{total_cost}.", None
                p["cash"] -= total_cost
                p["spent_this_round"] += total_cost
                edge["owner"] = color
                edge["era_kind"] = "RAIL"
                p["discard"].append(hand.pop(card_idx))
                msg = f"{color} built Rail {edge['a']}—{edge['b']} (£{total_cost})."

        logs.append(msg)
        nxt = _advance_turn_or_round(state, logs)
        state["log"] = logs[-25:]
        return state, True, msg, nxt

    if action_type == "build":
        city_id = str(payload.get("city_id", ""))
        slot_idx = int(payload.get("slot_idx", 0))
        ind = str(payload.get("industry", ""))
        cstate = state["cities"].get(city_id)
        if not cstate or not (0 <= slot_idx < len(cstate["slots"])):
            return board_state, False, "Invalid city or building slot.", None
        slot = cstate["slots"][slot_idx]
        if slot.get("tile") is not None:
            return board_state, False, "Slot already occupied.", None
        if not ind or ind not in slot["allowed"]:
            ind = slot["allowed"][0]
        if ind not in slot["allowed"]:
            return board_state, False, f"{city_id} slot cannot build {ind}.", None

        # Canal Era rule: at most 1 industry per player per city
        if state["era"] == "CANAL" and any(sl["tile"] and sl["tile"]["owner"] == color for sl in cstate["slots"]):
            return board_state, False, "Canal Era allows only 1 tile per player in each city.", None

        # Validate card permission
        net = player_network_nodes(state, color)
        ckind = card["kind"]
        if ckind == "LOCATION":
            if card["city"] != city_id:
                return board_state, False, f"Location card requires building in {card['city']}.", None
        elif ckind == "INDUSTRY":
            if card["industry"] != ind:
                return board_state, False, f"Industry card requires building {card['industry']}.", None
            if net and city_id not in net:
                return board_state, False, "Industry card requires building inside your connected network.", None
        elif ckind not in ("WILD_LOC", "WILD_IND"):
            return board_state, False, "Invalid card type.", None

        lvl_idx = p["mat_next"][ind]
        if lvl_idx >= 4:
            return board_state, False, f"No {ind} tiles remaining on your mat.", None
        spec = INDUSTRY_SPECS[ind][lvl_idx]
        if state["era"] == "CANAL" and spec.get("rail_only"):
            return board_state, False, f"Level {spec['level']} {ind} is Rail Era only.", None
        if state["era"] == "RAIL" and spec.get("canal_only"):
            return board_state, False, f"Level {spec['level']} {ind} is Canal Era only (Develop first!).", None

        tracker = {"extra": 0}
        ok_c, err_c = _consume_coal(state, city_id, spec["coal"], tracker, logs)
        if not ok_c:
            return board_state, False, err_c, None
        ok_i, err_i = _consume_iron(state, spec["iron"], tracker, logs)
        if not ok_i:
            return board_state, False, err_i, None

        total_cost = spec["cost"] + tracker["extra"]
        if p["cash"] < total_cost:
            return board_state, False, f"Insufficient funds (£{total_cost} required).", None

        p["cash"] -= total_cost
        p["spent_this_round"] += total_cost
        p["mat_next"][ind] += 1

        new_tile: Dict[str, Any] = {
            "owner": color,
            "industry": ind,
            "level": spec["level"],
            "vp": spec["vp"],
            "inc": spec["inc"],
            "flipped": False,
            "beer_sell": spec.get("beer_sell", 0),
        }
        if ind == "COAL":
            cubes = spec["cubes"]
            comp = connected_component(state, city_id)
            sold_cash = 0
            if any(port in comp for port in _mer_ports()):
                while cubes > 0 and state["coal_market"] < 14:
                    state["coal_market"] += 1
                    sold_cash += coal_market_price(state["coal_market"])
                    cubes -= 1
            new_tile["cubes"] = cubes
            p["cash"] += sold_cash
            if cubes == 0:
                _flip_tile(state, new_tile, logs)
        elif ind == "IRON":
            cubes = spec["cubes"]
            sold_cash = 0
            while cubes > 0 and state["iron_market"] < 10:
                state["iron_market"] += 1
                sold_cash += iron_market_price(state["iron_market"])
                cubes -= 1
            new_tile["cubes"] = cubes
            p["cash"] += sold_cash
            if cubes == 0:
                _flip_tile(state, new_tile, logs)
        elif ind == "BREWERY":
            new_tile["barrels"] = 1 if state["era"] == "CANAL" else 2

        slot["tile"] = new_tile
        p["discard"].append(hand.pop(card_idx))
        msg = f"{color} built L{spec['level']} {ind} in {city_id} (£{total_cost})."
        logs.append(msg)
        nxt = _advance_turn_or_round(state, logs)
        state["log"] = logs[-25:]
        return state, True, msg, nxt

    if action_type == "sell":
        city_id = str(payload.get("city_id", ""))
        slot_idx = int(payload.get("slot_idx", 0))
        merchant_id = str(payload.get("merchant_id", ""))
        cstate = state["cities"].get(city_id)
        mer = state["merchants"].get(merchant_id)
        if not cstate or not mer or not (0 <= slot_idx < len(cstate["slots"])):
            return board_state, False, "Choose an unflipped Cotton, Manufactures, or Pottery tile and Merchant.", None
        tile = cstate["slots"][slot_idx].get("tile")
        if not tile or tile["owner"] != color or tile.get("flipped"):
            return board_state, False, "Selected tile cannot be sold.", None
        if tile["industry"] not in mer["accept"]:
            return board_state, False, f"{merchant_id} only buys {', '.join(mer['accept'])}.", None
        comp = connected_component(state, city_id)
        if merchant_id not in comp:
            return board_state, False, f"{city_id} must be connected to {merchant_id} via links.", None

        ok_b, err_b = _consume_beer(state, color, city_id, tile.get("beer_sell", 1), logs, merchant_id=merchant_id)
        if not ok_b:
            return board_state, False, err_b, None

        _flip_tile(state, tile, logs)
        p["discard"].append(hand.pop(card_idx))
        msg = f"{color} sold L{tile['level']} {tile['industry']} to {merchant_id}!"
        logs.append(msg)
        nxt = _advance_turn_or_round(state, logs)
        state["log"] = logs[-25:]
        return state, True, msg, nxt

    return board_state, False, f"Unknown Brass action: {action_type}", None
