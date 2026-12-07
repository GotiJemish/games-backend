import random
from typing import Any, Dict, List, Optional, Tuple

from .logic import make_action
from .map_data import INDUSTRY_SPECS, NODES, connected_component, player_network_nodes


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    p = board_state["players"].get(bot_color)
    if not p or board_state.get("phase") == "finished":
        return None
    hand = p["hand"]
    if not hand:
        return ("loan", {"card_idx": 0})

    candidates: List[Tuple[int, str, Dict[str, Any]]] = []

    # 1. Try Selling any unflipped COTTON / MANUF / POTTERY connected to matching Merchant
    for cid, cstate in board_state["cities"].items():
        for sidx, sl in enumerate(cstate["slots"]):
            t = sl.get("tile")
            if t and t["owner"] == bot_color and not t.get("flipped") and t["industry"] in ("COTTON", "MANUF", "POTTERY"):
                comp = connected_component(board_state, cid)
                for mid, mer in board_state["merchants"].items():
                    if mid in comp and t["industry"] in mer["accept"]:
                        pay = {"card_idx": 0, "city_id": cid, "slot_idx": sidx, "merchant_id": mid}
                        _, ok, _, _ = make_action(board_state, bot_color, "sell", pay)
                        if ok:
                            candidates.append((100 + t["vp"] * 5, "sell", pay))

    # 2. Try Building from Hand
    for c_idx, card in enumerate(hand):
        if card["kind"] == "LOCATION":
            cities_to_try = [card["city"]]
        elif card["kind"] == "WILD_LOC":
            cities_to_try = [k for k, v in NODES.items() if v["kind"] == "CITY"]
        else:
            net = player_network_nodes(board_state, bot_color)
            cities_to_try = list(net) if net else list(board_state["cities"].keys())

        for cid in cities_to_try:
            cstate = board_state["cities"].get(cid)
            if not cstate:
                continue
            for sidx, sl in enumerate(cstate["slots"]):
                if sl.get("tile") is not None:
                    continue
                for ind in sl["allowed"]:
                    if card["kind"] == "INDUSTRY" and card["industry"] != ind:
                        continue
                    pay = {"card_idx": c_idx, "city_id": cid, "slot_idx": sidx, "industry": ind}
                    _, ok, _, _ = make_action(board_state, bot_color, "build", pay)
                    if ok:
                        lvl = p["mat_next"][ind]
                        vp_est = INDUSTRY_SPECS[ind][lvl]["vp"] if lvl < 4 else 1
                        score = 60 + vp_est * 3 + (15 if ind in ("COAL", "IRON", "BREWERY") else 5)
                        candidates.append((score, "build", pay))

    # 3. Try Building Canal / Rail Link
    for eid, edge in board_state["edges"].items():
        if edge.get("owner") is None:
            pay = {"card_idx": len(hand) - 1, "edge_id": eid}
            _, ok, _, _ = make_action(board_state, bot_color, "network", pay)
            if ok:
                candidates.append((45, "network", pay))

    # 4. Try Develop if rich in Cash & Rail Era approaching
    for ind in ("COTTON", "POTTERY", "MANUF"):
        if p["mat_next"][ind] == 0:
            pay = {"card_idx": len(hand) - 1, "industries": [ind]}
            _, ok, _, _ = make_action(board_state, bot_color, "develop", pay)
            if ok:
                candidates.append((35, "develop", pay))

    # 5. Fallback Loan
    if p["cash"] < 14:
        candidates.append((80 if p["cash"] < 6 else 25, "loan", {"card_idx": len(hand) - 1}))

    candidates.append((5, "loan", {"card_idx": 0}))
    candidates.sort(key=lambda x: x[0], reverse=True)

    if difficulty == "easy" and len(candidates) > 2:
        picked = random.choice(candidates[:3])
        return picked[1], picked[2]
    return candidates[0][1], candidates[0][2]
