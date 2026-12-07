import copy
import random
from typing import Any, Dict, List, Optional, Tuple

from .map_data import (
    LENGTH_POINTS,
    ROUTES,
    TICKETS,
    TRAIN_CARD_COLORS,
    TTR_COLORS,
    are_cities_connected,
    longest_continuous_path,
)


def _build_train_deck() -> List[str]:
    deck: List[str] = []
    for c in TRAIN_CARD_COLORS:
        deck.extend([c] * (14 if c == "LOCO" else 12))
    random.shuffle(deck)
    return deck


def _draw_one_train(state: Dict[str, Any]) -> Optional[str]:
    if not state["train_deck"] and state["train_discard"]:
        state["train_deck"] = list(state["train_discard"])
        state["train_discard"] = []
        random.shuffle(state["train_deck"])
    if not state["train_deck"]:
        return None
    return state["train_deck"].pop()


def _refresh_market(state: Dict[str, Any]) -> None:
    """Fill market to 5 cards and enforce <=2 face-up Locomotives when possible."""
    for _ in range(6):
        while len(state["market"]) < 5:
            card = _draw_one_train(state)
            if card is None:
                break
            state["market"].append(card)
        loco_cnt = sum(1 for c in state["market"] if c == "LOCO")
        if loco_cnt < 3:
            return
        # Check if enough non-locos remain anywhere before wiping
        non_loco_pool = sum(1 for c in state["train_deck"] + state["train_discard"] if c != "LOCO")
        if non_loco_pool < 3:
            return
        state["train_discard"].extend(state["market"])
        state["market"] = []


def initialize_board(active_colors: Optional[List[str]] = None, difficulty: str = "medium") -> Dict[str, Any]:
    colors = [c for c in (active_colors or ["RED", "BLUE"]) if c in TTR_COLORS]
    if len(colors) < 2:
        colors = ["RED", "BLUE"]

    train_deck = _build_train_deck()
    train_discard: List[str] = []
    hands: Dict[str, List[str]] = {c: [] for c in colors}
    for c in colors:
        for _ in range(4):
            hands[c].append(train_deck.pop())

    ticket_deck = [t["id"] for t in TICKETS]
    random.shuffle(ticket_deck)
    setup_tickets: Dict[str, List[int]] = {}
    kept_tickets: Dict[str, List[int]] = {c: [] for c in colors}
    for c in colors:
        setup_tickets[c] = [ticket_deck.pop() for _ in range(3)]

    state: Dict[str, Any] = {
        "claimed_routes": [None] * len(ROUTES),
        "train_deck": train_deck,
        "train_discard": train_discard,
        "market": [],
        "hands": hands,
        "ticket_deck": ticket_deck,
        "setup_tickets": setup_tickets,
        "tickets": kept_tickets,
        "pending_tickets": [],
        "min_keep": 2,
        "trains_left": {c: 45 for c in colors},
        "scores": {c: 0 for c in colors},
        "turn_order": list(colors),
        "phase": "keep_tickets",  # first player chooses >= 2 opening tickets first
        "draws_left": 2,
        "final_turns_left": None,
        "ticket_results": None,
        "longest_route_winners": [],
        "difficulty": difficulty,
        "winner": None,
    }
    state["pending_tickets"] = setup_tickets.pop(colors[0])
    _refresh_market(state)
    return state


def _best_payment(hand: List[str], route_len: int, route_color: str, pref_color: Optional[str] = None) -> Optional[Tuple[str, int, int]]:
    """Return (card_color_used, color_cards_spent, locos_spent) or None if unaffordable."""
    counts: Dict[str, int] = {}
    for c in hand:
        counts[c] = counts.get(c, 0) + 1
    locos = counts.get("LOCO", 0)

    candidates = [route_color] if route_color != "GRAY" else [c for c in TRAIN_CARD_COLORS if c != "LOCO"]
    if route_color == "GRAY" and pref_color and pref_color in candidates:
        candidates = [pref_color]

    best: Optional[Tuple[str, int, int]] = None
    for col in candidates:
        col_cnt = counts.get(col, 0)
        if col_cnt + locos >= route_len:
            use_col = min(col_cnt, route_len)
            use_loco = route_len - use_col
            if best is None or use_loco < best[2]:
                best = (col, use_col, use_loco)
    return best


def _finalize_game(state: Dict[str, Any]) -> Tuple[str, str]:
    claimed = state["claimed_routes"]
    scores = state["scores"]
    ticket_results: Dict[str, List[Dict[str, Any]]] = {}

    for col in state["turn_order"]:
        res_list = []
        for tid in state["tickets"].get(col, []):
            tmeta = TICKETS[tid]
            done = are_cities_connected(claimed, col, tmeta["city1"], tmeta["city2"])
            pts = tmeta["points"]
            scores[col] += pts if done else -pts
            res_list.append({"id": tid, "completed": done, "points": pts})
        ticket_results[col] = res_list

    # Longest continuous path bonus (+10)
    path_lens = {col: longest_continuous_path(claimed, col) for col in state["turn_order"]}
    max_len = max(path_lens.values()) if path_lens else 0
    longest_winners = [col for col, pl in path_lens.items() if pl == max_len and pl > 0]
    for lw in longest_winners:
        scores[lw] += 10

    state["ticket_results"] = ticket_results
    state["longest_route_winners"] = longest_winners

    max_score = max(scores.values())
    winners = [c for c, sc in scores.items() if sc == max_score]
    state["winner"] = winners[0]
    state["phase"] = "finished"
    bonus_note = f" Longest Route (+10): {', '.join(longest_winners)} ({max_len})." if longest_winners else ""
    return winners[0], f"Final scoring complete!{bonus_note} {winners[0]} wins with {max_score} pts!"


def _advance_turn(state: Dict[str, Any], cur_color: str, prefix: str) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    # Check final round countdown
    if state.get("final_turns_left") is not None:
        state["final_turns_left"] -= 1
        if state["final_turns_left"] <= 0:
            _, end_msg = _finalize_game(state)
            return state, True, f"{prefix} {end_msg}", None
    elif state["trains_left"][cur_color] <= 2:
        state["final_turns_left"] = len(state["turn_order"])
        prefix += f" FINAL ROUND triggered ({cur_color} has {state['trains_left'][cur_color]} trains left)!"

    order = state["turn_order"]
    nxt_col = order[(order.index(cur_color) + 1) % len(order)]
    state["draws_left"] = 2

    # If next player still needs to choose opening Destination Tickets
    if nxt_col in state.get("setup_tickets", {}):
        state["pending_tickets"] = state["setup_tickets"].pop(nxt_col)
        state["min_keep"] = 2
        state["phase"] = "keep_tickets"
    else:
        state["pending_tickets"] = []
        state["phase"] = "play"
    return state, True, prefix, nxt_col


def make_action(
    board_state: Dict[str, Any],
    color: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    state = copy.deepcopy(board_state)
    payload = payload or {}
    if color not in state["turn_order"]:
        return board_state, False, "Player not in this Ticket to Ride game.", None
    if state.get("phase") == "finished":
        return board_state, False, "Match already finished.", None

    phase = state.get("phase", "play")

    if action_type == "keep_tickets":
        if phase != "keep_tickets" or not state.get("pending_tickets"):
            return board_state, False, "No tickets awaiting selection.", None
        indices = payload.get("indices", [])
        pending = state["pending_tickets"]
        min_keep = state.get("min_keep", 1)
        clean_idx = sorted(set(int(i) for i in indices if 0 <= int(i) < len(pending)))
        if len(clean_idx) < min_keep:
            return board_state, False, f"Must keep at least {min_keep} Destination Ticket(s).", None

        kept = [pending[i] for i in clean_idx]
        discarded = [pending[i] for i in range(len(pending)) if i not in clean_idx]
        state["tickets"][color].extend(kept)
        # Put discarded tickets at bottom of ticket deck
        state["ticket_deck"] = discarded + state["ticket_deck"]
        state["pending_tickets"] = []

        # Opening setup moves straight into normal play on the same turn; mid-game ticket draw ends turn!
        if min_keep == 2:
            state["phase"] = "play"
            state["draws_left"] = 2
            return state, True, f"{color} kept {len(kept)} starting Destination Ticket(s).", None
        return _advance_turn(state, color, f"{color} kept {len(kept)} new Destination Ticket(s).")

    if phase != "play":
        return board_state, False, "Choose Destination Tickets first.", None

    if action_type == "draw_market":
        idx = int(payload.get("index", -1))
        if not (0 <= idx < len(state["market"])):
            return board_state, False, "Invalid face-up market slot.", None
        card = state["market"][idx]
        if card == "LOCO" and state["draws_left"] == 1:
            return board_state, False, "Cannot take a face-up Locomotive as your second card draw.", None

        state["market"].pop(idx)
        state["hands"][color].append(card)
        _refresh_market(state)

        if card == "LOCO" or state["draws_left"] == 1:
            return _advance_turn(state, color, f"{color} drew {card} from the Market.")
        state["draws_left"] = 1
        # If no remaining card can be drawn (empty deck & only LOCO left in market), end turn cleanly
        if not state["train_deck"] and not state["train_discard"] and all(c == "LOCO" for c in state["market"]):
            return _advance_turn(state, color, f"{color} drew {card}. No valid second draw available.")
        return state, True, f"{color} drew {card} from the Market (1 draw left).", None

    if action_type == "draw_deck":
        card = _draw_one_train(state)
        if card is None:
            if state["draws_left"] == 1:
                return _advance_turn(state, color, f"{color} ended draw (deck empty).")
            return board_state, False, "Train card deck is empty.", None
        state["hands"][color].append(card)
        if state["draws_left"] == 1:
            return _advance_turn(state, color, f"{color} drew a blind card from the deck.")
        state["draws_left"] = 1
        return state, True, f"{color} drew 1 blind card from the deck (1 draw left).", None

    if action_type == "draw_tickets":
        if state["draws_left"] != 2:
            return board_state, False, "Cannot draw Destination Tickets mid-card-draw.", None
        if not state["ticket_deck"]:
            return board_state, False, "Destination Ticket deck is empty.", None
        drawn = []
        for _ in range(min(3, len(state["ticket_deck"]))):
            drawn.append(state["ticket_deck"].pop())
        state["pending_tickets"] = drawn
        state["min_keep"] = 1
        state["phase"] = "keep_tickets"
        return state, True, f"{color} drew {len(drawn)} Destination Ticket(s) to review.", None

    if action_type == "claim_route":
        if state["draws_left"] != 2:
            return board_state, False, "Finish drawing cards before claiming a route next turn.", None
        rid = int(payload.get("route_id", -1))
        if not (0 <= rid < len(ROUTES)):
            return board_state, False, "Invalid route.", None
        if state["claimed_routes"][rid] is not None:
            return board_state, False, "Route is already claimed.", None

        route = ROUTES[rid]
        if state["trains_left"][color] < route["length"]:
            return board_state, False, "Not enough train cars remaining for this route.", None

        # Double route validation
        if route["is_double"]:
            pair = tuple(sorted((route["city1"], route["city2"])))
            sibling_owners = [
                state["claimed_routes"][r["id"]]
                for r in ROUTES
                if r["id"] != rid and tuple(sorted((r["city1"], r["city2"]))) == pair and state["claimed_routes"][r["id"]] is not None
            ]
            if len(state["turn_order"]) <= 3 and sibling_owners:
                return board_state, False, "Parallel double routes are locked in 2–3 player games.", None
            if color in sibling_owners:
                return board_state, False, "You cannot claim both parallel tracks between the same two cities.", None

        pref_color = payload.get("pay_color")
        pay = _best_payment(state["hands"][color], route["length"], route["color"], pref_color)
        if not pay:
            return board_state, False, "Insufficient matching Train Cards (+Locomotives) to claim this route.", None

        card_col, use_col, use_loco = pay
        for _ in range(use_col):
            state["hands"][color].remove(card_col)
            state["train_discard"].append(card_col)
        for _ in range(use_loco):
            state["hands"][color].remove("LOCO")
            state["train_discard"].append("LOCO")

        state["claimed_routes"][rid] = color
        state["trains_left"][color] -= route["length"]
        pts = LENGTH_POINTS[route["length"]]
        state["scores"][color] += pts

        msg = f"{color} claimed {route['city1']} ↔ {route['city2']} ({route['length']} cars, +{pts} pts)."
        return _advance_turn(state, color, msg)

    return board_state, False, f"Unknown Ticket to Ride action: {action_type}", None
