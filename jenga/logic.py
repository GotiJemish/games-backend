import copy
import random
from typing import Any

from .tower_physics import (
    JENGA_COLORS,
    compute_block_diagnostics,
    create_initial_blocks,
    evaluate_tower_stability,
    get_available_top_slots,
    get_extractable_block_ids,
    get_top_layer_index,
)


def initialize_board(player_colors: list[str], difficulty: str = "medium") -> dict[str, Any]:
    """Initialize a fresh 54-block (18-layer) Jenga match."""
    active = list(player_colors) if player_colors else ["RED", "BLUE"]
    blocks = create_initial_blocks()
    stability = evaluate_tower_stability(blocks)
    top_layer = get_top_layer_index(blocks)
    target_layer, open_slots = get_available_top_slots(blocks)

    return {
        "game": "jenga",
        "difficulty": difficulty,
        "playerOrder": active,
        "currentTurn": active[0],
        "phase": "selecting",  # selecting | placing | collapsed
        "blocks": blocks,
        "heldBlock": None,
        "topLayer": top_layer,
        "placementTarget": {"layer": target_layer, "openSlots": open_slots},
        "movesCompleted": 0,
        "lastSafePlayer": None,
        "winner": None,
        "loser": None,
        "lastAction": {
            "player": None,
            "type": "start",
            "summary": "18-story hardwood tower stacked (54 blocks). Pull any block below the top completed row!",
        },
        "stability": stability,
        "diagnostics": compute_block_diagnostics(blocks),
        "towerHeight": top_layer + 1,
        "turnWobble": 0.0,
        "log": [
            "54-block Jenga tower erected (18 stories). Extract from any layer below the highest completed row."
        ],
    }


def _next_player(order: list[str], current: str) -> str:
    if not order:
        return current
    idx = order.index(current) if current in order else 0
    return order[(idx + 1) % len(order)]


def make_action(
    board_state: dict[str, Any],
    player_color: str,
    action_type: str,
    payload: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], bool, str, str | None]:
    """
    Execute a Jenga turn action ('extract' or 'place').
    Returns: (new_state, success, message, next_turn_color)
    """
    payload = payload or {}
    state = copy.deepcopy(board_state)
    order: list[str] = state.get("playerOrder", list(JENGA_COLORS[:2]))
    phase = state.get("phase", "selecting")

    if phase == "collapsed" or state.get("winner"):
        return board_state, False, "The tower has already collapsed!", None

    if state.get("currentTurn") != player_color:
        return board_state, False, "It is not your turn!", None

    blocks: list[dict[str, Any]] = state.get("blocks", [])

    if action_type == "extract":
        if phase != "selecting" or state.get("heldBlock") is not None:
            return board_state, False, "You already pulled a block—stack it on top first!", None

        block_id = str(payload.get("blockId", ""))
        precision = float(payload.get("precision", 0.85))
        precision = max(0.0, min(1.0, precision))

        extractable = set(get_extractable_block_ids(blocks))
        if block_id not in extractable:
            return board_state, False, "You must pull a block strictly below the highest completed row.", None

        pulled_idx = next((i for i, b in enumerate(blocks) if str(b["id"]) == block_id), None)
        if pulled_idx is None:
            return board_state, False, "Block not found in tower.", None

        pulled_block = blocks.pop(pulled_idx)
        from_layer = int(pulled_block["layer"])

        # Pull imperfection introduces lateral tremor into surviving blocks in neighboring layers
        friction = float(pulled_block.get("friction", 1.0))
        slop = max(0.0, 1.0 - precision) * (0.65 + 0.35 * friction)
        wobble = round(min(0.45, slop * 0.32), 4)

        if slop > 0.08:
            for b in blocks:
                if abs(int(b["layer"]) - from_layer) <= 2:
                    sign_x = random.choice([-1.0, 1.0])
                    sign_z = random.choice([-1.0, 1.0])
                    b["jitterX"] = round(max(-0.18, min(0.18, float(b.get("jitterX", 0.0)) + sign_x * slop * 0.032)), 4)
                    b["jitterZ"] = round(max(-0.18, min(0.18, float(b.get("jitterZ", 0.0)) + sign_z * slop * 0.032)), 4)

        stability = evaluate_tower_stability(blocks, extra_wobble=wobble)
        target_layer, open_slots = get_available_top_slots(blocks)

        if not stability["stable"]:
            last_safe = state.get("lastSafePlayer")
            winner = last_safe if last_safe and last_safe != player_color else _next_player(order, player_color)
            msg = f"TIMBER! {player_color} pulled block from Layer {from_layer + 1} and toppled the tower! {winner} wins!"
            state["blocks"] = blocks
            state["heldBlock"] = pulled_block
            state["phase"] = "collapsed"
            state["winner"] = winner
            state["loser"] = player_color
            state["currentTurn"] = None
            state["turnWobble"] = wobble
            state["stability"] = stability
            state["diagnostics"] = {}
            state["lastAction"] = {
                "player": player_color,
                "type": "collapse",
                "blockId": block_id,
                "fromLayer": from_layer,
                "summary": msg,
            }
            state["log"] = ([msg] + state.get("log", []))[:30]
            return state, True, msg, None

        # Successfully extracted! Hold block cleanly for placement on top.
        state["blocks"] = blocks
        state["heldBlock"] = pulled_block
        state["phase"] = "placing"
        state["turnWobble"] = wobble
        state["stability"] = stability
        state["placementTarget"] = {"layer": target_layer, "openSlots": open_slots}
        state["diagnostics"] = {}
        msg = (
            f"{player_color} pulled block from Layer {from_layer + 1} "
            f"(stability {stability['stabilityScore']}%). Choose a top slot to stack!"
        )
        state["lastAction"] = {
            "player": player_color,
            "type": "extract",
            "blockId": block_id,
            "fromLayer": from_layer,
            "precision": round(precision, 2),
            "summary": msg,
        }
        state["log"] = ([msg] + state.get("log", []))[:30]
        return state, True, msg, player_color

    if action_type == "place":
        held = state.get("heldBlock")
        if phase != "placing" or not held:
            return board_state, False, "Extract a block before stacking on top.", None

        target_layer, open_slots = get_available_top_slots(blocks)
        slot = payload.get("slot")
        if slot is None:
            slot = open_slots[0]
        slot = int(slot)
        if slot not in open_slots:
            return board_state, False, f"Slot {slot + 1} on Layer {target_layer + 1} is already occupied.", None

        placed = dict(held)
        placed["layer"] = target_layer
        placed["slot"] = slot
        placed["jitterX"] = round(random.uniform(-0.025, 0.025), 4)
        placed["jitterZ"] = round(random.uniform(-0.025, 0.025), 4)
        placed["slideOffset"] = round(random.uniform(-0.03, 0.03), 4)
        blocks.append(placed)

        wobble = round(float(state.get("turnWobble", 0.0)) * 0.45 + 0.015, 4)
        stability = evaluate_tower_stability(blocks, extra_wobble=wobble)
        top_layer = get_top_layer_index(blocks)
        next_target, next_slots = get_available_top_slots(blocks)

        if not stability["stable"]:
            last_safe = state.get("lastSafePlayer")
            winner = last_safe if last_safe and last_safe != player_color else _next_player(order, player_color)
            msg = f"CRASH! Placing on Layer {target_layer + 1} tipped the balance! {winner} wins!"
            state["blocks"] = blocks
            state["heldBlock"] = None
            state["phase"] = "collapsed"
            state["winner"] = winner
            state["loser"] = player_color
            state["currentTurn"] = None
            state["topLayer"] = top_layer
            state["towerHeight"] = top_layer + 1
            state["stability"] = stability
            state["diagnostics"] = {}
            state["lastAction"] = {
                "player": player_color,
                "type": "collapse",
                "toLayer": target_layer,
                "slot": slot,
                "summary": msg,
            }
            state["log"] = ([msg] + state.get("log", []))[:30]
            return state, True, msg, None

        next_turn = _next_player(order, player_color)
        state["blocks"] = blocks
        state["heldBlock"] = None
        state["phase"] = "selecting"
        state["currentTurn"] = next_turn
        state["lastSafePlayer"] = player_color
        state["movesCompleted"] = int(state.get("movesCompleted", 0)) + 1
        state["topLayer"] = top_layer
        state["towerHeight"] = top_layer + 1
        state["placementTarget"] = {"layer": next_target, "openSlots": next_slots}
        state["turnWobble"] = 0.0
        state["stability"] = stability
        state["diagnostics"] = compute_block_diagnostics(blocks)
        msg = (
            f"{player_color} stacked onto Layer {target_layer + 1} (Slot {slot + 1}). "
            f"Height: {top_layer + 1} stories · Stability {stability['stabilityScore']}%."
        )
        state["lastAction"] = {
            "player": player_color,
            "type": "place",
            "toLayer": target_layer,
            "slot": slot,
            "summary": msg,
        }
        state["log"] = ([msg] + state.get("log", []))[:30]
        return state, True, msg, next_turn

    return board_state, False, f"Unknown Jenga action: {action_type}", None
