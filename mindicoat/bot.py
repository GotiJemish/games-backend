import random
from typing import Any, Dict, Optional, Tuple
from .logic import (
    TEAM_BY_SEAT,
    card_rank,
    card_suit,
    card_value,
    evaluate_trick_winner,
    get_legal_cards,
)


def _card_strength(card: str, lead_suit: Optional[str], trump_suit: Optional[str]) -> Tuple[int, int]:
    suit = card_suit(card)
    val = card_value(card)
    if trump_suit and suit == trump_suit:
        return (2, val)
    if lead_suit and suit == lead_suit:
        return (1, val)
    return (0, val)


def get_bot_action(
    board_state: Dict[str, Any],
    seat: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    if board_state.get("phase") == "finished" or board_state.get("turn_seat") != seat:
        return None

    legal = get_legal_cards(board_state, seat)
    if not legal:
        return None

    if difficulty == "easy":
        return ("play_card", {"card": random.choice(legal)})

    trick = board_state.get("current_trick", [])
    lead_suit = board_state.get("lead_suit")
    trump_suit = board_state.get("trump_suit")
    my_team = TEAM_BY_SEAT[seat]

    # Leading a fresh trick
    if not trick:
        # On hard, prefer leading an Ace, or avoid throwing unprotected 10s
        aces = [c for c in legal if card_rank(c) == "A"]
        if aces:
            return ("play_card", {"card": random.choice(aces)})
        non_tens = [c for c in legal if card_rank(c) != "10"]
        pool = non_tens if non_tens else legal
        if difficulty == "hard":
            # Prefer high Kings/Queens or shortest side-suit low card to set up cuts
            kings = [c for c in pool if card_rank(c) == "K"]
            if kings:
                return ("play_card", {"card": kings[0]})
        picked = min(pool, key=card_value)
        return ("play_card", {"card": picked})

    # Following or cutting inside an existing trick
    curr_winner = evaluate_trick_winner(trick, lead_suit, trump_suit)
    partner_winning = curr_winner is not None and TEAM_BY_SEAT[curr_winner] == my_team
    has_ten_on_table = any(card_rank(e["card"]) == "10" for e in trick)

    winning_cards = []
    for c in legal:
        simulated_trump = trump_suit
        if simulated_trump is None and lead_suit and card_suit(c) != lead_suit:
            simulated_trump = card_suit(c)
        if evaluate_trick_winner(trick + [{"seat": seat, "card": c}], lead_suit, simulated_trump) == seat:
            winning_cards.append(c)

    if partner_winning:
        # Partner is currently ahead! Feed a 10 if safe (last seat or partner played Ace/Trump)
        tens = [c for c in legal if card_rank(c) == "10"]
        is_last_to_play = len(trick) == 3
        if tens and (is_last_to_play or difficulty == "hard"):
            return ("play_card", {"card": tens[0]})
        non_tens = [c for c in legal if card_rank(c) != "10"]
        pool = non_tens if non_tens else legal
        # Throw lowest card without overtaking partner
        losing = [c for c in pool if c not in winning_cards]
        chosen = min(losing, key=card_value) if losing else min(pool, key=card_value)
        return ("play_card", {"card": chosen})

    # Opponent is currently winning
    if winning_cards:
        # Prioritize capturing 10s, or win cheaply on last seat
        if has_ten_on_table or len(trick) == 3 or difficulty == "hard":
            winning_tens = [c for c in winning_cards if card_rank(c) == "10"]
            if winning_tens and len(trick) == 3:
                return ("play_card", {"card": winning_tens[0]})
            # Pick cheapest card that takes the trick
            chosen = min(winning_cards, key=lambda c: _card_strength(c, lead_suit, trump_suit))
            return ("play_card", {"card": chosen})

    # Cannot win or choosing to duck cleanly without feeding a 10
    non_tens = [c for c in legal if card_rank(c) != "10"]
    pool = non_tens if non_tens else legal
    chosen = min(pool, key=lambda c: _card_strength(c, lead_suit, trump_suit))
    return ("play_card", {"card": chosen})
