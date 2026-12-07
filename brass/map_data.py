from collections import deque
import random
from typing import Any, Dict, List, Optional, Set, Tuple

BRASS_COLORS: List[str] = ["RED", "BLUE", "GREEN", "YELLOW"]

# 20 income steps mapped cleanly (-10 .. +20)
def income_pounds(income_level: int) -> int:
    """Return £ collected/paid at end of round for integer income_level (-10..+20)."""
    return max(-10, min(30, income_level))


# Midlands board graph (normalized 0..1000 x 0..760 SVG coordinates)
NODES: Dict[str, Dict[str, Any]] = {
    # External Merchant Ports
    "WARRINGTON": {"name": "Warrington", "kind": "MERCHANT", "x": 165, "y": 78, "merchant_accept": ["COTTON", "MANUF"], "beer_bonus": {"kind": "VP", "val": 4}},
    "NOTTINGHAM": {"name": "Nottingham", "kind": "MERCHANT", "x": 865, "y": 150, "merchant_accept": ["MANUF", "POTTERY"], "beer_bonus": {"kind": "CASH", "val": 5}},
    "SHREWSBURY": {"name": "Shrewsbury", "kind": "MERCHANT", "x": 75, "y": 425, "merchant_accept": ["COTTON", "POTTERY"], "beer_bonus": {"kind": "VP", "val": 4}},
    "OXFORD": {"name": "Oxford", "kind": "MERCHANT", "x": 850, "y": 665, "merchant_accept": ["COTTON", "MANUF"], "beer_bonus": {"kind": "INC", "val": 2}},
    "GLOUCESTER": {"name": "Gloucester", "kind": "MERCHANT", "x": 185, "y": 695, "merchant_accept": ["MANUF", "POTTERY"], "beer_bonus": {"kind": "INC", "val": 2}},

    # Industrial Midlands Cities
    "STOKE": {"name": "Stoke-on-Trent", "kind": "CITY", "x": 270, "y": 130, "slots": [["COTTON", "MANUF"], ["POTTERY", "IRON"], ["MANUF"]]},
    "BURTON": {"name": "Burton-on-Trent", "kind": "CITY", "x": 685, "y": 165, "slots": [["MANUF", "COAL"], ["BREWERY"], ["MANUF"]]},
    "UTTOXETER": {"name": "Uttoxeter", "kind": "CITY", "x": 515, "y": 155, "slots": [["MANUF", "BREWERY"], ["COTTON"]]},
    "STAFFORD": {"name": "Stafford", "kind": "CITY", "x": 315, "y": 245, "slots": [["MANUF", "BREWERY"], ["POTTERY"]]},
    "CANNOCK": {"name": "Cannock", "kind": "CITY", "x": 455, "y": 295, "slots": [["COAL", "MANUF"], ["COAL"]]},
    "COALBROOKDALE": {"name": "Coalbrookdale", "kind": "CITY", "x": 185, "y": 360, "slots": [["IRON", "BREWERY"], ["IRON"], ["COAL"]]},
    "WOLVERHAMPTON": {"name": "Wolverhampton", "kind": "CITY", "x": 320, "y": 395, "slots": [["MANUF"], ["MANUF", "COAL"]]},
    "WALSALL": {"name": "Walsall", "kind": "CITY", "x": 475, "y": 390, "slots": [["IRON", "MANUF"], ["MANUF", "BREWERY"]]},
    "TAMWORTH": {"name": "Tamworth", "kind": "CITY", "x": 655, "y": 300, "slots": [["COTTON", "COAL"], ["COTTON"]]},
    "NUNEATON": {"name": "Nuneaton", "kind": "CITY", "x": 775, "y": 365, "slots": [["MANUF", "BREWERY"], ["COTTON", "COAL"]]},
    "DUDLEY": {"name": "Dudley", "kind": "CITY", "x": 340, "y": 500, "slots": [["COAL"], ["IRON"]]},
    "BIRMINGHAM": {"name": "Birmingham", "kind": "CITY", "x": 535, "y": 490, "slots": [["COTTON", "MANUF"], ["MANUF"], ["IRON"], ["MANUF"]]},
    "COVENTRY": {"name": "Coventry", "kind": "CITY", "x": 745, "y": 515, "slots": [["POTTERY"], ["MANUF", "COAL"], ["IRON", "MANUF"]]},
    "KIDDERMINSTER": {"name": "Kidderminster", "kind": "CITY", "x": 205, "y": 545, "slots": [["COTTON", "COAL"], ["COTTON"]]},
    "WORCESTER": {"name": "Worcester", "kind": "CITY", "x": 275, "y": 635, "slots": [["COTTON"], ["COTTON", "POTTERY"]]},
    "REDDITCH": {"name": "Redditch", "kind": "CITY", "x": 515, "y": 625, "slots": [["MANUF", "COAL"], ["IRON"]]},

    # Country Farm Breweries
    "BREWERY_FARM_N": {"name": "North Farm Brewery", "kind": "FARM", "x": 420, "y": 120, "slots": [["BREWERY"]]},
    "BREWERY_FARM_SW": {"name": "Cannock Farm", "kind": "FARM", "x": 430, "y": 565, "slots": [["BREWERY"]]},
}

# Link definitions: (a, b, canal_ok, rail_ok)
EDGE_SPECS: List[Tuple[str, str, bool, bool]] = [
    ("WARRINGTON", "STOKE", True, True),
    ("STOKE", "BREWERY_FARM_N", True, True),
    ("STOKE", "STAFFORD", True, True),
    ("BREWERY_FARM_N", "UTTOXETER", False, True),
    ("UTTOXETER", "BURTON", True, True),
    ("BURTON", "NOTTINGHAM", True, True),
    ("BURTON", "TAMWORTH", True, True),
    ("STAFFORD", "CANNOCK", True, True),
    ("CANNOCK", "BURTON", False, True),
    ("CANNOCK", "WALSALL", True, True),
    ("CANNOCK", "WOLVERHAMPTON", True, True),
    ("SHREWSBURY", "COALBROOKDALE", True, True),
    ("COALBROOKDALE", "WOLVERHAMPTON", True, True),
    ("COALBROOKDALE", "KIDDERMINSTER", True, True),
    ("WOLVERHAMPTON", "WALSALL", True, True),
    ("WOLVERHAMPTON", "DUDLEY", True, True),
    ("WALSALL", "TAMWORTH", True, True),
    ("WALSALL", "BIRMINGHAM", True, True),
    ("TAMWORTH", "NUNEATON", True, True),
    ("TAMWORTH", "BIRMINGHAM", True, True),
    ("NUNEATON", "NOTTINGHAM", True, True),
    ("NUNEATON", "COVENTRY", True, True),
    ("DUDLEY", "KIDDERMINSTER", True, True),
    ("DUDLEY", "BIRMINGHAM", True, True),
    ("KIDDERMINSTER", "WORCESTER", True, True),
    ("WORCESTER", "GLOUCESTER", True, True),
    ("WORCESTER", "BREWERY_FARM_SW", True, True),
    ("BREWERY_FARM_SW", "REDDITCH", True, True),
    ("BIRMINGHAM", "REDDITCH", True, True),
    ("BIRMINGHAM", "COVENTRY", True, True),
    ("BIRMINGHAM", "OXFORD", True, True),
    ("COVENTRY", "OXFORD", False, True),
    ("REDDITCH", "GLOUCESTER", True, True),
    ("REDDITCH", "OXFORD", False, True),
]


def edge_id(a: str, b: str) -> str:
    return "|".join(sorted((a, b)))


def build_edges() -> Dict[str, Dict[str, Any]]:
    edges: Dict[str, Dict[str, Any]] = {}
    for a, b, canal, rail in EDGE_SPECS:
        eid = edge_id(a, b)
        edges[eid] = {
            "id": eid,
            "a": min(a, b),
            "b": max(a, b),
            "canal": canal,
            "rail": rail,
            "owner": None,
            "era_kind": None,  # "CANAL" | "RAIL"
        }
    return edges


# Player Industry Mat Progression (each level lists cost_cash, coal_req, iron_req, vp, inc_steps, beer_req, cubes_or_barrels, canal_only, rail_only)
INDUSTRY_SPECS: Dict[str, List[Dict[str, Any]]] = {
    "COAL": [
        {"level": 1, "cost": 5, "coal": 0, "iron": 0, "vp": 1, "inc": 4, "cubes": 2, "canal_only": True, "rail_only": False},
        {"level": 2, "cost": 7, "coal": 0, "iron": 0, "vp": 2, "inc": 7, "cubes": 3, "canal_only": False, "rail_only": False},
        {"level": 3, "cost": 8, "coal": 0, "iron": 1, "vp": 3, "inc": 6, "cubes": 4, "canal_only": False, "rail_only": False},
        {"level": 4, "cost": 10, "coal": 0, "iron": 1, "vp": 4, "inc": 5, "cubes": 5, "canal_only": False, "rail_only": True},
    ],
    "IRON": [
        {"level": 1, "cost": 5, "coal": 1, "iron": 0, "vp": 3, "inc": 3, "cubes": 4, "canal_only": True, "rail_only": False},
        {"level": 2, "cost": 7, "coal": 1, "iron": 0, "vp": 5, "inc": 3, "cubes": 4, "canal_only": False, "rail_only": False},
        {"level": 3, "cost": 9, "coal": 1, "iron": 0, "vp": 7, "inc": 2, "cubes": 5, "canal_only": False, "rail_only": False},
        {"level": 4, "cost": 12, "coal": 1, "iron": 0, "vp": 9, "inc": 1, "cubes": 6, "canal_only": False, "rail_only": True},
    ],
    "BREWERY": [
        {"level": 1, "cost": 5, "coal": 0, "iron": 1, "vp": 4, "inc": 4, "barrels": 1, "canal_only": True, "rail_only": False},
        {"level": 2, "cost": 7, "coal": 0, "iron": 1, "vp": 5, "inc": 5, "barrels": 2, "canal_only": False, "rail_only": False},
        {"level": 3, "cost": 9, "coal": 0, "iron": 1, "vp": 7, "inc": 5, "barrels": 2, "canal_only": False, "rail_only": False},
        {"level": 4, "cost": 9, "coal": 0, "iron": 1, "vp": 10, "inc": 5, "barrels": 2, "canal_only": False, "rail_only": True},
    ],
    "COTTON": [
        {"level": 1, "cost": 12, "coal": 0, "iron": 0, "vp": 5, "inc": 5, "beer_sell": 1, "canal_only": True, "rail_only": False},
        {"level": 2, "cost": 14, "coal": 1, "iron": 0, "vp": 5, "inc": 4, "beer_sell": 1, "canal_only": False, "rail_only": False},
        {"level": 3, "cost": 16, "coal": 1, "iron": 1, "vp": 9, "inc": 3, "beer_sell": 1, "canal_only": False, "rail_only": False},
        {"level": 4, "cost": 18, "coal": 1, "iron": 1, "vp": 12, "inc": 2, "beer_sell": 1, "canal_only": False, "rail_only": True},
    ],
    "MANUF": [
        {"level": 1, "cost": 8, "coal": 1, "iron": 0, "vp": 3, "inc": 5, "beer_sell": 1, "canal_only": True, "rail_only": False},
        {"level": 2, "cost": 10, "coal": 0, "iron": 1, "vp": 5, "inc": 4, "beer_sell": 1, "canal_only": False, "rail_only": False},
        {"level": 3, "cost": 12, "coal": 1, "iron": 0, "vp": 7, "inc": 3, "beer_sell": 1, "canal_only": False, "rail_only": False},
        {"level": 4, "cost": 16, "coal": 1, "iron": 1, "vp": 11, "inc": 1, "beer_sell": 2, "canal_only": False, "rail_only": True},
    ],
    "POTTERY": [
        {"level": 1, "cost": 17, "coal": 0, "iron": 1, "vp": 10, "inc": 5, "beer_sell": 1, "canal_only": False, "rail_only": False},
        {"level": 2, "cost": 0, "coal": 1, "iron": 0, "vp": 1, "inc": 1, "beer_sell": 1, "canal_only": False, "rail_only": False},
        {"level": 3, "cost": 22, "coal": 2, "iron": 0, "vp": 11, "inc": 5, "beer_sell": 2, "canal_only": False, "rail_only": False},
        {"level": 4, "cost": 24, "coal": 2, "iron": 0, "vp": 20, "inc": 5, "beer_sell": 2, "canal_only": False, "rail_only": True},
    ],
}


def build_deck(n_players: int) -> List[Dict[str, Any]]:
    """Build Brass Birmingham Location & Industry card deck sized smoothly for 2-4 players."""
    deck: List[Dict[str, Any]] = []
    # Location cards for every industrial city
    loc_cities = [
        ("BIRMINGHAM", 3), ("COVENTRY", 3), ("STOKE", 3), ("WOLVERHAMPTON", 2),
        ("WALSALL", 2), ("BURTON", 2), ("COALBROOKDALE", 3), ("DUDLEY", 2),
        ("KIDDERMINSTER", 2), ("WORCESTER", 2), ("REDDITCH", 2), ("STAFFORD", 2),
        ("CANNOCK", 2), ("TAMWORTH", 2), ("NUNEATON", 2), ("UTTOXETER", 1),
    ]
    for cid, copies in loc_cities:
        for _ in range(copies):
            deck.append({"kind": "LOCATION", "city": cid, "label": NODES[cid]["name"]})

    # Industry cards
    ind_specs = [
        ("COTTON", "Cotton Mill", 6),
        ("MANUF", "Manufactures", 7),
        ("COAL", "Coal Mine", 4),
        ("IRON", "Iron Works", 4),
        ("BREWERY", "Brewery", 5),
        ("POTTERY", "Pottery", 3),
    ]
    for ikind, ilabel, copies in ind_specs:
        for _ in range(copies):
            deck.append({"kind": "INDUSTRY", "industry": ikind, "label": ilabel})

    random.shuffle(deck)
    # Trim proportionally for brisk 2P/3P/4P era length (8 cards/player -> 8 rounds Canal / 8 rounds Rail)
    target_size = 8 * n_players * (6 if n_players == 2 else 7)
    return deck[: min(len(deck), target_size)]


def player_network_nodes(state: Dict[str, Any], color: str) -> Set[str]:
    """Nodes considered in player's network (cities with their tile OR adjacent to their links)."""
    net: Set[str] = set()
    for cid, cstate in state["cities"].items():
        for slot in cstate["slots"]:
            if slot.get("tile") and slot["tile"]["owner"] == color:
                net.add(cid)
    for edge in state["edges"].values():
        if edge.get("owner") == color:
            net.add(edge["a"])
            net.add(edge["b"])
    return net


def connected_component(state: Dict[str, Any], start_node: str) -> Set[str]:
    """All nodes reachable from start_node over ANY built Canal/Rail links."""
    adj: Dict[str, List[str]] = {}
    for edge in state["edges"].values():
        if edge.get("owner") is not None:
            adj.setdefault(edge["a"], []).append(edge["b"])
            adj.setdefault(edge["b"], []).append(edge["a"])
    seen: Set[str] = {start_node}
    q: deque[str] = deque([start_node])
    while q:
        cur = q.popleft()
        for nb in adj.get(cur, []):
            if nb not in seen:
                seen.add(nb)
                q.append(nb)
    return seen


def coal_market_price(coal_count: int) -> int:
    """Market has up to 14 coal cubes (2 per £1..£7, plus £8 when empty)."""
    if coal_count <= 0:
        return 8
    filled_tier = (14 - coal_count) // 2 + 1
    return min(8, max(1, filled_tier))


def iron_market_price(iron_count: int) -> int:
    """Market has up to 10 iron cubes (2 per £1..£5, plus £6 when empty)."""
    if iron_count <= 0:
        return 6
    filled_tier = (10 - iron_count) // 2 + 1
    return min(6, max(1, filled_tier))


def link_vp_stars(state: Dict[str, Any], node_id: str) -> int:
    node = NODES[node_id]
    if node["kind"] == "MERCHANT":
        return 2
    stars = 0
    cstate = state["cities"].get(node_id)
    if cstate:
        for sl in cstate["slots"]:
            t = sl.get("tile")
            if t and t.get("flipped"):
                stars += 1 if t["industry"] != "POTTERY" else 2
    return stars
