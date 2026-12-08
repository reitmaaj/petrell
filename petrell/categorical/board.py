"""Compile compact axial hex boards to ordinary finite typed tables.

No board-specific semantics enter the execution engine. Coordinates and
names are presentation data; generated relations participate in the same
typed inference as explicitly declared fields.
"""
from copy import deepcopy
from heapq import heappop, heappush
from itertools import product

from .schema import keys, mapping, sequence, require


NEIGHBORS = ((1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1), (1, -1))


def cell_id(q, r):
    return f"h{q:02d}_{r:02d}"


def layout(board):
    keys(board, ("rows", "legend"), ("names", "objectives", "orderable",
                                     "sensor_radius"))
    legend = mapping(board["legend"], "board legend")
    for symbol, entry in legend.items():
        keys(entry, ("ground", "cost", "height"))
        require(type(symbol) is str and len(symbol) == 1 and symbol != ".",
                "invalid terrain symbol")
        require(type(entry["ground"]) is str and type(entry["cost"]) is int
                and 1 <= entry["cost"] <= 100 and type(entry["height"]) is int
                and 0 <= entry["height"] <= 100, "invalid terrain definition")
    rows = sequence(board["rows"], "board rows")
    require(bool(rows) and all(type(r) is str and r for r in rows),
            "board requires nonempty rows")
    cells = {}
    for r, line in enumerate(rows):
        for q, symbol in enumerate(line):
            if symbol == ".":
                continue
            require(symbol in legend, "unknown terrain symbol: " + symbol)
            cells[cell_id(q, r)] = (q, r, symbol, legend[symbol])
    require(bool(cells), "empty board")
    names = mapping(board.get("names", {}), "board names")
    require(all(k in cells and type(n) is str and n for k, n in names.items()),
            "invalid named cell")
    return cells


def graph(cells):
    by_coord = {(q, r): k for k, (q, r, _, _) in cells.items()}
    return {k: tuple(by_coord[(q + dq, r + dr)]
                     for dq, dr in NEIGHBORS if (q + dq, r + dr) in by_coord)
            for k, (q, r, _, _) in cells.items()}


def distances(edges, cells, target, weighted):
    """Reverse Dijkstra: cost of entering the next hex, not leaving it."""
    result = {target: 0}
    queue = [(0, target)]
    while queue:
        cost, here = heappop(queue)
        if cost != result[here]:
            continue
        step = cells[here][3]["cost"] if weighted else 1
        for other in edges[here]:
            new = cost + step
            if other not in result or new < result[other]:
                result[other] = new
                heappush(queue, (new, other))
    return result


def expand_board(raw, max_cells):
    raw = deepcopy(raw)
    board = raw.pop("board")
    cells = layout(board)
    zones = list(cells)
    n = len(zones)
    require(n * n <= max_cells, "board exceeds pair-table cell budget")
    types = mapping(raw["types"], "types")
    require("Zone" not in types and "Distance" not in types and "Height" not in types,
            "board generates Zone, Distance and Height")
    types["Zone"] = zones
    edges = graph(cells)
    weighted = {z: distances(edges, cells, z, True) for z in zones}
    hops = {z: distances(edges, cells, z, False) for z in zones}
    require(all(len(d) == n for d in weighted.values()), "disconnected board")
    maximum = max(max(d.values()) for d in weighted.values())
    require((maximum + 1) ** 2 <= max_cells, "distance comparison exceeds cell budget")
    types["Distance"] = [str(i) for i in range(maximum + 1)]
    types["Height"] = sorted({str(cell[3]["height"]) for cell in cells.values()},
                             key=int)
    require(all(cell[3]["ground"] in types["Ground"] for cell in cells.values()),
            "board ground missing from Ground type")
    objectives = sequence(board.get("objectives", []), "board objectives")
    orderable = sequence(board.get("orderable", objectives), "board orderable")
    require(all(type(z) is str and z in cells for z in objectives + orderable),
            "unknown objective or orderable cell")
    radii = mapping(board.get("sensor_radius", {}), "sensor radius")
    require(set(radii) == set(types["Kind"]) and all(
        type(r) is int and 0 <= r <= n for r in radii.values()),
        "sensor radius requires one nonnegative integer for each Kind")
    require(len(types["Kind"]) * n * n <= max_cells,
            "sensor table exceeds cell budget")
    fields = mapping(raw["fields"], "fields")

    def add(name, args, returns, fn, observe=False):
        require(name not in fields, "board field collision: " + name)
        domains = [types[t] for t in args]
        fields[name] = {"args": args, "returns": returns,
                        "initial": [fn(*xs) for xs in product(*domains)],
                        "visibility": "public", "mutable": False, "observe": observe}

    add("ground", ["Zone"], "Ground", lambda z: cells[z][3]["ground"], True)
    add("height", ["Zone"], "Height", lambda z: str(cells[z][3]["height"]), True)
    add("higher", ["Height", "Height"], "Bool", lambda x, y: int(x) > int(y))
    add("adjacent", ["Zone", "Zone"], "Bool", lambda x, y: y in edges[x])
    add("distance", ["Zone", "Zone"], "Distance", lambda goal, x: str(weighted[goal][x]))
    add("nearer_distance", ["Distance", "Distance"], "Bool", lambda x, y: int(x) < int(y))
    add("objective", ["Zone"], "Bool", lambda z: z in objectives, True)
    add("orderable", ["Zone"], "Bool", lambda z: z in orderable)
    add("sensor_range", ["Kind", "Zone", "Zone"], "Bool",
        lambda k, x, y: hops[x][y] <= radii[k])
    return raw


def render_board(board, observation):
    """Render only known reports, never authoritative hidden state."""
    import json
    cells = layout(board)
    contact, positions, cohesion = {}, {}, {}
    for record in observation.facts:
        key, sep, payload = record.partition("(")
        if not sep or key not in ("report_contact", "report_position", "report_cohesion"):
            continue
        actor, unit, value = json.loads("[" + payload[:-1] + "]")
        if actor != observation.actor:
            continue
        {"report_contact": contact, "report_position": positions,
         "report_cohesion": cohesion}[key][unit] = value
    marks = {}
    known = []
    for unit, place in sorted(positions.items()):
        if place not in cells:
            continue
        current = contact.get(unit, False)
        marker = str(len(known) + 1).zfill(2)
        known.append(f"{marker}: {unit} ({'current' if current else 'last seen'}, "
                     f"{cohesion.get(unit, 'unknown')})")
        marks.setdefault(place, []).append(marker if current else marker + "?")
    lines = []
    for r, row in enumerate(board["rows"]):
        entries = []
        for q, symbol in enumerate(row):
            z = cell_id(q, r)
            if z not in cells:
                entries.append(" " * 13)
                continue
            markers = ",".join(marks.get(z, ()))
            star = "*" if z in board.get("objectives", ()) else " "
            entries.append(f"{q:02d},{r:02d}{symbol}{star}{markers:6s}")
        lines.append(" " * (r * 3) + " ".join(entries))
    lines.extend(["Terrain: " + ", ".join(f"{k}={v['ground']}"
                                          for k, v in board["legend"].items()),
                  "Objectives: " + ", ".join(board.get("objectives", ())),
                  "Named sectors: " + ", ".join(f"{k}={v}"
                                                 for k, v in board.get("names", {}).items()),
                  "Contacts (? = stale): " + "; ".join(known)])
    return "\n".join(lines)
