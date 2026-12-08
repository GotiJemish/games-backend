import random
from typing import Any, Dict, List, Optional, Tuple

from .map_data import ROOMS, SECRET_PASSAGES, SUSPECTS, WEAPONS


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    phase = board_state.get("phase")
    if phase == "finished" or bot_color in board_state.get("eliminated", []):
        return None

    seen = set(board_state.get("cards_seen", {}).get(bot_color, []))

    if phase == "disprove":
        pend = board_state.get("pending_disprove")
        if pend and pend.get("disprover") == bot_color:
            matches = pend.get("matches", [])
            if matches:
                return ("disprove", {"card": matches[0]})
        return None

    unk_sus = [s for s in SUSPECTS if s not in seen]
    unk_weap = [w for w in WEAPONS if w not in seen]
    unk_room = [r for r in ROOMS if r not in seen]

    # Confident Accusation when all 3 Envelope cards deduced
    if len(unk_sus) == 1 and len(unk_weap) == 1 and len(unk_room) == 1:
        return ("accuse", {"suspect": unk_sus[0], "weapon": unk_weap[0], "room": unk_room[0]})

    tok = board_state["tokens"][bot_color]

    if phase == "move":
        if tok.get("room") and tok.get("summoned"):
            s = random.choice(unk_sus or SUSPECTS)
            w = random.choice(unk_weap or WEAPONS)
            return ("suggest", {"suspect": s, "weapon": w})
        cur_room = tok.get("room")
        if cur_room and cur_room in SECRET_PASSAGES and SECRET_PASSAGES[cur_room] in unk_room and difficulty != "easy":
            return ("passage", {})
        return ("roll", {})

    if phase == "rolled":
        r_rooms: List[str] = board_state.get("reachable_rooms", [])
        if r_rooms:
            preferred = [r for r in r_rooms if r in unk_room]
            target_r = random.choice(preferred) if (preferred and difficulty != "easy") else random.choice(r_rooms)
            return ("move", {"room": target_r})
        cells = board_state.get("reachable_cells", [])
        if cells:
            rc = random.choice(cells)
            return ("move", {"row": rc[0], "col": rc[1]})
        return ("end_turn", {})

    if phase == "suggest_or_end":
        if tok.get("room"):
            s = random.choice(unk_sus or SUSPECTS)
            w = random.choice(unk_weap or WEAPONS)
            return ("suggest", {"suspect": s, "weapon": w})
        return ("end_turn", {})

    return None
