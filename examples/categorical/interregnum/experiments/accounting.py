"""Independent integer accounting oracle shared by experiments and regression tests.

Reads committed snapshots only; never invokes rule evaluation or changes state.
Assertions are intentionally enabled by the experiment runner.
"""
from collections import Counter
from itertools import product


class World:
    def __init__(self, spec):
        self.spec = spec
        self.fields = {f.name: (i, f) for i, f in enumerate(spec.fields)}
        self.indices = {t: {v: i for i, v in enumerate(values)}
                        for t, values in spec.types.items()}

    def get(self, state, name, *args):
        i, field = self.fields[name]
        index = 0
        for typ, value in zip(field.args, args):
            index = index * self.spec.size(typ) + self.indices[typ][value]
        return self.spec.decode(field.returns, state.values[i][index])

    def stock(self, state):
        return {(a, g): int(self.get(state, "stock", a, g))
                for a, g in product(self.spec.types["Agent"], self.spec.types["Commodity"])}

    def audit(self, event):
        before, after = event.before, event.after
        a, command = event.command.actor, event.command.name
        get = self.get
        expected = self.stock(before)
        old_pop = {s: int(get(before, "population", s))
                   for s in self.spec.types["Settlement"]}
        old_hunger = {s: int(get(before, "hunger", s))
                      for s in self.spec.types["Settlement"]}
        if command == "settle_day":
            s = get(before, "agent_settlement", a)
            args = dict(event.command.arguments)
            p, hunger = old_pop[s], old_hunger[s]
            season = get(before, "season", get(before, "day"))
            fertility = get(before, "fertility", s)
            full = (p + 1) // 2
            want = full if args["ration"] == "normal" else (full + 1) // 2
            if p == 0 or fertility == "failed":
                possible = 0
            else:
                possible = full + 1 + {"poor": -1, "normal": 0, "rich": 1}[fertility]
                possible += {"spring": 0, "summer": 1, "autumn": 3, "winter": -1}[season]
                possible = max(0, possible - (2 if args["allocation"] == "workshop" else 0))
            produced = min(possible, 63 - expected[a, "grain"])
            expected[a, "grain"] += produced
            eaten = min(want, expected[a, "grain"])
            expected[a, "grain"] -= eaten
            g = get(before, "specialty", s)
            craft = (p + 2) // 3 if args["allocation"] == "workshop" else 0
            actual_craft = min(craft, 63 - expected[a, g])
            expected[a, g] += actual_craft
            assert int(get(after, "grain_produced", s)) == produced
            assert int(get(after, "grain_consumed", s)) == eaten
            assert int(get(after, "grain_curtailed", s)) == possible - produced
            assert int(get(after, "craft_produced", s)) == actual_craft
            assert int(get(after, "craft_curtailed", s)) == craft - actual_craft
            fed = eaten == full
            old_hunger[s] = max(0, hunger - 1) if fed else min(3, hunger + 1)
            if not fed and hunger == 3:
                old_pop[s] = max(0, p - 1)
        elif command == "forage":
            z = get(before, "location", a)
            assert get(before, "terrain", z) != "marsh"
            assert expected[a, "grain"] < 63
            expected[a, "grain"] += 1
            assert get(after, "foraged", a) == "1"
        elif command == "donate_grain":
            z = get(before, "location", a)
            s = next(s for s in self.spec.types["Settlement"]
                     if get(before, "settlement_region", s) == z)
            recipient = get(before, "settlement_agent", s)
            assert expected[a, "grain"] > 0 and expected[recipient, "grain"] < 63
            expected[a, "grain"] -= 1
            expected[recipient, "grain"] += 1
        else:
            assert command in ("travel", "rest", "advance_day"), command
        assert self.stock(after) == expected, command
        for s in old_pop:
            assert int(get(after, "population", s)) == old_pop[s]
            assert int(get(after, "hunger", s)) == old_hunger[s]


class Accounting(World):
    def total(self, state):
        get = self.get
        goods = self.spec.types["Commodity"]
        totals = Counter()
        for (a, g), quantity in self.stock(state).items():
            totals[g] += quantity
        for a in self.spec.types["Agent"]:
            totals[get(state, "trade_good", a)] += int(get(state, "cargo", a))
        return {g: totals[g] for g in goods}

    def money(self, state):
        return {a: int(self.get(state, "money", a)) for a in self.spec.types["Agent"]}

    def audit_commerce(self, event):
        before, after = event.before, event.after
        a, action = event.command.actor, event.command.name
        get = self.get
        stocks = self.stock(before)
        coins = self.money(before)
        cargo = {x: int(get(before, "cargo", x)) for x in self.spec.types["Agent"]}
        g = get(before, "trade_good", a)
        expected = self.total(before)
        if action in ("settle_day", "forage", "donate_grain", "travel", "rest", "advance_day"):
            self.audit(event)
            if action == "settle_day":
                s = get(before, "agent_settlement", a)
                expected["grain"] += int(get(after, "grain_produced", s)) - int(get(after, "grain_consumed", s))
                expected[get(before, "specialty", s)] += int(get(after, "craft_produced", s))
            elif action == "forage":
                expected["grain"] += int(get(after, "foraged", a))
        elif action in ("purchase_cargo", "sell_cargo"):
            z = get(before, "location", a)
            s = next(s for s in self.spec.types["Settlement"]
                     if get(before, "settlement_region", s) == z)
            town = get(before, "settlement_agent", s)
            stock = stocks[town, g]
            ask = 8 if stock < 4 else 6 if stock < 8 else 4 if stock < 16 else 2
            if action == "purchase_cargo":
                assert cargo[a] == 0 and stock >= 2
                stocks[town, g] -= 2
                coins[town] += ask
                coins[a] -= ask
                cargo[a] = 2
                assert int(get(after, "cargo_cost", a)) == ask
            else:
                assert cargo[a] == 2 and stock <= 61
                stocks[town, g] += 2
                coins[town] -= ask - 1
                coins[a] += ask - 1
                cargo[a] = 0
                assert get(after, "cargo_cost", a) == "0"
            assert self.stock(after) == stocks
        else:
            assert action in ("seek_supply", "follow_route", "redirect_cargo",
                              "abandon_supply", "open_road", "close_road"), action
            assert self.stock(after) == stocks
        assert self.total(after) == expected
        assert self.money(after) == coins
        assert all(0 <= v <= 127 for v in coins.values())
        assert {x: int(get(after, "cargo", x)) for x in cargo} == cargo


MILITARY = {
    "camp", "recruit", "demobilize", "buy_provisions", "requisition",
    "buy_equipment", "receive_stipend", "pay_wages", "order_assault",
    "order_withdraw", "order_garrison", "march_company", "attack_company",
    "besiege", "occupy", "secure_road",
}
A, B = "company_001", "company_002"
HIGH, GREY = "highcourt", "greyhaven"


def set_field(raw, name, args, value):
    """Test fixture alteration, before compiling a new world."""
    field = raw["fields"][name]
    index = 0
    for typ, arg in zip(field["args"], args):
        domain = raw["types"][typ]
        index = index * len(domain) + domain.index(arg)
    field["initial"][index] = value


class MilitaryAccounting(Accounting):
    def displaced_counts(self, state):
        if "displaced" not in self.fields:
            return {}
        return {s: int(self.get(state, "displaced", s)) for s in self.spec.types["Settlement"]}

    def population_total(self, state):
        return sum(self.displaced_counts(state).values()) + sum(int(self.get(state, "population", s))
                   for s in self.spec.types["Settlement"]) + sum(
                       int(self.get(state, "strength", a))
                       for a in self.spec.types["Agent"])

    def besieged(self, state, settlement):
        get = self.get
        return any(int(get(state, "strength", a)) > 0 and
                   get(state, "location", a) == get(state, "settlement_region", settlement) and
                   get(state, "allegiance", a) != get(state, "control", settlement) and
                   get(state, "military_order", a) == "assault"
                   for a in self.spec.types["Formation"])

    def audit_day(self, event):
        before, after = event.before, event.after
        get = self.get
        a, action = event.command.actor, event.command.name
        stocks = self.stock(before)
        coins = self.money(before)
        expected = self.total(before)
        population = self.population_total(before)
        displaced = self.displaced_counts(before)
        strength = {x: int(get(before, "strength", x)) for x in self.spec.types["Agent"]}
        civilians = {s: int(get(before, "population", s)) for s in self.spec.types["Settlement"]}
        if action == "settle_day":
            s = get(before, "agent_settlement", a)
            args = dict(event.command.arguments)
            p, h = civilians[s], int(get(before, "hunger", s))
            season = get(before, "season", get(before, "day"))
            fertility = get(before, "fertility", s)
            full = (p + 1) // 2
            want = full if args["ration"] == "normal" else (full + 1) // 2
            workshop = args["allocation"] == "workshop"
            possible = 0 if not p or fertility == "failed" else max(0, full + 1 +
                {"poor": -1, "normal": 0, "rich": 1}[fertility] +
                {"spring": 0, "summer": 1, "autumn": 3, "winter": -1}[season] -
                (2 if workshop else 0))
            craft = (p + 2) // 3 if workshop else 0
            if self.besieged(before, s):
                possible, craft = max(0, possible - 2), max(0, craft - 1)
            produced = min(possible, 63 - stocks[a, "grain"])
            stocks[a, "grain"] += produced
            eaten = min(want, stocks[a, "grain"])
            stocks[a, "grain"] -= eaten
            g = get(before, "specialty", s)
            crafted = min(craft, 63 - stocks[a, g])
            stocks[a, g] += crafted
            assert int(get(after, "grain_produced", s)) == produced
            assert int(get(after, "grain_consumed", s)) == eaten
            assert int(get(after, "grain_curtailed", s)) == possible - produced
            assert int(get(after, "craft_produced", s)) == crafted
            assert int(get(after, "craft_curtailed", s)) == craft - crafted
            expected["grain"] += produced - eaten
            expected[g] += crafted
            fed = eaten == full
            assert int(get(after, "hunger", s)) == (max(0, h - 1) if fed else min(3, h + 1))
            if not fed and h == 3 and p:
                civilians[s] -= 1
                population -= 1
        elif action in MILITARY:
            assert get(before, "role", a) == "formation"
            args = dict(event.command.arguments)
            s = get(before, "settlement_at", get(before, "location", a))
            town = get(before, "settlement_agent", s)
            if action in ("buy_provisions", "requisition"):
                stocks[town, "grain"] -= 6
                stocks[a, "grain"] += 6
                if action == "buy_provisions":
                    coins[a] -= 3
                    coins[town] += 3
            if action == "buy_equipment":
                stocks[town, "iron"] -= 2
                stocks[a, "iron"] += 2
                coins[a] -= 2
                coins[town] += 2
            if action == "receive_stipend":
                coins[town] -= 4
                coins[a] += 4
            if action == "pay_wages":
                household = get(before, "settlement_agent", get(before, "home_settlement", a))
                coins[a] -= 1
                coins[household] += 1
            if action == "recruit":
                strength[a] += 1
                civilians[s] -= 1
            if action == "demobilize":
                strength[a] -= 1
                civilians[s] += 1
            if action == "attack_company":
                b = get(before, "formation_agent", args["f"])
                expenditure = 1 + min(1, stocks[b, "iron"])
                stocks[a, "iron"] -= 1
                stocks[b, "iron"] -= expenditure - 1
                expected["iron"] -= expenditure
                loser = b if event.outcome.startswith("won_") else a
                strength[loser] -= 1
                population -= 1
            if action == "besiege":
                stocks[a, "iron"] -= 1
                expected["iron"] -= 1
                assert int(get(after, "fortification", s)) == int(get(before, "fortification", s)) - 1
            if action == "occupy":
                assert get(after, "control", s) == get(before, "allegiance", a)
                assert get(after, "allegiance", town) == get(before, "allegiance", town)
            if action == "march_company":
                goal = get(before, "military_goal", a)
                old = get(before, "location", a)
                road = get(before, "road_at", old, args["d"])
                assert get(before, "road_open", road)
                assert get(after, "location", a) == get(before, "target", road)
            need = (int(get(before, "strength", a)) + 1) // 2
            eaten = min(need, stocks[a, "grain"])
            deserted = int(need > eaten and get(before, "cohesion", a) == "0")
            assert int(get(after, "military_consumed", a)) == eaten
            assert int(get(after, "deserted", a)) == deserted
            stocks[a, "grain"] -= eaten
            expected["grain"] -= eaten
            strength[a] -= deserted
            if displaced:
                catchment = get(before, "catchment", get(after, "location", a))
                displaced[catchment] += deserted
            else:
                population -= deserted
        else:
            self.audit_commerce(event)
            assert self.population_total(after) == population
            assert self.displaced_counts(after) == displaced
            assert all(int(get(after, "strength", x)) == n for x, n in strength.items())
            return
        assert self.stock(after) == stocks, action
        assert self.money(after) == coins, action
        assert self.total(after) == expected, action
        assert self.population_total(after) == population, action
        assert self.displaced_counts(after) == displaced, action
        assert all(int(get(after, "strength", x)) == n for x, n in strength.items()), action
        assert all(int(get(after, "population", s)) == n for s, n in civilians.items()), action
        assert all(0 <= n <= 63 for n in stocks.values())
        assert all(0 <= n <= 127 for n in coins.values())


CROWN, NORTH, EAST = "council_crown", "council_house_north", "council_house_east"
TOWN = {"highcourt": "town_highcourt", "greyhaven": "town_greyhaven"}
TOWN_ACTIONS = {"settle_day", "recognize_controller", "reclaim_self_rule",
                "restrict_market", "reopen_market", "repair_defences"}
COUNCIL_ACTIONS = {
    "offer_peace", "accept_peace", "break_peace", "retract_peace", "endorse_claim",
    "seat_sovereign", "vacate_crown", "grant_relief", "subsidize_company",
    "offer_commission", "cancel_commission", "set_council_goal",
    "remit_royal_due", "royal_subsidy", "adopt_mandate", "request_recon", "cancel_recon",
}


class PoliticalAccounting(MilitaryAccounting):
    def besieged(self, state, settlement):
        get = self.get
        return any(int(get(state, "strength", a)) > 0 and
                   get(state, "location", a) == get(state, "settlement_region", settlement) and
                   not get(state, "pact", get(state, "allegiance", a),
                           get(state, "control", settlement)) and
                   get(state, "military_order", a) == "assault"
                   for a in self.spec.types["Formation"])

    def audit_politics(self, event):
        before, after = event.before, event.after
        get = self.get
        a, action = event.command.actor, event.command.name
        args = dict(event.command.arguments)
        stocks, coins = self.stock(before), self.money(before)
        expected = self.total(before)
        people = self.population_total(before)
        displaced = self.displaced_counts(before)
        strength = {x: int(get(before, "strength", x)) for x in self.spec.types["Agent"]}
        civilians = {s: int(get(before, "population", s)) for s in self.spec.types["Settlement"]}
        side = get(before, "allegiance", a)

        def transfer(source, target, amount):
            assert source != target
            assert coins[source] >= amount and coins[target] + amount <= 127
            coins[source] -= amount
            coins[target] += amount

        if action in TOWN_ACTIONS:
            s = get(before, "agent_settlement", a)
            p, h = civilians[s], int(get(before, "hunger", s))
            full = (p + 1) // 2
            want = full if args["ration"] == "normal" else (full + 1) // 2
            fertility = get(before, "fertility", s)
            season = get(before, "season", get(before, "day"))
            workshop = args["allocation"] == "workshop"
            possible = 0 if not p or fertility == "failed" else max(0, full + 1 +
                {"poor": -1, "normal": 0, "rich": 1}[fertility] +
                {"spring": 0, "summer": 1, "autumn": 3, "winter": -1}[season] -
                (2 if workshop else 0))
            craft = (p + 2) // 3 if workshop else 0
            siege = self.besieged(before, s)
            if siege:
                possible, craft = max(0, possible - 2), max(0, craft - 1)
            produced = min(possible, 63 - stocks[a, "grain"])
            stocks[a, "grain"] += produced
            eaten = min(want, stocks[a, "grain"])
            stocks[a, "grain"] -= eaten
            g = get(before, "specialty", s)
            crafted = min(craft, 63 - stocks[a, g])
            stocks[a, g] += crafted
            assert int(get(after, "grain_produced", s)) == produced
            assert int(get(after, "grain_consumed", s)) == eaten
            assert int(get(after, "grain_curtailed", s)) == possible - produced
            assert int(get(after, "craft_produced", s)) == crafted
            assert int(get(after, "craft_curtailed", s)) == craft - crafted
            expected["grain"] += produced - eaten
            expected[g] += crafted
            fed = eaten == full
            new_hunger = max(0, h - 1) if fed else min(3, h + 1)
            assert int(get(after, "hunger", s)) == new_hunger
            if not fed and h == 3 and p:
                civilians[s] -= 1
                people -= 1
            if displaced:
                deaths = int(not fed and h == 3 and p > 0)
                assert int(get(after, "civilian_deaths", s)) == deaths
                count = displaced[s]
                need = (count + 1) // 2
                consumed = min(need, stocks[a, "grain"])
                stocks[a, "grain"] -= consumed
                expected["grain"] -= consumed
                fed_displaced = consumed == need
                old_hunger = int(get(before, "displaced_hunger", s))
                dead = int(count > 0 and not fed_displaced and old_hunger == 3)
                resettled = int(count > 0 and fed_displaced and new_hunger == 0 and
                                civilians[s] < self.spec.size("Population") - 1 and not siege and stocks[a, "grain"] >= 2)
                displaced[s] -= dead + resettled
                civilians[s] += resettled
                people -= dead
                new = (max(0, old_hunger-1) if fed_displaced else min(3, old_hunger+1))
                if not displaced[s]:
                    new = 0
                assert int(get(after, "displaced_consumed", s)) == consumed
                assert int(get(after, "displaced_deaths", s)) == dead
                assert int(get(after, "resettled", s)) == resettled
                assert int(get(after, "displaced_hunger", s)) == new
            controller = get(before, "control", s)
            recipient = get(before, "council_of", controller)
            grievance = int(get(before, "grievance", s))
            weekly = int(get(before, "day")) % 7 == 6
            taxed = (action in {"settle_day", "restrict_market", "reopen_market",
                                "repair_defences"} and weekly and
                     get(before, "recognition", s) == controller and grievance != 3 and
                     not siege and coins[a] >= 10 and coins[recipient] <= 125 and p > 0)
            amount = 2 if taxed else 0
            assert int(get(after, "tax_paid", s)) == amount
            if amount:
                transfer(a, recipient, amount)
            expected_grievance = min(3, grievance + 1) if siege or new_hunger else (
                max(0, grievance - 1) if weekly else grievance)
            assert int(get(after, "grievance", s)) == expected_grievance
            if action == "repair_defences":
                stocks[a, "timber"] -= 2
                expected["timber"] -= 2
                assert int(get(after, "fortification", s)) == int(get(before, "fortification", s)) + 1
        elif action in COUNCIL_ACTIONS:
            assert get(before, "is_council", a)
            if action == "grant_relief":
                transfer(a, get(before, "settlement_agent", args["s"]), 4)
            if action == "subsidize_company":
                transfer(a, get(before, "formation_agent", args["f"]), 4)
            if action == "remit_royal_due":
                transfer(a, get(before, "council_of", get(before, "sovereign")), 2)
            if action == "royal_subsidy":
                transfer(a, get(before, "council_of", args["g"]), 4)
        elif action in {"accept_commission", "fulfil_commission", "default_commission",
                        "release_commission", "stand_down", "reconstitute_company",
                        "scout_defences", "accept_recon", "send_dispatch", "abandon_recon",
                        "release_to_catchment"} or (
                action == "besiege" and event.outcome == "defences_already_open") or (
                action == "occupy" and event.outcome == "occupation_blocked"):
            if action == "accept_commission":
                transfer(get(before, "council_of", side), a, 6)
            if action == "reconstitute_company":
                s = get(before, "home_settlement", a)
                stocks[get(before, "settlement_agent", s), "grain"] -= 4
                stocks[a, "grain"] += 4
                civilians[s] -= 1
                strength[a] += 1
            need = (int(get(before, "strength", a)) + 1) // 2
            eaten = min(need, stocks[a, "grain"])
            released = int(action == "release_to_catchment")
            deserted = int(not released and eaten < need and get(before, "cohesion", a) == "0")
            assert int(get(after, "military_consumed", a)) == eaten
            assert int(get(after, "deserted", a)) == deserted
            stocks[a, "grain"] -= eaten
            expected["grain"] -= eaten
            strength[a] -= deserted
            strength[a] -= released
            if displaced:
                catchment = get(before, "catchment", get(after, "location", a))
                displaced[catchment] += deserted + released
            else:
                people -= deserted
        elif action == "inspect_market" or event.outcome in {"purchase_refused", "sale_refused"}:
            assert all(get(before, field, x) == get(after, field, x)
                       for field in ("cargo", "cargo_cost", "mission", "market_goal")
                       for x in self.spec.types["Agent"])
        else:
            # The inherited oracle independently checks all earlier commands,
            # including exact account balances, civilian and troop transfers.
            self.audit_day(event)
            self.audit_ballots(after)
            return
        assert self.stock(after) == stocks, action
        assert self.money(after) == coins, action
        assert self.total(after) == expected, action
        assert self.population_total(after) == people, action
        assert self.displaced_counts(after) == displaced, action
        assert all(int(get(after, "strength", x)) == n for x, n in strength.items())
        assert all(int(get(after, "population", s)) == n for s, n in civilians.items())
        self.audit_ballots(after)

    def audit_ballots(self, state):
        get = self.get
        factions = self.spec.types["Faction"]
        actual = Counter(get(state, "endorsement", f) for f in factions)
        assert all(int(get(state, "votes", f)) == actual[f] for f in factions)
        assert all(get(state, "pact", f, g) == get(state, "pact", g, f)
                   for f in factions for g in factions)
        assert all(get(state, "pact", f, f) for f in factions)
