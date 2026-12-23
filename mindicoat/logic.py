import random
from typing import Any, Dict, List, Optional, Tuple

MINDI_SEATS: List[str] = ["SOUTH", "WEST", "NORTH", "EAST"]
SUITS: List[str] = ["S", "H", "C", "D"]
RANKS: List[str] = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]
RANK_VALUES: Dict[str, int] = {r: idx + 2 for idx, r in enumerate(RANKS)}
SUIT_SYMBOLS: Dict[str, str] = {"S": "♠", "H": "♥", "C": "♣", "D": "♦"}

TEAM_BY_SEAT: Dict[str, str] = {
    "SOUTH": "TEAM_A",
    "NORTH": "TEAM_A",
    "WEST": "TEAM_B",
    "EAST": "TEAM_B",
}


def card_suit(card: str) -> str:
    return card[-1]


def card_rank(card: str) -> str:
    return card[:-1]


def card_value(card: str) -> int:
    return RANK_VALUES.get(card_rank(card), 0)


def format_card(card: str) -> str:
    return f"{card_rank(card)}{SUIT_SYMBOLS.get(card_suit(card), card_suit(card))}"


def _sort_hand(hand: List[str]) -> List[str]:
    suit_order = {"S": 0, "H": 1, "C": 2, "D": 3}
    return sorted(hand, key=lambda c: (suit_order.get(card_suit(c), 9), card_value(c)))


def create_shuffled_deck() -> List[str]:
    deck = [f"{r}{s}" for s in SUITS for r in RANKS]
    random.shuffle(deck)
    return deck


def initialize_board(
    active_seats: Optional[List[str]] = None,
    difficulty: str = "medium",
    lead_seat: Optional[str] = None,
) -> Dict[str, Any]:
    seats = list(active_seats) if active_seats else list(MINDI_SEATS)
    deck = create_shuffled_deck()
    hands: Dict[str, List[str]] = {}
    for idx, seat in enumerate(MINDI_SEATS):
        hands[seat] = _sort_hand(deck[idx * 13 : (idx + 1) * 13])

    first_turn = lead_seat if lead_seat in MINDI_SEATS else seats[0]

    return {
        "phase": "playing",
        "difficulty": difficulty,
        "seats": MINDI_SEATS,
        "hands": hands,
        "current_trick": [],  # List[{"seat": str, "card": str}]
        "lead_suit": None,
        "trump_suit": None,
        "trump_declared_by": None,
        "trick_number": 1,
        "tricks_won": {"TEAM_A": 0, "TEAM_B": 0},
        "mindis": {"TEAM_A": [], "TEAM_B": []},  # Captured 10 cards per team
        "last_trick": None,
        "logs": [f"New hand dealt (13 cards each). Cut-Hukum active — {first_turn} leads Trick 1."],
        "winner": None,  # "TEAM_A" | "TEAM_B"
        "kot": False,
        "turn_seat": first_turn,
    }


def get_legal_cards(board_state: Dict[str, Any], seat: str) -> List[str]:
    hand: List[str] = board_state.get("hands", {}).get(seat, [])
    if not hand:
        return []
    lead_suit = board_state.get("lead_suit")
    if not lead_suit:
        return list(hand)
    matching = [c for c in hand if card_suit(c) == lead_suit]
    return matching if matching else list(hand)


def evaluate_trick_winner(
    trick: List[Dict[str, str]],
    lead_suit: Optional[str],
    trump_suit: Optional[str],
) -> Optional[str]:
    if not trick:
        return None

    best_entry = trick[0]
    for entry in trick[1:]:
        cand = entry["card"]
        best = best_entry["card"]
        cand_suit = card_suit(cand)
        best_suit = card_suit(best)

        if trump_suit:
            if cand_suit == trump_suit and best_suit != trump_suit:
                best_entry = entry
                continue
            if cand_suit != trump_suit and best_suit == trump_suit:
                continue
            if cand_suit == trump_suit and best_suit == trump_suit:
                if card_value(cand) > card_value(best):
                    best_entry = entry
                continue

        if lead_suit:
            if cand_suit == lead_suit and best_suit != lead_suit:
                best_entry = entry
            elif cand_suit == lead_suit and best_suit == lead_suit:
                if card_value(cand) > card_value(best):
                    best_entry = entry

    return best_entry["seat"]


def next_seat(seat: str) -> str:
    idx = MINDI_SEATS.index(seat)
    return MINDI_SEATS[(idx + 1) % 4]


def make_action(
    board_state: Dict[str, Any],
    seat: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    payload = payload or {}
    state = {
        **board_state,
        "hands": {k: list(v) for k, v in board_state.get("hands", {}).items()},
        "current_trick": [dict(x) for x in board_state.get("current_trick", [])],
        "tricks_won": dict(board_state.get("tricks_won", {"TEAM_A": 0, "TEAM_B": 0})),
        "mindis": {k: list(v) for k, v in board_state.get("mindis", {"TEAM_A": [], "TEAM_B": []}).items()},
        "logs": list(board_state.get("logs", [])),
    }

    if action_type == "new_hand":
        diff = state.get("difficulty", "medium")
        fresh = initialize_board(MINDI_SEATS, difficulty=diff)
        return fresh, True, "Dealt a fresh 52-card MindiCoat hand.", fresh["turn_seat"]

    if state.get("phase") == "finished":
        return board_state, False, "Hand is already finished.", None

    if action_type != "play_card":
        return board_state, False, f"Unknown action: {action_type}", state.get("turn_seat")

    if state.get("turn_seat") != seat:
        return board_state, False, f"It is {state.get('turn_seat')}'s turn.", state.get("turn_seat")

    card = str(payload.get("card", "")).strip().upper()
    hand = state["hands"].get(seat, [])
    if card not in hand:
        return board_state, False, "Card is not in your hand.", seat

    legal = get_legal_cards(state, seat)
    if card not in legal:
        lead_sym = SUIT_SYMBOLS.get(state.get("lead_suit") or "", state.get("lead_suit"))
        return board_state, False, f"Must follow lead suit ({lead_sym}).", seat

    hand.remove(card)
    state["hands"][seat] = hand
    played_suit = card_suit(card)

    trump_cut_msg = ""
    if not state["current_trick"]:
        state["lead_suit"] = played_suit
    elif state.get("trump_suit") is None and state.get("lead_suit") and played_suit != state["lead_suit"]:
        # First void cut declares Hukum (trump suit)!
        state["trump_suit"] = played_suit
        state["trump_declared_by"] = seat
        trump_cut_msg = f" — HUKUM declared ({SUIT_SYMBOLS.get(played_suit, played_suit)})!"

    state["current_trick"].append({"seat": seat, "card": card})
    msg = f"{seat} played {format_card(card)}{trump_cut_msg}"

    if len(state["current_trick"]) < 4:
        nxt = next_seat(seat)
        state["turn_seat"] = nxt
        state["logs"] = (state["logs"] + [msg])[-24:]
        return state, True, msg, nxt

    # Resolve completed 4-card trick
    trick_winner = evaluate_trick_winner(
        state["current_trick"], state.get("lead_suit"), state.get("trump_suit")
    ) or seat
    winning_team = TEAM_BY_SEAT[trick_winner]
    state["tricks_won"][winning_team] = state["tricks_won"].get(winning_team, 0) + 1

    captured_tens = [e["card"] for e in state["current_trick"] if card_rank(e["card"]) == "10"]
    if captured_tens:
        state["mindis"][winning_team].extend(captured_tens)

    state["last_trick"] = {
        "trick_number": state["trick_number"],
        "cards": list(state["current_trick"]),
        "winner": trick_winner,
        "team": winning_team,
        "mindis": [format_card(c) for c in captured_tens],
    }

    mindi_note = f" & captured {', '.join(format_card(c) for c in captured_tens)}!" if captured_tens else "."
    win_msg = f"{msg} | {trick_winner} ({'Team Royal' if winning_team == 'TEAM_A' else 'Team Crimson'}) won Trick {state['trick_number']}{mindi_note}"

    state["current_trick"] = []
    state["lead_suit"] = None

    total_tricks = state["tricks_won"]["TEAM_A"] + state["tricks_won"]["TEAM_B"]
    if total_tricks >= 13:
        m_a = len(state["mindis"]["TEAM_A"])
        m_b = len(state["mindis"]["TEAM_B"])
        t_a = state["tricks_won"]["TEAM_A"]
        t_b = state["tricks_won"]["TEAM_B"]

        if m_a > m_b:
            winner_team = "TEAM_A"
            is_kot = m_a == 4
        elif m_b > m_a:
            winner_team = "TEAM_B"
            is_kot = m_b == 4
        else:
            winner_team = "TEAM_A" if t_a > t_b else "TEAM_B"
            is_kot = False

        state["phase"] = "finished"
        state["winner"] = winner_team
        state["kot"] = is_kot
        state["turn_seat"] = None
        team_label = "Team Royal (South/North)" if winner_team == "TEAM_A" else "Team Crimson (West/East)"
        kot_label = " — MINDIKOT (ALL 4 TENS)!" if is_kot else ""
        final_msg = f"{win_msg} {team_label} wins ({m_a}-{m_b} Mindis, {t_a}-{t_b} Tricks){kot_label}"
        state["logs"] = (state["logs"] + [final_msg])[-24:]
        return state, True, final_msg, None

    state["trick_number"] = total_tricks + 1
    state["turn_seat"] = trick_winner
    state["logs"] = (state["logs"] + [win_msg])[-24:]
    return state, True, win_msg, trick_winner
