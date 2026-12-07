import random
from typing import Any, Dict, Optional, Tuple

from .map_data import ROOM_DEFS, ROOMS, SECRET_PASSAGES, SUSPECTS, WEAPONS


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    phase = board_state.get("phase", "move")
    if phase == "finished":
        return None

    # Disproof handling when another player made a suggestion
    if phase == "disprove":
        pending = board_state.get("pending_disprove")
        if pending and pending.get("disprover") == bot_color:
            matching = pending.get("matching", [])
            if matching:
                # Deterministic preference on hard/medium so we minimize new clues revealed
                choice = matching[0] if difficulty != "easy" else random.choice(matching)
                return ("disprove_suggestion", {"card": choice})
        return None

    seen = set(board_state.get("cards_seen", {}).get(bot_color, []))
    unknown_suspects = [s for s in SUSPECTS if s not in seen]
    unknown_weapons = [w for w in WEAPONS if w not in seen]
    unknown_rooms = [r for r in ROOMS if r not in seen]

    # Exact deduction -> make winning accusation!
    if len(unknown_suspects) == 1 and len(unknown_weapons) == 1 and len(unknown_rooms) == 1:
        return (
            "make_accusation",
            {
                "suspect": unknown_suspects[0],
                "weapon": unknown_weapons[0],
                "room": unknown_rooms[0],
            },
        )

    tok = board_state["tokens"][bot_color]
    cur_room = tok.get("room")

    if phase == "move":
        if board_state.get("last_roll") is None:
            if tok.get("summoned") and cur_room and cur_room in unknown_rooms:
                s = random.choice(unknown_suspects or SUSPECTS)
                w = random.choice(unknown_weapons or WEAPONS)
                return ("make_suggestion", {"suspect": s, "weapon": w})

            if cur_room in SECRET_PASSAGES:
                dest_room = SECRET_PASSAGES[cur_room]
                if dest_room in unknown_rooms and difficulty != "easy":
                    return ("secret_passage", {})

            return ("roll_dice", {})

        # After rolling dice
        reach_rooms = board_state.get("reachable_rooms", [])
        reach_cells = board_state.get("reachable_cells", [])

        preferred_rooms = [r for r in reach_rooms if r in unknown_rooms]
        if preferred_rooms:
            return ("move_to", {"room": random.choice(preferred_rooms)})
        if reach_rooms and (difficulty == "easy" or not reach_cells):
            return ("move_to", {"room": random.choice(reach_rooms)})

        if reach_cells:
            target_rooms = unknown_rooms or ROOMS
            best_cell = reach_cells[0]
            if difficulty != "easy":
                best_dist = 9999
                for r_id in target_rooms:
                    for dr, dc in ROOM_DEFS[r_id]["doors"]:
                        for cell in reach_cells:
                            d = abs(cell[0] - dr) + abs(cell[1] - dc)
                            if d < best_dist:
                                best_dist = d
                                best_cell = cell
            else:
                best_cell = random.choice(reach_cells)
            return ("move_to", {"row": best_cell[0], "col": best_cell[1]})

        return ("end_turn", {})

    if phase == "suggest":
        s_pool = unknown_suspects or SUSPECTS
        w_pool = unknown_weapons or WEAPONS
        # Hard bots occasionally include a known card if current room is already known to fish for other info
        return (
            "make_suggestion",
            {
                "suspect": random.choice(s_pool),
                "weapon": random.choice(w_pool),
            },
        )

    if phase == "post_suggest":
        return ("end_turn", {})

    return None
