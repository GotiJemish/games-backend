import random
from typing import Any, Dict, List, Optional, Tuple

TEEN_PATTI_SEATS: List[str] = ["PLAYER_1", "PLAYER_2", "PLAYER_3", "PLAYER_4", "PLAYER_5", "PLAYER_6"]
SUITS: List[str] = ["S", "H", "C", "D"]
RANKS: List[str] = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]
RANK_VALUES: Dict[str, int] = {r: idx + 2 for idx, r in enumerate(RANKS)}
SUIT_SYMBOLS: Dict[str, str] = {"S": "♠", "H": "♥", "C": "♣", "D": "♦"}

STARTING_CHIPS = 1000
BOOT_AMOUNT = 10
MAX_CHAAL_LIMIT = 320


def card_suit(card: str) -> str:
    return card[-1]


def card_rank(card: str) -> str:
    return card[:-1]


def card_value(card: str) -> int:
    return RANK_VALUES.get(card_rank(card), 0)


def format_card(card: str) -> str:
    return f"{card_rank(card)}{SUIT_SYMBOLS.get(card_suit(card), card_suit(card))}"


def evaluate_hand(cards: List[str]) -> Tuple[int, Tuple[int, ...], str]:
    """
    Returns (category_rank, tie_breakers, human_readable_name):
      6: Trail (Three of a Kind)
      5: Pure Sequence (Straight Flush)
      4: Sequence (Straight) — A-2-3 is 2nd highest after A-K-Q
      3: Color (Flush)
      2: Pair
      1: High Card
    """
    vals = sorted([card_value(c) for c in cards], reverse=True)
    suits = [card_suit(c) for c in cards]
    is_flush = len(set(suits)) == 1

    # Check sequence (A-K-Q = 14,13,12 highest; A-2-3 = 14,3,2 -> treated as 13.5 high)
    is_seq = False
    seq_key: Tuple[int, ...] = tuple(vals)
    if vals == [14, 3, 2]:
        is_seq = True
        seq_key = (13, 14, 2)  # Ranks directly below A-K-Q (14,13,12) and above K-Q-J (13,12,11)
    elif vals[0] - vals[1] == 1 and vals[1] - vals[2] == 1:
        is_seq = True
        seq_key = tuple(vals)

    if len(set(vals)) == 1:
        return (6, (vals[0],), f"Trail ({card_rank(cards[0])}s)")
    if is_flush and is_seq:
        return (5, seq_key, "Pure Sequence")
    if is_seq:
        return (4, seq_key, "Sequence")
    if is_flush:
        return (3, tuple(vals), "Color")
    if len(set(vals)) == 2:
        if vals[0] == vals[1]:
            return (2, (vals[0], vals[2]), "Pair")
        return (2, (vals[1], vals[0]), "Pair")
    return (1, tuple(vals), "High Card")


def create_shuffled_deck() -> List[str]:
    deck = [f"{r}{s}" for s in SUITS for r in RANKS]
    random.shuffle(deck)
    return deck


def _active_unpacked_seats(state: Dict[str, Any]) -> List[str]:
    seats = state.get("seats", [])
    packed = set(state.get("packed", []))
    return [s for s in seats if s not in packed]


def _next_active_seat(state: Dict[str, Any], from_seat: str) -> Optional[str]:
    seats = state.get("seats", [])
    packed = set(state.get("packed", []))
    if not seats or from_seat not in seats:
        return None
    idx = seats.index(from_seat)
    for offset in range(1, len(seats) + 1):
        cand = seats[(idx + offset) % len(seats)]
        if cand not in packed:
            return cand
    return None


def _prev_active_seat(state: Dict[str, Any], from_seat: str) -> Optional[str]:
    seats = state.get("seats", [])
    packed = set(state.get("packed", []))
    if not seats or from_seat not in seats:
        return None
    idx = seats.index(from_seat)
    for offset in range(1, len(seats) + 1):
        cand = seats[(idx - offset) % len(seats)]
        if cand not in packed and cand != from_seat:
            return cand
    return None


def get_bet_cost(state: Dict[str, Any], seat: str, is_raise: bool = False) -> int:
    stake = int(state.get("current_stake", BOOT_AMOUNT))
    is_seen = bool(state.get("seen", {}).get(seat, False))
    base = stake * 2 if is_seen else stake
    cost = base * 2 if is_raise else base
    if cost > MAX_CHAAL_LIMIT * (2 if is_seen else 1):
        cost = MAX_CHAAL_LIMIT * (2 if is_seen else 1)
    chips = int(state.get("chips", {}).get(seat, 0))
    return min(cost, chips) if chips > 0 else 0


def initialize_board(
    active_seats: Optional[List[str]] = None,
    difficulty: str = "medium",
    existing_chips: Optional[Dict[str, int]] = None,
    dealer_idx: int = 0,
) -> Dict[str, Any]:
    seats = list(active_seats) if active_seats else list(TEEN_PATTI_SEATS[:2])
    chips: Dict[str, int] = {}
    for s in seats:
        prev = existing_chips.get(s, STARTING_CHIPS) if existing_chips else STARTING_CHIPS
        chips[s] = prev if prev >= BOOT_AMOUNT else STARTING_CHIPS

    deck = create_shuffled_deck()
    hands: Dict[str, List[str]] = {}
    seen: Dict[str, bool] = {}
    contributions: Dict[str, int] = {}
    pot = 0

    for idx, s in enumerate(seats):
        hands[s] = sorted(deck[idx * 3 : (idx + 1) * 3], key=card_value, reverse=True)
        seen[s] = False
        ante = min(BOOT_AMOUNT, chips[s])
        chips[s] -= ante
        contributions[s] = ante
        pot += ante

    first_seat = seats[dealer_idx % len(seats)]

    return {
        "phase": "playing",
        "difficulty": difficulty,
        "seats": seats,
        "hands": hands,
        "seen": seen,
        "packed": [],
        "chips": chips,
        "contributions": contributions,
        "pot": pot,
        "current_stake": BOOT_AMOUNT,
        "hand_number": 1,
        "dealer_idx": dealer_idx % len(seats),
        "turn_seat": first_seat,
        "winner": None,
        "winning_hand_name": None,
        "revealed_seats": [],
        "logs": [f"New hand dealt ({len(seats)} players). Boot ₹{BOOT_AMOUNT} each — Pot: ₹{pot}. {first_seat} to act."],
    }


def _resolve_showdown(state: Dict[str, Any], contenders: List[str], reason: str) -> Dict[str, Any]:
    evaluated = [(s, evaluate_hand(state["hands"][s])) for s in contenders]
    best_rank = max((cat, tb) for _, (cat, tb, _) in evaluated)
    winners = [s for s, (cat, tb, _) in evaluated if (cat, tb) == best_rank]

    pot = int(state.get("pot", 0))
    share = pot // len(winners)
    rem = pot % len(winners)
    for idx, w in enumerate(winners):
        state["chips"][w] = state["chips"].get(w, 0) + share + (1 if idx < rem else 0)

    win_name = evaluated[0][1][2]
    for s, (_, _, hname) in evaluated:
        if s == winners[0]:
            win_name = hname
            break

    state["phase"] = "finished"
    state["winner"] = winners[0] if len(winners) == 1 else ", ".join(winners)
    state["winning_hand_name"] = win_name
    state["revealed_seats"] = list(contenders)
    state["turn_seat"] = None
    summary = (
        f"{reason}: {state['winner']} won ₹{pot} with {win_name}!"
        if len(winners) == 1
        else f"{reason}: Tie ({state['winner']}) split ₹{pot} with {win_name}!"
    )
    state["logs"] = (state["logs"] + [summary])[-24:]
    return state


def make_action(
    board_state: Dict[str, Any],
    seat: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    payload = payload or {}
    state: Dict[str, Any] = {
        **board_state,
        "seats": list(board_state.get("seats", [])),
        "hands": {k: list(v) for k, v in board_state.get("hands", {}).items()},
        "seen": dict(board_state.get("seen", {})),
        "packed": list(board_state.get("packed", [])),
        "chips": dict(board_state.get("chips", {})),
        "contributions": dict(board_state.get("contributions", {})),
        "revealed_seats": list(board_state.get("revealed_seats", [])),
        "logs": list(board_state.get("logs", [])),
    }

    if action_type == "new_hand":
        next_dealer = (int(state.get("dealer_idx", 0)) + 1) % max(1, len(state["seats"]))
        fresh = initialize_board(
            state["seats"],
            difficulty=state.get("difficulty", "medium"),
            existing_chips=state["chips"],
            dealer_idx=next_dealer,
        )
        fresh["hand_number"] = int(state.get("hand_number", 1)) + 1
        return fresh, True, f"Hand #{fresh['hand_number']} dealt.", fresh["turn_seat"]

    if state.get("phase") == "finished":
        return board_state, False, "Hand is already finished.", None

    if seat not in state["seats"] or seat in state["packed"]:
        return board_state, False, "You are not active in this hand.", state.get("turn_seat")

    # Allow peeking at your own cards right before your turn or on your turn
    if action_type == "see_cards":
        if state["seen"].get(seat):
            return state, True, f"{seat} already saw cards.", state.get("turn_seat")
        state["seen"][seat] = True
        msg = f"{seat} looked at their cards (now Seen)."
        state["logs"] = (state["logs"] + [msg])[-24:]
        return state, True, msg, state.get("turn_seat")

    if state.get("turn_seat") != seat:
        return board_state, False, f"Wait for {state.get('turn_seat')}'s turn.", state.get("turn_seat")

    active = _active_unpacked_seats(state)

    if action_type == "pack":
        state["packed"].append(seat)
        msg = f"{seat} packed."
        remaining = _active_unpacked_seats(state)
        if len(remaining) == 1:
            sole_winner = remaining[0]
            pot = int(state.get("pot", 0))
            state["chips"][sole_winner] = state["chips"].get(sole_winner, 0) + pot
            state["phase"] = "finished"
            state["winner"] = sole_winner
            state["winning_hand_name"] = "Opponents Packed"
            state["revealed_seats"] = [sole_winner]
            state["turn_seat"] = None
            win_msg = f"{msg} {sole_winner} wins ₹{pot} uncontested!"
            state["logs"] = (state["logs"] + [win_msg])[-24:]
            return state, True, win_msg, None

        nxt = _next_active_seat(state, seat)
        state["turn_seat"] = nxt
        state["logs"] = (state["logs"] + [msg])[-24:]
        return state, True, msg, nxt

    if action_type in ("bet", "raise"):
        is_raise = action_type == "raise"
        is_seen = bool(state["seen"].get(seat, False))
        stake = int(state.get("current_stake", BOOT_AMOUNT))
        if is_raise and stake * 2 > MAX_CHAAL_LIMIT:
            return board_state, False, f"Max stake limit (₹{MAX_CHAAL_LIMIT}) reached.", seat

        cost = get_bet_cost(state, seat, is_raise=is_raise)
        state["chips"][seat] = max(0, state["chips"].get(seat, 0) - cost)
        state["contributions"][seat] = state["contributions"].get(seat, 0) + cost
        state["pot"] = int(state.get("pot", 0)) + cost
        if is_raise:
            state["current_stake"] = min(MAX_CHAAL_LIMIT, stake * 2)

        label = "Chaal" if is_seen else "Blind"
        action_label = f"raised {label}" if is_raise else label
        msg = f"{seat} played {action_label} (₹{cost}). Pot: ₹{state['pot']}"
        nxt = _next_active_seat(state, seat)
        state["turn_seat"] = nxt
        state["logs"] = (state["logs"] + [msg])[-24:]
        return state, True, msg, nxt

    if action_type == "sideshow":
        if len(active) < 3:
            return board_state, False, "Side Show requires at least 3 active players; use Show with 2 players.", seat
        if not state["seen"].get(seat):
            return board_state, False, "You must see your cards before requesting a Side Show.", seat
        prev_seat = _prev_active_seat(state, seat)
        if not prev_seat or not state["seen"].get(prev_seat):
            return board_state, False, "Previous active player must also be Seen for a Side Show.", seat

        cost = get_bet_cost(state, seat, is_raise=False)
        state["chips"][seat] = max(0, state["chips"].get(seat, 0) - cost)
        state["contributions"][seat] = state["contributions"].get(seat, 0) + cost
        state["pot"] = int(state.get("pot", 0)) + cost

        r_cat, r_tb, r_name = evaluate_hand(state["hands"][seat])
        p_cat, p_tb, p_name = evaluate_hand(state["hands"][prev_seat])
        # Requester must strictly beat previous player to knock them out; tie eliminates requester
        if (r_cat, r_tb) > (p_cat, p_tb):
            loser, winner_side, w_hand = prev_seat, seat, r_name
        else:
            loser, winner_side, w_hand = seat, prev_seat, p_name

        state["packed"].append(loser)
        nxt = _next_active_seat(state, seat)
        state["turn_seat"] = nxt
        msg = f"Side Show ({seat} vs {prev_seat}): {winner_side} won with {w_hand}; {loser} packed!"
        state["logs"] = (state["logs"] + [msg])[-24:]
        return state, True, msg, nxt

    if action_type == "show":
        if len(active) != 2:
            return board_state, False, "Show is only available when 2 active players remain.", seat
        cost = get_bet_cost(state, seat, is_raise=False)
        state["chips"][seat] = max(0, state["chips"].get(seat, 0) - cost)
        state["contributions"][seat] = state["contributions"].get(seat, 0) + cost
        state["pot"] = int(state.get("pot", 0)) + cost
        state = _resolve_showdown(state, active, f"{seat} called Show (₹{cost})")
        return state, True, state["logs"][-1], None

    return board_state, False, f"Unknown Teen Patti action: {action_type}", state.get("turn_seat")
