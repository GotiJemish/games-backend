import math
from typing import Any

JENGA_COLORS = ["RED", "BLUE", "GREEN", "YELLOW", "PURPLE", "ORANGE"]

WOOD_GRAINS = ["maple", "oak", "birch", "teak"]

# Normalized tower coordinate system:
# Each block is 3.0 units long, 1.0 unit wide, 0.6 units tall.
# Layer % 2 == 0: blocks run along X axis (length=3.0 along X, placed at Z in [-1.0, 0.0, +1.0]).
# Layer % 2 == 1: blocks run along Z axis (length=3.0 along Z, placed at X in [-1.0, 0.0, +1.0]).
SLOT_COORDS = (-1.0, 0.0, 1.0)
BLOCK_HALF_WIDTH = 0.5
BLOCK_HALF_LENGTH = 1.5


def create_initial_blocks(rng=None) -> list[dict[str, Any]]:
    """Build a standard 54-block (18 layers x 3 blocks) wooden Jenga tower."""
    import random
    r = rng or random
    blocks: list[dict[str, Any]] = []
    block_num = 1
    for layer in range(18):
        for slot in range(3):
            blocks.append({
                "id": f"b_{block_num}",
                "layer": layer,
                "slot": slot,
                "mass": round(r.uniform(0.95, 1.05), 3),
                "friction": round(r.uniform(0.88, 1.12), 3),
                "grain": WOOD_GRAINS[(block_num + layer) % len(WOOD_GRAINS)],
                "jitterX": round(r.uniform(-0.035, 0.035), 4),
                "jitterZ": round(r.uniform(-0.035, 0.035), 4),
                "slideOffset": round(r.uniform(-0.04, 0.04), 4),
            })
            block_num += 1
    return blocks


def group_by_layer(blocks: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    layers: dict[int, list[dict[str, Any]]] = {}
    for b in blocks:
        layers.setdefault(int(b["layer"]), []).append(b)
    for l_idx in layers:
        layers[l_idx].sort(key=lambda blk: int(blk["slot"]))
    return layers


def get_top_layer_index(blocks: list[dict[str, Any]]) -> int:
    if not blocks:
        return 0
    return max(int(b["layer"]) for b in blocks)


def get_highest_complete_layer(blocks: list[dict[str, Any]]) -> int:
    layers = group_by_layer(blocks)
    if not layers:
        return 0
    top = max(layers.keys())
    if len(layers.get(top, [])) >= 3:
        return top
    return max(0, top - 1)


def get_extractable_block_ids(blocks: list[dict[str, Any]]) -> list[str]:
    """
    Authentic Jenga extraction rules:
    You may remove any block from any layer strictly below the highest completed 3-block layer.
    """
    highest_complete = get_highest_complete_layer(blocks)
    extractable: list[str] = []
    for b in blocks:
        if int(b["layer"]) < highest_complete:
            extractable.append(str(b["id"]))
    return extractable


def get_available_top_slots(blocks: list[dict[str, Any]]) -> tuple[int, list[int]]:
    """
    Returns (target_layer, open_slots) where open_slots is a list of free slots [0,1,2]
    on the incomplete top layer, or [0,1,2] on a fresh layer top+1 if top already has 3 blocks.
    """
    layers = group_by_layer(blocks)
    if not layers:
        return 0, [0, 1, 2]
    top = max(layers.keys())
    occupied = {int(b["slot"]) for b in layers[top]}
    if len(occupied) >= 3:
        return top + 1, [0, 1, 2]
    return top, [s for s in (0, 1, 2) if s not in occupied]


def _block_center(block: dict[str, Any]) -> tuple[float, float]:
    layer = int(block["layer"])
    slot = int(block["slot"])
    lateral = SLOT_COORDS[slot]
    slide = float(block.get("slideOffset", 0.0))
    jx = float(block.get("jitterX", 0.0))
    jz = float(block.get("jitterZ", 0.0))
    if layer % 2 == 0:
        # Runs along X, stacked across Z
        return slide + jx, lateral + jz
    else:
        # Runs along Z, stacked across X
        return lateral + jx, slide + jz


def _layer_support_bounds(layer_blocks: list[dict[str, Any]], layer_idx: int) -> tuple[float, float, float, float]:
    """
    Returns (minX, maxX, minZ, maxZ) convex support polygon bounds provided by blocks on `layer_idx`.
    """
    if not layer_blocks:
        return (0.0, 0.0, 0.0, 0.0)
    xs_min, xs_max, zs_min, zs_max = [], [], [], []
    for b in layer_blocks:
        cx, cz = _block_center(b)
        if layer_idx % 2 == 0:
            xs_min.append(cx - BLOCK_HALF_LENGTH)
            xs_max.append(cx + BLOCK_HALF_LENGTH)
            zs_min.append(cz - BLOCK_HALF_WIDTH)
            zs_max.append(cz + BLOCK_HALF_WIDTH)
        else:
            xs_min.append(cx - BLOCK_HALF_WIDTH)
            xs_max.append(cx + BLOCK_HALF_WIDTH)
            zs_min.append(cz - BLOCK_HALF_LENGTH)
            zs_max.append(cz + BLOCK_HALF_LENGTH)
    return (min(xs_min), max(xs_max), min(zs_min), max(zs_max))


def evaluate_tower_stability(
    blocks: list[dict[str, Any]],
    extra_wobble: float = 0.0,
) -> dict[str, Any]:
    """
    Evaluate structural stability across every layer bottom-to-top.
    Returns:
      stable: bool
      stabilityScore: float (0..100)
      collapseLayer: int | None
      collapseReason: str | None
      comX: float
      comZ: float
      layerStress: dict[int, float] (0..1 per layer)
      collapseVector: [dx, dz]
    """
    layers = group_by_layer(blocks)
    if not layers:
        return {
            "stable": False,
            "stabilityScore": 0.0,
            "collapseLayer": 0,
            "collapseReason": "No blocks remain in the tower.",
            "comX": 0.0,
            "comZ": 0.0,
            "layerStress": {},
            "collapseVector": [0.4, 0.3],
        }

    top = max(layers.keys())
    # Cumulative mass & center of mass above layer L
    total_mass_above = 0.0
    moment_x_above = 0.0
    moment_z_above = 0.0

    min_margin = 1.0
    collapse_layer: int | None = None
    collapse_reason: str | None = None
    collapse_vec = [0.0, 0.0]
    layer_stress: dict[int, float] = {}

    for l_idx in range(top, -1, -1):
        lblks = layers.get(l_idx, [])
        if not lblks:
            return {
                "stable": False,
                "stabilityScore": 0.0,
                "collapseLayer": l_idx,
                "collapseReason": f"Layer {l_idx + 1} has zero supporting blocks left!",
                "comX": moment_x_above / total_mass_above if total_mass_above else 0.0,
                "comZ": moment_z_above / total_mass_above if total_mass_above else 0.0,
                "layerStress": layer_stress,
                "collapseVector": [0.6, 0.4],
            }

        if total_mass_above > 0:
            com_x = moment_x_above / total_mass_above
            com_z = moment_z_above / total_mass_above
            min_x, max_x, min_z, max_z = _layer_support_bounds(lblks, l_idx)

            # Edge bevel and lateral micro-wobble shrink effective support slightly
            eff_shrink = 0.06 + extra_wobble * 0.22
            margin_left = (com_x - min_x) - eff_shrink
            margin_right = (max_x - com_x) - eff_shrink
            margin_back = (com_z - min_z) - eff_shrink
            margin_front = (max_z - com_z) - eff_shrink

            worst_x = min(margin_left, margin_right)
            worst_z = min(margin_back, margin_front)
            worst = min(worst_x, worst_z)

            # Single outer edge block holding significant upper tower weight is catastrophically unstable
            if len(lblks) == 1 and int(lblks[0]["slot"]) in (0, 2) and (top - l_idx) >= 1:
                # Overhang torque scales up strongly
                worst -= 0.12

            stress = max(0.0, min(1.0, 1.0 - (worst / 0.52)))
            layer_stress[l_idx] = round(stress, 3)

            if worst < min_margin:
                min_margin = worst

            if worst <= 0 and collapse_layer is None:
                collapse_layer = l_idx
                # Determine toppling direction vector away from support edge
                dx = -1.0 if margin_left <= margin_right and worst_x <= worst_z else (1.0 if worst_x <= worst_z else com_x)
                dz = -1.0 if margin_back <= margin_front and worst_z < worst_x else (1.0 if worst_z < worst_x else com_z)
                norm = math.hypot(dx, dz) or 1.0
                collapse_vec = [round(dx / norm, 3), round(dz / norm, 3)]
                collapse_reason = (
                    f"Center of mass shifted past Layer {l_idx + 1}'s support edge!"
                    if len(lblks) == 1
                    else f"Layer {l_idx + 1} lost balance under upper tower load!"
                )
        else:
            layer_stress[l_idx] = 0.05

        for b in lblks:
            m = float(b.get("mass", 1.0))
            bx, bz = _block_center(b)
            total_mass_above += m
            moment_x_above += m * bx
            moment_z_above += m * bz

    overall_com_x = moment_x_above / total_mass_above if total_mass_above else 0.0
    overall_com_z = moment_z_above / total_mass_above if total_mass_above else 0.0
    score = max(0.0, min(100.0, round((min_margin / 0.45) * 100.0, 1))) if collapse_layer is None else 0.0

    return {
        "stable": collapse_layer is None,
        "stabilityScore": score,
        "collapseLayer": collapse_layer,
        "collapseReason": collapse_reason,
        "comX": round(overall_com_x, 4),
        "comZ": round(overall_com_z, 4),
        "layerStress": {str(k): v for k, v in layer_stress.items()},
        "collapseVector": collapse_vec,
    }


def compute_block_diagnostics(blocks: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """
    For each extractable block, compute grip tightness ('Loose', 'Snug', 'Heavy', 'Critical')
    and whether removing it is predicted to hold steady.
    """
    extractable = set(get_extractable_block_ids(blocks))
    top = get_top_layer_index(blocks)
    layers = group_by_layer(blocks)
    diags: dict[str, dict[str, Any]] = {}

    for b in blocks:
        bid = str(b["id"])
        if bid not in extractable:
            continue
        l_idx = int(b["layer"])
        slot = int(b["slot"])
        lblks = layers.get(l_idx, [])
        layers_above = max(0, top - l_idx)
        friction = float(b.get("friction", 1.0))

        # Tightness increases when layer has fewer siblings (each bears more weight) & higher load above
        load_factor = (layers_above / 18.0) * (3.0 / max(1, len(lblks))) * friction
        remaining = [x for x in blocks if str(x["id"]) != bid]
        sim = evaluate_tower_stability(remaining, extra_wobble=0.04)

        if not sim["stable"]:
            grip = "Critical"
        elif load_factor > 1.05:
            grip = "Heavy"
        elif load_factor > 0.55:
            grip = "Snug"
        else:
            grip = "Loose"

        diags[bid] = {
            "grip": grip,
            "tightness": round(min(1.0, load_factor), 2),
            "safeAfterPull": sim["stable"],
            "postStability": sim["stabilityScore"],
            "isLastInRow": len(lblks) == 1,
            "isOuterPivot": len(lblks) == 2 and slot == 1,
        }
    return diags
