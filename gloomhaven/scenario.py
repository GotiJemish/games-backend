from collections import deque
import random
from typing import Any, Dict, List, Optional, Set, Tuple

GH_COLORS: List[str] = ["RED", "BLUE", "GREEN", "YELLOW"]

# Pointy-top hex axial directions
HEX_DIRS: List[Tuple[int, int]] = [
    (1, -1),
    (1, 0),
    (0, 1),
    (-1, 1),
    (-1, 0),
    (0, -1),
]

ELEMENTS: List[str] = ["FIRE", "ICE", "AIR", "EARTH", "LIGHT", "DARK"]


def parse_coord(key: str) -> Tuple[int, int]:
    qs, rs = key.split(",")
    return int(qs), int(rs)


def coord_key(q: int, r: int) -> str:
    return f"{q},{r}"


def hex_dist(q1: int, r1: int, q2: int, r2: int) -> int:
    dq = q1 - q2
    dr = r1 - r2
    return (abs(dq) + abs(dq + dr) + abs(dr)) // 2


# Class roster mapped to lobby colors RED / BLUE / GREEN / YELLOW
MERCENARY_CLASSES: Dict[str, Dict[str, Any]] = {
    "RED": {
        "class_name": "Inox Brute",
        "title": "Frontline Juggernaut",
        "max_hp": 10,
        "cards": [
            {
                "id": "brute_trample",
                "name": "Trample",
                "init": 72,
                "top": {"kind": "attack", "value": 3, "range": 1, "pierce": 2, "desc": "Attack 3 (Pierce 2)"},
                "bottom": {"kind": "move", "value": 4, "jump": True, "desc": "Move 4 (Jump)"},
                "loss": False,
            },
            {
                "id": "brute_sweeping",
                "name": "Sweeping Blow",
                "init": 64,
                "top": {"kind": "attack", "value": 3, "range": 1, "targets": 2, "desc": "Attack 3, Target 2"},
                "bottom": {"kind": "move", "value": 3, "shield": 1, "desc": "Move 3, Shield 1"},
                "loss": False,
            },
            {
                "id": "brute_shield_bash",
                "name": "Shield Bash",
                "init": 15,
                "top": {"kind": "attack", "value": 4, "range": 1, "stun": True, "desc": "Attack 4, Stun (Lost)", "loss": True},
                "bottom": {"kind": "shield", "value": 2, "desc": "Shield 2 this round"},
                "loss": False,
            },
            {
                "id": "brute_grab_go",
                "name": "Grab and Go",
                "init": 87,
                "top": {"kind": "loot", "value": 1, "desc": "Loot 1 (range 1)"},
                "bottom": {"kind": "move", "value": 4, "desc": "Move 4"},
                "loss": False,
            },
            {
                "id": "brute_provoking",
                "name": "Provoking Roar",
                "init": 10,
                "top": {"kind": "attack", "value": 2, "range": 1, "disarm": True, "desc": "Attack 2, Disarm"},
                "bottom": {"kind": "heal", "value": 3, "range": 0, "desc": "Heal 3 Self"},
                "loss": False,
            },
            {
                "id": "brute_leaping",
                "name": "Leaping Cleave",
                "init": 54,
                "top": {"kind": "attack", "value": 3, "range": 1, "infuse": "AIR", "desc": "Attack 3, Infuse Air"},
                "bottom": {"kind": "move", "value": 3, "jump": True, "infuse": "AIR", "desc": "Move 3 (Jump)"},
                "loss": False,
            },
            {
                "id": "brute_warding",
                "name": "Warding Strength",
                "init": 32,
                "top": {"kind": "attack", "value": 3, "range": 1, "desc": "Attack 3"},
                "bottom": {"kind": "shield", "value": 1, "heal": 2, "desc": "Shield 1, Heal 2"},
                "loss": False,
            },
            {
                "id": "brute_assault",
                "name": "Overwhelming Assault",
                "init": 61,
                "top": {"kind": "attack", "value": 6, "range": 1, "loss": True, "desc": "Attack 6 (Lost)"},
                "bottom": {"kind": "move", "value": 3, "push": 1, "desc": "Move 3"},
                "loss": False,
            },
        ],
    },
    "BLUE": {
        "class_name": "Orchid Spellweaver",
        "title": "Elemental Mystic",
        "max_hp": 7,
        "cards": [
            {
                "id": "sw_fire_orbs",
                "name": "Fire Orbs",
                "init": 69,
                "top": {"kind": "attack", "value": 3, "range": 3, "targets": 3, "infuse": "FIRE", "loss": True, "desc": "Attack 3, Range 3, Target 3, Fire (Lost)"},
                "bottom": {"kind": "move", "value": 3, "desc": "Move 3"},
                "loss": False,
            },
            {
                "id": "sw_mana_bolt",
                "name": "Mana Bolt",
                "init": 7,
                "top": {"kind": "attack", "value": 2, "range": 3, "consume": "FIRE", "bonus": 2, "desc": "Attack 2, R3 (Consume Fire: +2)"},
                "bottom": {"kind": "heal", "value": 3, "range": 2, "desc": "Heal 3, Range 2"},
                "loss": False,
            },
            {
                "id": "sw_frost_armor",
                "name": "Frost Armor",
                "init": 20,
                "top": {"kind": "attack", "value": 2, "range": 3, "infuse": "ICE", "desc": "Attack 2, R3, Infuse Ice"},
                "bottom": {"kind": "shield", "value": 2, "heal": 1, "desc": "Shield 2, Heal 1 Self"},
                "loss": False,
            },
            {
                "id": "sw_flame_strike",
                "name": "Flame Strike",
                "init": 36,
                "top": {"kind": "attack", "value": 3, "range": 2, "consume": "FIRE", "bonus": 1, "infuse": "FIRE", "desc": "Attack 3, R2 (+1 if Fire)"},
                "bottom": {"kind": "attack", "value": 2, "range": 2, "desc": "Attack 2, Range 2"},
                "loss": False,
            },
            {
                "id": "sw_impaling",
                "name": "Impaling Eruption",
                "init": 70,
                "top": {"kind": "attack", "value": 4, "range": 3, "infuse": "EARTH", "loss": True, "desc": "Attack 4, R3, Earth (Lost)"},
                "bottom": {"kind": "move", "value": 4, "desc": "Move 4"},
                "loss": False,
            },
            {
                "id": "sw_crackling",
                "name": "Crackling Air",
                "init": 25,
                "top": {"kind": "attack", "value": 3, "range": 3, "infuse": "AIR", "desc": "Attack 3, R3, Infuse Air"},
                "bottom": {"kind": "move", "value": 3, "infuse": "AIR", "desc": "Move 3, Infuse Air"},
                "loss": False,
            },
            {
                "id": "sw_aid_ether",
                "name": "Aid from Ether",
                "init": 91,
                "top": {"kind": "heal", "value": 4, "range": 3, "desc": "Heal 4, Range 3"},
                "bottom": {"kind": "move", "value": 2, "shield": 1, "desc": "Move 2, Shield 1"},
                "loss": False,
            },
            {
                "id": "sw_reviving_ether",
                "name": "Reviving Ether",
                "init": 80,
                "top": {"kind": "recover_lost", "value": 99, "loss": True, "desc": "Recover ALL Lost cards (Lost)"},
                "bottom": {"kind": "move", "value": 4, "jump": True, "infuse": "DARK", "desc": "Move 4 (Jump)"},
                "loss": False,
            },
        ],
    },
    "GREEN": {
        "class_name": "Human Scoundrel",
        "title": "Shadow Assassin",
        "max_hp": 8,
        "cards": [
            {
                "id": "sc_backstab",
                "name": "Backstab",
                "init": 6,
                "top": {"kind": "attack", "value": 5, "range": 1, "loss": True, "desc": "Attack 5 (Lost)"},
                "bottom": {"kind": "move", "value": 4, "desc": "Move 4"},
                "loss": False,
            },
            {
                "id": "sc_single_out",
                "name": "Single Out",
                "init": 86,
                "top": {"kind": "attack", "value": 4, "range": 1, "desc": "Attack 4"},
                "bottom": {"kind": "loot", "value": 2, "desc": "Loot 2 (range 2)"},
                "loss": False,
            },
            {
                "id": "sc_venom_shiv",
                "name": "Venom Shiv",
                "init": 60,
                "top": {"kind": "attack", "value": 3, "range": 1, "poison": True, "desc": "Attack 3, Poison"},
                "bottom": {"kind": "move", "value": 5, "desc": "Move 5"},
                "loss": False,
            },
            {
                "id": "sc_flanking",
                "name": "Flanking Strike",
                "init": 4,
                "top": {"kind": "attack", "value": 3, "range": 1, "desc": "Attack 3 (Init 4!)"},
                "bottom": {"kind": "move", "value": 4, "desc": "Move 4"},
                "loss": False,
            },
            {
                "id": "sc_throwing",
                "name": "Throwing Knives",
                "init": 10,
                "top": {"kind": "attack", "value": 2, "range": 3, "targets": 2, "desc": "Attack 2, Range 3, Target 2"},
                "bottom": {"kind": "move", "value": 3, "desc": "Move 3"},
                "loss": False,
            },
            {
                "id": "sc_quick_hands",
                "name": "Quick Hands",
                "init": 64,
                "top": {"kind": "move", "value": 2, "attack": 2, "desc": "Attack 2"},
                "bottom": {"kind": "move", "value": 3, "loot": 1, "desc": "Move 3, Loot 1"},
                "loss": False,
            },
            {
                "id": "sc_swift_bow",
                "name": "Swift Bow",
                "init": 36,
                "top": {"kind": "attack", "value": 3, "range": 4, "desc": "Attack 3, Range 4"},
                "bottom": {"kind": "move", "value": 3, "jump": True, "desc": "Move 3 (Jump)"},
                "loss": False,
            },
            {
                "id": "sc_smoke_bomb",
                "name": "Smoke Bomb",
                "init": 12,
                "top": {"kind": "heal", "value": 3, "shield": 1, "infuse": "DARK", "desc": "Heal 3, Shield 1, Dark"},
                "bottom": {"kind": "move", "value": 4, "jump": True, "desc": "Move 4 (Jump)"},
                "loss": False,
            },
        ],
    },
    "YELLOW": {
        "class_name": "Savvas Cragheart",
        "title": "Stone Geomancer",
        "max_hp": 10,
        "cards": [
            {
                "id": "ch_avalanche",
                "name": "Avalanche",
                "init": 75,
                "top": {"kind": "attack", "value": 4, "range": 1, "targets": 2, "infuse": "EARTH", "loss": True, "desc": "Attack 4, Target 2, Earth (Lost)"},
                "bottom": {"kind": "move", "value": 3, "desc": "Move 3"},
                "loss": False,
            },
            {
                "id": "ch_crater",
                "name": "Crater",
                "init": 61,
                "top": {"kind": "attack", "value": 3, "range": 3, "infuse": "EARTH", "desc": "Attack 3, R3, Infuse Earth"},
                "bottom": {"kind": "move", "value": 3, "jump": True, "desc": "Move 3 (Jump)"},
                "loss": False,
            },
            {
                "id": "ch_boulder",
                "name": "Massive Boulder",
                "init": 87,
                "top": {"kind": "attack", "value": 3, "range": 3, "consume": "EARTH", "bonus": 2, "infuse": "EARTH", "desc": "Attack 3, R3 (Consume Earth: +2)"},
                "bottom": {"kind": "move", "value": 4, "desc": "Move 4"},
                "loss": False,
            },
            {
                "id": "ch_rumbling",
                "name": "Rumbling Advance",
                "init": 29,
                "top": {"kind": "heal", "value": 4, "range": 1, "infuse": "EARTH", "desc": "Heal 4 Self, Infuse Earth"},
                "bottom": {"kind": "move", "value": 2, "shield": 1, "desc": "Move 2, Shield 1"},
                "loss": False,
            },
            {
                "id": "ch_tornado",
                "name": "Dirt Tornado",
                "init": 82,
                "top": {"kind": "attack", "value": 2, "range": 3, "targets": 3, "desc": "Attack 2, R3, Target 3"},
                "bottom": {"kind": "move", "value": 3, "desc": "Move 3"},
                "loss": False,
            },
            {
                "id": "ch_heaving",
                "name": "Heaving Swing",
                "init": 57,
                "top": {"kind": "attack", "value": 3, "range": 1, "pierce": 2, "desc": "Attack 3, Pierce 2"},
                "bottom": {"kind": "move", "value": 3, "desc": "Move 3"},
                "loss": False,
            },
            {
                "id": "ch_backup",
                "name": "Backup Ammunition",
                "init": 77,
                "top": {"kind": "attack", "value": 2, "range": 4, "targets": 2, "desc": "Attack 2, R4, Target 2"},
                "bottom": {"kind": "heal", "value": 3, "range": 2, "desc": "Heal 3, Range 2"},
                "loss": False,
            },
            {
                "id": "ch_unstable",
                "name": "Unstable Upheaval",
                "init": 13,
                "top": {"kind": "attack", "value": 4, "range": 2, "infuse": "EARTH", "desc": "Attack 4, R2, Earth"},
                "bottom": {"kind": "shield", "value": 2, "desc": "Shield 2 this round"},
                "loss": False,
            },
        ],
    },
}

MONSTER_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "BANDIT_GUARD": {
        "name": "Bandit Guard",
        "max_hp": 5,
        "move": 2,
        "attack": 3,
        "range": 1,
        "shield": 0,
        "actions": [
            {"init": 15, "move": 1, "attack": 2, "shield": 1, "desc": "Move 1, Attack 2, Shield 1"},
            {"init": 30, "move": 2, "attack": 3, "shield": 0, "desc": "Move 2, Attack 3"},
            {"init": 50, "move": 2, "attack": 3, "shield": 0, "desc": "Move 2, Attack 3"},
            {"init": 70, "move": 1, "attack": 4, "shield": 0, "desc": "Move 1, Attack 4"},
        ],
    },
    "BANDIT_ARCHER": {
        "name": "Bandit Archer",
        "max_hp": 4,
        "move": 2,
        "attack": 2,
        "range": 4,
        "shield": 0,
        "actions": [
            {"init": 16, "move": 1, "attack": 2, "range": 4, "desc": "Move 1, Attack 2 (R4)"},
            {"init": 31, "move": 2, "attack": 3, "range": 3, "desc": "Move 2, Attack 3 (R3)"},
            {"init": 44, "move": 0, "attack": 3, "range": 5, "desc": "Attack 3 (R5)"},
            {"init": 56, "move": 2, "attack": 2, "range": 4, "desc": "Move 2, Attack 2 (R4)"},
        ],
    },
    "LIVING_BONES": {
        "name": "Living Bones",
        "max_hp": 6,
        "move": 3,
        "attack": 3,
        "range": 1,
        "shield": 1,
        "actions": [
            {"init": 20, "move": 3, "attack": 2, "targets": 2, "desc": "Move 3, Attack 2 (Target 2)"},
            {"init": 45, "move": 2, "attack": 3, "shield": 1, "desc": "Move 2, Attack 3, Shield 1"},
            {"init": 74, "move": 2, "attack": 4, "shield": 0, "desc": "Move 2, Attack 4"},
        ],
    },
    "CULTIST_BOSS": {
        "name": "Barrow Necromancer",
        "max_hp": 11,
        "move": 2,
        "attack": 4,
        "range": 2,
        "shield": 1,
        "elite": True,
        "actions": [
            {"init": 10, "move": 2, "attack": 3, "heal": 2, "desc": "Move 2, Attack 3, Heal 2 Self"},
            {"init": 39, "move": 2, "attack": 4, "targets": 2, "desc": "Move 2, Attack 4 (Target 2)"},
            {"init": 63, "move": 1, "attack": 5, "shield": 1, "desc": "Move 1, Attack 5, Shield 1"},
        ],
    },
}


def build_modifier_deck() -> List[Dict[str, Any]]:
    cards: List[Dict[str, Any]] = []
    cards.extend([{"label": "+0", "delta": 0, "mult": 1, "reshuffle": False} for _ in range(6)])
    cards.extend([{"label": "+1", "delta": 1, "mult": 1, "reshuffle": False} for _ in range(5)])
    cards.extend([{"label": "-1", "delta": -1, "mult": 1, "reshuffle": False} for _ in range(5)])
    cards.append({"label": "+2", "delta": 2, "mult": 1, "reshuffle": False})
    cards.append({"label": "-2", "delta": -2, "mult": 1, "reshuffle": False})
    cards.append({"label": "×2", "delta": 0, "mult": 2, "reshuffle": True})
    cards.append({"label": "Miss", "delta": 0, "mult": 0, "reshuffle": True})
    random.shuffle(cards)
    return cards


def build_black_barrow_map() -> Dict[str, Any]:
    """Build 3-room hex dungeon map on axial coordinates."""
    tiles: Dict[str, Dict[str, Any]] = {}

    def add_room(room_id: int, q_min: int, q_max: int, r_min: int, r_max: int) -> None:
        for r in range(r_min, r_max + 1):
            for q in range(q_min, q_max + 1):
                tiles[coord_key(q, r)] = {
                    "room": room_id,
                    "terrain": "FLOOR",  # FLOOR | OBSTACLE | TRAP | DOOR
                    "open": room_id == 1,
                    "coin": False,
                    "treasure": False,
                }

    # Room 1: Entry Crypt (immediately open)
    add_room(1, 0, 3, 0, 3)
    # Door 1 bridge between Room 1 and Room 2
    tiles["4,1"] = {"room": 1, "terrain": "DOOR", "door_id": 2, "open": False, "coin": False, "treasure": False}
    # Room 2: Guard Hall
    add_room(2, 5, 8, -1, 2)
    # Door 2 bridge between Room 2 and Room 3
    tiles["9,0"] = {"room": 2, "terrain": "DOOR", "door_id": 3, "open": False, "coin": False, "treasure": False}
    # Room 3: Necromancer's Vault
    add_room(3, 10, 13, -2, 1)

    # Tactically placed obstacles & traps
    for obs in ("2,1", "6,0", "7,2", "11,-1", "11,1"):
        if obs in tiles:
            tiles[obs]["terrain"] = "OBSTACLE"
    for trap in ("1,2", "6,1", "10,0"):
        if trap in tiles:
            tiles[trap]["terrain"] = "TRAP"

    # Starting coins & Chest
    tiles["3,0"]["coin"] = True
    tiles["7,0"]["coin"] = True
    tiles["13,-1"]["treasure"] = True

    return {
        "tiles": tiles,
        "room_spawns": {
            "1": [
                {"kind": "BANDIT_GUARD", "q": 2, "r": 2},
                {"kind": "BANDIT_GUARD", "q": 3, "r": 2},
                {"kind": "BANDIT_ARCHER", "q": 2, "r": 3},
            ],
            "2": [
                {"kind": "BANDIT_GUARD", "q": 7, "r": 1},
                {"kind": "BANDIT_ARCHER", "q": 8, "r": -1},
                {"kind": "LIVING_BONES", "q": 6, "r": 2},
            ],
            "3": [
                {"kind": "LIVING_BONES", "q": 12, "r": -1},
                {"kind": "LIVING_BONES", "q": 12, "r": 1},
                {"kind": "CULTIST_BOSS", "q": 13, "r": 0},
            ],
        },
        "spawn_points": [
            (0, 1),
            (0, 2),
            (1, 0),
            (1, 1),
        ],
    }


def _occupied_set(state: Dict[str, Any], exclude_id: Optional[str] = None) -> Dict[str, str]:
    occ: Dict[str, str] = {}
    for c, m in state["mercenaries"].items():
        if not m["exhausted"] and c != exclude_id:
            occ[coord_key(m["q"], m["r"])] = f"MERC:{c}"
    for mid, mon in state["monsters"].items():
        if mon["hp"] > 0 and mid != exclude_id:
            occ[coord_key(mon["q"], mon["r"])] = f"MON:{mid}"
    return occ


def reachable_hexes(
    state: Dict[str, Any],
    start_q: int,
    start_r: int,
    steps: int,
    jump: bool = False,
    is_monster: bool = False,
) -> Set[str]:
    tiles = state["tiles"]
    occ = _occupied_set(state)
    visited: Dict[str, int] = {coord_key(start_q, start_r): 0}
    queue: deque[Tuple[int, int, int]] = deque([(start_q, start_r, 0)])
    valid_stops: Set[str] = set()

    while queue:
        cq, cr, dist = queue.popleft()
        if dist >= steps:
            continue
        for dq, dr in HEX_DIRS:
            nq, nr = cq + dq, cr + dr
            nk = coord_key(nq, nr)
            t = tiles.get(nk)
            if not t:
                continue
            # Monsters cannot open or walk through closed doors, nor onto traps unless forced
            is_door = t["terrain"] == "DOOR"
            if not t["open"] and not (not is_monster and is_door):
                continue
            if t["terrain"] == "OBSTACLE" and not jump:
                continue
            if is_monster and t["terrain"] == "TRAP":
                continue

            occupant = occ.get(nk)
            # Cannot move through enemies (or mercenaries if monster) unless Jumping
            if occupant:
                same_team = (occupant.startswith("MON:") if is_monster else occupant.startswith("MERC:"))
                if not same_team and not jump:
                    continue

            nd = dist + 1
            if nk not in visited or nd < visited[nk]:
                visited[nk] = nd
                queue.append((nq, nr, nd))
                # Can only finish movement on an unoccupied tile that isn't an obstacle
                if not occupant and t["terrain"] != "OBSTACLE":
                    valid_stops.add(nk)

    return valid_stops


def shortest_step_toward(
    state: Dict[str, Any],
    start_q: int,
    start_r: int,
    goal_coords: List[Tuple[int, int]],
    steps: int,
    jump: bool = False,
    is_monster: bool = False,
) -> Optional[Tuple[int, int]]:
    reachable = reachable_hexes(state, start_q, start_r, steps, jump=jump, is_monster=is_monster)
    if not reachable or not goal_coords:
        return None
    best_coord: Optional[Tuple[int, int]] = None
    best_score = 10**9
    for nk in reachable:
        nq, nr = parse_coord(nk)
        t = state["tiles"][nk]
        min_d = min(hex_dist(nq, nr, gq, gr) for gq, gr in goal_coords)
        trap_pen = 50 if (not jump and t["terrain"] == "TRAP") else 0
        door_bonus = -2 if t["terrain"] == "DOOR" and not t["open"] else 0
        sc = min_d * 10 + trap_pen + door_bonus
        if sc < best_score:
            best_score = sc
            best_coord = (nq, nr)
    return best_coord
