from collections import deque
from typing import Any, Dict, List, Set, Tuple

CLUEDO_COLORS: List[str] = ["SCARLET", "MUSTARD", "ORCHID", "GREEN", "PEACOCK", "PLUM"]

SUSPECTS: List[str] = ["SCARLET", "MUSTARD", "ORCHID", "GREEN", "PEACOCK", "PLUM"]
SUSPECT_NAMES: Dict[str, str] = {
    "SCARLET": "Miss Scarlett",
    "MUSTARD": "Col. Mustard",
    "ORCHID": "Dr. Orchid",
    "GREEN": "Rev. Green",
    "PEACOCK": "Mrs. Peacock",
    "PLUM": "Prof. Plum",
}

WEAPONS: List[str] = ["CANDLESTICK", "DAGGER", "LEAD_PIPING", "REVOLVER", "ROPE", "SPANNER"]
WEAPON_NAMES: Dict[str, str] = {
    "CANDLESTICK": "Candlestick",
    "DAGGER": "Dagger",
    "LEAD_PIPING": "Lead Piping",
    "REVOLVER": "Revolver",
    "ROPE": "Rope",
    "SPANNER": "Spanner",
}

ROOMS: List[str] = [
    "STUDY",
    "HALL",
    "LOUNGE",
    "LIBRARY",
    "DINING_ROOM",
    "BILLIARD_ROOM",
    "CONSERVATORY",
    "BALLROOM",
    "KITCHEN",
]
ROOM_NAMES: Dict[str, str] = {
    "STUDY": "Study",
    "HALL": "Hall",
    "LOUNGE": "Lounge",
    "LIBRARY": "Library",
    "DINING_ROOM": "Dining Room",
    "BILLIARD_ROOM": "Billiard Room",
    "CONSERVATORY": "Conservatory",
    "BALLROOM": "Ballroom",
    "KITCHEN": "Kitchen",
}

SECRET_PASSAGES: Dict[str, str] = {
    "STUDY": "KITCHEN",
    "KITCHEN": "STUDY",
    "LOUNGE": "CONSERVATORY",
    "CONSERVATORY": "LOUNGE",
}

GRID_SIZE = 19

ROOM_DEFS: Dict[str, Dict[str, Any]] = {
    "STUDY": {"bounds": (0, 0, 4, 5), "doors": [(5, 5)], "center": (2, 2)},
    "HALL": {"bounds": (0, 7, 5, 11), "doors": [(3, 6), (6, 9)], "center": (2, 9)},
    "LOUNGE": {"bounds": (0, 13, 4, 18), "doors": [(5, 13)], "center": (2, 15)},
    "LIBRARY": {"bounds": (6, 0, 9, 5), "doors": [(7, 6), (10, 3)], "center": (7, 2)},
    "DINING_ROOM": {"bounds": (7, 13, 12, 18), "doors": [(6, 15), (9, 12)], "center": (9, 15)},
    "BILLIARD_ROOM": {"bounds": (11, 0, 14, 4), "doors": [(10, 2), (12, 5)], "center": (12, 2)},
    "CONSERVATORY": {"bounds": (15, 0, 18, 5), "doors": [(15, 6)], "center": (16, 2)},
    "BALLROOM": {"bounds": (14, 7, 18, 12), "doors": [(13, 8), (13, 11), (15, 6), (15, 13)], "center": (16, 9)},
    "KITCHEN": {"bounds": (15, 14, 18, 18), "doors": [(14, 15)], "center": (16, 16)},
}

CENTER_BOUNDS = (7, 7, 11, 11)

START_POSITIONS: Dict[str, Tuple[int, int]] = {
    "SCARLET": (0, 12),
    "MUSTARD": (6, 18),
    "ORCHID": (18, 13),
    "GREEN": (18, 6),
    "PEACOCK": (10, 0),
    "PLUM": (5, 0),
}

CORRIDOR_CELLS: Set[Tuple[int, int]] = set()
DOOR_TO_ROOMS: Dict[Tuple[int, int], List[str]] = {}


def _build_grid() -> None:
    cr0, cc0, cr1, cc1 = CENTER_BOUNDS
    for r in range(GRID_SIZE):
        for c in range(GRID_SIZE):
            if cr0 <= r <= cr1 and cc0 <= c <= cc1:
                continue
            in_room = False
            for rdef in ROOM_DEFS.values():
                r0, c0, r1, c1 = rdef["bounds"]
                if r0 <= r <= r1 and c0 <= c <= c1:
                    in_room = True
                    break
            if not in_room:
                CORRIDOR_CELLS.add((r, c))

    for rname, rdef in ROOM_DEFS.items():
        for dr, dc in rdef["doors"]:
            DOOR_TO_ROOMS.setdefault((dr, dc), []).append(rname)


_build_grid()


def card_label(card_id: str) -> str:
    if card_id in SUSPECT_NAMES:
        return SUSPECT_NAMES[card_id]
    if card_id in WEAPON_NAMES:
        return WEAPON_NAMES[card_id]
    return ROOM_NAMES.get(card_id, card_id)


def get_reachable_targets(
    start_row: int,
    start_col: int,
    current_room: str | None,
    steps: int,
    occupied: Set[Tuple[int, int]],
) -> Tuple[List[List[int]], List[str]]:
    """BFS reachable hallway squares and enterable rooms within `steps` moves."""
    visited: Dict[Tuple[int, int], int] = {}
    q: deque[Tuple[int, int, int]] = deque()
    rooms_reached: Set[str] = set()

    if current_room:
        for dr, dc in ROOM_DEFS[current_room]["doors"]:
            if (dr, dc) not in occupied and steps >= 1:
                visited[(dr, dc)] = 1
                q.append((dr, dc, 1))
    else:
        visited[(start_row, start_col)] = 0
        q.append((start_row, start_col, 0))

    while q:
        cr, cc, d = q.popleft()
        if (cr, cc) in DOOR_TO_ROOMS:
            for rname in DOOR_TO_ROOMS[(cr, cc)]:
                if rname != current_room:
                    rooms_reached.add(rname)
        if d >= steps:
            continue
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = cr + dr, cc + dc
            if (nr, nc) not in CORRIDOR_CELLS or (nr, nc) in occupied:
                continue
            nd = d + 1
            if (nr, nc) not in visited or nd < visited[(nr, nc)]:
                visited[(nr, nc)] = nd
                q.append((nr, nc, nd))

    cells = [[r, c] for (r, c), dist in sorted(visited.items()) if dist > 0]
    return cells, sorted(rooms_reached)
