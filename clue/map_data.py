from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple

CLUE_COLORS: List[str] = ["SCARLET", "MUSTARD", "WHITE", "GREEN", "PEACOCK", "PLUM"]

SUSPECTS: List[str] = ["SCARLET", "MUSTARD", "WHITE", "GREEN", "PEACOCK", "PLUM"]
SUSPECT_NAMES: Dict[str, str] = {
    "SCARLET": "Miss Scarlett",
    "MUSTARD": "Col. Mustard",
    "WHITE": "Mrs. White",
    "GREEN": "Mr. Green",
    "PEACOCK": "Mrs. Peacock",
    "PLUM": "Prof. Plum",
}

WEAPONS: List[str] = ["CANDLESTICK", "DAGGER", "LEAD_PIPE", "REVOLVER", "ROPE", "WRENCH"]
WEAPON_NAMES: Dict[str, str] = {
    "CANDLESTICK": "Candlestick",
    "DAGGER": "Dagger",
    "LEAD_PIPE": "Lead Pipe",
    "REVOLVER": "Revolver",
    "ROPE": "Rope",
    "WRENCH": "Wrench",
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

# Bounding rectangles (r0, c0, r1, c1 inclusive) and exterior hallway entry cells adjacent to each room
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

CENTER_BOUNDS = (7, 7, 11, 11)  # Central envelope staircase (blocked)

START_POSITIONS: Dict[str, Tuple[int, int]] = {
    "SCARLET": (0, 12),
    "MUSTARD": (6, 18),
    "WHITE": (18, 13),
    "GREEN": (18, 6),
    "PEACOCK": (10, 0),
    "PLUM": (5, 0),
}

# Precomputed corridor map & door lookup
CORRIDOR_CELLS: Set[Tuple[int, int]] = set()
DOOR_TO_ROOMS: Dict[Tuple[int, int], List[str]] = {}


def _build_grid():
    for r in range(GRID_SIZE):
        for c in range(GRID_SIZE):
            cr0, cc0, cr1, cc1 = CENTER_BOUNDS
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

    for room_id, rdef in ROOM_DEFS.items():
        for door in rdef["doors"]:
            assert door in CORRIDOR_CELLS, f"Door {door} for {room_id} is not on a corridor!"
            DOOR_TO_ROOMS.setdefault(door, []).append(room_id)


_build_grid()


def card_label(card: str) -> str:
    if card in SUSPECT_NAMES:
        return SUSPECT_NAMES[card]
    if card in WEAPON_NAMES:
        return WEAPON_NAMES[card]
    if card in ROOM_NAMES:
        return ROOM_NAMES[card]
    return card


def get_reachable_targets(
    tokens: Dict[str, Dict[str, Any]],
    color: str,
    steps: int,
) -> Tuple[List[List[int]], List[str]]:
    """Return reachable ([row, col] hallway cells, room_ids) within <= steps orthogonal moves."""
    if steps <= 0:
        return [], []

    tok = tokens[color]
    cur_room: Optional[str] = tok.get("room")

    # Corridors occupied by other corridor tokens block movement through/onto them
    blocked_corridors: Set[Tuple[int, int]] = set()
    for c, otok in tokens.items():
        if c != color and otok.get("room") is None:
            blocked_corridors.add((int(otok["row"]), int(otok["col"])))

    visited: Dict[Tuple[int, int], int] = {}
    queue: deque[Tuple[Tuple[int, int], int]] = deque()

    if cur_room is not None:
        # Exiting a room steps onto any unblocked door cell at cost 1
        for door in ROOM_DEFS[cur_room]["doors"]:
            if door not in blocked_corridors:
                visited[door] = 1
                queue.append((door, 1))
    else:
        start = (int(tok["row"]), int(tok["col"]))
        visited[start] = 0
        queue.append((start, 0))

    reachable_rooms: Set[str] = set()
    while queue:
        (r, c), dist = queue.popleft()
        # Check if standing at any other room's door lets us enter that room
        for room_id in DOOR_TO_ROOMS.get((r, c), []):
            if room_id != cur_room and dist <= steps:
                reachable_rooms.add(room_id)

        if dist >= steps:
            continue
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if (nr, nc) in CORRIDOR_CELLS and (nr, nc) not in blocked_corridors:
                nd = dist + 1
                if (nr, nc) not in visited or nd < visited[(nr, nc)]:
                    visited[(nr, nc)] = nd
                    queue.append(((nr, nc), nd))

    cells = [[r, c] for (r, c), d in sorted(visited.items()) if d >= 1]
    rooms = sorted(reachable_rooms)
    return cells, rooms
