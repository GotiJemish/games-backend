import copy
import random
from typing import Any, Dict, List, Optional, Set, Tuple

# Default color order puts RED (Bottom) and BLUE (Top) opposite in 2P matches
PACHISI_COLORS: List[str] = ["RED", "BLUE", "GREEN", "YELLOW"]

# Map player color to Arm index (0=Bottom, 1=Right, 2=Top, 3=Left)
ARM_FOR_COLOR: Dict[str, int] = {
    "RED": 0,
    "GREEN": 1,
    "BLUE": 2,
    "YELLOW": 3,
}

# 6 Cowrie Shell values by number of mouths-up (0..6)
COWRIE_TABLE: Dict[int, Dict[str, Any]] = {
    0: {"steps": 6, "label": "Chhakka (6)", "grace": True, "bonus": True},
    1: {"steps": 10, "label": "Dus (10)", "grace": True, "bonus": True},
    2: {"steps": 2, "label": "Do (2)", "grace": False, "bonus": False},
    3: {"steps": 3, "label": "Teen (3)", "grace": False, "bonus": False},
    4: {"steps": 4, "label": "Char (4)", "grace": False, "bonus": False},
    5: {"steps": 25, "label": "Pachis (25)", "grace": True, "bonus": True},
    6: {"steps": 12, "label": "Bara (12)", "grace": True, "bonus": True},
}


def _rot_ccw(x: int, y: int, arm: int) -> Tuple[int, int]:
    cx, cy = x, y
    for _ in range(arm % 4):
        cx, cy = cy, 18 - cx
    return cx, cy


def _arm_outer(arm: int) -> List[Tuple[int, int]]:
    base = (
        [(8, y) for y in range(11, 19)]
        + [(9, 18)]
        + [(10, y) for y in range(18, 10, -1)]
    )
    return [_rot_ccw(x, y, arm) for x, y in base]


def _arm_middle(arm: int) -> List[Tuple[int, int]]:
    base = [(9, y) for y in range(11, 18)]
    return [_rot_ccw(x, y, arm) for x, y in base]


def build_player_path(color: str) -> List[Tuple[int, int]]:
    """Return full path coords for progress 1..83 (0=Charkoni start, 83=Charkoni home)."""
    arm = ARM_FOR_COLOR[color]
    mid = _arm_middle(arm)  # 7 cells: center->tip
    own_outer = _arm_outer(arm)  # 17 cells: (8,11)->(9,18)->(10,11)
    # After walking down mid[0..6], step onto tip own_outer[8] (9,18) -> own_outer[9..16] (10,18..10,11)
    path: List[Tuple[int, int]] = []
    path.extend(mid)  # progress 1..7
    path.extend(own_outer[8:])  # progress 8..16 (tip + right col up)
    for offset in range(1, 4):
        path.extend(_arm_outer((arm + offset) % 4))  # 17 each -> progress 17..67
    path.extend(own_outer[:8])  # progress 68..75 (left col down to tip)
    path.extend(list(reversed(mid)))  # progress 76..82 (home col up toward center)
    path.append((9, 9))  # progress 83 = Charkoni Finish
    return path


PLAYER_PATHS: Dict[str, List[Tuple[int, int]]] = {
    c: build_player_path(c) for c in PACHISI_COLORS
}

# 12 Traditional Pachisi Castles (Safe Squares): 3 per arm
CASTLE_COORDS: Set[Tuple[int, int]] = set()
for _a in range(4):
    CASTLE_COORDS.add(_rot_ccw(9, 14, _a))
    CASTLE_COORDS.add(_rot_ccw(8, 13, _a))
    CASTLE_COORDS.add(_rot_ccw(10, 13, _a))


def coord_for_progress(color: str, progress: int) -> Optional[Tuple[int, int]]:
    if progress <= 0 or progress >= 83:
        return (9, 9)
    return PLAYER_PATHS[color][progress - 1]


def throw_cowries() -> Dict[str, Any]:
    shells = [random.choice([0, 1]) for _ in range(6)]
    mouths_up = sum(shells)
    spec = COWRIE_TABLE[mouths_up]
    return {
        "shells": shells,
        "mouths_up": mouths_up,
        "steps": spec["steps"],
        "label": spec["label"],
        "grace": spec["grace"],
        "bonus": spec["bonus"],
    }


def legal_pawn_moves(state: Dict[str, Any], color: str, steps: int, grace: bool) -> List[int]:
    pawns: List[int] = state["players"][color]
    all_home_start = all(pr == 0 for pr in pawns)
    legal: List[int] = []
    for idx, pr in enumerate(pawns):
        if pr == 83:
            continue
        if pr == 0:
            # First pawn enters on any roll; subsequent pawns require Grace (6, 10, 12, 25)
            if all_home_start or grace:
                legal.append(idx)
        elif pr + steps <= 83:
            legal.append(idx)
    return legal


def initialize_board(active_colors: Optional[List[str]] = None, difficulty: str = "medium") -> Dict[str, Any]:
    colors = [c for c in (active_colors or ["RED", "BLUE"]) if c in PACHISI_COLORS]
    if len(colors) < 2:
        colors = ["RED", "BLUE"]

    return {
        "players": {c: [0, 0, 0, 0] for c in colors},
        "captures": {c: 0 for c in colors},
        "turn_order": list(colors),
        "phase": "roll",  # "roll" | "move" | "finished"
        "last_throw": None,
        "pending_steps": None,
        "pending_grace": False,
        "pending_bonus": False,
        "bonus_streak": 0,
        "log": [f"Pachisi match begun ({', '.join(colors)}). Cast the 6 Cowrie Shells!"],
        "difficulty": difficulty,
        "winner": None,
    }


def _next_color(order: List[str], current: str) -> str:
    return order[(order.index(current) + 1) % len(order)]


def make_action(
    board_state: Dict[str, Any],
    color: str,
    action_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, str, Optional[str]]:
    state = copy.deepcopy(board_state)
    payload = payload or {}
    logs = list(state.get("log", []))

    if state.get("phase") == "finished":
        return board_state, False, "Pachisi match is already complete.", None
    if color not in state["players"]:
        return board_state, False, "Player not in this Pachisi match.", None

    if action_type == "roll":
        if state.get("phase") != "roll":
            return board_state, False, "Move a piece before casting Cowries again.", None

        throw = throw_cowries()
        state["last_throw"] = throw
        steps = throw["steps"]
        grace = throw["grace"]
        legal = legal_pawn_moves(state, color, steps, grace)

        if not legal:
            msg = f"{color} cast {throw['label']} — no legal moves."
            logs.append(msg)
            state["pending_steps"] = None
            state["pending_grace"] = False
            state["pending_bonus"] = False
            state["bonus_streak"] = 0
            state["phase"] = "roll"
            state["log"] = logs[-20:]
            return state, True, msg, _next_color(state["turn_order"], color)

        state["pending_steps"] = steps
        state["pending_grace"] = grace
        state["pending_bonus"] = throw["bonus"]
        state["phase"] = "move"
        msg = f"{color} cast {throw['label']}!"
        logs.append(msg)
        state["log"] = logs[-20:]
        return state, True, msg, color

    if action_type == "move":
        if state.get("phase") != "move" or state.get("pending_steps") is None:
            return board_state, False, "Cast the Cowrie Shells first.", None

        pawn_idx = int(payload.get("pawn_idx", -1))
        steps = int(state["pending_steps"])
        grace = bool(state.get("pending_grace", False))
        legal = legal_pawn_moves(state, color, steps, grace)
        if pawn_idx not in legal:
            return board_state, False, "Selected piece cannot move that distance.", None

        pawns = state["players"][color]
        old_pr = pawns[pawn_idx]
        if old_pr == 0:
            # Enter Charkoni Step 1 (or advance steps if first pawn already entered / grace)
            new_pr = min(83, steps)
        else:
            new_pr = old_pr + steps
        pawns[pawn_idx] = new_pr

        captured_note = ""
        captured_any = False
        if 1 <= new_pr < 83:
            dest = coord_for_progress(color, new_pr)
            if dest and dest not in CASTLE_COORDS:
                for opp in state["turn_order"]:
                    if opp == color:
                        continue
                    opp_pawns = state["players"][opp]
                    for oidx, opr in enumerate(opp_pawns):
                        if 1 <= opr < 83 and coord_for_progress(opp, opr) == dest:
                            opp_pawns[oidx] = 0
                            captured_any = True
                            state["captures"][color] += 1
                            captured_note = f" Captured {opp}'s piece!"

        # Check win condition
        if all(pr == 83 for pr in pawns):
            state["phase"] = "finished"
            state["winner"] = color
            msg = f"{color} brought all 4 pieces home to the Charkoni and WINS!"
            logs.append(msg)
            state["log"] = logs[-20:]
            return state, True, msg, None

        msg = f"{color} moved piece #{pawn_idx + 1} ({old_pr} → {new_pr}).{captured_note}"
        if new_pr == 83:
            msg = f"{color} reached the Charkoni Home with piece #{pawn_idx + 1}!{captured_note}"

        logs.append(msg)
        state["pending_steps"] = None
        state["pending_grace"] = False
        state["phase"] = "roll"

        extra_turn = (bool(state.get("pending_bonus")) or captured_any or new_pr == 83) and state["bonus_streak"] < 2
        if extra_turn:
            state["bonus_streak"] += 1
            logs.append(f"{color} earns a Bonus Cast!")
            state["log"] = logs[-20:]
            return state, True, msg + " (Bonus Cast!)", color

        state["bonus_streak"] = 0
        state["pending_bonus"] = False
        state["log"] = logs[-20:]
        return state, True, msg, _next_color(state["turn_order"], color)

    return board_state, False, f"Unknown Pachisi action: {action_type}", None
