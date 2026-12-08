"""Static world generation only. Runtime consumes ordinary categorical JSON."""
import argparse
from itertools import product
import json
from pathlib import Path
from random import Random

from petrell.categorical import compile_specification
from petrell.categorical.modules import compose_modules

ROOT = Path(__file__).resolve().parent
NAMES = ("highcourt", "greyhaven", "northfield", "crownford", "westmere",
         "eastwatch", "lowfield", "st_alden", "greenholt", "saltport",
         "southgate", "marshend")
DIRECTIONS = {"east": (1, 0), "southeast": (0, 1), "southwest": (-1, 1),
              "west": (-1, 0), "northwest": (0, -1), "northeast": (1, -1)}
COMMODITIES = ("grain", "timber", "iron", "cloth", "salt", "horses")
SEASONS = ("spring", "summer", "autumn", "winter")
QMAX = 63
PMAX = 8
MMAX = 127
LOT = 2


def numbered(prefix, count):
    return [f"{prefix}_{i:03d}" for i in range(1, count + 1)]


def configuration(preset, *, days=None, seed=None, failed_harvests=None, closed_roads=None, geography=None):
    if preset not in ("miniature", "standard", "large", "stress"):
        raise ValueError("unknown configuration")
    raw = json.loads((ROOT / "configurations" / (preset + ".json")).read_text())
    if days is not None:
        raw["days"] = days
    if seed is not None:
        raw["seed"] = seed
    if failed_harvests is not None:
        raw["failed_harvests"] = list(failed_harvests)
    if closed_roads is not None:
        raw['closed_roads'] = list(closed_roads)
    if geography is not None:
        raw["geography"] = geography
    return raw


def validate_config(c):
    required = ("width", "height", "settlements", "people", "formations",
                "institutions", "factions", "days", "seed")
    if set(c) - (set(required) | {"failed_harvests", "closed_roads", "geography"}) or any(
            type(c.get(k)) is not int for k in required):
        raise ValueError("invalid configuration keys or integer values")
    if c.get("geography", "legacy") not in ("legacy", "shuffled"):
        raise ValueError("unknown geography")
    n = c["width"] * c["height"]
    if not (1 <= c["width"] <= 48 and 1 <= c["height"] <= 48 and
            2 <= n <= 432 and 1 <= c["settlements"] <= n and
            1 <= c["people"] <= 216 and 0 <= c["formations"] <= 144 and
            c["settlements"] + 1 <= c["institutions"] <= 216 and
            1 <= c["factions"] <= 12 and 1 <= c["days"] <= 360):
        raise ValueError("configuration exceeds finite world domains")
    failures = c.get("failed_harvests", [])
    if type(failures) is not list or any(type(x) is not str for x in failures):
        raise ValueError("failed_harvests must be settlement names")


def region_id(q, r):
    return f"r{q:02d}_{r:02d}"


def world_module(c, *, phase=1):
    validate_config(c)
    w, h = c["width"], c["height"]
    coords = [(q, r) for r in range(h) for q in range(w)]
    regions = [region_id(q, r) for q, r in coords]
    n, ns = len(regions), c["settlements"]
    civilian_capacity = 12 if phase >= 6 else PMAX
    settlements = list(NAMES[:ns]) + numbered("borough", max(0, ns - len(NAMES)))
    failures = set(c.get("failed_harvests", []))
    if not failures <= set(settlements):
        raise ValueError("unknown failed-harvest settlement")
    towns = ["town_" + s for s in settlements]
    people = ["alden", "mara", "rowan"][:c["people"]]
    people += numbered("person", c["people"] - len(people))
    formations = numbered("company", c["formations"])
    weekly = numbered("institution", c["institutions"] - ns - 1)
    agents = towns + people + formations + weekly + ["calendar"]
    factions = ["crown", "house_north", "house_east", "house_south"][:c["factions"]]
    factions += numbered("house", c["factions"] - len(factions))
    councils = ["council_" + faction for faction in factions] if phase >= 4 else []
    council_factions = dict(zip(councils, factions))
    weekly += councils
    agents = towns + people + formations + weekly + ["calendar"]
    settlement_region = {s: regions[(c["seed"] + i * n // ns) % n]
                         for i, s in enumerate(settlements)}
    rng = Random(c["seed"])
    if c.get("geography", "legacy") == "shuffled":
        settlement_region = dict(zip(settlements, rng.sample(regions, ns)))
    region_settlement = {v: k for k, v in settlement_region.items()}
    town_settlement = dict(zip(towns, settlements))
    settlement_town = dict(zip(settlements, towns))
    population = {s: 4 + (i + 2) % 5 for i, s in enumerate(settlements)}
    fertility = {s: ("failed" if s in failures else ("normal", "poor", "rich")[i % 3])
                 for i, s in enumerate(settlements)}
    special = {s: COMMODITIES[1 + i % 5] for i, s in enumerate(settlements)}
    roles = {a: role for group, role in (
        (towns, "settlement"), (people, "person"), (formations, "formation"),
        (weekly, "institution"), (["calendar"], "calendar")) for a in group}
    homes = {a: settlements[i % ns] for group in (towns, people, formations, weekly)
             for i, a in enumerate(group)}
    homes["calendar"] = settlements[0]
    phase_of_role = {"settlement": "dawn", "person": "morning", "formation": "afternoon",
             "institution": "evening", "calendar": "midnight"}
    road_at, source, target = {}, {"no_road": regions[0]}, {"no_road": regions[0]}
    for q, r in coords:
        here = region_id(q, r)
        for direction, (dq, dr) in DIRECTIONS.items():
            x, y = q + dq, r + dr
            road = "no_road"
            if 0 <= x < w and 0 <= y < h:
                road = here + "_" + direction
                source[road], target[road] = here, region_id(x, y)
            road_at[here, direction] = road
    roads = list(source)
    closed = c.get('closed_roads', [])
    if type(closed) is not list or any(type(e) is not str or e not in source or e == 'no_road' for e in closed):
        raise ValueError('unknown closed road')
    closed = set(closed)
    terrain = {z: ("field" if z in region_settlement else
                   ("field", "forest", "hill", "marsh")[(i + c["seed"]) % 4])
               for i, z in enumerate(regions)}
    if c.get("geography", "legacy") == "shuffled":
        terrain = {z: "field" if z in region_settlement else
                   rng.choice(("field", "forest", "hill", "marsh")) for z in regions}
    weekdays = [str(i) for i in range(7)]
    schedules = {k: towns + people + formations +
                 (weekly if k == "6" else []) + ["calendar"] for k in weekdays}
    successors = {(k, a): schedule[(i + 1) % len(schedule)]
                  for k, schedule in schedules.items() for i, a in enumerate(schedule)}
    days = [str(i) for i in range(c["days"] + 1)]
    types = {
        "Agent": agents, "Role": list(phase_of_role), "Phase": list(phase_of_role.values()),
        "Region": regions, "Road": roads, "Direction": list(DIRECTIONS),
        "Terrain": ["field", "forest", "hill", "marsh"],
        "Settlement": settlements, "Faction": factions,
        "Commodity": list(COMMODITIES), "Quantity": numbered_values(QMAX),
        "Population": numbered_values(civilian_capacity), "Hunger": numbered_values(3),
        "Allocation": ["farm", "workshop"], "Ration": ["normal", "reduced"],
        "Fertility": ["failed", "poor", "normal", "rich"], "Season": list(SEASONS),
        "Day": days, "Weekday": weekdays,
    }
    fields = {}
    domains = dict(types, Bool=[False, True])

    def add(key, args, returns, fn, *, mutable=False, observe=False):
        fields[key] = {"args": list(args), "returns": returns,
                       "initial": [fn(*xs) for xs in product(*(domains[t] for t in args))],
                       "visibility": "public", "mutable": mutable,
                       "observe": mutable or observe}

    add("role", ("Agent",), "Role", roles.__getitem__, observe=True)
    add("phase_of", ("Agent",), "Phase", lambda a: phase_of_role[roles[a]])
    add("home_settlement", ("Agent",), "Settlement", homes.__getitem__, observe=True)
    add("agent_settlement", ("Agent",), "Settlement",
        lambda a: town_settlement.get(a, settlements[0]))
    add("settlement_agent", ("Settlement",), "Agent", settlement_town.__getitem__, observe=True)
    add("settlement_region", ("Settlement",), "Region", settlement_region.__getitem__, observe=True)
    add("at_settlement", ("Region",), "Bool", lambda z: z in region_settlement)
    add("settlement_at", ("Region",), "Settlement",
        lambda z: region_settlement.get(z, settlements[0]))
    add("terrain", ("Region",), "Terrain", terrain.__getitem__, observe=True)
    add("source", ("Road",), "Region", source.__getitem__)
    add("target", ("Road",), "Region", target.__getitem__)
    add("road_at", ("Region", "Direction"), "Road", lambda z, d: road_at[z, d])
    add("road_open", ("Road",), "Bool", lambda road: road != "no_road" and road not in closed, mutable=True)
    add("location", ("Agent",), "Region",
        lambda a: settlement_region[homes[a]], mutable=True)
    add("allegiance", ("Agent",), "Faction",
        lambda a: council_factions.get(a, factions[settlements.index(homes[a]) % len(factions)]), mutable=True)

    add("day", (), "Day", lambda: "0", mutable=True)
    add("end_day", (), "Day", lambda: days[-1], observe=True)
    add("turn", (), "Agent", lambda: schedules["0"][0], mutable=True)
    add("next_day", ("Day",), "Day", lambda d: str(min(c["days"], int(d) + 1)))
    add("weekday", ("Day",), "Weekday", lambda d: str(int(d) % 7))
    add("season", ("Day",), "Season", lambda d: SEASONS[(int(d) % 360) // 90])
    add("first_agent", ("Weekday",), "Agent", lambda k: schedules[k][0])
    add("next_agent", ("Weekday", "Agent"), "Agent",
        lambda k, a: successors.get((k, a), schedules[k][0]))

    add("stock", ("Agent", "Commodity"), "Quantity",
        lambda a, g: str((8 if g == "grain" else 3 if g == "iron" else 0)
                         if phase >= 3 and roles[a] == "formation" else
                         (12 + 2 * (settlements.index(homes[a]) % 4)
                          if roles[a] == "settlement" else
                          2 if roles[a] == "person" else 0) if g == "grain" else 0),
        mutable=True)
    add("population", ("Settlement",), "Population", lambda s: str(population[s]), mutable=True)
    add("hunger", ("Settlement",), "Hunger", lambda s: "0", mutable=True)
    add("fertility", ("Settlement",), "Fertility", fertility.__getitem__, observe=True)
    add("specialty", ("Settlement",), "Commodity", special.__getitem__, observe=True)
    for key in ("grain_produced", "grain_consumed", "grain_curtailed",
                "craft_produced", "craft_curtailed"):
        add(key, ("Settlement",), "Quantity", lambda s: "0", mutable=True)
    add("last_allocation", ("Settlement",), "Allocation", lambda s: "farm", mutable=True)
    add("last_ration", ("Settlement",), "Ration", lambda s: "normal", mutable=True)
    add("foraged", ("Agent",), "Quantity", lambda a: "0", mutable=True)
    add("forage_yield", ("Region",), "Quantity",
        lambda z: "0" if terrain[z] == "marsh" else "1")

    # Finite total function tables, not runtime arithmetic callbacks.
    add("q_less", ("Quantity", "Quantity"), "Bool", lambda x, y: int(x) < int(y))
    add("q_min", ("Quantity", "Quantity"), "Quantity", lambda x, y: str(min(int(x), int(y))))
    add("q_store", ("Quantity", "Quantity"), "Quantity",
        lambda x, y: str(min(QMAX, int(x) + int(y))))
    add("q_remove", ("Quantity", "Quantity"), "Quantity",
        lambda x, y: str(max(0, int(x) - int(y))))
    add("food_demand", ("Population", "Ration"), "Quantity",
        lambda p, r: str(demand(int(p), r)))
    add("grain_yield", ("Fertility", "Season", "Population", "Allocation"), "Quantity",
        lambda f, s, p, a: str(grain_yield(f, s, int(p), a)))
    add("craft_yield", ("Population", "Allocation"), "Quantity",
        lambda p, a: str((int(p) + 2) // 3 if a == "workshop" else 0))
    add("next_hunger", ("Hunger", "Bool"), "Hunger",
        lambda h, fed: str(max(0, int(h) - 1) if fed else min(3, int(h) + 1)))
    add("population_loss", ("Population",), "Population", lambda p: str(max(0, int(p) - 1)))
    declarations = {"types": types, "fields": fields}
    if phase >= 2:
        # Distances are derived at runtime by the generic native path capability.
        extra = {
            "Money": numbered_values(MMAX),
            "Mission": ["idle", "seeking", "delivering"],
            "RouteDistance": [str(i) for i in range(n)] + ["unreachable"],
        }
        types.update(extra)
        domains.update(extra)
        merchants = {a for i, a in enumerate(people) if i % 2 == 0}
        # Grain dominates transport in the initial economy; later merchants
        # specialize in the other five commodities.
        goods = {a: COMMODITIES[0 if i % 4 == 0 else 1 + (i // 2) % 5]
                 for i, a in enumerate(people)}
        add("merchant", ("Agent",), "Bool", lambda a: a in merchants, observe=True)
        add("trade_good", ("Agent",), "Commodity",
            lambda a: goods.get(a, "grain"), observe=True)
        add("money", ("Agent",), "Money",
            lambda a: str(48 if roles[a] == "settlement" else 16 if a in merchants else
                          8 if phase >= 3 and roles[a] == "formation" else
                          8 if a in councils else 0),
            mutable=True)
        add("cargo", ("Agent",), "Quantity", lambda a: "0", mutable=True)
        add("mission", ("Agent",), "Mission", lambda a: "idle", mutable=True)
        add("market_goal", ("Agent",), "Settlement", homes.__getitem__, mutable=True)
        add("cargo_cost", ("Agent",), "Money", lambda a: "0", mutable=True)
        add("m_less", ("Money", "Money"), "Bool", lambda x, y: int(x) < int(y))
        add("m_add", ("Money", "Money"), "Money",
            lambda x, y: str(min(MMAX, int(x) + int(y))))
        add("m_remove", ("Money", "Money"), "Money",
            lambda x, y: str(max(0, int(x) - int(y))))
        add("m_room", ("Money",), "Money", lambda x: str(MMAX - int(x)))
        add("q_room", ("Quantity",), "Quantity", lambda x: str(QMAX - int(x)))
        add("lot", (), "Quantity", lambda: str(LOT), observe=True)
        add("ask_quote", ("Quantity",), "Money", lambda x: str(ask_quote(int(x))))
        add("bid_quote", ("Quantity",), "Money", lambda x: str(ask_quote(int(x)) - 1))
        add("route_next_rank", ("RouteDistance",), "RouteDistance",
            lambda r: str(int(r) + 1) if r != "unreachable" and int(r) + 1 < n
            else "unreachable")
        declarations["paths"] = {"route_distance": {
            "source": "source", "target": "target", "enabled": "road_open",
            "seed": "settlement_region", "distance": "RouteDistance"}}
    if phase >= 3:
        extra = {
            "Formation": formations,
            "Strength": numbered_values(PMAX),
            "Cohesion": numbered_values(3),
            "Fortification": numbered_values(2),
            "MilitaryOrder": ["garrison", "assault", "withdraw"] + (["recon"] if phase >= 5 else []),
        }
        types.update(extra)
        domains.update(extra)
        add("formation_agent", ("Formation",), "Agent", lambda f: f, observe=True)
        add("strength", ("Agent",), "Strength",
            lambda a: str(2 + (formations.index(a) % 2) if a in formations else 0),
            mutable=True)
        add("cohesion", ("Agent",), "Cohesion",
            lambda a: "3" if a in formations else "0", mutable=True)
        add("military_order", ("Agent",), "MilitaryOrder", lambda a: "garrison",
            mutable=True)
        add("military_goal", ("Agent",), "Settlement", homes.__getitem__, mutable=True)
        add("control", ("Settlement",), "Faction",
            lambda s: factions[settlements.index(s) % len(factions)], mutable=True)
        add("fortification", ("Settlement",), "Fortification", lambda s: "2", mutable=True)
        add("military_consumed", ("Agent",), "Quantity", lambda a: "0", mutable=True)
        add("deserted", ("Agent",), "Strength", lambda a: "0", mutable=True)
        add("ration_need", ("Strength",), "Quantity", lambda n: str((int(n) + 1) // 2))
        add("strength_loss", ("Strength",), "Strength", lambda n: str(max(0, int(n) - 1)))
        add("strength_gain", ("Strength",), "Strength", lambda n: str(min(PMAX, int(n) + 1)))
        add("strength_less", ("Strength", "Strength"), "Bool", lambda x, y: int(x) < int(y))
        add("population_gain", ("Population",), "Population", lambda n: str(min(civilian_capacity, int(n) + 1)))
        add("cohesion_loss", ("Cohesion",), "Cohesion", lambda n: str(max(0, int(n) - 1)))
        add("cohesion_gain", ("Cohesion",), "Cohesion", lambda n: str(min(3, int(n) + 1)))
        add("cohesion_less", ("Cohesion", "Cohesion"), "Bool", lambda x, y: int(x) < int(y))
        add("fort_loss", ("Fortification",), "Fortification", lambda n: str(max(0, int(n) - 1)))
    if phase >= 4:
        extra = {"Grievance": numbered_values(3), "Commission": ["none", "offered", "active"],
                 "Standing": numbered_values(3), "VoteCount": numbered_values(len(factions))}
        types.update(extra)
        domains.update(extra)
        council_of = dict(zip(factions, councils))
        add("council_of", ("Faction",), "Agent", council_of.__getitem__, observe=True)
        add("is_council", ("Agent",), "Bool", lambda a: a in council_factions, observe=True)
        add("recognition", ("Settlement",), "Faction",
            lambda s: factions[settlements.index(s) % len(factions)], mutable=True)
        add("grievance", ("Settlement",), "Grievance", lambda s: "0", mutable=True)
        add("tax_paid", ("Settlement",), "Money", lambda s: "0", mutable=True)
        add("grievance_gain", ("Grievance",), "Grievance", lambda x: str(min(3, int(x) + 1)))
        add("grievance_loss", ("Grievance",), "Grievance", lambda x: str(max(0, int(x) - 1)))
        add("pact", ("Faction", "Faction"), "Bool", lambda f, g: f == g, mutable=True)
        add("peace_offer", ("Faction", "Faction"), "Bool", lambda f, g: False, mutable=True)
        add("council_goal", ("Faction",), "Settlement",
            lambda f: settlements[(factions.index(f) + 1) % ns], mutable=True)
        add("commission", ("Agent",), "Commission", lambda a: "none", mutable=True)
        add("commission_goal", ("Agent",), "Settlement", homes.__getitem__, mutable=True)
        add("service_standing", ("Agent",), "Standing", lambda a: "1", mutable=True)
        add("standing_gain", ("Standing",), "Standing", lambda x: str(min(3, int(x) + 1)))
        add("standing_loss", ("Standing",), "Standing", lambda x: str(max(0, int(x) - 1)))
        add("endorsement", ("Faction",), "Faction", lambda f: f, mutable=True)
        add("votes", ("Faction",), "VoteCount", lambda f: "1", mutable=True)
        add("vote_gain", ("VoteCount",), "VoteCount",
            lambda x: str(min(len(factions), int(x) + 1)))
        add("vote_loss", ("VoteCount",), "VoteCount", lambda x: str(max(0, int(x) - 1)))
        add("majority_count", ("VoteCount",), "Bool", lambda x: 2 * int(x) > len(factions))
        add("crown_vacant", (), "Bool", lambda: True, mutable=True)
        add("sovereign", (), "Faction", lambda: factions[0], mutable=True)
    if phase >= 5:
        extra = {
            "Mandate": ["consolidate", "campaign", "legitimize"],
            "FortReport": ["unknown", "0", "1", "2"],
            "AccessReport": ["unknown", "permitted", "refused"],
            "Epoch": numbered_values(c["days"] // 7),
        }
        types.update(extra)
        domains.update(extra)
        # One bounded last-observed report per agent per channel. Exact
        # defences and market restrictions never appear as public fields.
        fields["fortification"]["visibility"] = "hidden"
        def private(key, returns, fn):
            add(key, ("Agent",), returns, fn, mutable=True)
            fields[key]["visibility"] = "private"
        private("mandate", "Mandate", lambda a: "consolidate")
        private("fort_report", "FortReport", lambda a: "unknown")
        private("fort_report_target", "Settlement", homes.__getitem__)
        private("fort_report_day", "Day", lambda a: "0")
        private("dispatch_sent", "Bool", lambda a: True)
        private("access_report", "AccessReport", lambda a: "unknown")
        private("access_report_target", "Settlement", homes.__getitem__)
        private("access_report_day", "Day", lambda a: "0")
        add("market_restricted", ("Settlement",), "Bool", lambda s: False, mutable=True)
        fields["market_restricted"]["visibility"] = "hidden"
        add("recon_requested", ("Agent",), "Bool", lambda a: False, mutable=True)
        add("recon_goal", ("Agent",), "Settlement", homes.__getitem__, mutable=True)
        add("encode_fort", ("Fortification",), "FortReport", lambda x: x)
        add("fort_gain", ("Fortification",), "Fortification", lambda x: str(min(2, int(x) + 1)))
        add("day_epoch", ("Day",), "Epoch", lambda d: str(int(d) // 7))
        add("previous_epoch", ("Epoch",), "Epoch", lambda e: str(max(0, int(e) - 1)))
        add("epoch_less", ("Epoch", "Epoch"), "Bool", lambda x, y: int(x) < int(y))
        add("weekday_less", ("Weekday", "Weekday"), "Bool", lambda x, y: int(x) < int(y))
    if phase >= 6:
        # A catchment represents a town and its surrounding countryside.
        # Its displaced groups neither produce goods nor disappear on desertion.
        cap = civilian_capacity * len(settlements) + PMAX * len(formations)
        extra = {"Displaced": numbered_values(cap)}
        types.update(extra)
        domains.update(extra)
        positions = dict(zip(regions, coords))
        def distance(z, s):
            x, y = positions[z]
            u, v = positions[settlement_region[s]]
            return max(abs(x-u), abs(y-v), abs(x-u+y-v))
        add("catchment", ("Region",), "Settlement",
            lambda z: min(settlements, key=lambda s: distance(z, s)), observe=True)
        add("displaced", ("Settlement",), "Displaced", lambda s: "0", mutable=True)
        add("displaced_hunger", ("Settlement",), "Hunger", lambda s: "0", mutable=True)
        add("displaced_consumed", ("Settlement",), "Quantity", lambda s: "0", mutable=True)
        add("displaced_deaths", ("Settlement",), "Population", lambda s: "0", mutable=True)
        add("resettled", ("Settlement",), "Population", lambda s: "0", mutable=True)
        add("civilian_deaths", ("Settlement",), "Population", lambda s: "0", mutable=True)
        add("displaced_gain", ("Displaced",), "Displaced", lambda p: str(min(cap, int(p)+1)))
        add("displaced_loss", ("Displaced",), "Displaced", lambda p: str(max(0, int(p)-1)))
        add("displaced_need", ("Displaced",), "Quantity", lambda p: str(min(QMAX, (int(p)+1)//2)))
        add("displaced_feedable", ("Displaced",), "Bool", lambda p: int(p) <= 2*QMAX)
        add("leg_cost", ("Strength", "RouteDistance"), "Quantity",
            lambda p, r: str(QMAX if r == "unreachable" else min(QMAX, ((int(p)+1)//2)*int(r))))
        add("leg_feasible", ("Strength", "RouteDistance"), "Bool",
            lambda p, r: r != "unreachable" and ((int(p)+1)//2)*int(r) <= QMAX)
        add("operation_reserve", ("Strength",), "Quantity",
            lambda p: str(4*((int(p)+1)//2)))
        add("return_reserve", ("Strength",), "Quantity",
            lambda p: str(2*((int(p)+1)//2)))
    return {"name": "world", "declarations": declarations}

def ask_quote(stock):
    # Total price of one two-unit lot; the bid is one coin lower.
    return 8 if stock < 4 else 6 if stock < 8 else 4 if stock < 16 else 2



def numbered_values(maximum):
    return [str(i) for i in range(maximum + 1)]


def demand(population, ration):
    full = (population + 1) // 2
    return full if ration == "normal" else (full + 1) // 2


def grain_yield(fertility, season, population, allocation):
    if not population or fertility == "failed":
        return 0
    base = demand(population, "normal") + 1
    base += {"poor": -1, "normal": 0, "rich": 1}[fertility]
    base += {"spring": 0, "summer": 1, "autumn": 3, "winter": -1}[season]
    return max(0, base - (2 if allocation == "workshop" else 0))


def specification(c, *, modular=True, phase=5):
    if phase not in (1, 2, 3, 4, 5, 6):
        raise ValueError("unsupported Interregnum phase")
    names = json.loads((ROOT / "world.json").read_text())["modules"]
    if phase >= 2:
        names = names + ["commerce"]
    if phase >= 3:
        names = [name + "_military" if name in ("calendar", "economy") else name
                 for name in names] + ["military"]
    if phase >= 4:
        names = [{"economy_military": "economy_political", "military": "military_political"}.get(name, name)
                 for name in names] + ["politics"]
    if phase >= 5:
        names = [{"economy_political": "economy_intentional", "military_political": "military_intentional",
                  "politics": "politics_intentional", "commerce": "commerce_intentional"}.get(name, name)
                 for name in names]
    if phase >= 6:
        names = [{"economy_intentional": "economy_sustainable",
                  "military_intentional": "military_sustainable",
                  "politics_intentional": "politics_sustainable",
                  "commerce_intentional": "commerce_sustainable"}.get(name, name)
                 for name in names]
    parts = [world_module(c, phase=phase)] + [
        json.loads((ROOT / "modules" / (name + ".json")).read_text())
        for name in names]
    raw = {"modules": parts} if modular else compose_modules(parts)
    # Check the emitted declaration before writing it. This imports no native code.
    compile_specification(raw)
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", choices=("miniature", "standard", "large", "stress"),
                        default="standard")
    parser.add_argument("--days", type=int)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--failed-harvest", action="append", default=None)
    parser.add_argument("--closed-road", action="append", default=None)
    parser.add_argument("--phase", choices=(1, 2, 3, 4, 5, 6), type=int, default=5)
    parser.add_argument("--geography", choices=("legacy", "shuffled"), default="legacy")
    parser.add_argument("--monolithic", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        c = configuration(args.size, days=args.days, seed=args.seed,
                          failed_harvests=args.failed_harvest, closed_roads=args.closed_road, geography=args.geography)
        raw = specification(c, modular=not args.monolithic, phase=args.phase)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(raw, separators=(",", ":"), ensure_ascii=True) + "\n")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
