import random
from typing import Any, Dict, List, Optional, Tuple

from .board_data import KNOWN_WORDS, evaluate_move


def _build_word_placements(
    word: str,
    rack: List[str],
    fixed_idx: Optional[int],
    board_letter: Optional[str],
    start_r: int,
    start_c: int,
    dr: int,
    dc: int,
    grid: List[List[Any]],
) -> Optional[List[Dict[str, Any]]]:
    """Try mapping word along (start_r, start_c) -> (dr, dc) using rack tiles & existing grid tiles."""
    end_r = start_r + dr * (len(word) - 1)
    end_c = start_c + dc * (len(word) - 1)
    if not (0 <= start_r < 15 and 0 <= start_c < 15 and 0 <= end_r < 15 and 0 <= end_c < 15):
        return None
    # Reject if immediately flanked before start or after end on the board
    br, bc = start_r - dr, start_c - dc
    ar, ac = end_r + dr, end_c + dc
    if 0 <= br < 15 and 0 <= bc < 15 and grid[br][bc] is not None:
        return None
    if 0 <= ar < 15 and 0 <= ac < 15 and grid[ar][ac] is not None:
        return None

    avail_indices = list(range(len(rack)))
    placements: List[Dict[str, Any]] = []

    for i, ch in enumerate(word):
        rr = start_r + dr * i
        cc = start_c + dc * i
        existing = grid[rr][cc]
        if existing is not None:
            if existing["letter"] != ch:
                return None
            continue
        if fixed_idx is not None and i == fixed_idx:
            if ch != board_letter:
                return None
            continue

        # Find exact tile in rack or wildcard '?'
        picked = next((idx for idx in avail_indices if rack[idx] == ch), None)
        if picked is None:
            picked = next((idx for idx in avail_indices if rack[idx] == "?"), None)
        if picked is None:
            return None
        avail_indices.remove(picked)
        placements.append({
            "r": rr,
            "c": cc,
            "rack_idx": picked,
            "tile": rack[picked],
            "as_letter": ch if rack[picked] == "?" else None,
        })

    if not placements:
        return None
    return placements


def get_bot_action(
    board_state: Dict[str, Any],
    bot_color: str,
    difficulty: str = "medium",
) -> Optional[Tuple[str, Dict[str, Any]]]:
    if board_state.get("phase") == "finished":
        return None
    rack: List[str] = board_state["racks"].get(bot_color, [])
    grid = board_state["grid"]
    if not rack:
        return ("pass", {})

    # Pre-filter candidate words constructible using rack (+ up to 1 board anchor letter)
    rack_set = set(rack)
    has_blank = "?" in rack_set
    candidates: List[Tuple[int, List[Dict[str, Any]]]] = []

    is_empty = all(grid[r][c] is None for r in range(15) for c in range(15))
    if is_empty:
        for w in KNOWN_WORDS:
            if len(w) > len(rack) or len(w) < 2:
                continue
            for shift in range(len(w)):
                pl = _build_word_placements(w, rack, None, None, 7, 7 - shift, 0, 1, grid)
                if pl:
                    ok, _, pts, _ = evaluate_move(grid, pl)
                    if ok:
                        candidates.append((pts, pl))
                        break
    else:
        anchors: List[Tuple[int, int, str]] = [
            (r, c, grid[r][c]["letter"])
            for r in range(15)
            for c in range(15)
            if grid[r][c] is not None
        ]
        random.shuffle(anchors)
        anchors = anchors[:22]

        # Collect compact candidate words filtered quickly by rack letters
        anchor_letters = {a[2] for a in anchors}
        filtered_words = [
            w for w in KNOWN_WORDS
            if 2 <= len(w) <= 7 and (has_blank or sum(1 for ch in w if ch not in rack_set) <= 1) and any(ch in anchor_letters for ch in w)
        ]
        random.shuffle(filtered_words)
        filtered_words = filtered_words[:380]

        for ar, ac, anch_ch in anchors:
            for w in filtered_words:
                if anch_ch not in w:
                    continue
                for idx, ch in enumerate(w):
                    if ch != anch_ch:
                        continue
                    for dr, dc in ((0, 1), (1, 0)):
                        sr = ar - dr * idx
                        sc = ac - dc * idx
                        pl = _build_word_placements(w, rack, idx, anch_ch, sr, sc, dr, dc, grid)
                        if pl:
                            ok, _, pts, words = evaluate_move(grid, pl)
                            if ok and all(wd in KNOWN_WORDS for wd in words):
                                candidates.append((pts, pl))
                                break

    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        if difficulty == "easy":
            pick_idx = min(len(candidates) - 1, random.randint(max(0, len(candidates) // 2), len(candidates) - 1))
            chosen = candidates[pick_idx][1]
        elif difficulty == "medium":
            top_slice = candidates[: max(1, min(4, len(candidates)))]
            chosen = random.choice(top_slice)[1]
        else:
            chosen = candidates[0][1]
        clean_pl = [
            {k: p[k] for k in ("r", "c", "rack_idx", "as_letter") if p.get(k) is not None}
            for p in chosen
        ]
        return ("play", {"placements": clean_pl})

    # Swap high/awkward tiles if bag has tiles left
    bag_len = len(board_state.get("bag", []))
    if bag_len >= 2:
        swap_count = min(bag_len, max(1, len(rack) // 2))
        return ("swap", {"rack_indices": list(range(swap_count))})
    return ("pass", {})
