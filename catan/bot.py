import random
from typing import Any, Dict, Optional, Tuple
from .rules import (
    PIP_WEIGHTS,
    RESOURCES,
    TOPOLOGY,
    can_build_road,
    can_build_settlement,
    can_place_settlement_setup,
    get_player_trade_rate,
)


def _score_vertex(board_state: Dict[str, Any], v_id: int) -> float:
    v = TOPOLOGY["vertices"][v_id]
    score = 0.0
    seen_res = set()
    for h_idx in v["adj_hexes"]:
        hx = board_state["hexes"][h_idx]
        res = hx["resource"]
        num = hx["number"]
        if res == "desert" or num is None:
            continue
        pips = PIP_WEIGHTS.get(num, 0)
        score += pips * 2.0
        if res not in seen_res:
            seen_res.add(res)
            score += 2.5
        if res in ("brick", "wood", "ore", "wheat"):
            score += 0.6
    return score


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    phase = board_state.get("phase", "main")
    diff = (difficulty or "medium").lower()
    pdata = board_state["players"][bot_color]
    res = pdata["resources"]

    if phase == "setup_settlement":
        candidates = [v["id"] for v in TOPOLOGY["vertices"] if can_place_settlement_setup(board_state, v["id"])]
        if not candidates:
            return None
        candidates.sort(key=lambda vid: _score_vertex(board_state, vid), reverse=True)
        pool = candidates[:4] if diff == "easy" else candidates[:1]
        return "place_settlement", {"vertex_id": random.choice(pool)}

    if phase == "setup_road":
        touch_v = board_state.get("pending_setup_vertex")
        candidates = [
            e["id"]
            for e in TOPOLOGY["edges"]
            if can_build_road(board_state, bot_color, e["id"], must_touch_vertex=touch_v)
        ]
        if not candidates:
            return None
        # Point road toward best nearby unoccupied vertex
        def road_score(eid: int) -> float:
            edge = TOPOLOGY["edges"][eid]
            other_v = edge["v2"] if edge["v1"] == touch_v else edge["v1"]
            best = 0.0
            for nv in TOPOLOGY["vertices"][other_v]["adj_vertices"]:
                if can_place_settlement_setup(board_state, nv):
                    best = max(best, _score_vertex(board_state, nv))
            return best

        candidates.sort(key=road_score, reverse=True)
        return "place_road", {"edge_id": candidates[0]}

    if phase == "roll":
        return "roll_dice", {}

    if phase == "robber":
        cur_robber = board_state.get("robber_hex", 0)
        hex_scores = []
        for hx in board_state["hexes"]:
            hid = hx["id"]
            if hid == cur_robber:
                continue
            opp_weight = 0.0
            own_weight = 0.0
            pips = PIP_WEIGHTS.get(hx["number"] or 0, 1)
            for v_str, s in board_state["settlements"].items():
                if hid in TOPOLOGY["vertices"][int(v_str)]["adj_hexes"]:
                    mult = 2 if s["type"] == "city" else 1
                    if s["color"] == bot_color:
                        own_weight += mult * pips
                    else:
                        opp_weight += mult * pips
            hex_scores.append((opp_weight - own_weight * 2.0, hid))
        hex_scores.sort(reverse=True)
        chosen_hex = hex_scores[0][1] if hex_scores else ((cur_robber + 1) % 19)
        return "move_robber", {"hex_id": chosen_hex}

    # Main phase
    free_roads = int(board_state.get("free_roads_left", 0))
    if free_roads > 0:
        r_candidates = [e["id"] for e in TOPOLOGY["edges"] if can_build_road(board_state, bot_color, e["id"])]
        if r_candidates:
            return "build_road", {"edge_id": random.choice(r_candidates)}

    # Play knight if robber is currently hurting us
    if not board_state.get("played_dev_this_turn"):
        if "knight" in pdata["dev_cards"]:
            robber_hex = board_state.get("robber_hex")
            hurting = any(
                s["color"] == bot_color and robber_hex in TOPOLOGY["vertices"][int(v_str)]["adj_hexes"]
                for v_str, s in board_state["settlements"].items()
            )
            if hurting or pdata["knights"] == 2:
                return "play_knight", {}
        if "road_building" in pdata["dev_cards"]:
            r_candidates = [e["id"] for e in TOPOLOGY["edges"] if can_build_road(board_state, bot_color, e["id"])]
            if len(r_candidates) >= 2:
                return "play_road_building", {}
        if "year_of_plenty" in pdata["dev_cards"]:
            needed = [r for r in ("ore", "wheat", "brick", "wood") if res.get(r, 0) < 2]
            r1 = needed[0] if needed else "ore"
            r2 = needed[1] if len(needed) > 1 else "wheat"
            return "play_year_of_plenty", {"res1": r1, "res2": r2}
        if "monopoly" in pdata["dev_cards"]:
            best_res = max(
                RESOURCES,
                key=lambda r: sum(
                    pd["resources"].get(r, 0)
                    for col, pd in board_state["players"].items()
                    if col != bot_color
                ),
            )
            return "play_monopoly", {"resource": best_res}

    # 1. Upgrade Settlement -> City
    own_cities = sum(1 for s in board_state["settlements"].values() if s["color"] == bot_color and s["type"] == "city")
    if own_cities < 4 and res.get("wheat", 0) >= 2 and res.get("ore", 0) >= 3:
        upgradeable = [
            int(v_str)
            for v_str, s in board_state["settlements"].items()
            if s["color"] == bot_color and s["type"] == "settlement"
        ]
        if upgradeable:
            upgradeable.sort(key=lambda vid: _score_vertex(board_state, vid), reverse=True)
            return "build_city", {"vertex_id": upgradeable[0]}

    # 2. Build Settlement
    own_sett = sum(1 for s in board_state["settlements"].values() if s["color"] == bot_color and s["type"] == "settlement")
    if own_sett < 5 and res.get("wood", 0) >= 1 and res.get("brick", 0) >= 1 and res.get("sheep", 0) >= 1 and res.get("wheat", 0) >= 1:
        s_candidates = [v["id"] for v in TOPOLOGY["vertices"] if can_build_settlement(board_state, bot_color, v["id"])]
        if s_candidates:
            s_candidates.sort(key=lambda vid: _score_vertex(board_state, vid), reverse=True)
            return "build_settlement", {"vertex_id": s_candidates[0]}

    # 3. Build Road (expand toward open settlement spot)
    own_roads = sum(1 for c in board_state["roads"].values() if c == bot_color)
    if own_roads < 15 and res.get("wood", 0) >= 1 and res.get("brick", 0) >= 1 and own_roads < 10:
        r_candidates = [e["id"] for e in TOPOLOGY["edges"] if can_build_road(board_state, bot_color, e["id"])]
        if r_candidates:
            def expand_score(eid: int) -> float:
                edge = TOPOLOGY["edges"][eid]
                sc = 0.0
                for v in (edge["v1"], edge["v2"]):
                    if can_build_settlement(board_state, bot_color, v):
                        sc += 10.0 + _score_vertex(board_state, v)
                    for nv in TOPOLOGY["vertices"][v]["adj_vertices"]:
                        if can_place_settlement_setup(board_state, nv):
                            sc += _score_vertex(board_state, nv) * 0.4
                return sc
            r_candidates.sort(key=expand_score, reverse=True)
            if expand_score(r_candidates[0]) > 0 or diff != "easy":
                return "build_road", {"edge_id": r_candidates[0]}

    # 4. Bank trade if holding surplus cards (>= trade rate)
    if diff != "easy":
        for give_r in RESOURCES:
            rate = get_player_trade_rate(board_state, bot_color, give_r)
            if res.get(give_r, 0) >= rate + 1:
                need_r = min(RESOURCES, key=lambda r: res.get(r, 0))
                if need_r != give_r:
                    return "bank_trade", {"give": give_r, "receive": need_r}

    # 5. Buy Dev Card
    if board_state.get("dev_deck") and res.get("sheep", 0) >= 1 and res.get("wheat", 0) >= 1 and res.get("ore", 0) >= 1:
        return "buy_dev_card", {}

    return "end_turn", {}
