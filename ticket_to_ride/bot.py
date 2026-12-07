import heapq
import random
from typing import Any, Dict, List, Optional, Set, Tuple

from .logic import _best_payment
from .map_data import LENGTH_POINTS, ROUTES, TICKETS, are_cities_connected


def _shortest_path_routes(claimed: List[Optional[str]], color: str, start: str, goal: str) -> Set[int]:
    """Find unclaimed route IDs along minimum-car path from start to goal using owned routes as 0 cost."""
    adj: Dict[str, List[Tuple[str, int, int]]] = {}
    player_count_penalty = 0
    for r in ROUTES:
        owner = claimed[r["id"]]
        if owner == color:
            adj.setdefault(r["city1"], []).append((r["city2"], 0, -1))
            adj.setdefault(r["city2"], []).append((r["city1"], 0, -1))
        elif owner is None:
            adj.setdefault(r["city1"], []).append((r["city2"], r["length"], r["id"]))
            adj.setdefault(r["city2"], []).append((r["city1"], r["length"], r["id"]))

    dist: Dict[str, int] = {start: 0}
    prev_edge: Dict[str, Tuple[str, int]] = {}
    pq: List[Tuple[int, str]] = [(0, start)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist.get(u, 99999):
            continue
        if u == goal:
            break
        for v, w, eid in adj.get(u, []):
            nd = d + w + player_count_penalty
            if nd < dist.get(v, 99999):
                dist[v] = nd
                prev_edge[v] = (u, eid)
                heapq.heappush(pq, (nd, v))

    if goal not in dist:
        return set()
    needed: Set[int] = set()
    cur = goal
    while cur != start and cur in prev_edge:
        u, eid = prev_edge[cur]
        if eid != -1:
            needed.add(eid)
        cur = u
    return needed


def _claimable_routes(board_state: Dict[str, Any], color: str) -> List[Dict[str, Any]]:
    claimed = board_state["claimed_routes"]
    hand = board_state["hands"][color]
    trains = board_state["trains_left"][color]
    n_players = len(board_state["turn_order"])

    out = []
    for r in ROUTES:
        if claimed[r["id"]] is not None or trains < r["length"]:
            continue
        if r["is_double"]:
            pair = tuple(sorted((r["city1"], r["city2"])))
            sib_owners = [
                claimed[sr["id"]]
                for sr in ROUTES
                if sr["id"] != r["id"] and tuple(sorted((sr["city1"], sr["city2"]))) == pair and claimed[sr["id"]] is not None
            ]
            if (n_players <= 3 and sib_owners) or (color in sib_owners):
                continue
        pay = _best_payment(hand, r["length"], r["color"])
        if pay:
            out.append({"route": r, "pay": pay})
    return out


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    phase = board_state.get("phase", "play")
    if phase == "finished":
        return None

    if phase == "keep_tickets":
        pending = board_state.get("pending_tickets", [])
        min_keep = board_state.get("min_keep", 1)
        if not pending:
            return None
        # Keep lowest point (easiest) tickets up to min_keep (or already connected ones!)
        claimed = board_state["claimed_routes"]
        scored = []
        for idx, tid in enumerate(pending):
            tmeta = TICKETS[tid]
            conn = are_cities_connected(claimed, bot_color, tmeta["city1"], tmeta["city2"])
            scored.append((0 if conn else tmeta["points"], idx))
        scored.sort()
        chosen = [idx for _, idx in scored[:min_keep]]
        return ("keep_tickets", {"indices": chosen})

    # Normal "play" phase
    draws_left = board_state.get("draws_left", 2)
    claimed = board_state["claimed_routes"]
    market = board_state.get("market", [])

    # Compute priority route IDs toward active incomplete tickets
    needed_routes: Set[int] = set()
    needed_colors: Set[str] = set()
    for tid in board_state.get("tickets", {}).get(bot_color, []):
        tmeta = TICKETS[tid]
        if not are_cities_connected(claimed, bot_color, tmeta["city1"], tmeta["city2"]):
            path_ids = _shortest_path_routes(claimed, bot_color, tmeta["city1"], tmeta["city2"])
            needed_routes.update(path_ids)
            for rid in path_ids:
                if ROUTES[rid]["color"] != "GRAY":
                    needed_colors.add(ROUTES[rid]["color"])

    if draws_left == 2:
        claimables = _claimable_routes(board_state, bot_color)
        if claimables:
            if difficulty == "easy":
                c = random.choice(claimables)
                return ("claim_route", {"route_id": c["route"]["id"], "pay_color": c["pay"][0]})

            # Prioritize routes that advance a destination ticket, then highest point value
            best = max(
                claimables,
                key=lambda item: (
                    20 if item["route"]["id"] in needed_routes else 0
                ) + LENGTH_POINTS[item["route"]["length"]] - item["pay"][2] * 1.5,
            )
            if best["route"]["id"] in needed_routes or best["route"]["length"] >= 4 or len(board_state["hands"][bot_color]) >= 8:
                return ("claim_route", {"route_id": best["route"]["id"], "pay_color": best["pay"][0]})

    # Draw card from Market (matching needed route colors or Loco if draws_left == 2) or Deck
    for idx, card in enumerate(market):
        if card == "LOCO" and draws_left == 2 and difficulty != "easy":
            return ("draw_market", {"index": idx})
        if card != "LOCO" and card in needed_colors:
            return ("draw_market", {"index": idx})

    if board_state.get("train_deck") or board_state.get("train_discard"):
        return ("draw_deck", {})

    for idx, card in enumerate(market):
        if card != "LOCO" or draws_left == 2:
            return ("draw_market", {"index": idx})

    return None
